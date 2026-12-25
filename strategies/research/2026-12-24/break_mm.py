"""Requote both sides every minute in map breaks with an inventory cap; stop at next map start; hold leftovers. usage: disc|conf"""
import sys; from side_lib import *
e=pd.read_parquet('events.parquet'); e=e[e.bo==3]; e['date']=pd.to_datetime(e.start,unit='s',utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d'); e['period']=np.where(e.date<'2026-10-01','disc','conf'); e=e[e.period==sys.argv[1]]
s=[]
for n in (1,2):
    z=e[(e[f'g{n}end']>0)&(e[f'g{n+1}begin']>e[f'g{n}end'])&(e[f'g{n}won']==(0 if n==1 else 1))]
    if n==2: z=z[z.g1won==0]
    s.append(z[['ticker','event','date','won']].assign(brk=n,t0=(np.ceil((z[f'g{n}end']+90)/60)*60).astype('int64'),stop=(z[f'g{n+1}begin']//60*60).astype('int64')))
s=pd.concat(s); s=s[(s.stop>s.t0)&(s.stop<s.t0+3600)]; db.register('s',s)
# quote known at t; fills only from the following minute's candle (t, t+60]
p=db.sql("""with g as (select s.*,unnest(generate_series(t0,stop-60,60)) t from s), k as (select g.*,q.b,q.a from g asof join 'quotes.parquet' q on q.ticker=g.ticker and q.t<=g.t)
 select k.*,n.h,n.l,n.v from k left join 'quotes.parquet' n on n.ticker=k.ticker and n.t=k.t+60 order by brk,ticker,t""").df()
p['lb']=p.groupby(['brk','ticker']).b.shift(1); p['la']=p.groupby(['brk','ticker']).a.shift(1)
def run(ms=4,cap=1,through=0,stale=False):
    """through: extra cents a trade must print past our quote. stale: quote from the previous minute's book."""
    rows=[]
    for (brk,tk),x in p.groupby(['brk','ticker'],sort=False):
        pos=0;cash=0.;tr=0;quoted=0;last=np.nan
        B,A=(x.lb.values,x.la.values) if stale else (x.b.values,x.a.values)
        for b,a,cb,ca,h,l,v in zip(B,A,x.b.values,x.a.values,x.h.values,x.l.values,x.v.values):
            if cb>0 and ca<100: last=(cb+ca)/2
            if not (b>0 and a<100 and a-b>=ms): continue
            sell,buy=a-1,b+1
            if stale and (sell<=cb or buy>=ca): continue  # post-only would be rejected
            quoted+=1
            if not v>0: continue
            if h>sell+through and pos>-cap: pos-=1;cash+=sell;tr+=1
            if l<buy-through and pos<cap: pos+=1;cash-=buy;tr+=1
        if quoted: rows.append((brk,x.date.iloc[0],tr,pos,cash+pos*100*x.won.iloc[0],cash+pos*last))
    return pd.DataFrame(rows,columns='brk date trades pos net mtm'.split())
r=[]
for lab,kw in (('PRIMARY 4c cap1',{}),('trade 1c further through',dict(through=1)),('trade 2c further through',dict(through=2)),('stale quotes',dict(stale=True)),('stale + 1c through',dict(stale=True,through=1)),('spread>=6',dict(ms=6)),('cap 3',dict(cap=3))):
    o=run(**kw); o.to_parquet(f"mm_{sys.argv[1]}_{lab.replace(' ','_')}.parquet")
    for bl,y in (('map1',o[o.brk==1]),('map2',o[o.brk==2]),('both',o)):
        if bl!='both' and lab[0]!='P': continue
        wk=y.groupby(pd.to_datetime(y.date).dt.strftime('%G-%V')).net.sum()
        r.append((lab,bl,len(y),round(y.trades.mean(),2),round(y.pos.mean(),2),round(y.net.mean(),2),ci(y),round(y.mtm.mean(),2),ci(y,'mtm'),f'{(wk>0).sum()}/{len(wk)}',round(y.net.sum()/100,2),round(wk.min()/100,2)))
print(pd.DataFrame(r,columns='variant break breaks trades avg_pos net ci mark_to_mid mtm_ci weeks usd worst_wk'.split()).to_string())
