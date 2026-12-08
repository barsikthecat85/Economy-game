"""Pure deterministic transition. Rates are percentage points; amounts RUB trillion.
No external IO, no global RNG. All future values are simulated, not forecasts.
"""
from dataclasses import dataclass, asdict, replace
from pathlib import Path
import hashlib, json, math, random

from .market_engine import auction, repo, daily_market, ruonia_target, WEIGHTS, SECTORS

from .credit import (Bank, initial_banks, initial_schedule, schedule, supplier_pressure, implied_grade, grade_move, GRADES, GRADE_SPREAD, firm_balance, bank_transition, credit_supply, recap_need, recapitalize, bank_balances)

from .fiscal import (Tax, Reform, DebtLot, Region, initial_debt, initial_regions, debt_due, roll_debt, reforms, fiscal_flows, subnational, funding, game_month, plan)

from .external import External, external_step, trade
from .institutions import Institutions, board_vote, fiscal_approval, political_update, political_report

VERSION = '0.5.0'
ROLES = ('cb', 'fin')
def clamp(x, lo, hi): return max(lo, min(hi, x))

@dataclass(frozen=True)
class Firm:
    name: str
    debt: float
    cash: float
    ebitda: float  # annual
    floating: float
    bank_share: float
    oil_sensitivity: float = 0
    status: str = 'active'
    missed: float = 0
    distress_months: int = 0
    missed_principal: float = 0
    maturities: tuple[float, ...] = ()
    fixed_assets: float = 0
    rating: str = 'BBB'
    restructurings: int = 0

@dataclass(frozen=True)
class State:
    seed: int
    turn: int
    rate: float
    inflation: float
    ruonia: float
    usd: float
    cny: float
    gdp_growth: float
    expectations: float
    oil: float
    stress: float
    war: float
    sanctions: float
    bank_capital: float
    bank_rwa: float
    bank_liquidity: float
    debt: float
    fund: float
    cash: float
    yield_2y: float
    yield_10y: float
    stock_index: float
    bond_index: float
    credit_spread: float
    real_income: float
    unemployment: float
    political_cb: float
    political_fin: float
    firms: tuple[Firm, ...]
    rate_lag: tuple[float, ...]
    cumulative_deficit: float = 0
    arrears: float = 0
    cumulative_credit_loss: float = 0
    cumulative_bond_loss: float = 0
    fiscal_plan_revenue: float = 43.3
    fiscal_plan_spending: float = 48.8
    bank_resolution: bool = False
    repo_outstanding: float = 0
    repo_rate: float = 14
    sector_indices: tuple[float, ...] = (100.,)*6
    corp_index: float = 100.
    banks: tuple[Bank, ...] = ()
    systemic_crisis: bool = False
    tax_policy: Tax = Tax()
    pending_reform: Reform | None = None
    debt_lots: tuple[DebtLot, ...] = ()
    regions: tuple[Region, ...] = ()
    sfr_reserve: float = .2
    sfr_arrears: float = 0
    tax_base_index: float = 1
    external: External = External()
    institutions: Institutions = Institutions()
    export_receivables: float = 0

@dataclass(frozen=True)
class CB:
    rate: float
    liquidity: float = 0 # additional temporary repo, trn
    prudential: float = 0 # -1 ease, +1 tighten

@dataclass(frozen=True)
class Fin:
    spending_adjustment: float = 0 # monthly, trn; requires approval
    tax_adjustment: float = 0 # pp relative tax burden; requires approval
    fund_draw: float = 0 # trn
    long_share: float = .5
    recap_budget: float = 0 # proposed fiscal bank recap, trn per turn
    vat_delta: float = 0
    cit_delta: float = 0
    pit_delta: float = 0
    extraction_delta: float = 0
    pension_delta: float = 0
    region_transfer: float = 0
    defense_delta: float = 0
    social_delta: float = 0


def start(seed=20261208):
    data=json.loads((Path(__file__).resolve().parents[1]/'data/start.json').read_text())
    obs=data['observed']; a=data['assumptions']
    firms=(Firm('Нефтегазовый сектор',6,1.3,2.4,.4,.55,.8), Firm('Металлургия',3,.5,.75,.45,.6,.35), Firm('Девелоперы',3,.24,.55,.75,.7), Firm('Транспорт',4,.3,.85,.55,.65), Firm('Розница',1.8,.22,.52,.45,.6), Firm('ВДО / малые компании',1,.065,.19,.8,.45))
    firms=tuple(replace(f,fixed_assets=f.debt*1.35,rating=implied_grade(f.debt,f.cash,f.ebitda,f.debt*.14/12,f.status)) for f in firms)
    return State(seed,0,banks=initial_banks(a['bank_capital'],a['bank_rwa']),debt_lots=initial_debt(a['debt']),regions=initial_regions(),**{k:obs[k]['value'] for k in ('rate','inflation','ruonia','usd','cny')},**a,firms=firms,rate_lag=(14.,)*6,fiscal_plan_revenue=plan(2027)['revenue'],fiscal_plan_spending=plan(2027)['spending'])


def rng_for(s, stream):
    key=f'{VERSION}:{s.seed}:{s.turn}:{stream}'.encode()
    return random.Random(int.from_bytes(hashlib.sha256(key).digest()[:8], 'big'))


def checked(x, lo, hi):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or not lo<=x<=hi: raise ValueError(f'Value outside [{lo}, {hi}]')


def validate(cb, fin):
    for x,lo,hi in [(cb.rate,1,35),(cb.liquidity,0,2),(cb.prudential,-1,1),(fin.spending_adjustment,-.4,.4),(fin.tax_adjustment,-2,2),(fin.fund_draw,0,.5),(fin.long_share,0,1),(fin.recap_budget,0,1),(fin.vat_delta,-3,3),(fin.cit_delta,-3,3),(fin.pit_delta,-2,2),(fin.extraction_delta,-.2,.2),(fin.pension_delta,-.03,.05),(fin.region_transfer,-.15,.15),(fin.defense_delta,-.10,.10),(fin.social_delta,-.10,.10)]: checked(x,lo,hi)


def npc(s, role):
    if role=='cb': return CB(clamp(s.rate+clamp(.20*(s.inflation-4)-.35*(s.rate-10),-.75,.75),1,35), .4 if s.bank_liquidity<1 else 0)
    if role=='fin': return Fin(-.1 if s.debt>45 else 0,0,min(s.fund,.2) if s.stress>.65 else 0,.35 if s.yield_10y>16 else .6,min(.5,recap_need(s.banks)) if s.systemic_crisis else 0)
    raise ValueError('role')


def advance(s, cb, fin, *, lab=None):
    # Research hook is opt-in; production uses the original deterministic path.
    validate(cb,fin)
    events=[]
    external_result=external_step(s.external,s.war,s.oil,rng_for(s,'external'))
    if lab is not None: external_result=lab.external(s,external_result)
    external,war,sanctions,oil,external_events=external_result
    events.extend(external_events)
    war_delta=war-s.war
    rate,board=(lab.rate_vote(s,cb.rate,rng_for(s,'board')) if lab is not None and hasattr(lab,'rate_vote') else board_vote(s,cb.rate,rng_for(s,'board')))
    if rate!=cb.rate: events.append({'type':'board_reject'})
    approved,bill=(lab.fiscal_vote(s,fin,rng_for(s,'fiscal_approval')) if lab is not None and hasattr(lab,'fiscal_vote') else fiscal_approval(s,fin,rng_for(s,'fiscal_approval')))
    trade_open=trade(external,oil,s.usd,s.gdp_growth,s.export_receivables)
    spend_adj=fin.spending_adjustment if approved else 0
    policy,pending,policy_events=reforms(s,fin,approved); events.extend(policy_events)
    vat_shock=policy.vat-s.tax_policy.vat
    tax_drag=.035*(policy.vat-22)+.025*(policy.cit-25)+.04*policy.pit_shift
    fiscal_impulse=spend_adj+(fin.region_transfer+fin.social_delta+fin.defense_delta if approved else 0)
    if not approved and (fin.spending_adjustment or fin.tax_adjustment): events.append({'type':'budget_reject'})
    stress=clamp(.8*s.stress+.2*(.5*war+.5*sanctions)+.025*max(0,rate-14),0,1)
    usd=s.usd*math.exp(clamp(-.004*(rate-s.rate)-.004*(trade_open['cash_balance']-4.5)+.10*(sanctions-s.sanctions)+.06*war_delta+rng_for(s,'fx').gauss(0,.018),-.25,.25))
    lagged=sum(s.rate_lag)/len(s.rate_lag)
    growth=clamp(.88*s.gdp_growth+.12*(2.2-.45*(lagged-s.expectations-2)-2*stress+4*fiscal_impulse-tax_drag+.025*(trade_open['goods_balance']-11.5)-.45*(external.technology-.65)-.8*(1-external.export_capacity)-.15*sum(r.arrears for r in s.regions)-.2*s.sfr_arrears)-.4*max(0,war_delta),-15,12)
    exp=clamp(.88*s.expectations+.12*s.inflation+.6*war_delta,1,40)
    inflation=clamp(.90*s.inflation+.10*(4+.55*(exp-4)-.40*(lagged-exp-2)+.55*growth)+8*math.log(usd/s.usd)+.45*vat_shock+.6*(external.technology-s.external.technology), -5,60)
    macro_report=None
    if lab is not None:
        stress,usd,growth,exp,inflation,macro_report=lab.macro(s,rate,fin,approved,policy,external,war,sanctions,trade_open,rng_for(s,'fx').gauss(0,.018))
    y2=clamp(.65*s.yield_2y+.35*(rate+1.5*stress),.5,50)
    y10=clamp(.8*s.yield_10y+.2*(exp+3+3*stress+.025*s.debt),.5,50)
    spread=clamp(.75*s.credit_spread+.25*(2+5*stress+max(0,-growth)+max(0,12-100*s.bank_capital/s.bank_rwa)),.5,35)
    # Debt service, maturity and rollover: losses recognized once on default.
    firms=[]; bank_loss=0; bond_loss=0; defaults=0; default_losses=[]; firm_reports=[]
    supply=credit_supply(s.banks)
    for f in s.firms:
        fr=rng_for(s,'firm:'+f.name)
        pressure=lab.supplier_pressure(f,s.firms) if lab is not None and hasattr(lab,'supplier_pressure') else supplier_pressure(f,s.firms)
        if f.status in ('bankrupt','default'):
            months=f.distress_months+1
            g=f
            if f.status=='default' and months>=4:
                # The 55% loss was already booked at default. Recognize no second credit loss.
                if f.restructurings<2 and f.ebitda>.03 and fr.random()<clamp(.65-.4*stress,.15,.65):
                    debt=f.debt*.45
                    g=replace(f,debt=debt,missed=0,missed_principal=0,maturities=initial_schedule(debt,60),status='active',rating='CCC',distress_months=0,restructurings=f.restructurings+1)
                    events.append({'type':'restructuring','firm':f.name,'principal_reduced':f.debt-debt,'fictional':True})
                else:
                    g=replace(f,status='bankrupt',distress_months=months)
                    events.append({'type':'bankruptcy','firm':f.name,'fictional':True})
            else: g=replace(f,distress_months=months)
            firms.append(g); firm_reports.append({'firm':f.name,'balance':firm_balance(g),'suspended':True}); continue
        ebitda=max(.001,f.ebitda*(1+.004*growth+.3*f.oil_sensitivity*math.log(oil/s.oil)-.04*pressure-.012*(external.technology-.65)-.03*f.oil_sensitivity*(1-external.export_capacity)+fr.gauss(0,.025)))
        interest=f.debt*(f.floating*(rate+spread*GRADE_SPREAD[GRADES.index(f.rating)])+(1-f.floating)*12)/1200
        maturities=schedule(f); maturity=maturities[0]
        cover=ebitda/12/max(.000001,interest)
        rollover=clamp((.92-.38*stress-.12*max(0,1.5-cover)-.025*max(0,rate-12)-.08*cb.prudential-.25*pressure-.10*max(0,external.finance-.65)+fr.gauss(0,.07))*supply,0,1)
        if lab is not None and hasattr(lab,'rollover'):
            rollover=lab.rollover(f,stress,rate,cover,cb.prudential,pressure,external.finance,supply,rollover)
        refinancing=maturity*rollover
        operating_cash=ebitda/12*.7*(1-pressure)*clamp(1-.012*(policy.cit-25)-.004*(policy.vat-22)-(.15*(policy.extraction_multiplier-1) if f.oil_sensitivity>.5 else 0),.25,1.5)
        if lab is not None and hasattr(lab,'workout'):
            maturities,extended=lab.workout(f,maturities,interest,operating_cash,rollover,stress)
            if extended>0:
                events.append({'type':'consensual_extension','firm':f.name,'principal':extended,'fictional':True})
            maturity=maturities[0]; refinancing=maturity*rollover
        available=f.cash+operating_cash+refinancing
        due=interest+maturity+f.missed
        missed=max(0,due-available); cash=max(0,available-due)
        interest_due=interest+max(0,f.missed-f.missed_principal)
        principal_due=maturity+f.missed_principal
        paid_principal=clamp(available-interest_due,0,principal_due)
        missed_principal=principal_due-paid_principal
        debt=max(0,f.debt-paid_principal+refinancing)
        # Refinance at a new term; old arrears are outside future maturity buckets.
        future=list(maturities[1:]); future.append(0.)
        future[min(35,len(future)-1)]+=refinancing
        status='active' if missed<1e-10 else ('default' if f.status=='technical' else 'technical')
        if lab is not None and hasattr(lab,'firm_status'):
            status=lab.firm_status(f,missed,cover)
        if status=='technical': events.append({'type':'technical_default','firm':f.name,'fictional':True})
        if status=='default':
            defaults+=1; loss=.55*debt; bl=loss*f.bank_share; bank_loss+=bl; bond_loss+=loss*(1-f.bank_share)
            default_losses.append((lab.sector(f) if lab is not None and hasattr(lab,'sector') else f.name,bl))
            events.append({'type':'default','firm':f.name,'loss':loss,'fictional':True})
        rating=grade_move(f.rating,implied_grade(debt,cash,ebitda,interest,status),status)
        if rating!=f.rating: events.append({'type':'rating_migration','firm':f.name,'from':f.rating,'to':rating,'fictional':True})
        g=replace(f,debt=debt,cash=cash,ebitda=ebitda,status=status,missed=missed,missed_principal=missed_principal,distress_months=(f.distress_months+1 if status!='active' else 0),maturities=tuple(future),rating=rating)
        firms.append(g)
        firm_reports.append({'firm':f.name,'balance':firm_balance(g),'opening_cash':f.cash,'operating_cash':operating_cash,'interest_due':interest_due,'principal_due':principal_due,'refinancing':refinancing,'principal_paid':paid_principal,'unpaid':missed,'supplier_pressure':pressure})
    sector_losses=None
    if lab is not None and hasattr(lab,'default_impact'):
        defaults,sector_losses=lab.default_impact(s,events)
    stress=clamp(stress+.07*defaults,0,1)
    growth=clamp(growth-.25*defaults,-15,12)
    operating_profit=.08-.0015*max(0,rate-10)*s.bank_rwa/12
    rwa=max(1,s.bank_rwa*(1+.001*growth-.002*cb.prudential))
    if lab is not None and hasattr(lab,'bank_income'):
        operating_profit=lab.bank_income(s,rate,growth,stress)
    free_liquidity=max(0,s.bank_liquidity*.92-.3*defaults-.3*max(0,stress-s.stress))
    if lab is not None: free_liquidity=lab.free_liquidity(s,defaults,stress)
    collateral=max(0,min(s.debt*.15,s.bank_rwa*.05)*(1- min(.5,max(0,y10-s.yield_10y)*.04)))
    repo_result=repo(s.repo_outstanding,s.repo_rate,free_liquidity,cb.liquidity,rate+.1,stress,collateral)
    liquidity=repo_result['liquidity']
    banks,bank_report=bank_transition(s.banks,s.bank_capital,s.bank_rwa,rwa,operating_profit-repo_result['interest'],default_losses)
    bank_loss+=bank_report['interbank_loss']; events.extend(bank_report['events'])
    capital=math.fsum(b.equity for b in banks)
    if repo_result['arrears']>1e-10: events.append({'type':'repo_arrears','amount':repo_result['arrears']})
    ruonia=ruonia_target(rate,liquidity)
    resolution=capital/rwa<.08 or credit_supply(banks)<.65
    if resolution:
        stress=clamp(stress+.06,0,1); growth=clamp(growth-.35,-15,12)
    if resolution: events.append({'type':'bank_capital_crisis','fictional':True})
    lots=s.debt_lots or initial_debt(s.debt)
    principal,coupon=debt_due(lots)
    trade_close=trade(external,oil,usd,growth,s.export_receivables)
    flow=fiscal_flows(s,policy,growth,inflation,oil,usd,war,approved,fin,coupon,export_volume=trade_close['export_volume_factor'])
    proposed_recap=min(fin.recap_budget,recap_need(banks)) if approved else 0
    funding_fn=lab.fund_budget if lab is not None and hasattr(lab,'fund_budget') else funding
    fiscal=funding_fn(s,fin,approved,flow,principal,stress,y2,y10,liquidity,rng_for(s,'auction'),auction,proposed_recap)
    revenue,spending,deficit=(fiscal[k] for k in ('revenue','spending','deficit'))
    draw,issued,use_cash,arrears,surplus=(fiscal[k] for k in ('fund_draw','net_issuance','cash_used','arrears','surplus_to_cash'))
    auction_result=fiscal['auction']; cancelled=fiscal['recap_cancelled']
    auction_feedback=None
    if lab is not None and hasattr(lab,'auction_feedback'):
        y2,y10,auction_feedback=lab.auction_feedback(s,y2,y10,auction_result)
    new_lots=roll_debt(lots,fiscal['principal_paid'],auction_result['books'])
    banks,recap_events,actual_recap=recapitalize(banks,fiscal['recap_funded']); events.extend(recap_events)
    capital=math.fsum(b.equity for b in banks)
    resolution=capital/rwa<.08 or credit_supply(banks)<.65
    regions,sfr_reserve,sfr_arrears,local=subnational(s,flow,policy,rate,stress)
    if arrears>1e-10: events.append({'type':'fiscal_arrears','amount':arrears})
    if fiscal['principal_arrears']>1e-10: events.append({'type':'sovereign_principal_arrears','amount':fiscal['principal_arrears'],'fictional':True})
    if sfr_arrears>1e-10: events.append({'type':'sfr_arrears','amount':sfr_arrears,'fictional':True})
    if fiscal['debt_ceiling'] is not None and s.debt+issued>fiscal['debt_ceiling']+1e-8: events.append({'type':'debt_ceiling_breach','fictional':True})
    # Accrual consolidation: remove modeled internal transfers once on each side.
    internal=flow['reg_transfer']+flow['sfr_transfer']+local['sfr']['regional_transfer']
    local['consolidated_partial']={'revenue':revenue+local['region_revenue']+local['sfr']['revenue']-internal,'spending':spending+local['region_spending']+local['sfr']['spending']-internal,'internal_transfers':internal,'scope':'federal+regions+SFR; excludes FOMS; accrual proxy'}
    fiscal.update(flows=flow,local=local,recap_actual=actual_recap,opening_debt=s.debt,closing_debt=math.fsum(x.principal for x in new_lots),coupon_due=coupon,tax_policy=asdict(policy))
    stock=s.stock_index  # replaced by fixed-weight sector closes below
    bond=max(.1,s.bond_index*(1-4*(y10-s.yield_10y)/100+y10/1200))
    new=replace(s,turn=s.turn+1,rate=rate,inflation=inflation,ruonia=ruonia,usd=usd,cny=s.cny*usd/s.usd,gdp_growth=growth,expectations=exp,oil=oil,stress=stress,war=war,sanctions=sanctions,bank_capital=capital,bank_rwa=rwa,bank_liquidity=liquidity,debt=math.fsum(x.principal for x in new_lots),fund=s.fund-draw,cash=s.cash-use_cash+surplus,arrears=arrears,cumulative_deficit=s.cumulative_deficit+deficit,cumulative_credit_loss=s.cumulative_credit_loss+bank_loss,cumulative_bond_loss=s.cumulative_bond_loss+bond_loss,yield_2y=y2,yield_10y=y10,stock_index=stock,bond_index=bond,credit_spread=spread,real_income=s.real_income*(1+clamp((growth-.2*(inflation-4)-.12*policy.pit_shift-.04*(policy.vat-22)+.4*policy.pension_extra)/1200,-.05,.05)),unemployment=clamp(s.unemployment-.035*(growth-1)+.08*defaults,1,25),political_cb=clamp(s.political_cb+.35*(s.inflation-inflation)-.5*defaults-2*resolution,0,100),political_fin=clamp(s.political_fin+.2*growth-3*arrears,0,100),firms=tuple(firms),rate_lag=(*s.rate_lag[1:],rate),bank_resolution=resolution,banks=banks,systemic_crisis=resolution,tax_policy=policy,pending_reform=pending,debt_lots=new_lots,regions=regions,sfr_reserve=sfr_reserve,sfr_arrears=sfr_arrears,tax_base_index=flow['activity'],fiscal_plan_revenue=flow['plan']['revenue'],fiscal_plan_spending=flow['plan']['spending'],external=external,export_receivables=trade_close['receivables'])
    politics_input=s
    if lab is not None and hasattr(lab,'accountability'):
        politics_input=lab.accountability(s,new,board,events)
    inst,cb_cap,fin_cap,political_events=political_update(politics_input,new,fiscal,board,bill,rng_for(s,'office'))
    new=replace(new,institutions=inst,political_cb=cb_cap,political_fin=fin_cap)
    events.extend(political_events)
    ledger={'revenue':revenue,'spending':spending,'deficit':deficit,'fund_draw':draw,'net_issuance':issued,'cash_used':use_cash,'surplus_to_cash':surplus,'arrears':arrears,'bank_loss':bank_loss,'bond_loss':bond_loss,'events':events,'version':VERSION,'turn':new.turn}
    if sector_losses is not None: ledger['research_sector_losses']=sector_losses
    if auction_feedback is not None: ledger['research_auction_feedback']=auction_feedback
    if lab is not None and hasattr(lab,'market_risk'):
        ledger['research_market_risk']=lab.market_risk(s,new)
    levels,corp,market=daily_market(s,new,ledger,rng_for)
    new=replace(new,repo_outstanding=repo_result['outstanding'],repo_rate=repo_result['rate'],sector_indices=levels,corp_index=corp,stock_index=math.fsum(w*x for w,x in zip(WEIGHTS,levels)))
    ledger.update(auction=auction_result,repo=repo_result,market=market,fiscal=fiscal,politics=political_report(inst,cb_cap,fin_cap,board,bill),external={**asdict(external),'origin':'SIMULATED','trade':trade_close},corporate=firm_reports,banking={**bank_report,'balances':bank_balances(banks,liquidity,repo_result['outstanding']),'credit_supply':credit_supply(banks),'recap_proposed':proposed_recap,'recap_funded':actual_recap,'recap_cancelled':cancelled,'systemic_crisis':resolution})
    if macro_report is not None: ledger['research_macro']=macro_report
    return new,ledger


def encode(s): return json.dumps(asdict(s),ensure_ascii=False,sort_keys=True,allow_nan=False)
def decode(raw):
    d=json.loads(raw); d['firms']=tuple(Firm(**{**f,'maturities':tuple(f.get('maturities',()))}) for f in d['firms']); d['banks']=tuple(Bank(**b) for b in d.get('banks',())); d['tax_policy']=Tax(**d.get('tax_policy',{})); d['pending_reform']=Reform(**d['pending_reform']) if d.get('pending_reform') else None; d['debt_lots']=tuple(DebtLot(**x) for x in d.get('debt_lots',())); d['regions']=tuple(Region(**x) for x in d.get('regions',())); d['external']=External(**d.get('external',{})); d['institutions']=Institutions(**d.get('institutions',{})); d['rate_lag']=tuple(d['rate_lag']); d['sector_indices']=tuple(d.get('sector_indices',(100.,)*6)); return State(**d)
