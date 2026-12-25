import base64
import logging
import time
import uuid

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

logger = logging.getLogger("autotrader.clients.kalshi")

BASE_URL = "https://api.elections.kalshi.com/trade-api/v2"
API_PREFIX = "/trade-api/v2"
REQUEST_TIMEOUT_SECONDS = 30


def _raise_for_status_with_body(resp: requests.Response) -> None:
    """requests.HTTPError's default message omits the response body, which
    is where Kalshi puts the actual rejection reason (bad field name,
    insufficient balance, market closed, etc) — critical for diagnosing
    order-placement failures, especially since this order schema hasn't
    been verified field-for-field against live docs yet."""
    if resp.ok:
        return
    logger.error("Kalshi API error %s %s -> %s: %s", resp.request.method, resp.request.url, resp.status_code, resp.text)
    resp.raise_for_status()

# Kalshi deprecated /portfolio/orders (returns 410 deprecated_v1_order_endpoint
# as of 2026-08) in favor of /portfolio/events/orders: a single bid/ask order
# book scoped to the YES leg, fixed-point-decimal count/price strings, and
# required time_in_force/self_trade_prevention_type fields. See create_order.


class KalshiClient:
    """Standalone signed Kalshi client for the autotrader service. Deliberately
    not shared with ingestion.clients.kalshi — see autotrader's package docs
    for why this service keeps its own copy of every external client."""

    def __init__(self, key_id: str, private_key_pem: str, base_url: str = BASE_URL):
        self.key_id = key_id
        self.private_key = serialization.load_pem_private_key(private_key_pem.encode("utf-8"), password=None)
        self.base_url = base_url
        self.session = requests.Session()

    def _auth_headers(self, method: str, path: str) -> dict:
        timestamp_ms = str(int(time.time() * 1000))
        message = f"{timestamp_ms}{method}{path}".encode("utf-8")
        signature = self.private_key.sign(
            message,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH),
            hashes.SHA256(),
        )
        return {
            "KALSHI-ACCESS-KEY": self.key_id,
            "KALSHI-ACCESS-SIGNATURE": base64.b64encode(signature).decode("utf-8"),
            "KALSHI-ACCESS-TIMESTAMP": timestamp_ms,
        }

    def get(self, path: str, params: dict | None = None) -> dict:
        headers = self._auth_headers("GET", API_PREFIX + path)
        resp = self.session.get(self.base_url + path, headers=headers, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
        _raise_for_status_with_body(resp)
        return resp.json()

    def post(self, path: str, body: dict) -> dict:
        logger.info("POST %s: %s", path, body)
        headers = self._auth_headers("POST", API_PREFIX + path)
        resp = self.session.post(self.base_url + path, headers=headers, json=body, timeout=REQUEST_TIMEOUT_SECONDS)
        _raise_for_status_with_body(resp)
        return resp.json()

    def delete(self, path: str, params: dict | None = None) -> dict:
        headers = self._auth_headers("DELETE", API_PREFIX + path)
        resp = self.session.delete(self.base_url + path, headers=headers, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
        _raise_for_status_with_body(resp)
        return resp.json() if resp.content else {}

    def _get_all(self, path: str, key: str, params: dict) -> list[dict]:
        items: list[dict] = []
        cursor = None
        while True:
            resp = self.get(path, params={**params, **({"cursor": cursor} if cursor else {})})
            page = resp.get(key) or []
            items.extend(page)
            cursor = resp.get("cursor")
            if not cursor or not page:
                return items

    def open_markets(self, series_ticker: str) -> list[dict]:
        return self._get_all("/markets", "markets", {"series_ticker": series_ticker, "status": "open", "limit": 1000})

    def event_markets(self, event_ticker: str) -> list[dict]:
        return self._get_all("/markets", "markets", {"event_ticker": event_ticker, "limit": 100})

    def get_event(self, event_ticker: str) -> dict:
        return self.get(f"/events/{event_ticker}")["event"]

    def event_candlesticks(self, series_ticker: str, event_ticker: str, start: int, end: int) -> dict[str, list[dict]]:
        data = self.get(f"/series/{series_ticker}/events/{event_ticker}/candlesticks", params={
            "start_ts": start, "end_ts": end, "period_interval": 1,
        })
        if data.get("adjusted_end_ts", end) < end or len(data["market_tickers"]) != len(data["market_candlesticks"]):
            raise ValueError("incomplete event candlesticks")
        return dict(zip(data["market_tickers"], data["market_candlesticks"]))

    def get_series(self, series_ticker: str) -> dict:
        return self.get(f"/series/{series_ticker}")["series"]

    def get_orderbook(self, ticker: str) -> dict:
        return self.get(f"/markets/{ticker}/orderbook")

    def get_trades(self, ticker: str, min_ts: int, max_ts: int) -> list[dict]:
        params = {"ticker": ticker, "min_ts": min_ts, "max_ts": max_ts, "limit": 1000}
        return self._get_all("/markets/trades", "trades", params)

    def get_exchange_status(self) -> dict:
        return self.get("/exchange/status")

    def get_milestones(self, event_ticker: str) -> list[dict]:
        return self._get_all("/milestones", "milestones", {"related_event_ticker": event_ticker, "limit": 20})

    def get_live_data_batch(self, milestone_ids: list[str]) -> list[dict]:
        return self.get("/live_data/batch", params={"milestone_ids": milestone_ids})["live_datas"]

    def get_orders(self, ticker: str) -> list[dict]:
        return self._get_all("/portfolio/orders", "orders", {"ticker": ticker, "limit": 200})

    def get_fills(self, ticker: str) -> list[dict]:
        return self._get_all("/portfolio/fills", "fills", {"ticker": ticker, "limit": 200})

    def get_market(self, ticker: str) -> dict:
        return self.get(f"/markets/{ticker}")["market"]

    def get_balance_cents(self) -> int:
        return self.get("/portfolio/balance")["balance"]

    def get_positions(self) -> list[dict]:
        return self.get("/portfolio/positions").get("market_positions", [])

    def get_order(self, order_id: str) -> dict:
        return self.get(f"/portfolio/orders/{order_id}")["order"]

    def cancel_order(self, order_id: str, ticker: str) -> dict:
        # The ticker lets Kalshi route the cancel to the exchange shard holding the order.
        return self.delete(f"/portfolio/events/orders/{order_id}", params={"market_ticker": ticker})

    def create_post_only_order(
        self, ticker: str, book_side: str, yes_price_cents: int, count: int, client_order_id: str, expiration_ts: int
    ) -> dict:
        """A resting-only limit order: rejected instead of taking liquidity,
        expired by the exchange at expiration_ts, canceled if trading pauses."""
        return self.post(
            "/portfolio/events/orders",
            {
                "ticker": ticker,
                "client_order_id": client_order_id,
                "side": book_side,
                "count": f"{count:.2f}",
                "price": f"{yes_price_cents / 100:.2f}",
                "time_in_force": "good_till_canceled",
                "expiration_time": expiration_ts,
                "post_only": True,
                "cancel_order_on_pause": True,
                "self_trade_prevention_type": "taker_at_cross",
            },
        )

    def create_order(
        self,
        ticker: str,
        side: str,
        action: str,
        count: int,
        order_type: str,
        price_cents: int | None = None,
    ) -> dict:
        """side: "yes"|"no". action: "buy"|"sell". order_type: "limit"|"market".
        price_cents (1-99, in terms of `side`'s own price) is required for
        limit orders; ignored for market orders, which use an
        immediate-or-cancel order at the marketable extreme instead, since
        v2 has no bare "market order" type.

        v2's order book only has a YES-leg bid/ask, so side+action is
        translated: buying/selling NO becomes the opposite book side at the
        complementary price (100 - price_cents)."""
        book_side = "bid" if action == "buy" else "ask"
        if side == "no":
            book_side = "ask" if book_side == "bid" else "bid"

        if order_type == "limit":
            yes_price_cents = price_cents if side == "yes" else 100 - price_cents
            time_in_force = "good_till_canceled"
        else:
            yes_price_cents = 99 if book_side == "bid" else 1
            time_in_force = "immediate_or_cancel"

        body = {
            "ticker": ticker,
            "client_order_id": str(uuid.uuid4()),
            "side": book_side,
            "count": f"{count:.2f}",
            "price": f"{yes_price_cents / 100:.2f}",
            "time_in_force": time_in_force,
            "self_trade_prevention_type": "taker_at_cross",
        }
        return self.post("/portfolio/events/orders", body)
