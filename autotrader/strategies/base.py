from typing import Protocol

from autotrader.storage.config import TradingConfig


class Strategy(Protocol):
    name: str

    def discover(self, config: TradingConfig, run_scan: bool) -> None:
        """Look for new entries. Called only while this strategy is selected."""

    def manage(self, config: TradingConfig) -> None:
        """Look after existing orders and positions. Called on every tick, selected or not."""
