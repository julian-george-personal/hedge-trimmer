"""After map one of a CS2 best-of-three, buy NO on the map-one loser's
full-match market, once per match, and hold to settlement."""

import logging
from datetime import datetime

from autotrader.orders.book import Book, parse_orderbook
from autotrader.orders.engine import ACTIVE_STATUSES, OrderEngine
from autotrader.orders.timeutil import from_iso, seconds_since, to_iso, utc_now
from autotrader.storage.config import TradingConfig
from autotrader.strategies.map_one_fade.feed import MapOneResult, ResultFeed
from autotrader.strategies.map_one_fade.signal import MapOneOutcome, competitor_id, match_loser_market, price_order

logger = logging.getLogger("autotrader.map_one_fade")

RESULT_POLL_SECONDS = 3
EVENTS_REFRESH_SECONDS = 30
MAX_QUOTE_AGE_SECONDS = 3


HEARTBEAT_SECONDS = 300


def is_running(config: TradingConfig) -> bool:
    """Selected on the dashboard and started."""
    return config.enabled and config.strategy == MapOneFadeStrategy.name


def is_live_mode(config: TradingConfig) -> bool:
    return is_running(config) and config.armed and config.map_fade_live


def _keeps_trading(record: dict, config: TradingConfig) -> bool:
    if record["mode"] == "live":
        return is_live_mode(config)
    return config.map_fade_collect_paper or is_running(config)


class MapOneFadeStrategy:
    name = "map_one_fade"

    def __init__(self, client, store, feed: ResultFeed, series_ticker: str, clock=utc_now):
        self.client = client
        self.store = store
        self.feed = feed
        self.series_ticker = series_ticker
        self.clock = clock
        self.engine = OrderEngine(client, store, clock)
        self._events: list[str] = []
        self._events_fetched_at: datetime | None = None
        self._polled_at: datetime | None = None
        self._known: set[str] | None = None
        self._logged_at: datetime | None = None
        self._longest_poll_gap = 0.0
        self._noted_gaps: set[tuple[str, str]] = set()
        # Records that can still change; None until loaded from the store.
        self._open: dict[str, dict] | None = None

    # -- discovery ---------------------------------------------------------

    def wants_entries(self, config: TradingConfig) -> bool:
        return config.strategy == self.name or config.map_fade_collect_paper

    def discover(self, config: TradingConfig, run_scan: bool) -> None:
        now = self.clock()
        if self._polled_at and (now - self._polled_at).total_seconds() < RESULT_POLL_SECONDS:
            return
        if self._polled_at:
            self._longest_poll_gap = max(self._longest_poll_gap, (now - self._polled_at).total_seconds())
        self._polled_at = now
        self._load()
        self._refresh_events(now)
        results, problems = self.feed.poll([e for e in self._events if e not in self._known])
        for problem in problems:
            self._note_gap(problem.event_ticker, problem.reason)
        for result in results:
            self._open_signal(result, config)
        self._log_heartbeat(now, config)

    def _log_heartbeat(self, now: datetime, config: TradingConfig) -> None:
        """Shows in the logs that the strategy is alive between signals."""
        if self._logged_at and (now - self._logged_at).total_seconds() < HEARTBEAT_SECONDS:
            return
        self._logged_at = now
        logger.info(
            "watching: mode=%s open_events=%d matches_recorded=%d open_records=%d longest_poll_gap=%.0fs %s",
            "live" if is_live_mode(config) else "paper",
            len(self._events), len(self._known), len(self._open), self._longest_poll_gap, self.feed.describe(),
        )
        self._longest_poll_gap = 0.0

    def _refresh_events(self, now: datetime) -> None:
        if self._events_fetched_at and (now - self._events_fetched_at).total_seconds() < EVENTS_REFRESH_SECONDS:
            return
        markets = self.client.open_markets(self.series_ticker)
        self._events = sorted({market["event_ticker"] for market in markets})
        self._events_fetched_at = now

    def _note_gap(self, event_ticker: str, reason: str) -> None:
        if (event_ticker, reason) not in self._noted_gaps:
            self.store.record_gap(self.name, event_ticker, reason, to_iso(self.clock()))
            self._noted_gaps.add((event_ticker, reason))
            logger.info("missing data for %s: %s", event_ticker, reason)

    def _load(self) -> None:
        if self._open is not None:
            return
        records = self.store.list_signals(self.name)
        self._known = {record["event_ticker"] for record in records}
        self._open = {r["event_ticker"]: r for r in records if r["status"] in ("pending", *ACTIVE_STATUSES)}

    def _open_signal(self, result: MapOneResult, config: TradingConfig) -> None:
        """One record per match: a second observation of a result does nothing."""
        if result.event_ticker in self._known:
            return
        outcome = result.outcome
        record = {
            "strategy": self.name,
            "event_ticker": result.event_ticker,
            "match_title": result.match_title,
            "status": "pending",
            "mode": "live" if is_live_mode(config) else "paper",
            "milestone_id": result.milestone_id,
            "result_source": result.source,
            "winner_competitor_id": outcome.winner_id,
            "loser_competitor_id": outcome.loser_id,
            "map_name": outcome.map_name,
            "map_end_at": outcome.map_end_at,
            "result_received_at": result.received_at,
            "previous_poll_at": result.previous_poll_at,
            "data_gaps": [],
        }
        age = (from_iso(result.received_at) - from_iso(outcome.map_end_at)).total_seconds()
        if age > config.map_fade_max_result_age_seconds:
            record.update(status="missed", miss_reason="result_received_too_late")
        if self.store.create_signal(record):
            logger.info("map one result for %s received %.0fs after map end", result.event_ticker, age)
            if record["status"] == "pending":
                self._open[result.event_ticker] = record
        self._known.add(result.event_ticker)

    # -- management --------------------------------------------------------

    def manage(self, config: TradingConfig) -> None:
        self._load()
        failed = False
        for event_ticker, record in list(self._open.items()):
            try:
                if record["status"] == "pending":
                    self._evaluate(record, config)
                else:
                    self.engine.advance(record, keep_resting=_keeps_trading(record, config))
            except Exception:
                logger.exception("error handling %s", event_ticker)
                failed = True
                continue
            if record["status"] not in ("pending", *ACTIVE_STATUSES):
                del self._open[event_ticker]
        if failed:
            self._open = None  # reload: memory may no longer match the store

    def _miss(self, record: dict, reason: str) -> None:
        record.update(status="missed", miss_reason=reason, missed_at=to_iso(self.clock()))
        self.store.save_signal(record, expected_status="pending")
        logger.info("missed %s: %s", record["event_ticker"], reason)

    def _evaluate(self, record: dict, config: TradingConfig) -> None:
        """Retries transient problems until the signal window closes."""
        if not _keeps_trading(record, config):
            return self._miss(record, "trader_stopped_or_disarmed")
        if seconds_since(record["result_received_at"], self.clock()) > config.map_fade_signal_window_seconds:
            return self._miss(record, record.get("last_problem", "signal_window_elapsed"))
        # A paper order adds no exposure, so only real ones defer to another strategy.
        if record["mode"] == "live" and self.store.get_position(record["event_ticker"]) is not None:
            return self._miss(record, "already_positioned_by_another_strategy")
        problem = self._try_order(record, config)
        if problem:
            record["last_problem"] = problem
            self.store.save_signal(record, expected_status="pending")

    def _try_order(self, record: dict, config: TradingConfig) -> str | None:
        """Submits the order, or returns why it can't be submitted yet."""
        outcome = MapOneOutcome(
            record["winner_competitor_id"], record["loser_competitor_id"], record["map_end_at"], record["map_name"]
        )
        market = match_loser_market(self.client.event_markets(record["event_ticker"]), outcome)
        if market is None:
            return "ambiguous_market_match"
        problem = self._tradability_problem(market) or self._conflict_problem(record)
        if problem:
            return problem
        fee_terms = self._fee_terms(record["event_ticker"])

        # The quote is fetched last so nothing slow sits between it and the order.
        requested_at = self.clock()
        book = parse_orderbook(self.client.get_orderbook(market["ticker"]))
        received_at = self.clock()
        self._capture_book(record["event_ticker"], market["ticker"], book, received_at)
        quote = price_order(book, market["price_ranges"], config.map_fade_min_spread_cents)
        record.update(
            ticker=market["ticker"], team_name=market.get("yes_sub_title"),
            quote_requested_at=to_iso(requested_at), quote_received_at=to_iso(received_at),
            yes_bid_cents=book.best_bid, yes_ask_cents=book.best_ask,
        )
        if quote.problem:
            return quote.problem
        contracts = int(config.bet_per_match_dollars * 100 // (100 - quote.yes_price_cents))
        if contracts < 1:
            return "bet_too_small"
        if (self.clock() - requested_at).total_seconds() > MAX_QUOTE_AGE_SECONDS:
            return "stale_quote"
        record.update(
            fee_terms, yes_price_cents=quote.yes_price_cents, no_price_cents=100 - quote.yes_price_cents,
            contracts=contracts, order_eligible_at=to_iso(self.clock()),
        )
        self.engine.submit(record, config.map_fade_order_lifetime_seconds)
        return None

    def _tradability_problem(self, market: dict) -> str | None:
        status = self.client.get_exchange_status()
        if not (status.get("exchange_active") and status.get("trading_active")):
            return "exchange_paused"
        if market.get("status") != "active" or market.get("result"):
            return "market_not_active"
        if from_iso(market["close_time"]) <= self.clock():
            return "market_closed"
        return None

    def _conflict_problem(self, record: dict) -> str | None:
        """Kalshi's own map-one market, if already decided, must agree."""
        map_event = record["event_ticker"].replace("GAME-", "MAP-", 1) + "-1"
        for market in self.client.event_markets(map_event):
            if competitor_id(market) == record["loser_competitor_id"] and market.get("result") == "yes":
                return "result_conflicts_with_map_market"
        return None

    def _fee_terms(self, event_ticker: str) -> dict:
        event = self.client.get_event(event_ticker)
        series = self.client.get_series(self.series_ticker)
        fee_type = event.get("fee_type_override") or series["fee_type"]
        multiplier = event.get("fee_multiplier_override")
        return {"fee_type": fee_type, "fee_multiplier": float(series["fee_multiplier"] if multiplier is None else multiplier)}

    def _capture_book(self, event_ticker: str, ticker: str, book: Book, observed_at: datetime) -> None:
        self.store.put_tape(event_ticker, to_iso(observed_at), {"ticker": ticker, **book.top_levels()})
