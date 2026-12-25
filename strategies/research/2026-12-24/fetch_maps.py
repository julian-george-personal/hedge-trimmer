import time,requests,json
s=requests.Session()
for prefix in ['','historical/']:
 params=dict(series_ticker="KXCS2MAP",limit=1000)
 if not prefix:params['status']='settled'
 for i in range(80):
  for trial in range(6):
   try:
    r=s.get('https://api.elections.kalshi.com/trade-api/v2/'+prefix+'markets',params=params,timeout=20)
    r.raise_for_status()
    d=r.json()
    break
   except Exception as e: print(str(e)[:120]);time.sleep(2)
  else:break
  m=d['markets']
  if not m:break
  print(i,len(m),m[-1]['close_time'])
  with open("maps.jsonl","a") as f:
   for x in m:print(json.dumps([x['ticker'],x['result'],x['close_time'],x.get('settlement_ts'),x.get('custom_strike',{}).get('esports_competitor'),x['yes_sub_title']]),file=f)
  if not d.get('cursor') or m[-1]['close_time']<'2026-06-01':break
  params['cursor']=d['cursor']
  time.sleep(.25)
