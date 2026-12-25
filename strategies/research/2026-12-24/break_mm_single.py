"""Clock rule with at most ONE order resting per direction across the three books, so the one-contract cap cannot be
broken by simultaneous fills. pick: price = cheapest way into that direction, spread = widest book, all = original rule.
usage: PERIOD... (STALE=1, LAG=minutes)"""
exec(open('break_mm_clock.py').read().split("if __name__")[0])
def eligible(minute,ms):
    cols=[minute[c].values for c in 'sg qb qa b a h l v'.split()]
    return [q for q in zip(*cols) if q[1]>0 and q[2]<100 and q[2]-q[1]>=ms]
def order_for(quotes,direction,pick):
    """The single order that moves net exposure to the map-one loser by `direction`: (d,px,loser_px,quote)."""
    out=[]
    for q in quotes:
        sg,qb,qa=q[:3]; d=direction*sg; px=qb+1 if d>0 else qa-1
        loser_px=px if sg>0 else 100-px
        rank=-direction*loser_px if pick=='price' else qa-qb
        out.append((rank,d,px,loser_px,q))
    return max(out,key=lambda o:o[0])[1:] if out else None
def filled(order,th):
    d,px,_,(sg,qb,qa,b,a,h,l,v)=order
    if STALE and (px>=a if d>0 else px<=b): return False
    return v>0 and (l<px-th if d>0 else h>px+th)
def run_single(open_min,th,pick,ms=6):
    rows=[]
    for key,x in p.groupby('key',sort=False):
        n=0; cash=0.; tr=0; seen=False
        for el,minute in x.groupby('el'):
            quotes=eligible(minute,ms); seen|=bool(quotes); start=n
            for direction in (1,-1):
                nn=start+direction
                if abs(nn)>1 or (el>=open_min and abs(nn)>=abs(start)): continue
                o=order_for(quotes,direction,pick)
                if o and filled(o,th): n+=direction; tr+=1; cash-=direction*o[2]
        if seen: rows.append((x.date.iloc[0],tr,n,cash+100*x.loser_wins.iloc[0]*n))
    return pd.DataFrame(rows,columns='date trades pos net'.split())
def run_burst(open_min,th,ms=6):
    """Original rule, but every order resting in a minute can fill before any is cancelled."""
    rows=[]
    for key,x in p.groupby('key',sort=False):
        n=0; cash=0.; tr=0; seen=False; peak=0
        for el,minute in x.groupby('el'):
            quotes=eligible(minute,ms); seen|=bool(quotes); start=n
            for q in quotes:
                for direction in (1,-1):
                    nn=start+direction
                    if abs(nn)>max(1,abs(start)-1) or (el>=open_min and abs(nn)>=abs(start)): continue
                    o=order_for([q],direction,'price')
                    if filled(o,th): n+=direction; tr+=1; cash-=direction*o[2]
            peak=max(peak,abs(n))
        if seen: rows.append((x.date.iloc[0],tr,n,cash+100*x.loser_wins.iloc[0]*n,peak))
    return pd.DataFrame(rows,columns='date trades pos net peak'.split())
def line(name,y):
    wk=y.groupby(pd.to_datetime(y.date).dt.strftime('%G-%V')).net.sum()
    print(f'{name:22s} n={len(y)} trades={y.trades.mean():.2f} left={y.pos.abs().mean():.2f} net={y.net.mean():+.2f} ci={ci(y)} weeks={(wk>0).sum()}/{len(wk)} usd={y.net.sum()/100:.2f} worst={y.net.min():.0f}')
if __name__=='__main__':
    print(sys.argv[1:],'lag',LAG,'stale',STALE)
    for th in (0,1):
        line(f'all through={th}',run(6,th))
        y=run_burst(6,th); line(f'burst through={th}',y); print('   peak exposure',y.peak.value_counts().sort_index().to_dict())
        for pick in ('price','spread'): line(f'{pick} through={th}',run_single(6,th,pick))
