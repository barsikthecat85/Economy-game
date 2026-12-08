"""Offline calendar prototype. Monthly accounting remains authoritative.
Daily quoted tape and news are synthetic, no future monthly bridge leakage.
"""
from dataclasses import dataclass,field,replace,asdict
from datetime import date,timedelta
from pathlib import Path
from functools import lru_cache
import hashlib,json,math,random
from .core import CB,Fin,advance,validate,clamp,npc
from .corporate_lab import CorporateLab,lab_start,LAB_VERSION
from .institutions import board_vote

START=date(2026,12,8)
END=date(2031,1,1)
DAY=timedelta(days=1)
CALENDAR_VERSION='0.7.0-calendar-research'

@lru_cache(maxsize=1)
def _config():
    return json.loads((Path(__file__).resolve().parents[1]/'data/calendar_research.json').read_text())

def next_month(d):
    return date(d.year+(d.month==12),1 if d.month==12 else d.month+1,1)

@lru_cache(maxsize=1)
def meetings():
    c=_config()
    actual=[(date.fromisoformat(x),'PUBLISHED_SCHEDULE') for x in c['published_meetings']]
    sim=[(date(y,m,15)+timedelta(days=(4-date(y,m,15).weekday())%7),'SIMULATED_SCHEDULE')
         for y in range(2028,2031) for m in c['simulated_months']]
    return tuple(sorted(actual+sim))

def rng(seed,d,stream):
    return random.Random(int.from_bytes(hashlib.sha256(f'calendar-v1:{seed}:{d}:{stream}'.encode()).digest()[:8],'big'))

# Deliberately ambiguous fictional briefings; latent impacts can be zero.
# GAME-11 expands this small authored pilot into >=200 separate templates.
TEMPLATES=(
 ('bank_deposits','Отток средств','Один из банков отмечает необычное движение корпоративных депозитов.','stress'),
 ('rail','Железнодорожный узел','Оператор меняет график отправления грузов; причины не раскрыты.','fx'),
 ('survey','Опрос покупателей','Потребительские планы неожиданно разошлись с данными о продажах.','stress'),
 ('trade','Контракт на поставку','Экспортёр сообщил о переносе расчётов по контракту.','fx'),
 ('court','Судебное разбирательство','Суд отложил слушание коммерческого спора.','none'),
 ('weather','Погодные ограничения','В регионе временно ограничено движение грузового транспорта.','fx'),
 ('meeting','Ведомственное совещание','Профильные ведомства обсуждают изменения порядка обмена данными.','none'),
 ('technology','Новая технология','Производитель тестирует отечественное оборудование, итоги пока неизвестны.','none'),
 ('bonds','Переговоры кредиторов','Кредиторы промышленной компании договорились встретиться повторно.','stress'),
 ('foreign','Зарубежный проект','Иностранный инвестор перенёс заседание по инфраструктурному проекту.','fx'),
 ('payments','Платёжная инфраструктура','Отдельные участники сообщают о задержках сверки платежей.','stress'),
 ('staff','Кадровое решение','Региональное ведомство объявило о смене руководителя департамента.','none'),
 ('retail','Товарные запасы','Сети пересматривают планы пополнения запасов.','stress'),
 ('research','Научная разработка','Исследовательская группа представила опытный образец нового материала.','none'),
 ('port','Работа терминала','Порт изменил расписание обработки контейнеров.','fx'),
 ('rumor','Рыночный слух','В деловой прессе обсуждается возможное объединение двух компаний; подтверждения нет.','none'))

def incident(seed,d):
    r=rng(seed,d,'incident')
    key,title,body,channel=TEMPLATES[r.randrange(len(TEMPLATES))]
    magnitude=r.choice((0.,0.,0.,-1.,1.,1.,2.)) if channel!='none' else 0.
    return {'id':d.isoformat()+':'+key,'date':d,'title':title,'body':body,'channel':channel,
            'magnitude':magnitude,'due':d+timedelta(days=r.randint(3,14))}

def public_incident(x):
    return {k:x[k] for k in ('id','title','body')}|{'date':x['date'].isoformat()}

@dataclass(frozen=True)
class CBAction:
    # None = retain current monthly request; explicit zero cancels it.
    rate:float|None=None
    repo_request:float|None=None
    prudential:float|None=None
    inspect:str|None=None
    emergency:bool=False

@dataclass(frozen=True)
class FinAction:
    # Last proposal replaces rather than adds to the monthly fiscal package.
    proposal:Fin|None=None

@dataclass(frozen=True)
class CalendarLab(CorporateLab):
    announced_rate:float=14.
    board_record:dict|None=None
    fx_shock:float=0.
    stress_shock:float=0.
    def rate_vote(self,s,proposal,rng):
        if self.board_record is None:
            _,record=board_vote(s,s.rate,rng)
            record.update(held=False,origin='SIMULATED_NO_MEETING')
            record['for']=0;record['against']=0;record['present']=0
            return self.announced_rate,record
        return self.announced_rate,dict(self.board_record)
    def macro(self,*args,**kwargs):
        stress,usd,growth,exp,cpi,report=super().macro(*args,**kwargs)
        fx=clamp(self.fx_shock,-.03,.03)
        ds=clamp(self.stress_shock,-.03,.03)
        report.update(calendar_fx_shock=fx,calendar_stress_shock=ds,fx_log_change=report['fx_log_change']+fx)
        return clamp(stress+ds,0,1),usd*math.exp(fx),clamp(growth-.5*ds,-15,12),exp,clamp(cpi+5*fx,-5,60),report

@dataclass
class CalendarSession:
    state:object
    scenario:str='baseline'
    day:date=START
    announced_rate:float=14.
    repo_request:float=0.
    prudential:float=0.
    fin_proposal:Fin=field(default_factory=Fin)
    crisis_until:date=START
    emergency_used:bool=False
    board_record:dict|None=None
    board_history:list=field(default_factory=list)
    publications:list=field(default_factory=list)
    closed_months:list=field(default_factory=list)
    news:list=field(default_factory=list)
    latent:list=field(default_factory=list,repr=False)
    inspected:set=field(default_factory=set)
    fx_shock:float=0.
    stress_shock:float=0.
    daily_rate_sum:float=0.
    days_in_month:int=0
    quote:float=0.
    tape:list=field(default_factory=list)
    steps:int=0
    daily_steps:int=0

    @classmethod
    def create(cls,seed=20261208,scenario='baseline'):
        s=lab_start(seed,scenario)
        obj=cls(s,scenario,announced_rate=s.rate,quote=s.usd)
        if s.bank_capital/s.bank_rwa<.09:obj.crisis_until=START+timedelta(days=7)
        # Initial observations are explicitly dated, not a fictional December print.
        obj.publications=[{'kind':'cpi_yoy','period':'2026-10','due':START,'value':s.inflation,'origin':'OBSERVED_BASELINE'},
                          {'kind':'key_rate','period':'2026-12-08','due':START,'value':s.rate,'origin':'OBSERVED_BASELINE'}]
        return obj

    def crisis(self):return self.day<self.crisis_until
    def meeting(self):return dict(meetings()).get(self.day)
    def finished(self):return self.day>=END
    def boundary(self):
        if self.finished():return END
        end=min(self.day+timedelta(days=1 if self.crisis() else 7),next_month(self.day),END)
        for d,_ in meetings():
            if self.day<d<end:end=d
        for p in self.publications:
            if self.day<p['due']<end:end=p['due']
        return end

    def _incident(self,d):return incident(self.state.seed,d)

    def _lookup_incident(self,key):return self._incident(date.fromisoformat(key[:10]))

    def _make_lab(self):return CalendarLab(self.scenario,self.announced_rate,self.board_record,self.fx_shock,self.stress_shock)

    def view(self):
        # Excludes state, seed, hidden impacts, unreleased statistics and monthly
        # retrospective bridge. Only released information is handed to the UI.
        recent=self.news[-7:]
        if not self.finished():recent=recent+[public_incident(self._incident(self.day))]
        pubs=[{**x,'due':x['due'].isoformat()} for x in self.publications if x['due']<=self.day]
        return {'date':self.day.isoformat(),'next_date':self.boundary().isoformat(),
                'crisis':self.crisis(),'meeting':self.meeting(),'emergency_available':self.crisis() and not self.emergency_used,
                'announced_rate':self.announced_rate,'usd_indicative':self.quote,
                'publications':pubs,'news':recent,'market_tape':self.tape[-7:],
                'monthly_closes':len(self.closed_months),'finished':self.finished()}

    def _publish(self,kind,period,due,value,origin='SIMULATED_RELEASE'):
        self.publications.append(dict(kind=kind,period=period,due=due,value=value,origin=origin))

    def _validate(self,cb,fin):
        if self.finished():raise ValueError('campaign ended')
        if type(cb) is not CBAction or type(fin) is not FinAction:raise ValueError('wrong action')
        if type(cb.emergency) is not bool:raise ValueError('invalid emergency')
        if cb.emergency and (not self.crisis() or self.emergency_used or self.meeting()):raise ValueError('emergency not available')
        if cb.rate is not None and not (self.meeting() or cb.emergency):raise ValueError('rate proposal only at meeting')
        if cb.emergency and cb.rate is None:raise ValueError('emergency requires rate proposal')
        if self.state.institutions.cb_departed and cb!=CBAction():raise ValueError('CB office departed')
        if self.state.institutions.fin_departed and fin!=FinAction():raise ValueError('finance office departed')
        proposal=self.fin_proposal if fin.proposal is None else fin.proposal
        if type(proposal) is not Fin:raise ValueError('invalid finance proposal')
        validate(CB(self.announced_rate if cb.rate is None else cb.rate,
                    self.repo_request if cb.repo_request is None else cb.repo_request,
                    self.prudential if cb.prudential is None else cb.prudential),proposal)
        if cb.inspect is not None:
            known={x['id'] for x in self.view()['news']}
            if cb.inspect not in known or cb.inspect in self.inspected:raise ValueError('unknown/already inspected case')

    def step(self,cb=CBAction(),fin=FinAction()):
        self._validate(cb,fin)
        begin=self.day
        if cb.repo_request is not None:self.repo_request=cb.repo_request
        if cb.prudential is not None:self.prudential=cb.prudential
        if fin.proposal is not None:self.fin_proposal=fin.proposal
        if cb.inspect is not None:
            self.inspected.add(cb.inspect)
            # Inspection is a noisy qualitative clue, not access to the latent truth.
            x=self._lookup_incident(cb.inspect)
            noisy=abs(x['magnitude'])+rng(self.state.seed,begin,'inspection:'+cb.inspect).uniform(-1,1)
            clue='нужна дополнительная проверка' if noisy>.75 else 'существенный риск пока не подтверждён'
            self._publish('inspection',cb.inspect,begin+timedelta(days=2),clue)
        if self.meeting() or cb.emergency:
            proposal=cb.rate if cb.rate is not None else (npc(self.state,'cb').rate if self.state.institutions.cb_departed else self.announced_rate)
            old=replace(self.state,rate=self.announced_rate)
            self.announced_rate,record=self._vote_at_meeting(old,proposal,rng(self.state.seed,begin,'meeting'))
            record.update(held=True,date=begin.isoformat(),emergency=cb.emergency,
                          schedule=self.meeting() or 'SIMULATED_EMERGENCY')
            self.board_record=record;self.board_history.append(dict(record))
            self._publish('key_rate_decision',begin.isoformat(),begin,{'rate':self.announced_rate,'proposal':proposal,'approved':record['approved'],'emergency':cb.emergency,'schedule':record['schedule']})
            self._publish('meeting_summary',begin.isoformat(),begin+timedelta(days=12),{'votes_for':record['for'],'votes_against':record['against']})
            if cb.emergency:self.emergency_used=True
        end=self.boundary()
        if self.crisis():self.daily_steps+=1
        self.steps+=1
        d=begin
        while d<end:
            self._process_day(d)
            d+=DAY
            if self._interrupt_day(d-DAY):
                end=d;break
        self.day=end
        if end.day==1 and end!=begin:
            self._close_month()
        return self.view()

    def _vote_at_meeting(self,s,proposal,random):return board_vote(s,proposal,random)

    def _interrupt_day(self,d):return False

    def _process_day(self,d):
        x=self._incident(d);self.news.append(public_incident(x));self.latent.append(x)
        pending=[]
        for e in self.latent:
            if e['due']<=d:
                if e['channel']=='fx':self.fx_shock+=.002*e['magnitude']
                if e['channel']=='stress':self.stress_shock+=.003*e['magnitude']
            else:pending.append(e)
        self.latent=pending
        self.daily_rate_sum+=self.announced_rate;self.days_in_month+=1
        if d.weekday()<5:
            # A causal indicative quote from the prior quote, no future endpoint.
            noise=rng(self.state.seed,d,'quote').gauss(0,.004)
            self.quote*=math.exp(clamp(noise-.0003*(self.announced_rate-self.state.rate),-.025,.025))
            self.tape.append({'date':d.isoformat(),'usd':self.quote,'origin':'SIMULATED_INDICATIVE'})

    def _monthly_cb(self,s):
        if s.institutions.cb_departed:
            auto=npc(s,'cb')
            return CB(self.announced_rate,auto.liquidity,auto.prudential)
        return CB(self.announced_rate,self.repo_request,self.prudential)

    def _close_month(self):
        s=self.state
        # Monthly cash flows booked once. Weekly requests are last-value proposals,
        # not repeatable cash injections. Month-end rate approximation is explicit.
        cb=self._monthly_cb(s)
        fin=npc(s,'fin') if s.institutions.fin_departed else self.fin_proposal
        lab=self._make_lab()
        n,l=advance(s,cb,fin,lab=lab)
        l['version']=CALENDAR_VERSION
        period=(self.day-DAY).strftime('%Y-%m')
        l['calendar']={'period':period,'days_covered':self.days_in_month,'mean_announced_rate':self.daily_rate_sum/self.days_in_month,
                       'rate_used_for_monthly_accounting':self.announced_rate,'month_end_rate_approximation':True}
        self.closed_months.append((n,l));self.state=n
        last=self.day-DAY;rules=_config()['publication_rules']
        self._publish('cpi_yoy',period,last+timedelta(days=rules['cpi_lag_days']),n.inflation)
        self._publish('budget',period,last+timedelta(days=rules['budget_lag_days']),{'revenue':l['revenue'],'spending':l['spending'],'deficit':l['deficit']})
        self._publish('bank_capital_ratio',period,last+timedelta(days=rules['bank_lag_days']),100*n.bank_capital/n.bank_rwa)
        if last.month in (3,6,9,12) and len(self.closed_months)>=3:
            q=sum(x.gdp_growth for x,_ in self.closed_months[-3:])/3
            self._publish('quarter_growth_proxy',period,last+timedelta(days=rules['quarter_growth_proxy_lag_days']),q)
        # Re-anchor next indicative quote only after settlement; never rewrite tape.
        self.quote=n.usd
        self.announced_rate=n.rate
        self.repo_request=0.;self.fin_proposal=Fin();self.board_record=None
        self.fx_shock=self.stress_shock=self.daily_rate_sum=0.;self.days_in_month=0
        if n.systemic_crisis:
            self.crisis_until=self.day+timedelta(days=7);self.emergency_used=False
        else:self.crisis_until=self.day;self.emergency_used=False
