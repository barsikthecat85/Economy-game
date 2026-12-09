"""Local-only experimental terminal, no production route or save adapter."""
from .structural_session16 import StructuralSession,HELP
from .headquarters15 import Headquarters,info,e,fmt,serve

LABELS={
'capex_paid':'Оплаченные инвестиции','capital_commissioned':'Введённые мощности','capital_depreciation':'Износ капитала',
'installed_capital':'Производительный капитал','work_in_progress':'Незавершённое строительство',
'capital_growth_contribution':'Вклад капитала в рост, п.п.','listing_existing_value':'Допуск существующего капитала',
'listing_existing_shares':'Допущенные существующие акции','primary_proceeds_month':'Привлечённые средства эмиссий'}

class StructuralHeadquarters(Headquarters):
    def __init__(self,role,session=None):
        super().__init__(role,session if session is not None else StructuralSession.create())
    def page(self,error=False,network=None):
        if network is not None:raise ValueError('experimental engine is local only')
        page=super().page(error)
        report=self.session.view()['structural']
        body='<article id="structural-report"><h3>Инвестиции и производственный капитал</h3><p class="muted">Экспериментальная модель. Параметры чувствительности условны; опубликованные данные не являются прогнозом.</p>'
        if report is None:body+='<p>Первый отчёт ожидает плановой публикации.</p>'
        else:body+='<p>Период: '+e(report['period'])+' · публикация '+e(report['due'])+'</p>'
        body+='<dl>'
        for k,title in LABELS.items():
            body+='<dt>'+e(title)+info(title,HELP[k])+'</dt><dd>'+e(fmt(report['value'][k]) if report else '—')+'</dd>'
        body+='</dl></article>'
        marker='<section id="banks"><h2>Банковский и корпоративный сектор</h2>'
        if marker not in page:raise AssertionError('terminal marker')
        return page.replace(marker,marker+body,1).replace('Исследовательский штаб 15','Структурный эксперимент 16.4C',1)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--role',choices=('cb','fin'),default='cb');parser.add_argument('--port',type=int,default=8798)
    a=parser.parse_args();serve(a.role,a.port,headquarters=StructuralHeadquarters(a.role))
