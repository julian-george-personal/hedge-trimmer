"""Clock rule against the live map-one fade over the same weeks, one contract each, both quoted 90s after map one."""
import os; exec(open('break_mm_clock.py').read().split("if __name__")[0])
def weeks(y): return y.groupby(pd.to_datetime(y.date).dt.strftime('%G-%V')).net.sum()/100
def row(name,y,wins,fills,index):
    w=weeks(y).reindex(index,fill_value=0); c=w.cumsum()
    print(name,'wins/traded',f'{wins}/{fills}',f'{100*wins/fills:.0f}%','weeks up',(w>0).sum(),'/',len(w),'traded per week',round(fills/len(w),1),'usd',round(w.sum(),2),'worst',round(w.min(),2),'weekly drawdown',round((c.cummax().clip(lower=0)-c).max(),2)); return w
y=run(6,0); index=weeks(y).index; t=y[y.trades>0]; a=row('clock',y,(t.net>0).sum(),len(t),index)
d=pd.read_parquet('postmap.parquet'); d=d[(d.n==1)&(d.map_won==0)&(d.side=='no')&(d.spread>=4)&(d.date>=y.date.min())&(d.date<=y.date.max())]
for delay in (30,90):
    f=d[d.delay==delay]; z=f[f.fill.astype(bool)]; b=row(f'fade {delay}s',f,(z.net>0).sum(),len(z),index); print(' weekly correlation',round(a.corr(b),2))
print(index.min(),index.max(),y.date.min(),y.date.max())
