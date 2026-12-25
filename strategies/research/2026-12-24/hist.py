import requests,time,json,os,sys,datetime
import pandas as pd
from zoneinfo import ZoneInfo
B='https://api.elections.kalshi.com/trade-api/v2'
R='/tmp/ht46/esports'
s=requests.Session()
def get(path,params):
    for i in range(6):
        try:
            r=s.get(B+path,params=params,timeout=30)
            if r.status_code==429: time.sleep(2*(i+1));continue
            r.raise_for_status();return r.json()
        except Exception as e: print('retry',str(e)[:100],flush=True);time.sleep(2*(i+1))
    return {}
series=sys.argv[1]
have=set(os.listdir(f'{R}/candles'))
ms=[];cur=None
while True:
    p=dict(series_ticker=series,limit=1000)
    if cur:p['cursor']=cur
    d=get('/historical/markets',p);m=d.get('markets',[])
    ms+=m;cur=d.get('cursor')
    if not m or not cur or m[-1]['close_time']<'2026-06-18':break
ms=[m for m in ms if m['close_time']>='2026-06-18' and m.get('result') in ('yes','no')]
print(series,'historical markets',len(ms),flush=True)
pd.DataFrame(ms).astype(str).to_parquet(f'{R}/markets/hist_{series}.parquet')
for m in ms:
    t=m['ticker']
    if f'ticker={t}' in have:continue
    key=t.split('-')[1]
    start=int(datetime.datetime.strptime(key[:11],'%y%b%d%H%M').replace(tzinfo=ZoneInfo('America/New_York')).timestamp())
    close=int(datetime.datetime.fromisoformat(m['close_time'].replace('Z','+00:00')).timestamp())
    lo=start-3*3600; out=[]
    while lo<close:
        hi=min(lo+4000*60,close)
        out+=get(f'/historical/markets/{t}/candlesticks',dict(start_ts=lo,end_ts=hi,period_interval=1)).get('candlesticks',[])
        lo=hi
    if out:
        os.makedirs(f'{R}/candles/ticker={t}',exist_ok=True)
        pd.json_normalize(out).drop_duplicates('end_period_ts').astype({c:str for c in pd.json_normalize(out[:1]).columns if c!='end_period_ts'}).to_parquet(f'{R}/candles/ticker={t}/candles.parquet')
    time.sleep(0.05)
print(series,'done',flush=True)
