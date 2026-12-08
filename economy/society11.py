"""Synthetic representative population and investor target allocations, not measured flows."""
from dataclasses import dataclass,field
from math import fsum,log,exp
from .core import clamp

# Mutually exclusive representative household archetypes, not survey estimates.
HOUSEHOLDS={'workers':.35,'pensioners':.20,'savers':.18,'borrowers':.17,'equity_households':.10}
# Separate asset weights; do not add to population weights.
INVESTORS={'retail':.30,'funds':.35,'banks':.25,'other':.10}
ASSETS=('deposits','ofz','corporate','equities')
@dataclass
class Society:
    household:dict=field(default_factory=lambda:{k:50. for k in HOUSEHOLDS})
    investor:dict=field(default_factory=lambda:{k:50. for k in INVESTORS})
    business:float=50.
    trust_cb:float=50.
    trust_fin:float=50.
    allocation:dict=field(default_factory=dict)

    @property
    def public_confidence(self):return fsum(self.household[k]*w for k,w in HOUSEHOLDS.items())
    @property
    def risk_appetite(self):return fsum(self.investor[k]*w for k,w in INVESTORS.items())
    def news(self,channel,signal):
        if channel=='none':return
        for k in self.household:
            sensitivity={'workers':.85,'pensioners':.6,'savers':.75,'borrowers':1.,'equity_households':1.2}[k]
            if channel in ('equity','yield','geo','fx'):sensitivity*=1.6 if k=='equity_households' else .35
            if channel=='bank':sensitivity*=1.5 if k in ('savers','borrowers') else .7
            self.household[k]=clamp(self.household[k]+.6*signal*sensitivity,0,100)
        for k in self.investor:
            self.investor[k]=clamp(self.investor[k]+1.0*signal*({'retail':1.4,'funds':.8,'banks':.65,'other':1.}[k]),0,100)
        self.business=clamp(self.business+.7*signal,0,100)
    def daily_decay(self):
        for d in (self.household,self.investor):
            for k,v in d.items():d[k]=clamp(50+.997*(v-50),0,100)
        self.business=50+.997*(self.business-50)
    def month(self,s,n,auction,stock_return):
        inflation=max(0,n.inflation-4); income=100*log(n.real_income/s.real_income)
        jobs=n.unemployment-s.unemployment; real_rate=n.rate-n.inflation
        household_impulses={
            'workers':1.5*income-.20*inflation-2*jobs,
            'pensioners':income-.35*inflation+.8*n.tax_policy.pension_extra,
            'savers':.22*real_rate-.20*inflation-2*n.systemic_crisis,
            'borrowers':-.30*(n.rate-8)-.25*inflation-1.5*jobs,
            'equity_households':.14*stock_return+.5*income-.15*inflation}
        for k,change in household_impulses.items():
            self.household[k]=clamp(50+.88*(self.household[k]-50)+change,0,100)
        for k in self.investor:
            self.investor[k]=clamp(50+.90*(self.investor[k]-50)+.13*stock_return-.65*(n.stress-s.stress)*10-1.5*n.systemic_crisis,0,100)
        self.business=clamp(50+.88*(self.business-50)+.5*n.gdp_growth-.24*(n.rate-8),0,100)
        self.trust_cb=clamp(50+.90*(self.trust_cb-50)+.6*(abs(s.inflation-4)-abs(n.inflation-4))-.2*inflation-2*n.systemic_crisis,0,100)
        self.trust_fin=clamp(50+.90*(self.trust_fin-50)+.5*income+.3*n.gdp_growth-2*n.arrears,0,100)
        self.reallocate(n)
    def reallocate(self,s):
        # Desired shares, not cash flows or executed transactions. Real expected
        # returns compared on same horizon; equity return proxy is uncertain.
        inflation=s.expectations
        expected={'deposits':s.rate-.5-inflation,'ofz':s.yield_10y-inflation,
                  'corporate':s.yield_2y+s.credit_spread-inflation-2-3*s.stress,
                  'equities':12+.7*s.gdp_growth-inflation-5*s.stress}
        for name,confidence in self.investor.items():
            risk=(confidence-50)/10
            aversion={'retail':1.2,'funds':.85,'banks':1.5,'other':1.0}[name]
            scores=[expected['deposits'],expected['ofz']-1.5,
                    expected['corporate']-3*aversion+.35*risk,
                    expected['equities']-5*aversion+1.1*risk]
            m=max(scores);q=[exp(clamp((v-m)/5,-20,0)) for v in scores];total=fsum(q)
            self.allocation[name]=dict(zip(ASSETS,(v/total for v in q)))
    def view(self):
        return {'origin':'SIMULATED_SYNTHETIC','household':dict(self.household),'population_weights':dict(HOUSEHOLDS),
                'public_confidence':self.public_confidence,'business':self.business,'trust_cb':self.trust_cb,'trust_fin':self.trust_fin,
                'investor':dict(self.investor),'asset_weights':dict(INVESTORS),'risk_appetite':self.risk_appetite,
                'target_allocation':{k:dict(v) for k,v in self.allocation.items()},
                'allocation_note':'desired shares only, no trades or cash movement'}
