# CS2 two-way quotes between maps, side books

**Status:** live at $1 per match; backtest passed, never paper tested
**Date:** 2026-12-25
**Market and contract:** Kalshi CS2 map winner (`KXCS2MAP`, map two) and total maps (`KXCS2TOTALMAPS`, over 2.5), best-of-three only

## Rule

After map one, three contracts are the same bet: over 2.5 maps, "map-one
loser wins map two", and the reverse of "map-one winner wins map two".

1. Start 90 seconds after map one ends, rounded up to the minute.
2. Each minute, in each of the three books with a spread of at least 6¢, post
   a buy one cent above the bid and a sell one cent below the ask, one
   contract each.
3. Count all three books as one position and never hold more than one
   contract net either way.
4. After 6 minutes, post only orders that shrink the position.
5. Stop when map two starts. Hold anything left to settlement. The live
   version also stops 10 minutes after it began (see [Going live](#going-live)).

## Comparison with the live map-one fade

Historical simulation, 2026-10-01 to 12-24, 13 calendar weeks (the first and
last are partial), one contract, zero maker fee, filled only when a later
trade printed past our price.

| Strategy | Wins / matches traded | Profitable / total weeks | Matches traded per week | Net profit | Worst week | Weekly drawdown |
| --- | --- | --- | --- | --- | --- | --- |
| Two-way quotes | 485 / 714 (68%) | 12 / 13 | 55 | +$37.80 | −$1.63 | $1.63 |
| Map-one fade, 30 s delay | 335 / 455 (74%) | 10 / 13 | 35 | +$23.63 | −$2.26 | $4.29 |
| Map-one fade, 90 s delay | 311 / 447 (70%) | 9 / 13 | 34 | +$3.52 | −$6.26 | $8.69 |

Weekly profits of the two strategies are almost unrelated (correlation 0.19
and −0.08). Only October is clean evidence for the two-way quotes.

## Why it might work

These books are thin and often 6¢ or more wide. Between maps nothing is being
played, so there is little new information to be caught by. Since October,
matches where we bought and sold the same amount made $30.94 of the $37.80.
The rest came from leftovers held to settlement, which is mostly luck.

## Results

Cents per match quoted, 95% interval resampled by day.

| Period | Role | Matches | Net | Trade 1¢ further past our price | Quotes one minute old |
| --- | --- | --- | --- | --- | --- |
| Before Oct 1 (partial) | seen before freezing | 669 | +2.71 (1.13 to 4.34) | +2.29 (0.89 to 3.66) | +2.52 (1.13 to 3.96) |
| **October** | **unseen test** | **751** | **+1.85 (0.58 to 3.06)** | +0.84 (−0.23 to 2.13) | +1.48 (0.16 to 2.63) |
| Oct 30 – Nov 25 | seen before freezing | 613 | +1.91 (0.90 to 3.02) | +1.00 (−0.08 to 2.09) | +1.48 (−0.01 to 2.93) |
| Nov 26 – Dec 24 | seen before freezing | 578 | +2.10 (−0.29 to 4.50) | +2.03 (0.23 to 4.02) | +0.28 (−1.74 to 2.27) |

- October was profitable in all 5 weeks. With map two's start reported two
  minutes late it made +1.54¢ (0.48 to 2.56).
- Paying to close leftovers at the end instead of holding them made +0.88¢
  (0.52 to 1.30) in October.
- Allowing 3 or 5 contracts raised profit from October on only to $46.90 and
  $43.92, because each quote is still one contract. Larger quotes are untested.

## Consistency

The backtest was profitable in 24 of 27 calendar weeks from late June to
December 24. The losing weeks were −$0.46 (July 20), −$0.38 (August 3) and
−$1.63 (December 7). Weeks before October cover about a quarter of matches
and lack one of the three books.

From October on (1,942 matches, 714 traded), under harsher assumptions:

| Assumption | Net profit | Per match | Profitable weeks | Without its 5 best days |
| --- | --- | --- | --- | --- |
| Base | +$37.80 | +1.95¢ (1.03 to 2.85) | 12 / 13 | +$24.19 |
| Trade 1¢ further past our price | +$24.21 | +1.25¢ (0.46 to 2.06) | 10 / 13 | +$12.84 |
| Quotes one minute old | +$21.69 | +1.13¢ (0.24 to 2.03) | 12 / 13 | +$11.29 |
| Both | +$9.21 | +0.48¢ (−0.27 to 1.25) | 8 / 13 | −$1.09 |

Profitable days: 67%. The average winning match made 22¢, the average losing
match lost 32¢, and the worst lost 89¢. With both penalties the edge is no
longer reliable, so real fill quality decides whether this works.

## How the rule was chosen

The rule and pass mark were written down in
[FROZEN_break_mm_clock.txt](research/2026-12-24/FROZEN_break_mm_clock.txt)
before any October side-market prices were analyzed. It came after many
attempts, all scored on the other three periods:

| Variant | Result |
| --- | --- |
| Match market, spread ≥ 4¢ | Flat October–December |
| Total maps alone, spread ≥ 6¢ | Failed its frozen November 26 – December 24 test: −0.22 (−2.30 to 2.22) |
| Three books, separate positions | +0.60¢ per book (−0.98 to 2.49) in the same period |
| Three books, one shared position | +2.44 (−0.77 to 6.12); failed its frozen test |
| Shrink-only for the last 3 minutes before map two | Positive everywhere, but uses the start time in advance |
| Shrink-only after 2, 3, 4, 5, 6 or 8 minutes | Similar; 6 chosen |

About ten rule families were tried in this search, so one pass at the 95%
level is weaker evidence than it looks alone. The match market in October had
been seen while testing other ideas; its side markets had not.

## What could be wrong

- Fills are inferred from one-minute candles. There is no order book, so our
  place in the queue and rivals quoting inside us are not modelled. The
  stricter fill test in October is positive but not conclusive.
- Quotes must be fresh. One-minute-old quotes cut the profit from October on
  from +1.95¢ to +1.13¢ per match.
- It is small: about $3 a week at one contract.
- Two sides could fill at once in different books and briefly break the
  one-contract limit.
- Three October markets failed to download and are missing.

## Going live

Set to `live` on 2026-12-25 at $1 per match, one contract, without the paper
test this record had planned. The user chose to go straight to live money.
The live version differs from the tested rule in two ways.

**Fixed stop.** Live data did not show map one's start while it was being
played, so map two's start may not show either. Quoting stops 10 minutes after
it began, or earlier if live data does show map two. Cents per match, matches
where map two began earlier included:

| Period | Base | Trade 1¢ further past our price | Quotes one minute old |
| --- | --- | --- | --- |
| Before Oct 1 (partial) | +2.97 (1.14 to 4.94) | +2.55 (1.11 to 3.97) | +3.04 (1.43 to 4.73) |
| October | +1.47 (0.14 to 2.89) | +0.56 (−0.70 to 2.01) | +0.81 (−0.77 to 2.26) |
| Oct 30 – Nov 25 | +1.79 (0.74 to 2.85) | +0.85 (−0.22 to 1.91) | +1.40 (−0.22 to 2.92) |
| Nov 26 – Dec 24 | +1.65 (−0.10 to 3.51) | +1.85 (0.19 to 3.66) | −0.20 (−2.07 to 1.74) |

Stops of 6, 8, 12 and 15 minutes gave +1.4 to +3.5¢ in every period. This
check came after all the data had been seen, so it is not new evidence.

**One live strategy per match.** The autotrader lets only one live strategy
trade a match, and the fade usually gets there first when it wants one. On
the other matches from October on, the rule made $22.98 over 1,212 matches,
+1.90¢ each (0.72 to 3.00), instead of $31.50 over all 1,940. That is about $2
a week.

If every quote in a minute filled before any could be canceled, October would
still have made +1.85¢ (0.28 to 3.22) with the original stop. The position
would have reached two contracts in 22 of 751 matches and three in one. The
worst match in any period lost $1.50.

**Wrong map results.** On the first day Kalshi's live data named the wrong
map-one winner for one match, then corrected it. That is 1 of the 77 matches
checked. The user chose on 2026-12-25 to leave this unhandled because it is
rare. `python3 -m scripts.review_trades` flags each case.

## Next step

Judge it after 200 traded matches. Keep it if net profit per match has a 95%
interval above zero and actual fills are at least half the simulated rate.
Turn it off earlier if it loses $5 in total, about three times its worst
backtested week. That stop is a manual decision; nothing enforces it. Before
raising the size, replay the recorded books (`TAPE#<event>`) against actual
fills.
