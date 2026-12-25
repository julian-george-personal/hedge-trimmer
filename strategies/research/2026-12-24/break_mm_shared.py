"""Break market making across the three equivalent books with one shared inventory cap. usage: PERIOD [PERIOD...]"""
import sys; from side_lib import *
x=signals(); x=x[(x.y==x.expect)&x.period.isin(sys.argv[1:])]; x['t0']=(np.ceil((x.g1end+90)/60)*60).astype('int64'); x['stop']=(x.g2begin//60*60).astype('int64'); x=x[(x.stop>x.t0)&(x.stop<x.t0+3600)]
db.register('s',x[['ticker','key','kind','date','y','t0','stop','period']])
p=db.sql("""with q as (select * from 'side/*_*.parquet'), g as (select s.*,unnest(generate_series(t0,stop-60,60)) t from s where ticker in (select ticker from q)), k as (select g.*,q.b,q.a from g asof join q on q.ticker=g.ticker and q.t<=g.t)
 select k.*,n.h,n.l,n.v from k left join q n on n.ticker=k.ticker and n.t=k.t+60 order by key,t,ticker""").df()
p['sg']=np.where(p.kind=='map2_winner',-1,1); p['loser_wins']=np.where(p.sg<0,1-p.y,p.y)
p['pb']=p.groupby('ticker').b.shift(1); p['pa']=p.groupby('ticker').a.shift(1)
def run(ms,through,stale,shared):
    rows=[]
    for key,x in p.groupby('key',sort=False):
        pos={};cash=0.;tr=0;quoted=0;mid={}; yl=x.loser_wins.iloc[0]
        B,A=(x.pb.values,x.pa.values) if stale else (x.b.values,x.a.values)
        for kd,sg,b,a,cb,ca,h,l,v in zip(x.kind.values,x.sg.values,B,A,x.b.values,x.a.values,x.h.values,x.l.values,x.v.values):
            if cb>0 and ca<100: mid[kd]=(cb+ca)/2 if sg>0 else 100-(cb+ca)/2
            if not (b>0 and a<100 and a-b>=ms): continue
            if stale and (a-1<=cb or b+1>=ca): continue
            quoted+=1
            if not v>0: continue
            for fill,d,px in ((h>a-1+through,-1,a-1),(l<b+1-through,1,b+1)):
                exp=sum(pos.values()) if shared else pos.get(kd,0)
                if fill and abs(exp+d*sg)<=1: pos[kd]=pos.get(kd,0)+d*sg; cash+=-d*px+(0 if sg*d==d else 100*d); tr+=1
        if quoted: n=sum(pos.values()); ref=np.mean(list(mid.values())) if mid else 50; rows.append((x.date.iloc[0],tr,n,cash+100*yl*n,cash+ref*n))
    return pd.DataFrame(rows,columns='date trades pos net mtm'.split())
r=[]
for ms in (4,6):
  for th,st in ((0,False),(1,False),(0,True)):
    for sh in (True,False):
      y=run(ms,th,st,sh); wk=y.groupby(pd.to_datetime(y.date).dt.strftime('%G-%V')).net.sum()
      r.append((ms,th,st,sh,len(y),round(y.trades.mean(),2),round(y.pos.abs().mean(),2),round(y.pos.mean(),2),round(y.net.mean(),2),ci(y),round(y.mtm.mean(),2),ci(y,'mtm'),f'{(wk>0).sum()}/{len(wk)}',round(y.net.sum()/100,2),round(wk.min()/100,2)))
print(sys.argv[1:]); print(pd.DataFrame(r,columns='spread through stale shared matches trades abs_pos pos net ci mtm mtm_ci weeks usd worst_wk'.split()).to_string())
