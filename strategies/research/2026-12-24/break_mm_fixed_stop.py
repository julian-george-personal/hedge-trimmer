"""Causal break making: two-way quotes for the first OPEN minutes, then reduce-only until map two is reported.
Uses only elapsed time since map one ended. LAG = minutes the map-two start is reported late. usage: PERIOD..."""
import sys; from side_lib import *
LAG=int(__import__('os').environ.get('LAG','0'))
CUT=int(__import__('os').environ['CUT']); CAPPED=int(__import__('os').environ.get('CAPPED','0'))
STALE=int(__import__('os').environ.get('STALE','0'))
src=open('break_mm_shared.py').read().split('def run')[0].replace("x=x[(x.stop>x.t0)","x['stop']=np.minimum(x.t0+60*CUT, x['stop']) if CAPPED else x.t0+60*CUT; x=x[(x.stop>x.t0)"); exec(src)
p['el']=(p.t-p.groupby('key').t.transform('min'))//60
if STALE: p['qb'],p['qa']=p.pb,p.pa
else: p['qb'],p['qa']=p.b,p.a
def closing_value(n,last):
    vals=[(b-fee(b)) if sg*n>0 else (100-a-fee(a)) for sg,b,a in last.values() if b>0 and a<100]
    return max(vals) if vals else None
def run(open_min,th,cap=1,ms=6):
    rows=[]
    for key,x in p.groupby('key',sort=False):
        n=0;cash=0.;tr=0;quoted=0;last={}; yl=x.loser_wins.iloc[0]
        for kd,sg,b,a,cb,ca,h,l,v,el in zip(x.kind.values,x.sg.values,x.qb.values,x.qa.values,x.b.values,x.a.values,x.h.values,x.l.values,x.v.values,x.el.values):
            last[kd]=(sg,cb,ca)
            if not (b>0 and a<100 and a-b>=ms): continue
            quoted+=1
            if STALE and (a-1<=cb or b+1>=ca): continue
            if not v>0: continue
            for fill,d,px in ((h>a-1+th,-1,a-1),(l<b+1-th,1,b+1)):
                nn=n+d*sg
                if not fill or abs(nn)>cap or (el>=open_min and abs(nn)>=abs(n)): continue
                n=nn; cash+=-d*px+(0 if sg*d==d else 100*d); tr+=1
        if quoted:
            v=closing_value(n,last) if n else None
            rows.append((x.date.iloc[0],tr,n,cash+100*yl*n,cash+100*yl*n if v is None else cash+(v if n>0 else -(100-v))))
    return pd.DataFrame(rows,columns='date trades pos net crossed'.split())
if __name__=='__main__':
    g=p.groupby('key').el.max()+1; r=[]
    print(sys.argv[1:],'lag',LAG,'stale',STALE,'break minutes quoted 10/25/50/75/90%',g.quantile([.1,.25,.5,.75,.9]).tolist())
    for th in (0,1):
      for q in (2,3,4,5,6,8,60):
        y=run(q,th); wk=y.groupby(pd.to_datetime(y.date).dt.strftime('%G-%V')).net.sum()
        r.append((th,q,len(y),round(y.trades.mean(),2),round(y.pos.abs().mean(),2),round(y.net.mean(),2),ci(y),round(y.net.std(),1),f'{(wk>0).sum()}/{len(wk)}',round(y.net.sum()/100,2),round(y.crossed.mean(),2),ci(y,'crossed')))
    print(pd.DataFrame(r,columns='through open_min matches trades abs_pos net ci sd weeks usd crossed crossed_ci'.split()).to_string())
