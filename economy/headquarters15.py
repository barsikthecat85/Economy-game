"""GAME-15 local interactive research headquarters. Never mounted by production."""
from copy import deepcopy
from dataclasses import replace,asdict
import json
from datetime import date, timedelta
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from math import isfinite
from secrets import token_urlsafe, compare_digest
from urllib.parse import parse_qs, urlsplit
from .game14 import AdvisorSession
from .game12 import SECTOR_MAP
from .calendar_lab import CBAction, FinAction, meetings, next_month, _config, END
from .authority12 import Order
from .core import Fin

ROLE={'cb':'Председатель Центрального банка','fin':'Министр финансов'}
FIN={
'vat_delta':('НДС, п.п.',-3,3),'cit_delta':('Налог на прибыль, п.п.',-3,3),
'pit_delta':('НДФЛ, п.п.',-2,2),'extraction_delta':('Налог на добычу, трлн ₽',-.2,.2),
'pension_delta':('Пенсионные расходы, трлн ₽',-.03,.05),'region_transfer':('Трансферты регионам, трлн ₽',-.15,.15),
'defense_delta':('Оборонные расходы, трлн ₽',-.10,.10),'social_delta':('Социальные расходы, трлн ₽',-.10,.10)}
LABEL={'announced_rate':'Ключевая ставка, %','usd_indicative':'USD/RUB, ₽','stock_index':'Индекс акций',
'yield_10y':'ОФЗ 10 лет, %','cpi_yoy':'Инфляция, % г/г','bank_capital_ratio':'Капитал / RWA, %',
'quarter_growth_proxy':'Рост за квартал (прокси), %','budget':'Бюджет, трлн ₽','capitalization_gdp_pct':'Капитализация / ВВП, %',
'target_2030_pct':'Цель 2030, %','target_gap_pp':'Разрыв с целью, п.п.','capitalization_trn':'Капитализация, трлн ₽',
'gdp_annualized_proxy_trn':'Годовой ВВП (прокси), трлн ₽','public_confidence':'Общественное доверие',
'risk_appetite':'Аппетит к риску','business':'Настроения бизнеса','household':'Домохозяйства','investor':'Инвесторы',
'trust_cb':'Доверие к ЦБ','trust_fin':'Доверие к Минфину','target_allocation':'Желаемая структура активов',
'portfolio_accounts':'Портфели инвесторов','facilities':'Операции ликвидности','free_liquidity':'Свободная ликвидность',
'repo_principal':'Основной долг РЕПО','repo_interest':'Проценты РЕПО','repo_arrears':'Просрочка РЕПО',
'cb_deposits':'Депозиты в ЦБ','staff_remaining':'Ресурс команды','disclosure_report':'Надзорные отчёты',
'forecasts':'Прогнозы','recommendations':'Рекомендации','forecast_quality':'Качество прогнозов',
'investigations':'Расследования','policy_evaluations':'Последствия решений','departments':'Департаменты',
'actor_objectives':'Цели агентов','actor_messages':'Сообщения агентов','point':'Оценка','low':'Нижняя граница',
'high':'Верхняя граница','issued':'Дата выдачи','target_period':'Период','input_vintage':'Винтаж данных',
'benchmark':'Наивный прогноз','sample':'Наблюдений','mae':'MAE','rmse':'RMSE','bias':'Смещение',
'benchmark_mae':'MAE наивного прогноза','range_coverage_pct':'Покрытие диапазоном, %',
'suggested':'Предложение','tradeoff':'Компромисс','actual':'Факт','hold_rate':'Прежняя ставка',
'neutral_fiscal':'Без новых бюджетных мер','delta_vs_reference':'Разница с альтернативой',
'key_rate_decision':'Решение по ставке','meeting_summary':'Итоги голосования','ofz_auction_result':'Итоги аукционов ОФЗ',
'daily_auction_result':'Дневной аукцион ОФЗ','market_capitalization':'Капитализация рынка','usd_close':'Курс закрытия',
'external_crisis_notice':'Сообщение о кризисе','total_return_index':'Индекс полной доходности','issued_proceeds':'Первичные размещения',
'new_shares':'Новые акции','listed_count':'Листингованные группы','debt':'Долг, трлн ₽','cash':'Деньги, трлн ₽',
'ebitda':'EBITDA за год, трлн ₽','equity':'Капитал, трлн ₽','rwa':'Активы с учётом риска, трлн ₽','fund':'ФНБ, трлн ₽',
'status':'Статус','name':'Группа','kind':'Инструмент / публикация','date':'Дата','due':'Дата рассмотрения / публикации','origin':'Источник','period':'Отчётный период','value':'Опубликованное значение','target':'Объект','amount':'Заявленный объём','submitted':'Подано','executed':'Исполнено','package_period':'Период пакета','role':'Ведомство','actions':'Заявки','next_date':'Следующий ход','fiscal_changes':'Поправки к бюджету','rate':'Ставка, %','metric_label':'Показатель','department':'Департамент','reason':'Обоснование','action':'Решение','unit':'Единица','as_of':'Дата рекомендации','goal':'Цель','workers':'Работающие','pensioners':'Пенсионеры','savers':'Вкладчики','borrowers':'Заёмщики','equity_households':'Домохозяйства с акциями','retail':'Частные инвесторы','funds':'Фонды','other':'Прочие','deposits':'Депозиты','ofz':'ОФЗ','corporate':'Корпоративные облигации','equities':'Акции','population_weights':'Вес групп населения','asset_weights':'Вес групп инвесторов','rating':'Модельный рейтинг','real_income':'Реальный доход, модельный показатель','unemployment':'Безработица, %',
'cb_fx':'Валютный резерв ЦБ','fin_fx':'Валютный резерв Минфина','fin_rub':'Рублёвый резерв Минфина',
'severe_conflict_active':'Масштабная эскалация','secondary_turnover':'Вторичный оборот',
'daily_auction_gross':'Предварительные аукционы ОФЗ','treasury_escrow':'Расчётный счёт казначейства'}
EXTRA={'announced_rate':'Объявленная годовая ставка ЦБ, %. Решение принимает совет, предложение не гарантирует утверждение.',
'usd_indicative':'Индикативная модельная котировка рублей за доллар, не официальный фиксинг.',
'stock_index':'Модельный ценовой индекс акций, стартовая база 100; не включает дивиденды.',
'yield_10y':'Индикативная годовая доходность длинных ОФЗ, %. Рост доходности обычно снижает цену облигаций.',
'public_confidence':'Модельный индекс общественного доверия 0–100; не реальный опрос.',
'risk_appetite':'Модельный индекс готовности инвесторов принимать риск 0–100; не вероятность.',
'business':'Модельная оценка настроений бизнеса 0–100.',
'debt':'Номинальная задолженность в трлн ₽; оценивать вместе с ликвидностью и прибылью.',
'cash':'Денежные средства, трлн ₽; не свободная прибыль.',
'ebitda':'Годовая модельная EBITDA, трлн ₽, до процентов, налогов и амортизации.',
'equity':'Капитал группы, трлн ₽; поглощает убытки.',
'rwa':'Активы, взвешенные по риску, трлн ₽; знаменатель достаточности капитала.',
'fund':'Модельный остаток фонда, трлн ₽; расходование требует бюджетной процедуры.',
'status':'Состояние синтетической группы на дату опубликованного отчёта.',
'rating':'Синтетическая оценка кредитного качества, не рейтинг реального эмитента.',
'real_income':'Модельный показатель реального дохода, не рублёвая зарплата.',
'unemployment':'Модельная доля безработных, %.'}
def e(x):return escape(str(x),quote=True)
def label(k):return LABEL.get(k,str(k).replace('_',' '))
STATUS={'PENDING':'На рассмотрении','EXECUTED':'Исполнено','REJECTED':'Отклонено','PARTIAL':'Частично исполнено','MONTHLY_PROPOSAL':'В месячном пакете','PACKAGE_APPROVED':'Пакет согласован','PACKAGE_REJECTED':'Пакет отклонён','SUPERSEDED':'Заменено','active':'Действует','watch':'Под наблюдением','resolution':'Оздоровление','failed':'Несостоятельность'}
def fmt(x):
    if isinstance(x,str):return STATUS.get(x,x)
    if x is None:return 'Нет данных'
    if isinstance(x,bool):return 'Да' if x else 'Нет'
    if isinstance(x,float):return f'{x:,.3f}'.replace(',',' ').rstrip('0').rstrip('.')
    return str(x)
def info(name,body):
    return '<details class="help"><summary aria-label="'+e('Справка: '+name)+'">ⓘ</summary><div role="note">'+e(body)+'</div></details>'
def help_for(k,h):
    return info(label(k),h.get(k,{}).get('help',EXTRA.get(k,'Модельный показатель или поле отчёта. Используйте дату и единицы исходного отчёта; результат не гарантирует будущих значений.')))
def value(x,h):
    if isinstance(x,dict):
        return '<dl>'+''.join('<dt>'+e(label(k))+help_for(k,h)+'</dt><dd>'+value(v,h)+'</dd>' for k,v in x.items())+'</dl>'
    if isinstance(x,(tuple,list)):
        return '<ul class="records">'+''.join('<li>'+value(v,h)+'</li>' for v in x)+'</ul>' if x else '<p class="muted">Нет записей</p>'
    return e(fmt(x))
def section(key,title,body):
    return f'<section id="{key}"><h2>{e(title)}</h2>{body}</section>'
def table(rows,fields,h):
    if not rows:return '<p class="muted">Нет опубликованных данных</p>'
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+e(label(k))+help_for(k,h)+'</th>' for k in fields)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+value(r.get(k),h)+'</td>' for k in fields)+'</tr>' for r in rows)+'</tbody></table></div>'
def released_reports(x,v):
    # Presentation-only synthetic disclosure schedule: firm/bank and household
    # snapshots released with aggregate bank report; fiscal stock with budget.
    # No unpublished raw state, seed, private shocks or decision coefficients.
    periods={k:{p['period'] for p in v['publications'] if p['kind']==k} for k in ('bank_capital_ratio','budget')}
    bank=next(((s,l['calendar']['period']) for s,l in reversed(x.closed_months) if l['calendar']['period'] in periods['bank_capital_ratio']),None)
    fiscal=next(((s,l['calendar']['period']) for s,l in reversed(x.closed_months) if l['calendar']['period'] in periods['budget']),None)
    out={}
    if bank:
        s,p=bank
        out.update(period=p,banks=[{k:getattr(b,k) for k in ('name','equity','rwa','status')} for b in s.banks],
                   firms=[{k:getattr(f,k) for k in ('name','debt','cash','ebitda','rating','status')} for f in s.firms],
                   household_finance={'real_income':s.real_income,'unemployment':s.unemployment})
    if fiscal:
        s,p=fiscal;out.update(fiscal_period=p,fiscal={'debt':s.debt,'fund':s.fund,'cash':s.cash})
    return out
def known_targets(x,v,role):
    # Names are synthetic entity identifiers, not financial state.
    return {'none':[], 'bank':[b.name for b in x.state.banks],
            'firm':[f.name for f in x.state.firms if f.name.split(' / borrower-',1)[0] in SECTOR_MAP],
            'department':[k for k,d in v['advisors']['departments'].items() if d['role']==role],
            'event':[n['id'] for n in v['news']]}
def chart(tape,news=()):
    # Each series indexed to its first visible observation, same color and dash
    # for path and legend. Original observations available at focusable points.
    if len(tape)<2:return '<p>График появится после первых торговых дней.</p>'
    spec=[('usd','#56c4eb',''),('stock_index','#62d5a5','7 4'),('yield_10y','#f5bd71','2 4')]
    series=[]
    for k,color,dash in spec:
        rows=[(i,r[k],r['date']) for i,r in enumerate(tape) if isinstance(r.get(k),(float,int))]
        if len(rows)>1 and rows[0][1]>0:series.append((k,color,dash,[(i,v,dt,100*v/rows[0][1]) for i,v,dt in rows]))
    if not series:return '<p>Недостаточно котировок</p>'
    lo=min([99]+[q[3] for _,_,_,rows in series for q in rows]);hi=max([101]+[q[3] for _,_,_,rows in series for q in rows])
    pos=lambda i,y:(40+520*i/max(1,len(tape)-1),170-140*(y-lo)/(hi-lo))
    svg='<svg class="chart" viewBox="0 0 600 200" role="group" aria-label="Динамика котировок, начало равно 100">'
    for y in (lo,(lo+hi)/2,hi):
        _,py=pos(0,y);svg+=f'<path d="M40 {py} H560" stroke="#435467"/><text x="2" y="{py+4}">{y:.1f}</text>'
    # A marker identifies dated public reports, never an inferred hidden cause.
    dates={r['date']:i for i,r in enumerate(tape)}
    by_date={}
    for n in news:
        if n.get('date') in dates:by_date.setdefault(n['date'],[]).append(n['title'])
    for dt,names in by_date.items():
        a,_=pos(dates[dt],lo);description=dt+' · '+'; '.join(names)
        svg+=f'<path d="M{a:.2f} 22 V170" stroke="#718094" stroke-dasharray="2 5" opacity=".55"/><circle cx="{a:.2f}" cy="20" r="4" fill="#a9bacb" tabindex="0" role="img" aria-label="{e(description)}" data-point="{e(description)}"><title>{e(description)}</title></circle>'
    legends=''
    for k,c,d,rows in series:
        name='USD/RUB' if k=='usd' else label(k)
        legends+=f'<label><input type="checkbox" checked data-series="{k}"><svg width="30" height="12"><path d="M0 6 H30" stroke="{c}" stroke-width="2" stroke-dasharray="{d}"/></svg>{e(name)}</label>'+info(name,'Относительная динамика: первая точка = 100. Точное значение и дата доступны на точках.')
        coords=' '.join(f'{a:.2f},{b:.2f}' for i,_,_,y in rows for a,b in [pos(i,y)])
        svg+=f'<g id="series-{k}"><polyline points="{coords}" fill="none" stroke="{c}" stroke-dasharray="{d}" stroke-width="2.5"/>'
        for i,v,dt,y in rows:
            a,b=pos(i,y);description=f'{name} · {dt} · {fmt(v)}'
            svg+=f'<circle tabindex="0" role="img" aria-label="{e(description)}" data-point="{e(description)}" cx="{a}" cy="{b}" r="4" fill="{c}"><title>{e(description)}</title></circle>'
        svg+='</g>'
    return '<div class="legend">'+legends+'</div>'+svg+'</svg><p id="chart-point" aria-live="polite">Выберите точку для точного значения.</p><small>'+e(tape[0]['date'])+' — '+e(tape[-1]['date'])+' · относительная динамика</small>'
def cap_chart(pubs):
    rows=[(p['period'],p['value'].get('capitalization_gdp_pct')) for p in pubs if p['kind']=='market_capitalization' and isinstance(p['value'],dict)]
    rows=[(d,y) for d,y in rows if isinstance(y,(int,float))]
    if not rows:return '<p class="muted">История капитализации появится после закрытия месяца.</p>'
    hi=max([66]+[y for _,y in rows])*1.1
    pos=lambda i,y:(40+520*i/max(1,len(rows)-1),170-140*y/hi)
    _,goal=pos(0,66)
    points=' '.join(f'{a:.2f},{b:.2f}' for i,(_,y) in enumerate(rows) for a,b in [pos(i,y)])
    svg=f'<svg class="chart" viewBox="0 0 600 200" role="group" aria-label="Капитализация к ВВП, проценты"><path d="M40 {goal} H560" stroke="#f5bd71" stroke-width="2" stroke-dasharray="7 4"/><text x="4" y="{goal+4}">66%</text><polyline points="{points}" fill="none" stroke="#62d5a5" stroke-width="3"/>'
    for i,(dt,y) in enumerate(rows):
        a,b=pos(i,y);description=f'{dt}: {y:.2f}%'
        svg+=f'<circle tabindex="0" role="img" aria-label="{e(description)}" data-point="{e(description)}" cx="{a}" cy="{b}" r="4" fill="#62d5a5"><title>{e(description)}</title></circle>'
    return '<div class="legend"><span style="color:#62d5a5">━━ Капитализация / ВВП, %</span><span style="color:#f5bd71">┄┄ Цель 2030</span></div>'+svg+'</svg><small>'+e(rows[0][0])+' — '+e(rows[-1][0])+'</small>'

def one(form,key,default=''):
    vals=form.get(key,[default])
    if len(vals)!=1:raise ValueError('duplicate field')
    return vals[0]
class Headquarters:
    def __init__(self,role,session=None):
        if role not in ROLE:raise ValueError('role')
        self.role=role;self.session=session or AdvisorSession.create()
        self.token=token_urlsafe(32);self.revision=0;self.journal=[];self.npc_fin_period=''
    def submit(self,form):
        if not compare_digest(one(form,'token'),self.token) or one(form,'revision')!=str(self.revision):raise ValueError('stale or invalid form')
        x=self.session;v=x.view();role=self.role
        if x.finished():raise ValueError('finished')
        cb=CBAction();fin=FinAction();orders=[]
        if role=='cb':
            rate=one(form,'rate')
            if rate:cb=CBAction(rate=float(rate),emergency=one(form,'emergency')=='yes')
        elif one(form,'rate') or one(form,'emergency'):raise ValueError('wrong role')
        if role=='fin':
            changes={k:float(one(form,k)) for k in FIN if one(form,k)}
            if changes:fin=FinAction(replace(x.fin_proposal,**changes))
        elif any(one(form,k) for k in FIN):raise ValueError('wrong role')
        for i in range(3):
            kind=one(form,f'kind{i}')
            if not kind:continue
            t=v['context_help']['actions'].get(kind)
            if not t or t['role']!=role:raise ValueError('wrong role or action')
            target=one(form,f'target{i}') or None
            if t['target']!='none' and target not in known_targets(x,v,role)[t['target']]:raise ValueError('invalid target')
            if t['target']=='none' and target is not None:raise ValueError('unexpected target')
            amount=float(one(form,f'amount{i}','0') or '0')
            if not isfinite(amount):raise ValueError('invalid amount')
            orders.append(Order(role,kind,amount,target))
        # The other player office follows public advisory proposals rather than
        # remaining inert. Existing autonomous votes/constraints still apply.
        npc_fin_period=self.npc_fin_period
        period=x.day.strftime('%Y-%m')
        recommendations={z['department']:z for z in v['advisors']['recommendations']}
        if role=='fin' and x.meeting() and not x.state.institutions.cb_departed:
            move=recommendations.get('monetary',{}).get('suggested',0.)
            cb=CBAction(rate=max(1.,min(35.,v['announced_rate']+move)))
        if role=='cb' and period!=npc_fin_period and not x.state.institutions.fin_departed:
            fiscal=recommendations.get('fiscal',{}).get('suggested',0.)
            debt=recommendations.get('debt',{}).get('suggested',.5)
            fin=FinAction(Fin(spending_adjustment=max(-.4,min(.4,fiscal)),long_share=max(0.,min(1.,debt))))
            npc_fin_period=period
        # Copy-on-submit: invalid orders or failed transitions cannot leave a
        # partially mutated local campaign. No database or production routes.
        candidate=deepcopy(x)
        candidate.step(cb,fin,orders=tuple(orders))
        self.session=candidate;self.revision+=1;self.npc_fin_period=npc_fin_period
        self.journal.append({'date':v['date'],'role':ROLE[role],'rate':cb.rate if role=='cb' else None,'actions':', '.join(v['context_help']['actions'][o.kind]['label'] for o in orders) or 'Нет заявок','fiscal_changes':changes if role=='fin' else {},'next_date':candidate.day.isoformat()})
    def page(self,error=False,network=None):
        x=self.session;v=x.view();role=self.role;h=v['context_help']['metrics'];a=v['authority'];ad=v['advisors'];cap=v['capitalization'];soc=v['society'];market=v['indicative_market']
        departed=x.state.institutions.cb_departed if role=='cb' else x.state.institutions.fin_departed
        titles=[('overview','Рабочий стол'),('decision','Решения'),('calendar','Календарь'),('news','Новости'),('market','Рынки'),('society','Общество'),('banks','Банки и компании'),('fiscal','Бюджет и операции'),('advisors','Департаменты'),('crisis','Кризис'),('journal','Журнал')]
        pubs=v['publications'];latest={p['kind']:p for p in pubs}
        cards=[('announced_rate',v['announced_rate'],'Объявлено'),('usd_indicative',v['usd_indicative'],'Индикативно'),('stock_index',market['stock_index'],'Индикативно'),('yield_10y',market['yield_10y'],'Индикативно'),('capitalization_gdp_pct',cap['capitalization_gdp_pct'],'Модельный ВВП'),('risk_appetite',soc['risk_appetite'],'Игровая оценка')]
        if 'cpi_yoy' in latest:cards.append(('cpi_yoy',latest['cpi_yoy']['value'],latest['cpi_yoy']['period']))
        if 'bank_capital_ratio' in latest:cards.append(('bank_capital_ratio',latest['bank_capital_ratio']['value'],latest['bank_capital_ratio']['period']))
        overview='<div class="kpis">'+''.join('<article><small>'+e(label(k))+help_for(k,h)+'</small><strong>'+e(fmt(val))+'</strong><span>'+e(stamp)+'</span></article>' for k,val,stamp in cards)+'</div>'
        overview+='<div class="split"><article><h3>Состояние штаба</h3>'+value({'staff_remaining':a['staff_remaining'][role],'next_date':v['next_date'],'target_gap_pp':cap['target_gap_pp']},h)+'</article><article><h3>Последние сообщения</h3>'+''.join('<p>'+e(n['title'])+'</p>' for n in v['news'][-3:])+'</article></div>'
        tools={k:t for k,t in v['context_help']['actions'].items() if t['role']==role}
        fields=''
        if role=='cb' and not departed and (v['meeting'] or v['emergency_available']):
            fields='<label>Предложение по ставке, % '+help_for('announced_rate',h)+'<input name="rate" type="number" min="1" max="35" step="any" placeholder="Без изменения"></label>'
            if not v['meeting']:fields+='<label><input type="checkbox" name="emergency" value="yes"> Внеочередное заседание '+info('Внеочередное заседание','Доступно только в кризис, требует предложения ставки и решения совета.')+'</label>'
        fiscal_fields=FIN if network is None else FIN|{
            'spending_adjustment':('Расходы на экономику, трлн ₽',-.4,.4),
            'tax_adjustment':('Налоговая нагрузка, п.п.',-2,2),'fund_draw':('Использование ФНБ, трлн ₽',0,.5),
            'long_share':('Доля длинных ОФЗ',0,1),'recap_budget':('Докапитализация банков, трлн ₽',0,1)}
        if role=='fin' and not departed:
            fields='<details><summary>Налоговые и бюджетные поправки</summary><div class="formgrid">'+''.join(f'<label>{e(n)}'+info(n,'Изменение месячного пакета, требует согласования; пустое поле сохраняет прежнюю заявку.')+f'<input type="number" step="any" min="{lo}" max="{hi}" name="{k}" placeholder="{e(fmt(getattr(x.fin_proposal,k)))}"></label>' for k,(n,lo,hi) in fiscal_fields.items())+'</div></details>'
        opts='<option value="">Не подавать заявку</option>'+''.join(f'<option value="{e(k)}" data-target="{e(t["target"])}" data-min="{t["min"]}" data-max="{t["max"]}" data-help="{e(t["help"])}" data-cost="{t["staff_cost"]}" data-delay="{t["review_days"]}">{e(t["label"])}</option>' for k,t in tools.items())
        target_options=known_targets(x,v,role)
        names={n['id']:n['title'] for n in v['news']}
        targets='<option value="">Без объекта</option>'+''.join(f'<option data-type="{e(typ)}" value="{e(n)}">{e(ad["departments"].get(n,{}).get("label",names.get(n,n)))}</option>' for typ,items in target_options.items() for n in items)
        decision='<p>Выберите до '+('четырёх' if network else 'трёх')+' заявок. Переход выполняется ядром; расходы команды и полномочия проверяются сервером.</p>'
        if v['finished']:decision+='<p>Кампания завершена.</p>'
        elif network and (network['submitted'] or network['deadline_expired'] or departed):decision+='<p>Новые заявки недоступны: проверьте состояние согласования и срок.</p>'
        else:
            if departed:decision+='<p class="alert">Полномочия прекращены. Можно наблюдать за дальнейшим ходом кампании, но не подавать заявки.</p>'
            form='<form id="network-form">' if network else f'<form method="post" action="/turn"><input type="hidden" name="token" value="{e(self.token)}">'
            decision+=form+f'<input type="hidden" name="revision" value="{self.revision}">'+fields
            for i in range(0 if departed else (4 if network else 3)):
                decision+=f'<div class="formgrid slot"><label>Инструмент {i+1}<select name="kind{i}">{opts}</select></label><label>Объём<input name="amount{i}" type="number" step="any" value="0"></label><label>Объект<select name="target{i}">{targets}</select></label><div class="slot-help"><details class="help"><summary aria-label="Справка выбранного инструмента">ⓘ</summary><div role="note">Выберите инструмент.</div></details><small>Выберите инструмент.</small></div></div>'
            decision+='<button type="submit">'+('Подать решение' if network else 'Применить решения и завершить ход')+'</button></form>'
        if network:decision+='<button id="network-retry" type="button" hidden>Повторить отправку</button>'
        decision+='<details><summary>Справочник инструментов и полномочий</summary>'+''.join('<p><b>'+e(t['label'])+'</b>'+info(t['label'],t['help'])+f' <small>Ресурс {t["staff_cost"]}; рассмотрение {t["review_days"]} дн.</small></p>' for t in tools.values())+'</details>'
        schedule=[{'date':d.isoformat(),'kind':'Заседание ЦБ','origin':o} for d,o in meetings() if d>=x.day][:8]
        routine={'cpi_yoy','bank_capital_ratio','budget','quarter_growth_proxy','usd_close','meeting_summary'}
        schedule += [{'date':p['due'].isoformat(),'kind':label(p['kind']),'origin':'Плановая публикация'} for p in x.publications if p['due']>x.day and p['kind'] in routine]
        schedule += [{'date':o['due'].isoformat(),'kind':tools.get(o['kind'],{}).get('label',o['kind']),'origin':'Ожидает рассмотрения'} for o in x.orders if o['role']==role and o['status']=='PENDING']
        if role=='cb':
            schedule += [{'date':o.due.isoformat(),'kind':'Погашение РЕПО / депозита','origin':'Расчётный календарь'} for o in x.facilities.repos+x.facilities.deposits if o.due>=x.day]
        # Future routine dates derive from the public calendar rules alone.
        # Unknown ad-hoc event releases are not scheduled in the UI.
        rules=_config()['publication_rules']
        m=x.day
        for _ in range(2):
            end=next_month(m)-timedelta(days=1)
            for k,lag in [('cpi_yoy','cpi_lag_days'),('bank_capital_ratio','bank_lag_days'),('budget','budget_lag_days'),('quarter_growth_proxy','quarter_growth_proxy_lag_days')]:
                if k=='quarter_growth_proxy' and end.month not in (3,6,9,12):continue
                due=end+timedelta(days=rules[lag])
                if x.day<=due<END:
                    item={'date':due.isoformat(),'kind':label(k),'origin':'Плановая дата (модель)'}
                    if not any(z['date']==item['date'] and z['kind']==item['kind'] for z in schedule):schedule.append(item)
            m=next_month(m)
        schedule.sort(key=lambda q:q['date'])
        news=list(x.news)
        known={n['id'] for n in news}
        news.extend(n for n in v['news'] if n['id'] not in known)
        news_html='<p>220 вымышленных шаблонов; опубликованная информация не раскрывает скрытые последствия.</p><div class="feed">'+''.join('<article><small>'+e(n.get('date',v['date']))+' · '+e(n.get('category',''))+'</small><h3>'+e(n['title'])+'</h3><p>'+e(n['body'])+'</p></article>' for n in reversed(news[-80:]))+'</div>'
        report=released_reports(x,v)
        banks='<p>Синтетические отчёты, доступны после публикации агрегированных банковских данных. Период: '+e(report.get('period','ожидается'))+'</p>'+table(report.get('banks',[]),('name','equity','rwa','status'),h)+table(report.get('firms',[]),('name','debt','cash','ebitda','rating','status'),h)
        if role=='cb':banks+='<h3>Надзорные отчёты</h3>'+value(a['disclosure_report'],h)
        fiscal='<p>Период отчёта: '+e(report.get('fiscal_period','ожидается'))+'</p>'+value(report.get('fiscal',{}),h)
        fiscal+='<h3>Последний бюджет</h3>'+value(latest.get('budget',{}),h)
        fiscal+='<h3>Ликвидность и валютные операции</h3>'+value(a['facilities'],h)+value(v['fx'],h)
        fiscal+='<h3>Расчёты и операции</h3>'+value({k:w for k,w in v['settlement'].items() if k!='portfolio_accounts'},h)
        adv=''
        for k in ('departments','forecasts','recommendations','forecast_quality','investigations','policy_evaluations'):
            data=ad[k]
            if k in ('forecasts','recommendations'):data=[z for z in data if ad['departments'][z['department']]['role']==role]
            if k=='investigations':data=[z for z in data if z['role']==role]
            if network and k in ('departments','forecast_quality'):data={dep:z for dep,z in data.items() if ad['departments'][dep]['role']==role}
            if k=='forecasts':
                data=[z|{'department':ad['departments'][z['department']]['label']} for z in data]
                rendered=table(data,('department','metric_label','issued','target_period','input_vintage','point','low','high','benchmark'),h)
            elif k=='recommendations':
                data=[z|{'department':ad['departments'][z['department']]['label']} for z in data]
                rendered=table(data,('department','as_of','action','suggested','unit','reason','tradeoff'),h)
            elif k=='forecast_quality':
                data=[z|{'department':ad['departments'][dep]['label']} for dep,z in data.items()]
                rendered=table(data,('department','metric','sample','mae','benchmark_mae','rmse','bias','range_coverage_pct'),h)
            else:rendered=value(data,h)
            adv+='<div class="report-block"><h3>'+e(label(k))+help_for(k,h)+'</h3>'+rendered+'</div>'
        order_fields=('id','kind','target','amount','submitted','due','status','actual','executed','package_period')
        orders=[{k:o.get(k) for k in order_fields}|{'kind':tools.get(o['kind'],{}).get('label',o['kind'])} for o in reversed(x.orders) if o['role']==role]
        journal='<label>Поиск в журнале<input id="journal-search" type="search" placeholder="Дата, инструмент, статус"></label>'+table(orders,order_fields,h)+table(list(reversed(self.journal)),('date','role','rate','actions','fiscal_changes','next_date'),h)
        # Fiscal agreement is shown only once the corresponding budget report is public.
        fiscal_status=[{'period':l['calendar']['period'],'status':'PACKAGE_APPROVED' if l['politics']['fiscal_bill']['approved'] else 'PACKAGE_REJECTED'} for _,l in x.closed_months if any(p['kind']=='budget' and p['period']==l['calendar']['period'] for p in pubs)]
        journal+='<h3>Согласования бюджетных пакетов</h3>'+table(fiscal_status,('period','status'),h)
        journal+='<h3>Опубликованные решения и статистика</h3>'+value(list(reversed(pubs[-40:])),h)
        contents=[section('overview','Рабочий стол',overview),section('decision','Стол решений',decision),section('calendar','Календарь',table(schedule,('date','kind','origin'),h)),section('news','Новостная лента',news_html),
          section('market','Финансовые рынки',chart(x.tape[-60:],news)+'<h3>Капитализация и национальная цель</h3>'+cap_chart(pubs)+value(cap,h)+'<h3>Доходность и первичные размещения</h3>'+value({k:a[k] for k in ('total_return_index','issued_proceeds','new_shares','listed_count')},h)+value(v['settlement']['portfolio_accounts'],h)+'<h3>Аукционы ОФЗ</h3>'+value([p for p in pubs if p['kind'] in ('ofz_auction_result','daily_auction_result')][-8:],h)),
          section('society','Общество и инвесторы',value(soc,h)+value(report.get('household_finance',{}),h)),section('banks','Банковский и корпоративный сектор',banks),section('fiscal','Бюджет, долг и операции',fiscal),section('advisors','Аналитические департаменты',adv),
          section('crisis','Кризисный штаб',('<p class="alert">Ежедневный кризисный режим</p>' if v['crisis'] else '<p>Обычный календарный режим</p>')+value(v['external_crisis'],h)+value(v['agents'],h)),section('journal','Журнал решений',journal)]
        page='<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Economy Game · Штаб</title><style>'+CSS+'</style></head><body><aside><div class="brand">ECONOMY<span> / GAME</span></div><small>Исследовательский штаб 15</small><nav>'+''.join(f'<a href="#{k}">{e(n)}</a>' for k,n in titles)+'</nav></aside><main><header><div><small>СИМУЛЯЦИЯ · '+e(v['version'])+'</small><h1>'+e(ROLE[role])+'</h1></div><div class="date"><b>'+e(v['date'])+'</b><span>'+('Кризисный ход' if v['crisis'] else 'До недели')+' · '+e(v['next_date'])+'</span></div></header><p class="notice">Локальная партия · без сохранения и доступа к production. Данные и будущие события вымышлены.</p>'+('<p role="alert" class="alert">Решение отклонено: проверьте полномочия, дату, ресурс и ограничения инструмента. Ход не изменён.</p>' if error else '')+''.join(contents)+'</main><script>'+JS+'</script></body></html>'
        if network:
            # Only public/role-scoped network metadata, never a raw save.
            status='Ваше решение сохранено. Ожидается партнёр.' if network['submitted'] else 'Ожидается ваше решение.'
            if departed:status='Полномочия прекращены.'
            if v['finished']:status='Кампания завершена.'
            elif network['deadline_expired']:status='Срок истёк. Для продолжения нужно согласие обеих сторон.'
            context={'id':network['id'],'role':role,'revision':self.revision,'decision_until':network['decision_until']}
            if role=='fin':context['fiscal']=asdict(x.fin_proposal)
            toolbar='<div id="network-context" data-context="'+e(json.dumps(context,ensure_ascii=False))+'"><a href="/">К списку кампаний</a> <button id="network-refresh" type="button">Обновить состояние</button> <p id="network-barrier">'+e(status)+'</p><p>Ход '+str(self.revision)+' · Срок UTC: '+e(network['decision_until'])+info('Срок решения','24 часа в обычном режиме, 2 часа в кризисе. Просрочка приостанавливает кампанию без автоматического изменения экономики; оба участника могут согласовать продление.')+'</p>'
            if network['deadline_expired'] and not v['finished']:toolbar+='<button id="network-renew" type="button">'+('Подтвердить продление повторно' if network['renew_requested'] else 'Согласовать продление')+'</button>'
            toolbar+='<p id="network-message" role="status" aria-live="polite"></p></div>'
            page=page.replace('<style>'+CSS+'</style>','<link rel="stylesheet" href="/terminal16.css">').replace('<script>'+JS+'</script>','<script src="/terminal16.js"></script>')
            page=page.replace('Исследовательский штаб 15','Совместный исследовательский штаб 16').replace('<p class="notice">Локальная партия · без сохранения и доступа к production. Данные и будущие события вымышлены.</p>',toolbar+'<p class="notice">Совместная исследовательская партия · отдельная БД. Данные вымышлены.</p>')
            page=page.replace('style="color:#62d5a5"','class="cap-actual"').replace('style="color:#f5bd71"','class="cap-goal"')
        return page

CSS="""
:root{color-scheme:dark;--bg:#0d141e;--panel:#141f2d;--line:#2a3b4e;--ink:#edf2f7;--muted:#a9bacb;--accent:#70d5bb}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 system-ui,sans-serif;display:grid;grid-template-columns:215px minmax(0,1fr)}
aside{position:sticky;top:0;height:100dvh;padding:24px 16px;border-right:1px solid var(--line);overflow:auto}.brand{font-weight:800;letter-spacing:1px}.brand span{color:var(--accent)}small,.muted,.notice{color:var(--muted)}nav{display:grid;gap:4px;margin-top:24px}a{color:var(--muted);text-decoration:none;padding:8px 10px;border-radius:4px}a:hover,a:focus{background:var(--panel);color:var(--ink)}main{min-width:0;padding:24px;max-width:1450px}header{display:flex;justify-content:space-between;align-items:center;gap:12px;border-bottom:1px solid var(--line);padding-bottom:14px}h1{font-size:23px;margin:4px 0}h2{font-size:18px;margin:0 0 14px}h3{font-size:14px;margin:12px 0}section{margin:18px 0;padding:18px;background:var(--panel);border:1px solid var(--line);border-radius:8px;scroll-margin-top:12px}.date{display:grid;text-align:right}.date span{color:var(--muted)}.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px}.kpis article,article{background:var(--bg);border:1px solid var(--line);padding:12px;border-radius:5px;min-width:0}.kpis strong{display:block;font-size:26px;font-variant-numeric:tabular-nums;color:var(--accent)}.kpis span{font-size:11px;color:var(--muted)}.split{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:12px}.feed{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px}.feed p{margin:4px 0}.scroll{overflow:auto;max-width:100%;margin:10px 0}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:8px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--muted);white-space:nowrap}td{min-width:80px}dl{display:grid;grid-template-columns:minmax(110px,1fr) minmax(0,2fr);gap:4px 12px;margin:8px 0;overflow-wrap:anywhere}dt{color:var(--muted)}dd{margin:0;min-width:0}ul.records{list-style:none;padding:0;margin:6px 0}ul.records>li{border-bottom:1px solid var(--line);padding:6px 0}details{margin:7px 0}summary{cursor:pointer;color:var(--accent)}details.help{display:inline-block;margin:0 4px;position:relative;vertical-align:middle}details.help summary{list-style:none;display:inline;color:var(--accent);font-size:15px}details.help summary::-webkit-details-marker{display:none}details.help>div{position:fixed;z-index:20;bottom:16px;left:50%;transform:translateX(-50%);width:min(440px,calc(100vw - 32px));padding:16px;background:#223447;border:1px solid #6691a4;border-radius:6px;box-shadow:0 8px 30px #0008;color:var(--ink);white-space:normal}.formgrid{display:grid;grid-template-columns:2fr 1fr 2fr;gap:8px;margin:10px 0}label{min-width:0;color:var(--muted)}input:not([type=checkbox]),select{display:block;width:100%;min-width:0;background:var(--bg);color:var(--ink);border:1px solid var(--line);padding:10px;border-radius:4px;font:inherit}button{background:var(--accent);color:#08241b;border:0;border-radius:4px;padding:12px 18px;font:inherit;font-weight:700;cursor:pointer}button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible,a:focus-visible,circle:focus{outline:2px solid #f5bd71;outline-offset:3px}.alert{border-left:3px solid #f5bd71;padding:12px;background:#362c23;color:#ffddad}.legend{display:flex;flex-wrap:wrap;gap:7px;align-items:center}.legend label{display:flex;align-items:center;gap:5px}.chart{width:100%;max-height:300px;display:block}.chart text{fill:var(--muted);font-size:10px}.chart circle{cursor:pointer}.chart g.hidden{display:none}.slot-help{grid-column:1/-1}.report-block{border-top:1px solid var(--line);margin-top:16px;padding-top:8px}nav a[aria-current=page]{background:var(--panel);color:var(--accent);border-left:2px solid var(--accent)}section[hidden]{display:none}
@media(max-width:740px){body{display:block}aside{position:sticky;top:0;z-index:10;background:var(--bg);height:auto;padding:10px 12px;border-right:0;border-bottom:1px solid var(--line)}nav{display:flex;overflow:auto;white-space:nowrap;margin-top:10px}main{padding:10px}header{align-items:flex-start}h1{font-size:18px}.date{font-size:12px}section{padding:12px}.split,.formgrid{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.kpis strong{font-size:21px}dl{grid-template-columns:minmax(85px,1fr) minmax(0,1fr);gap:4px}.feed{grid-template-columns:1fr}}
"""
JS="""
document.querySelectorAll('.help').forEach(d=>d.addEventListener('toggle',()=>{if(d.open)document.querySelectorAll('.help[open]').forEach(x=>{if(x!==d)x.open=false})}));
document.addEventListener('keydown',ev=>{if(ev.key==='Escape'){let d=document.querySelector('.help[open]');if(d){d.open=false;d.querySelector('summary').focus()}}});
const sections=Array.from(document.querySelectorAll('main>section'));
function showPanel(){let key=location.hash.slice(1);if(!sections.some(s=>s.id===key))key='overview';sections.forEach(s=>s.hidden=s.id!==key);document.querySelectorAll('nav a').forEach(a=>{if(a.hash==='#'+key)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')})}
window.addEventListener('hashchange',()=>{showPanel();window.scrollTo(0,0)});showPanel();
document.querySelectorAll('.slot').forEach(slot=>{let k=slot.querySelector('select'),a=slot.querySelector('input'),t=slot.querySelectorAll('select')[1];function sync(){let o=k.selectedOptions[0];slot.querySelector('.slot-help [role=note]').textContent=o.dataset.help||'Выберите инструмент.';slot.querySelector('.slot-help small').textContent=k.value?'Ресурс: '+o.dataset.cost+' · рассмотрение: '+o.dataset.delay+' дн.':'Выберите инструмент.';a.min=o.dataset.min||0;a.max=o.dataset.max||0;a.value=o.dataset.min>0?o.dataset.min:0;t.value='';Array.from(t.options).forEach(p=>{p.hidden=!!p.value&&p.dataset.type!==o.dataset.target});t.disabled=!o.dataset.target||o.dataset.target==='none';a.disabled=!k.value}k.addEventListener('change',sync);sync()});
document.querySelectorAll('[data-series]').forEach(c=>{
    const group=document.getElementById('series-'+c.dataset.series);
    const sync=()=>{group.style.display=c.checked?'':'none';group.style.visibility=c.checked?'visible':'hidden';group.setAttribute('aria-hidden',String(!c.checked));group.querySelectorAll('[tabindex]').forEach(p=>p.setAttribute('tabindex',c.checked?'0':'-1'))};
    c.addEventListener('input',sync);c.addEventListener('change',sync);sync();
});
document.querySelectorAll('[data-point]').forEach(p=>['focus','mouseenter','click'].forEach(ev=>p.addEventListener(ev,()=>{let point=document.getElementById('chart-point');if(point)point.textContent=p.dataset.point})));
document.getElementById('journal-search').addEventListener('input',ev=>document.querySelectorAll('#journal tbody tr').forEach(r=>r.hidden=!r.textContent.toLowerCase().includes(ev.target.value.toLowerCase())));
"""
def serve(role,port,headquarters=None):
    app=Headquarters(role) if headquarters is None else headquarters
    class Handler(BaseHTTPRequestHandler):
        def send_page(self,status=200,error=False):
            body=app.page(error).encode()
            self.send_response(status);self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store')
            self.send_header('X-Frame-Options','DENY');self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers();self.wfile.write(body)
        def allowed_host(self):return self.headers.get('Host')==f'127.0.0.1:{port}'
        def do_GET(self):
            if not self.allowed_host() or urlsplit(self.path).path!='/':self.send_error(404);return
            self.send_page()
        def do_POST(self):
            if not self.allowed_host() or self.path!='/turn':self.send_error(404);return
            if self.headers.get('Origin') not in (None,f'http://127.0.0.1:{port}'):self.send_error(403);return
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=16384:raise ValueError('size')
                if self.headers.get_content_type()!='application/x-www-form-urlencoded':raise ValueError('type')
                app.submit(parse_qs(self.rfile.read(n).decode(),keep_blank_values=True,max_num_fields=40))
            except (ValueError,TypeError,UnicodeError):
                self.send_page(400,True);return
            self.send_response(303);self.send_header('Location','/#journal');self.end_headers()
    HTTPServer(('127.0.0.1',port),Handler).serve_forever()
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--role',choices=ROLE,default='cb');p.add_argument('--port',type=int,default=8795)
    args=p.parse_args();serve(args.role,args.port)
