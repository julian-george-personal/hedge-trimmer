"""Market making in the two map-two winner books before and during map one. usage: PERIOD [PERIOD...]"""
import sys; from side_lib import *
x=signals(); x=x[(x.y==x.expect)&x.period.isin(sys.argv[1:])&(x.kind!='over')&(x.g1end>x.g1begin)]
x['t0']=((x.g1begin-1500)//60*60).astype('int64'); x['live']=(x.g1begin//60*60).astype('int64'); x['stop']=((x.g1end-120)//60*60).astype('int64')
db.register('s',x[['ticker','key','kind','date','y','t0','live','stop']])
p=db.sql("""with q as (select * from 'side/recent*.parquet'), g as (select s.*,unnest(generate_series(t0,stop,60)) t from s where ticker in (select ticker from q)), k as (select g.*,q.b,q.a from g asof join q on q.ticker=g.ticker and q.t<=g.t)
 select k.*,n.h,n.l,n.v from k left join q n on n.ticker=k.ticker and n.t=k.t+60 order by key,t,ticker""").df()
p['sg']=np.where(p.kind=='map2_winner',-1,1); p['lw']=np.where(p.sg<0,1-p.y,p.y)
def run(d0,ms,th,mx):
    rows=[]
    for key,x in d0.groupby('key',sort=False):
        n=0;cash=0.;tr=0;quoted=0;mid={}
        for kd,sg,b,a,h,l,v in zip(x.kind.values,x.sg.values,x.b.values,x.a.values,x.h.values,x.l.values,x.v.values):
            if not (b>0 and a<100): continue
            mid[kd]=(b+a)/2 if sg>0 else 100-(b+a)/2
            if not ms<=a-b<=mx: continue
            quoted+=1
            if not v>0: continue
            for fill,d,px in ((h>a-1+th,-1,a-1),(l<b+1-th,1,b+1)):
                if fill and abs(n+d*sg)<=1: n+=d*sg; cash+=-d*px+(0 if sg*d==d else 100*d); tr+=1
        if quoted: rows.append((x.date.iloc[0],tr,n,cash+100*x.lw.iloc[0]*n,cash+np.mean(list(mid.values()))*n))
    return pd.DataFrame(rows,columns='date trades pos net mtm'.split())
r=[]
for nm,d0 in (('prematch',p[p.t<p.live]),('map one',p[p.t>=p.live])):
  for ms,th,mx in ((4,0,100),(4,1,100),(6,0,100),(6,1,100),(6,0,20)):
    y=run(d0,ms,th,mx); wk=y.groupby(pd.to_datetime(y.date).dt.strftime('%G-%V')).net.sum()
    r.append((nm,ms,mx,th,len(y),round(y.trades.mean(),2),round(y.net.mean(),2),ci(y),round(y.mtm.mean(),2),ci(y,'mtm'),f'{(wk>0).sum()}/{len(wk)}',round(y.net.sum()/100,2)))
print(sys.argv[1:]); print(pd.DataFrame(r,columns='phase min_spread max_spread through matches trades net ci mtm mtm_ci weeks usd'.split()).to_string())
