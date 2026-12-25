# Strategies tried

A running record of every strategy idea examined, including failures, so a
new search can skip dead ends. Read it before choosing candidates and add to
it after every search (see [README](README.md#strategy-log)).

Each entry gives the rule in a sentence, the evidence, and the condition
that would justify looking again. Results are historical simulations unless
labelled paper or live. Unless stated otherwise, the market is Kalshi CS2
full-match winner (`KXCS2GAME`) and amounts are cents per contract.

## Summary

| Strategy | Status | Last checked | Verdict |
| --- | --- | --- | --- |
| [Map-one loser fade, passive](#map-one-loser-fade-passive) | live | 2026-12-24 | Lead; paper test continuing |
| [Favorite rebound](#favorite-rebound) | live | 2026-12-24 | Exploratory; filter chosen after results |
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
| [Match-start detection from candles](#match-start-detection-from-candles) | abandoned | 2026 | Candle data too unreliable |
| [Favorite down 0–3 in rounds](#favorite-down-03-in-rounds) | idea | 2026-12 | Untested; needs round-level data |

## Live and paper

### Map-one loser fade, passive

After map one of a best-of-three, post a NO bid one cent inside the loser's
YES ask when the spread is at least 4¢; hold to settlement. Full record:
[cs2-map-one.md](cs2-map-one.md). Historical replay positive in every month
but sensitive to a one-minute delay. Paper: 27 finished orders by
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

## Rejected and retired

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

### Favorite down 0–3 in rounds

A 60–80¢ map favorite that loses the first three rounds may be underpriced.
Needs round-by-round scores with receipt times, which the archive lacks.
