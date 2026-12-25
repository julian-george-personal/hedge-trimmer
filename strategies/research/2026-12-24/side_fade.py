"""Passive and taker trades in map-two and total-maps markets after map one. usage: side_fade.py disc|conf"""
import sys; from side_lib import *
x=signals(); print('label agreement',(x.y==x.expect).mean()); x=x[x.y==x.expect]; x=x[x.period==sys.argv[1]]
out=[]
for delay in (30,90):
    s=x.assign(delay=delay,t=(np.ceil((x.g1end+delay)/60)*60).astype('int64')); db.register('s',s)
    out.append(db.sql("""with q as (select * from 'side/*_*.parquet'), z as (select s.ticker,s.key,s.kind,s.delay,s.date,s.tier,s.y,s.t,q.b,q.a from s asof join q on q.ticker=s.ticker and q.t<=s.t where q.b>0 and q.a<100 and q.a>q.b)
      select z.*,max(q.h) filter(q.v>0) h,min(q.l) filter(q.v>0) l,max(q.h) filter(q.v>0 and q.t>z.t+60) hl,min(q.l) filter(q.v>0 and q.t>z.t+60) ll
      from z left join q on q.ticker=z.ticker and q.t>z.t and q.t<=z.t+600 group by all""").df())
d=pd.concat(out); d['spread']=d.a-d.b
r=[]
for kind,g0 in d.groupby('kind'):
  for delay,g1 in g0.groupby('delay'):
    for lo,hi in ((1,4),(4,10),(10,100),(4,100)):
      g=g1[(g1.spread>=lo)&(g1.spread<hi)].copy()
      for side in ('sell','buy'):
        if side=='sell': lim=g.a-1; pr=lim-100*g.y; f=g.h>lim; late=g.hl>lim; tk=g.b-100*g.y-fee(g.b)
        else: lim=g.b+1; pr=100*g.y-lim; f=g.l<lim; late=g.ll<lim; tk=100*g.y-g.a-fee(g.a)
        g['net']=pr*f; r.append((kind,delay,f'{lo}-{hi}',side,len(g),int(f.sum()),round((pr[f]>0).mean(),2),round(g.net.mean(),2),ci(g),round((pr*late).mean(),2),round(tk.mean(),2)))
print(pd.DataFrame(r,columns='kind delay spread side n fills win net ci late taker'.split()).to_string())
