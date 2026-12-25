import logging
from collections import Counter
from datetime import datetime, timezone

from autotrader.clients.kalshi import KalshiClient
from autotrader.clients.pandascore import PandaScoreClient
from autotrader.storage.config import PrematchSettings
from autotrader.storage.state import Store
from autotrader.trading.execution import enter_position
from autotrader.trading.market_scan import MarketScanResult, scan_markets
from autotrader.trading.monitor import check_open_positions

logger = logging.getLogger("autotrader.loop")

# The only statuses that represent the trader actually reaching a betting
# decision for a match (i.e. it's entered the lead-time window). "no_match"
# and "outside_window" just mean "not yet time to decide" — recording those
# every tick for as long as a market's been open would flood the history
# with the same non-decision for hours before it ever becomes relevant.
_DECISION_STATUSES = {"passed", "filtered", "already_positioned"}


class PrematchStrategy:
    """Buys a side shortly before the match starts, exits on stop-loss,
    take-profit or settlement."""

    name = "prematch"

    def __init__(self, kalshi_client: KalshiClient, pandascore_client: PandaScoreClient, store: Store, series_ticker: str):
        self.kalshi_client = kalshi_client
        self.pandascore_client = pandascore_client
        self.store = store
        self.series_ticker = series_ticker

    def wants_entries(self, config: PrematchSettings) -> bool:
        return config.enabled

    def discover(self, config: PrematchSettings, run_scan: bool) -> None:
        if run_scan:
            self._scan_and_act(config)

    def manage(self, config: PrematchSettings) -> None:
        check_open_positions(self.kalshi_client, self.store, config)

    def _act_on(self, result: MarketScanResult, config: PrematchSettings) -> tuple[str, str | None]:
        """Attempts to enter a "passed" decision and reports what happened,
        rather than letting an order-placement failure propagate — a bare
        exception here would abort _record_decisions partway through a tick,
        silently skipping every other "passed" decision still left to record
        and act on that tick."""
        try:
            return enter_position(self.kalshi_client, self.store, result.event_ticker, result.to_filter_result(), config), None
        except Exception as exc:
            logger.exception("error entering position for %s", result.event_ticker)
            return "order_failed", str(exc)[:300]

    def _record_decisions(self, results: list[MarketScanResult], scanned_at: str, config: PrematchSettings) -> list[MarketScanResult]:
        decisions = [r for r in results if r.status in _DECISION_STATUSES]
        for result in decisions:
            item = result.to_item(scanned_at)
            # Recorded on every decision (not just "passed") so the log is
            # self-explanatory later: a "passed" row logged while the trader
            # was stopped is expected to have no corresponding position.
            item["trader_enabled"] = config.enabled
            if config.enabled and result.status == "passed":
                action, error = self._act_on(result, config)
                item["action"] = action
                if error:
                    item["action_error"] = error
            self.store.put_market_scan(result.event_ticker, scanned_at, item)
        return decisions

    def _scan_and_act(self, config: PrematchSettings) -> None:
        scanned_at = datetime.now(timezone.utc).isoformat()
        results = scan_markets(self.kalshi_client, self.pandascore_client, self.store, self.series_ticker, config)
        decisions = self._record_decisions(results, scanned_at, config)
        logger.info(
            "scanned %d open market(s), %d at decision point: %s",
            len(results), len(decisions), dict(Counter(r.status for r in decisions)),
        )
