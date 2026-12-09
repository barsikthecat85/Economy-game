"""Solo presentation only. Reads released observations, never hidden state.

No engine changes, no private replay data or future scenario/seed in HTML.
The previous role-scoped reports and form remain present and usable.
"""
import re
from math import expm1,isfinite
from .headquarters15 import e,fmt,info,help_for,label
from .calendar_lab import meetings

STATUS={'PENDING':'На рассмотрении','EXECUTED':'Исполнено','PARTIAL':'Частично исполнено','REJECTED':'Отклонено',
        'MONTHLY_PROPOSAL':'В месячном пакете','PACKAGE_APPROVED':'Пакет утверждён','PACKAGE_REJECTED':'Пакет отклонён','SUPERSEDED':'Заменено новой заявкой'}

def panel(title,body,open_=False):
    return '<details class="desk-disclosure"'+(' open' if open_ else '')+'><summary>'+e(title)+'</summary><div class="desk-detail">'+body+'</div></details>'

def latest(v,kind):
    rows=[p for p in v['publications'] if p['kind']==kind and p['due']<=v['date']]
    return max(rows,key=lambda p:(p['period'],p['due'])) if rows else None

def metric(title,value,sub,help_):
    return '<article class="desk-kpi"><small>'+e(title)+info(title,help_)+'</small><strong>'+e(value)+'</strong><span>'+e(sub)+'</span></article>'

def stat(v,kind,title,suffix,help_):
    p=latest(v,kind)
    val=p['value'] if p else None
    if isinstance(val,dict):val=val.get('deficit')
    return metric(title,fmt(val)+suffix if val is not None else '—',
        'Период '+p['period']+' · опубликовано '+p['due'] if p else 'Ожидается публикация',help_)

def summary(v,role,revision,last):
    market=v['indicative_market'];rate=v['announced_rate']
    headline=metric('Ключевая ставка',fmt(rate)+'%','Объявленная ставка','Ставка утверждается советом. Предложение игрока не гарантирует утверждение.')
    headline+=stat(v,'cpi_yoy','Инфляция, г/г','%','Последний опубликованный показатель; не текущая скрытая инфляция.')
    if role=='cb':
        headline+=metric('USD/RUB',fmt(v['usd_indicative'])+' ₽','Текущая индикация','Рост USD/RUB означает ослабление рубля.')
        headline+=stat(v,'bank_capital_ratio','Капитал банков / RWA','%','Опубликованная достаточность капитала.')
    else:
        headline+=stat(v,'budget','Дефицит бюджета',' трлн ₽','Последний опубликованный месячный дефицит, не остаток казначейства.')
        headline+=metric('ОФЗ · 10 лет',fmt(market['yield_10y'])+'%','Текущая индикация','Доходность, не цена и не полная доходность облигации.')
    headline+=stat(v,'quarter_growth_proxy','Рост экономики','%','Игровая квартальная оценка, доступная после публикации.')
    headline+=metric('Ресурс ведомства',fmt(v['authority']['staff_remaining'][role]),'На текущий период','Каждая заявка требует ресурса команды; ограничения проверяет сервер.')
    meeting=next((d.isoformat() for d,_ in meetings() if d.isoformat()>=v['date']),None)
    meeting_text='Сегодня' if v['meeting'] else meeting or 'За горизонтом кампании'
    event='<div class="desk-event"><div><small>Ближайшее заседание ЦБ</small><b>'+e(meeting_text)+'</b></div><div><small>Следующая граница хода</small><b>'+e(v['next_date'])+'</b></div><a href="#calendar">Весь календарь →</a></div>'
    news=''.join('<li><small>'+e(n.get('date',v['date']))+'</small> '+e(n['title'])+'</li>' for n in reversed(v['news'][-3:]))
    if not news:news='<li>Новых сообщений нет</li>'
    return '<div class="desk-kpis">'+headline+'</div>'+event+'<div class="desk-brief"><article><h3>Последние сообщения</h3><ul>'+news+'</ul><a href="#news">Все новости →</a></article>'+feedback(v,role,last)+'</div>'

def feedback(v,role,last):
    rows=[]
    if last:
        rows.append('<p>Ход '+e(last['date'])+' → '+e(last['next_date'])+' сохранён.</p>')
    p=latest(v,'key_rate_decision')
    if p:
        z=p['value']
        rows.append('<p><b>Совет ЦБ · '+e(p['period'])+'</b><br>Предложение '+e(fmt(z['proposal']))+'% → ставка '+e(fmt(z['rate']))+'%. '+('Утверждено.' if z.get('approved') else 'Предложение не утверждено.')+'</p>')
    tools=v['context_help']['actions']
    own=[o for o in v['authority']['pending_orders'] if o['role']==role]
    for o in reversed(own[-3:]):
        name=tools.get(o['kind'],{}).get('label',o['kind'])
        s=STATUS.get(o['status'],o['status'])
        actual=' · факт '+fmt(o['actual']) if o.get('actual') is not None else ''
        rows.append('<p><b>'+e(name)+'</b><br>'+e(s+actual)+' · '+e(o['due'])+'</p>')
    if role=='fin' and last and last.get('fiscal_changes'):
        rows.append('<p>Бюджетное предложение сохранено; исполнение зависит от согласования пакета и финансирования.</p>')
    return '<article id="desk-feedback"><h3>Что произошло после решения'+info('Обратная связь','Статусы собственных заявок и опубликованное решение совета. Не оценка ещё не опубликованных последствий.')+'</h3>'+(''.join(rows) if rows else '<p>Здесь появятся итоги первого хода.</p>')+'<a href="#journal">Журнал решений →</a></article>'

def spark(tape,key,title):
    rows=[(r['date'],float(r[key])) for r in tape if isinstance(r.get(key),(int,float)) and isfinite(r[key])]
    if len(rows)<2:return '<p class="muted">История появится после первых торговых дней.</p>'
    lo=min(y for _,y in rows);hi=max(y for _,y in rows)
    span=max(hi-lo,abs(hi)*.001,.001)
    coords=' '.join(f'{4+292*i/(len(rows)-1):.2f},{60-52*(y-lo)/span:.2f}' for i,(_,y) in enumerate(rows))
    return '<svg class="desk-spark" viewBox="0 0 300 68" role="img" aria-label="'+e(title+' '+rows[0][0]+' — '+rows[-1][0])+'"><title>'+e(title)+'</title><path d="M4 60 H296" stroke="currentColor" opacity=".2"/><polyline points="'+coords+'" fill="none" stroke="currentColor" stroke-width="2.5"/></svg><small>'+e(rows[0][0]+' · '+fmt(rows[0][1])+' → '+rows[-1][0]+' · '+fmt(rows[-1][1]))+'</small>'

def market_card(tape,key,name,current,suffix,pp=False):
    rows=[r for r in tape if isinstance(r.get(key),(int,float)) and isfinite(r[key])]
    change='Нет двух торговых наблюдений'
    if len(rows)>=2 and (pp or rows[-2][key]!=0):
        a,b=rows[-2:];delta=b[key]-a[key] if pp else 100*(b[key]/a[key]-1)
        change=f'{delta:+.2f} '+('п.п.' if pp else '%')+' · '+a['date']+' → '+b['date']
    return '<article class="desk-market"><small>'+e(name)+info(name,'Текущее индикативное значение может отличаться от последней точки графика. Изменение рассчитано по двум последним торговым наблюдениям; не прогноз.')+'</small><strong>'+e(fmt(current)+suffix)+'</strong><span>'+e(change)+'</span>'+spark(rows,key,name)+'</article>'

CHANNELS=(
('Валюта','Ставка и экспортная выручка; торговые расчёты; санкции и внешняя напряжённость; интервенции','Дни и месячное закрытие','В модели рост ставки относительно предыдущей и положительный торговый баланс могут поддерживать рубль. Внешний стресс и валютные покупки действуют в обратном направлении.'),
('Акции','Стоимость капитала, доходности ОФЗ, рост, нефть, кредитные потери и риск','Реакция на новости в течение дня; фундаментальная оценка на закрытии месяца','Рост доходностей оказывает давление на оценки; рост экономики и прибыли может поддерживать акции. Реакция зависит от сектора.'),
('ОФЗ и корпоративные облигации','Ключевая ставка, инфляционные ожидания, долг, спрос на аукционах, кредитный риск','Дни и месяцы','Доходности ОФЗ реагируют на ставку, ожидания и риск. Рост доходности обычно снижает цену уже выпущенной облигации; дефолты и спреды влияют на корпоративный индекс.'))
def market(v,tape,last_date=None):
    # Tape is the actual past indicative series; no monthly bridge or latent
    # state is rendered. FX impact is the recorded operation-local log impact.
    tape=[r for r in tape if r['date']<=v['date']][-30:]
    q=v['indicative_market']
    cards=market_card(tape,'usd','USD/RUB',v['usd_indicative'],' ₽')+market_card(tape,'stock_index','Индекс акций',q['stock_index'],'')+market_card(tape,'yield_10y','Доходность ОФЗ · 10 лет',q['yield_10y'],'%',True)
    fx=[]
    for t in v['fx']['fx_transactions']:
        if t['date']>v['date'] or last_date and t['date']<last_date:continue
        side='покупка' if t['fx_bn']>0 else 'продажа'
        impact=100*expm1(t['log_impact'])
        fx.append('<li>'+e(t['date']+' · '+('ЦБ' if t['role']=='cb' else 'Минфин')+' · '+side+' '+fmt(abs(t['fx_bn']))+' млрд · прямой модельный импульс USD/RUB '+f'{impact:+.3f}%')+'</li>')
    facts=[]
    p=latest(v,'key_rate_decision')
    if p and (not last_date or p['due']>=last_date):
        facts.append('<li>'+e(p['due']+' · объявлена ставка '+fmt(p['value']['rate'])+'%; предложение '+fmt(p['value']['proposal'])+'%')+'</li>')
    for p in v['publications']:
        if p['due']>v['date'] or not last_date or p['due']<last_date:continue
        if p['kind'] in ('daily_auction_result','ofz_auction_result','external_crisis_notice','cpi_yoy','budget','bank_capital_ratio'):
            facts.append('<li>'+e(p['due']+' · '+label(p['kind']))+'</li>')
    news=[n for n in v['news'] if n.get('date','')<=v['date'] and (not last_date or n.get('date','')>=last_date)]
    channels=''.join('<article><h3>'+e(name)+info(name,why)+'</h3><p>'+e(drivers)+'</p><small>'+e(horizon)+'</small></article>' for name,drivers,horizon,why in CHANNELS)
    return '<p class="desk-eyebrow">Наблюдаемые котировки · последние 30 торговых наблюдений</p><div class="desk-market-grid">'+cards+'</div><div class="desk-facts"><h3>Подтверждённые события и операции'+info('Факты и причинность','Совпадение по времени не устанавливает причину движения. Точный прямой импульс приводится только для записанных валютных операций, отдельно от общего изменения курса.')+'</h3><p class="muted">С последнего хода. Не полное разложение доходности.</p><ul>'+(''.join(facts[-8:]+fx[-6:]) or '<li>Нет подтверждённых рыночных операций или новых ключевых публикаций за этот интервал.</li>')+'</ul>'+panel('Новости за тот же интервал','<ul>'+''.join('<li>'+e(n.get('date','')+' · '+n['title'])+'</li>' for n in news[-7:])+'</ul>' if news else '<p>Нет сообщений.</p>')+'</div><h3>Как рынки реагируют · модельные каналы, не атрибуция</h3><p class="muted">Точный вклад прочих факторов не записывается ядром. Направления условны; одновременно действуют другие шоки.</p><div class="desk-channel-grid">'+channels+'</div>'

GROUPS={
'cb':(('Денежная политика',('guidance','consult_board')),('Валютный рынок',('cb_fx',)),('Ликвидность',('repo7','deposit1','haircut','reserve_buffer')),('Банковский надзор',('prudential_review','bank_inspection','bank_prescription','resolution_referral','bank_recovery')),('Инфраструктура',('infrastructure_review',))),
'fin':(('Бюджет и резервы',('budget_plan','reserve_plan','budget_payment','recap_plan','consult_cabinet')),('Государственный долг',('auction2','auction10','debt_mix')),('Валютный рынок',('fin_fx',)),('Рынок капитала',('ipo','spo')))}
def actions(v,role):
    tools={k:t for k,t in v['context_help']['actions'].items() if t['role']==role}
    used=set();groups=[]
    for name,keys in GROUPS[role]:
        group=[k for k in keys if k in tools]
        if group:groups.append((name,group));used.update(group)
    rest=[k for k in tools if k not in used]
    if rest:groups.append(('Аналитика и остальные полномочия',rest))
    result=''
    for name,keys in groups:
        buttons=''.join('<div class="desk-action"><button type="button" class="desk-tool" data-tool="'+e(k)+'">'+e(tools[k]['label'])+'</button>'+info(tools[k]['label'],tools[k]['help'])+'</div>' for k in keys)
        result+=panel(name,'<div class="desk-action-grid">'+buttons+'</div>',True)
    return '<h3>Инструменты ведомства'+info('Инструменты','Нажатие добавляет инструмент в первый свободный слот. До четырёх заявок за ход; параметры и объекты уточняются ниже.')+'</h3>'+result

def rate_control(v):
    today=bool(v['meeting']);emergency=bool(v['emergency_available']) and not today
    when=next((d.isoformat() for d,_ in meetings() if d.isoformat()>=v['date']),None)
    actual=' name="rate"' if today or emergency else ''
    notice='Сегодня заседание: предложение уйдёт на голосование.' if today else 'Вне заседания: сохраняется только черновик. Для подачи сейчас требуется внеочередное заседание.' if emergency else 'Между заседаниями ставка не меняется. Подготовьте черновик к '+(when or 'следующему заседанию')+'.'
    # Actual field on eligible dates only; never submit a draft by name.
    return '<article id="desk-rate"><h3>Ключевая ставка · '+e(fmt(v['announced_rate']))+'%'+info('Решение по ставке','Совет может изменить или отклонить предложение. В обычный день можно только подготовить черновик.')+'</h3><p>'+e(notice)+'</p><div class="desk-rate-row"><button type="button" data-rate-step="-0.25" aria-label="Снизить предложение на 0,25 п.п.">−</button><label>Предлагаемая ставка, %<input id="desk-rate-input"'+actual+' type="number" min="1" max="35" step="any" placeholder="'+e(fmt(v['announced_rate']))+'" data-current="'+e(v['announced_rate'])+'"></label><button type="button" data-rate-step="0.25" aria-label="Повысить предложение на 0,25 п.п.">+</button></div><div class="desk-buttons"><button id="desk-save-rate" type="button">Сохранить черновик</button><button id="desk-clear-rate" type="button">Очистить</button></div><p id="desk-draft-status" role="status" class="muted">Черновик хранится в этом браузере, не является решением совета.</p>'+('<label><input type="checkbox" name="emergency" value="yes"> Запросить внеочередное заседание '+info('Внеочередное заседание','Требует предложения ставки и решения совета.')+'</label>' if emergency else '')+'</article>'

def split_section(page,key):
    match=re.search(r'<section id="'+re.escape(key)+r'">(<h2>[^<]*</h2>)(.*?)</section>',page,re.S)
    if not match:raise AssertionError(key)
    return match
def rewrite(page,key,fn):
    m=split_section(page,key)
    return page[:m.start()]+f'<section id="{key}">'+m[1]+fn(m[2])+'</section>'+page[m.end():]

def enhance(page,v,role,tape,revision,journal,active):
    last=journal[-1] if journal else None
    page=page.replace('<body>','<body class="desk21">',1)
    page=page.replace('Одиночный экономический штаб','Одиночный экономический штаб · GAME-21')
    page=page.replace('>Рабочий стол</a>','>Управление</a>',1)
    page=page.replace('>Решения</a>','>Инструменты</a>',1)
    page=page.replace('>Бюджет и операции</a>','>Бюджет</a>',1)
    page=page.replace('<h2>Рабочий стол</h2>','<h2>Ваш рабочий стол</h2>',1)
    page=rewrite(page,'overview',lambda old:summary(v,role,revision,last)+panel('Все исходные показатели штаба',old))
    page=rewrite(page,'market',lambda old:market(v,tape,last['date'] if last else None)+panel('Подробные графики, капитализация, облигации и портфели',old))
    for k,title in (('calendar','Полный календарь'),('news','Архив новостей'),('banks','Отчётность и надзор'),('society','Подробности общества и инвесторов'),('fiscal','Подробности бюджета и операций'),('advisors','Все прогнозы, рекомендации и расследования'),('crisis','Подробности кризиса и агентов'),('journal','Полный журнал')):
        # Keep calendar/news/journal usable by default; collapse report-heavy tabs.
        if k not in ('calendar','news','journal'):page=rewrite(page,k,lambda old,title=title:panel(title,old,False))
    if active and not v['finished']:
        primary='Подготовить решение по ставке' if role=='cb' else 'Изменить бюджет и налоги'
        page=page.replace('<h2>Ваш рабочий стол</h2>','<div class="desk-heading"><h2>Ваш рабочий стол</h2><a class="desk-primary" href="#decision">'+e(primary)+' →</a></div>',1)
        def decisions(old):
            if role=='cb':
                old=re.sub(r'<label>Предложение по ставке, % .*?</label>(?:<label><input type="checkbox" name="emergency".*?</label>)?', '',old,count=1,flags=re.S)
                old=old.replace(f'<input type="hidden" name="revision" value="{revision}">',f'<input type="hidden" name="revision" value="{revision}">'+rate_control(v),1)
            else:
                old=old.replace('<details><summary>Налоговые и бюджетные поправки','<details class="desk-disclosure" open><summary>Бюджет, налоги и расходы',1)
            first=old.find('<div class="formgrid slot">')
            if first<0:raise AssertionError('missing slots')
            old=old[:first]+actions(v,role)+'<h3 id="desk-queue">Заявки на этот ход</h3>'+old[first:]
            old=old.replace('<button type="submit">Подать решение</button>','<div class="desk-submit"><button type="submit">Подать решение</button><button type="button" id="desk-advance">До ближайшего события</button>'+info('До ближайшего события','До шести обычных ходов без новых заявок; остановка перед заседанием, в кризисе, при новой ключевой публикации, изменении статуса заявки или заметном рыночном движении. Не отправляет черновик.')+'</div>',1)
            return old
        page=rewrite(page,'decision',decisions)
    return page
