"""Kalshi's order book lists bids only, on both legs. All prices here are
integer cents on the YES scale: a NO bid at n is a YES ask at 100 - n."""

from dataclasses import dataclass


def to_cents(dollars: str | float) -> float:
    """Cents, keeping any subpenny fraction."""
    return round(float(dollars) * 100, 4)


@dataclass(frozen=True)
class Book:
    yes_bids: dict[float, float]  # price in cents -> contracts
    yes_asks: dict[float, float]

    @property
    def best_bid(self) -> float | None:
        return max(self.yes_bids, default=None)

    @property
    def best_ask(self) -> float | None:
        return min(self.yes_asks, default=None)

    def ask_depth_at(self, price_cents: float) -> float:
        return self.yes_asks.get(price_cents, 0.0)

    def bid_depth_at(self, price_cents: float) -> float:
        return self.yes_bids.get(price_cents, 0.0)

    def top_levels(self, depth: int = 10) -> dict:
        return {
            "yes_bids": [[p, self.yes_bids[p]] for p in sorted(self.yes_bids, reverse=True)[:depth]],
            "yes_asks": [[p, self.yes_asks[p]] for p in sorted(self.yes_asks)[:depth]],
        }


def parse_orderbook(response: dict) -> Book:
    levels = response.get("orderbook_fp") or {}
    yes_bids = {to_cents(price): float(count) for price, count in levels.get("yes_dollars") or []}
    yes_asks = {round(100 - to_cents(price), 4): float(count) for price, count in levels.get("no_dollars") or []}
    return Book(yes_bids=yes_bids, yes_asks=yes_asks)
