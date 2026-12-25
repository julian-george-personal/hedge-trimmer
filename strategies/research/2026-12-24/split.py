"""CS2 map-one fade split by tier and by whether the map-one loser was the pre-match favorite (discovery only)."""
import pandas as pd, numpy as np
from stats import ci
d=pd.read_parquet('postmap.parquet'); e=pd.read_parquet('events.parquet')[['ticker','tier']]
d=d.merge(e,on='ticker',how='left')
d['period']=np.where(d.date<'2026-10-01','disc','conf')
f=d[(d.n==1)&(d.map_won==0)&(d.side=='no')&(d.spread>=4)&(d.delay==30)].copy()
f['loser_was_fav']=f.pre>50
f['pre_band']=pd.cut(f.pre,[0,30,50,70,100])
def summ(g): return pd.Series(dict(n=len(g),fills=int(g.fill.sum()),net=round(g.net.mean(),2),ci=ci(g),adv=round(g.net_adv.mean(),2)))
for by in ['tier','loser_was_fav','pre_band']:
    print(f.groupby(['period',by],observed=True).apply(summ,include_groups=False).to_string(),'\n')
