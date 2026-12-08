"""Independent fictional agents. Only released observations, not latent event outcomes."""
from dataclasses import dataclass,field
from .core import clamp
from .calendar_lab import rng,START

# Different objectives, explicit observable signals, and bounded agency.
PROFILES={
'president':(.65,.75,.80,'Стабильность, доходы и исполнение обязательств'),
'government':(.45,.95,.60,'Экономический рост и исполнение бюджета'),
'duma':(.70,.65,.85,'Покупательная способность и социальные расходы'),
'federation_council':(.45,.65,.95,'Финансирование региональных обязательств'),
'board_hawks':(.95,.25,.65,'Ценовая стабильность и доверие'),
'board_doves':(.65,.85,.75,'Занятость и финансовая стабильность'),
'banks':(.55,.65,.95,'Ликвидность и сохранение капитала'),
'firms':(.35,.95,.65,'Спрос и стоимость финансирования'),
'households':(.85,.65,.80,'Реальные доходы и сохранность сбережений'),
'foreign':(.35,.75,.85,'Надёжность расчётов и торговые условия'),
'media':(.55,.45,.65,'Общественная повестка и проверка информации')}
LABELS={'president':'Президент','government':'Правительство','duma':'Государственная дума','federation_council':'Совет Федерации','board_hawks':'Совет ЦБ: сторонники жёсткой политики','board_doves':'Совет ЦБ: сторонники мягкой политики','banks':'Банки','firms':'Предприятия','households':'Домохозяйства','foreign':'Внешние партнёры','media':'Деловые СМИ'}

@dataclass
class Agents:
    positions:dict=field(default_factory=dict)
    journal:list=field(default_factory=list)
    last_week:int=-1
    def observe(self,seed,d,releases,rate,confidence,risk,severe):
        week=(d-START).days//7
        if week==self.last_week:return []
        self.last_week=week
        # CPI/bank/quarter growth estimates available only after release date.
        def latest(kind,default):
            rows=[p for p in releases if p['kind']==kind and p['due']<=d]
            return rows[-1]['value'] if rows else default
        cpi=latest('cpi_yoy',6.9);growth=latest('quarter_growth_proxy',.8);capital=latest('bank_capital_ratio',14.)
        result=[]
        for name,(price,activity,stability,goal) in PROFILES.items():
            r=rng(seed,d,'actor13:'+name)
            old=self.positions.get(name,{'support':50.})
            desired_rate=clamp(8+price*.8*(cpi-4)+activity*.25*(growth-2)-stability*.35*max(0,9-capital)+r.uniform(-.4,.4),1,35)
            budget_bias=clamp(activity*.18*max(0,2-growth)+stability*.08*max(0,9-capital)-price*.04*max(0,cpi-4),-.4,.4)
            if name=='federation_council':budget_bias=clamp(budget_bias+.08,-.4,.4)
            if severe:budget_bias=clamp(budget_bias+.08,-.4,.4)
            support=clamp(.8*old['support']+.2*(confidence+stability*(risk-50)*.3-2*abs(rate-desired_rate)),0,100)
            pos={'actor':LABELS[name],'objective':goal,'support':support,'preferred_rate':desired_rate,'budget_bias':budget_bias,
                 'information_date':d.isoformat(),'observed_cpi':cpi,'observed_growth':growth,'observed_capital':capital}
            self.positions[name]=pos
            # Public message does not reveal preferences, exact approval odds,
            # private signals, or hidden consequences.
            if name in ('president','government','duma','federation_council','banks','firms','households','foreign','media'):
                issue=('Просит уделить внимание ценовой стабильности.' if cpi>6 and price>.65 else
                       'Предлагает обсудить поддержку финансирования.' if budget_bias>.12 else
                       'Продолжает оценивать поступающие данные.')
                row={'date':d.isoformat(),'actor':LABELS[name],'message':issue,'origin':'FICTIONAL'}
                result.append(row)
        self.journal.extend(result)
        return result
    def fiscal(self,s,fin,random):
        required=any((fin.spending_adjustment,fin.social_delta,fin.region_transfer,fin.defense_delta,fin.recap_budget,fin.fund_draw,fin.vat_delta,fin.tax_adjustment,fin.cit_delta,fin.pit_delta,fin.extraction_delta,fin.pension_delta))
        if not required:return True,{'origin':'SIMULATED','required':False,'stages':[],'approved':True}
        # Existing statutory sequence, no extra veto layer and no overriding
        # rejected votes. Recalculate each stage once using actor objectives.
        net=fin.spending_adjustment+fin.social_delta+fin.region_transfer+fin.defense_delta+fin.recap_budget
        tax=max(0,fin.vat_delta+fin.tax_adjustment)+max(0,fin.cit_delta)+max(0,fin.pit_delta)
        stages=[]
        for stage,name in [('government','government'),('duma','duma'),('federation_council','federation_council'),('president_signature','president')]:
            p=self.positions.get(name,{'support':50.,'budget_bias':0.})
            favor=.74+.003*(s.political_fin-50)+.002*(p['support']-50)-.45*abs(net-p['budget_bias'])-.035*tax
            if name=='federation_council':favor-=.25*max(0,-fin.region_transfer)
            passed=random.random()<clamp(favor,.08,.97)
            stages.append({'stage':stage,'passed':passed,'actor':LABELS[name]})
            if not passed:break
        return len(stages)==4 and all(x['passed'] for x in stages),{'origin':'SIMULATED','required':True,'stages':stages,'approved':len(stages)==4 and all(x['passed'] for x in stages)}
    def board(self,s,proposal,random):
        # Chair votes yes, 14 directors with two heterogeneous camps. Only
        # previous weekly observable information and current announced rate.
        votes=1
        for i in range(14):
            k='board_hawks' if i<8 else 'board_doves'
            p=self.positions.get(k,{'preferred_rate':s.rate,'support':50.})
            preferred=clamp(p['preferred_rate']+random.gauss(0,1.3),1,35)
            improvement=abs(s.rate-preferred)-abs(proposal-preferred)
            chance=clamp(.60+.18*improvement+.002*(p['support']-50)-.05*max(0,abs(proposal-s.rate)-1),.05,.97)
            votes+=int(proposal==s.rate or random.random()<chance)
        approved=votes>=8
        return proposal if approved else s.rate,{'origin':'SIMULATED_AGENTS','proposal':proposal,'reference_model_rate':s.rate,'present':15,'for':votes,'against':15-votes,'approved':approved}
    def view(self):
        return {'actor_objectives':{LABELS[k]:v[3] for k,v in PROFILES.items()},
                'actor_messages':[dict(x) for x in self.journal[-18:]]}
