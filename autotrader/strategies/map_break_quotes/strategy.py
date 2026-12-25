"""Between maps one and two of a CS2 best-of-three, quote both sides of the
three markets that are the same bet on map two, as one shared position."""

import copy
import logging
from datetime import datetime

from autotrader.orders.book import parse_orderbook
from autotrader.orders.engine import net_pnl_dollars, yes_settlement_value
from autotrader.orders.fees import maker_fee_dollars
from autotrader.orders.market import exchange_problem, fee_terms, market_problem
from autotrader.orders.timeutil import from_iso, seconds_since, to_iso, utc_now
from autotrader.storage.config import BreakQuoteSettings
from autotrader.strategies.map_break_quotes.break_watch import BreakWatch
from autotrader.strategies.map_break_quotes.quotes import (
    UNKNOWN,
    QuoteOrders,
    is_active,
    net_exposure,
    remaining_change,
)
from autotrader.strategies.map_break_quotes.signal import (
    SideMarket,
    decider_sides,
    exposure_change,
    first_quote_at,
    is_allowed,
    map_event_ticker,
    map_two_sides,
    quote_prices,
    slot_end,
    slot_number,
    total_maps_event_ticker,
)
from autotrader.strategies.map_one_fade.feed import MapOneResult, ResultFeed
from autotrader.strategies.map_one_fade.signal import competitor_id

logger = logging.getLogger("autotrader.map_break_quotes")

RESULT_POLL_SECONDS = 3
EVENTS_REFRESH_SECONDS = 30
HEARTBEAT_SECONDS = 300
ORDER_CHECK_SECONDS = 2  # every resting quote costs one request per check
SETTLEMENT_INTERVAL_SECONDS = 60
MIN_ORDER_SECONDS = 10
TAPE_BOOK_DEPTH = 3
QUOTING = ("pending", "resting")
OPEN_STATUSES = (*QUOTING, "unconfirmed", "holding")


class MapBreakQuotesStrategy:
    name = "map_break_quotes"

    def __init__(self, client, store, feed: ResultFeed, series_ticker: str, clock=utc_now):
        self.client = client
        self.store = store
        self.feed = feed
        self.series_ticker = series_ticker
        self.clock = clock
        self.quotes = QuoteOrders(client, store, clock)
        self.breaks = BreakWatch(client, clock)
        self._known: set[str] = set()
        self._open: dict[str, dict] | None = None
        self._events: list[str] = []
        self._last_run: dict[str, datetime] = {}
        self._noted_gaps: set[tuple[str, str]] = set()

    def _is_due(self, task: str, interval_seconds: float) -> bool:
        now = self.clock()
        last = self._last_run.get(task)
        if last and (now - last).total_seconds() < interval_seconds:
            return False
        self._last_run[task] = now
        return True

    def _load(self) -> None:
        if self._open is None:
            records = self.store.list_signals(self.name)
            self._known = {r["event_ticker"] for r in records}
            self._open = {r["event_ticker"]: r for r in records if r["status"] in OPEN_STATUSES}

    # -- discovery ---------------------------------------------------------

    def wants_entries(self, config: BreakQuoteSettings) -> bool:
        return config.enabled

    def discover(self, config: BreakQuoteSettings, run_scan: bool) -> None:
        if not self._is_due("results", RESULT_POLL_SECONDS):
            return
        self._load()
        if self._is_due("events", EVENTS_REFRESH_SECONDS):
            self._events = sorted({m["event_ticker"] for m in self.client.open_markets(self.series_ticker)})
        results, problems = self.feed.poll([e for e in self._events if e not in self._known])
        for problem in problems:
            self._note_gap(problem.event_ticker, problem.reason)
        for result in results:
            self._open_record(result, config)
        self._log_heartbeat(config)

    def _note_gap(self, event_ticker: str, reason: str) -> None:
        if (event_ticker, reason) not in self._noted_gaps:
            self.store.record_gap(self.name, event_ticker, reason, to_iso(self.clock()))
            self._noted_gaps.add((event_ticker, reason))

    def _log_heartbeat(self, config: BreakQuoteSettings) -> None:
        if self._is_due("heartbeat", HEARTBEAT_SECONDS):
            logger.info("watching: mode=%s open_events=%d open_records=%d %s",
                        config.mode, len(self._events), len(self._open), self.feed.describe())

    def _open_record(self, result: MapOneResult, config: BreakQuoteSettings) -> None:
        outcome = result.outcome
        record = {
            "strategy": self.name, "event_ticker": result.event_ticker, "match_title": result.match_title,
            "status": "pending", "mode": config.mode, "revision": 0,
            "milestone_id": result.milestone_id, "result_source": result.source,
            "winner_competitor_id": outcome.winner_id, "loser_competitor_id": outcome.loser_id,
            "map_end_at": outcome.map_end_at, "result_received_at": result.received_at,
            "previous_poll_at": result.previous_poll_at,
            "first_quote_at": to_iso(first_quote_at(outcome.map_end_at, config.start_delay_seconds)),
            "last_slot": -1, "orders": [], "orders_placed": 0, "filled_count": 0, "fees_dollars": 0,
        }
        if seconds_since(outcome.map_end_at, from_iso(result.received_at)) > config.max_result_age_seconds:
            record.update(status="missed", miss_reason="result_received_too_late")
        if self.store.create_signal(record) and record["status"] == "pending":
            self._open[result.event_ticker] = record
        self._known.add(result.event_ticker)

    # -- management --------------------------------------------------------

    def manage(self, config: BreakQuoteSettings) -> None:
        self._load()
        self.breaks.poll([r["milestone_id"] for r in self._open.values() if r["status"] in QUOTING])
        failed = False
        for event_ticker, record in list(self._open.items()):
            try:
                self._advance(record, config)
            except Exception:
                logger.exception("failed to manage %s", event_ticker)
                failed = True
                continue
            if record["status"] not in OPEN_STATUSES:
                del self._open[event_ticker]
        if failed:  # reread what was really saved before acting again
            self._open = None

    def _advance(self, record: dict, config: BreakQuoteSettings) -> None:
        if record["status"] == "holding":
            return self._settle(record)
        if not self._is_due(f"orders {record['event_ticker']}", ORDER_CHECK_SECONDS):
            return
        before = copy.deepcopy(record)
        self.quotes.refresh(record)
        self._stop_when_over(record, config)
        self._cancel_unwanted(record, config)
        self._close_when_finished(record)
        if record != before:
            self.quotes.save(record)
        if self._may_quote(record):
            self._quote_slot(record, config)

    def _slot(self, record: dict) -> int:
        return slot_number(from_iso(record["first_quote_at"]), self.clock())

    def _reduce_only(self, record: dict, config: BreakQuoteSettings) -> bool:
        return self._slot(record) >= config.two_way_minutes

    def _stop_when_over(self, record: dict, config: BreakQuoteSettings) -> None:
        reason = None if "quoting_ended_at" in record else self._stop_reason(record, config)
        if reason:
            record.update(quoting_ended_at=to_iso(self.clock()), cancel_reason=reason)

    def _stop_reason(self, record: dict, config: BreakQuoteSettings) -> str | None:
        if record["mode"] != config.mode:
            return "trader_stopped_or_disarmed"
        if self.breaks.has_started(record["milestone_id"]):
            return "map_two_started"
        if self._slot(record) >= config.quote_minutes:
            return "quoting_time_over"
        is_flat = net_exposure(record) == 0 and not any(is_active(o) for o in record["orders"])
        if self._reduce_only(record, config) and is_flat:
            return "nothing_left_to_reduce"
        return None

    def _cancel_unwanted(self, record: dict, config: BreakQuoteSettings) -> None:
        for order in record["orders"]:
            reason = self._cancel_reason(record, order, config)
            if reason:
                self.quotes.cancel(record, order, reason)

    def _cancel_reason(self, record: dict, order: dict, config: BreakQuoteSettings) -> str | None:
        if "quoting_ended_at" in record:
            return record["cancel_reason"]
        if self.clock() >= from_iso(order["expires_at"]):
            return "expired"
        if self.breaks.is_stale(record["milestone_id"]):
            return "live_data_unavailable"
        change = remaining_change(order)
        if not is_allowed(net_exposure(record), change, config.max_contracts, self._reduce_only(record, config)):
            return "position_limit"
        return None

    def _close_when_finished(self, record: dict) -> None:
        if "quoting_ended_at" not in record:
            return
        active = [o["status"] for o in record["orders"] if is_active(o)]
        if active:
            record["status"] = "unconfirmed" if set(active) == {"unconfirmed"} else record["status"]
        elif record["orders"]:
            record["status"] = "holding"
        elif record["orders_placed"]:
            record["status"] = "unfilled"
        else:
            record.update(status="missed", miss_reason=record.get("last_problem", record["cancel_reason"]))

    def _settle(self, record: dict) -> None:
        if not self._is_due(f"settle {record['event_ticker']}", SETTLEMENT_INTERVAL_SECONDS):
            return
        markets = {ticker: self.client.get_market(ticker) for ticker in {o["ticker"] for o in record["orders"]}}
        values = {ticker: yes_settlement_value(market) for ticker, market in markets.items()}
        if None in values.values():
            return
        pnl = sum(net_pnl_dollars(order, values[order["ticker"]]) for order in record["orders"])
        record.update(status="settled", settled_observed_at=to_iso(self.clock()), pnl_dollars=round(pnl, 4))
        self.quotes.save(record)

    # -- quoting -----------------------------------------------------------

    def _may_quote(self, record: dict) -> bool:
        """At most once a minute, and only while every earlier order is accounted for."""
        slot = self._slot(record)
        time_left = (slot_end(from_iso(record["first_quote_at"]), slot) - self.clock()).total_seconds()
        return (
            record["status"] in QUOTING
            and "quoting_ended_at" not in record
            and slot > record["last_slot"]
            and time_left >= MIN_ORDER_SECONDS
            and not self.breaks.is_stale(record["milestone_id"])
            and not any(o["status"] in UNKNOWN or self.quotes.can_still_fill(o) for o in record["orders"])
        )

    def _quote_slot(self, record: dict, config: BreakQuoteSettings) -> None:
        problem = exchange_problem(self.client) or self._result_problem(record)
        if problem:
            record["last_problem"] = problem
        orders = [] if problem else self._plan_orders(record, config)
        record["last_slot"] = self._slot(record)
        if orders and not self._reserve_match(record):
            record.update(status="missed", miss_reason="match_claimed_by_another_live_strategy")
            orders = []
        if not orders:
            return self.quotes.save(record)
        record["status"] = "resting"
        record["contracts"] = record.get("contracts", 0) + sum(o["contracts"] for o in orders)
        self.quotes.submit(record, orders)

    def _result_problem(self, record: dict) -> str | None:
        """Kalshi's own map-one market, if already decided, must agree."""
        for market in self.client.event_markets(map_event_ticker(record["event_ticker"], 1)):
            if competitor_id(market) == record["loser_competitor_id"] and market.get("result") == "yes":
                return "result_conflicts_with_map_market"
        return None

    def _reserve_match(self, record: dict) -> bool:
        if record["mode"] == "live" and not record.get("match_reserved"):
            record["match_reserved"] = self.store.claim_live_event(record["event_ticker"], self.name)
            return record["match_reserved"]
        return True

    def _plan_orders(self, record: dict, config: BreakQuoteSettings) -> list[dict]:
        orders = []
        for side in self._side_markets(record):
            problem = market_problem(side.market, self.clock) or self._fee_problem(record, side)
            if problem:
                record["last_problem"] = problem
            else:
                orders.extend(self._orders_for_book(record, side, config))
        return orders

    def _side_markets(self, record: dict) -> list[SideMarket]:
        event_ticker = record["event_ticker"]
        map_two = self.client.event_markets(map_event_ticker(event_ticker, 2))
        totals = self.client.event_markets(total_maps_event_ticker(event_ticker))
        sides = map_two_sides(map_two, record["winner_competitor_id"], record["loser_competitor_id"])
        sides += decider_sides(totals)
        if len(sides) < 3:
            self._note_gap(event_ticker, "side_market_missing")
        return sides

    def _fee_problem(self, record: dict, side: SideMarket) -> str | None:
        """The backtest only covers markets that charge makers nothing."""
        event_ticker = side.market["event_ticker"]
        fees = record.setdefault("fee_terms", {})
        if event_ticker not in fees:
            fees[event_ticker] = fee_terms(self.client, event_ticker.split("-", 1)[0], event_ticker)
        terms = fees[event_ticker]
        charged = maker_fee_dollars(terms["fee_type"], terms["fee_multiplier"], 1, 50)
        return "maker_fee_charged" if charged > 0 else None

    def _orders_for_book(self, record: dict, side: SideMarket, config: BreakQuoteSettings) -> list[dict]:
        ticker = side.market["ticker"]
        requested_at = self.clock()
        book = parse_orderbook(self.client.get_orderbook(ticker))
        self.store.put_tape(record["event_ticker"], to_iso(self.clock()), {"ticker": ticker, **book.top_levels(TAPE_BOOK_DEPTH)})
        prices = quote_prices(book, side.market["price_ranges"], config.min_spread_cents)
        if not prices:
            record["last_problem"] = "spread_too_narrow"
        net, reduce_only = net_exposure(record), self._reduce_only(record, config)
        expires_at = slot_end(from_iso(record["first_quote_at"]), self._slot(record))
        return [
            {
                "ticker": ticker, "loser_sign": side.loser_sign, "book_side": book_side, "yes_price_cents": price,
                "contracts": config.max_contracts, "mode": record["mode"],
                "quote_requested_at": to_iso(requested_at), "expires_at": to_iso(expires_at),
                **record["fee_terms"][side.market["event_ticker"]],
            }
            for book_side, price in prices.items()
            if is_allowed(net, exposure_change(side.loser_sign, book_side, config.max_contracts), config.max_contracts, reduce_only)
        ]
