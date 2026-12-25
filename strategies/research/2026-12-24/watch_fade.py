"""Map-one fade on matches with a tight spread at the live decision: act the first minute the spread reaches 4c. usage: disc|conf"""
import sys; from side_lib import *
d=pd.read_parquet('postmap.parquet'); live=d[(d.n==1)&(d.map_won==0)&(d.side=='no')&(d.delay==30)&(d.spread<4)].copy()
live['period']=np.where(live.date<'2026-10-01','disc','conf'); live=live[live.period==sys.argv[1]]
db.register('live',live[['ticker','event','date','won','end','t']].rename(columns={'t':'t0'}))
w=db.sql("""with g as (select live.*,unnest(generate_series(t0::bigint+60,t0::bigint+1200,60)) t from live)
 select g.*,q.b,q.a from g asof join 'quotes.parquet' q on q.ticker=g.ticker and q.t<=g.t where q.b>0 and q.a<100 and q.a>q.b""").df()
w['spread']=w.a-w.b; out=[]
def trade(s,lab):
    db.register('s',s)
    g=db.sql("""select s.*,max(q.h) filter(q.v>0) h,max(q.h) filter(q.v>0 and q.t>s.t+60) hl from s left join 'quotes.parquet' q on q.ticker=s.ticker and q.t>s.t and q.t<=s.t+600 group by all""").df()
    lim=g.a-1; f=g.h>lim; pr=lim-100*g.won; g['net']=pr*f; g['nl']=pr*(g.hl>lim); g['adv']=np.where(pr<0,pr*(g.h>=lim),g.net); g['tk']=g.b-100*g.won-fee(g.b); wk=g.groupby(pd.to_datetime(g.date).dt.strftime('%G-%V')).net.sum()
    out.append((lab,len(g),int(f.sum()),round((pr[f]>0).mean(),2),round(g.net.mean(),2),ci(g),round(g.nl.mean(),2),round(g.adv.mean(),2),f'{(wk>0).sum()}/{len(wk)}',round(g.net.sum()/100,2),round(wk.min()/100,2),round(g.tk.mean(),2),ci(g,'tk'))); return g
for hor in (600,1200):
    x=w[(w.spread>=4)&(w.t<=w.t0+hor)].sort_values('t').groupby('ticker').first().reset_index()
    g=trade(x,f'first widening within {hor//60}m'); g.to_parquet(f'watch_{sys.argv[1]}_{hor}.parquet')
    y=x[['ticker','event','date','won','t']].assign(t=x.t+60); db.register('y',y)
    trade(db.sql("select y.*,q.b,q.a from y asof join 'quotes.parquet' q on q.ticker=y.ticker and q.t<=y.t where q.b>0 and q.a<100 and q.a>q.b").df(),f'  same, act 1 min later')
    trade(db.sql("select y.*,q.b,q.a from y asof join 'quotes.parquet' q on q.ticker=y.ticker and q.t<=y.t where q.b>0 and q.a<100 and q.a-q.b>=4").df(),f'  same, must still be 4c 1 min later')
print('tight at decision',len(live)); print(pd.DataFrame(out,columns='rule n fills win net ci late adv weeks total_usd worst_wk taker taker_ci'.split()).to_string())
