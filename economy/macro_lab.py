"""GAME-09 opt-in research model. Never imported by the production web server.
Reuses existing credit, fiscal, institutional and market accounting. Not a forecast.
"""
from dataclasses import dataclass, replace
import math, statistics
from .core import start,advance,CB,Fin,clamp,npc
from .macro_history import history
from .fiscal import plan,game_month

LAB_VERSION='0.6.0-research'
TARGET=4.
NEUTRAL_REAL=4. # CBR long-term range 3.5–4.5, midpoint, not a short-run estimate.
SCENARIOS=('baseline','oil_crash','trade_crisis','credit_crisis')
STRATEGIES=('legacy_npc','balanced','easing','tightening','fiscal_stimulus','fiscal_consolidation')

def pressure(lag,expectations):
    if len(lag)!=18: raise ValueError('research requires 18 rate observations')
    # Demand: months 3–12; inflation: months 9–18. Current expectation proxy.
    return (statistics.mean(lag[-12:-2])-expectations-NEUTRAL_REAL,
            statistics.mean(lag[-18:-8])-expectations-NEUTRAL_REAL)

def fiscal_impulse(s,fin,approved):
    # Relative to annual plan GDP; discretionary spending only, no double count of
    # debt refinancing, reserve withdrawals or bank recap as demand.
    if not approved:return 0.
    p=plan(game_month(s.turn)[0])
    monthly=sum((max(-p['economy']/12,fin.spending_adjustment),
                 max(-p['defense']/12,fin.defense_delta),
                 max(-max(0,p['social']-p['sfr_federal'])/12,fin.social_delta),
                 max(-max(0,p['region_revenue']-p['region_own'])/12,fin.region_transfer)))
    return 1200*monthly/p.get('gdp',235.067) # 2026 statutory GDP, 426-FZ

def inflation_step(cpi,expectations,price_gap,growth,fx_change,vat_shock,technology_delta):
    # Structural assumptions, NOT estimates from the failed holdout model.
    return clamp(cpi+.06*(TARGET-cpi)+.025*(expectations-TARGET)-.04*price_gap
                 +.035*(growth-2.2)+5*fx_change+.45*vat_shock+.6*technology_delta,-5,60)

@dataclass(frozen=True)
class Lab:
    scenario:str='baseline'
    def __post_init__(self):
        if self.scenario not in SCENARIOS: raise ValueError('unknown scenario')
    def external(self,s,result):
        e,war,sanctions,oil,events=result
        # Same seed and same turn trigger, independent of decisions.
        if s.turn==3 and self.scenario=='oil_crash':
            oil=max(25,oil*.65); events=[*events,{'type':'lab_oil_crash','fictional':True}]
        if s.turn==3 and self.scenario=='trade_crisis':
            e=replace(e,finance=clamp(e.finance+.22,0,1),technology=clamp(e.technology+.18,0,1),
                      payment_friction=clamp(e.payment_friction+.20,.05,.95),
                      export_capacity=max(.45,e.export_capacity*.75),world_demand=max(.60,e.world_demand*.88))
            sanctions=(e.energy+e.finance+e.technology)/3
            events=[*events,{'type':'lab_trade_crisis','fictional':True}]
        return e,war,sanctions,oil,events
    def macro(self,s,rate,fin,approved,policy,external,war,sanctions,trade_open,fx_noise):
        wd=war-s.war
        demand_gap,price_gap=pressure(s.rate_lag,s.expectations)
        impulse=fiscal_impulse(s,fin,approved)
        tax_drag=.035*(policy.vat-22)+.025*(policy.cit-25)+.04*policy.pit_shift
        stress=clamp(.85*s.stress+.15*(.5*war+.5*sanctions)+.012*max(0,demand_gap),0,1)
        fx=clamp(-.004*(rate-s.rate)-.004*(trade_open['cash_balance']-4.5)
                 +.10*(sanctions-s.sanctions)+.06*wd+fx_noise,-.25,.25)
        growth=clamp(.88*s.gdp_growth+.12*(2.2-.30*demand_gap-1.6*stress+.65*impulse-tax_drag
                    +.025*(trade_open['goods_balance']-11.5)-.45*(external.technology-.65)
                    -.8*(1-external.export_capacity)-.15*sum(r.arrears for r in s.regions)-.2*s.sfr_arrears)
                    -.4*max(0,wd),-15,12)
        exp=clamp(.91*s.expectations+.06*s.inflation+.03*TARGET+.6*wd,1,40)
        cpi=inflation_step(s.inflation,exp,price_gap,s.gdp_growth,fx,policy.vat-s.tax_policy.vat,external.technology-s.external.technology)
        return stress,s.usd*math.exp(fx),growth,exp,cpi,{'origin':'ASSUMED_STRUCTURAL','demand_gap_pp':demand_gap,'price_gap_pp':price_gap,'fiscal_impulse_pct_gdp_annualized':impulse,'fx_log_change':fx}
    def free_liquidity(self,s,defaults,stress):
        # Mean reversion to a synthetic 2 trn buffer, not perpetual 8% monthly decay.
        return max(0,.92*s.bank_liquidity+.08*2-.3*defaults-.3*max(0,stress-s.stress))

def lab_start(seed=20261208,scenario='baseline'):
    Lab(scenario)
    s=start(seed)
    # June 2025–November 2026: November rate unchanged at 14 after October 23.
    lag=tuple(r for _,r,_ in history()[-17:])+(14.,)
    s=replace(s,rate_lag=lag,inflation=history()[-1][2])
    if scenario=='credit_crisis':
        banks=tuple(replace(b,equity=b.equity*.50) for b in s.banks)
        s=replace(s,banks=banks,bank_capital=math.fsum(b.equity for b in banks),bank_liquidity=.4,stress=.72)
    return s

def advance_lab(s,cb,fin,scenario='baseline'):
    if len(s.rate_lag)!=18: raise ValueError('use lab_start; legacy campaigns cannot be migrated implicitly')
    n,l=advance(s,cb,fin,lab=Lab(scenario))
    l['version']=LAB_VERSION
    l['research_scenario']=scenario
    return n,l

def strategy(s,name):
    if name not in STRATEGIES: raise ValueError('unknown strategy')
    if name=='legacy_npc':return npc(s,'cb'),npc(s,'fin')
    target=clamp(8+1.25*(s.inflation-TARGET)+.35*(s.gdp_growth-2.2),1,35)
    rate=clamp(s.rate+clamp(target-s.rate,-.75,.75),1,35)
    if name=='easing':rate=max(1,s.rate-1.5)
    if name=='tightening':rate=min(35,s.rate+1.5)
    cb=CB(rate,.4 if s.bank_liquidity<1 else 0)
    fin=npc(s,'fin')
    if name=='fiscal_stimulus':fin=replace(fin,spending_adjustment=.3,social_delta=.05)
    if name=='fiscal_consolidation':fin=replace(fin,spending_adjustment=-.3,vat_delta=.5 if s.turn%12==0 else 0)
    return cb,fin
