"""Rest an order in one book when it beats the twin book's price for the identical payoff. usage: disc|conf"""
import sys; from side_lib import *
p=pd.read_parquet(f'pairs_{sys.argv[1]}.parquet'); x=signals(); tk=x.pivot_table(index='key',columns='kind',values='ticker',aggfunc='first'); start=x.drop_duplicates('key').set_index('key')
p=p[(p.t<=p.g2begin+1200)]
db.execute("create table tr as select ticker,t,h,l from 'side/*_*.parquet' where v>0")
r=[]
pairs=[('over','map2_loser'),('map2_loser','over')]+([('map2_loser','map2_winner')] if 'b_map2_winner' in p else [])
for trade,ref in pairs:
  if f'b_{trade}' not in p or f'b_{ref}' not in p: continue
  z=p.dropna(subset=[f'b_{trade}',f'a_{trade}',f'b_{ref}',f'a_{ref}']).copy()
  z['ref']=(z[f'b_{ref}']+z[f'a_{ref}'])/2; z['rs']=z[f'a_{ref}']-z[f'b_{ref}']; z['ticker']=z.key.map(tk[trade])
  for side in ('buy','sell'):
    z['lim']=z[f'b_{trade}']+1 if side=='buy' else z[f'a_{trade}']-1
    z['gap']=(z.ref-z.lim) if side=='buy' else (z.lim-z.ref)
    for mg in (2,5,10):
      for maxrs in (6,100):
        s=z[(z.gap>=mg)&(z.rs<=maxrs)&(z[f'a_{trade}']-z[f'b_{trade}']>=2)].sort_values('t').groupby('key').first().reset_index()
        if len(s)<20: continue
        g=db.sql("select s.*,m.h,m.l from s left join (select s.ticker,max(tr.h) h,min(tr.l) l from s join tr on tr.ticker=s.ticker and tr.t>s.t and tr.t<=s.t+600 group by 1) m using(ticker)").df()
        f=(g.l<g.lim) if side=='buy' else (g.h>g.lim); pr=(100*g.yl-g.lim)*(1 if side=='buy' else -1); g['net']=pr*f
        r.append((trade,side,mg,maxrs,len(g),int(f.sum()),round((pr[f]>0).mean(),2),round(g.net.mean(),2),ci(g),round(pr.mean(),2)))
print(pd.DataFrame(r,columns='trade side min_gap max_ref_spread n fills win net ci if_always_filled'.split()).to_string())
