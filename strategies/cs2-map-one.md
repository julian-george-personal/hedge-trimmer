# CS2 map-one loser, passive entry

**Status:** paper (forward test started 2026-12-19)
**Research date:** 2026-12-18
**Market:** Kalshi CS2 best-of-three full-match winner

## Thesis and rule

A team that loses the first map must win the next two to win the match. Its price should fall. A wide spread after the map may allow a patient order to obtain a favorable price from an impatient trader. A competing explanation is that the other trader has fresher information and our order fills primarily when the price is unfavorable.

After a confirmed map-one result, take the losing team's full-match contract when its YES spread is at least 4¢. Offer YES one cent below its ask, equivalently bid for NO at `101 - YES ask` cents. Hold a filled NO contract to settlement. For example, a 40¢ YES bid and 50¢ YES ask imply a 51¢ NO bid. A forward protocol must freeze the result feed, order placement and expiry, fees, fill assumptions, sample size and success criterion before collecting data.

## Evidence and limitations

The research matched 44,162 exchange trades across 1,829 signal windows to archived candle highs. A further sample of 1,498 candle rows and 140 match settlements matched Kalshi, and 1,752 comparable binary map results agreed on the losing team. These checks do not establish full archive coverage or historical order-book depth.

A fixed earlier-period replay from March 31 through June 21, 2026 found 526 signals and 271 modeled fills, with +3.67¢ per signal and a 95% day-grouped interval of +1.06¢ to +6.31¢. A one-cent-per-fill cost sensitivity produced +3.15¢ per signal. The replay used candle trade highs as a fill proxy and assumed zero maker fees. It was a historical replication after discovery, not a prospective live test.

For September through December, a one-contract replay using exchange trade direction and size estimated +1.65¢ per signal across 1,269 signals. Allowing adverse fills at the limit or using Kalshi map settlement as the clock produced intervals including zero. Adding one minute before reading the quote reduced the estimate to +0.02¢ per signal. The archived PandaScore map-end timestamp did not establish when the result became available to a trader, and in-game live coverage was flagged false for all 1,829 signals. Queue position, depth, latency and suspensions were not fully reconstructed. No conclusion about actual fills or repeatable live profit follows from the proxy.

The archive averaged 10.2 eligible signals per calendar day, with a median of eight signals and four modeled fills. Frequency is sample-dependent.

## Forward paper test

Collecting in production from 2026-12-19 00:11 ET. The code is in `autotrader/`; see its README for the fill model.

Rule as collected: result from Kalshi live data, received at most 300 s after map end; spread at least 4¢; post-only NO one cent inside the YES ask; 10 minute expiry; retries for up to 60 s; one attempt per match; hold to settlement; $1 per match (the dashboard's bet size). Changing any of these starts a new sample.

Expected volume, estimated from 1-minute quotes for 379 matches over 2026-12-05 to 12-18: about 4 orders a day (median 3 to 4, range 0 to 13) and at most 2 to 3 filled, since queue position is ignored. This assumes results arrive within 300 s of map end, which was not measured.

### Pass marks

Proposed on 2026-12-19 after 2 orders had been placed and recorded the same day after 5. The paper test ends on sample size, not elapsed time: **100 orders placed and finished** (settled, or expired unfilled). Matches where no order was placed do not count; the dashboard's "Orders" column is the relevant one, not "Signals".

Average profit is net cents per contract, averaged over all finished orders, with an unfilled order counted as zero.

Start real money at $1 per match only if all of these hold at 100 orders:

- no serious bugs: no wrong team, duplicate order or wrong settlement
- at least 90% of map-one results received within 60 s of map end
- average profit above zero

If the average is between -3 cents and zero, continue on paper to 200 orders and proceed only if it is then above zero. Below -3 cents, stop. This is a rough filter: at 100 orders, luck alone can move the average by about 6 cents either way. Passing it justifies a small real-money trial, not a conclusion that the strategy is profitable.

### Progress alert

`python3 scripts/paper_test_progress.py` counts finished paper orders, read-only. At 100 and again at 200 it checks every order against Kalshi, applies the pass marks and shows an alert on the Mac. It alerts again on each run until someone clicks OK, and also alerts if it cannot read the records. `--test-alert` shows a sample.

It is meant to run daily as a local scheduled task in the Claude desktop app, with this folder on an up-to-date `main`. The app must be open and the Mac awake. Suggested task instructions:

> Run `python3 scripts/paper_test_progress.py` with a 5 minute timeout. Do not change any files, settings or AWS resources. If it reports no new milestone, reply with the order count only. Otherwise repeat its full output and explain the result in plain language.

## Next test

Freeze a forward paper protocol and collect result receipt times, order-book updates, trades, order decisions and settlement. Report missed signals and reasons alongside net profit per signal, fills, and day-grouped uncertainty. Compare results under conservative queue and latency assumptions. Confirm the current fee schedule and actual availability of a reliable result feed. The opponent-map-pick explanation remains unverified.

Sources: [Kalshi historical trades](https://docs.kalshi.com/api-reference/historical/get-historical-trades), [Kalshi order-book updates](https://docs.kalshi.com/websockets/orderbook-updates), [Kalshi fees](https://kalshi.com/fee-schedule), [PandaScore coverage](https://developers.pandascore.co/docs/getting-started).
