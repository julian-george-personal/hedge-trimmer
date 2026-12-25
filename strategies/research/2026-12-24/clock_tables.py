"""Weekly and size tables for the clock rule (6c, 6 minutes, cap 1). usage: PERIOD..."""
exec(open('break_mm_clock.py').read().split("if __name__")[0])
for cap in (1,3,5):
    y=run(6,0,cap); wk=y.groupby(pd.to_datetime(y.date).dt.strftime('%G-%V')).agg(n=('net','size'),fills=('trades','sum'),usd=('net',lambda v:v.sum()/100))
    c=y.sort_values('date').net.cumsum()/100
    print('cap',cap,'matches',len(y),'fills',y.trades.sum(),'traded',(y.trades>0).sum(),'win share of traded',round((y.net[y.trades>0]>0).mean(),3),'usd',round(y.net.sum()/100,2),'ci',ci(y),'max drawdown',round((c.cummax()-c).max(),2),'worst week',round(wk.usd.min(),2),'weeks up',(wk.usd>0).sum(),'/',len(wk),'fills/wk',round(y.trades.sum()/len(wk),1))
