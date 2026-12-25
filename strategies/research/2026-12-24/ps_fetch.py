import sys,json,time
sys.path.insert(0,'.')  # repository root
from ingestion.clients.pandascore import PandaScoreClient
c=PandaScoreClient.from_credentials_dir()
for game in ['valorant','dota2','lol']:
    out=[];page=1
    while True:
        b=c.get(f'/{game}/matches/past',params={'range[begin_at]':'2026-06-10T00:00:00Z,2026-12-25T00:00:00Z','sort':'begin_at','per_page':100,'page':page})
        out+=b
        if len(b)<100:break
        page+=1
    json.dump(out,open(f'/tmp/ht46/esports/ps_{game}.json','w'))
    print(game,len(out),flush=True)
