# Search of 2026-12-24

Scratch scripts behind the 2026-12-24 entries in [tried.md](../../tried.md)
and [valorant-map-one.md](../../valorant-map-one.md), kept as run so the
numbers can be reproduced. They are not maintained code: paths are
hard-coded to a `/tmp/ht46` scratch directory and assume the repository root
is on `sys.path`.

Order of use:

1. Data: copy `s3://hedge-trimmer-juliangeorge/kalshi` and PandaScore
   `matches.parquet` to scratch; `fetch_maps.py` lists Kalshi map-winner
   markets. For Valorant and Dota 2, run `ingestion/scripts/ingest_series.py`
   with a scratch `--data-root`, then `hist.py <series>` for markets older
   than Kalshi's historical cutoff, and `ps_fetch.py` for PandaScore results.
2. CS2: `join.py` builds `events.parquet`; `stale.py` checks prices after
   the match result; `postmap.py` and `stats.py` replay passive orders after
   maps one and two.
3. Other esports: `xjoin.py`, then `xreplay.py` (map-one fade) and
   `weekly.py` (weekly comparison with CS2); `xrebound.py` runs the
   production favorite-rebound signal on any series' candles.

4. CS2 follow-up: `split.py` splits the map-one fade by tier and pre-match
   price; `exit.py` compares holding with a taker exit at map-two start;
   `ladder.py` tries other limit prices and expiries; `overlap.py` counts
   matches where both live strategies signal.

5. CS2 search of 2026-12-24 to 25. Match market, `disc` before October and
   `conf` after: `fair_value.py`, `fair_rules.py`, `inplay.py`,
   `leader_dip.py`, `elo.py`, `watch_fade.py`, `monthly_bias.py`,
   `break_maker.py`, `break_mm.py`. Map-two and total-maps markets:
   `side_markets.py` lists them, `fetch_side.py recent|history|october GAP`
   downloads candles at Kalshi's published rate, `side_lib.py` holds the
   shared loading and scoring, then `side_fade.py`, `side_arb.py`,
   `cross_book.py`, `totals_pre.py`, `early_map2_mm.py` and the `break_mm_*`
   scripts. The candidate is `break_mm_clock.py`; `clock_tables.py` prints
   its weekly and size tables, `clock_benchmark.py` compares it with the live
   fade and `clock_overlap.py` splits profit by leftover position,
   and `clock_consistency.py` gives weekly results. `break_mm_fixed_line.py` tests the
   fixed stop used live, `break_mm_claimed.py` splits it by matches the fade
   reserves and `break_mm_single.py` tests simultaneous fills.
   `break_mm_exit.py` peeks at the map-two start
   time, so its "late" rows are not tradable. Side-market periods: `disc`
   before October 1, `unfetched` October, `dev2` October 30 – November 25,
   `conf2` November 26 – December 24.

Each `FROZEN_*.txt` is a rule written down before its test period was run.
