"""Opt-in structural research candidate. Never used by production or replay-v1.

All coefficients are explicit sensitivity assumptions, not estimated Russian
elasticities. Same exogenous engine, no target fitting or guaranteed growth.
"""
from dataclasses import dataclass,field,replace
from math import fsum,log,isfinite
from .game14 import AdvisorSession
from .game13 import AgentSession,AgentLab
from .core import CB,Fin,advance,npc,clamp,GRADES,GRADE_SPREAD
from .credit import schedule,firm_balance
from .structural16_4b import FirmCapital,Equity

VERSION='0.12.0-structural-experimental'
@dataclass(frozen=True)
class Assumptions:
    max_monthly_capex:float=.012
    depreciation_annual:float=.06
    install_months:int=3
    elasticity:float=.30
    represented_output_share:float=.25
    existing_equity_listing:bool=True
    enabled:bool=True
    def __post_init__(self):
        for v in (self.max_monthly_capex,self.depreciation_annual,self.elasticity,self.represented_output_share):
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not isfinite(v) or not 0<=v<=1:raise ValueError('invalid structural assumption')
        if type(self.install_months) is not int or not 1<=self.install_months<=24:raise ValueError('installation lag')
        if type(self.enabled) is not bool or type(self.existing_equity_listing) is not bool:raise ValueError('variant flag')

def invest_month(f,queue,turn,rate,spread,stress,params):
    """Beginning-of-month capital decision; booked cash goes to supplier sleeve.

    Firm fixed_assets includes WIP at book cost, EBITDA capacity uses installed
    assets only. No credit creation, no immediate demand multiplier, no GDP
    from a financial transfer. Existing debt-service buffer is conservative
    but not a promise of future solvency. Failed firms cannot invest.
    """
    wip=fsum(amount for due,amount in queue)
    if wip>f.fixed_assets+1e-8:raise AssertionError('WIP exceeds assets')
    installed=max(0.,f.fixed_assets-wip)
    if f.status!='active':
        return f,list(queue),dict(paid=0.,commissioned=0.,depreciation=0.,opening_installed=installed,closing_installed=installed,opening_wip=wip,closing_wip=wip,supplier_cash=0.)
    ledger=FirmCapital(f.cash,installed,0.,wip)
    ledger,commissioned=ledger.commission(fsum(a for due,a in queue if due<=turn))
    remaining=[(due,a) for due,a in queue if due>turn]
    ledger,depreciation=ledger.depreciate(params.depreciation_annual/12)
    # Operating return is EBITDA/assets, not a DCF or measured marginal return.
    # Higher risk and financing costs discourage discretionary spending even
    # when existing liquidity can fund it. No investment when return < hurdle.
    hurdle=(rate+spread*GRADE_SPREAD[GRADES.index(f.rating)])/100
    operating_return=f.ebitda/max(f.fixed_assets,1e-9)
    appetite=clamp((operating_return-hurdle-.08*stress)/.10,0.,1.)
    capacity=ledger.productive_assets*params.max_monthly_capex
    request=capacity*appetite
    interest=f.debt*(f.floating*(rate+spread*GRADE_SPREAD[GRADES.index(f.rating)])+(1-f.floating)*12)/1200
    buffer=fsum(schedule(f)[:1])+f.missed+interest
    ledger,trade=ledger.invest(request,buffer,capacity,0.)
    paid=trade['paid']
    if paid:remaining.append((turn+params.install_months,paid))
    assert abs(f.cash-ledger.cash-ledger.supplier_cash)<1e-8
    assert abs(f.fixed_assets+paid-depreciation-ledger.productive_assets-ledger.work_in_progress)<1e-8
    assert abs(fsum(a for _,a in remaining)-ledger.work_in_progress)<1e-8
    # Installed capital changes operating capacity only on commissioning /
    # depreciation, not when money is transferred. Demand and other shocks
    # still apply through the unchanged monthly corporate transition.
    multiplier=(ledger.productive_assets/installed)**params.elasticity if installed>1e-9 else 1.
    n=replace(f,cash=ledger.cash,fixed_assets=ledger.productive_assets+ledger.work_in_progress,
              ebitda=max(.001,f.ebitda*multiplier))
    return n,remaining,dict(paid=paid,commissioned=commissioned,depreciation=depreciation,
        opening_installed=installed,closing_installed=ledger.productive_assets,
        opening_wip=wip,closing_wip=ledger.work_in_progress,supplier_cash=ledger.supplier_cash)

@dataclass(frozen=True)
class StructuralLab(AgentLab):
    capital_impulse:float=0.
    def macro(self,*args,**kwargs):
        stress,usd,growth,expectations,cpi,report=super().macro(*args,**kwargs)
        # Same partial adjustment (0.12) as original potential growth model.
        # Excludes any automatic demand effect from spending itself.
        contribution=.12*self.capital_impulse
        actual=clamp(growth+contribution,-15,12)-growth
        report.update(structural_capital_impulse_pp=self.capital_impulse,
                      structural_growth_contribution_pp=actual)
        return stress,usd,growth+actual,expectations,cpi,report

HELP={
'capex_paid':'Оплаченные инвестиции за месяц, трлн ₽. Уменьшают денежные средства предприятия; поставщик получает оплату. Не включают обещанные или неоплаченные проекты.',
'capital_commissioned':'Введённые мощности за месяц, трлн ₽ по условной балансовой стоимости. Ранее оплаченные работы становятся производительным капиталом после лага.',
'capital_depreciation':'Износ производительного капитала за месяц, трлн ₽. Не денежный платёж.',
'installed_capital':'Производительный капитал модельных предприятий, трлн ₽. Не весь капитал экономики.',
'work_in_progress':'Оплаченные, но ещё не введённые мощности, трлн ₽. Не увеличивают текущую производственную способность.',
'capital_growth_contribution':'Условный вклад изменения производительного капитала в темп роста, п.п. Параметры чувствительности не оценены статистически.',
'listing_existing_value':'Стоимость ранее существовавших акций, впервые включённых в листинг, трлн ₽. Условная оценка по положительному балансовому капиталу на момент допуска, не новые деньги компании.',
'listing_existing_shares':'Количество существующих условных акций, включённых в листинг; не первичная эмиссия.',
'primary_proceeds_month':'Фактические средства первичных размещений за месяц, трлн ₽; не стоимость существующих акций.',
}

@dataclass
class StructuralSession(AdvisorSession):
    assumptions:Assumptions=field(default_factory=Assumptions)
    capital_queue:dict=field(default_factory=dict,repr=False)
    supplier_receipts:float=0.
    listing_existing_shares:float=0.
    listing_existing_value:float=0.
    listing_records:list=field(default_factory=list,repr=False)
    capital_impulse:float=0.
    reported_issues:float=0.
    reported_listing_value:float=0.
    reported_listing_shares:float=0.

    @classmethod
    def create(cls,seed=20261208,scenario='baseline',assumptions=None):
        x=super().create(seed,scenario)
        if assumptions is not None:
            if type(assumptions) is not Assumptions:raise ValueError('assumptions')
            x.assumptions=assumptions
        return x

    def _execute(self,r,d):
        # Admission remains conditional on all pre-existing IPO execution
        # constraints. Existing ownership recognition is separate from cash.
        f=next((f for f in self.state.firms if f.name==r['target']),None) if r['kind']=='ipo' else None
        super()._execute(r,d)
        if not (self.assumptions.enabled and self.assumptions.existing_equity_listing and f is not None and r.get('actual',0)>0):return
        price=r['issue_price'];book=max(0.,firm_balance(f)['equity'])
        # Provisional book-value admission: market calibration still required.
        q=book/price
        before=self.settlement.cash;before_pending=self.pending_issuer_cash[f.name]
        e=Equity(q,False,q,0.,f.cash,before).admit(consent=True,eligible=True)
        self.settlement.passive[f.name]=self.settlement.passive.get(f.name,0.)+e.passive_shares
        self.listing_existing_shares+=q;self.listing_existing_value+=book
        self.listing_records.append({'date':d.isoformat(),'issuer':f.name,'existing_shares':q,'book_value_proxy':book,'primary_proceeds':r['actual']})
        self._sync()
        assert abs(self.settlement.cash-before)<1e-9 and self.pending_issuer_cash[f.name]==before_pending
        self.settlement.check(self.capitalization.quantities)

    def _make_lab(self):
        if not self.assumptions.enabled:return super()._make_lab()
        base=AgentSession._make_lab(self)
        lab=StructuralLab(**vars(base),capital_impulse=self.capital_impulse)
        # Same counterfactual definition as GAME-14, conditional on capital
        # decisions and other completed transactions; no mutation or rebooking.
        s=self.state;cb=self._monthly_cb(s)
        fin=npc(s,'fin') if s.institutions.fin_departed else self.fin_proposal
        alt=replace(lab,announced_rate=s.rate,board_record=None)
        a,la=advance(s,CB(s.rate,cb.liquidity,cb.prudential),fin,lab=alt)
        b,lb=advance(s,cb,Fin(long_share=fin.long_share),lab=lab)
        self.comparison={'hold_rate':self._metrics(a,la),'neutral_fiscal':self._metrics(b,lb)}
        return lab

    def _close_month(self):
        p=self.assumptions
        if not p.enabled:
            super()._close_month()
            return
        s=self.state;firms=[];flows=[]
        # Prior liquid company cash only. Current pending issuance is applied
        # by unchanged authority layer later; available to invest next month.
        for f in s.firms:
            n,q,row=invest_month(f,self.capital_queue.get(f.name,[]),s.turn,self.announced_rate,s.credit_spread,s.stress,p)
            firms.append(n);self.capital_queue[f.name]=q;flows.append(row)
        total=lambda k:fsum(v[k] for v in flows)
        self.supplier_receipts+=total('supplier_cash')
        k0=total('opening_installed');k1=total('closing_installed')
        self.capital_impulse=1200*p.elasticity*p.represented_output_share*log(k1/k0) if k0>0 and k1>0 else 0.
        self.state=replace(s,firms=tuple(firms))
        super()._close_month()
        n,l=self.closed_months[-1]
        summary={'capex_paid':total('paid'),'capital_commissioned':total('commissioned'),
                 'capital_depreciation':total('depreciation'),'installed_capital':k1,
                 'work_in_progress':total('closing_wip'),
                 'capital_growth_contribution':l['research_macro']['structural_growth_contribution_pp'],
                 'listing_existing_value':self.listing_existing_value-self.reported_listing_value,
                 'listing_existing_shares':self.listing_existing_shares-self.reported_listing_shares,
                 'primary_proceeds_month':self.issued_proceeds-self.reported_issues}
        self.reported_listing_value=self.listing_existing_value;self.reported_listing_shares=self.listing_existing_shares;self.reported_issues=self.issued_proceeds
        l['version']=VERSION;l['structural']=summary
        # Publication follows the existing bank/corporate report lag.
        period=l['calendar']['period']
        due=next(r['due'] for r in self.publications if r['kind']=='bank_capital_ratio' and r['period']==period)
        self._publish('structural_capital',period,due,summary.copy())
        self._fix_cap(l['capitalization'])
        for r in self.publications:
            if r['kind']=='market_capitalization' and r['period']==period:self._fix_cap(r['value'])

    @staticmethod
    def _fix_cap(cap):
        cap.update(shares_fixed=False,note='Synthetic sector prices and shares; existing equity admission separately recognized; GDP remains annualized CPI proxy.')

    def view(self):
        v=super().view()
        if not self.assumptions.enabled:return v
        v['version']=VERSION;self._fix_cap(v['capitalization'])
        reports=[p for p in v['publications'] if p['kind']=='structural_capital']
        v['structural']=reports[-1] if reports else None
        v['context_help']['metrics'].update({k:{'help':t,'info_icon':'info'} for k,t in HELP.items()})
        return v
