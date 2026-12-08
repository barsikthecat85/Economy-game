"""Static offline briefing preview. No forms, server or production integration."""
from html import escape
from .game12 import AuthoritySession

def briefing(session,role):
    if role not in ('cb','fin'):raise ValueError('role')
    v=session.view();h=v['context_help']
    def info(label,body):
        return '<details class="help"><summary aria-label="'+escape('Справка: '+label,quote=True)+'">ⓘ</summary><p>'+escape(body)+'</p></details>'
    rows=[]
    for k,t in h['actions'].items():
        if t['role']==role:rows.append('<li><strong>'+escape(t['label'])+'</strong> '+info(t['label'],t['help'])+'<small>Ресурс: '+str(t['staff_cost'])+'; рассмотрение: '+str(t['review_days'])+' дн.</small></li>')
    a=v['authority'];metrics={**a['facilities'],**{k:x for k,x in a.items() if isinstance(x,(int,float))},**{k:x for k,x in v['capitalization'].items() if k in h['metrics']}}
    labels={'free_liquidity':'Свободная ликвидность','repo_principal':'Основной долг РЕПО','repo_interest':'Начисленные проценты РЕПО','repo_arrears':'Просрочка РЕПО','cb_deposits':'Депозиты в ЦБ','collateral_limit':'Лимит обеспечения','haircut_pct':'Дисконт, %','reserve_floor':'Защитный буфер','period_net_interest':'Чистые проценты','investor_cash':'Деньги инвесторов','issued_proceeds':'Первичные размещения','pending_issuer_cash':'Поступления до закрытия','new_shares':'Новые акции','listed_count':'Листингованные группы','total_return_index':'Индекс полной доходности','capitalization_trn':'Капитализация','gdp_annualized_proxy_trn':'Годовой ВВП (прокси)','capitalization_gdp_pct':'Капитализация / ВВП, %','target_2030_pct':'Цель 2030, %','target_gap_pp':'Разрыв с целью, п.п.','sector_value_trn':'Оценки по секторам','shares_fixed':'Фиксированное число акций'}
    if 'fx' in v:
        labels.update(cb_fx='Валютный резерв ЦБ',fin_fx='Валютный резерв Минфина',fin_rub='Рублёвый резерв Минфина',bank_fx='Валюта банков',cb_rub_issued='Чистая рублёвая эмиссия',fx_transactions='Валютные сделки',severe_conflict_active='Масштабная эскалация',severe_conflict_occurred='Эскалация в прошлом',severe_conflict_start='Начало эскалации')
        metrics.update(v['fx']);metrics.update(v['external_crisis'])
    if 'settlement' in v:
        labels.update(portfolio_accounts='Портфели инвесторов',passive_equity_value='Капитализация пассивных владельцев',daily_auction_gross='Предварительные размещения ОФЗ',budget_prepaid='Досрочные бюджетные платежи',treasury_escrow='Остаток расчётного счёта',secondary_turnover='Вторичный оборот',delisted_issuers='Делистинг эмитентов',private_recap_total='Частный капитал банков',pending_private_recap='Ожидающие взносы',tracked_coupons_received='Полученные купоны',tracked_redemptions_received='Погашенный номинал',settlement_transactions='Расчётные операции',actor_objectives='Цели агентов',actor_messages='Сообщения агентов',cash='Денежные средства',equity_value='Стоимость акций',ofz_principal='Номинал ОФЗ',coupon_arrears='Купонная просрочка',equity_positions='Позиции по акциям')
        metrics.update({k:x for k,x in v['settlement'].items() if k!='portfolio_accounts'})
        metrics.update(v['agents'])
    stats=[]
    if 'advisors' in v:
        a14=v['advisors']
        titles={'departments':'Аналитические департаменты','forecasts':'Прогнозы департаментов','recommendations':'Рекомендации','forecast_quality':'Качество прогнозов','forecast_evaluations':'Ошибки прогнозов','investigations':'Расследования событий','policy_evaluations':'Оценка последствий решений','point':'Центральная оценка','low':'Нижняя граница','high':'Верхняя граница','input_vintage':'Период данных','target_period':'Целевой период','issued':'Дата прогноза','benchmark':'Наивный прогноз','sample':'Наблюдений','mae':'MAE','rmse':'RMSE','bias':'Смещение','benchmark_mae':'MAE наивного прогноза','range_coverage_pct':'Покрытие диапазоном, %','actual':'Опубликованный факт','error':'Ошибка','absolute_error':'Абсолютная ошибка','squared_error':'Квадрат ошибки','benchmark_absolute_error':'Ошибка наивного прогноза','inside_range':'В диапазоне','suggested':'Предложение','tradeoff':'Компромисс','confidence':'Достаточность свидетельств','hypotheses':'Гипотезы','evidence':'Свидетельства','finding':'Вывод','hold_rate':'Прежняя ставка','neutral_fiscal':'Без новых бюджетных мер','delta_vs_reference':'Разница с альтернативой','cpi_yoy':'Инфляция, %','bank_capital_ratio':'Капитал / RWA, %','budget':'Дефицит, трлн ₽','usd_close':'Курс USD/RUB','quarter_growth_proxy':'Темп роста за квартал (прокси), %'}
        def render_value(x):
            if isinstance(x,dict):return '<dl>'+''.join('<dt>'+escape(titles.get(k,k))+' '+(info(titles.get(k,k),h['metrics'][k]['help']) if k in h['metrics'] else '')+'</dt><dd>'+render_value(vv)+'</dd>' for k,vv in x.items())+'</dl>'
            if isinstance(x,list):return '<ul>'+''.join('<li>'+render_value(vv)+'</li>' for vv in x)+'</ul>'
            if x is None:return 'Нет данных'
            if isinstance(x,bool):return 'Да' if x else 'Нет'
            return escape(str(round(x,4) if type(x) is float else x))
        for k in ('departments','forecasts','recommendations','forecast_quality','forecast_evaluations','investigations','policy_evaluations'):
            value=a14[k]
            if k in ('forecasts','recommendations'):value=[x for x in value if a14['departments'][x['department']]['role']==role]
            stats.append('<li><h3>'+escape(titles[k])+' '+info(titles[k],h['metrics'][k]['help'])+'</h3>'+render_value(value)+'</li>')
    if 'settlement' in v:
        portfolios=[]
        for name,account in v['settlement']['portfolio_accounts'].items():
            portfolios.append('<h4>'+escape({'retail':'Частные инвесторы','funds':'Фонды','banks':'Банки','other':'Прочие инвесторы'}.get(name,name))+'</h4><ul>'+''.join('<li>'+escape(labels[k])+' '+info(labels[k],h['metrics'][k]['help'])+'<strong>'+escape(str(round(x,4) if type(x) is float else x))+'</strong></li>' for k,x in account.items())+'</ul>')
        stats.append('<li>Портфели инвесторов '+info('Портфели инвесторов',h['metrics']['portfolio_accounts']['help'])+''.join(portfolios)+'</li>')
    for k,x in metrics.items():
        stats.append('<li>'+escape(labels.get(k,k))+' '+info(labels.get(k,k),h['metrics'][k]['help'])+'<strong>'+escape(str(round(x,4) if type(x) is float else x))+'</strong></li>')
    for k,label in [('staff_remaining','Ресурс команды'),('pending_orders','Журнал заявок'),('disclosure_report','Надзорные отчёты')]:
        stats.append('<li>'+escape(label)+' '+info(label,h['metrics'][k]['help'])+'<strong>'+escape(str(a[k]))+'</strong></li>')
    return '<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>GAME-12</title><style>body{font:16px system-ui;background:#111a24;color:#eef3f6;max-width:760px;margin:auto;padding:16px}li{padding:10px;border-bottom:1px solid #456;list-style:none}small,strong{display:block}details{display:inline-block}summary{cursor:pointer;color:#76c8d1}p{line-height:1.5}ul{padding:0}</style><h1>GAME-12 · исследовательская сводка</h1><p>'+escape(v['date'])+' · Только просмотр, не совершает операции.</p><h2>Инструменты</h2><ul>'+''.join(rows)+'</ul><h2>Показатели</h2><ul>'+''.join(stats)+'</ul></html>'
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--role',choices=['cb','fin'],default='cb');p.add_argument('--fx',action='store_true');p.add_argument('--agents',action='store_true');p.add_argument('--advisors',action='store_true')
    a=p.parse_args()
    if a.advisors:
        from .game14 import AdvisorSession
        print(briefing(AdvisorSession.create(),a.role))
    elif a.agents:
        from .game13 import AgentSession
        print(briefing(AgentSession.create(),a.role))
    elif a.fx:
        from .game12_fx import FXSession
        print(briefing(FXSession.create(),a.role))
    else:print(briefing(AuthoritySession.create(),a.role))
