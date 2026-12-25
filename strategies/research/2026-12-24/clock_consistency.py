"""Week-by-week clock-rule profit and its dependence on the best matches and days. usage: PERIOD... (STALE=1 for old quotes)"""
exec(open('break_mm_clock.py').read().split("if __name__")[0])
def weekly(y): return y.groupby(pd.to_datetime(y.date).dt.to_period('W-SUN').dt.start_time.dt.strftime('%m-%d')).net.sum()/100
base,strict=run(6,0),run(6,1)
t=pd.DataFrame(dict(matches=base.groupby(pd.to_datetime(base.date).dt.to_period('W-SUN').dt.start_time.dt.strftime('%m-%d')).size(),base=weekly(base),strict=weekly(strict))).round(2)
print(sys.argv[1:],'stale',STALE); print(t.to_string())
for name,y in (('base',base),('strict',strict)):
    s=y.net.sort_values(ascending=False)/100; d=(y.groupby('date').net.sum()/100).sort_values(ascending=False); q=y[y.trades>0]
    print(name,'usd',round(s.sum(),2),'ci/match',ci(y),'weeks up',(weekly(y)>0).sum(),'/',weekly(y).size,'days up',round((d>0).mean(),2),'n days',len(d),'| without best 10 matches',round(s[10:].sum(),2),'without best 5 days',round(d[5:].sum(),2),'| avg win',round(q.net[q.net>0].mean(),1),'avg loss',round(q.net[q.net<0].mean(),1),'worst match',round(q.net.min(),1),'crossed usd',round(y.crossed.sum()/100,2))
