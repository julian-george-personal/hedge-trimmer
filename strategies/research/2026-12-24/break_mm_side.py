"""Break market making in map-two and total-maps books after map one. usage: disc|dev2|conf2"""
import sys; from side_lib import *
x=signals(); x=x[(x.y==x.expect)&(x.period==sys.argv[1])]; x['t0']=(np.ceil((x.g1end+90)/60)*60).astype('int64'); x['stop']=(x.g2begin//60*60).astype('int64'); x=x[(x.stop>x.t0)&(x.stop<x.t0+3600)]
db.register('s',x[['ticker','key','kind','date','y','t0','stop']])
p=db.sql("""with q as (select * from 'side/*_*.parquet'), g as (select s.*,unnest(generate_series(t0,stop-60,60)) t from s where ticker in (select ticker from q)), k as (select g.*,q.b,q.a from g asof join q on q.ticker=g.ticker and q.t<=g.t)
 select k.*,n.h,n.l,n.v from k left join q n on n.ticker=k.ticker and n.t=k.t+60 order by ticker,t""").df()
def run(ms,through,mx=100):
    rows=[]
    for tk,x in p.groupby('ticker',sort=False):
        pos=0;cash=0.;tr=0;quoted=0;last=np.nan
        for b,a,h,l,v in zip(x.b.values,x.a.values,x.h.values,x.l.values,x.v.values):
            if not (b>0 and a<100): continue
            last=(b+a)/2
            if not ms<=a-b<=mx: continue
            quoted+=1
            if not v>0: continue
            if h>a-1+through and pos>-1: pos-=1;cash+=a-1;tr+=1
            if l<b+1-through and pos<1: pos+=1;cash-=b+1;tr+=1
        if quoted: rows.append((x.kind.iloc[0],x.date.iloc[0],tr,pos,cash+pos*100*x.y.iloc[0],cash+pos*last))
    return pd.DataFrame(rows,columns='kind date trades pos net mtm'.split())
r=[]
for ms,th,mx in ((4,0,100),(6,0,100),(6,1,100),(6,0,20),(6,1,20)):
    o=run(ms,th,mx)
    for k,y in list(o.groupby('kind'))+[('all',o)]:
        wk=y.groupby(pd.to_datetime(y.date).dt.strftime('%G-%V')).net.sum()
        r.append((f'{ms}-{mx}',th,k,len(y),round(y.trades.mean(),2),round(y.pos.mean(),2),round(y.net.mean(),2),ci(y),round(y.mtm.mean(),2),ci(y,'mtm'),f'{(wk>0).sum()}/{len(wk)}',round(y.net.sum()/100,2)))
print(pd.DataFrame(r,columns='spread through book n trades pos net ci mtm mtm_ci weeks usd'.split()).to_string())
