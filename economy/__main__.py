import argparse,json
from .core import start,advance,npc,encode,CB,Fin
p=argparse.ArgumentParser(description='Economy Lab GAME-01 model demo')
p.add_argument('--seed',type=int,default=20261208); p.add_argument('--months',type=int,default=12); p.add_argument('--rate',type=float)
a=p.parse_args(); s=start(a.seed)
if not 1<=a.months<=49: p.error('months must be 1..49')
for i in range(a.months):
    s,l=advance(s,CB(a.rate) if a.rate is not None else npc(s,'cb'),npc(s,'fin'))
    print(json.dumps({'turn':s.turn,'rate':round(s.rate,2),'inflation':round(s.inflation,2),'gdp_growth':round(s.gdp_growth,2),'usd':round(s.usd,2),'deficit':round(l['deficit'],3),'defaults':[e for e in l['events'] if e['type'] in ('default','technical_default','bankruptcy')]},ensure_ascii=False))
