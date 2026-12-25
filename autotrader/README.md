# Autotrader

Trades Kalshi CS2 match-winner markets. `strategies/` decides what to trade,
`orders/` executes it, `storage/` persists it, `web/` is the dashboard.

## Strategies

Choose any number under **Active strategies** on the dashboard. The global
start and arm controls apply to every selected strategy; each post-only
strategy also has its own live switch. Existing positions and orders keep
being managed when a strategy is deselected. Map-one fade
also paper trades in the background (on by default), whatever is selected and
even while the trader is stopped. Each strategy runs on its own thread.

| Strategy | Behaviour |
|---|---|
| Pre-match filters (default) | Unchanged: enters before the match, stop-loss / take-profit / settlement exits |
| Fade map-one loser (BO3) | Below |
| Favorite rebound | Below |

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
historical candle replay. Paper is the default; live requires selection,
start, arm and its **Live when armed** setting. Signal records and the live
switch status are available at `/api/favorite-rebound`.

The historical research was exploratory. Paper fills are estimates; a positive
historical replay does not establish live profitability.

### Shared exposure and new strategies

Live strategies reserve each match atomically before ordering. The first to
reserve it wins; other live strategies skip that match. Reservations do not
expire, protecting against uncertain order outcomes and netted positions.
Existing open live positions are reserved on startup. Paper orders do not
reserve matches. The bet size is shared and applies per match, not as an
account-wide spending limit.

To add a strategy, implement the `Strategy` protocol, give it a unique name,
register its label, start it in its own `Runner`, and add any strategy-specific
controls. Use the shared `OrderEngine` for post-only orders and maintain
records under that strategy name. Other live execution paths must reserve the
match using `Store.claim_live_event` before submitting an order. The global
start and arm controls must gate real orders. Supply tests for signals, risk
controls, order recovery and strategy interactions.

### Fade map-one loser

1. After map one of a CS2 best-of-three, take the **loser's** full-match market.
2. If YES bid and ask are valid and at least 4¢ apart, place a post-only,
   buy-NO order one cent inside the YES ask. YES 40/50 means NO at 51¢, sent as
   `side=ask, price=0.49` (selling YES at 49¢).
3. One attempt per match. The order expires after 10 minutes. Filled contracts,
   including partial fills, are held to settlement. No stop-loss or take-profit.

## Operating it

**Paper (default).** Nothing to set up: **Background paper trading** is on.
Results appear in the *Map-one fade* section; `/api/map-fade` returns net P&L
per signal, fills, missed signals and missing data, grouped by match and by day
(New York time). The logs carry a `watching:` line every 5 minutes.

**Live.** Requires all of: the strategy active, the trader started, **Map-one
fade orders = Live when armed**, and the armed switch. Read the limitations
first. The armed switch is shared with pre-match and may already be on.

**Stop.** Turning background paper trading off, with the trader stopped, cancels
resting paper orders. Stopping or disarming cancels resting live ones. Filled
contracts stay held.

| Setting | Default | Meaning |
|---|---|---|
| Bet per match | $5 | Contracts = bet ÷ NO price, rounded down (shared with pre-match) |
| Min spread | 4¢ | |
| Order lifetime | 600 s | Set as the exchange expiry and also canceled by us |
| Signal window | 60 s | How long after receiving a result a narrow spread, stale quote, etc. is retried |
| Max result age | 300 s | Results received later than this after map end are recorded as missed |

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
- Only takers buying YES fill it. Trades at our price consume the queue first; a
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

Same DynamoDB table, no infrastructure change: `SIGNAL#map_one_fade` (one item
per match), `GAP#map_one_fade` (missing data), `TAPE#<event>` (book and trades).

## Tests

From the repository root, with `requests`, `cryptography` and `boto3` installed:

```bash
python -m unittest discover -s autotrader -t .
```

## Deployment

Pushing changes under `autotrader/` to `main` builds and pushes the image
(`.github/workflows/autotrader-docker-image.yml`), and App Runner deploys it
automatically. Deploying starts paper collection; it changes no real trading.
