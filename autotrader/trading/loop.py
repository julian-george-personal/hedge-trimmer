import logging
import time

from autotrader.storage.config import StrategySettings
from autotrader.strategies.base import Strategy

logger = logging.getLogger("autotrader.loop")

SCAN_INTERVAL_SECONDS = 30
MONITOR_INTERVAL_SECONDS = 1


class Runner:
    """Each strategy has its own worker so a slow feed cannot block its peers."""

    def __init__(self, strategy: Strategy, config: StrategySettings):
        self.strategy = strategy
        self.config = config

    def tick(self, run_scan: bool) -> None:
        try:
            if self.strategy.wants_entries(self.config):
                self.strategy.discover(self.config, run_scan)
        except Exception:
            logger.exception("entry discovery failed for %s", self.strategy.name)
        try:
            self.strategy.manage(self.config)
        except Exception:
            logger.exception("order management failed for %s", self.strategy.name)

    def run(self) -> None:
        logger.info("worker started: %s mode=%s", self.strategy.name, self.config.mode)
        next_scan_at = time.monotonic()
        while True:
            run_scan = time.monotonic() >= next_scan_at
            self.tick(run_scan)
            if run_scan:
                next_scan_at = time.monotonic() + SCAN_INTERVAL_SECONDS
            time.sleep(MONITOR_INTERVAL_SECONDS)
