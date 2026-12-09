"""Local-only integrated candidate: no network or save API."""
from .terminal16_4d import SupplyHeadquarters
from .headquarters15 import info,e,fmt,serve
from .integrated17 import IntegratedSession,HELP

RESPONSIVE17='''
main,section,article,.split>*,.feed>*,header>*,dl,dt,dd{min-width:0;max-width:100%;overflow-wrap:anywhere}
.chart{min-width:0;max-width:100%;height:auto}.scroll{min-width:0;max-width:100%;overflow-x:auto}
@media(max-width:740px){main{width:100%}header{flex-wrap:wrap}dl{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}.legend>*{min-width:0;max-width:100%;white-space:normal}.legend label{flex-wrap:wrap}.date{max-width:100%}article table{display:block;max-width:100%;overflow-x:auto}}
'''

GROUPS={
'society':('Общество и инвесторы','Сбережения и банковская ликвидность',[
('deposits','Отслеживаемые вклады'),('net_deposit_flow','Чистый приток на вклады'),('new_savings','Новые сбережения'),('bank_cash_transfer','Изменение ликвидности от переводов'),('digital_deferred','Отложенные цифровые переводы'),('liquidity_unfilled','Неисполненный остаток'),('supplier_cash','Средства поставщиков'),('consumption_receipts','Оплата потребления, накоплено')]),
'market':('Финансовые рынки','Фундаментальная оценка и квартальный ВВП',[
('fundamental_value','Оценка модельных эмитентов'),('valued_issuers','Оценено эмитентов'),('valuation_feedback','Ценовая обратная связь'),('real_quarter_trn','Реальный квартальный ВВП'),('nominal_quarter_trn','Номинальный квартальный ВВП'),('output_deflator_index','Дефлятор выпуска'),('trailing_nominal_gdp_trn','ВВП за четыре квартала'),('published_cap_gdp_pct','Капитализация / опубликованный ВВП, %')]),
'fiscal':('Бюджет, долг и операции','Исполнение расходов и восстановление',[
('ordinary_paid_fraction','Доля оплаченных обязательств'),('economic_appropriation','Начисленные расходы на экономику'),('repair_earmarked','На восстановление предусмотрено'),('repair_paid','Восстановление оплачено'),('repair_unfunded','Восстановление не профинансировано'),('other_economic_appropriation','Остальные расходы на экономику'),('unfunded_discretionary','Неоплаченный прирост расходов')])}

class IntegratedHeadquarters(SupplyHeadquarters):
    def __init__(self,role,session=None):super().__init__(role,session if session is not None else IntegratedSession.create())
    def page(self,error=False,network=None):
        page=super().page(error,network);v=self.session.view()
        report=v['game17'];gdp=v['gdp17'];data=dict(report['value']) if report else {}
        data.update(gdp['value']);data['published_cap_gdp_pct']=v['capitalization']['capitalization_gdp_pct']
        for key,(title,heading,fields) in GROUPS.items():
            body='<article id="game17-'+key+'"><h3>'+e(heading)+'</h3><p class="muted">Условный расчётный контур · месячный отчёт: '+e(report['period'] if report else 'ожидается')+' · ВВП: '+e(gdp['period'])+'</p><dl>'
            for k,label in fields:
                body+='<dt>'+e(label)+info(label,HELP[k])+'</dt><dd>'+e(fmt(data[k]) if k in data else '—')+'</dd>'
            body+='</dl></article>'
            marker=f'<section id="{key}"><h2>{e(title)}</h2>'
            if marker not in page:raise AssertionError(marker)
            page=page.replace(marker,marker+body,1)
        return page.replace('</style>',RESPONSIVE17+'</style>',1).replace('Структурный эксперимент 16.4D','Исследовательское ядро GAME-17',1)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--role',choices=('cb','fin'),default='cb');p.add_argument('--port',type=int,default=8798)
    a=p.parse_args();serve(a.role,a.port,headquarters=IntegratedHeadquarters(a.role))
