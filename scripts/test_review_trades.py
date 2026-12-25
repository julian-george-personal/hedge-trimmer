import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

from scripts import review_trades as review

TOTALS = "KXCS2TOTALMAPS-26DEC25AB-3"


def order(book_side="bid", price=48.0, **changes):
    return {"ticker": TOTALS, "book_side": book_side, "yes_price_cents": price, "filled_count": 1.0,
            "fees_dollars": 0.0, "client_order_id": f"{book_side}-{price}", **changes}


def quotes_record(*orders, **changes):
    return {"event_ticker": "KXCS2GAME-26DEC25AB", "match_title": "A vs B", "status": "settled", "mode": "live",
            "winner_competitor_id": "a", "orders_placed": 2, "orders": list(orders), "pnl_dollars": 0.02,
            "map_end_at": "2026-12-25T08:28:18Z", **changes}


def fade_record(**changes):
    return {"event_ticker": "KXCS2GAME-26DEC25AB", "ticker": "KXCS2GAME-26DEC25AB-B", "status": "settled",
            "mode": "live", "winner_competitor_id": "a", "client_order_id": "fade", "yes_price_cents": 9.0,
            "filled_count": 1.0, "fees_dollars": 0.0, "pnl_dollars": 0.09,
            "placed_at": "2026-12-25T08:29:00Z", **changes}


def kalshi(winner="a", result="no"):
    def get_markets(event_ticker=None, tickers=""):
        if event_ticker:
            return [{"result": "yes", "custom_strike": {"esports_competitor": winner}}] if winner else []
        return [{"ticker": ticker, "result": result} for ticker in tickers.split(",")]
    return get_markets


class ProblemTests(unittest.TestCase):
    def test_round_trip_and_single_order_records_match_their_saved_profit(self):
        round_trip = quotes_record(order("bid", 48.0), order("ask", 50.0))
        self.assertEqual(review.find_problems(round_trip, kalshi()), [])
        self.assertEqual(review.find_problems(fade_record(), kalshi()), [])

    def test_flags_a_saved_profit_that_does_not_match_kalshi(self):
        self.assertIn("-$0.91", review.find_problems(fade_record(), kalshi(result="yes"))[0])

    def test_flags_a_corrected_map_one_winner(self):
        record = quotes_record(order("bid", 48.0), order("ask", 50.0))
        self.assertEqual(review.find_problems(record, kalshi(winner="b")), ["used the wrong map-one winner"])

    def test_says_nothing_about_results_kalshi_has_not_published(self):
        self.assertEqual(review.find_problems(fade_record(), kalshi(winner=None, result="")), [])

    def test_flags_unconfirmed_orders(self):
        record = quotes_record(status="unconfirmed")
        self.assertTrue(review.needs_check(record))
        self.assertEqual(review.find_problems(record, kalshi()), ["an order was never confirmed"])

    def test_checks_matches_whose_orders_never_filled(self):
        self.assertTrue(review.needs_check(quotes_record(status="unfilled")))
        self.assertFalse(review.needs_check(quotes_record(status="missed", orders_placed=0)))


class TotalsTests(unittest.TestCase):
    def test_counts_only_settled_trades(self):
        records = [fade_record(), fade_record(pnl_dollars=-0.91), fade_record(status="holding", pnl_dollars=None),
                   fade_record(status="unfilled", filled_count=0.0)]
        line = review.describe_strategy("map_one_fade", records)
        self.assertIn("4 matches seen, 2 settled trades, 1 profitable, -$0.82 total, -41.0 cents", line)

    def test_no_trades_yet(self):
        self.assertIn("0 settled trades", review.describe_strategy("favorite_rebound", []))


class MatchTests(unittest.TestCase):
    LINE = ("2026-12-25 08:30:01,516 INFO autotrader.clients.kalshi: POST /portfolio/events/orders: "
            "{'ticker': '" + TOTALS + "', 'client_order_id': 'bid-48.0', 'side': 'bid', 'price': '0.48'}")

    def test_reads_sent_orders_from_the_log(self):
        sent = review.sent_order(self.LINE)
        self.assertEqual(review.describe_sent_order(sent, {"bid-48.0"}), f"  08:30:01  buy  {TOTALS} at 48c  FILLED")
        self.assertIn("not filled", review.describe_sent_order(sent, set()))
        self.assertIsNone(review.sent_order("2026-12-25 08:30:01,516 INFO watching"))

    def test_log_window_covers_every_strategy_in_the_match(self):
        rebound = {"signal_at": 1798185600.0}  # 08:00 UTC, saved as Unix seconds
        start, end = review.log_window([quotes_record(), rebound])
        self.assertEqual(int(start), 1798185600 * 1000)
        self.assertEqual(int(end) - int(start), (28 * 60 + 18 + 3600) * 1000)

    def test_repeated_prices_are_dropped_per_market(self):
        def snapshot(ticker, bid):
            return {"ticker": ticker, "yes_bids": [[bid, 1.0]], "yes_asks": []}
        tape = [snapshot("x", 1), snapshot("y", 5), snapshot("x", 1), {"ticker": "x", "trades": []}, snapshot("x", 2)]
        self.assertEqual([s["ticker"] for s in review.price_changes(tape)], ["x", "y", "x"])

    def test_shows_unfilled_orders_errors_and_problems(self):
        output = io.StringIO()
        record = quotes_record(order("bid", 48.0), pnl_dollars=-0.48)
        lines = [self.LINE, self.LINE.replace("bid-48.0", "other"), "2026-12-25 08:31:00,000 ERROR broken"]
        with mock.patch.object(review, "log_lines", return_value=lines), \
                mock.patch.object(review, "query_partition", return_value=[]), \
                mock.patch.object(review, "find_problems", return_value=["something odd"]), redirect_stdout(output):
            review.show_event([("map_break_quotes", record)])
        for expected in ("FILLED", "not filled", "ERROR broken", "CHECK something odd"):
            self.assertIn(expected, output.getvalue())


if __name__ == "__main__":
    unittest.main()
