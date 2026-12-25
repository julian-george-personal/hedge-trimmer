import unittest
from dataclasses import replace

import requests

from autotrader.orders.timeutil import to_iso
from autotrader.storage.config import BreakQuoteSettings
from autotrader.strategies.map_break_quotes.quotes import net_exposure
from autotrader.strategies.map_break_quotes.signal import is_allowed, map_two_started
from autotrader.strategies.map_break_quotes.strategy import MapBreakQuotesStrategy
from autotrader.strategies.map_one_fade.feed import KalshiLiveDataFeed
from autotrader.tests.fakes import EVENT, TEAM_A, TEAM_B, Clock, FakeKalshi, book, live_data, make_store, market

MAP_TWO = "KXCS2MAP-26DEC19AAABBB-2"
TOTALS = "KXCS2TOTALMAPS-26DEC19AAABBB"
WINNER, LOSER, DECIDER = MAP_TWO + "-AAA", MAP_TWO + "-BBB", TOTALS + "-3"


class FakeSideBooks(FakeKalshi):
    """Team A won map one; only the decider's book is wide unless a test changes it."""

    def __init__(self, clock):
        super().__init__(clock)
        self.side_markets = {
            WINNER: market(WINNER, TEAM_A, "Alpha", event_ticker=MAP_TWO),
            LOSER: market(LOSER, TEAM_B, "Bravo", event_ticker=MAP_TWO),
            DECIDER: market(DECIDER, None, "Over", event_ticker=TOTALS, floor_strike=2.5, strike_type="greater"),
        }
        self.books.update({WINNER: book(50, 52), LOSER: book(48, 50), DECIDER: book(40, 50)})

    def event_markets(self, event_ticker):
        if event_ticker == EVENT or event_ticker.endswith("-1"):
            return super().event_markets(event_ticker)
        return [m for m in self.side_markets.values() if m["event_ticker"] == event_ticker]

    def get_market(self, ticker):
        return self.side_markets[ticker]

    def order_for(self, ticker, side):
        """The newest exchange order on this book side."""
        index = max(i for i, c in enumerate(self.create_calls) if (c["ticker"], c["book_side"]) == (ticker, side))
        return self.orders[f"order-{index + 1}"]

    def fill(self, ticker, side, count="1.00"):
        self.order_for(ticker, side).update(fill_count_fp=count, status="executed" if count == "1.00" else "resting")


class BreakQuotesTestCase(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.client = FakeSideBooks(self.clock)
        self.store = make_store()
        self.config = BreakQuoteSettings(mode="live", bet_per_match_dollars=1)
        self.strategy = self.new_strategy()

    def new_strategy(self):
        feed = KalshiLiveDataFeed(self.client, self.clock)
        return MapBreakQuotesStrategy(self.client, self.store, feed, "KXCS2GAME", self.clock)

    def tick(self, seconds=2):
        self.clock.advance(seconds)
        self.strategy.discover(self.config, run_scan=False)
        self.strategy.manage(self.config)

    def run_for(self, seconds, step=5):
        for _ in range(int(seconds / step)):
            self.tick(step)

    def finish_map_one(self):
        self.client.live["milestone-1"] = live_data(to_iso(self.clock()))

    def start_quoting(self):
        """18:00:00 map end -> first quotes at 18:02:00."""
        self.finish_map_one()
        self.run_for(120)

    def record(self):
        records = self.store.list_signals("map_break_quotes")
        self.assertLessEqual(len(records), 1)
        return records[0] if records else None

    def sent(self):
        return [(c["ticker"], c["book_side"], c["yes_price_cents"]) for c in self.client.create_calls]

    def resting(self):
        return {(c["ticker"], c["book_side"]) for i, c in enumerate(self.client.create_calls)
                if self.client.orders[f"order-{i + 1}"]["status"] == "resting"}


class QuotingTest(BreakQuotesTestCase):
    def test_waits_for_the_first_whole_minute_after_the_delay(self):
        self.finish_map_one()
        self.run_for(115)
        self.assertEqual(self.sent(), [])
        self.tick(5)
        self.assertEqual(self.sent(), [(DECIDER, "bid", 41), (DECIDER, "ask", 49)])

    def test_quotes_are_one_contract_and_expire_with_the_minute(self):
        self.start_quoting()
        for call in self.client.create_calls:
            self.assertEqual(call["count"], 1)
            self.assertEqual(call["expiration_ts"], int(self.clock().timestamp()) + 60)

    def test_replaced_once_a_minute_at_the_new_price(self):
        self.start_quoting()
        self.client.books[DECIDER] = book(30, 40)
        self.run_for(55)
        self.assertEqual(len(self.sent()), 2)
        self.tick(5)
        self.assertEqual(self.sent()[2:], [(DECIDER, "bid", 31), (DECIDER, "ask", 39)])
        self.assertEqual(self.resting(), {(DECIDER, "bid"), (DECIDER, "ask")})
        self.assertEqual(len(self.client.cancel_calls), 2)

    def test_every_wide_book_is_quoted(self):
        self.client.books.update({WINNER: book(40, 50), LOSER: book(50, 60)})
        self.start_quoting()
        self.assertEqual({(t, s) for t, s, _ in self.sent()},
                         {(t, s) for t in (WINNER, LOSER, DECIDER) for s in ("bid", "ask")})

    def test_narrow_books_are_never_quoted(self):
        self.client.books[DECIDER] = book(45, 50)
        self.finish_map_one()
        self.run_for(780)
        self.assertEqual(self.sent(), [])
        self.assertEqual((self.record()["status"], self.record()["miss_reason"]), ("missed", "spread_too_narrow"))
        self.assertTrue(self.store.claim_live_event(EVENT, "another"))

    def test_maker_fee_stops_quoting(self):
        self.client.fee_type = "quadratic_with_maker_fees"
        self.start_quoting()
        self.assertEqual(self.sent(), [])

    def test_disagreement_with_the_map_one_market_stops_quoting(self):
        self.client.map_markets = [market("m1", TEAM_B, "Bravo", result="yes")]
        self.start_quoting()
        self.assertEqual(self.sent(), [])

    def test_late_result_is_missed(self):
        self.finish_map_one()
        self.run_for(400, step=400)
        self.assertEqual(self.record()["miss_reason"], "result_received_too_late")

    def test_match_reserved_by_another_live_strategy_is_skipped(self):
        self.store.claim_live_event(EVENT, "map_one_fade")
        self.start_quoting()
        self.assertEqual(self.sent(), [])
        self.assertEqual(self.record()["miss_reason"], "match_claimed_by_another_live_strategy")


class ExposureTest(BreakQuotesTestCase):
    def test_a_fill_cancels_everything_that_would_add_to_it(self):
        self.client.books.update({WINNER: book(40, 50), LOSER: book(50, 60)})
        self.start_quoting()
        self.client.fill(DECIDER, "bid")
        self.tick()
        # Long the loser: only selling the loser or buying the winner may stay.
        self.assertEqual(self.resting(), {(LOSER, "ask"), (DECIDER, "ask"), (WINNER, "bid")})
        self.assertEqual(self.record()["net_contracts"], 1)

    def test_next_minute_only_quotes_the_side_that_closes_the_position(self):
        self.start_quoting()
        self.client.fill(DECIDER, "bid")
        self.run_for(60)
        self.assertEqual([side for _, side, _ in self.sent()[2:]], ["ask"])

    def test_limits(self):
        self.assertTrue(is_allowed(0, 1, 1, False))
        self.assertFalse(is_allowed(1, 1, 1, False))
        self.assertTrue(is_allowed(1, -1, 1, True))
        self.assertFalse(is_allowed(0, 1, 1, True))
        self.assertFalse(is_allowed(0.4, -1, 1, True))
        self.assertTrue(is_allowed(3, -1, 1, True))

    def test_flat_after_the_two_way_minutes_ends_quoting(self):
        self.start_quoting()
        self.run_for(420)
        self.assertEqual(len(self.sent()), 12)  # six minutes, two sides
        self.assertEqual((self.record()["status"], self.record()["cancel_reason"]), ("unfilled", "nothing_left_to_reduce"))
        self.assertEqual(self.resting(), set())

    def test_open_position_is_reduced_until_ten_minutes_then_held(self):
        self.start_quoting()
        self.client.fill(DECIDER, "bid")
        self.run_for(660)
        self.assertEqual([side for _, side, _ in self.sent()].count("bid"), 1)
        self.assertEqual([side for _, side, _ in self.sent()].count("ask"), 10)
        self.assertEqual((self.record()["status"], self.record()["cancel_reason"]), ("holding", "quoting_time_over"))
        self.assertEqual(self.resting(), set())


class StoppingTest(BreakQuotesTestCase):
    def test_map_two_starting_pulls_the_quotes(self):
        self.start_quoting()
        self.client.live["milestone-1"]["home_stats"].append({"period": "period_2", "stats": {}})
        self.run_for(10)
        self.assertEqual(self.resting(), set())
        self.assertEqual(self.record()["cancel_reason"], "map_two_started")

    def test_losing_live_data_pulls_the_quotes(self):
        self.start_quoting()
        self.client.live.clear()
        self.run_for(30)
        self.assertEqual(self.resting(), set())
        self.run_for(60)
        self.assertEqual(len(self.sent()), 2)

    def test_switching_off_pulls_the_quotes(self):
        self.start_quoting()
        self.config = replace(self.config, mode="off")
        self.tick()
        self.assertEqual(self.resting(), set())
        self.assertEqual(self.record()["cancel_reason"], "trader_stopped_or_disarmed")

    def test_map_two_detection(self):
        between = live_data("2026-12-19T18:00:00Z")
        self.assertFalse(map_two_started(between))
        self.assertTrue(map_two_started({**between, "home_periods": {"period_1": 13, "period_2": 0}}))
        self.assertTrue(map_two_started({**between, "home_score": 2}))


class RecoveryTest(BreakQuotesTestCase):
    def test_unknown_placement_is_found_not_resent(self):
        self.finish_map_one()
        self.client.create_error = requests.Timeout("no answer")
        self.run_for(120)
        self.assertEqual(len(self.sent()), 2)
        self.client.create_error = None
        self.tick()
        self.assertEqual(len(self.sent()), 2)
        self.assertEqual({o["status"] for o in self.record()["orders"]}, {"resting"})

    def test_order_missing_from_the_exchange_blocks_quoting_and_is_flagged(self):
        self.finish_map_one()
        self.client.create_error = requests.Timeout("no answer")
        self.run_for(120)
        self.client.orders.clear()
        self.run_for(700)
        self.assertEqual(len(self.sent()), 2)
        self.assertEqual(self.record()["status"], "unconfirmed")

    def test_restart_keeps_the_position_and_does_not_requote_the_minute(self):
        self.start_quoting()
        self.client.fill(DECIDER, "bid")
        self.tick()
        self.strategy = self.new_strategy()
        self.run_for(20)
        self.assertEqual(len(self.sent()), 2)
        self.assertEqual(net_exposure(self.record()), 1)

    def test_two_workers_send_one_set_of_quotes(self):
        self.finish_map_one()
        self.run_for(115)
        other = self.new_strategy()
        other.discover(self.config, run_scan=False)
        other.manage(self.config)
        self.tick(5)
        with self.assertLogs("autotrader.map_break_quotes", "ERROR"):
            other.breaks.poll(["milestone-1"])
            other.manage(self.config)
        other.manage(self.config)
        self.assertEqual(len(self.sent()), 2)


class SettlementTest(BreakQuotesTestCase):
    def finish_quoting(self):
        self.run_for(660)
        self.assertEqual(self.record()["status"], "holding")

    def settle(self, **results):
        for ticker, result in results.items():
            self.client.side_markets[{"decider": DECIDER, "winner": WINNER}[ticker]].update(status="finalized", result=result)
        self.run_for(120, step=60)

    def test_round_trip_earns_the_spread(self):
        self.start_quoting()
        self.client.fill(DECIDER, "bid")
        self.client.fill(DECIDER, "ask")
        self.finish_quoting()
        self.settle(decider="yes")
        self.assertEqual((self.record()["status"], self.record()["pnl_dollars"]), ("settled", 0.08))

    def test_pair_across_books_waits_for_both_markets(self):
        self.client.books[WINNER] = book(40, 50)
        self.start_quoting()
        self.client.fill(DECIDER, "bid")  # long loser at 41
        self.client.fill(WINNER, "bid")  # short loser: winner YES at 41
        self.finish_quoting()
        self.assertEqual(self.record()["net_contracts"], 0)
        self.settle(decider="no")
        self.assertEqual(self.record()["status"], "holding")
        self.settle(winner="yes")
        self.assertEqual(self.record()["pnl_dollars"], 0.18)


class PaperTest(BreakQuotesTestCase):
    def test_paper_sends_nothing_and_fills_from_public_trades(self):
        self.config = replace(self.config, mode="paper")
        self.start_quoting()
        self.clock.advance(5)
        self.client.trade(40, 5, ticker=DECIDER, taker_side="ask")
        self.run_for(660)
        self.assertEqual(self.client.create_calls, [])
        self.assertEqual((self.record()["status"], self.record()["filled_count"]), ("holding", 1))
        self.assertTrue(self.store.claim_live_event(EVENT, "another"))
