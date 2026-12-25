"""Identical-payoff check after map one: over 2.5 pays exactly when the map-one loser wins map two. usage: disc|conf"""
import sys; from side_lib import *
x=signals(); x=x[(x.y==x.expect)&(x.period==sys.argv[1])]; db.register('x',x)
d=db.sql("""with g as (select ticker,kind,key,date,g1end,g2begin,g2end,expect,unnest(generate_series((ceil((g1end+60)/60)*60)::bigint,(g2end-300)::bigint,60)) t from x where ticker in (select distinct ticker from 'side/*_*.parquet')),
 q as (select ticker,t,b,a from 'side/*_*.parquet')
 select g.*,q.b,q.a from g asof join q on q.ticker=g.ticker and q.t<=g.t where q.b>0 and q.a<100 and q.a>q.b""").df()
w=d.kind=='map2_winner'; d['yl']=np.where(w,1-d.expect,d.expect); b,a=d.b.copy(),d.a.copy(); d.loc[w,'b']=100-a[w]; d.loc[w,'a']=100-b[w]
p=d.pivot_table(index=['key','t','date','g1end','g2begin','yl'],columns='kind',values=['b','a']); p.columns=[f'{u}_{v}' for u,v in p.columns]; p=p.reset_index()
p.to_parquet(f'pairs_{sys.argv[1]}.parquet')
kinds=[k for k in ('over','map2_loser','map2_winner') if f'a_{k}' in p]; r=[]
for buy in kinds:
  for sell in kinds:
    if buy==sell: continue
    z=p[p[f'a_{buy}'].notna()&p[f'b_{sell}'].notna()].copy(); c,v=z[f'a_{buy}'],z[f'b_{sell}']
    z['edge']=v-c-fee(c)-fee(v); k=z[z.edge>0]; f=k.sort_values('t').groupby('key').edge.first()
    nxt=k.merge(z.assign(t=z.t-60)[['key','t','edge']],on=['key','t'],suffixes=('','_next'))
    r.append((buy,sell,z.key.nunique(),len(z),round((z.edge>0).mean(),4),len(f),round(f.mean(),1),round((nxt.edge_next>0).mean(),2)))
print(pd.DataFrame(r,columns='buy sell matches minutes frac_minutes matches_with_arb first_edge still_there_next_min'.split()).to_string())
