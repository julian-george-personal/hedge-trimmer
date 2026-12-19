import logging
import time

from autotrader.clients.kalshi import KalshiClient
from autotrader.clients.pandascore import PandaScoreClient
from autotrader.storage.config import TradingConfig, load_config
from autotrader.storage.state import Store
from autotrader.strategies import build_strategies
from autotrader.strategies.base import Strategy

logger = logging.getLogger("autotrader.loop")

SCAN_INTERVAL_SECONDS = 30
MONITOR_INTERVAL_SECONDS = 1


class Runner:
    def __init__(self, kalshi_client: KalshiClient, pandascore_client: PandaScoreClient, store: Store, series_ticker: str):
        self.store = store
        self.strategies: list[Strategy] = build_strategies(kalshi_client, pandascore_client, store, series_ticker)

    def _discover(self, config: TradingConfig, run_scan: bool) -> None:
        for strategy in self.strategies:
            if strategy.name != config.strategy:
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

        if run_scan:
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
