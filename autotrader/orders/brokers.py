"""The only place paper and live execution differ. Both take the same order
record and report placement, progress and cancellation the same way."""

import math
from dataclasses import dataclass, field
from datetime import timedelta

import requests

from autotrader.clients.kalshi import KalshiClient
from autotrader.orders.book import Book, parse_orderbook
from autotrader.orders.fees import is_known_fee_type, maker_fee_dollars
from autotrader.orders.paper_fill import simulate_fills
from autotrader.orders.timeutil import from_iso, to_iso, utc_now

PAPER_ACK_LATENCY_SECONDS = 1.0
# Public trades can be published late, so a paper order is finalized only after this.
PAPER_FINALIZE_GRACE_SECONDS = 15.0
# Statuses that prove the exchange did not accept the order. Anything else
# (timeouts, 5xx, duplicate client id) leaves the outcome unknown.
_REJECTION_STATUSES = {400, 401, 403, 404, 409, 410, 429}


@dataclass
class Placement:
    outcome: str  # "accepted" | "rejected" | "unknown"
    reason: str | None = None
    updates: dict = field(default_factory=dict)


@dataclass
class Progress:
    done: bool
    updates: dict = field(default_factory=dict)


def _merge_fills(previous: list[dict], current: list[dict], observed_at: str) -> list[dict]:
    """Keeps the first time each fill was observed."""
    seen = {fill["trade_id"]: fill.get("observed_at") for fill in previous}
    return [{**fill, "observed_at": seen.get(fill["trade_id"]) or observed_at} for fill in current]


class PaperBroker:
    def __init__(self, client: KalshiClient, clock=utc_now):
        self.client = client
        self.clock = clock

    def place(self, order: dict) -> Placement:
        book = parse_orderbook(self.client.get_orderbook(order["ticker"]))
        price = order["yes_price_cents"]
        side = order.get("book_side", "ask")
        if side not in ("ask", "bid"):
            raise ValueError("invalid book side")
        if (side == "ask" and book.best_bid is not None and price <= book.best_bid) or (
            side == "bid" and book.best_ask is not None and price >= book.best_ask
        ):
            return Placement("rejected", "post_only_would_cross")
        now = self.clock()
        return Placement(
            "accepted",
            updates={
                "placed_at": to_iso(now),
                "effective_at": to_iso(now + timedelta(seconds=PAPER_ACK_LATENCY_SECONDS)),
                "queue_ahead": book.ask_depth_at(price) if side == "ask" else book.bid_depth_at(price),
            },
        )

    def recover(self, order: dict) -> Placement:
        # A paper order exists only once its placement was saved.
        return Placement("rejected", "paper_placement_not_saved")

    def sync(self, order: dict) -> Progress:
        now = self.clock()
        start, expires = from_iso(order["effective_at"]), from_iso(order["expires_at"])
        end = min(expires, from_iso(order["cancel_requested_at"])) if order.get("cancel_requested_at") else expires
        trades = self.client.get_trades(order["ticker"], math.floor(start.timestamp()), math.ceil(end.timestamp()))
        fills = _merge_fills(
            order.get("fills", []),
            simulate_fills(trades, order["yes_price_cents"], order["contracts"], order["queue_ahead"], start, end, order.get("book_side", "ask")),
            to_iso(now),
        )
        filled = round(sum(fill["count"] for fill in fills), 2)
        done = filled >= order["contracts"] or now >= end + timedelta(seconds=PAPER_FINALIZE_GRACE_SECONDS)
        return Progress(
            done,
            {"fills": fills, "filled_count": filled, **self._estimated_fees(order, fills)},
        )

    def cancel(self, order: dict) -> None:
        """Nothing to send: the engine's cancel_requested_at bounds the replay."""

    def _estimated_fees(self, order: dict, fills: list[dict]) -> dict:
        fee_type, multiplier = order["fee_type"], order["fee_multiplier"]
        total = sum(maker_fee_dollars(fee_type, multiplier, f["count"], order["yes_price_cents"]) for f in fills)
        return {"fees_dollars": round(total, 4), "fee_type_assumed_taker": not is_known_fee_type(fee_type)}


def _status_code(error: Exception) -> int | None:
    response = getattr(error, "response", None)
    return response.status_code if response is not None else None


class LiveBroker:
    def __init__(self, client: KalshiClient, clock=utc_now):
        self.client = client
        self.clock = clock

    def place(self, order: dict) -> Placement:
        try:
            response = self.client.create_post_only_order(
                ticker=order["ticker"],
                book_side=order.get("book_side", "ask"),
                yes_price_cents=order["yes_price_cents"],
                count=order["contracts"],
                client_order_id=order["client_order_id"],
                expiration_ts=int(from_iso(order["expires_at"]).timestamp()),
            )
        except requests.HTTPError as error:
            body = error.response.text if error.response is not None else ""
            if _status_code(error) in _REJECTION_STATUSES and "order_already_exists" not in body:
                return Placement("rejected", f"order_rejected: {body[:200]}")
            return Placement("unknown", str(error)[:200])
        except requests.RequestException as error:
            return Placement("unknown", str(error)[:200])
        return Placement("accepted", updates={"order_id": response["order_id"], "placed_at": to_iso(self.clock())})

    def recover(self, order: dict) -> Placement:
        for existing in self.client.get_orders(order["ticker"]):
            if existing.get("client_order_id") == order["client_order_id"]:
                placed_at = existing.get("created_time") or to_iso(self.clock())
                return Placement("accepted", updates={"order_id": existing["order_id"], "placed_at": placed_at})
        return Placement("unknown", "order not found on the exchange")

    def sync(self, order: dict) -> Progress:
        remote = self.client.get_order(order["order_id"])
        filled = float(remote["fill_count_fp"])
        updates = {
            "filled_count": filled,
            "fees_dollars": float(remote["maker_fees_dollars"]) + float(remote["taker_fees_dollars"]),
        }
        if filled > order.get("filled_count", 0):
            updates["fills"] = _merge_fills(order.get("fills", []), self._exchange_fills(order), to_iso(self.clock()))
        return Progress(remote["status"] != "resting", updates)

    def cancel(self, order: dict) -> None:
        try:
            self.client.cancel_order(order["order_id"], order["ticker"])
        except requests.HTTPError as error:
            # 404: already filled, canceled or expired. 409: market closed or
            # paused. Either way the next read of the order says what happened.
            if _status_code(error) not in (404, 409):
                raise

    def _exchange_fills(self, order: dict) -> list[dict]:
        return [
            {"trade_id": f["fill_id"], "count": float(f["count_fp"]), "traded_at": f.get("created_time")}
            for f in self.client.get_fills(order["ticker"])
            if f["order_id"] == order["order_id"]
        ]
