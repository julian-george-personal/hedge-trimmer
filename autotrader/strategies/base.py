from typing import Protocol

from autotrader.storage.config import StrategySettings


class Strategy(Protocol):
    name: str

    def wants_entries(self, config: StrategySettings) -> bool:
        """Whether discover should run under this config."""

    def discover(self, config: StrategySettings, run_scan: bool) -> None:
        """Look for new entries. Called only while wants_entries is true."""

    def manage(self, config: StrategySettings) -> None:
        """Look after existing orders and positions. Called on every tick."""
