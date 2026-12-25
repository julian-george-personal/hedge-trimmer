"""Records the book and the trades seen while an order rests, so paper fills
can be audited later. Stored only when something changed, to keep the table
(which the pre-match trader scans) small."""

import logging
import math

from autotrader.orders.book import parse_orderbook
from autotrader.orders.timeutil import from_iso, to_iso

logger = logging.getLogger("autotrader.orders")

TAPE_BOOK_DEPTH = 3


def _compact_trade(trade: dict) -> dict:
    return {
        "id": trade["trade_id"],
        "at": trade["created_time"],
        "yes_price": trade["yes_price_dollars"],
        "count": trade["count_fp"],
        "taker_side": trade.get("taker_book_side"),
    }


class TapeRecorder:
    def __init__(self, client, store, clock):
        self.client = client
        self.store = store
        self.clock = clock
        self._last_book: dict[str, tuple] = {}
        self._seen_trades: dict[str, set[str]] = {}

    def record(self, order: dict) -> None:
        """Best effort: a failure here must never disturb order management."""
        try:
            self._record(order)
        except Exception:
            logger.warning("could not record market data for %s", order["event_ticker"], exc_info=True)

    def _record(self, order: dict) -> None:
        now = self.clock()
        changes = {**self._book_change(order), **self._new_trades(order, now)}
        if changes:
            self.store.put_tape(order["event_ticker"], to_iso(now), {"ticker": order["ticker"], **changes})

    def _book_change(self, order: dict) -> dict:
        book = parse_orderbook(self.client.get_orderbook(order["ticker"]))
        depth = book.bid_depth_at if order.get("book_side", "ask") == "bid" else book.ask_depth_at
        key = (book.best_bid, book.best_ask, depth(order["yes_price_cents"]))
        if self._last_book.get(order["event_ticker"]) == key:
            return {}
        self._last_book[order["event_ticker"]] = key
        return {**book.top_levels(TAPE_BOOK_DEPTH), "depth_at_order_price": key[2]}

    def _new_trades(self, order: dict, now) -> dict:
        since = math.floor(from_iso(order["placed_at"]).timestamp())
        seen = self._seen_trades.setdefault(order["event_ticker"], set())
        trades = self.client.get_trades(order["ticker"], since, math.ceil(now.timestamp()))
        new = [t for t in trades if t["trade_id"] not in seen]
        seen.update(t["trade_id"] for t in new)
        return {"trades": [_compact_trade(t) for t in new]} if new else {}
