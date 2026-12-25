"""Shared loading and scoring for CS2 side-market tests."""
import duckdb as db, pandas as pd, numpy as np
def fee(p): return np.ceil(7*p*(100-p)/10000-1e-9)
def signals():
    """One row per (event, market) with the YES outcome expressed as 'map-one loser wins map two'."""
    m=pd.read_parquet('side_markets.parquet'); m['key']=m.ticker.str.split('-').str[1]; m['sfx']=m.ticker.str.split('-').str[2]
    e=pd.read_parquet('events.parquet'); e=e[(e.bo==3)&(e.g1end>0)&(e.g2end>0)&e.g1ok]
    L=e[e.g1won==0][['event','cid','ticker','start','g1begin','g1end','g2begin','g2end','g2won','won','tier']].rename(columns={'event':'key','cid':'lcid','ticker':'match_ticker'})
    x=m.merge(L,on='key')
    x=x[((x.series=='KXCS2MAP')&(x.sfx=='2'))|((x.series=='KXCS2TOTALMAPS')&(x.strike==2.5))].copy()
    x['kind']=np.where(x.series=='KXCS2TOTALMAPS','over',np.where(x.cid==x.lcid,'map2_loser','map2_winner'))
    x['y']=(x.result=='yes').astype(int)
    x['expect']=np.where(x.kind=='map2_winner',1-x.g2won,x.g2won).astype(int)
    x['date']=pd.to_datetime(x.start,unit='s',utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d')
    x['period']=np.select([x.date<'2026-10-01',x.src!='',x.date<'2026-11-26'],['disc','unfetched','dev2'],'conf2')  # dev2/conf2: current-regime split
    return x
def ci(g,col='net'):
    a=g.groupby('date')[col].agg(['sum','count']).values
    if len(a)<8: return None
    i=np.random.default_rng(1).integers(0,len(a),(3000,len(a)))
    v=a[i,0].sum(1)/a[i,1].sum(1); return tuple(float(z) for z in np.quantile(v,[.025,.975]).round(2))
