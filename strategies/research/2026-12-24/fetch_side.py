"""Fetch minute candles for CS2 map-two and total-maps markets. usage: fetch_side.py recent|history|october GAP

recent batches many markets per call; history needs one call per market. Calls are paced to
Kalshi's public budget (50 tokens a call, about 200 tokens a second)."""
import requests,time,pandas as pd,concurrent.futures as cf,threading,sys,os
from side_lib import signals
B='https://api.elections.kalshi.com/trade-api/v2'
mode,GAP=sys.argv[1],float(sys.argv[2])
x=signals(); x=x[x.y==x.expect]; x['lo']=x.g1begin-1800; x['hi']=(x.g2end+900).astype('int64')
os.makedirs('side',exist_ok=True); lock=threading.Lock(); due=[time.time()]; stats=dict(errors=0,throttled=0)
def pace(extra=0):
    with lock: due[0]=max(due[0]+GAP,time.time()+extra); wait=due[0]-time.time()
    time.sleep(max(wait,0))
def get(path,params):
    for i in range(10):
        pace()
        try:
            r=requests.get(B+path,params=params,timeout=20)
            if r.status_code==200:return r.json()
            stats['throttled']+=r.status_code==429; pace(1.5)
        except requests.RequestException: pace(1.5)
    stats['errors']+=1; return {}
def num(c,k):
    v=c.get(k+'_dollars',c.get(k)) if c else None
    return float(v)*100 if v is not None else None
def flat(ticker,candles): return [(ticker,c['end_period_ts'],num(c['yes_bid'],'close'),num(c['yes_ask'],'close'),num(c['price'],'high'),num(c['price'],'low'),float(c.get('volume_fp') or c.get('volume') or 0)) for c in candles]
def recent(batch):
    d=get('/markets/candlesticks',dict(market_tickers=','.join(b.ticker for b in batch),start_ts=min(b.lo for b in batch),end_ts=max(b.hi for b in batch),period_interval=1))
    return [r for m in d.get('markets',[]) for r in flat(m.get('market_ticker') or m.get('ticker'),m['candlesticks'])]
def history(j): return flat(j.ticker,get(f'/historical/markets/{j.ticker}/candlesticks',dict(start_ts=int(j.lo),end_ts=int(j.hi),period_interval=1)).get('candlesticks',[]))
if mode=='recent':
    jobs=[];cur=[]
    for j in x[x.src==''].sort_values('lo').itertuples():
        t=cur+[j]
        if len(t)>100 or len(t)*(max(b.hi for b in t)-min(b.lo for b in t))/60>9500: jobs.append(cur);cur=[j]
        else: cur=t
    jobs.append(cur); work,chunk=recent,60
elif mode=='october':
    h=x[x.period=='unfetched']; rank=h.key.drop_duplicates().sample(frac=1,random_state=2).reset_index(drop=True)
    jobs=list(h.assign(r=h.key.map({k:i for i,k in enumerate(rank)})).sort_values('r').itertuples()); work,chunk=history,120
else:
    h=x[(x.src!='')&(x.period=='disc')&x.kind.isin(['map2_loser','over'])]
    rank=h.key.drop_duplicates().sample(frac=1,random_state=1).reset_index(drop=True)
    jobs=list(h.assign(r=h.key.map({k:i for i,k in enumerate(rank)})).sort_values('r').itertuples()); work,chunk=history,100; jobs=jobs[::-1] if len(sys.argv)>3 else jobs
print(mode,'jobs',len(jobs),flush=True); t0=time.time()
with cf.ThreadPoolExecutor(6) as ex:
    for k in range(0,len(jobs),chunk):
        out=[r for rs in ex.map(work,jobs[k:k+chunk]) for r in rs]
        pd.DataFrame(out,columns=['ticker','t','b','a','h','l','v']).astype({c:float for c in 'bahlv'}).to_parquet(f'side/.tmp_{mode}{len(sys.argv)}'); os.replace(f'side/.tmp_{mode}{len(sys.argv)}',f'side/{mode}{len(sys.argv)}_{k:06d}.parquet')
        print(k+chunk,round(time.time()-t0),'rows',len(out),stats,flush=True)
