"""Shared-inventory break making with cheaper-leftover variants, 6c spread. Exploratory, all periods already viewed.
hold: settle leftovers. late: only reduce inventory in the last N minutes. cross: also cross the cheapest book (taker fee) at the last quote."""
import sys; from side_lib import *
src=open('break_mm_shared.py').read().split('def run')[0]; exec(src)
def leave(n,last):
    best=-1e9
    for sg,b,a in last.values():
        if not (b>0 and a<100): continue
        v=(b-fee(b)) if sg*n>0 else (100-a-fee(a))   # value of closing one unit of n through this book
        best=max(best,v)
    return best
def run(late,cross,cap,th):
    rows=[]
    for key,x in p.groupby('key',sort=False):
        n=0;cash=0.;tr=0;quoted=0;last={}; end=x.t.max(); yl=x.loser_wins.iloc[0]
        for kd,sg,b,a,h,l,v,t in zip(x.kind.values,x.sg.values,x.b.values,x.a.values,x.h.values,x.l.values,x.v.values,x.t.values):
            last[kd]=(sg,b,a)
            if not (b>0 and a<100 and a-b>=6): continue
            quoted+=1
            if not v>0: continue
            for fill,d,px in ((h>a-1+th,-1,a-1),(l<b+1-th,1,b+1)):
                nn=n+d*sg
                if not fill or abs(nn)>cap or (t>end-late*60 and abs(nn)>=abs(n)): continue
                n=nn; cash+=-d*px+(0 if sg*d==d else 100*d); tr+=1
        if quoted:
            v=leave(np.sign(n),last) if n else 0
            net=cash+100*yl*n
            if cross and n and v>-1e8: net=cash+(n*v if n>0 else -abs(n)*(100-v))
            rows.append((x.date.iloc[0],tr,n,net))
    return pd.DataFrame(rows,columns='date trades pos net'.split())
r=[]
for th in (0,1):
  for late,cross,cap in ((0,0,1),(3,0,1),(5,0,1),(0,1,1),(3,1,1),(0,0,2),(0,1,2)):
    y=run(late,cross,cap,th); wk=y.groupby(pd.to_datetime(y.date).dt.strftime('%G-%V')).net.sum()
    r.append((th,late,cross,cap,len(y),round(y.trades.mean(),2),round(y.pos.abs().mean(),2),round(y.net.mean(),2),ci(y),round(y.net.std(),1),f'{(wk>0).sum()}/{len(wk)}',round(y.net.sum()/100,2)))
print(sys.argv[1:]);print(pd.DataFrame(r,columns='through late cross cap matches trades abs_pos net ci sd weeks usd'.split()).to_string())
