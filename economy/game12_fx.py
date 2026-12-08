"""GAME-12.1 optional FX and severe external crisis research variant."""
from dataclasses import dataclass,field,replace
from datetime import timedelta
from math import exp
from .core import clamp
from .game12 import AuthoritySession,AuthorityLab
from .calendar_lab import DAY
from .authority12 import TOOLS,Instrument
from .fx12 import FXBook
from .escalation12 import Escalation

VERSION='0.9.1-fx-research'
FX_TOOLS={
'cb_fx':Instrument('cb','Валютная интервенция ЦБ',-1,1,2,0,'none','Млрд условных валютных единиц в долларовом эквиваленте. Минус — продажа валюты и изъятие рублей; плюс — покупка и предоставление рублей. Ограничены доступные резервы, ликвидность и контрагент. Эффект курса временный и не гарантирован.'),
'fin_fx':Instrument('fin','Валютная операция Минфина',-0.5,.5,2,3,'none','Млрд условных валютных единиц в долларовом эквиваленте. Минус — продажа, плюс — покупка. Исполнение ЦБ после трёх игровых дней из отдельного условного расчётного резерва Минфина. Не дополнительное расходование ФНБ или доход бюджета.')}
FX_HELP={
'cb_fx':'Доступный условный валютный резерв ЦБ, млрд единиц в долларовом эквиваленте; не реальные международные резервы.',
'fin_fx':'Валютный остаток отдельного игрового расчётного резерва Минфина, млрд единиц.',
'fin_rub':'Рублёвый остаток этого расчётного резерва, трлн ₽; не свободные средства федерального бюджета.',
'bank_fx':'Доступная валюта банковских контрагентов, млрд условных единиц.',
'cb_rub_issued':'Накопленная чистая рублёвая эмиссия через валютные сделки ЦБ, трлн ₽; отрицательное значение — изъятие.',
'fx_transactions':'Журнал последних валютных сделок с указанием роли, объёма и курса до сделки.',
'severe_conflict_active':'Признак действующей масштабной вымышленной эскалации. Влияет на экспорт, расчёты, спрос, риск и экономическую политику.',
'severe_conflict_occurred':'Масштабная эскалация уже наступала в кампании.',
'severe_conflict_start':'Дата начала вымышленной эскалации; дата завершения заранее не раскрывается.'}

@dataclass(frozen=True)
class FXLab(AuthorityLab):
    severe_share:float=0.
    def external(self,s,result):
        e,war,sanctions,oil,events=super().external(s,result)
        q=self.severe_share
        if q:
            e=replace(e,export_capacity=clamp(e.export_capacity-.10*q,.45,1.15),
                finance=clamp(e.finance+.045*q,0,1),technology=clamp(e.technology+.035*q,0,1),
                payment_friction=clamp(e.payment_friction+.08*q,.05,.95),
                world_demand=clamp(e.world_demand-.035*q,.60,1.35))
            war=max(war,.75+.25*q)
            sanctions=(e.energy+e.finance+e.technology)/3
            events=[*events,{'type':'severe_external_crisis','fictional':True,'month_exposure':q}]
        return e,war,sanctions,oil,events
    def macro(self,*args,**kwargs):
        stress,usd,growth,expectations,cpi,report=super().macro(*args,**kwargs)
        q=self.severe_share
        report['severe_conflict_exposure']=q
        return clamp(stress+.08*q,0,1),usd*exp(.035*q),clamp(growth-.8*q,-15,12),clamp(expectations+.35*q,1,40),clamp(cpi+.45*q,-5,60),report

@dataclass
class FXSession(AuthoritySession):
    fx_book:FXBook=field(default_factory=FXBook)
    escalation:Escalation=field(default_factory=Escalation)
    severe_days:int=0
    def instrument_catalog(self):return TOOLS|FX_TOOLS
    def crisis(self):return super().crisis() or self.escalation.active(self.day)
    def _execute(self,r,d):
        if r['kind'] not in FX_TOOLS:return super()._execute(r,d)
        if (r['role']=='cb' and self.state.institutions.cb_departed) or (r['role']=='fin' and self.state.institutions.fin_departed):
            r.update(status='REJECTED',reason='office departed',actual=0.,executed=d.isoformat());return
        qty,impact=self.fx_book.trade(r['role'],r['amount'],self.quote,self.facilities,d,self.state.stress)
        self.quote*=exp(impact)
        self.fx_shock=clamp(self.fx_shock+impact,-.03,.03)
        status='REJECTED' if abs(qty)<1e-10 else 'PARTIAL' if abs(qty)+1e-10<abs(r['amount']) else 'EXECUTED'
        r.update(status=status,actual=qty,executed=d.isoformat())
    def _process_day(self,d):
        change=self.escalation.update(self.state.seed,d)
        if change=='onset':
            # No operational/military details; only economic uncertainty.
            self._reaction('geo',-5)
            self.emergency_used=False
            self.crisis_until=max(self.crisis_until,d+timedelta(days=7))
        if self.escalation.active(d):self.severe_days+=1
        super()._process_day(d)
        if change:
            title='Масштабная эскалация: чрезвычайная экономическая обстановка' if change=='onset' else 'Снижение масштабной напряжённости'
            body='Вымышленное событие. Возрастают неопределённость поставок, расчётов и финансовых рынков.' if change=='onset' else 'Вымышленное событие. Остаточные экономические последствия сохраняются.'
            self._publish('external_crisis_notice',d.isoformat(),d+DAY,{'title':title,'body':body})
    def _interrupt_day(self,d):return self.escalation.start==d or self.escalation.end==d
    def _make_lab(self):
        a=super()._make_lab()
        return FXLab(**vars(a),severe_share=self.severe_days/max(1,self.days_in_month))
    def _close_month(self):
        super()._close_month()
        n,l=self.closed_months[-1]
        l['version']=VERSION;l['fx']=self.fx_book.view();l['severe_conflict_days']=self.severe_days
        self.severe_days=0
    def view(self):
        v=super().view()
        v['version']=VERSION;v['fx']=self.fx_book.view();v['external_crisis']=self.escalation.view(self.day)
        h=v['context_help']
        for k,t in FX_TOOLS.items():h['actions'][k]={'label':t.label,'role':t.role,'min':t.low,'max':t.high,'staff_cost':t.cost,'review_days':t.delay,'target':t.target,'help':t.help,'info_icon':'info'}
        h['metrics'].update({k:{'help':text,'info_icon':'info'} for k,text in FX_HELP.items()})
        return v
