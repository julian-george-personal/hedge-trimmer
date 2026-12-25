"""Lifecycle of one post-only, hold-to-settlement order, shared by any
strategy. The record is saved before anything is sent, and every status change
is a compare-and-set, so restarts and duplicate events can't place twice.

pending -> submitting -> resting -> holding -> settled
           (or missed)            (or unfilled)
"""

import logging
import uuid
from datetime import datetime, timedelta

from autotrader.orders.brokers import LiveBroker, PaperBroker
from autotrader.orders.tape import TapeRecorder
from autotrader.orders.timeutil import from_iso, seconds_since, to_iso, utc_now

logger = logging.getLogger("autotrader.orders")

ACTIVE_STATUSES = ("submitting", "resting", "holding", "unconfirmed")
SYNC_INTERVAL_SECONDS = 2
SETTLEMENT_INTERVAL_SECONDS = 60
# How long past expiry an unconfirmable live order is given before it is flagged for review.
UNCONFIRMED_AFTER_SECONDS = 120
POLL_GAP_SECONDS = 30


def _yes_settlement_value(market: dict) -> float | None:
    """What one YES contract paid, once the market is finalized."""
    if market.get("status") != "finalized":
        return None
    value = market.get("settlement_value_dollars")
    if value not in (None, ""):
        return float(value)
    return {"yes": 1.0, "no": 0.0}.get(market.get("result"))


def net_pnl_dollars(order: dict, yes_value: float) -> float:
    if order.get("book_side", "ask") == "bid":
        return round(order["filled_count"] * (yes_value - order["yes_price_cents"] / 100) - order.get("fees_dollars", 0), 4)
    cost = (100 - order["yes_price_cents"]) / 100
    return round(order["filled_count"] * (1 - yes_value - cost) - order.get("fees_dollars", 0), 4)


class OrderEngine:
    def __init__(self, client, store, clock=utc_now):
        self.client = client
        self.store = store
        self.clock = clock
        self.brokers = {"paper": PaperBroker(client, clock), "live": LiveBroker(client, clock)}
        self.tape = TapeRecorder(client, store, clock)
        self._last_checked: dict[tuple[str, str], datetime] = {}

    def submit(self, order: dict, lifetime_seconds: float) -> None:
        """Takes a "pending" record carrying ticker, yes_price_cents, contracts and mode."""
        if order["mode"] == "live" and not self.store.claim_live_event(order["event_ticker"], order["strategy"]):
            order.update(status="missed", miss_reason="match_claimed_by_another_live_strategy")
            self.store.save_signal(order, expected_status="pending")
            return
        now = self.clock()
        order.update(
            status="submitting",
            client_order_id=str(uuid.uuid4()),
            submitted_at=to_iso(now),
            expires_at=to_iso(now + timedelta(seconds=lifetime_seconds)),
            filled_count=0,
        )
        if not self.store.save_signal(order, expected_status="pending"):
            raise RuntimeError(f"{order['event_ticker']} was changed by another writer; not ordering")
        self._apply_placement(order, self.brokers[order["mode"]].place(order))

    def advance(self, order: dict, keep_resting: bool) -> None:
        """keep_resting=False cancels a resting order (trader stopped or disarmed)."""
        status = order["status"]
        interval = SETTLEMENT_INTERVAL_SECONDS if status in ("holding", "unconfirmed") else SYNC_INTERVAL_SECONDS
        if not self._is_due(order, interval):
            return
        if status in ("submitting", "unconfirmed"):
            self._recover(order)
        elif status == "resting":
            self._manage_resting(order, keep_resting)
        elif status == "holding":
            self._settle(order)

    def _is_due(self, order: dict, interval: float) -> bool:
        key = (order["event_ticker"], order["status"])
        now = self.clock()
        last = self._last_checked.get(key)
        if last and (now - last).total_seconds() < interval:
            return False
        self._last_checked[key] = now
        return True

    def _apply_placement(self, order: dict, placement) -> None:
        previous = order["status"]
        order.update(placement.updates)
        if placement.outcome == "accepted":
            order["status"] = "resting"
        elif placement.outcome == "rejected":
            order.update(status="missed", miss_reason=placement.reason)
        else:
            order["last_error"] = placement.reason
        self.store.save_signal(order, expected_status=previous)
        logger.info("%s order %s: %s %s", order["mode"], order["event_ticker"], order["status"], placement.reason or "")

    def _recover(self, order: dict) -> None:
        placement = self.brokers[order["mode"]].recover(order)
        overdue = seconds_since(order["expires_at"], self.clock()) > UNCONFIRMED_AFTER_SECONDS
        if placement.outcome == "unknown" and overdue and order["status"] == "submitting":
            order.update(status="unconfirmed", last_error=placement.reason)
            self.store.save_signal(order, expected_status="submitting")
            logger.error("order for %s has an unknown outcome; check the exchange by hand", order["event_ticker"])
        elif placement.outcome != "unknown":
            self._apply_placement(order, placement)

    def _cancel_reason(self, order: dict, keep_resting: bool) -> str | None:
        if self.clock() >= from_iso(order["expires_at"]):
            return "expired"
        if not keep_resting:
            return "trader_stopped_or_disarmed"
        market = self.client.get_market(order["ticker"])
        if market.get("status") != "active" or market.get("result"):
            return "market_no_longer_active"
        return None

    def _note_poll_gap(self, order: dict, now: datetime) -> None:
        since = order.get("last_synced_at") or order.get("placed_at")
        if since and seconds_since(since, now) > POLL_GAP_SECONDS:
            order.setdefault("data_gaps", []).append(f"order not observed from {since} to {to_iso(now)}")
        order["last_synced_at"] = to_iso(now)

    def _manage_resting(self, order: dict, keep_resting: bool) -> None:
        broker = self.brokers[order["mode"]]
        now = self.clock()
        self._note_poll_gap(order, now)
        if not order.get("cancel_requested_at"):
            reason = self._cancel_reason(order, keep_resting)
            if reason:
                order.update(cancel_requested_at=to_iso(now), cancel_reason=reason)
        self.tape.record(order)
        if order.get("cancel_requested_at"):
            broker.cancel(order)
        progress = broker.sync(order)
        order.update(progress.updates)
        if progress.done:
            self._close_order(order, now)
        self.store.save_signal(order, expected_status="resting")

    def _close_order(self, order: dict, now: datetime) -> None:
        order["order_done_at"] = to_iso(now)
        order["status"] = "holding" if order["filled_count"] > 0 else "unfilled"

    def _settle(self, order: dict) -> None:
        market = self.client.get_market(order["ticker"])
        yes_value = _yes_settlement_value(market)
        if yes_value is None:
            return
        order.update(
            status="settled",
            settled_observed_at=to_iso(self.clock()),
            exchange_settled_at=market.get("settlement_ts"),
            market_result=market.get("result"),
            pnl_dollars=net_pnl_dollars(order, yes_value),
        )
        self.store.save_signal(order, expected_status="holding")
