# Strategies tried

A running record of every strategy idea examined, including failures, so a
new search can skip dead ends. Read it before choosing candidates and add to
it after every search (see [README](README.md#strategy-log)). Scripts from
each search are kept under [research/](research/).

Each entry gives the rule in a sentence, the evidence, and the condition
that would justify looking again. Results are historical simulations unless
labelled paper or live. Unless stated otherwise, the market is Kalshi CS2
full-match winner (`KXCS2GAME`) and amounts are cents per contract.

## Summary

| Strategy | Status | Last checked | Verdict |
| --- | --- | --- | --- |
| [Map-one loser fade, passive](#map-one-loser-fade-passive) | live | 2026-12-24 | Lead; paper test continuing |
| [Favorite rebound](#favorite-rebound) | live | 2026-12-24 | Exploratory; filter chosen after results |
| [Two-way quotes between maps, side books](#two-way-quotes-between-maps-side-books) | live | 2026-12-25 | Passed unseen October test; went live at $1 without a paper test |
| [Valorant map-one loser fade](#valorant-map-one-loser-fade) | parked | 2026-12-24 | Positive but marginal; research is CS2-only for now |
| [Pre-match price band with stop-loss and take-profit](#pre-match-price-band-with-stop-loss-and-take-profit) | retired | 2026-12 | Break-even before fees, loss after |
| [Generic dip buying](#generic-dip-buying) | rejected | 2026-12 | Loses after fees; drop adds nothing |
| [Rebound on all teams, not only favorites](#rebound-on-all-teams-not-only-favorites) | rejected | 2026-12-24 | 39% wins; underdog part roughly flat |
| [Map-pick context after a map-one loss](#map-pick-context-after-a-map-one-loss) | rejected | 2026-12 | No evidence; veto data unverified |
| [Paired purchase of both teams](#paired-purchase-of-both-teams) | rejected | 2026-12 | Gaps vanish after fees |
| [Passive longshot fading](#passive-longshot-fading) | rejected | 2026-12 | Reversed on later data |
| [Kalshi–Polymarket pre-match gap](#kalshipolymarket-pre-match-gap) | rejected | 2026-12 | Near zero later; negative with delay |
| [Pre-match passive NO inside the spread](#pre-match-passive-no-inside-the-spread) | rejected | 2026-12 | Failed frozen test; adverse selection |
| [Generic momentum, reversal and trade pressure](#generic-momentum-reversal-and-trade-pressure) | rejected | 2026-12 | No candidate |
| [Map-two rebound](#map-two-rebound) | rejected | 2026-12-24 | Weaker than favorite rebound |
| [Map-one fade filtered by tier or pre-match price](#map-one-fade-filtered-by-tier-or-pre-match-price) | rejected | 2026-12-24 | No subgroup beats the plain rule in both periods |
| [Map-one fade with exit at map-two start](#map-one-fade-with-exit-at-map-two-start) | rejected | 2026-12-24 | Exit loses ~3¢; hold to settlement |
| [Map-one fade limit price and expiry variants](#map-one-fade-limit-price-and-expiry-variants) | rejected | 2026-12-24 | Live settings (ask − 1, 10 min, spread ≥ 4) already best |
| [Map-one fade yielding to favorite rebound](#map-one-fade-yielding-to-favorite-rebound) | idea | 2026-12-24 | 19 conflicts; too few to act on |
| [Dota 2 map-one loser fade](#dota-2-map-one-loser-fade) | rejected | 2026-12-24 | Frozen CS2 rule flat |
| [Favorite rebound in Valorant and Dota 2](#favorite-rebound-in-valorant-and-dota-2) | rejected | 2026-12-24 | Few signals, negative |
| [Map-two equalizer fade](#map-two-equalizer-fade) | rejected | 2026-12-24 | Failed frozen October–December test |
| [Map-one winner's book as a fade add-on](#map-one-winners-book-as-a-fade-add-on) | rejected | 2026-12-24 | Negative October–December |
| [Buying the winner after the match result](#buying-the-winner-after-the-match-result) | rejected | 2026-12-24 | Price already 99–100¢ |
| [Fair price from the pre-match price](#fair-price-from-the-pre-match-price) | rejected | 2026-12-24 | Reversed October–December |
| [Buying the map-one winner on a map-two dip](#buying-the-map-one-winner-on-a-map-two-dip) | rejected | 2026-12-24 | Flat October–December |
| [Elo model against the pre-match price](#elo-model-against-the-pre-match-price) | rejected | 2026-12-24 | Market forecasts better |
| [Pre-match total maps against the match price](#pre-match-total-maps-against-the-match-price) | rejected | 2026-12-24 | 45¢ average spread |
| [Arbitrage between equivalent map books](#arbitrage-between-equivalent-map-books) | rejected | 2026-12-24 | Too rare and small |
| [Single fade order in the map-two or total-maps books](#single-fade-order-in-the-map-two-or-total-maps-books) | rejected | 2026-12-24 | Thin fills, no edge |
| [Map-one fade that waits for the spread to widen](#map-one-fade-that-waits-for-the-spread-to-widen) | rejected | 2026-12-24 | Negative October–December |
| [Two-way quotes between maps, match market](#two-way-quotes-between-maps-match-market) | rejected | 2026-12-24 | Flat October–December |
| [Two-way quotes in the map-two books before map one](#two-way-quotes-in-the-map-two-books-before-map-one) | rejected | 2026-12-25 | Failed frozen test; few fills |
| [Match-start detection from candles](#match-start-detection-from-candles) | abandoned | 2026 | Candle data too unreliable |
| [Favorite down 0–3 in rounds](#favorite-down-03-in-rounds) | idea | 2026-12 | Untested; needs round-level data |

## Map-one losers stopped being overpriced in October

Price of the map-one loser after map one minus how often it won, CS2 match
market, by month of 2026: June +6.7¢, July +4.7¢, August +7.0¢, September
+5.4¢, October 0.0¢, November +0.7¢, December +1.9¢. Most ideas that looked
good before October were riding this and failed afterwards. The live map-one
fade still made money on its wide-spread trades (October +2.9¢, November
+1.7¢, December +6.8¢ per signal), but with a 90 s delay October was −0.6¢.
Judge new ideas mainly on data from October 2026 on.

## Live and paper

### Map-one loser fade, passive

After map one of a best-of-three, post a NO bid one cent inside the loser's
YES ask when the spread is at least 4¢; hold to settlement. Full record:
[cs2-map-one.md](cs2-map-one.md). Historical replay positive in every month
but sensitive to a one-minute delay, and most of the
overpricing it relied on [faded in October](#map-one-losers-stopped-being-overpriced-in-october). Paper: 27 finished orders by
2026-12-24, +9.7¢ per order. Live since 2026-12-24 at $1 per match.

### Favorite rebound

Within three hours of scheduled start, take the first move of at least 20¢
over five minutes with a 4–10¢ spread and at least 10 contracts traded. If it
was a drop and the midpoint is still above 50¢, post a YES bid one cent above
the bid for 10 minutes; hold to settlement. Rule in
[autotrader/README.md](../autotrader/README.md#favorite-rebound).

Discovery, May–December 2026, using exchange trades as the fill proxy: all
teams gave 900 signals, 636 fills and +2.22¢ per signal (95% interval −0.06¢
to +4.47¢). The favorite-only filter was chosen after seeing that $18 of the
$19.99 profit came from favorites: 73.4% winning fills and 20 of 26
profitable weeks, at about 5 fills a week. Its losing weeks never overlapped
the map-one fade's. Needs fresh data before it is trusted. Live since
2026-12-24 at $1 per match.

## Candidates

### Two-way quotes between maps, side books

After map one, quote both sides of the map-two winner and total-maps books
each minute when the spread is at least 6¢, treating all three as one
position of at most one contract. After 6 minutes only shrink it; stop at map
two and hold leftovers. Frozen test on unseen October data: 751 matches,
+1.85¢ per match (+0.58¢ to +3.06¢), 5 of 5 weeks. October–December: 1,942
matches, +$37.80, 12 of 13 weeks. Requiring trades 1¢ further past our price
leaves October at +0.84¢ (−0.23¢ to +2.13¢). Earlier versions without the
6-minute limit failed their frozen tests. Full record:
[cs2-map-break-quotes.md](cs2-map-break-quotes.md).
**Next:** judge live results after 200 traded matches.

## Parked

Positive results set aside because research is limited to CS2 for now
(decided 2026-12-24).

### Valorant map-one loser fade

The CS2 map-one fade, unchanged, on Kalshi Valorant best-of-three
(`KXVALORANTGAME`). 2026-06-17 to 12-20: 452 signals, 288 fills, 75% winning
fills, +3.49¢ per signal (95% interval +0.14¢ to +6.65¢), 17 of 27 weeks
profitable, about 11 fills a week. With a 90 s delay or Kalshi's map-market
clock the interval includes zero. Full record:
[valorant-map-one.md](valorant-map-one.md).
**Revisit only if** research widens beyond CS2; the next step would then be
a forward paper test.

## Rejected and retired

### Fair price from the pre-match price

Turn the pre-match price into a per-map win chance (match chance =
p²(3 − 2p)) and trade when the price after a map is off that value. Selling
the 0–1 team above p² on spreads under 4¢ gave +2.76¢ per signal (−0.54¢ to
+6.04¢) before October, then −4.33¢ (−8.01¢ to −0.81¢). Selling the 1–1
equalizer at least 5¢ above p gave +6.99¢ (+1.08¢ to +13.03¢), then −1.84¢
(−8.81¢ to +5.64¢).
**Revisit only if** a per-map win chance better than the market's is found.

### Buying the map-one winner on a map-two dip

During map two, bid for the map-one winner when its price drops to 20–40¢.
Best cell of a 123-cell scan before October: 360 signals, +6.66¢ (+1.89¢ to
+11.58¢). October–December: 347 signals, −0.10¢ (−3.56¢ to +3.52¢). This
also covers the old map-two rebound idea.
**Revisit only if** round scores with receipt times are available.

### Elo model against the pre-match price

Team ratings from PandaScore results, 4,016 team rows. Log-loss 0.661
against the market's 0.601; an 80/20 market blend was also worse (0.606).
Trading the gaps lost 5.9¢ per signal taking and 1.3¢ passively.
**Revisit only if** inputs go beyond results, such as rosters or map vetoes.

### Pre-match total maps against the match price

Compare the over-2.5-maps price with the value implied by the match price.
197 matches, average spread 45¢, no edge.
**Revisit only if** the pre-match spread falls below about 10¢.

### Arbitrage between equivalent map books

After map one, over 2.5 maps, "map-one loser wins map two" and "map-one
winner doesn't win map two" pay the same. Buying one and selling another at
a locked-in profit was possible in under 0.4% of minutes, in 9–17 of about
630 matches per direction, for about 2¢.
**Revisit only if** live order books show larger or more frequent gaps.

### Single fade order in the map-two or total-maps books

After map one, post one passive order in these books, either fading the
map-one loser or following whichever book looked mispriced. No version had
an interval above zero in October 30 – November 25, and fills were thin.
**Revisit only if** volume in these books grows several times over.

### Map-one fade that waits for the spread to widen

Keep watching through the break and post the map-one fade whenever the
spread first reaches 4¢. Before October: 551 signals, +5.58¢ (+2.87¢ to
+8.28¢), 14 of 15 weeks. October–December: 323 signals, −3.12¢ (−7.8¢ to
+1.09¢), 4 of 13 weeks.
**Revisit only if** map-one losers become consistently overpriced again.

### Two-way quotes between maps, match market

Between maps, quote both sides of the match market each minute when the
spread is at least 4¢, holding at most one contract. Before October: 2,378
breaks, +3.08¢ (+1.71¢ to +4.46¢). October–December: 1,953 breaks, +0.04¢
(−1.5¢ to +1.6¢). A 6¢ minimum gave +1.53¢ (−0.23¢ to +3.52¢) later.
**Revisit only if** the [side-book version](#two-way-quotes-between-maps-side-books)
passes its paper test.

### Two-way quotes in the map-two books before map one

Quote both map-two winner books from 25 minutes before map one until it
starts, spread at least 4¢, holding at most one contract. October 30 –
November 25: +1.60¢ per match (+0.51¢ to +2.70¢). Frozen test November 26 –
December 24: +0.98¢ (−0.86¢ to +2.75¢). Only 0.1–0.2 fills a match. Quoting
during map one was also not significant.
**Revisit only if** these books trade more before the match.

### Map-one fade limit price and expiry variants

The live CS2 map-one fade with the YES sell limit at ask − 1, ask, ask + 2 or
ask + 5, expiring after 10 or 30 minutes, with minimum spread 2¢ or 4¢.
The live settings (ask − 1, 10 minutes, spread at least 4¢) gave +4.55¢ per
signal before October and +2.94¢ (interval +0.69¢ to +5.19¢) in
October–December, the best of any variant in the later period. A 30-minute
expiry raised fills from about 55% to 75–80% but not profit (+2.84¢ later).
Higher limits fill less and earn less; a 2¢ minimum spread roughly halves
profit per signal.
**Revisit only if** forward paper data shows fills much below the 55% proxy.

### Map-one fade filtered by tier or pre-match price

The live CS2 map-one fade, split by PandaScore tier, by whether the map-one
loser was the pre-match favorite, and by pre-match price band (30 s delay,
spread at least 4¢). Discovery (before 2026-10-01) and October–December
showed no subgroup clearly better than the whole: tier d +5.42¢ then +3.28¢
per signal, tier c +2.37¢ then +2.59¢ (intervals include zero); loser was
underdog +4.76¢ then +2.55¢, loser was favorite +3.83¢ then +4.51¢. Bands
ranked differently in each period. Filtering would cut volume without a
reliable gain.
**Revisit only if** a filter is proposed on a mechanism and frozen before
testing on new months.

### Map-one fade with exit at map-two start

Instead of holding a filled map-one fade to settlement, buy back as a taker
at map-two start (or five minutes in). Filled fades: discovery 484, hold
+8.14¢ vs exit −3.33¢; October–December 436, hold +4.56¢ vs exit −3.03¢.
The mid moves only about 1¢ our way by map two, so the edge is realised at
settlement and the exit just pays spread and fee.
**Revisit only if** a passive exit or an in-play stop is proposed.

### Dota 2 map-one loser fade

The CS2 map-one fade, unchanged, on `KXDOTA2GAME`, 2026-06-17 to 12-24: 501
signals, 235 fills, 72% winning fills, +0.14¢ per signal (−2.49¢ to
+2.68¢), 16 of 28 weeks profitable. Positive only from October.
**Revisit only if** a Dota-specific reason for map-one overreaction appears.

### Favorite rebound in Valorant and Dota 2

The production favorite-rebound signal code, unchanged, on Valorant and
Dota 2 candles, June–December. Valorant: 35 signals, 23 fills, 52% winning,
−2.46¢ per signal. Dota 2: 37 signals, 23 fills, 57% winning, −1.57¢. The
same replay on CS2 gave 190 signals, 75% winning, +11.15¢, consistent with
the original research.
**Revisit only if** favorite rebound passes its CS2 paper test and these
markets gain volume.

### Map-two equalizer fade

In a CS2 best-of-three at 1–1 after map two, post a NO bid one cent inside
the ask of the team that just equalized (spread at least 4¢, quote 30 s
after map end, 10 minutes, hold). Discovery June–September: 428 signals,
+4.83¢ per signal (+1.42¢ to +8.08¢), 53% winning fills. Frozen before the
October–December test, which gave 403 signals, +0.41¢ (−3.82¢ to +4.68¢),
and −1.40¢ with a 90 s delay. Backing the map-two loser on its own book:
+2.99¢ in discovery, −1.82¢ after. Contracts near 50¢ also make a 75% win
rate impossible.
**Revisit only if** combined with a round-level or veto signal.

### Map-one winner's book as a fade add-on

When the CS2 map-one loser's spread is under 4¢, bid YES one cent above the
bid on the winner's market if its spread is at least 4¢. Economically the
same bet as the fade, on another order book, to add frequency. June–September:
289 extra orders, +1.85¢ per signal (−1.07¢ to +4.65¢). October–December:
219, −0.79¢ (−4.48¢ to +2.89¢). The later period was viewed without a
formal freeze.
**Revisit only if** the fade's paper test shows its 4¢ minimum is too strict.

### Buying the winner after the match result

Buy the CS2 winner's YES just after the match ends, before settlement. At
the PandaScore match end the winner's ask was already 100¢ (no offer) or
99¢ in 98% of 5,874 matches, and the market had repriced in the preceding
minutes. The 33 matches with an ask below 97¢ afterwards were mostly
PandaScore end-time errors.
**Revisit only if** a sub-minute result feed beats the market, which would
mean competing on speed.

### Pre-match price band with stop-loss and take-profit

The original bot: buy a 35–44¢ underdog about three minutes before start,
exit at a 135% gain, a 30% loss or settlement. 450 live positions,
2026-08-30 to 11-10: +$6.86 on $373 before fees, about −$18.84 after
modelled taker fees. Threshold exits lost $37 before fees; settlements made
$44. The UI optimizer's best cost-aware setting returned +14.3% in its
selection period, then −20.8% and −22.5% in the next two.
**Revisit only if** a specific pre-match mispricing is identified; do not
re-run threshold grid searches.

### Generic dip buying

Buy the first drop of 10–25¢ in three minutes at the ask and hold or exit
after 10 minutes. 5,617 entries, June–December: −1.65¢ before fees, −3.13¢
after (95% interval −3.75¢ to −2.53¢). The drop added only 0.07¢ against
teams at similar prices and match states. Subgroups: after a map loss (289)
−1.45¢; spread widened at least 10¢ (227) +0.12¢; favorite trailing 0–1
(227) −8.63¢. All 10-minute exits lost 6–17¢.
**Revisit only if** a specific cause of the drop can be observed in real time.

### Rebound on all teams, not only favorites

The favorite-rebound rule without the midpoint filter, including underdogs
and rises. 39% winning trades; underdogs contributed about $1.60 of the
$19.99. May was −3.62¢ per signal.
**Revisit only if** a separate reason underdogs should rebound appears.

### Map-pick context after a map-one loss

Hypothesis that the market overreacts when the favorite loses map one on its
opponent's pick. No evidence of a separate effect was found, and historical
map-veto coverage was not verified.
**Revisit only if** a reliable veto feed with timestamps becomes available.

### Paired purchase of both teams

Buy both teams' YES contracts when their asks sum below $1. 1,309 events in
November 2026: the apparent gaps vanished after fees, even with perfect
fills, and candles cannot show simultaneous execution.
**Revisit only if** maker fees on both legs are zero and the order book is
recorded.

### Passive longshot fading

Passive orders against cheap teams. +1.62¢ per signal in June–September
discovery, −1.82¢ in October–December with a strict trade-through fill and a
1¢ cost.
**Revisit only if** combined with an observable event.

### Kalshi–Polymarket pre-match gap

Trade Kalshi toward Polymarket's pre-match price when they differ.
+1.78¢ per signal in June–July discovery, +0.05¢ in August (95% interval
−1.65¢ to +1.75¢), negative with a two-minute delay.
**Revisit only if** both venues' quotes are recorded with receipt times.

### Pre-match passive NO inside the spread

Passive NO order inside spreads of at least 4¢, 15 minutes before scheduled
start. Discovery June–September: +0.46¢ per signal over 1,073 signals.
Frozen October–December test: −0.27¢ per signal, −2.54¢ per fill over 916
signals (95% interval −1.16¢ to +0.62¢). The predictive edge among likely
fills was −6.59¢, a sign of adverse selection.
**Revisit only if** order-book history is available to model the queue.

### Generic momentum, reversal and trade pressure

Momentum, short-term reversal, trade-direction pressure, passive spread
capture, paired-contract pricing and historical team strength across 7,311
events. No candidate survived. Exchange trade history is available from
Kalshi; historical order books are not.
**Revisit only if** a specific mechanism is proposed.

### Map-two rebound

Buy a team after a sharp drop following map two. Tested alongside favorite
rebound and less convincing; details were not retained.
**Revisit only if** re-run with a full variant log.

### Match-start detection from candles

Infer the real match start from candle activity. Kalshi candle data was too
unreliable for match-timing features.
**Revisit only if** a timestamped live feed replaces candles.

## Ideas not yet tested

### Map-one fade yielding to favorite rebound

The autotrader takes only one position per match, whichever strategy signals
first. Replaying both on CS2 (June–December), 62 matches got both signals.
In 43 they backed the same side; in 19 the map-one fade would sell the team
favorite rebound buys. In those 19 the fade averaged −21¢ per signal and the
rebound +12¢, and the fade signalled first in about half. A rule letting
rebound take precedence (e.g. skip the fade on a pre-match favorite still
inside the rebound window) might help, but 19 matches is far too few.
**Test when** the live logs hold 50 or more such conflicts.

### Favorite down 0–3 in rounds

A 60–80¢ map favorite that loses the first three rounds may be underpriced.
Needs round-by-round scores with receipt times, which the archive lacks.
