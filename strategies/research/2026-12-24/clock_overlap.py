"""How the clock rule's profit relates to the map-one fade's bias: split by leftover direction and by round trips."""
exec(open('break_mm_clock.py').read().split("if __name__")[0])
y=run(6,0); y=y[y.trades>0]
y['end']=np.select([y.pos==0,y.pos>0],['flat, round trip','left long loser'],'left short loser')
print(sys.argv[1:]); print(y.groupby('end').net.agg(['size','mean','sum']).round(2))
