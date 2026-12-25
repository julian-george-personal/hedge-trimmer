"""Buy a fallen favorite after the first qualifying match-price move."""

import logging
from datetime import datetime

from autotrader.orders.book import parse_orderbook
from autotrader.orders.market import MAX_QUOTE_AGE_SECONDS, fee_terms, is_on_grid, tradability_problem
from autotrader.orders.signals import SignalOrders
from autotrader.orders.timeutil import to_iso, utc_now
from autotrader.storage.config import ReboundSettings
from autotrader.strategies.favorite_rebound.signal import first_signal, scheduled_start

logger = logging.getLogger("autotrader.favorite_rebound")
POLL_SECONDS = 30


class FavoriteReboundStrategy:
    name = "favorite_rebound"

    def __init__(self, client, store, series_ticker, clock=utc_now):
        self.client, self.store, self.series_ticker, self.clock = client, store, series_ticker, clock
        self.orders = SignalOrders(self.name, client, store, clock)
        self._polled_at: datetime | None = None
        self._logged_at: datetime | None = None

    def wants_entries(self, config: ReboundSettings):
        return config.enabled

    def discover(self, config: ReboundSettings, run_scan):
        now = self.clock()
        if self._polled_at and (now - self._polled_at).total_seconds() < POLL_SECONDS:
            return
        self._polled_at = now
        self.orders.load()
        markets = self.client.open_markets(self.series_ticker)
        events = sorted({m["event_ticker"] for m in markets})
        if self._logged_at is None or (now - self._logged_at).total_seconds() >= 300:
            logger.info("watching: mode=%s open_events=%d matches_recorded=%d open_records=%d",
                        config.mode, len(events), len(self.orders.known), len(self.orders.open))
            self._logged_at = now
        for event in events:
            if event in self.orders.known:
                continue
            try:
                self._inspect(event, now, config)
            except Exception:
                logger.exception("could not inspect favorite rebound for %s", event)

    def _inspect(self, event, now, config: ReboundSettings):
        start = scheduled_start(event)
        end = int(now.timestamp()) // 60 * 60
        if end < start or end > start + config.watch_minutes * 60:
            return
        candles = self.client.event_candlesticks(self.series_ticker, event, start - config.lookback_minutes * 60, end)
        if len(candles) != 2:
            return
        signal = first_signal(candles, start, end, config)
        if signal is None:
            return
        reason = None
        if not signal.eligible(config):
            reason = "first_move_not_favorite_drop"
        elif now.timestamp() - signal.at > config.max_signal_age_seconds:
            reason = "signal_received_too_late"
        record = {
            "strategy": self.name, "event_ticker": event, "ticker": signal.ticker,
            "status": "missed" if reason else "pending", "mode": config.mode,
            "signal_at": signal.at, "signal_bid_cents": signal.bid, "signal_ask_cents": signal.ask,
            "previous_mid_cents": signal.previous_mid, "move_cents": signal.move, "volume": signal.volume,
            "miss_reason": reason, "data_gaps": [],
        }
        self.orders.create(record)

    def manage(self, config: ReboundSettings):
        self.orders.manage(config.mode, lambda record: self._evaluate(record, config))

    def _evaluate(self, record, config: ReboundSettings):
        if self.clock().timestamp() - record["signal_at"] > config.max_signal_age_seconds:
            return self.orders.miss(record, "signal_received_too_late")
        if record["mode"] == "live" and self.store.get_position(record["event_ticker"]) is not None:
            return self.orders.miss(record, "already_positioned_by_another_strategy")
        market = self.client.get_market(record["ticker"])
        problem = tradability_problem(self.client, market, self.clock)
        if problem:
            return self.orders.miss(record, problem)
        fees = fee_terms(self.client, self.series_ticker, record["event_ticker"])
        requested = self.clock()
        book = parse_orderbook(self.client.get_orderbook(record["ticker"]))
        bid, ask = book.best_bid, book.best_ask
        if bid is None or ask is None or not (0 < bid < ask < 100 and config.min_spread_cents <= ask - bid <= config.max_spread_cents):
            return self.orders.miss(record, "invalid_current_quote")
        if (bid + ask) / 2 <= config.favorite_midpoint_cents or (bid + ask) / 2 - record["previous_mid_cents"] > -config.move_cents:
            return self.orders.miss(record, "move_no_longer_qualifies")
        price = bid + 1
        if price != int(price) or price >= ask or not is_on_grid(int(price), market["price_ranges"]):
            return self.orders.miss(record, "price_not_on_market_grid")
        contracts = int(config.bet_per_match_dollars * 100 // price)
        if contracts < 1:
            return self.orders.miss(record, "bet_too_small")
        if (self.clock() - requested).total_seconds() > MAX_QUOTE_AGE_SECONDS:
            return self.orders.miss(record, "stale_quote")
        record.update(book_side="bid", yes_price_cents=int(price), contracts=contracts,
                      **fees,
                      yes_bid_cents=bid, yes_ask_cents=ask, quote_received_at=to_iso(self.clock()))
        self.orders.engine.submit(record, config.order_lifetime_seconds)
