from typing import Protocol

from autotrader.storage.config import TradingConfig


class Strategy(Protocol):
    name: str

    def wants_entries(self, config: TradingConfig) -> bool:
        """Whether discover should run under this config."""

    def discover(self, config: TradingConfig, run_scan: bool) -> None:
        """Look for new entries. Called only while wants_entries is true."""

    def manage(self, config: TradingConfig) -> None:
        """Look after existing orders and positions. Called on every tick."""
