"""Immutable settings for one strategy worker."""

from dataclasses import dataclass
from typing import Literal

Mode = Literal["off", "paper", "live"]


@dataclass(frozen=True, kw_only=True)
class StrategySettings:
    mode: Mode
    bet_per_match_dollars: float

    def __post_init__(self):
        if self.bet_per_match_dollars <= 0:
            raise ValueError("bet_per_match_dollars must be positive")

    @property
    def enabled(self) -> bool:
        return self.mode != "off"

    @property
    def armed(self) -> bool:
        return self.mode == "live"


@dataclass(frozen=True, kw_only=True)
class PrematchSettings(StrategySettings):
    side: Literal["underdog", "overdog"] = "underdog"
    order_style: Literal["limit", "market"] = "limit"
    pre_match_volume_min: float = 0
    pre_match_volume_max: float = 1_000_000
    win_prob_min: float = 0
    win_prob_max: float = 100
    stop_loss_percent: float = 0
    take_profit_percent: float = 100
    lead_time_minutes: float = 5

    def __post_init__(self):
        super().__post_init__()
        if not 0 <= self.win_prob_min <= self.win_prob_max <= 100:
            raise ValueError("win probability range must be between 0 and 100")
        if self.pre_match_volume_min > self.pre_match_volume_max:
            raise ValueError("minimum volume exceeds maximum volume")


@dataclass(frozen=True, kw_only=True)
class MapFadeSettings(StrategySettings):
    min_spread_cents: float = 4
    order_lifetime_seconds: float = 600
    signal_window_seconds: float = 60
    max_result_age_seconds: float = 300

    def __post_init__(self):
        super().__post_init__()
        if not 2 <= self.min_spread_cents < 100:
            raise ValueError("min_spread_cents must be at least 2 and below 100")
        if min(self.order_lifetime_seconds, self.signal_window_seconds, self.max_result_age_seconds) < 1:
            raise ValueError("order lifetime and signal timing must be at least one second")


@dataclass(frozen=True, kw_only=True)
class ReboundSettings(StrategySettings):
    watch_minutes: int = 180
    lookback_minutes: int = 5
    move_cents: float = 20
    favorite_midpoint_cents: float = 50
    min_spread_cents: float = 4
    max_spread_cents: float = 10
    prior_min_spread_cents: float = 1
    prior_max_spread_cents: float = 10
    min_volume_contracts: float = 10
    max_signal_age_seconds: float = 90
    order_lifetime_seconds: float = 600

    def __post_init__(self):
        super().__post_init__()
        if not 2 <= self.min_spread_cents <= self.max_spread_cents < 100:
            raise ValueError("invalid current spread range")
        if not 0 < self.prior_min_spread_cents <= self.prior_max_spread_cents < 100:
            raise ValueError("invalid previous spread range")
        if not 0 < self.move_cents < 100 or not 0 < self.favorite_midpoint_cents < 100:
            raise ValueError("move and favorite midpoint must be between 0 and 100 cents")
        if self.watch_minutes + self.lookback_minutes > 2500:
            raise ValueError("candle window exceeds Kalshi's two-market request limit")
        if min(self.order_lifetime_seconds, self.max_signal_age_seconds) < 1:
            raise ValueError("order lifetime and signal age must be at least one second")


@dataclass(frozen=True, kw_only=True)
class BreakQuoteSettings(StrategySettings):
    min_spread_cents: float = 6
    start_delay_seconds: float = 90
    two_way_minutes: int = 6
    quote_minutes: int = 10
    max_result_age_seconds: float = 300

    def __post_init__(self):
        super().__post_init__()
        if self.bet_per_match_dollars < 1:
            raise ValueError("bet_per_match_dollars must cover one contract, which can cost up to $1")
        if not 3 <= self.min_spread_cents < 100:
            raise ValueError("min_spread_cents must be at least 3 and below 100")
        if self.two_way_minutes > self.quote_minutes:
            raise ValueError("two_way_minutes cannot exceed quote_minutes")

    @property
    def max_contracts(self) -> int:
        """Quote size and net position limit: a contract never costs more than $1."""
        return int(self.bet_per_match_dollars)
