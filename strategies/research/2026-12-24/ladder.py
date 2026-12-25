"""CS2 map-one fade: limit price (relative to YES ask) and order expiry variants."""
import duckdb as db, pandas as pd, numpy as np
from stats import ci
d=pd.read_parquet('postmap.parquet')
f=d[(d.n==1)&(d.map_won==0)&(d.side=='no')&(d.delay==30)&(d.spread>=2)][['ticker','t','a','b','won','date','spread']].copy()
db.register('f',f)
x=db.sql("""select f.*, max(q.h) filter (q.v>0 and q.t<=f.t+600) h10, max(q.h) filter (q.v>0) h30,
  max(q.h) filter (q.v>0 and q.t>f.t+60 and q.t<=f.t+600) h10late
  from f left join 'quotes.parquet' q on q.ticker=f.ticker and q.t>f.t and q.t<=f.t+1800 group by all""").df()
x['period']=np.where(x.date<'2026-10-01','disc','conf')
rows=[]
for k in (-1,0,2,5):
    for w in ('h10','h30'):
        limit=x.a+k; fill=(x[w]>limit).fillna(False)
        x['net']=np.where(fill,limit-100*x.won,0)
        x['nl']=np.where((x.h10late>limit).fillna(False),limit-100*x.won,0) if w=='h10' else np.nan
        for sp in (2,4):
            for p,g in x[x.spread>=sp].groupby('period'):
                rows.append(dict(offset=k,window=w,min_spread=sp,period=p,n=len(g),fill=round(fill[g.index].mean(),2),net=round(g.net.mean(),2),ci=ci(g),late=round(g.nl.mean(),2)))
print(pd.DataFrame(rows).to_string())
