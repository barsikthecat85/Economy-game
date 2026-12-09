"""GAME-17: opt-in integrated research candidate, separate from legacy and replay-v1.

All economic sensitivities are illustrative hypotheses. Scoped cash sleeves are
not national accounts. No production imports, DB, migration or saved games.
"""
from dataclasses import dataclass,field,replace
from math import fsum,isfinite,log,exp
from datetime import timedelta
from .core import CB,Fin,advance,npc,clamp
from .game13 import AgentSession
from .settlement13 import Settlement,sector_key
from .market_engine import SECTORS
from .market_feedback11 import OPENING_GDP
from .structural16_4b import HouseholdBank,NominalQuarter,trailing_gdp,enterprise_equity
from .supply_session16 import SupplySession,SupplyLab
from .supply16_4d import SupplyParameters

VERSION='0.14.0-integrated-experimental'
SECTOR_EXPOSURES={'oil_gas':(.2,.3,.4,.4),'metals':(.3,.2,.6,.4),
                  'developers':(.2,.2,.3,.4),'transport':(.7,.3,.2,.6),'retail':(.2,.4,.2,.5)}
# Aggregate input exposure assumptions, not physical network or asset data.

@dataclass(frozen=True)
class Parameters:
    enabled:bool=True
    deposit_open:float=.6
    supplier_wage_share:float=.20
    wage_saving_share:float=.15
    allocation_speed:float=.15
    liquidity_floor:float=.25
    valuation_speed:float=.04
    recovery_share:float=.5
    def __post_init__(self):
        if type(self.enabled) is not bool:raise ValueError('enabled flag')
        for k,v in vars(self).items():
            if k=='enabled':continue
            if type(v) not in (int,float) or not isfinite(v) or not 0<=v<=1:raise ValueError(k)

@dataclass
class LinkedSettlement(Settlement):
    deposits:float=.6
    withdrawals:float=0.
    deposit_inflows:float=0.
    new_savings:float=0.
    opening_deposits:float=.6
    def check(self,quantities):
        assert self.deposits>=-1e-9
        assert abs(self.deposits-self.opening_deposits-self.deposit_inflows+self.withdrawals)<1e-8
        assert all(isfinite(a.cash) and a.cash>=-1e-9 and all(q>=-1e-9 and isfinite(q) for q in a.equity.values()) for a in self.accounts.values())
        assert all(abs(a-b)<1e-8 for a,b in zip(self.quantities(),quantities))
        expected=2+self.new_savings+self.withdrawals-self.deposit_inflows-self.total_primary-self.total_ofz-self.total_bank_capital+self.total_coupon+self.total_redemption
        assert abs(self.cash-expected)<1e-8
        assert abs(self.escrow+self.prepaid-self.gross)<1e-8
    def transfer(self,bank_cash,desired_share,speed,floor,availability):
        # Only the tracked retail liquid slice is reallocated; existing stock
        # and bond positions not liquidated by fiat. Digital friction limits
        # today's completed transfers, not the underlying ownership.
        a=self.accounts['retail']
        desired=clamp(desired_share,0,1)*(self.deposits+a.cash)
        request=(desired-self.deposits)*speed
        offered=request*clamp(availability,0,1)
        if offered>=0:
            paid=min(offered,a.cash)
            a.cash-=paid;bank_cash+=paid;self.deposits+=paid;self.deposit_inflows+=paid
            signed=paid
        else:
            ledger,paid=HouseholdBank(self.deposits,bank_cash,a.cash).withdraw_for_investment(-offered,floor)
            self.deposits=ledger.deposit;bank_cash=ledger.bank_cash;a.cash=ledger.investor_cash
            self.withdrawals+=paid;signed=-paid
        return bank_cash,signed,abs(request-offered),abs(offered-signed)

@dataclass
class QuarterlyGDP:
    # Equal-flow prehistory is a synthetic opening anchor; not Rosstat history.
    real_level:float=OPENING_GDP/12
    deflator:float=1.
    months:list=field(default_factory=lambda:[(OPENING_GDP/12,1.)]*2)
    quarters:list=field(default_factory=lambda:[NominalQuarter(2025,4,OPENING_GDP/4,1.)]+[NominalQuarter(2026,q,OPENING_GDP/4,1.) for q in (1,2,3)])
    def close(self,n,year,month,oil_before):
        self.real_level*=exp(log(1+n.gdp_growth/100)/12)
        # Separate illustrative output-price proxy, not CPI itself; a bounded
        # commodity terms-of-trade component is applied on price change only.
        self.deflator*=exp(.85*log(1+n.inflation/100)/12+.15*clamp(log(n.oil/oil_before),-.15,.15))
        self.months.append((self.real_level,self.deflator))
        if month%3:return None
        assert len(self.months)==3
        real=fsum(x for x,_ in self.months);nominal=fsum(x*d for x,d in self.months)
        q=NominalQuarter(year,month//3,real,nominal/real)
        self.quarters.append(q);self.months.clear()
        self.quarters=self.quarters[-4:]
        return {'real_quarter_trn':real,'nominal_quarter_trn':nominal,
                'output_deflator_index':q.deflator,'trailing_nominal_gdp_trn':trailing_gdp(self.quarters)}

def fundamental(f,state):
    # Approximate recurring unlevered cash flow net of maintenance investment.
    # No assumed terminal expansion from target. Unprofitable or insolvent
    # issuers get no DCF anchor; zero is distinct from missing.
    if f.status!='active':return None
    depreciation=.06*f.fixed_assets
    fcf=max(0.,f.ebitda-depreciation)*(1-state.tax_policy.cit/100)
    discount=(state.yield_10y+4+5*state.stress+state.credit_spread*.5)/100
    if fcf<=0 or discount<=0:return None
    return enterprise_equity(fcf,discount,0.,f.debt-f.cash)

def fiscal_allocation(fiscal,flow,opening_arrears,prepaid,repair_requested):
    # Same ordinary-obligation paid fraction as settlement13. Earmark only
    # within existing economic-policy appropriation; never create a new expense.
    due=max(0.,fiscal['spending']+opening_arrears-prepaid)
    fraction=clamp(1-fiscal['arrears']/max(due,1e-12),0,1)
    expense=flow['expense_parts']['economic_policy']
    request=min(max(0.,repair_requested),expense)
    paid=request*fraction
    return {'ordinary_paid_fraction':fraction,'economic_appropriation':expense,
            'repair_earmarked':request,'repair_paid':paid,'repair_unfunded':request-paid,
            'other_economic_appropriation':expense-request}

def recovery_fraction(allocation):
    # Scale with actual paid repairs relative to the monthly economic
    # appropriation; a token payment cannot trigger maximum restoration.
    # This is a bounded hypothetical spending response, not damage costing.
    return .15*clamp(allocation['repair_paid']/max(allocation['economic_appropriation'],1e-12),0,1)

@dataclass(frozen=True)
class IntegratedLab(SupplyLab):
    valuation_gaps:tuple=(0.,)*6
    repair_share:float=.5
    prior_unfunded_ratio:float=0.
    def supplier_pressure(self,f,firms):
        base=super().supplier_pressure(f,firms)
        try:key=sector_key(f.name)
        except KeyError:return base
        weights=SECTOR_EXPOSURES.get(key,(0.,)*4)
        exposure=fsum(w*z for w,z in zip(weights,(self.fuel_shortage,self.digital_gap,self.power_gap,self.logistics_gap)))/100
        return clamp(base+.3*exposure,0,.4)
    def market_risk(self,s,n):
        base=super().market_risk(s,n)
        return {k:clamp(base[k]+v,-.08,.08) for k,v in zip(SECTORS,self.valuation_gaps)}
    def macro(self,*args,**kwargs):
        stress,usd,growth,expectations,cpi,report=super().macro(*args,**kwargs)
        # Lagged execution correction for discretionary approved but unpaid
        # positive outlays, no direct bonus from repair earmark.
        effect=-.12*.65*self.prior_unfunded_ratio
        n=clamp(growth+effect,-15,12);report['unfunded_discretionary_correction_pp']=n-growth
        return stress,usd,n,expectations,cpi,report
    def fund_budget(self,s,fin,approved,flow,principal,stress,y2,y10,liquidity,random,auction,recap):
        fiscal=super().fund_budget(s,fin,approved,flow,principal,stress,y2,y10,liquidity,random,auction,recap)
        disrupted=any(x>1e-9 for x in (self.fuel_shortage,self.digital_gap,self.power_gap,self.logistics_gap))
        requested=max(0.,fin.spending_adjustment)*self.repair_share if approved and disrupted else 0.
        alloc=fiscal_allocation(fiscal,flow,s.arrears,self.settlement.prepaid,requested)
        alloc['unfunded_discretionary']=max(0.,fin.spending_adjustment)*(1-alloc['ordinary_paid_fraction']) if approved else 0.
        fiscal['game17_allocation']=alloc
        return fiscal

HELP={
'deposits':'Отслеживаемая часть вкладов, трлн ₽. Условный небольшой контур, не все вклады страны.',
'net_deposit_flow':'Чистое перечисление на вклады за месяц, трлн ₽. Отрицательное значение означает отток; зеркальное изменение ликвидности банка.',
'new_savings':'Новые сбережения из уже оплаченных поставщикам инвестиционных средств, трлн ₽. Не дополнительные деньги из бюджета.',
'bank_cash_transfer':'Изменение свободной банковской ликвидности именно из-за перевода, трлн ₽. Остальная модель ликвидности сохранена.',
'digital_deferred':'Неисполненная часть намерений перевода из-за цифровых перебоев, трлн ₽. Средства не списаны; заявки не являются долгом.',
'liquidity_unfilled':'Неисполненный остаток намерений перевода из-за ограничений средств, трлн ₽.',
'supplier_cash':'Остаток оплаченных средств поставщиков в выделенном контуре, трлн ₽.',
'consumption_receipts':'Накопленные средства продавцов от оплаты потребления в этом контуре, трлн ₽. Не дополнительный выпуск ВВП.',
'fundamental_value':'Сумма условных DCF-оценок активных модельных листинговых нефинансовых эмитентов, трлн ₽; не полная рыночная капитализация.',
'valued_issuers':'Количество эмитентов с допустимой оценкой; убыточные и недействующие могут отсутствовать.',
'valuation_feedback':'Среднее абсолютное ограниченное влияние оценки на логарифмическое изменение секторных котировок следующего месяца, %.',
'real_quarter_trn':'Реальный квартальный поток в условных базовых ценах, трлн ₽.',
'nominal_quarter_trn':'Номинальный квартальный поток, трлн ₽.',
'output_deflator_index':'Расчётный индекс цен выпуска, отдельный условный прокси; не официальный дефлятор.',
'trailing_nominal_gdp_trn':'Сумма четырёх последовательных модельных кварталов. Начальная история синтетическая.',
'published_cap_gdp_pct':'Капитализация по последним котировкам закрытия к последнему опубликованному четырёхквартальному ВВП, %.',
'ordinary_paid_fraction':'Расчётная доля оплаченных обычных обязательств, включая начальную просрочку; пропорциональное распределение, не фактический реестр платежей.',
'economic_appropriation':'Начисленные расходы на экономическую политику, трлн ₽.',
'repair_earmarked':'Часть уже утверждённого увеличения расходов, предназначенная для восстановления, трлн ₽.',
'repair_paid':'Расчётно профинансированная часть восстановления, трлн ₽. Не прибавляется повторно к расходам.',
'repair_unfunded':'Непрофинансированная часть восстановления, трлн ₽.',
'other_economic_appropriation':'Остальные начисленные расходы на экономику после выделения восстановления, трлн ₽.',
'unfunded_discretionary':'Неоплаченная часть утверждённого положительного прироста расходов, трлн ₽.',
}

@dataclass
class IntegratedSession(SupplySession):
    settlement:LinkedSettlement=field(default_factory=LinkedSettlement)
    params17:Parameters=field(default_factory=Parameters)
    gdp17:QuarterlyGDP=field(default_factory=QuarterlyGDP)
    supplier_distributed:float=0.
    merchant_receipts:float=0.
    valuation_anchor:dict=field(default_factory=dict)
    valuation_gaps:tuple=(0.,)*6
    prior_unfunded_ratio:float=0.
    last_digital_gap:float=0.

    @classmethod
    def create(cls,seed=20261208,scenario='baseline',assumptions=None,supply_parameters=None,params17=None):
        x=super().create(seed,scenario,assumptions,supply_parameters)
        if params17 is not None:
            if type(params17) is not Parameters:raise ValueError('parameters')
            x.params17=params17
        if not x.params17.enabled:
            # Identical parent settlement type and state when off.
            x.settlement=Settlement(**{k:v for k,v in vars(x.settlement).items() if k in Settlement.__dataclass_fields__})
            return x
        if not x.assumptions.enabled or not x.supply.params.enabled:raise ValueError('requires structural and supply candidate')
        x.settlement.deposits=x.settlement.opening_deposits=x.params17.deposit_open
        x._publish('gdp17','2026-Q3',x.day,{'real_quarter_trn':OPENING_GDP/4,
            'nominal_quarter_trn':OPENING_GDP/4,'output_deflator_index':1.,'trailing_nominal_gdp_trn':OPENING_GDP},origin='SYNTHETIC_OPENING')
        return x

    def _make_lab(self):
        if not self.params17.enabled:return super()._make_lab()
        row=self.supply.month();base=AgentSession._make_lab(self)
        lab=IntegratedLab(**vars(base),capital_impulse=self.capital_impulse,
            fuel_shortage=row['fuel_shortage_pct'],fuel_cost=row['fuel_cost_pressure'],
            previous_fuel_cost=self.supply.previous_cost,oil_premium=row['global_oil_pressure']/100,
            previous_oil_premium=self.supply.previous_oil_premium,digital_gap=row['digital_gap_pct'],
            power_gap=row['power_gap_pct'],logistics_gap=row['logistics_gap_pct'],
            valuation_gaps=self.valuation_gaps,repair_share=self.params17.recovery_share,
            prior_unfunded_ratio=self.prior_unfunded_ratio)
        s=self.state;cb=self._monthly_cb(s)
        fin=npc(s,'fin') if s.institutions.fin_departed else self.fin_proposal
        alt=replace(lab,announced_rate=s.rate,board_record=None)
        a,la=advance(s,CB(s.rate,cb.liquidity,cb.prudential),fin,lab=alt)
        b,lb=advance(s,cb,Fin(long_share=fin.long_share),lab=lab)
        self.comparison={'hold_rate':self._metrics(a,la),'neutral_fiscal':self._metrics(b,lb)}
        return lab

    def _household(self):
        p=self.params17;book=self.settlement
        # Distribute a portion of already paid supplier receipts once, at
        # next month-end. Consumption and savings exhaust only that amount.
        available=max(0.,self.supplier_receipts-self.supplier_distributed)
        wages=available*p.supplier_wage_share
        saved=wages*p.wage_saving_share
        self.supplier_distributed+=wages;self.merchant_receipts+=wages-saved
        book.accounts['retail'].cash+=saved;book.new_savings+=saved
        desired=self.society.allocation.get('retail',{}).get('deposits',.5)
        before=self.facilities.cash
        cash,net,deferred,unfilled=book.transfer(before,desired,p.allocation_speed,p.liquidity_floor,
                                                 1-clamp(self.last_digital_gap/100,0,1))
        self.facilities.cash=cash
        assert abs(cash-before-net)<1e-8
        assert abs(self.supplier_distributed-self.merchant_receipts-book.new_savings)<1e-8
        if abs(net)>1e-12:self.facilities.log.append({'date':self.day.isoformat(),'kind':'tracked_deposit_transfer','amount':net})
        self._sync();book.check(self.capitalization.quantities)
        return {'deposits':book.deposits,'net_deposit_flow':net,'new_savings':saved,
                'bank_cash_transfer':cash-before,'digital_deferred':deferred,'liquidity_unfilled':unfilled}

    def _valuation(self,n):
        # Fixed per-issuer initial anchor for comparable listed firms. New
        # listings begin neutral; missing values do not force a price collapse.
        gaps={k:[] for k in SECTORS};values=[]
        for f in n.firms:
            if f.name not in self.listed:continue
            try:k=sector_key(f.name)
            except KeyError:continue
            val=fundamental(f,n)
            if val is None:continue
            values.append(val)
            if val<=1e-10:continue
            price=n.sector_indices[SECTORS.index(k)]
            anchor=self.valuation_anchor.setdefault(f.name,(val,price))
            gaps[k].append(clamp(log(val/anchor[0])-log(price/anchor[1]),-1,1))
        self.valuation_gaps=tuple(clamp(self.params17.valuation_speed*fsum(gaps[k])/max(1,len(gaps[k])),-.02,.02) for k in SECTORS)
        return {'fundamental_value':fsum(values),'valued_issuers':len(values),
                'valuation_feedback':100*fsum(abs(z) for z in self.valuation_gaps)/len(SECTORS)}

    def _released_gdp(self):
        return next(p['value']['trailing_nominal_gdp_trn'] for p in reversed(self.publications) if p['kind']=='gdp17' and p['due']<=self.day)
    def _cap17(self,cap):
        denominator=self._released_gdp()
        ratio=100*cap['capitalization_trn']/denominator
        cap.update(capitalization_gdp_pct=ratio,target_gap_pp=66-ratio,published_cap_gdp_pct=ratio,
                   trailing_nominal_gdp_trn=denominator,note='Ratio uses latest released synthetic trailing four-quarter GDP. Legacy annualized proxy retained separately.')

    def _close_month(self):
        if not self.params17.enabled:return super()._close_month()
        old=self.state;report=self._household()
        super()._close_month()
        n,l=self.closed_months[-1];period=l['calendar']['period']
        report.update(self._valuation(n));alloc=l['fiscal']['game17_allocation'];report.update(alloc)
        self.prior_unfunded_ratio=1200*alloc['unfunded_discretionary']/OPENING_GDP
        self.last_digital_gap=l['supply']['digital_gap_pct']
        # A paid earmark modestly accelerates generic domestic service
        # restoration next period; no effect on world commodity disruptions.
        if alloc['repair_earmarked']>0:
            fraction=recovery_fraction(alloc)
            self.supply.active=[replace(e,severity=e.severity*(1-fraction)) if e.kind!='global_supply' else e for e in self.supply.active]
        report.update(supplier_cash=self.supplier_receipts-self.supplier_distributed,
                      consumption_receipts=self.merchant_receipts)
        assert abs(report['supplier_cash']+self.merchant_receipts+self.settlement.new_savings-self.supplier_receipts)<1e-8
        year,month=map(int,period.split('-'))
        q=self.gdp17.close(n,year,month,old.oil)
        if q:self._publish('gdp17',f'{year}-Q{month//3}',self.day+timedelta(days=30),q)
        self._cap17(l['capitalization'])
        for p in self.publications:
            if p['kind']=='market_capitalization' and p['period']==period:self._cap17(p['value'])
        l['version']=VERSION;l['game17']=report
        due=next(r['due'] for r in self.publications if r['kind']=='bank_capital_ratio' and r['period']==period)
        self._publish('game17',period,due,report.copy())

    def view(self):
        v=super().view()
        if not self.params17.enabled:return v
        v['version']=VERSION
        self._cap17(v['capitalization'])
        v['game17']=next((p for p in reversed(v['publications']) if p['kind']=='game17'),None)
        v['gdp17']=next(p for p in reversed(v['publications']) if p['kind']=='gdp17')
        v['context_help']['metrics'].update({k:{'help':text,'info_icon':'info'} for k,text in HELP.items()})
        return v
