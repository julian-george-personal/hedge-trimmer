"""Strategies decide what to trade; autotrader.orders executes it. To add one:
implement Strategy and list it in build_strategies."""

from autotrader.strategies.base import Strategy
from autotrader.strategies.map_one_fade.feed import KalshiLiveDataFeed
from autotrader.strategies.map_one_fade.strategy import MapOneFadeStrategy
from autotrader.strategies.prematch import PrematchStrategy

STRATEGY_LABELS = {
    PrematchStrategy.name: "Pre-match filters",
    MapOneFadeStrategy.name: "Fade map-one loser (BO3)",
}


def build_strategies(kalshi_client, pandascore_client, store, series_ticker: str) -> list[Strategy]:
    return [
        PrematchStrategy(kalshi_client, pandascore_client, store, series_ticker),
        MapOneFadeStrategy(kalshi_client, store, KalshiLiveDataFeed(kalshi_client), series_ticker),
    ]
