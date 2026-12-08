"""Fictional authored events, private outcomes and date-keyed deterministic resolution."""
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
import json
from .calendar_lab import rng

COUNTS={'banking':25,'companies':25,'trade':20,'politics':20,'geopolitics':40,'households':15,'budget':15,'technology':15,'nature':10,'legal':10,'information':15,'infrastructure':10}
CHANNELS=('bank','credit','household','equity','industry','fx','policy','geo','yield','none')

@dataclass(frozen=True)
class Template:
    id:str
    category:str
    title:str
    body:str
    channel:str
    bias:int
    origin:str
    cooldown_days:int

@lru_cache(maxsize=1)
def catalog():
    data=json.loads((Path(__file__).resolve().parents[1]/'data/events11.json').read_text())
    rows=tuple(Template(**x) for x in data['templates'])
    if Counter(t.category for t in rows)!=COUNTS or len({t.id for t in rows})!=220 or len({t.body for t in rows})!=220 or len({t.title for t in rows})!=220:
        raise ValueError('catalog coverage or duplicates')
    if any(t.channel not in CHANNELS or t.bias not in (-1,0,1) or t.origin!='FICTIONAL' or t.cooldown_days<14 or not t.title or not t.body for t in rows):raise ValueError('invalid template')
    return rows

def select(seed,d,last_seen):
    # No player input, no call-count randomness, no mutation during preview.
    rows=[t for t in catalog() if t.id not in last_seen or (d-last_seen[t.id]).days>=t.cooldown_days]
    r=rng(seed,d,'events11:selection')
    t=rows[r.randrange(len(rows))]
    p=rng(seed,d,'events11:'+t.id)
    actual=0 if t.channel=='none' else p.choice((0,0,t.bias,t.bias,2*t.bias,-t.bias)) if t.bias else p.choice((0,0,-1,1))
    # News is partial evidence; expectations can be stronger than the outcome.
    expected=0. if t.channel=='none' else t.bias*.65+p.choice((-.35,0.,.35))
    return {'id':d.isoformat()+':'+t.id,'template':t.id,'date':d,'title':t.title,'body':t.body,
            'category':t.category,'channel':t.channel,'magnitude':actual,'expected':expected,
            'due':d+timedelta(days=p.randint(3,14)),'bias':t.bias}

def followup(event):
    # Linked resolution report: reveals only a qualitative outcome, not the
    # actual numerical impact, market surprise, or future effect.
    actual=event['magnitude']
    direction='Обстановка уточнена, существенных изменений пока не подтверждено.' if actual==0 else (
       'Поступили дополнительные сведения о нормализации ситуации.' if actual>0 else 'Дополнительные сведения указывают на сохраняющиеся затруднения.')
    return {'id':event['id']+':update','parent_id':event['id'],'date':event['due'].isoformat(),
            'title':'Уточнение: '+event['title'],'body':direction}
