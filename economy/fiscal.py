"""GAME-04 fiscal engine. RUB trillion, annual rates in percent.
Official plans are inputs; all transitions and tax bases are simulated.
"""
from dataclasses import dataclass, replace, asdict
from functools import lru_cache
from pathlib import Path
import json, math

def clamp(x,lo,hi): return max(lo,min(hi,x))
@lru_cache(maxsize=1)
def _data():
    return json.loads((Path(__file__).resolve().parents[1]/'data/fiscal_baseline.json').read_text(encoding='utf-8'))

def plan(year):
    if year<2026 or year>2030: raise ValueError('year outside campaign')
    p=dict(_data()['plans'][str(min(year,2029))])
    if year==2030:
        p={k:v*1.05 if isinstance(v,(int,float)) and k not in ('cutoff','debt_ceiling') else v for k,v in p.items()}
        p.pop('debt_ceiling',None); p['origin']='SIMULATED_EXTRAPOLATION'
    return p

def game_month(turn):
    return 2026+(11+turn)//12,(11+turn)%12+1

@dataclass(frozen=True)
class Tax:
    vat:float=22
    cit:float=25
    pit_shift:float=0
    extraction_multiplier:float=1
    pension_extra:float=0

@dataclass(frozen=True)
class Reform:
    effective_turn:int
    vat:float
    cit:float
    pit:float
    extraction:float
    pension:float

def pit(income_million,shift=0):
    """Ordinary annual resident labor income, no deductions or special bases."""
    remaining=max(0,income_million); last=0.; tax=0.
    for cap,rate in zip((2.4,5,20,50,float('inf')),(13,15,18,20,22)):
        band=min(remaining,cap-last); tax+=band*clamp(rate+shift,0,45)/100
        remaining-=band; last=cap
        if remaining<=0: break
    return tax

def effective_pit(shift):
    # Synthetic distribution, fixed sample weights; not actual population microdata.
    return sum(w*pit(y,shift) for y,w in ((.8,.60),(1.8,.29),(4,.08),(10,.025),(60,.005)))

def reforms(s,fin,approved):
    tax=s.tax_policy; pending=s.pending_reform; events=[]
    if pending and pending.effective_turn<=s.turn:
        tax=Tax(clamp(tax.vat+pending.vat,10,35),clamp(tax.cit+pending.cit,10,45),clamp(tax.pit_shift+pending.pit,-5,10),clamp(tax.extraction_multiplier+pending.extraction,.4,2),clamp(tax.pension_extra+pending.pension,-.15,.5))
        events.append({'type':'tax_reform_effective','policy':asdict(tax)}); pending=None
    deltas=(fin.vat_delta+fin.tax_adjustment,fin.cit_delta,fin.pit_delta,fin.extraction_delta,fin.pension_delta)
    if any(deltas):
        if approved and pending is None:
            pending=Reform(s.turn+3,*deltas); events.append({'type':'tax_reform_approved','effective_turn':pending.effective_turn})
        else: events.append({'type':'tax_reform_rejected','reason':'pending' if pending else 'approval'})
    return tax,pending,events

@dataclass(frozen=True)
class DebtLot:
    months:int
    principal:float
    coupon:float

def initial_debt(amount):
    # Synthetic initial maturity ladder; not actual OFZ outstanding calendar.
    return tuple(DebtLot(i,amount/120,12.) for i in range(1,121))

def debt_due(lots,fraction=1):
    return math.fsum(x.principal for x in lots if x.months<=1),math.fsum(x.principal*x.coupon/1200*fraction for x in lots)

def roll_debt(lots,paid,books):
    left=paid; out=[]
    for lot in sorted(lots,key=lambda x:x.months):
        if lot.months<=1:
            redeemed=min(lot.principal,max(0,left)); left-=redeemed
            if lot.principal-redeemed>1e-12: out.append(DebtLot(0,lot.principal-redeemed,lot.coupon))
        else: out.append(replace(lot,months=lot.months-1))
    if left>1e-8: raise ValueError('principal payment exceeds amount due')
    for b in books:
        if b['accepted']>0: out.append(DebtLot(b['tenor']*12,b['accepted'],b['cutoff_yield']))
    return tuple(out)

@dataclass(frozen=True)
class Region:
    name:str
    debt:float
    cash:float
    arrears:float=0

REGIONS=(('donor',.50,.18,.40),('industrial',.35,.37,.36),('transfer_dependent',.15,.45,.24))
def initial_regions(): return tuple(Region(name,debt,.08) for (name,*_),debt in zip(REGIONS,(1.5,1.0,.6)))

def local_finance(r,revenue,spending,limit):
    gap=spending-revenue+r.arrears
    new_loan=min(limit,max(0,gap))
    cash_use=min(r.cash,max(0,gap-new_loan))
    surplus=max(0,-gap)
    debt_paid=min(r.debt,surplus)
    arrears=max(0,gap-new_loan-cash_use)
    n=replace(r,debt=r.debt+new_loan-debt_paid,cash=r.cash-cash_use+surplus-debt_paid,arrears=arrears)
    return n,{'name':r.name,'revenue':revenue,'spending':spending,'deficit':spending-revenue,'net_debt':new_loan-debt_paid,'cash_change':n.cash-r.cash,'opening_arrears':r.arrears,'arrears':arrears,'debt':n.debt,'cash':n.cash}

def fiscal_flows(s,tax,growth,inflation,oil,usd,war,approved,fin,coupon,export_volume=None):
    year,month=game_month(s.turn); p=plan(year)
    # First turn is a full fiscal month approximation (consistent with core).
    f=1/12
    activity=clamp(s.tax_base_index*(1+(growth+inflation-6)/1200),.35,3)
    vat_rel=tax.vat/22; cit_rel=tax.cit/25; pit_rel=effective_pit(tax.pit_shift)/effective_pit(0)
    # Elastic bases, shared federal/regional CIT and PIT pools. Effective federal PIT share is proxy.
    turnover=p['turnover']*.75; fed_cit=p['income']*.8; fed_pit=p['income']*.2
    profit_base=activity*clamp(1+.025*growth-.012*max(0,s.rate-12)-.12*(cit_rel-1),.2,2)
    labor_base=activity*clamp(1+.008*growth-.025*(pit_rel-1),.3,2)
    vat_base=activity*clamp(1+.015*growth-.25*(vat_rel-1),.3,2)
    revenue_parts={'vat':turnover*vat_rel*vat_base*f,'other_turnover':(p['turnover']-turnover)*activity*f,
      'profit_tax':fed_cit*cit_rel*profit_base*f,'personal_income_tax':fed_pit*pit_rel*labor_base*f,
      'other_non_oil':max(0,p['revenue']-p['oil']-p['turnover']-p['income'])*activity*f}
    # Oil is a synthetic realized-price proxy, not actual Urals; volumes decline with sanctions.
    volume=clamp(1-.35*(s.sanctions-.65),.5,1.2) if export_volume is None else export_volume
    exchange=clamp(usd/83.2502,.45,3)
    base_oil=p['base_oil']*exchange*volume*tax.extraction_multiplier*f
    actual_oil=base_oil*clamp(oil/p['cutoff'],.15,3)
    revenue_parts['oil_gas']=actual_oil
    # Subcomponents are proxies, no claim of statutory field-specific NDPI formula.
    oil_parts={'extraction_proxy':actual_oil*.8,'other_oil_gas':actual_oil*.2}
    reg_transfer=(p['region_revenue']-p['region_own'])*f
    transfer_delta=fin.region_transfer if approved else 0
    reg_transfer=max(0,reg_transfer+transfer_delta)
    sfr_transfer=p['sfr_federal']*f
    pension_extra=p['pensions']*tax.pension_extra*f
    # Additional pension benefit is funded as additional federal transfer.
    sfr_transfer=max(0,sfr_transfer+pension_extra)
    defense=max(0,p['defense']*f+.3*(war-.65)+(fin.defense_delta if approved else 0))
    social=max(0,(p['social']-p['sfr_federal'])*f+(fin.social_delta if approved else 0))
    economy=max(0,p['economy']*f+(fin.spending_adjustment if approved else 0))
    other=max(0,(p['spending']-p['defense']-p['social']-p['economy']-p['interest']-(p['region_revenue']-p['region_own']))*f)
    expense_parts={'defense':defense,'social_excluding_sfr_transfer':social,'economic_policy':economy,'other':other,'region_transfer':reg_transfer,'sfr_transfer':sfr_transfer,'interest':coupon}
    return {'origin':'SIMULATED','year':year,'month':month,'plan':p,'activity':activity,'revenue_parts':revenue_parts,'oil_parts':oil_parts,'base_oil':base_oil,'oil_gap':actual_oil-base_oil,'expense_parts':expense_parts,'profit_base':profit_base,'labor_base':labor_base,'reg_transfer':reg_transfer,'sfr_transfer':sfr_transfer}

def subnational(s,flow,tax,rate,stress):
    p=flow['plan']; f=1/12
    fed_cit=p['income']*.8; fed_pit=p['income']*.2
    # 8:17 standard CIT allocation. PIT 1:5 effective split is a game assumption.
    cit0=fed_cit*17/8; pit0=fed_pit*5
    own=(cit0*tax.cit/25*flow['profit_base']+pit0*effective_pit(tax.pit_shift)/effective_pit(0)*flow['labor_base']+max(0,p['region_own']-cit0-pit0)*flow['activity'])*f
    states=[]; reports=[]
    regions=s.regions or initial_regions()
    for r,(_,w,tw,sw) in zip(regions,REGIONS):
        revenue=own*w+flow['reg_transfer']*tw
        spending=p['region_spending']*f*sw+max(0,rate-12)*r.debt/1200
        n,l=local_finance(r,revenue,spending,.10*(1-.6*stress)); states.append(n); reports.append(l)
    region_sfr=p['sfr_region']*f; external=p['sfr_external']*f
    own_sfr=max(0,p['sfr_revenue']-p['sfr_federal']-p['sfr_region']-p['sfr_external'])*flow['labor_base']*f
    sfr_revenue=own_sfr+flow['sfr_transfer']+region_sfr+external
    sfr_spending=(p['sfr_spending']+p['pensions']*tax.pension_extra)*f
    # Statutory 2027 indexation already built into annual budget; redistribute pension payments
    # within 2027 without changing annual baseline (Feb +6.8%, Apr +3.3%).
    if flow['year']==2027:
        factors=[1,1.068,1.068]+[1.068*1.033]*9
        sfr_spending+=p['pensions']*f*(factors[flow['month']-1]/(sum(factors)/12)-1)
    reserve=s.sfr_reserve; gap=sfr_spending-sfr_revenue+s.sfr_arrears
    used=min(reserve,max(0,gap)); arrears=max(0,gap-used); reserve=reserve-used+max(0,-gap)
    return tuple(states),reserve,arrears,{'regions':reports,'region_revenue':sum(r['revenue'] for r in reports),'region_spending':sum(r['spending'] for r in reports),'sfr':{'revenue':sfr_revenue,'spending':sfr_spending,'own_revenue':own_sfr,'federal_transfer':flow['sfr_transfer'],'regional_transfer':region_sfr,'external_transfer':external,'reserve':reserve,'arrears':arrears,'opening_arrears':s.sfr_arrears,'reserve_used':used}}

def funding(s,fin,approved,flow,principal,stress,y2,y10,liquidity,rng,auction,recap,*,prepaid=0.):
    revenue=math.fsum(flow['revenue_parts'].values())
    spending=math.fsum(flow['expense_parts'].values())+recap
    deficit=spending-revenue
    # Symmetric rule target: save excess, draw shortfall. Additional draw is discretionary.
    gap=flow['oil_gap']; deposit_target=max(0,gap); required=deficit+s.arrears+principal
    draw=min(s.fund,max(0,required),max(0,-gap)+(fin.fund_draw if approved else 0))
    deposit_target=deposit_target if draw==0 else 0
    gross_need=max(0,required+deposit_target-draw)
    # In-game annual debt ceiling applied to domestic par-equivalent gross borrowing after assumed redemption.
    limit=flow['plan'].get('debt_ceiling',float('inf'))
    offer=min(gross_need,max(0,limit-s.debt+principal))
    auction_result=auction(offer,fin.long_share,stress,y2,y10,liquidity,rng)
    gross=auction_result['accepted']
    cash_used=min(s.cash,max(0,required+deposit_target-draw-gross))
    short=max(0,required+deposit_target-draw-gross-cash_used)
    deposit_cancelled=min(deposit_target,short); deposit=deposit_target-deposit_cancelled; short-=deposit_cancelled
    recap_cancelled=min(recap,short); spending-=recap_cancelled; deficit-=recap_cancelled; short-=recap_cancelled
    # Protect debt service first: the remaining budget shortfall is ordinary arrears up to
    # available operating obligations; unpaid principal remains in the debt stock, never expensed.
    ordinary_due=max(0,spending+s.arrears)
    if not 0<=prepaid<=ordinary_due+1e-10:raise ValueError('invalid prepaid spending')
    arrears=min(max(0,ordinary_due-prepaid),short); unpaid_principal=min(principal,max(0,short-arrears))
    principal_paid=principal-unpaid_principal
    signed_draw=draw-deposit
    surplus=max(0,-(deficit+s.arrears+principal_paid-signed_draw-gross))
    net=gross-principal_paid
    return {'revenue':revenue,'spending':spending,'deficit':deficit,'fund_draw':signed_draw,'fund_withdrawal':draw,'fund_deposit':deposit,'fund_deposit_target':deposit_target,'fund_deposit_cancelled':deposit_cancelled,'gross_issuance':gross,'net_issuance':net,'principal_due':principal,'principal_paid':principal_paid,'principal_arrears':unpaid_principal,'cash_used':cash_used,'surplus_to_cash':surplus,'arrears':arrears,'recap_cancelled':recap_cancelled,'recap_funded':recap-recap_cancelled,'auction':auction_result,'debt_ceiling':None if not math.isfinite(limit) else limit}
