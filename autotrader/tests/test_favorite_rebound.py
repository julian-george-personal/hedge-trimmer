from dataclasses import replace

import unittest

from autotrader.storage.config import ReboundSettings
from autotrader.__main__ import _reserve_existing_live_events
from autotrader.strategies.favorite_rebound.signal import first_signal, scheduled_start
from autotrader.strategies.favorite_rebound.strategy import FavoriteReboundStrategy
from autotrader.tests.fakes import Clock, FakeKalshi, book, make_store

EVENT = "KXCS2GAME-26DEC191300AAABBB"
A, B = EVENT + "-AAA", EVENT + "-BBB"


def candle(at, bid, ask, volume=10):
    return {"end_period_ts": at, "yes_bid": {"close_dollars": str(bid / 100)},
            "yes_ask": {"close_dollars": str(ask / 100)}, "volume_fp": str(volume)}


class FavoriteSignalTest(unittest.TestCase):
    config = ReboundSettings(mode="paper", bet_per_match_dollars=1)

    def test_first_event_can_disqualify_later_drop(self):
        t = scheduled_start(EVENT)
        rising = [candle(t - 300, 30, 34), candle(t, 55, 59)]
        falling = [candle(t - 300, 90, 94), candle(t, 65, 69)]
        first = first_signal({A: falling, B: rising}, t, t, self.config)
        self.assertEqual(first.ticker, B)
        self.assertFalse(first.eligible(self.config))

    def test_spread_volume_window_and_favorite_filter(self):
        t = scheduled_start(EVENT)
        self.assertTrue(first_signal({A: [candle(t - 300, 90, 94), candle(t, 65, 69)]}, t, t, self.config).eligible(self.config))
        self.assertIsNone(first_signal({A: [candle(t - 300, 90, 94, 0), candle(t, 65, 69, 9)]}, t, t, self.config))
        self.assertIsNone(first_signal({A: [candle(t - 301, 90, 94), candle(t, 65, 69)]}, t, t, self.config))
        self.assertFalse(first_signal({A: [candle(t - 300, 70, 74), candle(t, 45, 49)]}, t, t, self.config).eligible(self.config))


class FavoriteStrategyTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.client = FakeKalshi(self.clock)
        self.store = make_store()
        self.client.markets = {A: {**next(iter(self.client.markets.values())), "ticker": A, "event_ticker": EVENT},
                               B: {**next(iter(self.client.markets.values())), "ticker": B, "event_ticker": EVENT}}
        self.client.books = {A: book(65, 69), B: book(30, 34)}
        t = int(self.clock().timestamp())
        self.client.event_candlesticks = lambda *args: {A: [candle(t - 300, 90, 94), candle(t, 65, 69)], B: []}
        self.config = ReboundSettings(mode="live", bet_per_match_dollars=1)
        self.strategy = FavoriteReboundStrategy(self.client, self.store, "KXCS2GAME", self.clock)

    def record(self):
        return self.store.list_signals("favorite_rebound")[0]

    def tick(self):
        self.strategy.discover(self.config, True)
        self.strategy.manage(self.config)

    def test_places_one_live_yes_bid_and_does_not_repeat_on_restart(self):
        self.tick()
        self.assertEqual(self.record()["status"], "resting")
        self.assertEqual((self.client.create_calls[0]["book_side"], self.client.create_calls[0]["yes_price_cents"]), ("bid", 66))
        self.strategy = FavoriteReboundStrategy(self.client, self.store, "KXCS2GAME", self.clock)
        self.tick()
        self.assertEqual(len(self.client.create_calls), 1)

    def test_conflicting_live_strategy_never_places_order(self):
        self.store.claim_live_event(EVENT, "map_one_fade")
        self.tick()
        self.assertEqual(self.record()["miss_reason"], "match_claimed_by_another_live_strategy")
        self.assertEqual(self.client.create_calls, [])

    def test_existing_live_order_is_reserved_before_startup(self):
        self.store.create_signal({"strategy": "map_one_fade", "event_ticker": EVENT, "mode": "live", "status": "holding"})
        _reserve_existing_live_events(self.store)
        self.tick()
        self.assertEqual(self.record()["miss_reason"], "match_claimed_by_another_live_strategy")
        self.assertEqual(self.client.create_calls, [])

    def test_stale_signal_does_not_trade(self):
        self.clock.advance(120)
        self.tick()
        self.assertEqual(self.record()["miss_reason"], "signal_received_too_late")
        self.assertEqual(self.client.create_calls, [])

    def test_stop_cancels_live_resting_order(self):
        self.tick()
        self.config = replace(self.config, mode="off")
        self.clock.advance(3)
        self.strategy.manage(self.config)
        self.assertEqual(len(self.client.cancel_calls), 1)

    def test_live_fill_and_yes_settlement(self):
        self.tick()
        remote = self.client.orders["order-1"]
        remote.update(status="executed", fill_count_fp="1.00")
        self.client.fills = [{"order_id": "order-1", "fill_id": "fill-1", "count_fp": "1.00"}]
        self.clock.advance(3)
        self.strategy.manage(self.config)
        self.assertEqual(self.record()["status"], "holding")
        self.client.markets[A].update(status="finalized", result="yes")
        self.clock.advance(61)
        self.strategy.manage(self.config)
        self.assertEqual(self.record()["status"], "settled")
        self.assertAlmostEqual(self.record()["pnl_dollars"], 0.34)

    def test_paper_flag_never_places_real_order(self):
        self.config = replace(self.config, mode="paper")
        self.tick()
        self.assertEqual((self.record()["mode"], self.record()["status"]), ("paper", "resting"))
        self.assertEqual(self.client.create_calls, [])
