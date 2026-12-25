"""Conservative queue model for resting YES bids and asks."""

from datetime import datetime

from autotrader.orders.book import to_cents
from autotrader.orders.timeutil import from_iso


def _is_eligible(trade: dict, start: datetime, end: datetime, book_side: str) -> bool:
    # Block trades do not consume the public order book.
    taker_side = "bid" if book_side == "ask" else "ask"
    return trade.get("taker_book_side") == taker_side and not trade.get("is_block_trade") and start < from_iso(trade["created_time"]) <= end


def simulate_fills(
    trades: list[dict], yes_price_cents: float, contracts: float, queue_ahead: float, start: datetime, end: datetime,
    book_side: str = "ask",
) -> list[dict]:
    """A trade through our price sweeps the queue; a trade at it consumes
    the queue ahead first. Cancellations do not reduce the estimated queue."""
    fills = []
    remaining, ahead = contracts, queue_ahead
    for trade in sorted(trades, key=lambda t: from_iso(t["created_time"])):
        if remaining <= 0 or not _is_eligible(trade, start, end, book_side):
            continue
        price, size = to_cents(trade["yes_price_dollars"]), float(trade["count_fp"])
        through = price - yes_price_cents if book_side == "ask" else yes_price_cents - price
        if through < 0:
            continue
        if through > 0:
            ahead = 0.0
        consumed = min(ahead, size)
        ahead -= consumed
        filled = min(remaining, size - consumed)
        if filled > 0:
            remaining -= filled
            fills.append({"trade_id": trade["trade_id"], "count": filled, "traded_at": trade["created_time"]})
    return fills
