"""Heterogeneous fictional borrowers; no actual issuer ratings or PD estimates."""
from dataclasses import dataclass,replace
import math
from .core import advance,clamp
from .credit import SECTOR_LINKS,implied_grade,schedule
from .balance_lab import BalanceLab,lab_start as previous_start,strategy

LAB_VERSION='0.6.2-research'
# Eight distinct risk/size profiles in each sector. Aggregate debt, cash, EBITDA,
# fixed assets, floating-rate debt and bank exposure are preserved at opening.
PROFILES=(
    ('A',.24,1.50,1.25,84,.75,.80),
    ('B',.20,1.25,1.12,72,.85,.90),
    ('C',.17,1.12,1.05,60,.95,1.00),
    ('D',.13,1.00,1.00,60,1.00,1.05),
    ('E',.10,.85,.92,48,1.10,1.10),
    ('F',.07,.65,.78,48,1.15,1.12),
    ('G',.06,.40,.65,36,1.25,1.15),
    ('H',.03,.22,.48,36,1.35,1.20))
# Opening debt by legacy sector; denominators fixed to avoid moving goalposts.
SECTOR_DEBT=dict(zip(SECTOR_LINKS,(6.,3.,3.,4.,1.8,1.)))
TOTAL_DEBT=math.fsum(SECTOR_DEBT.values())

def sector(f):return f.name.split(' / borrower-',1)[0]

def weights(column):
    raw=[p[1]*p[column] for p in PROFILES]
    total=math.fsum(raw)
    return [x/total for x in raw]

def shares(target,column):
    # Bounded proportional allocation preserving weighted average, even if a
    # highly floating sector would otherwise imply a borrower share above 1.
    lo,hi=0.,4.
    for _ in range(60):
        scale=(lo+hi)/2
        total=math.fsum(p[1]*min(1,p[column]*scale) for p in PROFILES)
        if total<target:lo=scale
        else:hi=scale
    return [min(1,p[column]*(lo+hi)/2) for p in PROFILES]

def split_firms(firms):
    out=[]
    cash_weights=weights(2); earnings_weights=weights(3)
    for i,f in enumerate(firms):
        floating=shares(f.floating,5); bank=shares(f.bank_share,6)
        for j,(label,w,_,__,months,___,____) in enumerate(PROFILES):
            debt=f.debt*w; cash=f.cash*cash_weights[j]; ebitda=f.ebitda*earnings_weights[j]
            maturity=[.96*debt/months]*months
            maturity[(11+7*i+5*j)%months]+=.04*debt
            grade=implied_grade(debt,cash,ebitda,debt*.14/12,'active')
            out.append(replace(f,name=f'{f.name} / borrower-{label}',debt=debt,cash=cash,ebitda=ebitda,
                fixed_assets=f.fixed_assets*w, floating=floating[j],bank_share=bank[j],
                maturities=tuple(maturity),rating=grade))
    return tuple(out)

@dataclass(frozen=True)
class CorporateLab(BalanceLab):
    def sector(self,f):return sector(f)
    def supplier_pressure(self,f,firms):
        linked=SECTOR_LINKS.get(sector(f),())
        pressure=0.
        for name in linked:
            peers=[x for x in firms if sector(x)==name]
            total=math.fsum(x.debt for x in peers)
            if total>0:
                pressure+=math.fsum(x.debt*(.18 if x.status in ('default','bankrupt') else .08 if x.status=='technical' else 0) for x in peers)/total
        return min(.4,pressure)
    def workout(self,f,maturities,interest,operating_cash,rollover,stress):
        # Voluntary maturity extension of current principal only for a going
        # concern; no forgiveness, no new cash, no extension of overdue interest.
        # Coverage and absence of arrears distinguish viable from insolvent.
        due=maturities[0]
        if f.missed>1e-10 or operating_cash<1.10*interest or stress>.88 or due<=0:
            return maturities,0.
        short=max(0,interest+due-f.cash-operating_cash-due*rollover)
        extended=min(due*.60,short/max(1e-9,1-rollover))
        if extended<=1e-10:return maturities,0.
        result=list(maturities);result[0]-=extended;result[min(18,len(result)-1)]+=extended
        return tuple(result),extended
    def default_impact(self,s,events):
        # Weight shock by defaulted principal relative to fixed opening sector
        # exposures. Counts remain in event log; macro intensity is not a count.
        shares={k:0. for k in SECTOR_DEBT}
        for e in events:
            if e['type']=='default':
                name=e['firm'].split(' / borrower-',1)[0]
                shares[name]+=e['loss']/.55/SECTOR_DEBT[name]
        weighted=6*math.fsum(shares[k]*SECTOR_DEBT[k] for k in shares)/TOTAL_DEBT
        return min(6.,weighted),{k:min(1.,v) for k,v in shares.items()}

def lab_start(seed=20261208,scenario='baseline'):
    s=previous_start(seed,scenario)
    return replace(s,firms=split_firms(s.firms))

def advance_lab(s,cb,fin,scenario='baseline'):
    if len(s.rate_lag)!=18 or len(s.firms)!=48:raise ValueError('corporate research state required')
    n,l=advance(s,cb,fin,lab=CorporateLab(scenario))
    l['version']=LAB_VERSION;l['research_scenario']=scenario
    return n,l
