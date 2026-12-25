import pandas as pd, numpy as np
x=pd.read_parquet('xreplay.parquet'); x=x[(x.g1won==0)&(x.spread>=4)&(x.clock=='ps30')]
c=pd.read_parquet('postmap.parquet'); c=c[(c.n==1)&(c.map_won==0)&(c.side=='no')&(c.spread>=4)&(c.delay==30)].assign(series='KXCS2GAME')
d=pd.concat([x[['series','date','net','fill','profit']],c[['series','date','net','fill','profit']]])
d['week']=pd.to_datetime(d.date).dt.to_period('W-SUN').dt.start_time
first,last=x.groupby('series').date.agg(['min','max']).T, None
print(x.groupby('series').date.agg(['min','max']))
def summary(g,weeks):
    w=g.groupby('week').agg(net=('net','sum'),fills=('fill','sum'),n=('net','size')).reindex(weeks,fill_value=0)
    cum=w.net.cumsum(); dd=(cum.cummax().clip(lower=0)-cum).max()
    f=g[g.fill]
    return dict(signals=len(g),wins_fills=f'{(f.profit>0).sum()}/{len(f)}',win_rate=round((f.profit>0).mean(),2),
        profitable_weeks=f'{(w.net>0).sum()}/{len(w)}',inactive_weeks=int((w.fills==0).sum()),fills_per_week=round(w.fills.mean(),1),
        net_dollars=round(g.net.sum()/100,2),per_signal=round(g.net.mean(),2),worst_week=round(w.net.min()/100,2),max_dd=round(dd/100,2))
for s in ['KXVALORANTGAME','KXDOTA2GAME']:
    lo,hi=x[x.series==s].date.min(),x[x.series==s].date.max()
    weeks=pd.date_range(pd.Timestamp(lo).to_period('W-SUN').start_time,pd.Timestamp(hi).to_period('W-SUN').start_time,freq='7D')
    for name,g in [(s,d[d.series==s]),('CS2 benchmark, same weeks',d[(d.series=='KXCS2GAME')&d.week.isin(weeks)]),('CS2 + '+s,d[d.series.isin([s,'KXCS2GAME'])&d.week.isin(weeks)])]:
        print(name, summary(g,weeks))
    a=d[d.series==s].groupby('week').net.sum().reindex(weeks,fill_value=0); b=d[d.series=='KXCS2GAME'].groupby('week').net.sum().reindex(weeks,fill_value=0)
    print('  weekly corr with CS2',round(np.corrcoef(a,b)[0,1],2),' weeks both losing',int(((a<0)&(b<0)).sum()))
    print('  by month', x[x.series==s].groupby(x.date.str[:7]).net.agg(['size','mean']).round(2).to_dict('index'))
