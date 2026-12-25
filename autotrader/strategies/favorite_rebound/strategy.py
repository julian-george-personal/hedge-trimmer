"""Buy a fallen favorite after the first qualifying match-price move."""

import logging
from datetime import datetime

from autotrader.orders.book import parse_orderbook
from autotrader.orders.engine import ACTIVE_STATUSES, OrderEngine
from autotrader.orders.timeutil import from_iso, to_iso, utc_now
from autotrader.strategies.favorite_rebound.signal import first_signal, scheduled_start
from autotrader.strategies.map_one_fade.signal import _is_on_grid

logger = logging.getLogger("autotrader.favorite_rebound")
POLL_SECONDS = 30
MAX_SIGNAL_AGE_SECONDS = 90
MAX_QUOTE_AGE_SECONDS = 3
ORDER_LIFETIME_SECONDS = 600


def is_live_mode(config):
    return config.enabled and config.armed and config.selects("favorite_rebound") and config.favorite_rebound_live


class FavoriteReboundStrategy:
    name = "favorite_rebound"

    def __init__(self, client, store, series_ticker, clock=utc_now):
        self.client, self.store, self.series_ticker, self.clock = client, store, series_ticker, clock
        self.engine = OrderEngine(client, store, clock)
        self._known = None
        self._open = None
        self._polled_at: datetime | None = None
        self._logged_at: datetime | None = None

    def wants_entries(self, config):
        return config.enabled and config.selects(self.name)

    def _load(self):
        if self._open is None:
            records = self.store.list_signals(self.name)
            self._known = {r["event_ticker"] for r in records}
            self._open = {r["event_ticker"]: r for r in records if r["status"] in ("pending", *ACTIVE_STATUSES)}

    def discover(self, config, run_scan):
        now = self.clock()
        if self._polled_at and (now - self._polled_at).total_seconds() < POLL_SECONDS:
            return
        self._polled_at = now
        self._load()
        markets = self.client.open_markets(self.series_ticker)
        events = sorted({m["event_ticker"] for m in markets})
        if self._logged_at is None or (now - self._logged_at).total_seconds() >= 300:
            logger.info("watching: mode=%s open_events=%d matches_recorded=%d open_records=%d",
                        "live" if is_live_mode(config) else "paper", len(events), len(self._known), len(self._open))
            self._logged_at = now
        for event in events:
            if event in self._known:
                continue
            try:
                self._inspect(event, now, config)
            except Exception:
                logger.exception("could not inspect favorite rebound for %s", event)

    def _inspect(self, event, now, config):
        start = scheduled_start(event)
        end = int(now.timestamp()) // 60 * 60
        if end < start or end > start + 180 * 60:
            return
        candles = self.client.event_candlesticks(self.series_ticker, event, start - 300, end)
        if len(candles) != 2:
            return
        signal = first_signal(candles, start, end)
        if signal is None:
            return
        reason = None
        if not signal.eligible:
            reason = "first_move_not_favorite_drop"
        elif now.timestamp() - signal.at > MAX_SIGNAL_AGE_SECONDS:
            reason = "signal_received_too_late"
        record = {
            "strategy": self.name, "event_ticker": event, "ticker": signal.ticker,
            "status": "missed" if reason else "pending", "mode": "live" if is_live_mode(config) else "paper",
            "signal_at": signal.at, "signal_bid_cents": signal.bid, "signal_ask_cents": signal.ask,
            "previous_mid_cents": signal.previous_mid, "move_cents": signal.move, "volume": signal.volume,
            "miss_reason": reason, "data_gaps": [],
        }
        if self.store.create_signal(record) and not reason:
            self._open[event] = record
        self._known.add(event)

    def manage(self, config):
        self._load()
        failed = False
        for event, record in list(self._open.items()):
            try:
                if record["status"] == "pending":
                    self._evaluate(record, config)
                else:
                    keep = is_live_mode(config) if record["mode"] == "live" else self.wants_entries(config)
                    self.engine.advance(record, keep_resting=keep)
            except Exception:
                logger.exception("error handling favorite rebound for %s", event)
                failed = True
                continue
            if record["status"] not in ("pending", *ACTIVE_STATUSES):
                del self._open[event]
        if failed:
            self._open = None

    def _miss(self, record, reason):
        record.update(status="missed", miss_reason=reason, missed_at=to_iso(self.clock()))
        self.store.save_signal(record, expected_status="pending")

    def _evaluate(self, record, config):
        if not self.wants_entries(config) or (record["mode"] == "live" and not is_live_mode(config)):
            return self._miss(record, "trader_stopped_or_disarmed")
        if self.clock().timestamp() - record["signal_at"] > MAX_SIGNAL_AGE_SECONDS:
            return self._miss(record, "signal_received_too_late")
        if record["mode"] == "live" and self.store.get_position(record["event_ticker"]) is not None:
            return self._miss(record, "already_positioned_by_another_strategy")
        market = self.client.get_market(record["ticker"])
        status = self.client.get_exchange_status()
        if not status.get("exchange_active") or not status.get("trading_active"):
            return self._miss(record, "exchange_paused")
        if market.get("status") != "active" or market.get("result") or from_iso(market["close_time"]) <= self.clock():
            return self._miss(record, "market_not_active")
        event = self.client.get_event(record["event_ticker"])
        series = self.client.get_series(self.series_ticker)
        fee_type = event.get("fee_type_override") or series["fee_type"]
        multiplier = event.get("fee_multiplier_override")
        requested = self.clock()
        book = parse_orderbook(self.client.get_orderbook(record["ticker"]))
        bid, ask = book.best_bid, book.best_ask
        if bid is None or ask is None or not (0 < bid < ask < 100 and 4 <= ask - bid <= 10):
            return self._miss(record, "invalid_current_quote")
        if (bid + ask) / 2 <= 50 or (bid + ask) / 2 - record["previous_mid_cents"] > -20:
            return self._miss(record, "move_no_longer_qualifies")
        price = bid + 1
        if price != int(price) or price >= ask or not _is_on_grid(int(price), market["price_ranges"]):
            return self._miss(record, "price_not_on_market_grid")
        contracts = int(config.bet_per_match_dollars * 100 // price)
        if contracts < 1:
            return self._miss(record, "bet_too_small")
        if (self.clock() - requested).total_seconds() > MAX_QUOTE_AGE_SECONDS:
            return self._miss(record, "stale_quote")
        record.update(book_side="bid", yes_price_cents=int(price), contracts=contracts,
                      fee_type=fee_type, fee_multiplier=float(series["fee_multiplier"] if multiplier is None else multiplier),
                      yes_bid_cents=bid, yes_ask_cents=ask, quote_received_at=to_iso(self.clock()))
        self.engine.submit(record, ORDER_LIFETIME_SECONDS)
