import unittest
from datetime import datetime, timedelta, timezone

from autotrader.orders.engine import net_pnl_dollars
from autotrader.orders.paper_fill import simulate_fills


class BuyYesTest(unittest.TestCase):
    def test_taker_sells_consume_queue_then_fill(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        def trade(seconds, price, count, side):
            return {
                "created_time": (start + timedelta(seconds=seconds)).isoformat(),
                "yes_price_dollars": str(price / 100),
                "count_fp": str(count),
                "taker_book_side": side,
                "trade_id": str(seconds),
            }
        trades = [trade(1, 41, 100, "ask"), trade(2, 40, 100, "bid"),
                  trade(3, 40, 3, "ask"), trade(4, 40, 4, "ask")]
        fills = simulate_fills(trades, 40, 5, 5, start, start + timedelta(seconds=10), "bid")
        self.assertEqual(sum(fill["count"] for fill in fills), 2)

    def test_settlement_and_fees(self):
        order = {"book_side": "bid", "yes_price_cents": 40, "filled_count": 2, "fees_dollars": 0.02}
        self.assertEqual(net_pnl_dollars(order, 1), 1.18)
        self.assertEqual(net_pnl_dollars(order, 0), -0.82)
