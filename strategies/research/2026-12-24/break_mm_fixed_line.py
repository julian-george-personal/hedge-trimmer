"""Rule with a fixed clock stop, ignoring when map two really starts. env CUT = minutes quoted, OPEN = two-way minutes."""
import os
exec(open('break_mm_fixed_stop.py').read().split("if __name__")[0])
o=int(os.environ.get('OPEN','6'))
for th in (0,1):
    y=run(o,th); wk=y.groupby(pd.to_datetime(y.date).dt.strftime('%G-%V')).net.sum()
    print(f"{sys.argv[1]:10s} cut={CUT} open={o} stale={STALE} through={th} n={len(y)} trades={y.trades.mean():.2f} left={y.pos.abs().mean():.2f} net={y.net.mean():+.2f} ci={ci(y)} weeks={(wk>0).sum()}/{len(wk)} usd={y.net.sum()/100:.2f}",flush=True)
