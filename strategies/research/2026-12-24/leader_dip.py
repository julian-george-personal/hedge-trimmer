"""Buy the map-one winner the first minute its price is in a band during map two. usage: disc|conf [frozen]"""
import sys; from side_lib import *
e=pd.read_parquet('events.parquet'); e=e[(e.bo==3)&(e.g1won==1)&(e.g2begin>0)&(e.g2end>0)]
e['date']=pd.to_datetime(e.start,unit='s',utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d'); e['period']=np.where(e.date<'2026-10-01','disc','conf'); e=e[e.period==sys.argv[1]]
db.register('e',e[['ticker','event','date','won','g2begin','g2end','tier','g2won']])
p=db.sql("""with g as (select e.*,unnest(generate_series((ceil((g2begin+600)/60)*60)::bigint,(g2begin+2400)::bigint,60)) t from e)
 select g.*,q.b,q.a from (select * from g where t<g2end-60) g asof join 'quotes.parquet' q on q.ticker=g.ticker and q.t<=g.t where q.b>0 and q.a<100 and q.a>q.b""").df()
p['mid']=(p.a+p.b)/2; p['spread']=p.a-p.b
q=db.sql("select ticker,t,h,l from 'quotes.parquet' where v>0 and ticker in (select ticker from e)").df(); db.register('trades',q)
specs=[(20,60,4)] if len(sys.argv)>2 else [(20,40,1),(20,50,1),(20,60,1),(40,60,1),(20,70,1),(20,60,4),(20,50,4)]
r=[]
for lo,hi,ms in specs:
    s=p[(p.mid>=lo)&(p.mid<=hi)&(p.spread>=ms)].sort_values('t').groupby('ticker').first().reset_index()
    for delay in (0,60):
        s2=s.assign(t=s.t+delay);
        if delay: s2=db.sql("select s2.* replace(q.b as b,q.a as a) from s2 asof join 'quotes.parquet' q on q.ticker=s2.ticker and q.t<=s2.t where q.b>0 and q.a<100 and q.a>q.b").df()
        g=db.sql("select s2.*,x.l from s2 left join (select s2.ticker,min(tr.l) l from s2 join trades tr on tr.ticker=s2.ticker and tr.t>s2.t and tr.t<=s2.t+600 group by 1) x using(ticker)").df()
        lim=g.b+1; f=g.l<lim; pr=100*g.won-lim; g['net']=pr*f; g['tk']=100*g.won-g.a-fee(g.a); wk=g.groupby(pd.to_datetime(g.date).dt.strftime('%G-%V')).net.sum()
        r.append((f'{lo}-{hi}',ms,delay,len(g),int(f.sum()),round((pr[f]>0).mean(),2),round(g.net.mean(),2),ci(g),f'{(wk>0).sum()}/{len(wk)}',round(((pr>0)).mean(),2),round(g.tk.mean(),2),ci(g,'tk')))
print(pd.DataFrame(r,columns='band minspread delay n fills win net ci weeks won_all taker taker_ci'.split()).to_string())
