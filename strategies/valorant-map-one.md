# Valorant map-one loser fade, passive

**Status:** parked, as research is CS2-only for now (historical, frozen
rule on new markets)
**Owner and date:** research agent, 2026-12-24
**Market and contract:** Kalshi Valorant full-match winner (`KXVALORANTGAME`),
best-of-three

## Comparison with the benchmark

Historical simulation, games starting 2026-06-17 to 12-20 (27 weeks, Monday
to Sunday, New York time). One contract per signal, quote read at the first
minute candle closing at least 30 s after the PandaScore map-one end, fill
when a later trade prints strictly through the limit within 10 minutes,
zero maker fees, held to settlement. The benchmark is the CS2 map-one fade
replayed the same way over the same weeks.

| Strategy | Wins / fills | Profitable / total weeks | Fills per week | Inactive weeks | Net profit | Worst week | Max drawdown |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Candidate (Valorant) | 216 / 288 (75%) | 17 / 27 | 10.7 | 2 | $15.77 | −$1.63 | $2.64 |
| Benchmark (CS2) | 712 / 946 (75%) | 20 / 27 | 35.0 | 1 | $64.30 | −$2.26 | $4.29 |
| Both together | 928 / 1,234 (75%) | 20 / 27 | 45.7 | 0 | $80.07 | −$3.10 | $4.94 |

- Net profit per eligible signal: passive +3.49¢ (452 signals, 95%
  day-grouped interval +0.14¢ to +6.65¢); immediate sale at the bid after
  taker fees −1.40¢. As with CS2, the result depends on the passive fill.
- Comparable opportunities without the trigger were not tested separately;
  the rule was copied unchanged from CS2, so there was no selection on
  Valorant data.
- The whole Valorant sample is fresh for this rule: nothing was tuned on it.
  It is still historical and relies on a candle-based fill proxy.

## Thesis

- Mechanism: identical to [the CS2 rule](cs2-map-one.md). Valorant
  best-of-three series have the same structure (the map-one loser must win
  two straight maps), and the full-match spread widens after each map. A
  patient order may get a good price from an impatient trader. Alternative:
  the filling trader has fresher information.
- Trigger: map-one result with a YES spread of at least 4¢ on the loser's
  full-match market.
- Entry: post-only NO bid one cent inside the loser's YES ask, 10-minute
  expiry, hold to settlement, one attempt per match.
- Benchmark and falsification: CS2 map-one fade over the same weeks. A
  forward paper average at or below zero after 100 finished orders would
  reject it.

## Data and audit

- Kalshi `KXVALORANTGAME` markets and one-minute candles (live and
  historical endpoints), 1,289 events from 2026-06-17 to 12-24. PandaScore
  Valorant match and map results, matched by team name or acronym and
  scheduled time: 1,148 events matched, 1,050 best-of-three; series results
  agreed with Kalshi settlement in every matched event.
- Kalshi's map-one market closed a median 124 s after the PandaScore map end
  (interquartile range 34–215 s), similar to CS2.
- Kalshi live data already reports Valorant matches in the same shape the
  CS2 feed reads (`format: BO3`, per-map `map_end_at` and `winner`), checked
  on one completed match. Receipt delay for Valorant has not been measured.
- Scratch scripts: [research/2026-12-24](research/2026-12-24/).

## Discovery and variants

| Date | Period | Variant and rationale | Sample | Result | Decision |
| --- | --- | --- | --- | --- | --- |
| 2026-12-24 | Jun–Dec | Frozen CS2 rule, quote 30 s after map end | 452 signals, 288 fills | +3.49¢ per signal (+0.14¢ to +6.65¢) | Candidate |
| 2026-12-24 | Jun–Dec | Quote 90 s after map end | 453 signals | +2.85¢ (−0.34¢ to +5.83¢) | Sensitivity |
| 2026-12-24 | Jun–Dec | Kalshi map-one market close as the clock | 443 signals | +2.63¢ (−0.94¢ to +5.92¢) | Sensitivity |
| 2026-12-24 | Jun–Dec | No fills in the first minute | 452 signals | +2.87¢ | Sensitivity |
| 2026-12-24 | Jun–Dec | Losing orders fill at touch (adverse) | 452 signals | +2.60¢ | Sensitivity |
| 2026-12-24 | Jun–Dec | No spread minimum | 933 signals | +2.46¢ (+0.09¢ to +4.74¢) | Not adopted |
| 2026-12-24 | Jun–Dec | Same frozen rule on Dota 2 | 501 signals | +0.14¢ (−2.49¢ to +2.68¢) | Rejected |

By month (signals, cents per signal): June 45, −7.71; July 68, +7.60;
August 49, +8.65; September 40, −0.45; October 28, −1.07; November 168,
+4.93; December 54, +3.76. Weekly P&L correlation with CS2 was 0.19, and 4
of 27 weeks lost in both.

## Decision and outstanding questions

- For: the rule was frozen before any Valorant data was seen and is
  positive on all clocks and fill assumptions tested, with a 75% win rate
  matching CS2.
- Against: the interval only just excludes zero, and includes it with a 90 s
  delay or the Kalshi clock. Eight ideas were tested in this search, so a
  marginal result is expected by chance. Weekly consistency (17/27) is below
  the CS2 benchmark, about 11 fills a week, and Dota 2 did not replicate.
- Next: a forward paper test with the CS2 protocol (100 finished orders,
  same pass marks), after confirming the result feed's checks accept
  Valorant round scores and measuring result receipt delay.
