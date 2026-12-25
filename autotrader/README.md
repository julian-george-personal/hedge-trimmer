# Autotrader

Trades Kalshi CS2 match-winner markets. `strategies/` decides what to trade,
`orders/` executes it, `storage/` persists it, `web/` is the dashboard.

## Strategies

The dashboard shows active strategies and bet history. It opens on live bets.
Use **Paper bets** to see simulated orders and prematch dry runs.

### Change trading settings

Edit [strategy_config.json](strategy_config.json) and merge the change into
`main`. Each strategy has its own mode (`off`, `paper`, or `live`), dollar
budget per match, and signal settings. Pull requests validate the config and
run unit tests. A successful main build deploys the config with the application,
and each worker reads it on startup. Mode changes take effect as the new
deployment replaces the old workers.

```sh
python -m autotrader.configuration
python -m unittest discover -s autotrader -t .
```

Set a strategy to `off` to stop new entries. The order manager still reconciles
existing orders and positions. Resting post-only orders are canceled when
their mode changes, and filled contracts are held to settlement.

| Strategy | Behaviour |
|---|---|
| Pre-match filters (default) | Unchanged: enters before the match, stop-loss / take-profit / settlement exits |
| Fade map-one loser (BO3) | Below |
| Favorite rebound | Below |
| Two-way quotes between maps | Below |

### Favorite rebound

For each CS2 match, inspect Kalshi's one-minute market candles from the
scheduled start to three hours afterward. Select the first move of at least
20 cents in either direction over the preceding five-minute candle window,
with a current spread of 4–10 cents, prior spread of 1–10 cents, and at least
10 contracts traded in that window. If that first move is downward and the
current midpoint is still above 50 cents, bid one cent above the YES bid,
post-only, for up to 10 minutes, then hold fills to settlement. If the first
qualifying move was upward or the price was not a favorite, skip the match.

Only completed candles are used. A signal more than 90 seconds old is missed,
and the current order book must still satisfy the price, move and spread
requirements. These live checks mean actual decisions can differ from the
historical candle replay. Set its mode in the repo config. Signal records and the live
mode are available at `/api/favorite-rebound`.

The historical research was exploratory. Paper fills are estimates; a positive
historical replay does not establish live profitability.

### Two-way quotes between maps

Between maps one and two of a best-of-three, "over 2.5 maps", "map-one loser
wins map two" and the reverse of "map-one winner wins map two" are the same
bet. The strategy earns the spread on those three markets, treating them as
one position. Evidence and risks are in the
[research record](../strategies/cs2-map-break-quotes.md).

1. Start 90 seconds after map one ends, rounded up to the minute.
2. Each minute, in every book at least 6¢ wide, post a buy one cent above the
   bid and a sell one cent below the ask. Orders are post-only and expire with
   the minute.
3. `bet_per_match_dollars` is the quote size and net position limit in
   contracts, since a contract costs at most $1. $1 means one contract. Orders
   that would add to a position are canceled as soon as a fill is seen. Orders
   in several books can fill before that, so up to three contracts, and up to
   $3 at $1 per match, can briefly be on one side.
4. After `two_way_minutes`, only post orders that shrink the position.
5. Stop after `quote_minutes`, or earlier if live data shows map two or goes
   missing. Leftovers are held to settlement.

The fixed stop exists because live data may not show a map's start while it is
being played. A match another live strategy already reserved is skipped, which
includes most matches where the map-one fade placed an order. One record per
match holds the filled orders, and `/api/map-break-quotes` returns them.
`TAPE#<event>` stores each book as it was quoted.

### Shared exposure and new strategies

Live strategies reserve each match atomically before ordering. The first to
reserve it wins; other live strategies skip that match. Reservations do not
expire, protecting against uncertain order outcomes and netted positions.
Existing open live positions are reserved on startup. Paper orders do not
reserve matches. The bet size is shared and applies per match, not as an
account-wide spending limit.

To add a strategy with new decision logic, implement the `Strategy` protocol,
define its settings schema, and add a single entry in
[the strategy registry](strategies/registry.py) and the config file. The registry
provides the worker factory and dashboard label. The runner starts one worker
per entry, including off strategies so they can manage existing positions.
Use `SignalOrders` for one post-only order per match and the shared order engine.
Strategies that place many orders per match can follow `map_break_quotes/quotes.py`.
Other live execution paths must reserve the match before submitting an order.

### Fade map-one loser

1. After map one of a CS2 best-of-three, take the **loser's** full-match market.
2. If YES bid and ask are valid and at least 4¢ apart, place a post-only,
   buy-NO order one cent inside the YES ask. YES 40/50 means NO at 51¢, sent as
   `side=ask, price=0.49` (selling YES at 49¢).
3. One attempt per match. The order expires after 10 minutes. Filled contracts,
   including partial fills, are held to settlement. No stop-loss or take-profit.

Map-one fade's `signal_window_seconds` controls how long it retries entry
after receiving a map result. `max_result_age_seconds` caps the time since map
end, and `order_lifetime_seconds` sets the order's exchange expiration. The
map-one JSON report at `/api/map-fade` includes fills and net P&L grouped by
match and by day.

## Result source

Kalshi's own milestones and live data (`/milestones`, `/live_data/batch`). Team
identity is the competitor id shared by the milestone and each market, so there
is no name matching. No extra credential is needed. To use another source,
implement `ResultFeed` in `strategies/map_one_fade/feed.py`.

A result is rejected, and recorded as missing data, when it is flagged delayed,
the winner flags, series score or round scores disagree, the match is already
past map one, the milestone is missing or duplicated, or the two markets are not
exactly the match's two teams. Kalshi's map-one market, if already decided, must
agree.

Observed on 2026-12-18/19:

- 76 of 80 sampled best-of-three milestones had usable live data; 4 had none.
  These were mostly finished matches, rewound to map one.
- **How soon live data shows a map result has not been measured.** Check the
  *Result delay* column of paper signals before considering live trading.
- For comparison, Kalshi's map-one market closed 8–295 s after map end
  (typically about 2 min), and map two began 270–1123 s after map one ended.

The timestamps stored are when *we* received the result and the quote; the
feed's map-end time is only used to measure delay and reject old results.
`previous_poll_at` bounds how long the result could have been available before
we saw it.

## Paper fill model

Fills are estimates, replayed from Kalshi's public trades:

- The order joins behind all size offered at its price in a book read just after
  placement, and becomes eligible 1 s later.
- Only takers on the opposite side fill the order. Trades at our price consume the queue first. A
  trade through our price fills us up to that trade's size. Block trades are
  ignored. Cancellations ahead of us are not credited.
- Our order never affects the market, so a real order could behave differently.
- Fees follow the series' fee type at signal time. `KXCS2GAME` currently charges
  makers nothing; an unrecognised fee type is charged at the taker rate. Live
  orders record the fees the exchange charged.

## Limitations

- Everything is polled (results every 3 s, orders every 2 s); no WebSocket.
- Book snapshots and trades are only captured while an order rests, plus the
  quote itself. Gaps over 30 s in order observation are noted on the record.
- Matches that start and finish while the trader is down leave no record. "No
  live data" can also mean a match simply started late.
- A live order whose placement outcome is unknown is looked up, never resent.
  If it cannot be found it is marked `unconfirmed`: check Kalshi by hand.
- Live placement, cancel and fill handling are tested against fakes built from
  Kalshi's documentation, never against the real exchange. Start with a very
  small bet.
- The earlier historical replay assumed a passive fill whenever a later trade
  crossed the limit, and assumed the result was known at map end. A one-minute
  delay cut its apparent profit substantially. Treat it as a lead, not evidence.

## Storage

Same DynamoDB table, no infrastructure change: `SIGNAL#<strategy>` (one item
per match), `GAP#<strategy>` (missing data), `TAPE#<event>` (book and trades).

## Tests

From the repository root, with `requests`, `cryptography` and `boto3` installed:

```bash
python -m unittest discover -s autotrader -t .
```

## Deployment

Pushing changes under `autotrader/` to `main` builds and pushes the image
(`.github/workflows/autotrader-docker-image.yml`), and App Runner deploys it
automatically. The new image uses the strategy modes and sizes in the merged config.
