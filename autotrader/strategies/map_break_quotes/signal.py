"""Pure decision logic: which markets are the same bet, what to quote, and when.

After map one of a best-of-three, three markets are one bet on the map-one
loser winning map two. Exposure is counted in contracts of that bet."""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from autotrader.orders.book import Book
from autotrader.orders.market import is_on_grid
from autotrader.orders.timeutil import from_iso
from autotrader.strategies.map_one_fade.signal import competitor_id

SLOT_SECONDS = 60
DECIDER_STRIKE = 2.5


@dataclass(frozen=True)
class SideMarket:
    market: dict
    # +1 when YES pays if the map-one loser wins map two, -1 when it pays if they lose.
    loser_sign: int


def map_event_ticker(match_event: str, map_number: int) -> str:
    return f"{match_event.replace('GAME-', 'MAP-', 1)}-{map_number}"


def total_maps_event_ticker(match_event: str) -> str:
    return match_event.replace("GAME-", "TOTALMAPS-", 1)


def map_two_sides(markets: list[dict], winner_id: str, loser_id: str) -> list[SideMarket]:
    """Empty unless the event's two markets are exactly the match's two teams."""
    if len(markets) != 2 or {competitor_id(m) for m in markets} != {winner_id, loser_id}:
        return []
    return [SideMarket(m, 1 if competitor_id(m) == loser_id else -1) for m in markets]


def decider_sides(markets: list[dict]) -> list[SideMarket]:
    """The "over 2.5 maps" market: a third map needs the map-one loser to win map two."""
    over = [m for m in markets if m.get("floor_strike") == DECIDER_STRIKE and m.get("strike_type") == "greater"]
    return [SideMarket(over[0], 1)] if len(over) == 1 else []


def quote_prices(book: Book, price_ranges: list[dict], min_spread_cents: float) -> dict[str, int]:
    """One cent inside each side of a wide book, or nothing."""
    bid, ask = book.best_bid, book.best_ask
    if bid is None or ask is None or not 0 < bid < ask < 100 or round(ask - bid, 4) < min_spread_cents:
        return {}
    prices = {"bid": round(bid + 1, 4), "ask": round(ask - 1, 4)}
    if any(price != int(price) or not is_on_grid(int(price), price_ranges) for price in prices.values()):
        return {}
    return {side: int(price) for side, price in prices.items()}


def exposure_change(loser_sign: int, book_side: str, contracts: float) -> float:
    return loser_sign * contracts * (1 if book_side == "bid" else -1)


def is_allowed(net: float, change: float, limit: float, reduce_only: bool) -> bool:
    before, after = round(abs(net), 4), round(abs(net + change), 4)
    if after < before:  # also lets a position that overshot the limit shrink
        return True
    return after <= limit and not reduce_only


def first_quote_at(map_end_at: str, delay_seconds: float) -> datetime:
    """The first whole minute after the delay, as in the backtest."""
    earliest = from_iso(map_end_at).timestamp() + delay_seconds
    return datetime.fromtimestamp(math.ceil(earliest / SLOT_SECONDS) * SLOT_SECONDS, timezone.utc)


def slot_number(first: datetime, now: datetime) -> int:
    """Whole minutes since quoting began; negative before it."""
    return math.floor((now - first).total_seconds() / SLOT_SECONDS)


def slot_end(first: datetime, slot: int) -> datetime:
    return first + timedelta(seconds=SLOT_SECONDS * (slot + 1))


def map_two_started(live: dict) -> bool:
    entries = [*(live.get("home_stats") or []), *(live.get("away_stats") or [])]
    rounds = {**(live.get("home_periods") or {}), **(live.get("away_periods") or {})}
    maps_won = (live.get("home_score") or 0) + (live.get("away_score") or 0)
    return (
        any(entry.get("period") != "period_1" for entry in entries)
        or any(period != "period_1" for period in rounds)
        or maps_won > 1
        or live.get("status") == "complete"
    )
