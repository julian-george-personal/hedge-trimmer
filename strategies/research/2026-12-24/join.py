import duckdb as db,json,collections,datetime,re
from zoneinfo import ZoneInfo
import pandas as pd
def ts(x):return int(datetime.datetime.fromisoformat(x.replace('Z','+00:00')).timestamp()) if x else 0
def norm(x):return re.sub('[^a-z0-9]','',x.lower())
# Kalshi map-winner markets: (event key, map n) -> competitor -> (result, close, settle)
kmap=collections.defaultdict(dict)
for line in open('maps.jsonl'):
    ticker,result,close,settle,cid,name=json.loads(line)
    try:_,key,n,team=ticker.split('-')
    except ValueError:continue
    if result in ('yes','no') and cid and settle: kmap[key,int(n)][cid]=(result,ts(close),ts(settle))
ps=collections.defaultdict(list)
for id,sched,orig,begin,end,nog,opps,games,tier in db.sql("""select id,scheduled_at,original_scheduled_at,begin_at,end_at,number_of_games,opponents,games,"tournament.tier" from 'matches.parquet' where match_type='best_of' and status='finished'""").fetchall():
    if not opps or len(opps)!=2:continue
    teams={norm(o['opponent']['name']):o['opponent']['id'] for o in opps}
    gs={g['position']:(ts(g['end_at']),g['winner']['id'] if g['winner'] else None,ts(g['begin_at'])) for g in games}
    ps[tuple(sorted(teams))].append(dict(id=id,sched=ts(sched),orig=ts(orig),begin=ts(begin),end=ts(end),bo=nog,teams=teams,games=gs,tier=tier))
rows=[];C=collections.Counter()
for t,c,name,opp,result,close in db.sql("""select ticker,"custom_strike.esports_competitor",yes_sub_title,
   case when ticker=first_value(ticker) over w then last_value(yes_sub_title) over w else first_value(yes_sub_title) over w end, result,close_time
   from 'markets.parquet' window w as (partition by event_ticker order by ticker rows between unbounded preceding and unbounded following)""").fetchall():
    key=t.split('-')[1]
    start=int(datetime.datetime.strptime(key[:11],'%y%b%d%H%M').replace(tzinfo=ZoneInfo('America/New_York')).timestamp())
    opts=[p for p in ps[tuple(sorted([norm(name),norm(opp)]))] if min(abs(start-p['sched']),abs(start-p['orig']))<=3600]
    if len(opts)!=1: C['unmatched']+=1;continue
    p=opts[0]; me=p['teams'].get(norm(name))
    if me is None or result not in ('yes','no'): C['bad']+=1;continue
    C['matched']+=1
    row=dict(ticker=t,event=key,cid=c,id=p['id'],bo=p['bo'],tier=p['tier'],start=start,begin=p['begin'],mend=p['end'],won=int(result=='yes'),close=ts(close))
    wins=losses=0
    for n in range(1,6):
        g=p['games'].get(n)
        if not g or not g[0] or not g[1]: break
        w=int(g[1]==me); wins+=w; losses+=1-w
        km=kmap.get((key,n),{})
        mc=km.get(c,(None,0,0))
        row.update({f'g{n}end':g[0],f'g{n}begin':g[2],f'g{n}won':w,f'g{n}close':mc[1],f'g{n}settle':mc[2],f'g{n}ok':(mc[0] is None) or ((mc[0]=='yes')==bool(w))})
    row['maps_won']=wins;row['maps_lost']=losses
    rows.append(row)
print(C)
df=pd.DataFrame(rows)
df=df[df.groupby('event').ticker.transform('size')==2]
df=df[df.groupby('event').won.transform('sum')==1]
print(len(df), df.event.nunique(), df.bo.value_counts().to_dict())
print('series consistent', ((df.maps_won>df.maps_lost)==(df.won==1)).mean())
df.to_parquet('events.parquet')
