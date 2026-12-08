"""GAME-14 offline department and retrospective policy evaluation layer."""
from dataclasses import dataclass,field,replace
from datetime import date
from copy import deepcopy
from .calendar_lab import CBAction,FinAction,rng
from .core import CB,Fin,advance,npc
from .authority12 import Instrument
from .game13 import AgentSession
from .advisors14 import Desk,DEPARTMENTS,snapshot,released

VERSION='0.11.0-advisors-research'
TOOLS14={
'forecast_cb':Instrument('cb','Запросить прогноз департамента ЦБ',0,0,2,2,'department','Выбор департамента ЦБ. Прогноз через два игровых дня на основе доступных к моменту подготовки сведений. Интервал эвристический, не гарантированный.'),
'forecast_fin':Instrument('fin','Запросить прогноз департамента Минфина',0,0,2,2,'department','Выбор департамента Минфина. Прогноз через два дня с фиксацией версии данных; не изменяет бюджет.'),
'investigate_cb':Instrument('cb','Расследовать экономическое событие',0,0,2,3,'event','Выберите известное событие. Через три дня департамент сопоставит опубликованные сообщения и возможные объяснения. Не раскрывает скрытый результат.'),
'investigate_fin':Instrument('fin','Запросить расследование события',0,0,2,3,'event','Анализ публичных сведений через три дня. Может не дать однозначного результата. Не создаёт новых полномочий.')}
HELP14={
'departments':'Вымышленные аналитические подразделения с различными целями и моделями. Не имеют полномочий самостоятельно принимать решения.',
'forecasts':'Датированные прогнозы. Точка, нижняя и верхняя границы; используются только уже опубликованные данные.',
'recommendations':'Необязательные предложения подразделений. Различные цели могут приводить к противоположным советам.',
'forecast_quality':'Статистика ошибок по департаменту и его показателю; не сравнивать ошибки разных единиц.',
'forecast_evaluations':'Сопоставление неизменённого прогноза с первой публикацией целевого показателя.',
'investigations':'Отчёты на основе известных сообщений; гипотезы не означают установленные причины.',
'policy_evaluations':'Ретроспективное сравнение фактического модельного закрытия с двумя альтернативами при тех же шоках и уже совершённых операциях. Не измеренная причинность.',
'point':'Центральная оценка прогноза в единицах показателя.',
'low':'Нижняя эвристическая граница сценарного диапазона, не квантиль статистического распределения.',
'high':'Верхняя эвристическая граница сценарного диапазона, не квантиль статистического распределения.',
'input_vintage':'Период последней доступной публикации или явно условное начальное значение.',
'target_period':'Месяц либо последний месяц квартала, за который ожидается публикация.',
'issued':'Дата составления прогноза. После выдачи прогноз не переписывается.',
'benchmark':'Наивный прогноз: последнее доступное значение.',
'sample':'Количество прогнозов, для которых вышел целевой показатель.',
'mae':'Средняя абсолютная ошибка, в единицах конкретного показателя; меньше — лучше.',
'rmse':'Корень средней квадратичной ошибки; сильнее реагирует на крупные ошибки.',
'bias':'Средняя знаковая ошибка (прогноз минус факт). Положительная — завышение.',
'benchmark_mae':'MAE прогноза без изменений относительно последнего наблюдения.',
'range_coverage_pct':'Доля опубликованных результатов внутри заявленных диапазонов, %. Не заданная вероятность.',
'actual':'Первое опубликованное значение целевого показателя.',
'error':'Прогноз минус опубликованное значение.',
'absolute_error':'Модуль ошибки прогноза.',
'squared_error':'Квадрат ошибки прогноза.',
'benchmark_absolute_error':'Модуль ошибки наивного прогноза.',
'inside_range':'Попал ли опубликованный результат в заявленный диапазон.',
'suggested':'Рекомендуемое изменение или объём в указанной единице; не приказ и не гарантированный результат.',
'tradeoff':'Возможные побочные последствия рекомендации.',
'confidence':'Качественная оценка достаточности публичных свидетельств, не вероятность истинности.',
'hypotheses':'Несколько возможных объяснений, не доказанные причины.',
'evidence':'Публичные сообщения, доступные на дату отчёта.',
'finding':'Вывод с явным ограничением достоверности.',
'hold_rate':'Альтернатива: прежняя месячная ставка при сохранении остальных условий и совершённых операций.',
'neutral_fiscal':'Альтернатива: без новых дискреционных бюджетных мер, с той же структурой займов и уже совершёнными операциями.',
'delta_vs_reference':'Фактическое модельное значение минус условный результат альтернативы; знак зависит от показателя.',
'cpi_yoy':'Годовая инфляция, %.',
'bank_capital_ratio':'Отношение капитала к RWA, %.',
'budget':'Месячный дефицит, трлн ₽.',
'usd_close':'Модельный курс на закрытии месяца, рублей за доллар.',
'quarter_growth_proxy':'Средний игровой темп роста за квартал, %, не официальная статистика ВВП.'}

@dataclass
class AdvisorSession(AgentSession):
    desk:Desk=field(default_factory=Desk)
    policy_pending:list=field(default_factory=list,repr=False)
    policy_evaluations:list=field(default_factory=list)
    comparison:dict=field(default_factory=dict,repr=False)
    @classmethod
    def create(cls,seed=20261208,scenario='baseline'):
        x=super().create(seed,scenario)
        x.desk.brief(x._observation(x.day),x.day,x.state.seed)
        return x
    def instrument_catalog(self):return super().instrument_catalog()|TOOLS14
    def _observation(self,d):
        return snapshot(self.publications,d,self.announced_rate,self.quote,self.society.public_confidence,self.society.risk_appetite,self.escalation.active(d))
    def step(self,cb=CBAction(),fin=FinAction(),*,orders=()):
        if type(orders) not in (tuple,list):raise ValueError('invalid order batch')
        known={x['id'] for x in self.view()['news']}
        for o in orders:
            k=getattr(o,'kind',None)
            if k in ('forecast_cb','forecast_fin'):
                if not isinstance(o.target,str) or o.target not in DEPARTMENTS or DEPARTMENTS[o.target][1]!=TOOLS14[k].role:raise ValueError('unknown or unauthorized department')
            if k in ('investigate_cb','investigate_fin'):
                if not isinstance(o.target,str) or o.target not in known:raise ValueError('unknown public event')
        super().step(cb,fin,orders=orders)
        # Score on the new visible date, including publications at a boundary.
        self._release_scores(self.day)
        return self.view()
    def _execute(self,r,d):
        if r['kind'] not in TOOLS14:return super()._execute(r,d)
        if (r['role']=='cb' and self.state.institutions.cb_departed) or (r['role']=='fin' and self.state.institutions.fin_departed):
            r.update(status='REJECTED',reason='office departed',actual=0.,executed=d.isoformat());return
        if r['kind'].startswith('forecast'):
            dep=r['target'];self.desk.forecast(dep,self._observation(d),d,rng(self.state.seed,d,'advisor-request:'+dep),'requested')
            self.desk.reports.append(self.desk.recommendation(dep,self._observation(d)))
        else:
            self.desk.investigate(r['role'],r['target'],self.news,d)
        r.update(status='EXECUTED',actual=0.,executed=d.isoformat())
    def _release_scores(self,d):
        self.desk.score(self.publications,d)
        keep=[]
        for row in self.policy_pending:
            if all(any(p['period']==row['period'] for p in released(self.publications,d,k)) for k in ('cpi_yoy','bank_capital_ratio','budget')):
                self.policy_evaluations.append(row|{'available_on':d.isoformat()})
            else:keep.append(row)
        self.policy_pending=keep
    def _process_day(self,d):
        self._release_scores(d)
        self.desk.brief(self._observation(d),d,self.state.seed)
        super()._process_day(d)
    @staticmethod
    def _metrics(s,l):
        return {'cpi_yoy':s.inflation,'bank_capital_ratio':100*s.bank_capital/s.bank_rwa,'budget':l['deficit']}
    def _make_lab(self):
        lab=super()._make_lab()
        # Called at monthly close after daily operations and private transfers
        # are incorporated. The pure transition reads, but never settles, the
        # existing portfolio and treasury books. Copy only the inputs needed
        # to ensure no hypothetical mutation of the actual session.
        s=self.state;cb=self._monthly_cb(s)
        fin=npc(s,'fin') if s.institutions.fin_departed else self.fin_proposal
        alt=replace(lab,announced_rate=s.rate,board_record=None)
        a,la=advance(s,CB(s.rate,cb.liquidity,cb.prudential),fin,lab=alt)
        b,lb=advance(s,cb,Fin(long_share=fin.long_share),lab=lab)
        self.comparison={'hold_rate':self._metrics(a,la),'neutral_fiscal':self._metrics(b,lb)}
        return lab
    def _close_month(self):
        super()._close_month()
        n,l=self.closed_months[-1];period=l['calendar']['period']
        actual=self._metrics(n,l)
        self.policy_pending.append({'period':period,'actual':actual,
            'hold_rate':dict(self.comparison['hold_rate']),'neutral_fiscal':dict(self.comparison['neutral_fiscal']),
            'delta_vs_reference':{k:{m:actual[m]-v for m,v in x.items()} for k,x in self.comparison.items()},
            'origin':'CONDITIONAL_MODEL_COUNTERFACTUAL'})
        self.comparison={}
        self._publish('usd_close',period,self.day,n.usd)
        l['version']=VERSION
        self._release_scores(self.day)
    def view(self):
        v=super().view();v['version']=VERSION
        v['advisors']=deepcopy(self.desk.view())
        v['advisors']['policy_evaluations']=deepcopy(self.policy_evaluations[-12:])
        h=v['context_help']
        for k,t in TOOLS14.items():h['actions'][k]={'label':t.label,'role':t.role,'min':t.low,'max':t.high,'staff_cost':t.cost,'review_days':t.delay,'target':t.target,'help':t.help,'info_icon':'info'}
        h['metrics'].update({k:{'help':text,'info_icon':'info'} for k,text in HELP14.items()})
        return v
