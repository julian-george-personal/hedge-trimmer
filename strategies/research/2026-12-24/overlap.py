"""How often the two live CS2 strategies trade the same match, and whether they take opposite sides."""
import pandas as pd, numpy as np
d=pd.read_parquet('postmap.parquet')
fade=d[(d.n==1)&(d.map_won==0)&(d.side=='no')&(d.spread>=4)&(d.delay==30)][['event','ticker','t','fill','net']]
reb=pd.read_parquet('cs2_rebound.parquet'); reb['event']=reb.event.str.replace('KXCS2GAME-','')
m=fade.merge(reb,on='event',suffixes=('_fade','_reb'))
m['same_team']=m.ticker_fade==m.ticker_reb
m['reb_first']=m['at']<m['t']
print('fade signals',len(fade),'rebound signals',len(reb),'events with both',len(m))
print(m.groupby('same_team').agg(n=('event','size'),reb_first=('reb_first','mean'),both_filled=('fill_fade',lambda s:(s&m.loc[s.index,'fill_reb']).sum()),
   fade_net=('net_fade','mean'),reb_net=('net_reb','mean')).to_string())
print('rebound net, events with vs without a fade signal:',reb[reb.event.isin(fade.event)].net.mean().round(2),reb[~reb.event.isin(fade.event)].net.mean().round(2))
