import unittest
from unittest import mock

from autotrader.clients.kalshi import KalshiClient
from autotrader.orders.book import parse_orderbook
from autotrader.strategies.map_one_fade.signal import price_order
from autotrader.tests.fakes import TICKER_B, book, http_error
from autotrader.tests.harness import StrategyTestCase

CENT_GRID = [{"start": "0.0000", "end": "1.0000", "step": "0.0100"}]


def quote(**prices):
    return price_order(parse_orderbook(book(**prices)), CENT_GRID, 4)


class NoPricingTest(unittest.TestCase):
    def test_40_50_bids_51_for_no(self):
        self.assertEqual(quote(yes_bid=40, yes_ask=50).yes_price_cents, 49)  # NO at 51

    def test_minimum_spread(self):
        self.assertEqual(quote(yes_bid=46, yes_ask=50).yes_price_cents, 49)
        self.assertEqual(quote(yes_bid=47, yes_ask=50).problem, "spread_too_narrow")

    def test_one_sided_and_crossed_books_are_refused(self):
        empty = parse_orderbook({"orderbook_fp": {"yes_dollars": [["0.4000", "1"]], "no_dollars": []}})
        self.assertEqual(price_order(empty, CENT_GRID, 4).problem, "no_valid_two_sided_quote")
        self.assertEqual(quote(yes_bid=55, yes_ask=50).problem, "no_valid_two_sided_quote")

    def test_order_that_would_cross_is_refused(self):
        self.assertEqual(price_order(parse_orderbook(book(49, 50)), CENT_GRID, 1).problem, "order_would_cross")


class PostOnlyTest(StrategyTestCase):
    def test_request_sent_to_kalshi(self):
        client = KalshiClient.__new__(KalshiClient)
        with mock.patch.object(client, "post", create=True) as post:
            client.create_post_only_order(TICKER_B, "ask", 49, 9, "client-1", 1234)
        path, body = post.call_args.args
        self.assertEqual(path, "/portfolio/events/orders")
        self.assertEqual(
            (body["side"], body["price"], body["count"], body["post_only"], body["expiration_time"]),
            ("ask", "0.49", "9.00", True, 1234),
        )
        self.assertEqual(body["time_in_force"], "good_till_canceled")

    def test_live_order_is_post_only_sell_yes_with_expiry(self):
        self.config = self._arm()
        self.finish_map_one()
        self.tick()
        (call,) = self.client.create_calls
        self.assertEqual((call["ticker"], call["book_side"], call["yes_price_cents"]), (TICKER_B, "ask", 49))
        self.assertEqual(call["count"], 9)  # $5 // 51 cents
        self.assertEqual(call["expiration_ts"] - int(self.clock().timestamp()), 600)

    def test_exchange_rejecting_a_crossing_order_is_a_miss_with_no_retry(self):
        self.config = self._arm()
        self.client.create_error = http_error(400, '{"error":{"details":"post only cross"}}')
        self.finish_map_one()
        self.tick()
        self.tick()
        self.assertEqual(self.record()["status"], "missed")
        self.assertIn("post only cross", self.record()["miss_reason"])
        self.assertEqual(len(self.client.create_calls), 1)

    def test_paper_order_is_rejected_if_the_bid_moved_up_to_it(self):
        books = iter([book(40, 50), book(49, 60)])
        self.client.get_orderbook = lambda ticker: next(books)
        self.finish_map_one()
        self.tick()
        self.assertEqual(self.record()["miss_reason"], "post_only_would_cross")

    def test_paper_is_the_default_even_when_armed(self):
        for changes in ({}, {"armed": True}, {"map_fade_live": True}):
            with self.subTest(changes):
                self.setUp()
                self.config = self.config.with_updates(**changes)
                self.finish_map_one()
                self.tick()
                self.assertEqual(self.record()["mode"], "paper")
                self.assertEqual(self.client.create_calls, [])

    def _arm(self):
        return self.config.with_updates(armed=True, map_fade_live=True)


class StaleQuoteTest(StrategyTestCase):
    def test_slow_quote_is_never_ordered_on(self):
        self.client.orderbook_delay = 10
        self.finish_map_one()
        self.tick()
        self.assertEqual(self.record()["last_problem"], "stale_quote")
        self.tick(60)
        self.assertEqual(self.record()["miss_reason"], "stale_quote")

    def test_narrow_spread_is_retried_within_the_signal_window(self):
        self.client.books[TICKER_B] = book(48, 50)
        self.finish_map_one()
        self.tick()
        self.assertEqual(self.record()["status"], "pending")
        self.client.books[TICKER_B] = book(40, 50)
        self.tick()
        self.assertEqual(self.record()["status"], "resting")

    def test_suspended_market_is_not_ordered(self):
        self.client.markets[TICKER_B]["status"] = "inactive"
        self.finish_map_one()
        self.tick()
        self.tick(90)
        self.assertEqual(self.record()["miss_reason"], "market_not_active")

    def test_old_result_is_a_missed_signal(self):
        self.finish_map_one()
        self.tick(400)
        self.assertEqual(self.record()["miss_reason"], "result_received_too_late")

    def test_stopped_trader_records_the_miss(self):
        self.config = self.config.with_updates(enabled=False, map_fade_collect_paper=False)
        self.finish_map_one()
        self.tick()
        self.assertEqual(self.record()["miss_reason"], "trader_stopped_or_disarmed")
