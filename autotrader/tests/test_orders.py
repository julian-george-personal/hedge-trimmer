import requests

from autotrader.orders.fees import maker_fee_dollars
from autotrader.strategies.map_one_fade.report import build_report
from autotrader.tests.fakes import TICKER_B, book
from autotrader.tests.harness import StrategyTestCase


class PaperFillTest(StrategyTestCase):
    def place(self, ask_depth=0):
        # First read is the quote; by placement, others are offered at our price.
        books = [book(40, 50), book(40, 50, ask_depth=ask_depth)]
        self.client.get_orderbook = lambda ticker: books.pop(0) if len(books) > 1 else books[0]
        self.finish_map_one()
        self.tick()
        self.assertEqual(self.record()["status"], "resting")
        self.clock.advance(5)

    def test_queue_ahead_is_consumed_before_we_fill(self):
        self.place(ask_depth=20)
        self.client.trade(49, 15)
        self.client.trade(49, 8)  # 5 left ahead, so 3 reach us
        self.tick()
        self.assertEqual(self.record()["filled_count"], 3)

    def test_only_yes_buying_trades_at_or_through_our_price_fill(self):
        self.place()
        self.client.trade(48, 50)
        self.client.trade(49, 50, taker_side="ask")
        self.client.trade(49, 50, is_block_trade=True)
        self.tick()
        self.assertEqual(self.record()["filled_count"], 0)

    def test_trade_before_the_order_reached_the_book_does_not_fill(self):
        self.finish_map_one()
        self.tick()
        self.client.trade(49, 50)
        self.tick()
        self.assertEqual(self.record()["filled_count"], 0)

    def test_partial_fill_expires_after_ten_minutes_and_is_held(self):
        self.place()
        self.client.trade(49, 4)
        self.tick()
        self.tick(600)
        self.client.trade(49, 50)  # after expiry
        self.tick(30)
        record = self.record()
        self.assertEqual((record["status"], record["filled_count"], record["cancel_reason"]), ("holding", 4, "expired"))

    def test_unfilled_order_expires(self):
        self.place()
        self.tick(600)
        self.tick(30)
        self.assertEqual(self.record()["status"], "unfilled")
        self.assertTrue(self.record()["data_gaps"])  # the 10 minute hole is noted

    def test_stopping_cancels_the_resting_order(self):
        self.place()
        self.config = self.config.with_updates(enabled=False, map_fade_collect_paper=False)
        self.tick()
        self.tick(30)
        self.assertEqual(self.record()["cancel_reason"], "trader_stopped_or_disarmed")
        self.assertEqual(self.record()["status"], "unfilled")

    def test_book_and_trades_are_captured(self):
        self.place()
        self.client.trade(49, 2)
        self.tick()
        tape = [item for (pk, _), item in self.store.table.items.items() if pk.startswith("TAPE#")]
        self.assertTrue(any(item.get("trades") for item in tape))


class SettlementTest(StrategyTestCase):
    def fill_then_settle(self, result, count=9):
        self.finish_map_one()
        self.tick()
        self.clock.advance(5)
        self.client.trade(50, count)
        self.tick()
        self.tick(700)
        self.client.markets[TICKER_B].update(status="finalized", result=result)
        self.tick(70)
        return self.record()

    def test_no_wins_when_the_loser_loses_the_match(self):
        record = self.fill_then_settle("no")
        self.assertEqual(record["status"], "settled")
        self.assertAlmostEqual(record["pnl_dollars"], 9 * 0.49)

    def test_no_loses_when_the_loser_comes_back(self):
        self.assertAlmostEqual(self.fill_then_settle("yes")["pnl_dollars"], -9 * 0.51)

    def test_partial_fill_settles_on_filled_contracts_only(self):
        self.assertAlmostEqual(self.fill_then_settle("no", count=2)["pnl_dollars"], 2 * 0.49)

    def test_report_totals_by_day_and_match(self):
        record = self.fill_then_settle("no")
        report = build_report([record], [{"reason": "no_live_data"}])
        self.assertTrue(report["paper"]["estimate"])
        self.assertEqual(report["paper"]["total"]["net_pnl_dollars"], round(9 * 0.49, 4))
        self.assertEqual(list(report["paper"]["by_day"]), ["2026-12-19"])
        self.assertEqual(list(report["paper"]["by_match"]), [record["event_ticker"]])
        self.assertEqual(report["live"]["total"]["signals"], 0)
        self.assertEqual(report["missing_data"], {"no_live_data": 1})

    def test_maker_fees(self):
        self.assertEqual(maker_fee_dollars("quadratic", 1, 9, 49), 0)
        self.assertEqual(maker_fee_dollars("quadratic_with_maker_fees", 1, 9, 49), 0.0394)


class DuplicateAndRestartTest(StrategyTestCase):
    def arm(self):
        self.config = self.config.with_updates(armed=True, map_fade_live=True)

    def test_repeated_results_place_one_order(self):
        self.arm()
        self.finish_map_one()
        for _ in range(5):
            self.tick()
        self.strategy = self.new_strategy()
        self.tick()
        self.assertEqual(len(self.client.create_calls), 1)

    def test_a_finished_match_is_never_attempted_again(self):
        self.arm()
        self.finish_map_one()
        self.tick()
        self.tick(700)
        self.strategy = self.new_strategy()
        self.tick()
        self.assertEqual(len(self.client.create_calls), 1)

    def test_restart_resumes_a_resting_paper_order(self):
        self.finish_map_one()
        self.tick()
        self.clock.advance(5)
        self.client.trade(50, 3)
        self.strategy = self.new_strategy()
        self.tick()
        self.tick()
        self.assertEqual(self.record()["filled_count"], 3)
        self.assertEqual(len(self.record()["fills"]), 1)

    def test_unknown_placement_is_looked_up_not_resent(self):
        self.arm()
        self.client.create_error = requests.ConnectionError("dropped")
        self.finish_map_one()
        self.tick()
        self.strategy = self.new_strategy()
        self.tick()
        self.assertEqual((self.record()["status"], self.record()["order_id"]), ("resting", "order-1"))
        self.assertEqual(len(self.client.create_calls), 1)

    def test_order_that_never_appears_is_flagged_and_not_resent(self):
        self.arm()
        self.client.create_error = requests.ConnectionError("dropped")
        self.client.get_orders = lambda ticker: []
        self.finish_map_one()
        self.tick()
        self.tick(800)
        self.tick(70)
        self.assertEqual(self.record()["status"], "unconfirmed")
        self.assertEqual(len(self.client.create_calls), 1)

    def test_live_partial_fill_is_cancelled_on_disarm_and_held(self):
        self.arm()
        self.finish_map_one()
        self.tick()
        self.client.orders["order-1"].update(fill_count_fp="4.00")
        self.client.fills = [{"order_id": "order-1", "fill_id": "f1", "count_fp": "4.00"}]
        self.tick()
        self.config = self.config.with_updates(armed=False)
        self.tick()
        self.assertEqual(self.client.cancel_calls, [("order-1", TICKER_B)])
        self.assertEqual((self.record()["status"], self.record()["filled_count"]), ("holding", 4))

    def test_one_failing_order_does_not_block_the_others(self):
        self.finish_map_one()
        self.tick()
        broken = dict(self.record(), event_ticker="AAA-BROKEN", ticker="missing")
        self.assertTrue(self.store.create_signal(broken))
        self.strategy = self.new_strategy()
        self.clock.advance(5)
        self.client.trade(50, 3)
        with self.assertLogs("autotrader.map_one_fade", "ERROR"):
            self.strategy.manage(self.config)
        healthy = [r for r in self.store.list_signals("map_one_fade") if r["event_ticker"] != "AAA-BROKEN"]
        self.assertEqual(healthy[0]["filled_count"], 3)

    def test_only_one_writer_can_claim_a_match(self):
        record = {"strategy": "map_one_fade", "event_ticker": "E", "status": "pending"}
        self.assertTrue(self.store.create_signal(dict(record)))
        self.assertFalse(self.store.create_signal(dict(record)))
        self.assertFalse(self.store.save_signal(dict(record), expected_status="resting"))
