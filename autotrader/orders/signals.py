"""Persist one signal per match and manage its order across worker restarts."""

import logging

from autotrader.orders.engine import ACTIVE_STATUSES, OrderEngine
from autotrader.orders.timeutil import to_iso

logger = logging.getLogger(__name__)
MANAGED_STATUSES = ("pending", *ACTIVE_STATUSES)


class SignalOrders:
    def __init__(self, strategy, client, store, clock):
        self.strategy = strategy
        self.store = store
        self.clock = clock
        self.engine = OrderEngine(client, store, clock)
        self.known = set()
        self.open = None

    def load(self):
        if self.open is None:
            records = self.store.list_signals(self.strategy)
            self.known = {record["event_ticker"] for record in records}
            self.open = {
                record["event_ticker"]: record for record in records if record["status"] in MANAGED_STATUSES
            }

    def create(self, record):
        event = record["event_ticker"]
        created = self.store.create_signal(record)
        if created and record["status"] == "pending":
            self.open[event] = record
        self.known.add(event)
        return created

    def miss(self, record, reason):
        record.update(status="missed", miss_reason=reason, missed_at=to_iso(self.clock()))
        self.store.save_signal(record, expected_status="pending")
        logger.info("%s missed %s: %s", self.strategy, record["event_ticker"], reason)

    def manage(self, mode, evaluate):
        self.load()
        failed = False
        for event, record in list(self.open.items()):
            try:
                same_mode = record["mode"] == mode
                if record["status"] != "pending":
                    self.engine.advance(record, keep_resting=same_mode)
                elif same_mode:
                    evaluate(record)
                else:
                    self.miss(record, "trader_stopped_or_disarmed")
            except Exception:
                logger.exception("%s failed to manage %s", self.strategy, event)
                failed = True
                continue
            if record["status"] not in MANAGED_STATUSES:
                del self.open[event]
        if failed:
            self.open = None
