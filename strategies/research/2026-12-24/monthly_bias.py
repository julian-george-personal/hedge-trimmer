"""Is the map-one loser still overpriced? Bias (mid - outcome) by month, all matches and by spread, plus the live rule."""
from side_lib import *
d=pd.read_parquet('postmap.parquet'); d=d[(d.n==1)&(d.map_won==0)&(d.side=='no')&(d.delay==30)].copy()
d['month']=d.date.str[:7]; d['bias']=d.mid-100*d.won; d['pre_bias']=d.pre-100*d.won
def row(g):
    l=g[g.spread>=4]; t=g[g.spread<4]; c=ci(g,'bias'); lc=ci(l)
    return pd.Series(dict(n=len(g),won=round(100*g.won.mean(),1),mid=round(g.mid.mean(),1),bias=round(g.bias.mean(),2),bias_ci=c,bias_tight=round(t.bias.mean(),2),bias_wide=round(l.bias.mean(),2),live_n=len(l),live_fills=int(l.fill.sum()),live_net=round(l.net.mean(),2),live_ci=lc,live_usd=round(l.net.sum()/100,2),live_net90=None))
print(d.groupby('month').apply(row,include_groups=False).drop(columns='live_net90').to_string())
n9=pd.read_parquet('postmap.parquet'); n9=n9[(n9.n==1)&(n9.map_won==0)&(n9.side=='no')&(n9.delay==90)&(n9.spread>=4)]; print('live rule at 90s by month',n9.groupby(n9.date.str[:7]).net.mean().round(2).to_dict())
# walk-forward: does the trailing bias predict the next match's bias?
s=d.sort_values('end').reset_index(drop=True); day=s.groupby('date').bias.agg(['sum','count'])
for k in (14,28,42):
    tr=(day['sum'].rolling(k).sum()/day['count'].rolling(k).sum()).shift(1); s['tr']=s.date.map(tr); z=s[s.tr.notna()]
    hi=z[z.tr>z.tr.median()]; lo=z[z.tr<=z.tr.median()]; print(k,'days: next bias when trailing high',round(hi.bias.mean(),2),ci(hi,'bias'),'low',round(lo.bias.mean(),2),ci(lo,'bias'),'| live net high',round(hi[hi.spread>=4].net.mean(),2),'low',round(lo[lo.spread>=4].net.mean(),2))
