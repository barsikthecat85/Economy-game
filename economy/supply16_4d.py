"""Fictional, aggregate infrastructure supply disruptions.

No locations, targets, attack mechanics, or real-world likelihood estimates.
Independent, seeded economic disturbances and a simple inventory buffer.
All quantities are normalized synthetic assumptions, not physical fuel data.
"""
from dataclasses import dataclass,field
from datetime import timedelta
from math import fsum,isfinite
from .calendar_lab import rng
from .core import clamp

KINDS=('global_supply','fuel','digital','power','logistics')
LABELS={'global_supply':'Нарушение мировых поставок сырья','fuel':'Перебои поставок топлива',
        'digital':'Недоступность цифровых сервисов','power':'Перебои энергоснабжения',
        'logistics':'Нарушение логистических услуг'}
HELP={
'fuel_shortage_pct':'Неудовлетворённый спрос на топливо, % условного обычного спроса. После использования условного запаса. Не статистика реального рынка.',
'fuel_inventory_days':'Условный запас топлива в днях нормального спроса. Не фактические резервы.',
'fuel_cost_pressure':'Условная надбавка к внутренней стоимости топлива, %. Включает частичный перенос мировой нефтяной надбавки; внутренний дефицит может повышать цену независимо от мировой нефти.',
'global_oil_pressure':'Временная модельная надбавка к мировой цене нефти, логарифмические п.п. При восстановлении поставок снижается.',
'digital_gap_pct':'Условный дефицит доступности цифровых услуг, %. Отражает потерю деловой активности, а не физический ущерб.',
'power_gap_pct':'Условное сокращение доступности энергии, %.',
'logistics_gap_pct':'Условное сокращение доступности логистических услуг, %.',
'supply_growth_contribution':'Прямой модельный вклад текущих ограничений предложения в изменение годового темпа роста, п.п. Косвенные эффекты проходят через прежнее ядро.',
'supply_cpi_contribution':'Прямой модельный вклад изменения издержек предложения в инфляцию, п.п. Не включает косвенные эффекты курса и денежной политики.',
}

@dataclass(frozen=True)
class SupplyParameters:
    enabled:bool=True
    # Fictional scenario pacing, not a probability forecast for actual attacks.
    event_probability:float=.002
    buffer_max:float=1.5
    release_limit:float=.08
    refill_rate:float=.03
    def __post_init__(self):
        if type(self.enabled) is not bool:raise ValueError('enabled')
        for x in (self.event_probability,self.buffer_max,self.release_limit,self.refill_rate):
            if isinstance(x,bool) or not isinstance(x,(int,float)) or not isfinite(x) or x<0:raise ValueError('supply parameter')
        if self.event_probability>1 or self.buffer_max>30 or self.release_limit>1 or self.refill_rate>1:raise ValueError('supply parameter bounds')

@dataclass
class Disruption:
    kind:str
    severity:float
    start:object
    duration:int
    def __post_init__(self):
        if self.kind not in KINDS or not 0<=self.severity<=1 or type(self.duration) is not int or self.duration<1:raise ValueError('disruption')
    def level(self,d):
        age=(d-self.start).days
        return self.severity*max(0.,1-age/self.duration) if age>=0 else 0.

@dataclass
class Supply:
    params:SupplyParameters=field(default_factory=SupplyParameters)
    active:list=field(default_factory=list)
    fuel_inventory:float=1.5
    count:int=0
    days:int=0
    totals:dict=field(default_factory=dict)
    previous_oil_premium:float=0.
    previous_cost:float=0.
    def __post_init__(self):
        self.fuel_inventory=min(self.fuel_inventory,self.params.buffer_max)
    def daily(self,seed,d,severe=False):
        if not self.params.enabled:return []
        messages=[]
        self.active=[e for e in self.active if e.level(d)>0]
        r=rng(seed,d,'aggregate-supply-shock-v1')
        # Severe geopolitical state changes fictional event frequency, not
        # any estimate of real infrastructure vulnerability.
        if r.random()<min(1,self.params.event_probability*(2 if severe else 1)):
            kind=r.choice(KINDS)
            if not any(e.kind==kind for e in self.active):
                self.active.append(Disruption(kind,r.uniform(.05,.20),d,r.randint(14,60)))
                self.count+=1
                messages.append(kind)
        levels={k:min(.5,fsum(e.level(d) for e in self.active if e.kind==k)) for k in KINDS}
        raw=clamp(levels['fuel']+.25*levels['logistics']+.15*levels['power'],0,.5)
        # Stock-flow accounting in units of normal daily fuel demand.
        release=min(raw,self.fuel_inventory,self.params.release_limit)
        refill=min(self.params.refill_rate,self.params.buffer_max-self.fuel_inventory) if raw==0 else 0.
        opening=self.fuel_inventory
        self.fuel_inventory=opening-release+refill
        assert -1e-10<=self.fuel_inventory<=self.params.buffer_max+1e-10
        shortage=max(0.,raw-release)
        assert abs(self.fuel_inventory+release-refill-opening)<1e-10
        assert abs(shortage+release-raw)<1e-10
        # Global supply shock is distinct from domestic fuel supply. Domestic
        # scarcity can persist even with unchanged world oil prices.
        row={'fuel_shortage_pct':100*shortage,'fuel_cost_pressure':100*(.4*raw+.8*shortage+.075*levels['global_supply']),
             'global_oil_pressure':100*.5*levels['global_supply'],
             'digital_gap_pct':100*levels['digital'],'power_gap_pct':100*levels['power'],
             'logistics_gap_pct':100*levels['logistics']}
        for k,v in row.items():self.totals[k]=self.totals.get(k,0.)+v
        self.days+=1
        return messages
    def month(self):
        keys=('fuel_shortage_pct','fuel_cost_pressure','global_oil_pressure','digital_gap_pct','power_gap_pct','logistics_gap_pct')
        return {k:self.totals.get(k,0.)/max(1,self.days) for k in keys}|{'fuel_inventory_days':self.fuel_inventory}
    def close(self,row):
        self.previous_oil_premium=row['global_oil_pressure']/100
        self.previous_cost=row['fuel_cost_pressure']
        self.days=0;self.totals.clear()
