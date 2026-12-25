"""Pre-match value against a map-level Elo model built only from earlier results. usage: disc|conf"""
import sys, collections; from side_lib import *
import datetime
def ts(x): return int(datetime.datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp())
m=db.sql("select id,begin_at,end_at,number_of_games,opponents,games from 'matches.parquet' where status='finished' and begin_at is not null and end_at is not null").fetchall()
R=collections.defaultdict(lambda:1500.); N=collections.Counter(); pred={}
ev=[]
for id,b,en,bo,opp,games in m:
    if not opp or len(opp)!=2: continue
    a,c=[o['opponent']['id'] for o in opp]; w=[g['winner']['id'] for g in games if g['winner'] and g['winner']['id'] in (a,c)]
    ev+= [(ts(b)-1800,0,id,a,c,w),(ts(en),1,id,a,c,w)]
ev.sort(key=lambda z:z[:3]); print('history',datetime.datetime.fromtimestamp(ev[0][0]),len(ev)//2)
for t,k,id,a,c,w in ev:
    p=1/(1+10**((R[c]-R[a])/400))
    if k==0: pred[id]=(a,c,p,min(N[a],N[c]))
    else:
        for x in w: q=1/(1+10**((R[c]-R[a])/400)); K=40 if min(N[a],N[c])<20 else 20; d=K*((x==a)-q); R[a]+=d; R[c]-=d
        N[a]+=len(w); N[c]+=len(w)
names={}
for id,opp in db.sql("select id,opponents from 'matches.parquet'").fetchall():
    if opp and len(opp)==2: names[id]={__import__('re').sub('[^a-z0-9]','',o['opponent']['name'].lower()):o['opponent']['id'] for o in opp}
e=pd.read_parquet('events.parquet'); mk=pd.read_parquet('markets.parquet').set_index('ticker').yes_sub_title.str.lower().str.replace('[^a-z0-9]','',regex=True)
e['tid']=[names.get(i,{}).get(mk.get(t)) for i,t in zip(e.id,e.ticker)]
e['pm']=[None if i not in pred else pred[i][2] if pred[i][0]==t else 1-pred[i][2] for i,t in zip(e.id,e.tid)]; e['maps']=[pred.get(i,(0,0,0,0))[3] for i in e.id]
e=e[e.pm.notna()&e.bo.isin([1,3])]; p=e.pm.astype(float); e['fair']=100*np.where(e.bo==1,p,p*p*(3-2*p))
e['date']=pd.to_datetime(e.start,unit='s',utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d'); e['period']=np.where(e.date<'2026-10-01','disc','conf'); e=e[(e.period==sys.argv[1])&(e.maps>=20)]
e['t']=((e.start-900)//60*60).astype('int64'); s=e[['ticker','event','date','t','fair','won','maps','tier']]; db.register('s',s)
d=db.sql("""with q as (select * from 'quotes.parquet'), z as (select s.*,q.b,q.a from s asof join q on q.ticker=s.ticker and q.t<=s.t where q.b>0 and q.a<100 and q.a>q.b)
 select z.*,min(q.l) filter(q.v>0) l from z left join q on q.ticker=z.ticker and q.t>z.t and q.t<=z.t+600 group by all""").df()
d['mid']=(d.a+d.b)/2
ll=lambda q:-np.mean(d.won*np.log(q/100)+(1-d.won)*np.log(1-q/100)); print('n',len(d),'logloss elo',ll(d.fair.clip(1,99)).round(4),'market',ll(d.mid).round(4),'blend 80/20',ll(.8*d.mid+.2*d.fair).round(4))
r=[]
for g0,lab in ((d,'all'),(d[d.mid>50],'fav'),(d[d.mid<=50],'dog')):
  for x in (3,8,15,25):
    g=g0[g0.fair-g0.a>=x].copy();
    if len(g)<30: continue
    lim=g.b+1; f=g.l<lim; pr=100*g.won-lim; g['net']=pr*f; g['tk']=100*g.won-g.a-fee(g.a)
    r.append((lab,x,len(g),int(f.sum()),round(g.net.mean(),2),ci(g),round(g.won.mean(),2),round(g.a.mean(),1),round(g.tk.mean(),2),ci(g,'tk')))
print(pd.DataFrame(r,columns='who min_edge n fills net ci won avg_ask taker taker_ci'.split()).to_string())
