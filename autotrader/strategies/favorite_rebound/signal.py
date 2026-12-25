"""Find the first qualifying move in the same minute candles used in research."""

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from autotrader.storage.config import ReboundSettings


@dataclass(frozen=True)
class Signal:
    ticker: str
    at: int
    bid: float
    ask: float
    previous_mid: float
    move: float
    volume: float

    def eligible(self, config: ReboundSettings) -> bool:
        return self.move <= -config.move_cents and (self.bid + self.ask) / 2 > config.favorite_midpoint_cents


def scheduled_start(event: str) -> int:
    stamp = event.split("-")[1][:11]
    return int(datetime.strptime(stamp, "%y%b%d%H%M").replace(tzinfo=ZoneInfo("America/New_York")).timestamp())


def _quote(candle: dict) -> tuple[float, float] | None:
    try:
        bid = round(float(candle["yes_bid"]["close_dollars"]) * 100, 4)
        ask = round(float(candle["yes_ask"]["close_dollars"]) * 100, 4)
    except (KeyError, TypeError, ValueError):
        return None
    return (bid, ask) if 0 < bid < ask < 100 else None


def _candidates(ticker: str, candles: list[dict], start: int, end: int, config: ReboundSettings) -> list[Signal]:
    candles = sorted((c for c in candles if c["end_period_ts"] <= end), key=lambda c: c["end_period_ts"])
    signals = []
    for current in candles:
        at = current["end_period_ts"]
        if not start <= at <= start + config.watch_minutes * 60:
            continue
        current_quote = _quote(current)
        if current_quote is None:
            continue
        window = [c for c in candles if at - config.lookback_minutes * 60 <= c["end_period_ts"] <= at]
        previous_quote = _quote(window[0])
        if previous_quote is None:
            continue
        bid, ask = current_quote
        old_bid, old_ask = previous_quote
        spread, previous_spread = ask - bid, old_ask - old_bid
        volume = sum(float(c.get("volume_fp", 0)) for c in window)
        previous_mid = (old_bid + old_ask) / 2
        move = (bid + ask) / 2 - previous_mid
        if (config.min_spread_cents <= spread <= config.max_spread_cents
                and config.prior_min_spread_cents <= previous_spread <= config.prior_max_spread_cents
                and volume >= config.min_volume_contracts and abs(move) >= config.move_cents):
            signals.append(Signal(ticker, at, bid, ask, previous_mid, move, volume))
    return signals


def first_signal(candles_by_ticker: dict[str, list[dict]], start: int, end: int, config: ReboundSettings) -> Signal | None:
    signals = [s for ticker, candles in candles_by_ticker.items() for s in _candidates(ticker, candles, start, end, config)]
    return min(signals, key=lambda s: (s.at, -s.move, s.ticker), default=None)
