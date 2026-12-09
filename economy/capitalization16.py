"""Research-only accounting bridge for the 66% capitalization/GDP goal.

No pricing changes or calibrated claims. Sector quantity is net outstanding
synthetic shares (issuance less delistings), not investor flows. GDP is the
existing annualized proxy, not realized trailing-four-quarter national GDP.
"""
from math import fsum,isfinite,isclose
from dataclasses import dataclass
from .market_engine import SECTORS

@dataclass(frozen=True)
class Snapshot:
    prices:tuple
    quantities:tuple
    gdp:float
    def __post_init__(self):
        if len(self.prices)!=len(SECTORS) or len(self.quantities)!=len(SECTORS):
            raise ValueError('invalid sector universe')
        if not isfinite(self.gdp) or self.gdp<=0:raise ValueError('invalid GDP')
        if any(not isfinite(x) or x<=0 for x in self.prices):raise ValueError('invalid prices')
        if any(not isfinite(x) or x<0 for x in self.quantities):raise ValueError('invalid quantities')
    @property
    def cap(self):return fsum(p*q for p,q in zip(self.prices,self.quantities))
    @property
    def ratio(self):return 100*self.cap/self.gdp

def snapshot(session):
    q=Snapshot(tuple(session.state.sector_indices),tuple(session.capitalization.quantities),session.capitalization.annual_gdp_proxy)
    published=session.capitalization.view(session.state.sector_indices)
    if not isclose(q.cap,published['capitalization_trn'],abs_tol=1e-8,rel_tol=1e-10):raise AssertionError('cap identity')
    if not isclose(q.ratio,published['capitalization_gdp_pct'],abs_tol=1e-8,rel_tol=1e-10):raise AssertionError('ratio identity')
    return q

def bridge(a,b):
    sector={}
    for k,p,q,p1,q1 in zip(SECTORS,a.prices,a.quantities,b.prices,b.quantities):
        dp=p1-p;dq=q1-q
        sector[k]={'price_trn':q*dp,'quantity_trn':p*dq,'interaction_trn':dp*dq}
    cash={k:fsum(v[k] for v in sector.values()) for k in ('price_trn','quantity_trn','interaction_trn')}
    delta=b.cap-a.cap
    if not isclose(fsum(cash.values()),delta,abs_tol=1e-8,rel_tol=1e-10):raise AssertionError('capitalization decomposition')
    pp={k.replace('_trn','_pp'):100*v/a.gdp for k,v in cash.items()}
    pp['gdp_denominator_pp']=100*b.cap*(1/b.gdp-1/a.gdp)
    if not isclose(fsum(pp.values()),b.ratio-a.ratio,abs_tol=1e-8,rel_tol=1e-10):raise AssertionError('ratio decomposition')
    return {'opening_cap_trn':a.cap,'closing_cap_trn':b.cap,'opening_gdp_proxy_trn':a.gdp,'closing_gdp_proxy_trn':b.gdp,
            'opening_ratio_pct':a.ratio,'closing_ratio_pct':b.ratio,'target_gap_pp':66-b.ratio,
            'components_trn':cash,'components_pp':pp,'sectors':sector,
            'convention':'numerator first at opening GDP, denominator last; explicit price/quantity interaction; synthetic GDP proxy'}
