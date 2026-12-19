import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from scripts import paper_test_progress as progress


def order(number=1, **changes):
    record = {
        "event_ticker": f"E{number}", "ticker": f"E{number}-A", "mode": "paper", "status": "settled",
        "placed_at": "2026-12-19T06:33:30.626094+00:00", "result_received_at": "2026-12-19T06:33:30.132068+00:00",
        "map_end_at": "2026-12-19T06:33:14Z", "yes_bid_cents": 30.0, "yes_ask_cents": 34.0, "yes_price_cents": 33.0,
        "contracts": 1.0, "filled_count": 1.0, "fees_dollars": 0.0, "market_result": "no", "pnl_dollars": 0.33,
        "loser_competitor_id": "a",
    }
    return {**record, **changes}


def market(_ticker="", result="no", competitor="a"):
    return {"result": result, "custom_strike": {"esports_competitor": competitor}}


class SampleTests(unittest.TestCase):
    def test_counts_only_finished_paper_orders_at_the_frozen_spread(self):
        signals = [
            order(1), order(2, status="unfilled", pnl_dollars=None, filled_count=0.0),
            order(3, status="missed", placed_at=None), order(4, status="holding"),
            order(5, mode="live"), order(6, yes_ask_cents=33.0),
        ]
        self.assertEqual([s["event_ticker"] for s in progress.finished_orders(signals)], ["E1", "E2"])

    def test_average_counts_unfilled_as_zero_and_is_per_contract(self):
        orders = [order(contracts=3.0, pnl_dollars=0.99), order(status="unfilled", pnl_dollars=None)]
        self.assertAlmostEqual(progress.average_profit_cents(orders), 16.5)

    def test_prompt_share_includes_matches_without_an_order(self):
        late = order(2, status="missed", placed_at=None, result_received_at="2026-12-19T06:34:15+00:00")
        self.assertEqual(progress.prompt_result_share([order(1), late]), 0.5)

    def test_reads_nested_dynamo_values(self):
        item = {"a": {"N": "1"}, "b": {"L": [{"M": {"c": {"S": "x"}}}]}, "d": {"NULL": True}, "e": {"BOOL": False}}
        self.assertEqual(progress.plain_item(item), {"a": 1.0, "b": [{"c": "x"}], "d": None, "e": False})


class ProblemTests(unittest.TestCase):
    def test_clean_orders_have_no_problems(self):
        self.assertEqual(progress.order_problems(order(), market()), [])
        loss = order(market_result="yes", pnl_dollars=-0.67)
        self.assertEqual(progress.order_problems(loss, market(result="yes")), [])

    def test_reports_wrong_team_settlement_and_profit(self):
        found = progress.order_problems(order(pnl_dollars=0.5), market(result="yes", competitor="b"))
        self.assertEqual(len(found), 3)

    def test_reports_unconfirmed_orders(self):
        self.assertEqual(len(progress.find_problems([order(status="unconfirmed")], [], market)), 1)


class VerdictTests(unittest.TestCase):
    def assert_verdict(self, start, *arguments):
        self.assertTrue(progress.verdict(*arguments).startswith(start), progress.verdict(*arguments))

    def test_pass_marks(self):
        self.assert_verdict("PASSED", 100, 0.1, 0.9, [])
        self.assert_verdict("NOT YET", 100, 2, 0.89, [])
        self.assert_verdict("NOT YET", 100, 2, 1, ["bug"])
        self.assert_verdict("KEEP GOING", 100, 0, 1, [])
        self.assert_verdict("KEEP GOING", 100, -3, 1, [])
        self.assert_verdict("STOP", 100, -3.1, 1, [])
        self.assert_verdict("STOP", 200, 0, 1, [])


class AlertTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name) / "state" / "acknowledged.json"

    def check(self, order_count, clicked):
        signals = [order(n) for n in range(order_count)]
        with mock.patch.object(progress, "ACKNOWLEDGED_FILE", self.state), \
                mock.patch.object(progress, "query_partition", side_effect=[signals, []]), \
                mock.patch.object(progress, "find_problems", return_value=[]), \
                mock.patch.object(progress, "show_alert", return_value=clicked) as alert, \
                redirect_stdout(io.StringIO()):
            progress.check_progress()
        return alert.call_count

    def test_quiet_before_100(self):
        self.assertEqual(self.check(99, True), 0)

    def test_repeats_until_clicked_then_waits_for_200(self):
        self.assertEqual(self.check(100, False), 1)
        self.assertEqual(self.check(101, True), 1)
        self.assertEqual(self.check(102, True), 0)
        self.assertEqual(self.check(200, True), 1)
        self.assertEqual(self.check(201, True), 0)


if __name__ == "__main__":
    unittest.main()
