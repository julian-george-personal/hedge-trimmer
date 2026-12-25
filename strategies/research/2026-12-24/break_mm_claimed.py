"""Fixed 10-minute rule split by whether the live map-one fade would already have reserved the match."""
exec(open('break_mm_fixed_line.py').read().split("for th in")[0])
f=pd.read_parquet('postmap.parquet'); f=set(f[(f.n==1)&(f.map_won==0)&(f.side=='no')&(f.spread>=4)&(f.delay==30)].event.str.replace('KXCS2GAME-',''))
keep=p
for name,m in (('free',~keep.key.isin(f)),('claimed',keep.key.isin(f))):
    p=keep[m]
    for th in (0,1): y=run(6,th); print(sys.argv[1:],name,'through',th,'stale',STALE,len(y),round(y.net.mean(),2),ci(y),round(y.net.sum()/100,2),flush=True)
