# Strategy research

This directory records trading hypotheses and the evidence needed to evaluate them. Use [template.md](template.md) for each candidate and keep a dated record of all variants examined, including failures. [cs2-map-one.md](cs2-map-one.md) records the current lead.

## Research workflow

1. Define the market, mechanism, observable trigger, alternative explanation, benchmark, and falsification criterion. Explain domain mechanics in plain language.
2. Inventory data sources and coverage. Check a sample against primary exchange and event records. Record event time, publication or receipt time, timestamp precision, missingness, joins, and revisions. Exclude information unavailable at the decision time.
3. Explore a designated discovery period. Log every variant, sample and change, including parameters, selection criteria and results. Include failed signals and comparable controls. Do not select events by their eventual outcome.
4. Freeze one candidate before inspecting a genuinely untouched chronological confirmation period. Specify eligibility, signal, sizing, order, latency, fill model, costs, exit, benchmark, sample size and success criterion. Keep related observations together. If the candidate or assumptions were informed by the period, label it exploratory and use fresh forward data.
5. Evaluate all eligible signals, including missed and unfilled orders. Report sample size, missing data, fills, net profit per signal and per fill, exposure, losses, and uncertainty grouped by match or day. Stress latency, queue position, depth, spreads, fees, suspensions and adverse selection. Compare with a simple baseline. Account for the number of ideas explored when interpreting evidence.
6. Run a forward paper test using observed timestamps and conservative fills. Record the frozen rule and stopping criteria before collection. Review data quality and discrepancies before considering deployment.

Status labels are **idea**, **discovery**, **confirmation**, **paper**, **live**, and **retired**. A historical result alone does not establish live profitability. Record decisions and limitations at each stage.

For Astra or another research agent, provide the target markets and access constraints, then ask it to follow this workflow, maintain the variant log, verify primary sources and produce a completed strategy record. An inconclusive result is acceptable.

References: [CFA Institute on backtesting and simulation](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/backtesting-and-simulation), [Bailey et al. on backtest overfitting](https://escholarship.org/uc/item/4hn4t174).
