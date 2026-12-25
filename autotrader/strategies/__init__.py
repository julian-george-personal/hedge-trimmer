"""Strategies decide what to trade; autotrader.orders executes it. To add one:
implement Strategy and start it in autotrader/__main__.py."""

from autotrader.strategies.base import Strategy
from autotrader.strategies.favorite_rebound.strategy import FavoriteReboundStrategy
from autotrader.strategies.map_one_fade.feed import KalshiLiveDataFeed
from autotrader.strategies.map_one_fade.strategy import MapOneFadeStrategy
from autotrader.strategies.prematch import PrematchStrategy

STRATEGY_LABELS = {
    PrematchStrategy.name: "Pre-match filters",
    MapOneFadeStrategy.name: "Fade map-one loser (BO3)",
    FavoriteReboundStrategy.name: "Favorite rebound",
}
