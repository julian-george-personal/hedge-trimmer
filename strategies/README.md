# Strategy research

This directory records trading hypotheses and the evidence needed to evaluate them. Use [template.md](template.md) for each candidate and keep a dated record of all variants examined, including failures. [cs2-map-one.md](cs2-map-one.md) records the current lead, [cs2-map-break-quotes.md](cs2-map-break-quotes.md) the newest live strategy and [valorant-map-one.md](valorant-map-one.md) the same rule on Valorant. [tried.md](tried.md) lists every strategy examined so far.

## Strategy log

Before a search, read [tried.md](tried.md) and skip anything rejected there
unless its revisit condition is met. After a search, add every idea tested,
including failures and variants abandoned early: the rule in a sentence, the
period and sample, the result, the verdict, and what would justify looking
again. Update the summary table and the status of existing entries. Save the
search's scripts under `research/<date>/` so its numbers can be reproduced,
and commit them with the log.

## Reviewing live trades

`python3 -m scripts.review_trades` prints live totals per strategy and flags
trades that look wrong: the wrong map-one winner, a profit that doesn't match
Kalshi's results, or an order that was never confirmed. Add
`--match <team or event ticker>` to see every order sent in a match, whether it
filled, the prices at the time and any errors. It only reads, and needs AWS access.

Records, prices and logs have no expiry date. Two things are not saved: the
time Kalshi corrects a map result (only that it was wrong), and prices while
no strategy is watching a match.

## Search priorities

Research is limited to CS2 markets, where the trader has domain experience
(decided 2026-12-24). Other esports are out of scope unless the user asks.

When asked to find more strategies, use these priorities in descending order.
They guide which ideas to pursue and how to rank them. Apply the research
workflow below to every candidate.

1. **Consistency and net profit.** Look for positive returns after costs that
   persist across weeks. Compare candidates with the map-one strategy over the
   same complete weeks, using the same sizing and fill assumptions. Roughly
   75% winning trades and 75% profitable weeks are useful reference points,
   not pass marks. Report fills per week, inactive weeks, worst week and
   maximum drawdown so a high win rate doesn't hide rare trades or large losses.
2. **Realistic execution.** Test the same signal with a passive limit order
   and an immediate trade at the available bid or ask. Compare net profit per
   eligible signal, counting unfilled orders as zero. Check what survives fees,
   slower entry and a worse queue position. Explain how much the result depends
   on getting a favorable fill.
3. **Observable events.** Start with a specific change a trader could detect
   in real time, such as a confirmed result or a sudden quote move. Explain why
   the market might misprice it. Compare with similar opportunities at the same
   price and spread without the event, using only information available then.
4. **Validation on fresh data.** Record failed variants and any filters chosen
   after seeing results. Freeze the rule and success criteria before testing
   on untouched later data. If the search already used that period, collect
   fresh paper trades. Label exploratory results clearly. For CS2, require
   the edge to hold from October 2026 on: map-one losers
   [stopped being overpriced](tried.md#map-one-losers-stopped-being-overpriced-in-october)
   then, and earlier results mislead.

Lead the comparison with consistency and trading frequency. Show winning
trades over filled trades and profitable weeks over all complete weeks,
including inactive weeks. Separate historical simulations, paper results and
live results. Say when the evidence is too thin to rank candidates.

## Research workflow

1. Define the market, mechanism, observable trigger, alternative explanation, benchmark, and falsification criterion. Explain domain mechanics in plain language.
2. Inventory data sources and coverage. Check a sample against primary exchange and event records. Record event time, publication or receipt time, timestamp precision, missingness, joins, and revisions. Exclude information unavailable at the decision time.
3. Explore a designated discovery period. Log every variant, sample and change, including parameters, selection criteria and results. Include failed signals and comparable controls. Do not select events by their eventual outcome.
4. Freeze one candidate before inspecting a genuinely untouched chronological confirmation period. Specify eligibility, signal, sizing, order, latency, fill model, costs, exit, benchmark, sample size and success criterion. Keep related observations together. If the candidate or assumptions were informed by the period, label it exploratory and use fresh forward data.
5. Evaluate all eligible signals, including missed and unfilled orders. Report sample size, missing data, fills, net profit per signal and per fill, exposure, losses, and uncertainty grouped by match or day. Stress latency, queue position, depth, spreads, fees, suspensions and adverse selection. Compare with a simple baseline. Account for the number of ideas explored when interpreting evidence.
6. Run a forward paper test using observed timestamps and conservative fills. Record the frozen rule and stopping criteria before collection. Review data quality and discrepancies before considering deployment.

Status labels are **idea**, **discovery**, **confirmation**, **paper**, **live**, and **retired**. A historical result alone does not establish live profitability. Record decisions and limitations at each stage.

For Astra or another research agent, provide the target markets and access constraints, then ask it to apply the search priorities, follow this workflow, maintain the variant log, verify primary sources and produce a completed strategy record. An inconclusive result is acceptable.

References: [CFA Institute on backtesting and simulation](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/backtesting-and-simulation), [Bailey et al. on backtest overfitting](https://escholarship.org/uc/item/4hn4t174).
