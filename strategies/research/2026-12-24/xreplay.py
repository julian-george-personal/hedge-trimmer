import duckdb as db, pandas as pd, numpy as np, json, datetime
from stats import ci
db.execute("set threads=8")
e=pd.read_parquet('xevents.parquet'); e=e[(e.bo==3)&(e.g1end>0)]
# Kalshi map-one market close as an alternative (later) clock
mc={}
for f in ['vmaps.jsonl','dmaps.jsonl']:
    for line in open(f):
        t,res,close,settle,cid,name=json.loads(line)
        p=t.split('-')
        if len(p)==4 and p[2]=='1' and close: mc[p[1]]=min(mc.get(p[1],9e18),int(datetime.datetime.fromisoformat(close.replace('Z','+00:00')).timestamp()))
e['key']=e.event.str.split('-').str[1]; e['mapclose']=e.key.map(mc)
print('map-one market close minus PandaScore map end (s):'); print((e.mapclose-e.g1end).groupby(e.series).describe().round(0))
rows=[]
for clock in ['ps30','ps90','kalshi_close']:
    x=e.copy(); x['clock']=clock
    x['t']=np.ceil(((x.g1end+30) if clock=='ps30' else (x.g1end+90) if clock=='ps90' else (x.mapclose+1))/60)*60
    rows.append(x.dropna(subset=['t']))
s=pd.concat(rows)[['series','ticker','event','start','won','g1won','clock','t']]
db.register('s',s)
d=db.sql("""with base as (select s.*,q.b,q.a from s join 'xquotes.parquet' q on q.ticker=s.ticker and q.t=s.t where q.b>0 and q.a<100 and q.a>q.b),
 ahead as (select base.ticker,base.clock,max(q.h) filter (q.v>0) high,max(q.h) filter(q.v>0 and q.t>base.t+60) high_late from base left join 'xquotes.parquet' q on q.ticker=base.ticker and q.t>base.t and q.t<=base.t+600 group by all)
 select * from base join ahead using(ticker,clock)""").df()
d['spread']=d.a-d.b; d['date']=pd.to_datetime(d.start,unit='s',utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d')
d['limit']=d.a-1; d['profit']=d.limit-100*d.won; d['fill']=(d.high>d.limit).fillna(False); d['touch']=(d.high>=d.limit).fillna(False)
d['net']=d.profit*d.fill; d['net_late']=d.profit*(d.high_late>d.limit).fillna(False); d['net_adv']=np.where(d.profit<0,d.profit*d.touch,d.net)
d['taker']=d.b-100*d.won-np.ceil(7*d.b*(100-d.b)/10000)
d.to_parquet('xreplay.parquet')
def rep(g):
    f=g[g.fill]
    return pd.Series(dict(n=len(g),fills=int(g.fill.sum()),win=round((f.profit>0).mean(),2),net=round(g.net.mean(),2),ci=ci(g),late=round(g.net_late.mean(),2),adv=round(g.net_adv.mean(),2),taker=round(g.taker.mean(),2),per_fill=round(f.profit.mean(),2)))
L=d[(d.g1won==0)&(d.spread>=4)]
print(L.groupby(['series','clock']).apply(rep,include_groups=False).to_string())
print('all spreads, loser, ps30:'); print(d[(d.g1won==0)&(d.clock=='ps30')].groupby('series').apply(rep,include_groups=False).to_string())
