"""Offline research session. No web routes, storage changes or real operations."""
from dataclasses import dataclass,field,replace
from datetime import timedelta
from math import fsum
from .core import CB,Fin,clamp
from .calendar_lab import CBAction,FinAction,START,rng
from .game11 import EventSession,EventMarketLab
from .facilities12 import Facilities
from .authority12 import Order,TOOLS,validate_order,help_catalog
from .corporate_lab import sector
from .market_feedback11 import Capitalization
from .market_engine import SECTORS,WEIGHTS

VERSION='0.9.0-authority-research'
STAFF_LIMIT=6
SECTOR_MAP=dict(zip(('Нефтегазовый сектор','Металлургия','Девелоперы','Транспорт','Розница'),SECTORS[:5]))

@dataclass
class IssuanceCapitalization(Capitalization):
    def view(self,prices):
        result=super().view(prices)
        result.update(shares_fixed=False,note='Synthetic sector prices and quantities; primary issues included; annual GDP proxy, not trailing official GDP')
        return result

@dataclass(frozen=True)
class AuthorityLab(EventMarketLab):
    facility_income:float=0.
    guidance_shift:float=0.
    def bank_income(self,s,rate,growth,stress):
        return super().bank_income(s,rate,growth,stress)+self.facility_income
    def macro(self,*args,**kwargs):
        stress,usd,growth,expectations,cpi,report=super().macro(*args,**kwargs)
        report['guidance_expectation_shift_pp']=self.guidance_shift
        return stress,usd,growth,clamp(expectations+self.guidance_shift,1,40),cpi,report

@dataclass
class AuthoritySession(EventSession):
    capitalization:IssuanceCapitalization=field(default_factory=IssuanceCapitalization)
    facilities:Facilities=field(default_factory=lambda:Facilities(0.))
    orders:list=field(default_factory=list)
    staff:dict=field(default_factory=dict,repr=False)
    inspection_reports:dict=field(default_factory=dict)
    guidance_shift:float=0.
    investor_cash:float=2.
    issued_proceeds:float=0.
    pending_issuer_cash:dict=field(default_factory=dict)
    listed:set=field(default_factory=set)
    new_shares:float=0.
    total_return_index:float=100.
    facility_cursor:int=0
    facility_open_cash:float=0.

    @classmethod
    def create(cls,seed=20261208,scenario='baseline'):
        x=super().create(seed,scenario)
        x.facilities.cash=x.state.bank_liquidity
        x.facility_open_cash=x.facilities.cash
        x.listed={f.name for f in x.state.firms if sector(f) in SECTOR_MAP and f.name.endswith(('borrower-A','borrower-B'))}
        return x
    def instrument_catalog(self):return TOOLS
    def staff_remaining(self,role):
        return STAFF_LIMIT-self.staff.get((role,(self.day-START).days//7),0)
    def boundary(self):
        end=super().boundary()
        dates=[r['due'] for r in self.orders if r['status']=='PENDING']+[x.due for x in self.facilities.repos+self.facilities.deposits]
        return min([end]+[d for d in dates if self.day<d<end])
    def step(self,cb=CBAction(),fin=FinAction(),*,orders=()):
        # Validate all requests before touching any queue or consuming staff.
        self._validate(cb,fin)
        if cb.repo_request not in (None,0) or cb.prudential is not None:
            raise ValueError('use daily repo or reviewed prudential instrument')
        if type(orders) not in (tuple,list) or len(orders)>8:raise ValueError('invalid order batch')
        spent={'cb':0,'fin':0};seen=set();prepared=[]
        bank_names={b.name for b in self.state.banks};firm_names={f.name for f in self.state.firms if sector(f) in SECTOR_MAP}
        for o in orders:
            t=validate_order(o,bank_names,firm_names,self.instrument_catalog())
            if (o.role=='cb' and self.state.institutions.cb_departed) or (o.role=='fin' and self.state.institutions.fin_departed):raise ValueError('office departed')
            key=(o.kind,o.target)
            if key in seen or any((r['kind'],r['target'])==key and r['status']=='PENDING' for r in self.orders):raise ValueError('duplicate pending order')
            seen.add(key);spent[o.role]+=t.cost;prepared.append((o,t))
        if cb.inspect is not None:spent['cb']+=1
        if any(spent[r]>self.staff_remaining(r) for r in spent):raise ValueError('staff capacity exceeded')
        for role,n in spent.items():
            key=(role,(self.day-START).days//7);self.staff[key]=self.staff.get(key,0)+n
        for o,t in prepared:
            self.orders.append(dict(id=len(self.orders)+1,role=o.role,kind=o.kind,target=o.target,amount=float(o.amount),
                submitted=self.day,due=self.day+timedelta(days=t.delay),status='PENDING'))
        return super().step(cb,fin)
    def _execute(self,r,d):
        k=r['kind'];a=r['amount'];target=r['target'];status='EXECUTED';actual=a
        # A queued proposal does not survive loss of the proposing office.
        if (r['role']=='cb' and self.state.institutions.cb_departed) or (r['role']=='fin' and self.state.institutions.fin_departed):
            r.update(status='REJECTED',reason='office departed',actual=0.,executed=d.isoformat());return
        if k=='repo7':
            actual=self.facilities.advance_repo(d,a,self.announced_rate+.1,self.state)
        elif k=='deposit1':
            actual=self.facilities.place_deposit(d,a,self.announced_rate-1)
        elif k=='guidance':
            self.guidance_shift=clamp(self.guidance_shift-.10*a,-.30,.30)
            self._reaction('yield',-.35*a)
            consistency=(self.state.inflation<=6 or a>=0)
            self.society.trust_cb=clamp(self.society.trust_cb+(.4 if consistency else -.6),0,100)
        elif k=='haircut':self.facilities.haircut=a
        elif k=='reserve_buffer':self.facilities.reserve_floor=a
        elif k=='prudential_review':self.prudential=a
        elif k=='bank_inspection':
            b=next(b for b in self.state.banks if b.name==target)
            self.inspection_reports[target]={'date':d.isoformat(),'period_turn':self.state.turn,'capital_ratio_pct':100*b.equity/b.rwa,'condition':b.status}
        elif k in ('bank_prescription','resolution_referral'):
            report=self.inspection_reports.get(target)
            b=next(b for b in self.state.banks if b.name==target)
            if not report or (d-date_from(report['date'])).days>60 or b.status=='active' and b.equity/b.rwa>=.09:
                status='REJECTED';actual=0.;r['reason']='no current adverse supervisory evidence'
            elif k=='bank_prescription':self.prudential=max(self.prudential,.25)
            else:status='REFERRED';actual=0.
        elif k=='infrastructure_review':
            self.society.trust_cb=clamp(self.society.trust_cb+.3,0,100)
        elif k in ('debt_mix','reserve_plan','budget_plan','recap_plan'):
            fieldname={'debt_mix':'long_share','reserve_plan':'fund_draw','budget_plan':'spending_adjustment','recap_plan':'recap_budget'}[k]
            self.fin_proposal=replace(self.fin_proposal,**{fieldname:a});status='MONTHLY_PROPOSAL'
        elif k in ('ipo','spo'):
            f=next(f for f in self.state.firms if f.name==target)
            eligible=f.status=='active' and f.rating in ('AAA','AA','A','BBB','BB') and ((target in self.listed)==(k=='spo'))
            consent=rng(self.state.seed,d,'issuer-consent:'+target).random()<.75
            demand=clamp((self.society.risk_appetite-25)/35,0,1)
            actual=min(a,self.investor_cash,a*demand) if eligible and consent else 0.
            if actual>1e-12:
                i=SECTORS.index(SECTOR_MAP[sector(f)]);price=self.state.sector_indices[i]
                qty=actual/price
                q=list(self.capitalization.quantities);q[i]+=qty;self.capitalization.quantities=tuple(q)
                self.new_shares+=qty;self.investor_cash-=actual;self.issued_proceeds+=actual
                self.pending_issuer_cash[target]=self.pending_issuer_cash.get(target,0.)+actual
                self.listed.add(target);r.update(issue_price=price,shares=qty)
            else:r['reason']='issuer eligibility, voluntary consent, demand or cash constraint'
        if k in ('repo7','deposit1','ipo','spo'):
            if actual<=1e-12:status='REJECTED'
            elif actual+1e-12<a:status='PARTIAL'
        r.update(status=status,actual=actual,executed=d.isoformat())
    def _process_day(self,d):
        self.facilities.settle(d)
        for r in self.orders:
            if r['status']=='PENDING' and r['due']<=d:self._execute(r,d)
        self.facilities.accrue(d)
        super()._process_day(d)
    def _monthly_cb(self,s):
        # No legacy repo issuance, including after player departure.
        return CB(self.announced_rate,0,self.prudential)
    def _make_lab(self):
        return AuthorityLab(self.scenario,self.announced_rate,self.board_record,self.fx_shock,self.stress_shock,
            self.risk_shift,tuple(self.sector_news),self.society.public_confidence,self.society.risk_appetite,
            self.society.trust_cb,self.society.trust_fin,self.facilities.period_income,self.guidance_shift)
    def _close_month(self):
        s=self.state
        package=self.fin_proposal
        proposals=[r for r in self.orders if r['status']=='MONTHLY_PROPOSAL']
        cash_applied=fsum(self.pending_issuer_cash.values())
        firms=tuple(replace(f,cash=f.cash+self.pending_issuer_cash.get(f.name,0.)) for f in s.firms)
        self.pending_issuer_cash.clear()
        if s.repo_outstanding>1e-10:raise AssertionError('legacy repo must not coexist')
        before=self.facilities.cash
        self.state=replace(s,bank_liquidity=before,firms=firms)
        super()._close_month()
        n,l=self.closed_months[-1]
        fields={'debt_mix':'long_share','reserve_plan':'fund_draw','budget_plan':'spending_adjustment','recap_plan':'recap_budget'}
        latest={r['kind']:r['id'] for r in proposals}
        for r in proposals:
            if latest[r['kind']]!=r['id'] or s.institutions.fin_departed or getattr(package,fields[r['kind']])!=r['amount']:
                r['status']='SUPERSEDED'
            else:
                r['status']='PACKAGE_APPROVED' if l['politics']['fiscal_bill']['approved'] else 'PACKAGE_REJECTED'
            r['package_period']=l['calendar']['period']
        dividends=fsum(w*l['market']['dividends_index_points'][k] for w,k in zip(WEIGHTS,SECTORS))
        self.total_return_index*=(n.stock_index+dividends)/s.stock_index
        residual=self.facilities.reconcile(n.bank_liquidity)
        l['version']=VERSION;l['authority']={
            'facility_cash_open':self.facility_open_cash,'facility_cash_close':self.facilities.cash,
            'monthly_liquidity_residual':residual,'issuer_cash_applied':cash_applied,
            'facility_transactions':self.facilities.log[self.facility_cursor:],'total_return_index':self.total_return_index}
        self.facility_cursor=len(self.facilities.log);self.facility_open_cash=self.facilities.cash;self.guidance_shift=0.
    def view(self):
        v=super().view()
        orders=[{**r,'due':r['due'].isoformat(),'submitted':r['submitted'].isoformat()} for r in self.orders[-30:]]
        v['authority']={'facilities':self.facilities.view(self.state,self.day),'staff_remaining':{r:self.staff_remaining(r) for r in ('cb','fin')},
            'pending_orders':orders,'disclosure_report':{k:dict(r) for k,r in self.inspection_reports.items()},
            'investor_cash':self.investor_cash,'issued_proceeds':self.issued_proceeds,'pending_issuer_cash':fsum(self.pending_issuer_cash.values()),
            'new_shares':self.new_shares,'listed_count':len(self.listed),'total_return_index':self.total_return_index}
        v['context_help']=help_catalog()
        v['version']=VERSION
        return v

def date_from(s):
    from datetime import date
    return date.fromisoformat(s)
