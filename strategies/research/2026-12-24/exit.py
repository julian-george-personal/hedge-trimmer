"""CS2 map-one fade: hold to settlement vs taker exit of the NO at map-two start, filled fades only."""
import duckdb as db, pandas as pd, numpy as np
from stats import ci
d=pd.read_parquet('postmap.parquet'); e=pd.read_parquet('events.parquet')[['ticker','g2begin']]
f=d[(d.n==1)&(d.map_won==0)&(d.side=='no')&(d.spread>=4)&(d.delay==30)&d.fill].merge(e,on='ticker')
f=f[f.g2begin>0]
f['period']=np.where(f.date<'2026-10-01','disc','conf')
for lag in (0,300):
    f['tx']=np.ceil((f.g2begin+lag)/60)*60
    db.register('f',f)
    x=db.sql("select f.*, q.a as xa, q.b as xb from f join 'quotes.parquet' q on q.ticker=f.ticker and q.t=f.tx where q.a<100 and q.b>0").df()
    no_bid=100-x.xa  # selling NO = buying YES at its ask
    x['exit_pnl']=no_bid-(100-x.limit)-np.ceil(7*x.xa*(100-x.xa)/10000)
    x['hold_pnl']=x.profit
    for p,g in x.groupby('period'):
        print(f"lag {lag}s {p}: n={len(g)} hold={g.hold_pnl.mean():.2f} {ci(g,'hold_pnl')} exit={g.exit_pnl.mean():.2f} {ci(g,'exit_pnl')} mid_move={(100-(g.xa+g.xb)/2-(100-g.limit)).mean():.2f}")
