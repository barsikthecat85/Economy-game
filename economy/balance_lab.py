"""GAME-09.2 candidate. All tuning assumptions explicit; never a production route."""
from dataclasses import dataclass,replace
import math
from .core import advance,CB,Fin,clamp,npc
from .credit import recap_need
from .macro_lab import Lab,lab_start as previous_start,strategy as previous_strategy
from .reference09_2 import anchors

LAB_VERSION='0.6.1-research'

def staggered_schedule(debt,index,months=60):
    # Stagger small balloons; principal conserved, no synchronized sector-wide cliff.
    out=[.95*debt/months]*months
    out[8+index*7]+=.05*debt
    return tuple(out)

@dataclass(frozen=True)
class BalanceLab(Lab):
    def rollover(self,f,stress,rate,cover,prudential,pressure,finance,supply,old):
        # Bank/non-bank channels; banks can ration without shutting the bond market.
        # Damping the old stress and interest sensitivity, not guaranteeing refinancing.
        friction=.14*stress+.08*max(0,1.3-cover)+.012*max(0,rate-12)+.06*prudential+.15*pressure+.06*max(0,finance-.65)
        # Keep some same-stream idiosyncratic variability from the old value.
        # old includes both risk and noise; use bounded residual proxy, not a second draw.
        residual=clamp(old-.60,-.04,.04)
        base=clamp(.97-friction+residual,0,1)
        bank_channel=.72+.28*supply
        return clamp(base*((1-f.bank_share)+f.bank_share*bank_channel),0,1)
    def firm_status(self,f,missed,cover):
        if missed<1e-10:return 'active'
        # Technical distress recorded each turn; no debt or interest forgiveness.
        # Persistent nonpayment or severe insolvency triggers loss recognition.
        severe=missed>.12*max(f.debt,.001) and cover<.7
        return 'default' if (f.distress_months>=2 or (f.distress_months>=1 and severe)) else 'technical'
    def bank_income(self,s,rate,growth,stress):
        # 2025 retained profit 1.8 trn / 12; 120 trn model RWA is a proxy scale.
        # During crisis suspend distributions and retain more, but earnings can turn
        # negative; defaults and repo expense still deducted by existing core.
        a=anchors()
        baseline=a['bank_retained_profit_2025_trn']/12
        if s.systemic_crisis or s.bank_capital/s.bank_rwa<.09:
            baseline=a['bank_profit_2026_9m_trn']/9*.80
        return (baseline-.004*max(0,rate-14)-.018*max(0,-growth)-.09*max(0,stress-.65))*s.bank_rwa/120
    def accountability(self,s,n,board,events):
        # A fictional confidence cost, not statutory dismissal grounds. Grace
        # for inherited inflation and lags; symmetric persistent price instability.
        excess=max(0,n.inflation-6)
        real_gap=n.rate-n.expectations-4
        penalty=0.
        if s.turn>=9:
            penalty=min(3.,.18*excess+.30*excess*clamp(-real_gap/4,0,1)+.20*max(0,1-n.inflation))
            if penalty>.1:events.append({'type':'lab_price_stability_review','fictional':True,'confidence_cost':penalty})
        reward=.25 if abs(n.inflation-4)<=1.5 and n.gdp_growth>=0 else 0
        return replace(s,political_cb=clamp(s.political_cb-penalty+reward,0,100))
    def macro(self,s,rate,fin,approved,policy,external,war,sanctions,trade_open,fx_noise):
        stress,usd,growth,exp,cpi,report=super().macro(s,rate,fin,approved,policy,external,war,sanctions,trade_open,fx_noise)
        # Longer-run relative-price adjustment, modest and bounded. Avoid
        # treating nominal FX appreciation as automatic permanent fiscal benefit.
        drift=clamp((s.inflation-2.)/1200,-.01,.02) # foreign inflation proxy 2%
        usd*=math.exp(drift)
        cpi=clamp(cpi+5*drift,-5,60)
        report.update(fx_log_change=math.log(usd/s.usd),fx_relative_price_drift=drift)
        return stress,usd,growth,exp,cpi,report

def lab_start(seed=20261208,scenario='baseline'):
    s=previous_start(seed,scenario)
    firms=tuple(replace(f,maturities=staggered_schedule(f.debt,i)) for i,f in enumerate(s.firms))
    # Keep identical opening credit-crisis severity and capital for paired runs.
    return replace(s,firms=firms)

def advance_lab(s,cb,fin,scenario='baseline'):
    if len(s.rate_lag)!=18:raise ValueError('research state required')
    n,l=advance(s,cb,fin,lab=BalanceLab(scenario))
    l['version']=LAB_VERSION;l['research_scenario']=scenario
    return n,l

def strategy(s,name):
    cb,fin=previous_strategy(s,name)
    # Explicit crisis-response strategy; only balanced gets enhanced rescue.
    # Approval and available fiscal funding remain prerequisites.
    if name=='balanced' and (s.systemic_crisis or s.bank_capital/s.bank_rwa<.09):
        cb=replace(cb,liquidity=min(2.,max(0.,1.5-s.bank_liquidity)),prudential=-.35)
        need=max(recap_need(s.banks),max(0,.09*s.bank_rwa-s.bank_capital))
        fin=replace(fin,spending_adjustment=-.20,fund_draw=min(.5,s.fund),recap_budget=min(1.,need),long_share=.35)
    return cb,fin
