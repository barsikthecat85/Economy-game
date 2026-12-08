"""Fingerprint entire default-engine transitions for pre/post comparison in CI."""
import json,hashlib
from economy.core import start,advance,encode,npc,CB,Fin
h=hashlib.sha256()
for seed in (1,7,20261208):
    s=start(seed)
    for t in range(49):
        cb=npc(s,'cb') if seed!=7 else CB(max(1,14-t*.25),.4 if t%5==0 else 0)
        fin=npc(s,'fin') if seed!=1 else Fin(spending_adjustment=.1 if t%2 else -.1,vat_delta=.25 if t%12==0 else 0)
        s,l=advance(s,cb,fin)
        h.update(encode(s).encode());h.update(json.dumps(l,sort_keys=True,ensure_ascii=False,allow_nan=False).encode())
print(h.hexdigest())
