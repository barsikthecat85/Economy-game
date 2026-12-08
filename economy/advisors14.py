"""Fictional department forecasts from released observations only.
Ranges are heuristic, not statistically calibrated confidence intervals.
"""
from dataclasses import dataclass,field
from datetime import date
from math import fsum,isfinite
from .calendar_lab import next_month,rng
from .core import clamp

DEPARTMENTS={
'monetary':('Денежно-кредитная политика','cb','cpi_yoy',.85,1.0,'Ценовая стабильность'),
'stability':('Финансовая стабильность','cb','bank_capital_ratio',.7,1.2,'Устойчивость банков и кредитование'),
'supervision':('Банковский надзор','cb','bank_capital_ratio',1.0,.9,'Достаточность капитала и надзорные риски'),
'markets':('Финансовые рынки','cb','usd_close',.8,4.0,'Курс, доходности и рыночный риск'),
'research':('Макроэкономические исследования','cb','quarter_growth_proxy',.6,1.2,'Реальный выпуск и неопределённость'),
'fiscal':('Бюджетное планирование','fin','budget',.7,.35,'Дефицит и устойчивость бюджета'),
'debt':('Государственный долг','fin','budget',.9,.45,'Стоимость финансирования и долговые риски'),
'economy':('Экономическая политика','fin','quarter_growth_proxy',.85,1.1,'Рост, занятость и налоговая база')
}
METRICS={'cpi_yoy':('Инфляция, %',6.9,-5,60),
'bank_capital_ratio':('Капитал / RWA, %',14.,0,100),
'usd_close':('Курс USD/RUB, ₽',83.,1,10000),
'quarter_growth_proxy':('Средний игровой темп роста за квартал, %',.8,-15,12),
'budget':('Месячный дефицит, трлн ₽',.45,-100,100)}
def released(publications,d,kind):
    return sorted((p for p in publications if p['kind']==kind and p['due']<=d),key=lambda p:(p['period'],p['due']))
def value(p):
    v=p['value']
    return float(v['deficit'] if p['kind']=='budget' else v)
def target_period(d,kind):
    if kind=='quarter_growth_proxy':
        return f'{d.year:04d}-{((d.month-1)//3+1)*3:02d}'
    return d.strftime('%Y-%m')
def snapshot(publications,d,rate,quote,confidence,risk,severe):
    # No State argument and no seed/latent information in returned snapshot.
    signals={}
    for kind,(_,default,*_) in METRICS.items():
        rows=released(publications,d,kind)
        last=value(rows[-1]) if rows else default
        prev=value(rows[-2]) if len(rows)>1 else last
        signals[kind]={'last':last,'trend':last-prev,'vintage':rows[-1]['period'] if rows else 'SYNTHETIC_PRIOR'}
    return dict(date=d.isoformat(),rate=rate,quote=quote,confidence=confidence,risk=risk,severe=bool(severe),signals=signals)

@dataclass
class Desk:
    forecasts:list=field(default_factory=list)
    evaluations:list=field(default_factory=list)
    reports:list=field(default_factory=list)
    investigations:list=field(default_factory=list)
    last_auto_period:str=''
    def forecast(self,department,obs,d,random,source='scheduled'):
        name,role,kind,trend_weight,width,goal=DEPARTMENTS[department]
        sig=obs['signals'][kind];last=sig['last'];trend=sig['trend']
        # Department-specific reactions based only on what was observable.
        real=obs['rate']-obs['signals']['cpi_yoy']['last']
        severe=int(obs['severe']);risk=(50-obs['risk'])/50
        shift={
            'cpi_yoy':-.09*(real-3)+.35*severe,
            'bank_capital_ratio':-.07*max(0,real-3)-.45*severe-.15*risk,
            'usd_close':.55*(obs['quote']-last)+1.2*severe+.6*risk,
            'quarter_growth_proxy':-.08*(real-3)-.5*severe+.004*(obs['confidence']-50),
            'budget':.10*severe+.018*max(0,real-3)
        }[kind]
        if department=='stability':shift-=.25*max(0,risk)
        if department=='debt':shift+=.04*max(0,real-3)
        label,_,lo,hi=METRICS[kind]
        center=clamp(last+trend_weight*clamp(trend,-5*width,5*width)+shift+random.uniform(-.25,.25)*width,lo,hi)
        half=width*(1+.6*severe+.3*abs(risk))+.20*abs(trend)
        row={'id':f'{department}:{d.isoformat()}:{len(self.forecasts)+1}','department':department,'label':name,
             'role':role,'metric':kind,'metric_label':label,'issued':d.isoformat(),'target_period':target_period(d,kind),
             'point':center,'low':clamp(center-half,lo,hi),'high':clamp(center+half,lo,hi),
             'benchmark':last,'input_vintage':sig['vintage'],'source':source,'range_type':'HEURISTIC','goal':goal}
        self.forecasts.append(row)
        return row
    def score(self,publications,d):
        done={x['forecast_id'] for x in self.evaluations}
        for f in self.forecasts:
            if f['id'] in done:continue
            rows=[p for p in released(publications,d,f['metric']) if p['period']==f['target_period'] and p['due']>date.fromisoformat(f['issued'])]
            if not rows:continue
            p=rows[0];actual=value(p);error=f['point']-actual
            self.evaluations.append({'forecast_id':f['id'],'department':f['department'],'metric':f['metric'],
                'target_period':f['target_period'],'release_date':p['due'].isoformat(),'actual':actual,'error':error,
                'absolute_error':abs(error),'squared_error':error**2,'benchmark_absolute_error':abs(f['benchmark']-actual),
                'inside_range':f['low']<=actual<=f['high']})
    def quality(self):
        result={}
        for dep in DEPARTMENTS:
            rows=[x for x in self.evaluations if x['department']==dep];n=len(rows)
            result[dep]={'metric':DEPARTMENTS[dep][2],'sample':n,
                'mae':fsum(x['absolute_error'] for x in rows)/n if n else None,
                'rmse':(fsum(x['squared_error'] for x in rows)/n)**.5 if n else None,
                'bias':fsum(x['error'] for x in rows)/n if n else None,
                'benchmark_mae':fsum(x['benchmark_absolute_error'] for x in rows)/n if n else None,
                'range_coverage_pct':100*sum(x['inside_range'] for x in rows)/n if n else None}
        return result
    def recommendation(self,dep,obs):
        cpi=obs['signals']['cpi_yoy']['last'];capital=obs['signals']['bank_capital_ratio']['last']
        growth=obs['signals']['quarter_growth_proxy']['last'];risk=obs['risk']
        if dep=='monetary':
            move=clamp(.24*(cpi-4),-.75,1.);action='Ключевая ставка';unit='п.п.'
            reason='Возврат инфляции к цели';tradeoff='Удорожание кредита и риск ухудшения выпуска'
        elif dep in ('stability','supervision'):
            move=clamp(-.10*max(0,cpi-4)-.20*max(0,10-capital),-1,0);action='Ключевая ставка';unit='п.п.'
            reason='Ограничение нагрузки на банковскую систему';tradeoff='Более медленное снижение инфляции; лучше адресные меры при дефиците ликвидности'
        elif dep=='markets':
            move=clamp(.02*(50-risk),0,1);action='РЕПО';unit='трлн ₽'
            reason='Поддержка рыночной ликвидности';tradeoff='Требуется обеспечение и возврат средств'
        elif dep=='research':
            move=clamp(.12*(cpi-4)-.18*max(0,2-growth),-.75,.75);action='Ключевая ставка';unit='п.п.'
            reason='Баланс выпуска и цен';tradeoff='Модель опирается на запаздывающие данные'
        elif dep=='fiscal':
            move=clamp(-.12-obs['signals']['budget']['last']*.12,-.4,.15);action='Расходы на экономику';unit='трлн ₽/мес.'
            reason='Сдерживание дефицита';tradeoff='Сокращение спроса и инвестиционных программ'
        elif dep=='debt':
            move=clamp(.5-.02*(obs['rate']-10),0,1);action='Доля длинных ОФЗ';unit='доля'
            reason='Компромисс стоимости займа и рефинансирования';tradeoff='Длинный долг может фиксировать высокую ставку'
        else:
            move=clamp(.12+.08*(2-growth),-.2,.4);action='Расходы на экономику';unit='трлн ₽/мес.'
            reason='Поддержка выпуска и занятости';tradeoff='Рост потребности в финансировании и риск инфляции'
        return {'department':dep,'action':action,'suggested':round(move,4),'unit':unit,'reason':reason,'tradeoff':tradeoff,
                'as_of':obs['date'],'binding':False}
    def brief(self,obs,d,seed):
        period=d.strftime('%Y-%m')
        if period==self.last_auto_period:return
        self.last_auto_period=period
        for dep in DEPARTMENTS:
            self.forecast(dep,obs,d,rng(seed,d,'advisor14:'+dep))
            self.reports.append(self.recommendation(dep,obs))
    def investigate(self,role,key,news,d):
        # Only public reports and follow-ups, no private event magnitude or due.
        root=key.removesuffix(':update')
        primary=next((x for x in news if x['id']==root),None)
        follow=[x for x in news if x.get('parent_id')==root or x['id']==root+':update']
        evidence=[dict(x) for x in ([primary] if primary else [])+follow]
        category=primary.get('category','unknown') if primary else 'unknown'
        hypotheses={
            'banking':['Временный дисбаланс ликвидности','Более устойчивая проблема фондирования'],
            'geopolitics':['Временное изменение ожиданий','Длительное изменение внешних условий'],
            'companies':['Разовая операционная проблема','Ухудшение устойчивости эмитента'],
            'information':['Рыночный шум','Сообщение требует дальнейшей проверки']}
        row={'role':role,'case_id':root,'report_date':d.isoformat(),'evidence':evidence,
             'hypotheses':hypotheses.get(category,['Временный фактор','Устойчивое изменение условий']),
             'finding':'Публичное уточнение получено; величина эффекта неизвестна.' if follow else 'Подтверждения итогового эффекта пока нет.',
             'confidence':'LIMITED' if follow else 'LOW','source':'PUBLIC_EVIDENCE_ONLY'}
        self.investigations.append(row)
        return row
    def view(self):
        # Return detached flat rows; all information published at this instant.
        return {'departments':{k:{'label':v[0],'role':v[1],'goal':v[5],'metric':v[2]} for k,v in DEPARTMENTS.items()},
                'forecasts':[dict(x) for x in self.forecasts[-24:]],'recommendations':[dict(x) for x in self.reports[-24:]],
                'forecast_quality':self.quality(),'forecast_evaluations':[dict(x) for x in self.evaluations[-24:]],
                'investigations':[dict(x) for x in self.investigations[-12:]]}
