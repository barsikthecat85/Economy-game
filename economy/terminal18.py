"""Network renderer: base role-scoped terminal + released GAME-17 panels."""
from .headquarters15 import Headquarters,info,e,fmt
from .terminal17 import GROUPS
from .terminal16_4c import LABELS as CAPITAL_LABELS
from .terminal16_4d import LABELS as SUPPLY_LABELS
from .structural_session16 import HELP as CAPITAL_HELP
from .supply16_4d import HELP as SUPPLY_HELP
from .integrated17 import HELP
from .command21 import enhance

def insert(page,key,title,body):
    marker=f'<section id="{key}"><h2>{e(title)}</h2>'
    if marker not in page:raise AssertionError(marker)
    return page.replace(marker,marker+body,1)

def panel(id_,heading,fields,help_,values,stamp,notices=()):
    body='<article id="'+e(id_)+'"><h3>'+e(heading)+'</h3><p class="muted">'+e(stamp)+'</p>'
    for notice in notices:
        body+='<p><b>'+e(notice['value']['title'])+'</b> · '+e(notice['due'])+' — '+e(notice['value']['body'])+'</p>'
    body+='<dl>'
    for k,label in fields:
        body+='<dt>'+e(label)+info(label,help_[k])+'</dt><dd>'+e(fmt(values[k]) if k in values else '—')+'</dd>'
    return body+'</dl></article>'

def stamp(p):return 'Период: '+p['period']+' · публикация '+p['due'] if p else 'Первый отчёт ожидает плановой публикации.'

class CooperativeHeadquarters(Headquarters):
    def page(self,error=False,network=None):
        if network is None:raise ValueError('authenticated network context required')
        page=super().page(error,network);v=self.session.view()
        capital=v['structural'];supply=v['supply_report']
        page=insert(page,'banks','Банковский и корпоративный сектор',
            panel('structural-report','Инвестиции и производственный капитал',CAPITAL_LABELS.items(),CAPITAL_HELP,
                  capital['value'] if capital else {},stamp(capital)))
        page=insert(page,'crisis','Кризисный штаб',
            panel('supply-report','Перебои поставок и инфраструктурные риски',SUPPLY_LABELS.items(),SUPPLY_HELP,
                  supply['value'] if supply else {},stamp(supply),v['supply_notices']))
        report=v['game17'];gdp=v['gdp17']
        data=dict(report['value']) if report else {}
        data.update(gdp['value']);data['published_cap_gdp_pct']=v['capitalization']['capitalization_gdp_pct']
        for k,(title,heading,fields) in GROUPS.items():
            body=panel('game17-'+k,heading,fields,HELP,data,stamp(report)+' · ВВП: '+gdp['period'])
            page=insert(page,k,title,body)
        solo=network.get('mode')=='solo'
        if solo:
            page=page.replace('Совместный исследовательский штаб 16','Одиночный экономический штаб').replace('Совместная исследовательская партия · отдельная БД. Данные вымышлены.','Одиночная кампания · автоматическое сохранение после каждого хода. Будущие события неизвестны. Данные вымышлены.')
            page=page.replace(' · Срок UTC: '+e(network['decision_until']),' · Без ограничения времени')
            page=page.replace(info('Срок решения','24 часа в обычном режиме, 2 часа в кризисе. Просрочка приостанавливает кампанию без автоматического изменения экономики; оба участника могут согласовать продление.'),info('Одиночная кампания','Компьютерное ведомство принимает решения на основе доступных ему опубликованных сведений. Время между ходами не ограничено.'))
        if network.get('observation_only'):
            explanation=info('Режим наблюдения','Ваши полномочия прекращены. Компьютерное ведомство и институты продолжают работу без ваших решений.' if solo else 'Полномочия обоих игроков прекращены. Следующий ход выполняется без ваших решений, с обычными автоматическими действиями институтов. Один запрос — один ход.')
            page=page.replace('<p id="network-barrier">Полномочия прекращены.</p>','<p id="network-barrier">Ваши полномочия прекращены. Доступно наблюдение.</p>' if solo else '<p id="network-barrier">Оба игрока утратили полномочия. Доступно наблюдение.</p>')
            page=page.replace('<p id="network-message"', '<button id="network-observe" type="button">Следующий ход наблюдения</button>'+explanation+'<p id="network-message"')
            # No fiscal/monetary decision controls and no deadline renewal needed.
            import re
            page=re.sub(r'<button id="network-renew"[^>]*>[^<]*</button>','',page)
        if solo:
            page=enhance(page,v,self.role,self.session.tape,self.revision,self.journal,not network.get('observation_only') and not network['submitted'] and not network['deadline_expired'])
        return page.replace('/terminal16.css','/terminal18.css').replace('/terminal16.js','/terminal18.js').replace(
            'Совместный исследовательский штаб 16','Совместный исследовательский штаб 18')
