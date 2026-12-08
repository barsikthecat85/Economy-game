"""Bounded causal post-auction repricing and synthetic capitalization accounting."""
from dataclasses import dataclass
from math import fsum,exp,log
from .core import clamp
from .market_engine import WEIGHTS,SECTORS

OPENING_GDP=235.067 # statutory annual GDP plan, not realized trailing GDP
OPENING_CAP_GDP=.25 # explicit synthetic assumption, not exchange observation
TARGET_2030=.66

def auction_feedback(s,y2,y10,auction):
    out={}; curves={2:y2,10:y10}
    for b in auction['books']:
        tenor=b['tenor'];ref=curves[tenor];offer=b['offer'];demand=b['demand'];accepted=b['accepted'];cut=b['cutoff_yield']
        if offer<=1e-12:
            coverage=None;fill=None;tail=None;shift=0.;status='NO_OFFER'
        else:
            coverage=demand/offer;fill=accepted/offer;tail=None if cut is None else cut-ref
            # Synthetic prior coverage 1.5; auction results relative to prior
            # secondary yield, not a second funding transaction.
            shift=clamp(.24*(tail or 0.)+.28*(1-fill)+.12*clamp(1.5-coverage,-2,2),-.45,.85)
            status='NO_FILL' if accepted<=1e-12 else 'PLACED'
        after=clamp(ref+shift,.5,50)
        out[str(tenor)]={'status':status,'offer':offer,'demand':demand,'accepted':accepted,'coverage':coverage,
                         'fill':fill,'cutoff':cut,'secondary_before':ref,'tail_pp':tail,'secondary_after':after,'shift_pp':after-ref}
        curves[tenor]=after
    return curves[2],curves[10],{'origin':'SIMULATED','tenors':out}

@dataclass
class Capitalization:
    annual_gdp_proxy:float=OPENING_GDP
    # Shares are synthetic units; base sector prices are 100, quantities fixed.
    quantities:tuple=tuple(OPENING_GDP*OPENING_CAP_GDP*w/100 for w in WEIGHTS)
    def advance(self,n,days):
        # Nominal annualized GDP level proxy, CPI used as deflator proxy;
        # not actual trailing-four-quarter national accounts.
        self.annual_gdp_proxy*=exp(days/365*(log(1+n.gdp_growth/100)+log(1+n.inflation/100)))
    def view(self,prices):
        value=fsum(q*p for q,p in zip(self.quantities,prices))
        ratio=value/self.annual_gdp_proxy
        return {'origin':'SIMULATED_ASSUMPTIONS','capitalization_trn':value,'gdp_annualized_proxy_trn':self.annual_gdp_proxy,
                'capitalization_gdp_pct':100*ratio,'target_2030_pct':100*TARGET_2030,'target_gap_pp':100*(TARGET_2030-ratio),
                'sector_value_trn':dict(zip(SECTORS,(q*p for q,p in zip(self.quantities,prices)))),
                'shares_fixed':True,'note':'Synthetic opening 25% of statutory GDP plan; fixed shares, no IPO/SPO yet; price-only capitalization'}
