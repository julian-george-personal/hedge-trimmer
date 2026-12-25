"""List settled CS2 side markets (maps, total maps, spread) with volume, live and historical endpoints."""
import requests,time,pandas as pd,concurrent.futures as cf
B='https://api.elections.kalshi.com/trade-api/v2/'
def pages(series,prefix):
    s=requests.Session();cur=None;out=[]
    while True:
        p=dict(series_ticker=series,limit=1000)
        if not prefix:p['status']='settled'
        if cur:p['cursor']=cur
        for i in range(8):
            r=s.get(B+prefix+'markets',params=p,timeout=30)
            if r.status_code==200:break
            time.sleep(1+i)
        else: print('gave up',series,prefix);break
        d=r.json();m=d['markets'];cur=d.get('cursor')
        out+=[dict(ticker=x['ticker'],event=x['event_ticker'],title=x.get('title'),sub=x.get('yes_sub_title'),result=x['result'],close=x['close_time'],open=x['open_time'],cid=(x.get('custom_strike') or {}).get('esports_competitor'),strike=x.get('floor_strike'),vol=float(x.get('volume_fp') or x.get('volume') or 0),src=prefix) for x in m]
        if not m or not cur or m[-1]['close_time']<'2026-06-01':break
    return out
jobs=[(s,p) for s in ('KXCS2MAP','KXCS2TOTALMAPS','KXCS2SPREAD') for p in ('','historical/')]
with cf.ThreadPoolExecutor(3) as ex: res=list(ex.map(lambda a:pages(*a),jobs))
d=pd.DataFrame(sum(res,[])).drop_duplicates('ticker');d['series']=d.ticker.str.split('-').str[0]
d.to_parquet('side_markets.parquet')
print(d.groupby(['series','src']).agg(n=('ticker','size'),events=('event','nunique'),medvol=('vol','median'),meanvol=('vol','mean'),zero=('vol',lambda v:(v==0).mean()),first=('close','min'),last=('close','max')).to_string())
print(d.groupby('series').head(3)[['ticker','title','sub','strike','result','vol']].to_string())
