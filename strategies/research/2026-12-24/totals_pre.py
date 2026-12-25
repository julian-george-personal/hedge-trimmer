"""Pre-match total-maps price against the 2p(1-p) implied by the match price. usage: disc|conf"""
import sys; from side_lib import *
x=signals(); x=x[(x.kind=='over')&(x.y==x.expect)&(x.period==sys.argv[1])]; x['t']=((x.g1begin-300)//60*60).astype('int64'); db.register('x',x[['ticker','key','match_ticker','date','y','t']])
d=db.sql("""with q as (select * from 'side/*_*.parquet'), z as (select x.*,q.b,q.a from x asof join q on q.ticker=x.ticker and q.t<=x.t where q.b>0 and q.a<100 and q.a>q.b),
 w as (select z.*,(m.b+m.a)/2 mm from z asof join 'quotes.parquet' m on m.ticker=z.match_ticker and m.t<=z.t where m.b>0 and m.a<100)
 select w.*,max(q.h) filter(q.v>0) h,min(q.l) filter(q.v>0) l from w left join q on q.ticker=w.ticker and q.t>w.t and q.t<=w.t+900 group by all""").df()
grid=np.linspace(.001,.999,999); p=np.interp(d.mm/100,grid**2*(3-2*grid),grid); d['fair']=200*p*(1-p); d['mid']=(d.a+d.b)/2; d['spread']=d.a-d.b
print(d[['mid','fair','spread']].mean().round(2).to_dict(),'over rate',round(100*d.y.mean(),2),'n',len(d))
r=[]
for side in ('sell','buy'):
  lim=d.a-1 if side=='sell' else d.b+1; sg=-1 if side=='sell' else 1; f=(d.h>lim) if sg<0 else (d.l<lim); pr=sg*(100*d.y-lim); d['net']=pr*f; d['edge']=sg*(d.fair-lim); d['f']=f
  d['tk']=np.where(sg<0,d.b-100*d.y-fee(d.b),100*d.y-d.a-fee(d.a))
  for mn in (-100,0,4,8):
    g=d[d.edge>=mn]; r.append((side,mn,len(g),int(g.f.sum()),round(g.net.mean(),2),ci(g),round(g.tk.mean(),2),ci(g,'tk')))
print(pd.DataFrame(r,columns='side min_edge n fills net ci taker taker_ci'.split()).to_string())
