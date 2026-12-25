import pandas as pd, numpy as np
d=pd.read_parquet('postmap.parquet')
d['period']=np.where(d.date<'2026-10-01','disc','conf')
def ci(g,col='net'):
    days=g.groupby('date')[col].agg(['sum','count']).values
    if len(days)<5: return (np.nan,np.nan)
    idx=np.random.default_rng(1).integers(0,len(days),(4000,len(days)))
    v=days[idx,0].sum(1)/days[idx,1].sum(1); return tuple(np.quantile(v,[.025,.975]).round(2))
def table(z,by):
    r=z.groupby(by).apply(lambda g: pd.Series(dict(n=len(g),fills=int(g.fill.sum()),win=round((g.profit[g.fill]>0).mean(),2),net=round(g.net.mean(),2),
        ci=ci(g),late=round(g.net_late.mean(),2),adv=round(g.net_adv.mean(),2),taker=round(g.taker.mean(),2))),include_groups=False)
    return r.to_string()
if __name__=='__main__':
    z=d[(d.spread>=4)&(d.delay==30)&(d.period=='disc')]
    print(table(z,['n','map_won','side']))
