"""Places and tracks the many short-lived orders of one match's record.

Every order is saved before it is sent, and every save checks the record's
revision, so a restart or a second worker cannot place the same quotes twice.
An order whose placement is unknown is looked up, never resent."""

import logging
import uuid

from autotrader.orders.brokers import LiveBroker, PaperBroker
from autotrader.orders.engine import UNCONFIRMED_AFTER_SECONDS
from autotrader.orders.market import MAX_QUOTE_AGE_SECONDS
from autotrader.orders.timeutil import from_iso, seconds_since, to_iso
from autotrader.strategies.map_break_quotes.signal import exposure_change

logger = logging.getLogger("autotrader.map_break_quotes")

UNKNOWN = ("submitting", "unconfirmed")
UNKNOWN_RETRY_SECONDS = 10


class ConcurrentUpdate(RuntimeError):
    pass


def net_exposure(record: dict) -> float:
    filled = (exposure_change(o["loser_sign"], o["book_side"], o["filled_count"]) for o in record["orders"])
    return round(sum(filled), 4)


def remaining_change(order: dict) -> float:
    return exposure_change(order["loser_sign"], order["book_side"], order["contracts"] - order["filled_count"])


def is_active(order: dict) -> bool:
    return order["status"] != "done"


class QuoteOrders:
    def __init__(self, client, store, clock):
        self.store = store
        self.clock = clock
        self.brokers = {"paper": PaperBroker(client, clock), "live": LiveBroker(client, clock)}
        self._looked_up_at = {}

    def save(self, record: dict) -> None:
        self._update_totals(record)
        if not self.store.save_signal_revision(record):
            raise ConcurrentUpdate(f"{record['event_ticker']} was changed by another worker")

    def submit(self, record: dict, orders: list[dict]) -> None:
        for order in orders:
            order.update(status="submitting", client_order_id=str(uuid.uuid4()), filled_count=0, fees_dollars=0)
        record["orders"].extend(orders)
        self.save(record)
        for order in orders:
            self._place(record, order)
        self._drop_unfilled(record)
        self.save(record)

    def refresh(self, record: dict) -> None:
        """Learns what happened to every order that could still change."""
        for order in record["orders"]:
            if order["status"] in UNKNOWN:
                self._look_up(record, order)
            if order["status"] == "resting":
                self._sync(order)
        self._drop_unfilled(record)

    def cancel(self, record: dict, order: dict, reason: str) -> None:
        if order["status"] != "resting":
            return
        order.setdefault("cancel_requested_at", to_iso(self.clock()))
        order.setdefault("cancel_reason", reason)
        self.brokers[order["mode"]].cancel(order)
        self._sync(order)

    def can_still_fill(self, order: dict) -> bool:
        """A paper order is replayed late, but only up to its known end."""
        if order["mode"] == "live":
            return is_active(order)
        return is_active(order) and "cancel_requested_at" not in order and self.clock() < from_iso(order["expires_at"])

    def _place(self, record: dict, order: dict) -> None:
        if seconds_since(order["quote_requested_at"], self.clock()) > MAX_QUOTE_AGE_SECONDS:
            order["status"] = "done"  # never sent
            return
        self._apply(record, order, self.brokers[order["mode"]].place(order))

    def _apply(self, record: dict, order: dict, placement) -> None:
        order.update(placement.updates)
        if placement.outcome == "accepted":
            order["status"] = "resting"
            record.setdefault("placed_at", order["placed_at"])
            record["orders_placed"] += 1
        elif placement.outcome == "rejected":
            order["status"] = "done"
            record["last_problem"] = placement.reason
        else:
            order["last_error"] = placement.reason

    def _look_up(self, record: dict, order: dict) -> None:
        now = self.clock()
        last = self._looked_up_at.get(order["client_order_id"])
        if last and (now - last).total_seconds() < UNKNOWN_RETRY_SECONDS:
            return
        self._looked_up_at[order["client_order_id"]] = now
        self._apply(record, order, self.brokers[order["mode"]].recover(order))
        overdue = seconds_since(order["expires_at"], now) > UNCONFIRMED_AFTER_SECONDS
        if order["status"] == "submitting" and overdue:
            order["status"] = "unconfirmed"
            logger.error("a quote on %s has an unknown outcome; check the exchange by hand", order["ticker"])

    def _sync(self, order: dict) -> None:
        progress = self.brokers[order["mode"]].sync(order)
        order.update(progress.updates)
        if progress.done:
            order["status"] = "done"

    def _drop_unfilled(self, record: dict) -> None:
        """Keeps the record small: only orders that matter for exposure stay."""
        record["orders"] = [o for o in record["orders"] if is_active(o) or o["filled_count"] > 0]

    def _update_totals(self, record: dict) -> None:
        record["net_contracts"] = net_exposure(record)
        record["filled_count"] = round(sum(o["filled_count"] for o in record["orders"]), 4)
        record["fees_dollars"] = round(sum(o["fees_dollars"] for o in record["orders"]), 4)
