"""Quote both sides of one team's match contract during map breaks, cancel when the next map starts. usage: disc|conf"""
import sys; from side_lib import *
e=pd.read_parquet('events.parquet'); e=e[e.bo==3]; e['date']=pd.to_datetime(e.start,unit='s',utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d'); e['period']=np.where(e.date<'2026-10-01','disc','conf'); e=e[e.period==sys.argv[1]]
s=[]
for n in (1,2):
    z=e[(e[f'g{n}end']>0)&(e[f'g{n+1}begin']>e[f'g{n}end'])&(e[f'g{n}won']==(0 if n==1 else 1))]
    if n==2: z=z[z.g1won==0]
    for off in (30,90,180): s.append(z[['ticker','event','date','won']].assign(brk=n,off=off,t=(np.ceil((z[f'g{n}end']+off)/60)*60).astype('int64'),stop=z[f'g{n+1}begin'].astype('int64')))
s=pd.concat(s); print('break minutes median',((s.stop-s.t)/60).groupby([s.brk,s.off]).median().to_dict()); s=s[s.stop>=s.t+60]; db.register('s',s)
g=db.sql("""with q as (select * from 'quotes.parquet'), z as (select s.*,q.b,q.a from s asof join q on q.ticker=s.ticker and q.t<=s.t where q.b>0 and q.a<100 and q.a-q.b>=3)
 select z.*,max(q.h) filter(q.v>0) h,min(q.l) filter(q.v>0) l from z left join q on q.ticker=z.ticker and q.t>z.t and q.t<=z.stop group by all""").df()
g['spread']=g.a-g.b; sl,bl=g.a-1,g.b+1; g['fs']=g.h>sl; g['fb']=g.l<bl; g['sell']=(sl-100*g.won)*g.fs; g['buy']=(100*g.won-bl)*g.fb; g['net']=g.sell+g.buy
sk=np.maximum(sl.where(g.fs,np.nan),0); r=[]
for (n,off),x in g.groupby(['brk','off']):
  for ms in (3,4,6,10):
    y=x[x.spread>=ms]
    if len(y)<40: continue
    wk=y.groupby(pd.to_datetime(y.date).dt.strftime('%G-%V')).net.sum()
    r.append((n,off,ms,len(y),round(y.fs.mean(),2),round(y.fb.mean(),2),round((y.fs&y.fb).mean(),2),round(y.sell.mean(),2),round(y.buy.mean(),2),round(y.net.mean(),2),ci(y),f'{(wk>0).sum()}/{len(wk)}'))
print(pd.DataFrame(r,columns='after_map off minspread n sell_fill buy_fill both sell_net buy_net net ci weeks'.split()).to_string())
