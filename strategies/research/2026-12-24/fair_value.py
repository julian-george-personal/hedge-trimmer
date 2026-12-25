"""CS2 match market after maps one and two against a fair value implied by the pre-match price. usage: disc|conf"""
import sys; from side_lib import *
d=pd.read_parquet('postmap.parquet'); d['period']=np.where(d.date<'2026-10-01','disc','conf')
d=d[(d.period==sys.argv[1])&(d.pre>0)]
grid=np.linspace(0.001,0.999,999); p=np.interp(d.pre/100,grid**2*(3-2*grid),grid)
d['fair']=100*np.where(d.n==1,np.where(d.map_won==1,1-(1-p)**2,p**2),p)
d['gap']=d.mid-d.fair
print('calibration of loser after map one: mid, fair, won'); z=d[(d.n==1)&(d.map_won==0)&(d.side=='no')&(d.delay==30)]
print(z.groupby(pd.cut(z.gap,[-100,-12,-6,-2,2,6,12,100]))[['pre','mid','fair','won','spread']].mean().round(2).assign(n=z.groupby(pd.cut(z.gap,[-100,-12,-6,-2,2,6,12,100])).size()).to_string())
r=[]
for n,mw,lab in ((1,0,'0-1 loser'),(2,1,'1-1 equalizer'),(2,0,'1-1 blew lead')):
  for side in ('no','yes'):
    for ms in (1,4):
      g0=d[(d.n==n)&(d.map_won==mw)&(d.side==side)&(d.spread>=ms)]
      edge=(g0.limit-g0.fair) if side=='no' else (g0.fair-g0.limit)
      for lo,hi in ((-100,0),(0,5),(5,10),(10,100),(5,100)):
        k=(edge>=lo)&(edge<hi); a=g0[k&(g0.delay==30)]; b=g0[k&(g0.delay==90)]
        r.append((lab,'sell' if side=='no' else 'buy',ms,f'{lo}..{hi}',len(a),int(a.fill.sum()),round((a.profit[a.fill]>0).mean(),2),round(a.net.mean(),2),ci(a),round(b.net.mean(),2),round(a.net_adv.mean(),2),round(a.taker.mean(),2)))
print(pd.DataFrame(r,columns='state side minspread edge n fills win net ci net90 adv taker'.split()).to_string())
