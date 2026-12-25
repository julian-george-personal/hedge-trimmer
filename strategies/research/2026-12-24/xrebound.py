"""Favorite rebound, production signal code unchanged, on any series' candles."""
import sys; sys.path.insert(0,'.')  # repository root
import duckdb as db, pandas as pd, numpy as np
from autotrader.strategies.favorite_rebound.signal import first_signal, scheduled_start
from autotrader.storage.config import ReboundSettings
cfg=ReboundSettings(mode='paper',bet_per_match_dollars=1)
q=db.sql("select * from 'QUOTES'".replace('QUOTES',sys.argv[1])).df()
mk=pd.read_parquet(sys.argv[2])  # ticker,event,won
q=q[q.ticker.isin(mk.ticker)]
Q={t:g.sort_values('t') for t,g in q.groupby('ticker')}
def candle(r):
    return {'end_period_ts':int(r.t),'yes_bid':{'close_dollars':r.b/100},'yes_ask':{'close_dollars':r.a/100},'volume_fp':r.v}
won=mk.set_index('ticker').won.to_dict()
rows=[]
for ev,g in mk.groupby('event'):
    tick=list(g.ticker)
    qq={t:Q.get(t,q.iloc[:0]) for t in tick}
    start=scheduled_start(ev if ev.count('-')==1 else ev)
    cbt={t:[candle(r) for r in qq[t].itertuples()] for t in tick}
    end=max((c['end_period_ts'] for cs in cbt.values() for c in cs),default=0)
    s=first_signal(cbt,start,end,cfg)
    if s is None or not s.eligible(cfg):continue
    limit=s.bid+1
    ahead=qq[s.ticker][(qq[s.ticker].t>s.at)&(qq[s.ticker].t<=s.at+600)&(qq[s.ticker].v>0)]
    fill=bool((ahead.l<limit).any()); late=bool((ahead[ahead.t>s.at+60].l<limit).any())
    profit=100*won[s.ticker]-limit
    rows.append(dict(event=ev,ticker=s.ticker,at=s.at,bid=s.bid,ask=s.ask,limit=limit,fill=fill,profit=profit,net=profit*fill,net_late=profit*late))
out=pd.DataFrame(rows); out.to_parquet(sys.argv[3]); print(len(out))
