"""Register each worker, its settings schema, and its dashboard label here."""

from dataclasses import dataclass
from typing import Callable

from autotrader.clients.pandascore import PandaScoreClient
from autotrader.storage.config import BreakQuoteSettings, MapFadeSettings, PrematchSettings, ReboundSettings, StrategySettings
from autotrader.strategies.base import Strategy
from autotrader.strategies.favorite_rebound.strategy import FavoriteReboundStrategy
from autotrader.strategies.map_break_quotes.strategy import MapBreakQuotesStrategy
from autotrader.strategies.map_one_fade.feed import KalshiLiveDataFeed
from autotrader.strategies.map_one_fade.strategy import MapOneFadeStrategy
from autotrader.strategies.prematch import PrematchStrategy


@dataclass(frozen=True)
class StrategyDefinition:
    label: str
    settings: type[StrategySettings]
    build: Callable[..., Strategy]
    records_signals: bool = True
    price_side: str = "YES"


def build_prematch(client, store, series, env):
    return PrematchStrategy(client, PandaScoreClient(env["PANDASCORE_TOKEN"]), store, series)


def build_map_fade(client, store, series, env):
    return MapOneFadeStrategy(client, store, KalshiLiveDataFeed(client), series)


def build_rebound(client, store, series, env):
    return FavoriteReboundStrategy(client, store, series)


def build_break_quotes(client, store, series, env):
    return MapBreakQuotesStrategy(client, store, KalshiLiveDataFeed(client), series)


STRATEGIES = {
    PrematchStrategy.name: StrategyDefinition("Pre-match filters", PrematchSettings, build_prematch, records_signals=False),
    MapOneFadeStrategy.name: StrategyDefinition("Map-one fade", MapFadeSettings, build_map_fade, price_side="NO"),
    FavoriteReboundStrategy.name: StrategyDefinition("Favorite rebound", ReboundSettings, build_rebound),
    MapBreakQuotesStrategy.name: StrategyDefinition("Two-way quotes between maps", BreakQuoteSettings, build_break_quotes),
}
