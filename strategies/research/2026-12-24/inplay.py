"""CS2 match market mid-map trades at fixed minutes into each map, by price band. usage: disc|conf"""
import sys; from side_lib import *
e=pd.read_parquet('events.parquet'); e=e[e.bo==3]
e['date']=pd.to_datetime(e.start,unit='s',utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d'); e['period']=np.where(e.date<'2026-10-01','disc','conf'); e=e[e.period==sys.argv[1]]
s=[]
for n in (1,2,3):
    for m in (10,20,30):
        z=e[(e[f'g{n}begin']>0)&(e[f'g{n}begin']+m*60<e[f'g{n}end']-60)].copy()
        z['state']=('m1' if n==1 else np.where(z.g1won==1,'m2 ahead','m2 behind') if n==2 else 'm3'); z['min']=m
        z['t']=(np.ceil((z[f'g{n}begin']+m*60)/60)*60).astype('int64'); s.append(z[['ticker','event','date','won','state','min','t']])
s=pd.concat(s); db.register('s',s)
d=db.sql("""with q as (select * from 'quotes.parquet'), z as (select s.*,q.b,q.a from s asof join q on q.ticker=s.ticker and q.t<=s.t where q.b>0 and q.a<100 and q.a>q.b)
 select z.*,max(q.h) filter(q.v>0) h,min(q.l) filter(q.v>0) l from z left join q on q.ticker=z.ticker and q.t>z.t and q.t<=z.t+600 group by all""").df()
d['spread']=d.a-d.b; d['band']=pd.cut((d.a+d.b)/2,[0,10,25,40,60,75,90,100]).astype(str)
r=[]
for (st,m,band),g0 in d.groupby(['state','min','band']):
  for ms in (1,4):
    g=g0[g0.spread>=ms].copy()
    if len(g)<80: continue
    lim=g.b+1; f=g.l<lim; pr=100*g.won-lim; g['net']=pr*f; g['tk']=100*g.won-g.a-fee(g.a); c=ci(g)
    r.append((st,m,band,ms,len(g),int(f.sum()),round((pr[f]>0).mean(),2),round(g.net.mean(),2),c[0],c[1],round(g.net.mean()/g.groupby('date').net.sum().std()*len(g)/np.sqrt(g.date.nunique()),2),round(g.tk.mean(),2)))
o=pd.DataFrame(r,columns='state min band minspread n fills win net lo hi z taker'.split()); o.to_parquet(f'inplay_{sys.argv[1]}.parquet')
print('cells',len(o)); print(o.sort_values('z',ascending=False).head(14).to_string()); print(o.sort_values('taker',ascending=False).head(5).to_string())
