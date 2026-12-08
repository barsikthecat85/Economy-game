"""Fictional aggregate strategic and external-trade scenario. USD bn/month."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import json, math

def clip(x,a,b): return min(b,max(a,x))
@lru_cache(maxsize=1)
def _baseline():
    return json.loads((Path(__file__).resolve().parents[1]/'data/external_baseline.json').read_text(encoding='utf-8'))

@dataclass(frozen=True)
class External:
    phase:str='active'
    progress:float=0.
    phase_months:int=0
    energy:float=.65
    finance:float=.65
    technology:float=.65
    payment_friction:float=.55
    export_capacity:float=1.
    world_demand:float=1.
    strategic_position:float=0.

def external_step(e,war,oil,rng):
    # Exogenous path independent of players' economic decisions.
    events=[]; phase=e.phase; progress=e.progress; strategic=e.strategic_position
    energy,finance,tech=e.energy,e.finance,e.technology
    capacity=e.export_capacity; demand=e.world_demand; before=phase
    if phase in ('active','talks'):
        outcome=rng.choices(('advance','setback','unchanged'),(.14,.15,.71))[0]
        if outcome!='unchanged':
            strategic=clip(strategic+(.08 if outcome=='advance' else -.08),-1,1)
            war=clip(war+(.025 if outcome=='advance' else .065),0,1)
            events.append({'type':'strategic_development','outcome':outcome,'fictional':True})
        if phase=='active' and rng.random()<.09:
            phase='talks'; progress=.15
        elif phase=='talks':
            progress=clip(progress+rng.uniform(-.22,.28),0,1)
            if progress>=.72 and rng.random()<.40:
                phase='ceasefire'; progress=.75
            elif progress<=.08 and rng.random()<.40:
                phase='active'; progress=0.
        if rng.random()<.06+.06*war:
            capacity=clip(capacity-rng.uniform(.025,.075),.45,1.15)
            events.append({'type':'infrastructure_disruption','fictional':True})
    elif phase=='ceasefire':
        progress=clip(progress+rng.uniform(-.08,.14),0,1)
        if rng.random()<.035:
            phase='active'; progress=0.
        elif progress>=.90 and e.phase_months>=2 and rng.random()<.25:
            phase='settlement'
    elif phase=='settlement' and rng.random()<.008:
        phase='talks'; progress=.4
    if phase!=before: events.append({'type':'diplomacy','from':before,'to':phase,'fictional':True})
    target={'active':.76,'talks':.58,'ceasefire':.24,'settlement':.08}[phase]
    war=clip(.86*war+.14*target,0,1)
    if rng.random()<.045+.08*war:
        channel=rng.randrange(3); delta=rng.uniform(.025,.09)
        vals=[energy,finance,tech]; vals[channel]=clip(vals[channel]+delta,0,1)
        energy,finance,tech=vals
        events.append({'type':'sanctions_tightened','channel':('energy','finance','technology')[channel],'fictional':True})
    elif phase=='settlement' and e.phase_months>=3 and rng.random()<.16:
        energy,finance,tech=(clip(x-.045,0,1) for x in (energy,finance,tech))
        events.append({'type':'sanctions_relief','fictional':True})
    shock=rng.choices(('normal','global_slowdown','commodity_disruption','payment_disruption'),(.92,.03,.025,.025))[0]
    payment=e.payment_friction
    if shock=='global_slowdown': demand*=.94
    if shock=='commodity_disruption': oil*=1.13
    if shock=='payment_disruption': payment+=.12
    if shock!='normal': events.append({'type':shock,'fictional':True})
    demand=clip(.94*demand+.06+rng.gauss(0,.012),.60,1.35)
    capacity=clip(capacity+(.012 if phase in ('ceasefire','settlement') else .004),.45,1.15)
    payment=clip(.88*payment+.12*(.2+.54*finance),.05,.95)
    oil=clip(oil*math.exp(rng.gauss(0,.045)+.015*(demand-1)),25,150)
    n=External(phase,progress,e.phase_months+1 if phase==before else 0,energy,finance,tech,payment,capacity,demand,strategic)
    return n,war,(energy+finance+tech)/3,oil,events

def trade(e,oil,usd,growth,receivables):
    b=_baseline()['observations']; a=_baseline()['assumptions']
    volume=e.export_capacity*clip(1-.50*(e.energy-.65),.45,1.35)
    exports=b['goods_exports']/9*volume*e.world_demand*(a['commodity_share']*clip(oil/60,.35,2.5)+1-a['commodity_share'])
    imports=b['goods_imports']/9*clip(1+.025*growth,.5,1.5)*clip((usd/83.2502)**(-.25),.5,1.6)*clip(1-.35*(e.technology-.65),.5,1.4)
    services=b['services_balance']/9*clip(1+.20*(e.payment_friction-.55),.5,1.5)
    income=b['income_balance']/9
    deferred=exports*.12*e.payment_friction
    recovered=min(receivables,receivables*.18*(1-e.payment_friction))
    cash_exports=exports-deferred+recovered
    outstanding=receivables+deferred-recovered
    balance=exports-imports
    partners={k:{'exports':exports*v,'imports':imports*v} for k,v in a['partners'].items()}
    return {'origin':'SIMULATED','units':'USD bn/month','exports':exports,'imports':imports,'goods_balance':balance,'services_balance':services,'income_balance':income,'current_account_proxy':balance+services+income,'cash_exports':cash_exports,'deferred_exports':deferred,'receivables_recovered':recovered,'receivables':outstanding,'cash_balance':cash_exports-imports+services+income,'export_volume_factor':volume,'partners_assumed':partners}
