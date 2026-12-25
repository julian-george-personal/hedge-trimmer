"""Tracks which matches are still between maps, from Kalshi's live data."""

import logging
from datetime import datetime

from autotrader.strategies.map_break_quotes.signal import map_two_started

logger = logging.getLogger("autotrader.map_break_quotes")

POLL_SECONDS = 3
STALE_AFTER_SECONDS = 20


class BreakWatch:
    def __init__(self, client, clock):
        self.client = client
        self.clock = clock
        self._polled_at: datetime | None = None
        self._confirmed_at: dict[str, datetime] = {}
        self._started: set[str] = set()

    def poll(self, milestone_ids: list[str]) -> None:
        now = self.clock()
        if not milestone_ids or (self._polled_at and (now - self._polled_at).total_seconds() < POLL_SECONDS):
            return
        self._polled_at = now
        try:
            entries = self.client.get_live_data_batch(milestone_ids)
        except Exception:
            logger.exception("could not check for the start of map two")
            return
        for entry in entries:
            self._note(entry["milestone_id"], entry["details"], now)

    def _note(self, milestone_id: str, live: dict, now: datetime) -> None:
        if map_two_started(live):
            self._started.add(milestone_id)
        elif not live.get("live_data_delayed"):
            self._confirmed_at[milestone_id] = now

    def has_started(self, milestone_id: str) -> bool:
        return milestone_id in self._started

    def is_stale(self, milestone_id: str) -> bool:
        """True when nothing recent says the match is still between maps."""
        confirmed = self._confirmed_at.get(milestone_id)
        return confirmed is None or (self.clock() - confirmed).total_seconds() > STALE_AFTER_SECONDS
