"""Separate local structural candidate with aggregate supply-side disturbances."""
from dataclasses import dataclass,field,replace
from math import exp
from .core import CB,Fin,advance,npc,clamp
from .calendar_lab import DAY
from .game13 import AgentSession
from .structural_session16 import StructuralSession,StructuralLab,Assumptions
from .supply16_4d import Supply,SupplyParameters,LABELS,HELP

VERSION='0.13.0-supply-experimental'

@dataclass(frozen=True)
class SupplyLab(StructuralLab):
    fuel_shortage:float=0.
    fuel_cost:float=0.
    previous_fuel_cost:float=0.
    oil_premium:float=0.
    previous_oil_premium:float=0.
    digital_gap:float=0.
    power_gap:float=0.
    logistics_gap:float=0.

    def external(self,s,result):
        e,war,sanctions,oil,events=super().external(s,result)
        # Apply the change in a temporary premium, not the same percentage
        # increase every month. Existing stochastic commodity path retained.
        oil=clamp(oil*exp(self.oil_premium-self.previous_oil_premium),25,150)
        return e,war,sanctions,oil,events

    def macro(self,*args,**kwargs):
        stress,usd,growth,expectations,cpi,report=super().macro(*args,**kwargs)
        # Explicit illustrative reduced-form coefficients; not measured
        # elasticities. Availability gap lowers output; change in fuel costs
        # passes into inflation. Digital service loss does not mechanically
        # raise oil prices or inject money.
        output=-.12*self.fuel_shortage-.06*self.digital_gap-.09*self.power_gap-.06*self.logistics_gap
        prices=.10*(self.fuel_cost-self.previous_fuel_cost)+.02*self.logistics_gap+.02*self.power_gap
        new_growth=clamp(growth+output,-15,12);new_cpi=clamp(cpi+prices,-5,60)
        new_stress=clamp(stress+.002*self.digital_gap+.001*self.logistics_gap,0,1)
        new_expectations=clamp(expectations+.10*(new_cpi-cpi),1,40)
        report.update(supply_growth_contribution=new_growth-growth,supply_cpi_contribution=new_cpi-cpi,
                      supply_stress_contribution=new_stress-stress)
        return new_stress,usd,new_growth,new_expectations,new_cpi,report

@dataclass
class SupplySession(StructuralSession):
    supply:Supply=field(default_factory=Supply)
    supply_interrupt:object=None

    @classmethod
    def create(cls,seed=20261208,scenario='baseline',assumptions=None,supply_parameters=None):
        x=super().create(seed,scenario,assumptions)
        if supply_parameters is not None:
            if type(supply_parameters) is not SupplyParameters:raise ValueError('supply parameters')
            x.supply=Supply(supply_parameters)
        if x.supply.params.enabled and not x.assumptions.enabled:raise ValueError('supply requires structural candidate')
        return x

    def _process_day(self,d):
        super()._process_day(d)
        messages=self.supply.daily(self.state.seed,d,self.escalation.active(d))
        if messages:self.supply_interrupt=d
        for kind in messages:
            self._publish('supply_notice',d.isoformat()+':'+kind,d+DAY,
                {'title':LABELS[kind],'body':'Вымышленное сообщение о перебоях. Масштаб, продолжительность и экономические последствия пока неизвестны.'})

    def _interrupt_day(self,d):
        return super()._interrupt_day(d) or self.supply_interrupt==d

    def _make_lab(self):
        if not self.supply.params.enabled:return super()._make_lab()
        row=self.supply.month();base=AgentSession._make_lab(self)
        lab=SupplyLab(**vars(base),capital_impulse=self.capital_impulse,
            fuel_shortage=row['fuel_shortage_pct'],fuel_cost=row['fuel_cost_pressure'],
            previous_fuel_cost=self.supply.previous_cost,
            oil_premium=row['global_oil_pressure']/100,previous_oil_premium=self.supply.previous_oil_premium,
            digital_gap=row['digital_gap_pct'],power_gap=row['power_gap_pct'],logistics_gap=row['logistics_gap_pct'])
        # Same conditional retrospective comparison as GAME-16.4C; the
        # supply shocks and completed transactions are shared by all cases.
        s=self.state;cb=self._monthly_cb(s)
        fin=npc(s,'fin') if s.institutions.fin_departed else self.fin_proposal
        alt=replace(lab,announced_rate=s.rate,board_record=None)
        a,la=advance(s,CB(s.rate,cb.liquidity,cb.prudential),fin,lab=alt)
        b,lb=advance(s,cb,Fin(long_share=fin.long_share),lab=lab)
        self.comparison={'hold_rate':self._metrics(a,la),'neutral_fiscal':self._metrics(b,lb)}
        return lab

    def _close_month(self):
        super()._close_month()
        if not self.supply.params.enabled:return
        n,l=self.closed_months[-1];row=self.supply.month()
        assert self.supply.days==l['calendar']['days_covered']
        row.update({k:l['research_macro'][k] for k in ('supply_growth_contribution','supply_cpi_contribution')})
        l['version']=VERSION;l['supply']=row
        period=l['calendar']['period']
        due=next(r['due'] for r in self.publications if r['kind']=='cpi_yoy' and r['period']==period)
        self._publish('supply_report',period,due,row.copy())
        self.supply.close(row)

    def view(self):
        v=super().view()
        if not self.supply.params.enabled:return v
        v['version']=VERSION
        reports=[p for p in v['publications'] if p['kind']=='supply_report']
        v['supply_report']=reports[-1] if reports else None
        v['supply_notices']=[p for p in v['publications'] if p['kind']=='supply_notice'][-8:]
        v['context_help']['metrics'].update({k:{'help':text,'info_icon':'info'} for k,text in HELP.items()})
        return v
