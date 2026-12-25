"""Join other-esport Kalshi markets to PandaScore map results; build quotes."""
import duckdb as db,json,collections,datetime,re,sys
from zoneinfo import ZoneInfo
import pandas as pd
R='/tmp/ht46/esports'
def ts(x):return int(datetime.datetime.fromisoformat(x.replace('Z','+00:00')).timestamp()) if x else 0
def norm(x):return re.sub('[^a-z0-9]','',(x or '').lower())
out=[]
for series,game in [('KXVALORANTGAME','valorant'),('KXDOTA2GAME','dota2')]:
    ps=collections.defaultdict(list)
    for m in json.load(open(f'{R}/ps_{game}.json')):
        o=[x['opponent'] for x in m.get('opponents') or [] if x.get('opponent')]
        if len(o)!=2 or m.get('status')!='finished' or m.get('match_type')!='best_of':continue
        ids={}
        for t in o:
            for k in {norm(t['name']),norm(t.get('acronym'))}-{''}: ids[k]=t['id']
        gs={g['position']:(ts(g.get('end_at')),(g.get('winner') or {}).get('id')) for g in m.get('games') or []}
        entry=dict(id=m['id'],sched=ts(m.get('scheduled_at')),orig=ts(m.get('original_scheduled_at')),bo=m['number_of_games'],ids=ids,games=gs,tid={t['id'] for t in o})
        for k in ids: ps[k].append(entry)
    mk=db.sql(f"select ticker,event_ticker,yes_sub_title,result,close_time from read_parquet('{R}/markets/series={series}/*.parquet') union select ticker,event_ticker,yes_sub_title,result,close_time from read_parquet('{R}/markets/hist_{series}.parquet') where result in ('yes','no')").df().drop_duplicates('ticker')
    C=collections.Counter()
    for ev,g in mk.groupby('event_ticker'):
        if len(g)!=2:continue
        key=ev.split('-')[1]
        start=int(datetime.datetime.strptime(key[:11],'%y%b%d%H%M').replace(tzinfo=ZoneInfo('America/New_York')).timestamp())
        names=[norm(n) for n in g.yes_sub_title]
        cands=[p for p in ps.get(names[0],[]) if names[1] in p['ids'] and p['ids'][names[0]]!=p['ids'][names[1]] and min(abs(start-p['sched']),abs(start-p['orig']))<=3*3600]
        cands={p['id']:p for p in cands}.values()
        if len(cands)!=1:C['unmatched']+=1;continue
        p=list(cands)[0];C['matched']+=1
        for (_,r),nm in zip(g.iterrows(),names):
            me=p['ids'][nm];row=dict(series=series,ticker=r.ticker,event=ev,start=start,bo=p['bo'],won=int(r.result=='yes'),close=ts(r.close_time))
            w=l=0
            for n in range(1,6):
                gg=p['games'].get(n)
                if not gg or not gg[0] or not gg[1]:break
                x=int(gg[1]==me);w+=x;l+=1-x;row[f'g{n}end']=gg[0];row[f'g{n}won']=x
            row['maps_won']=w;row['maps_lost']=l;out.append(row)
    print(series,C)
df=pd.DataFrame(out)
df=df[df.groupby('event').won.transform('sum')==1]
print('series consistent',((df.maps_won>df.maps_lost)==(df.won==1)).groupby(df.series).mean().to_dict())
df=df[(df.maps_won>df.maps_lost)==(df.won==1)]
print(df.groupby(['series','bo']).event.nunique())
df.to_parquet('/tmp/ht46/work/xevents.parquet')
db.execute(f"""copy (select ticker,end_period_ts as t,
 cast(round(cast(coalesce("yes_bid.close_dollars","yes_bid.close") as double)*100,3) as float) b, cast(round(cast(coalesce("yes_ask.close_dollars","yes_ask.close") as double)*100,3) as float) a,
 cast(round(cast(coalesce("price.high_dollars","price.high") as double)*100,3) as float) h, cast(round(cast(coalesce("price.low_dollars","price.low") as double)*100,3) as float) l, cast(coalesce(volume_fp,volume) as float) v
 from read_parquet('{R}/candles/*/candles.parquet',hive_partitioning=true,union_by_name=true)) to '/tmp/ht46/work/xquotes.parquet' (format parquet)""")
