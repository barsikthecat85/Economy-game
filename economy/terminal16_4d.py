"""Loopback-only experimental terminal with published aggregate supply reports."""
from .terminal16_4c import StructuralHeadquarters
from .headquarters15 import info,e,fmt,serve
from .supply_session16 import SupplySession
from .supply16_4d import HELP

LABELS={
'fuel_shortage_pct':'Дефицит топлива, %','fuel_inventory_days':'Условный запас топлива, дней',
'fuel_cost_pressure':'Давление на стоимость топлива, %','global_oil_pressure':'Временная нефтяная надбавка',
'digital_gap_pct':'Недоступность цифровых услуг, %','power_gap_pct':'Недоступность энергии, %',
'logistics_gap_pct':'Недоступность логистических услуг, %','supply_growth_contribution':'Прямой вклад в темп роста, п.п.',
'supply_cpi_contribution':'Прямой вклад в инфляцию, п.п.'}

class SupplyHeadquarters(StructuralHeadquarters):
    def __init__(self,role,session=None):
        super().__init__(role,session if session is not None else SupplySession.create())
    def page(self,error=False,network=None):
        page=super().page(error,network);v=self.session.view()
        report=v['supply_report']
        body='<article id="supply-report"><h3>Перебои поставок и инфраструктурные риски</h3><p class="muted">Условные показатели вымышленной экономики. Будущая продолжительность и масштаб неизвестны.</p>'
        for p in v['supply_notices']:
            body+='<p><b>'+e(p['value']['title'])+'</b> · '+e(p['due'])+' — '+e(p['value']['body'])+'</p>'
        if report is None:body+='<p>Первый отчёт ожидает плановой публикации.</p>'
        else:body+='<p>Период: '+e(report['period'])+' · публикация '+e(report['due'])+'</p>'
        body+='<dl>'
        for k,title in LABELS.items():
            body+='<dt>'+e(title)+info(title,HELP[k])+'</dt><dd>'+e(fmt(report['value'][k]) if report else '—')+'</dd>'
        body+='</dl></article>'
        marker='<section id="crisis"><h2>Кризисный штаб</h2>'
        if marker not in page:raise AssertionError('terminal marker')
        return page.replace(marker,marker+body,1).replace('Структурный эксперимент 16.4C','Структурный эксперимент 16.4D',1)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--role',choices=('cb','fin'),default='cb');parser.add_argument('--port',type=int,default=8798)
    a=parser.parse_args();serve(a.role,a.port,headquarters=SupplyHeadquarters(a.role))
