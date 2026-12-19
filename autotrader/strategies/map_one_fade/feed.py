"""The result feed: what the strategy knows about finished maps, and when it
learned it. To use another source, implement ResultFeed."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from autotrader.orders.timeutil import from_iso, to_iso, utc_now
from autotrader.strategies.map_one_fade.signal import (
    MapOneOutcome,
    is_best_of_three_cs2,
    milestone_problem,
    parse_map_one,
)

MILESTONE_REFRESH_SECONDS = 600
# Keeps the first pass over ~30 events from bursting past the rate limit.
MILESTONE_LOOKUPS_PER_POLL = 5
WATCH_BEFORE_START = timedelta(minutes=10)
WATCH_AFTER_START = timedelta(hours=8)
NO_LIVE_DATA_AFTER = timedelta(minutes=30)
LIVE_DATA_BATCH_SIZE = 100


@dataclass(frozen=True)
class MapOneResult:
    event_ticker: str
    match_title: str
    milestone_id: str
    outcome: MapOneOutcome
    received_at: str
    # Last poll that showed no map-one result: bounds how late we learned it.
    # None means the result was already there the first time we looked.
    previous_poll_at: str | None
    source: str


@dataclass(frozen=True)
class FeedProblem:
    event_ticker: str
    reason: str


class ResultFeed(Protocol):
    def poll(self, event_tickers: list[str]) -> tuple[list[MapOneResult], list[FeedProblem]]:
        """Map-one results for these events, stamped with when they were received."""

    def describe(self) -> str:
        """One line about current coverage, for the logs."""


class KalshiLiveDataFeed:
    """Kalshi's milestone live data, keyed by the same competitor ids as its
    markets, so no team-name matching is involved."""

    source = "kalshi_live_data"

    def __init__(self, client, clock=utc_now):
        self.client = client
        self.clock = clock
        self._milestones: dict[str, tuple[datetime, dict | None, str | None]] = {}
        self._pending_since: dict[str, str] = {}

    def describe(self) -> str:
        found = [milestone for _, milestone, _ in self._milestones.values() if milestone]
        return f"best_of_three={len(found)} in_time_window={len(self._watched(list(self._milestones)))}"

    def poll(self, event_tickers: list[str]) -> tuple[list[MapOneResult], list[FeedProblem]]:
        problems = self._refresh_milestones(event_tickers)
        watched = self._watched(event_tickers)
        live = self._fetch_live_data([m["id"] for m in watched.values()])
        received_at = to_iso(self.clock())
        results = []
        for event_ticker, milestone in watched.items():
            details = live.get(milestone["id"])
            if details is None:
                if self.clock() - from_iso(milestone["start_date"]) > NO_LIVE_DATA_AFTER:
                    problems.append(FeedProblem(event_ticker, "no_live_data"))
                continue
            parsed = parse_map_one(milestone, details)
            if parsed.problem:
                problems.append(FeedProblem(event_ticker, parsed.problem))
            elif parsed.outcome is None:
                self._pending_since[event_ticker] = received_at
            else:
                results.append(MapOneResult(
                    event_ticker=event_ticker, match_title=milestone.get("title", event_ticker),
                    milestone_id=milestone["id"], outcome=parsed.outcome, received_at=received_at,
                    previous_poll_at=self._pending_since.get(event_ticker), source=self.source,
                ))
        return results, problems

    def _refresh_milestones(self, event_tickers: list[str]) -> list[FeedProblem]:
        now = self.clock()
        stale = [
            ticker for ticker in event_tickers
            if ticker not in self._milestones
            or (now - self._milestones[ticker][0]).total_seconds() > MILESTONE_REFRESH_SECONDS
        ]
        for ticker in stale[:MILESTONE_LOOKUPS_PER_POLL]:
            self._milestones[ticker] = (now, *self._find_milestone(ticker))
        return [
            FeedProblem(ticker, self._milestones[ticker][2])
            for ticker in event_tickers
            if ticker in self._milestones and self._milestones[ticker][2]
        ]

    def _find_milestone(self, event_ticker: str) -> tuple[dict | None, str | None]:
        """(milestone, problem). Both None for a match that isn't a CS2 best-of-three."""
        found = [
            m for m in self.client.get_milestones(event_ticker)
            if m.get("type") == "esports_match" and event_ticker in m.get("primary_event_tickers", [])
        ]
        if len(found) != 1:
            return None, "no_milestone" if not found else "ambiguous_milestone"
        if not is_best_of_three_cs2(found[0]):
            return None, None
        problem = milestone_problem(found[0], event_ticker)
        return (None, problem) if problem else (found[0], None)

    def _watched(self, event_tickers: list[str]) -> dict[str, dict]:
        now = self.clock()
        watched = {}
        for ticker in event_tickers:
            milestone = self._milestones.get(ticker, (None, None, None))[1]
            if milestone and -WATCH_BEFORE_START <= now - from_iso(milestone["start_date"]) <= WATCH_AFTER_START:
                watched[ticker] = milestone
        return watched

    def _fetch_live_data(self, milestone_ids: list[str]) -> dict[str, dict]:
        live = {}
        for start in range(0, len(milestone_ids), LIVE_DATA_BATCH_SIZE):
            for entry in self.client.get_live_data_batch(milestone_ids[start:start + LIVE_DATA_BATCH_SIZE]):
                live[entry["milestone_id"]] = entry["details"]
        return live
