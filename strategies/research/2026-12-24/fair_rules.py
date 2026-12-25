"""Rules A and B from FROZEN_fair_value.txt. usage: disc|conf"""
import sys; from side_lib import *
d=pd.read_parquet('postmap.parquet'); d['period']=np.where(d.date<'2026-10-01','disc','conf')
d=d[(d.period==sys.argv[1])&(d.pre>0)&(d.side=='no')]
grid=np.linspace(0.001,0.999,999); p=np.interp(d.pre/100,grid**2*(3-2*grid),grid)
d['edge']=d.limit-100*np.where(d.n==1,p**2,p)
loser=(d.n==1)&(d.map_won==0); eq=(d.n==2)&(d.map_won==1); tight=d.spread<4
r=[]
for lab,k in (('A tight, edge>=0',loser&tight&(d.edge>=0)),('A tight, no edge filter',loser&tight),('A tight, edge<0',loser&tight&(d.edge<0)),('B equalizer edge>=5',eq&(d.edge>=5)),('B equalizer edge<5',eq&(d.edge<5))):
    a=d[k&(d.delay==30)]; b=d[k&(d.delay==90)]; wk=a.groupby(pd.to_datetime(a.date).dt.strftime('%G-%V')).net.sum()
    r.append((lab,len(a),int(a.fill.sum()),round((a.profit[a.fill]>0).mean(),2),round(a.net.mean(),2),ci(a),round(b.net.mean(),2),ci(b),round(a.net_adv.mean(),2),round(a.net_late.mean(),2),round(a.taker.mean(),2),ci(a,'taker'),f'{(wk>0).sum()}/{len(wk)}'))
print(pd.DataFrame(r,columns='rule n fills win net ci net90 ci90 adv late taker taker_ci weeks'.split()).to_string())
