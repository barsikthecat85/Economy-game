"""GAME-02 preview: synthetic market analytics, no network or market-data claims.
Annual effective yield in percent, maturity in integer half-years, clean=dirty at coupon date.
"""
from dataclasses import dataclass
import math
from .core import State, checked
from .market_engine import SECTORS, grade_yields


def yield_at(s: State, years: float) -> float:
    """Linear interpolation of illustrative tenor yields; not a zero-coupon curve."""
    checked(years, 1/12, 30)
    anchors = ((1/12, s.ruonia), (2, s.yield_2y), (10, s.yield_10y))
    for (a, ya), (b, yb) in zip(anchors, anchors[1:]):
        if years <= b:
            return ya + (yb-ya)*(years-a)/(b-a)
    return anchors[-1][1]


@dataclass(frozen=True)
class BondQuote:
    price: float
    macaulay_years: float
    modified_years: float
    dv01: float


def fixed_bond(coupon: float, ytm: float, half_years: int, face: float = 1000.) -> BondQuote:
    """Semiannual cashflows, annual effective discount yield, settlement on coupon date."""
    checked(coupon, 0, 100); checked(ytm, -50, 100); checked(face, .01, 1e9)
    if type(half_years) is not int or not 1 <= half_years <= 60:
        raise ValueError('half_years must be an integer 1..60')
    y = ytm/100
    flows = [(i/2, face*coupon/200 + (face if i == half_years else 0)) for i in range(1, half_years+1)]
    discounted = [(t, cf/(1+y)**t) for t,cf in flows]
    price = math.fsum(pv for _,pv in discounted)
    mac = math.fsum(t*pv for t,pv in discounted)/price
    mod = mac/(1+y)
    return BondQuote(price,mac,mod,price*mod/10000)


def market_snapshot(s: State) -> dict:
    """Read-only snapshot of core model; no duplicated cash flows or state mutation."""
    tenors = (1/12,.5,1,2,3,5,7,10,15)
    return {
        'origin':'SIMULATED', 'turn':s.turn,
        'money':{'policy_rate_pct':s.rate,'ruonia_pct':s.ruonia,'ruonia_spread_bp':(s.ruonia-s.rate)*100,'bank_liquidity_trn':s.bank_liquidity,'repo_outstanding_trn':s.repo_outstanding,'repo_rate_pct':s.repo_rate},
        'government':{'curve':[{'years':t,'yield_pct':yield_at(s,t)} for t in tenors], 'index_base_100':s.bond_index},
        'corporate':{'reference_yield_3y_pct':yield_at(s,3)+s.credit_spread,'spread_bp':s.credit_spread*100,'index_base_100':s.corp_index,'grade_yields_pct':grade_yields(yield_at(s,3),s.credit_spread)},
        'equity':{'index_base_100':s.stock_index,'sectors':dict(zip(SECTORS,s.sector_indices))},
        'fx':{'usd_rub':s.usd,'cny_rub':s.cny},
    }


def auction_report(ledger: dict) -> dict:
    """Reconcile simulated gross and net financing."""
    return {'origin':'SIMULATED','turn':ledger['turn'],'net_issuance_trn':ledger['net_issuance'],'gross_issuance_trn':ledger.get('fiscal',{}).get('gross_issuance',ledger['net_issuance']),'principal_paid_trn':ledger.get('fiscal',{}).get('principal_paid',0), 'fund_draw_trn':ledger['fund_draw'],'cash_used_trn':ledger['cash_used'],'arrears_trn':ledger['arrears']}
