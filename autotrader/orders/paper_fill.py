"""Conservative queue model for a resting YES ask (equivalently a NO bid),
replayed from the public trade tape so it is restart-safe and idempotent."""

from datetime import datetime

from autotrader.orders.book import to_cents
from autotrader.orders.timeutil import from_iso


def _is_eligible(trade: dict, start: datetime, end: datetime) -> bool:
    # Only a taker buying YES can lift a resting YES ask. Block trades never touch the book.
    lifts_asks = trade.get("taker_book_side") == "bid"
    return lifts_asks and not trade.get("is_block_trade") and start < from_iso(trade["created_time"]) <= end


def simulate_fills(
    trades: list[dict], yes_price_cents: float, contracts: float, queue_ahead: float, start: datetime, end: datetime
) -> list[dict]:
    """A trade above our price means our level was swept, so it fills us by up
    to its size. A trade at our price first consumes the queue ahead of us.
    Queue ahead never shrinks from cancellations."""
    fills = []
    remaining, ahead = contracts, queue_ahead
    for trade in sorted(trades, key=lambda t: from_iso(t["created_time"])):
        if remaining <= 0 or not _is_eligible(trade, start, end):
            continue
        price, size = to_cents(trade["yes_price_dollars"]), float(trade["count_fp"])
        if price < yes_price_cents:
            continue
        if price > yes_price_cents:
            ahead = 0.0
        consumed = min(ahead, size)
        ahead -= consumed
        filled = min(remaining, size - consumed)
        if filled > 0:
            remaining -= filled
            fills.append({"trade_id": trade["trade_id"], "count": filled, "traded_at": trade["created_time"]})
    return fills
