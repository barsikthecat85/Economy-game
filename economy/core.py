"""Pure deterministic transition. Rates are percentage points; amounts RUB trillion.
No external IO, no global RNG. All future values are simulated, not forecasts.
"""
from dataclasses import dataclass, asdict, replace
from pathlib import Path
import hashlib, json, math, random

from .market_engine import auction, repo, daily_market, ruonia_target, WEIGHTS, SECTORS

from .credit import (Bank, initial_banks, initial_schedule, schedule, supplier_pressure, implied_grade, grade_move, GRADES, GRADE_SPREAD, firm_balance, bank_transition, credit_supply, recap_need, recapitalize, bank_balances)

VERSION = '0.3.0'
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


def start(seed=20261208):
    data=json.loads((Path(__file__).resolve().parents[1]/'data/start.json').read_text())
    obs=data['observed']; a=data['assumptions']
    firms=(Firm('Нефтегазовый сектор',6,1.3,2.4,.4,.55,.8), Firm('Металлургия',3,.5,.75,.45,.6,.35), Firm('Девелоперы',3,.24,.55,.75,.7), Firm('Транспорт',4,.3,.85,.55,.65), Firm('Розница',1.8,.22,.52,.45,.6), Firm('ВДО / малые компании',1,.065,.19,.8,.45))
    firms=tuple(replace(f,fixed_assets=f.debt*1.35,rating=implied_grade(f.debt,f.cash,f.ebitda,f.debt*.14/12,f.status)) for f in firms)
    return State(seed,0,banks=initial_banks(a['bank_capital'],a['bank_rwa']),**{k:obs[k]['value'] for k in ('rate','inflation','ruonia','usd','cny')},**a,firms=firms,rate_lag=(14.,)*6,fiscal_plan_revenue=obs['budget_revenue_plan_2027']['value'],fiscal_plan_spending=obs['budget_spending_plan_2027']['value'])


def rng_for(s, stream):
    key=f'{VERSION}:{s.seed}:{s.turn}:{stream}'.encode()
    return random.Random(int.from_bytes(hashlib.sha256(key).digest()[:8], 'big'))


def checked(x, lo, hi):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or not lo<=x<=hi: raise ValueError(f'Value outside [{lo}, {hi}]')


def validate(cb, fin):
    for x,lo,hi in [(cb.rate,1,35),(cb.liquidity,0,2),(cb.prudential,-1,1),(fin.spending_adjustment,-.4,.4),(fin.tax_adjustment,-2,2),(fin.fund_draw,0,.5),(fin.long_share,0,1),(fin.recap_budget,0,1)]: checked(x,lo,hi)


def npc(s, role):
    if role=='cb': return CB(clamp(s.rate+clamp(.20*(s.inflation-4)-.35*(s.rate-10),-.75,.75),1,35), .4 if s.bank_liquidity<1 else 0)
    if role=='fin': return Fin(-.1 if s.debt>45 else 0,0,min(s.fund,.2) if s.stress>.65 else 0,.35 if s.yield_10y>16 else .6,min(.5,recap_need(s.banks)) if s.systemic_crisis else 0)
    raise ValueError('role')


def advance(s, cb, fin):
    validate(cb,fin)
    events=[]
    r=rng_for(s,'external')
    # Correlated external risk; no tactical military modeling.
    war_delta=r.choices([-.12,0,.13],[.12,.73,.15])[0]
    war=clamp(s.war+war_delta,0,1)
    sanctions=clamp(s.sanctions+.3*war_delta+(.08 if r.random()<.10+.15*war else -.015),0,1)
    oil=clamp(s.oil*math.exp(r.gauss(0,.045)+.04*war_delta),25,150)
    if war_delta: events.append({'type':'geopolitics','war_delta':war_delta,'fictional':True})
    # Institutional approvals: proposals not automatic commands.
    vote=rng_for(s,'institutions')
    rate=cb.rate if abs(cb.rate-s.rate)<=1 or vote.random()<clamp(.5+s.political_cb/200-.08*abs(cb.rate-s.rate),.1,.9) else s.rate
    if rate!=cb.rate: events.append({'type':'board_reject'})
    approved=vote.random()<clamp(.25+s.political_fin/130-.35*war,.1,.95)
    spend_adj=fin.spending_adjustment if approved else 0
    tax=fin.tax_adjustment if approved else 0
    if not approved and (fin.spending_adjustment or fin.tax_adjustment): events.append({'type':'budget_reject'})
    stress=clamp(.8*s.stress+.2*(.5*war+.5*sanctions)+.025*max(0,rate-14),0,1)
    usd=s.usd*math.exp(clamp(-.004*(rate-s.rate)-.18*math.log(oil/s.oil)+.10*(sanctions-s.sanctions)+.06*war_delta+r.gauss(0,.018),-.25,.25))
    lagged=sum(s.rate_lag)/len(s.rate_lag)
    growth=clamp(.88*s.gdp_growth+.12*(2.2-.45*(lagged-s.expectations-2)-2*stress+4*spend_adj)-.4*max(0,war_delta),-15,12)
    exp=clamp(.88*s.expectations+.12*s.inflation+.6*war_delta,1,40)
    inflation=clamp(.90*s.inflation+.10*(4+.55*(exp-4)-.40*(lagged-exp-2)+.55*growth)+8*math.log(usd/s.usd)+.5*tax, -5,60)
    y2=clamp(.65*s.yield_2y+.35*(rate+1.5*stress),.5,50)
    y10=clamp(.8*s.yield_10y+.2*(exp+3+3*stress+.025*s.debt),.5,50)
    spread=clamp(.75*s.credit_spread+.25*(2+5*stress+max(0,-growth)+max(0,12-100*s.bank_capital/s.bank_rwa)),.5,35)
    # Debt service, maturity and rollover: losses recognized once on default.
    firms=[]; bank_loss=0; bond_loss=0; defaults=0; default_losses=[]; firm_reports=[]
    supply=credit_supply(s.banks)
    for f in s.firms:
        fr=rng_for(s,'firm:'+f.name)
        pressure=supplier_pressure(f,s.firms)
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
        ebitda=max(.001,f.ebitda*(1+.004*growth+.3*f.oil_sensitivity*math.log(oil/s.oil)-.04*pressure+fr.gauss(0,.025)))
        interest=f.debt*(f.floating*(rate+spread*GRADE_SPREAD[GRADES.index(f.rating)])+(1-f.floating)*12)/1200
        maturities=schedule(f); maturity=maturities[0]
        cover=ebitda/12/max(.000001,interest)
        rollover=clamp((.92-.38*stress-.12*max(0,1.5-cover)-.025*max(0,rate-12)-.08*cb.prudential-.25*pressure+fr.gauss(0,.07))*supply,0,1)
        refinancing=maturity*rollover
        operating_cash=ebitda/12*.7*(1-pressure)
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
        if status=='technical': events.append({'type':'technical_default','firm':f.name,'fictional':True})
        if status=='default':
            defaults+=1; loss=.55*debt; bl=loss*f.bank_share; bank_loss+=bl; bond_loss+=loss*(1-f.bank_share)
            default_losses.append((f.name,bl))
            events.append({'type':'default','firm':f.name,'loss':loss,'fictional':True})
        rating=grade_move(f.rating,implied_grade(debt,cash,ebitda,interest,status),status)
        if rating!=f.rating: events.append({'type':'rating_migration','firm':f.name,'from':f.rating,'to':rating,'fictional':True})
        g=replace(f,debt=debt,cash=cash,ebitda=ebitda,status=status,missed=missed,missed_principal=missed_principal,distress_months=(f.distress_months+1 if status!='active' else 0),maturities=tuple(future),rating=rating)
        firms.append(g)
        firm_reports.append({'firm':f.name,'balance':firm_balance(g),'opening_cash':f.cash,'operating_cash':operating_cash,'interest_due':interest_due,'principal_due':principal_due,'refinancing':refinancing,'principal_paid':paid_principal,'unpaid':missed,'supplier_pressure':pressure})
    stress=clamp(stress+.07*defaults,0,1)
    growth=clamp(growth-.25*defaults,-15,12)
    operating_profit=.08-.0015*max(0,rate-10)*s.bank_rwa/12
    rwa=max(1,s.bank_rwa*(1+.001*growth-.002*cb.prudential))
    free_liquidity=max(0,s.bank_liquidity*.92-.3*defaults-.3*max(0,stress-s.stress))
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
    # Cash identity: new deficit funded by fund, net debt and cash, else arrears.
    revenue=max(0,s.fiscal_plan_revenue/12*(1+.015*growth+.20*(oil/60-1)+.012*tax))
    spending=max(0,s.fiscal_plan_spending/12+spend_adj+.3*(war-.65)+s.debt*(.4*y2+.6*y10-14)/1200)
    proposed_recap=min(fin.recap_budget,recap_need(banks)) if approved else 0
    spending+=proposed_recap
    deficit=spending-revenue
    required=max(0,deficit+s.arrears)
    draw=min(fin.fund_draw,s.fund,required)
    auction_result=auction(max(0,required-draw),fin.long_share,stress,y2,y10,liquidity,rng_for(s,'auction'))
    issued=auction_result['accepted']
    use_cash=min(s.cash,max(0,required-draw-issued))
    arrears=max(0,required-draw-issued-use_cash)
    surplus=max(0,-deficit-s.arrears)
    # Ordinary fiscal obligations senior to recap: cancel unfunded proposed support.
    cancelled=min(proposed_recap,arrears); funded_recap=proposed_recap-cancelled
    spending-=cancelled; deficit-=cancelled; arrears-=cancelled
    banks,recap_events,actual_recap=recapitalize(banks,funded_recap); events.extend(recap_events)
    capital=math.fsum(b.equity for b in banks)
    resolution=capital/rwa<.08 or credit_supply(banks)<.65
    if arrears>0: events.append({'type':'fiscal_arrears','amount':arrears})
    stock=s.stock_index  # replaced by fixed-weight sector closes below
    bond=max(.1,s.bond_index*(1-4*(y10-s.yield_10y)/100+y10/1200))
    new=replace(s,turn=s.turn+1,rate=rate,inflation=inflation,ruonia=ruonia,usd=usd,cny=s.cny*usd/s.usd,gdp_growth=growth,expectations=exp,oil=oil,stress=stress,war=war,sanctions=sanctions,bank_capital=capital,bank_rwa=rwa,bank_liquidity=liquidity,debt=s.debt+issued,fund=s.fund-draw,cash=s.cash-use_cash+surplus,arrears=arrears,cumulative_deficit=s.cumulative_deficit+deficit,cumulative_credit_loss=s.cumulative_credit_loss+bank_loss,cumulative_bond_loss=s.cumulative_bond_loss+bond_loss,yield_2y=y2,yield_10y=y10,stock_index=stock,bond_index=bond,credit_spread=spread,real_income=s.real_income*(1+clamp((growth-.2*(inflation-4))/1200,-.05,.05)),unemployment=clamp(s.unemployment-.035*(growth-1)+.08*defaults,1,25),political_cb=clamp(s.political_cb+.35*(s.inflation-inflation)-.5*defaults-2*resolution,0,100),political_fin=clamp(s.political_fin+.2*growth-3*arrears,0,100),firms=tuple(firms),rate_lag=(*s.rate_lag[1:],rate),bank_resolution=resolution,banks=banks,systemic_crisis=resolution)
    ledger={'revenue':revenue,'spending':spending,'deficit':deficit,'fund_draw':draw,'net_issuance':issued,'cash_used':use_cash,'surplus_to_cash':surplus,'arrears':arrears,'bank_loss':bank_loss,'bond_loss':bond_loss,'events':events,'version':VERSION,'turn':new.turn}
    levels,corp,market=daily_market(s,new,ledger,rng_for)
    new=replace(new,repo_outstanding=repo_result['outstanding'],repo_rate=repo_result['rate'],sector_indices=levels,corp_index=corp,stock_index=math.fsum(w*x for w,x in zip(WEIGHTS,levels)))
    ledger.update(auction=auction_result,repo=repo_result,market=market,corporate=firm_reports,banking={**bank_report,'balances':bank_balances(banks,liquidity,repo_result['outstanding']),'credit_supply':credit_supply(banks),'recap_proposed':proposed_recap,'recap_funded':actual_recap,'recap_cancelled':cancelled,'systemic_crisis':resolution})
    return new,ledger


def encode(s): return json.dumps(asdict(s),ensure_ascii=False,sort_keys=True,allow_nan=False)
def decode(raw):
    d=json.loads(raw); d['firms']=tuple(Firm(**{**f,'maturities':tuple(f.get('maturities',()))}) for f in d['firms']); d['banks']=tuple(Bank(**b) for b in d.get('banks',())); d['rate_lag']=tuple(d['rate_lag']); d['sector_indices']=tuple(d.get('sector_indices',(100.,)*6)); return State(**d)
