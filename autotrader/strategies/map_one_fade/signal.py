"""Pure decision logic: who lost map one, which market is theirs, what to bid."""

from dataclasses import dataclass

from autotrader.orders.book import Book

SERIES_LENGTH = 3


@dataclass(frozen=True)
class MapOneOutcome:
    winner_id: str
    loser_id: str
    map_end_at: str
    map_name: str | None


@dataclass(frozen=True)
class Parsed:
    """Exactly one of outcome / problem is set, or neither while map one is unfinished."""

    outcome: MapOneOutcome | None = None
    problem: str | None = None


def _finished_maps(stats: list[dict] | None) -> list[dict]:
    return [entry for entry in stats or [] if (entry.get("stats") or {}).get("map_end_at")]


def parse_map_one(milestone: dict, live: dict) -> Parsed:
    if live.get("live_data_delayed"):
        return Parsed(problem="live_data_delayed")
    # Often absent; the milestone already says how many maps the series has.
    if live.get("format") not in (None, f"BO{SERIES_LENGTH}"):
        return Parsed(problem="live_data_format_mismatch")
    home, away = _finished_maps(live.get("home_stats")), _finished_maps(live.get("away_stats"))
    if not home and not away:
        return Parsed()
    if len(home) != len(away):
        return Parsed(problem="inconsistent_map_stats")
    if len(home) > 1 or (live.get("home_score") or 0) + (live.get("away_score") or 0) > 1:
        return Parsed(problem="result_first_seen_after_map_two")
    return _read_winner(milestone["details"], live, home[0], away[0])


def _read_winner(details: dict, live: dict, home: dict, away: dict) -> Parsed:
    home_stats, away_stats = home["stats"], away["stats"]
    if home.get("period") != "period_1" or away.get("period") != "period_1":
        return Parsed(problem="inconsistent_map_stats")
    if home_stats.get("map_forfeit") or away_stats.get("map_forfeit"):
        return Parsed(problem="map_one_forfeited")
    flags = (home_stats.get("winner"), away_stats.get("winner"))
    if flags not in ((1, 0), (0, 1)):
        return Parsed(problem="ambiguous_map_winner")
    series = (live.get("home_score"), live.get("away_score"))
    if series != flags or _rounds_contradict(live, home_won=flags[0] == 1):
        return Parsed(problem="ambiguous_map_winner")
    home_id, away_id = details["home_competitor_id"], details["away_competitor_id"]
    winner, loser = (home_id, away_id) if flags[0] else (away_id, home_id)
    return Parsed(outcome=MapOneOutcome(winner, loser, home_stats["map_end_at"], home_stats.get("map_name")))


def _rounds_contradict(live: dict, home_won: bool) -> bool:
    """Round scores are not always published; when they are, they must agree."""
    home = (live.get("home_periods") or {}).get("period_1")
    away = (live.get("away_periods") or {}).get("period_1")
    if home is None or away is None:
        return False
    return home == away or (home > away) != home_won


def milestone_problem(milestone: dict, event_ticker: str) -> str | None:
    details = milestone.get("details") or {}
    if details.get("main_game_event_ticker") != event_ticker:
        return "milestone_for_another_event"
    if not details.get("home_competitor_id") or not details.get("away_competitor_id"):
        return "milestone_missing_competitors"
    return None


def is_best_of_three_cs2(milestone: dict) -> bool:
    details = milestone.get("details") or {}
    return details.get("game") == "CS2" and details.get("num_periods") == SERIES_LENGTH


def competitor_id(market: dict) -> str | None:
    return (market.get("custom_strike") or {}).get("esports_competitor")


def match_loser_market(markets: list[dict], outcome: MapOneOutcome) -> dict | None:
    """The loser's full-match market, only if the event's two markets are
    exactly the match's two competitors."""
    if len(markets) != 2 or {competitor_id(m) for m in markets} != {outcome.winner_id, outcome.loser_id}:
        return None
    return next(m for m in markets if competitor_id(m) == outcome.loser_id)


@dataclass(frozen=True)
class Quote:
    yes_price_cents: int | None = None
    problem: str | None = None


def _is_on_grid(price_cents: int, price_ranges: list[dict]) -> bool:
    for band in price_ranges:
        start, end, step = (round(float(band[key]) * 10_000) for key in ("start", "end", "step"))
        price = price_cents * 100
        if start <= price <= end and (price - start) % step == 0:
            return True
    return False


def price_order(book: Book, price_ranges: list[dict], min_spread_cents: float) -> Quote:
    """Buy NO one cent inside the YES ask, i.e. offer YES at ask - 1."""
    bid, ask = book.best_bid, book.best_ask
    if bid is None or ask is None or not 0 < bid < ask < 100:
        return Quote(problem="no_valid_two_sided_quote")
    if round(ask - bid, 4) < min_spread_cents:
        return Quote(problem="spread_too_narrow")
    price = round(ask - 1, 4)
    if price <= bid:
        return Quote(problem="order_would_cross")
    if price != int(price) or not _is_on_grid(int(price), price_ranges):
        return Quote(problem="price_not_on_market_grid")
    return Quote(yes_price_cents=int(price))
