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

`FROZEN_map_two_equalizer.txt` is the rule frozen before its
October–December test.
