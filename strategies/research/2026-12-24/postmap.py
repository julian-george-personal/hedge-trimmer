"""Passive post-map replay: for every map end in a BO3, each team market, each side."""
import duckdb as db, pandas as pd, numpy as np
db.execute("set threads=8")
e=pd.read_parquet('events.parquet')
e=e[e.bo==3]
rows=[]
for n in (1,2):
    x=e[e[f'g{n}end']>0].copy()
    x=x[x[f'g{n}ok']]
    if n==2: x=x[x.groupby('event').g1won.transform('sum')==1]
    x['n']=n; x['end']=x[f'g{n}end']; x['map_won']=x[f'g{n}won']; x['series']=x.maps_won  # placeholder
    x['score_before']=x.g1won if n==2 else 0
    rows.append(x[['ticker','event','start','won','n','end','map_won','score_before']])
s=pd.concat(rows)
out=[]
for delay in (30,90):
    s2=s.copy(); s2['delay']=delay; s2['t']=np.ceil((s2.end+delay)/60)*60
    out.append(s2)
s=pd.concat(out)
db.register('s',s)
db.execute("create or replace table q as select * from 'quotes.parquet'")
d=db.sql("""
 with base as (select s.*,q.b,q.a,q.v from s join q on q.ticker=s.ticker and q.t=s.t where q.b>0 and q.a<100 and q.a>q.b),
 pre as (select base.ticker,base.t,base.delay, (p.b+p.a)/2 as pre from base left join q p on p.ticker=base.ticker and p.t=floor((base.start-300)/60)*60),
 ahead as (select base.ticker,base.t,base.delay,min(q.l) filter (q.v>0) as low,max(q.h) filter (q.v>0) as high,
     min(q.l) filter (q.v>0 and q.t>base.t+60) as low_late,max(q.h) filter (q.v>0 and q.t>base.t+60) as high_late
   from base left join q on q.ticker=base.ticker and q.t>base.t and q.t<=base.t+600 group by all)
 select * from base join pre using(ticker,t,delay) join ahead using(ticker,t,delay)""").df()
d['spread']=d.a-d.b; d['mid']=(d.a+d.b)/2
d['date']=pd.to_datetime(d.start,unit='s',utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d')
def side(z,sd):
    z=z.copy(); z['side']=sd
    if sd=='yes':
        z['limit']=z.b+1; z['profit']=z.won*100-z.limit; z['fill']=z.low<z.limit; z['touch']=z.low<=z.limit; z['late']=z.low_late<z.limit
        z['taker']=z.won*100-z.a-np.ceil(7*z.a*(100-z.a)/10000)
    else:
        z['limit']=z.a-1; z['profit']=z.limit-z.won*100; z['fill']=z.high>z.limit; z['touch']=z.high>=z.limit; z['late']=z.high_late>z.limit
        z['taker']=z.b-z.won*100-np.ceil(7*z.b*(100-z.b)/10000)
    z[['fill','touch','late']]=z[['fill','touch','late']].fillna(False)
    z['net']=z.profit*z.fill; z['net_late']=z.profit*z.late
    z['net_adv']=np.where(z.profit<0,z.profit*z.touch,z.net)
    return z
d=pd.concat([side(d,'yes'),side(d,'no')],ignore_index=True)
d.to_parquet('postmap.parquet')
print(len(d))
