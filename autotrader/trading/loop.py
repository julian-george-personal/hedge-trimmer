import logging
import time

from autotrader.storage.config import TradingConfig, load_config
from autotrader.storage.state import Store
from autotrader.strategies.base import Strategy

logger = logging.getLogger("autotrader.loop")

SCAN_INTERVAL_SECONDS = 30
MONITOR_INTERVAL_SECONDS = 1


class Runner:
    """One loop. Strategies that must not delay each other get their own
    Runner, with their own clients, on their own thread."""

    def __init__(self, store: Store, strategies: list[Strategy], log_summary: bool = False):
        self.store = store
        self.strategies = strategies
        self.log_summary = log_summary

    def _discover(self, config: TradingConfig, run_scan: bool) -> None:
        for strategy in self.strategies:
            if not strategy.wants_entries(config):
                continue
            try:
                strategy.discover(config, run_scan)
            except Exception:
                logger.exception("error while %s was looking for entries", strategy.name)

    def _manage(self, config: TradingConfig) -> None:
        for strategy in self.strategies:
            try:
                strategy.manage(config)
            except Exception:
                logger.exception("error while %s was managing its orders and positions", strategy.name)

    def tick(self, run_scan: bool) -> None:
        """run_scan gates the (expensive, PandaScore-backed) entry scan to
        once every SCAN_INTERVAL_SECONDS, while exit checks — cheap, single
        Kalshi quote lookups per open position — run every tick so a
        stop-loss/take-profit is caught within MONITOR_INTERVAL_SECONDS of
        crossing, not up to SCAN_INTERVAL_SECONDS later. The summary log line
        is scan-gated too — logging it every MONITOR_INTERVAL_SECONDS would
        flood CloudWatch with an unchanged line once a second for as long as
        a position is open; exits already log themselves in monitor.py."""
        config = load_config(self.store)

        if run_scan and self.log_summary:
            open_positions = self.store.list_open_positions()
            logger.info(
                "tick: strategy=%s enabled=%s armed=%s side=%s open_positions=%d",
                config.strategy, config.enabled, config.armed, config.side, len(open_positions),
            )
        self._discover(config, run_scan)
        self._manage(config)

    def run(self) -> None:
        logger.info(
            "autotrader loop starting: scanning for entries every %ds, monitoring open positions every %ds",
            SCAN_INTERVAL_SECONDS, MONITOR_INTERVAL_SECONDS,
        )
        next_scan_at = time.monotonic()
        while True:
            run_scan = time.monotonic() >= next_scan_at
            try:
                self.tick(run_scan)
            except Exception:
                # A failure loading config (e.g. DynamoDB unreachable) would
                # otherwise be uncaught and silently kill this background
                # thread forever, while the web server keeps reporting
                # healthy — better to log and keep retrying every tick.
                logger.exception("unhandled error in autotrader loop tick")
            if run_scan:
                next_scan_at = time.monotonic() + SCAN_INTERVAL_SECONDS
            time.sleep(MONITOR_INTERVAL_SECONDS)
