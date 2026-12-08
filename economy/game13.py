"""GAME-12.2/13 offline research: bounded settlement and independent agents."""
from dataclasses import dataclass,field,replace
from math import fsum,exp
from .core import clamp
from .calendar_lab import rng,DAY
from .game12_fx import FXSession,FXLab
from .authority12 import Instrument
from .settlement13 import Settlement,sector_key
from .agents13 import Agents,LABELS
from .market_engine import SECTORS
from .market_feedback11 import auction_feedback
from .fiscal import funding

VERSION='0.10.0-agents-research'
NEW_TOOLS={
'auction2':Instrument('fin','Аукцион ОФЗ на 2 года',.001,.10,2,1,'none','Трлн ₽. Предварительное размещение по единой доходности среди ограниченных денежных портфелей. Учитывается в долге и финансировании бюджета при закрытии месяца; остаток размещается прежним механизмом.'),
'auction10':Instrument('fin','Аукцион ОФЗ на 10 лет',.001,.10,2,1,'none','Трлн ₽. Долгосрочное предварительное размещение. Ограничено лимитом долга, спросом и деньгами покупателей. Доходность может отличаться от ожиданий.'),
'budget_payment':Instrument('fin','Досрочный бюджетный платёж',.001,.05,1,0,'none','Трлн ₽. Исполнение части уже предусмотренных обычных расходов из средств предварительных аукционов. Не новые расходы и не произвольное изъятие ФНБ.'),
'bank_recovery':Instrument('cb','Рассмотрение частного оздоровления банка',0,0,3,7,'bank','После актуального неблагоприятного надзорного отчёта инвесторы могут добровольно внести капитал. Деньги ограничены их портфелем, государство не финансирует эту операцию. Банк, уже признанный несостоятельным, не возрождается.'),
'consult_board':Instrument('cb','Консультация с советом ЦБ',0,0,1,1,'none','Обсуждение текущей политики с группами совета. Может изменить их доверие, но не гарантирует голоса и не меняет ставку напрямую.'),
'consult_cabinet':Instrument('fin','Консультация с правительством',0,0,1,1,'none','Обсуждение бюджетной политики. Может повлиять на поддержку ведомства, но не отменяет обязательное согласование.')
}
HELP={
'portfolio_accounts':'Четыре отдельные синтетические группы инвесторов. Денежные средства, стоимость акций, номинал ОФЗ и купонная просрочка учитываются раздельно.',
'passive_equity_value':'Рыночная оценка пассивных акционеров вне торгуемого контура, трлн ₽. Входит в капитализацию, не является свободными деньгами.',
'cash':'Доступные деньги портфеля, трлн ₽. Переоценка акций не увеличивает этот остаток.',
'equity_value':'Условная рыночная стоимость акций портфеля, трлн ₽.',
'ofz_principal':'Номинальная стоимость отслеживаемых ОФЗ портфеля, трлн ₽; не рыночная цена.',
'coupon_arrears':'Неоплаченные купонные требования, трлн ₽; не денежный остаток.',
'equity_positions':'Количество условных акций каждого эмитента в портфеле.',
'daily_auction_gross':'Средства от предварительных размещений в текущем месяце, трлн ₽, до зачёта в финансовом расчёте.',
'budget_prepaid':'Уже оплаченная часть обычных бюджетных обязательств текущего месяца, трлн ₽.',
'treasury_escrow':'Неизрасходованные поступления предварительных аукционов до месячного зачёта, трлн ₽.',
'escrow_swept':'Неизрасходованные поступления, учтённые в месячном закрытии бюджета.',
'residual_auction_gross':'Остальной объём размещений на закрытии вне отслеживаемого контура.',
'secondary_turnover':'Накопленная стоимость вторичных сделок в отслеживаемом контуре; не приток капитала.',
'delisted_issuers':'Число обанкротившихся эмитентов, акции которых исключены из модельного листинга.',
'private_recap_total':'Накопленный частный вклад инвесторов в банковский капитал, трлн ₽, не расходы бюджета.',
'pending_private_recap':'Подписанные частные взносы, ожидающие включения в месячный банковский баланс.',
'tracked_coupons_received':'Купоны, фактически зачисленные отслеживаемым владельцам ОФЗ.',
'tracked_redemptions_received':'Погашенный номинал ОФЗ, зачисленный владельцам.',
'tracked_coupon_paid':'Купонный платёж владельцам отслеживаемых выпусков за период.',
'tracked_principal_paid':'Погашение отслеживаемых выпусков за период.',
'actor_objectives':'Общие цели вымышленных институтов и групп. Их точные предпочтения и будущие решения скрыты.',
'actor_messages':'Публичные сообщения самостоятельных агентов, не гарантирующие результат переговоров.',
'private_recap_applied':'Частный капитал, включённый в банковский баланс при закрытии месяца.',
'settlement_transactions':'Последние исполненные операции расчётного контура; не заявленные намерения.',
'actor_trade_signal':'Ограниченная реакция внешних партнёров на публично известную обстановку; не прогноз реальной политики.'
}

@dataclass(frozen=True)
class AgentLab(FXLab):
    settlement:object=None
    agents:object=None
    foreign_signal:float=0.
    def fiscal_vote(self,s,fin,random):
        return self.agents.fiscal(s,fin,random)
    def fund_budget(self,s,fin,approved,flow,principal,stress,y2,y10,liquidity,random,auction,recap):
        book=self.settlement
        def combined(required,long_share,stress,y2,y10,liquidity,random):
            remaining=max(0.,required-book.gross)
            long_pre=fsum(x['accepted'] for x in book.prebooks if x['tenor']==10)
            mix=clamp((required*long_share-long_pre)/remaining,0,1) if remaining>1e-12 else long_share
            other=auction(remaining,mix,stress,y2,y10,liquidity,random)
            return {'books':list(book.prebooks)+other['books'],'accepted':book.gross+other['accepted'],
                    'offered':fsum(b['offer'] for b in book.prebooks)+other['offered']}
        return funding(s,fin,approved,flow,principal,stress,y2,y10,liquidity,random,combined,recap,prepaid=book.prepaid)
    def auction_feedback(self,s,y2,y10,auction):
        # Aggregate same-tenor results once for the closing price model;
        # individual accepted books still become debt lots at their own coupons.
        combined=[]
        for tenor in (2,10):
            rows=[b for b in auction['books'] if b['tenor']==tenor]
            combined.append({'tenor':tenor,'offer':fsum(b['offer'] for b in rows),
                'demand':fsum(b['demand'] for b in rows if b['offer']>0),
                'accepted':fsum(b['accepted'] for b in rows),
                'cutoff_yield':max((b['cutoff_yield'] for b in rows if b['cutoff_yield'] is not None),default=None)})
        return auction_feedback(s,y2,y10,{'books':combined})
    def external(self,s,result):
        e,war,sanctions,oil,events=super().external(s,result)
        q=self.foreign_signal
        if q:
            e=replace(e,payment_friction=clamp(e.payment_friction-.006*q,.05,.95),
                export_capacity=clamp(e.export_capacity+.004*q,.45,1.15))
            events=[*events,{'type':'foreign_trade_response','fictional':True}]
        return e,war,sanctions,oil,events

@dataclass
class AgentSession(FXSession):
    settlement: Settlement=field(default_factory=Settlement)
    agents: Agents=field(default_factory=Agents)
    foreign_signal:float=0.
    private_recap_attempted_turn:int=-1
    @classmethod
    def create(cls,seed=20261208,scenario='baseline'):
        x=super().create(seed,scenario)
        x.settlement.initialize(x.state,x.capitalization.quantities,x.listed)
        x.investor_cash=x.settlement.cash
        return x
    def instrument_catalog(self):return super().instrument_catalog()|NEW_TOOLS
    def _vote_at_meeting(self,s,proposal,random):
        return self.agents.board(s,proposal,random)
    def _sync(self):
        self.investor_cash=self.settlement.cash
        self.capitalization.quantities=self.settlement.quantities()
    def _execute(self,r,d):
        k=r['kind']
        if k not in NEW_TOOLS:
            if k in ('ipo','spo'):
                self._sync()
                f=next(f for f in self.state.firms if f.name==r['target'])
                # Firm's own bounded willingness; the existing eligibility,
                # voluntary consent and funding checks remain mandatory.
                appetite=clamp(.65+.04*(f.debt/max(.001,f.ebitda)-2),.25,.90)
                if rng(self.state.seed,d,'firm-financing:'+f.name).random()>appetite:
                    r.update(status='REJECTED',reason='issuer declined financing proposal',actual=0.,executed=d.isoformat());return
                super()._execute(r,d)
                if r['actual']>0:
                    self.settlement.primary(r['target'],r['actual'],r['issue_price'])
                    self._sync()
                return
            return super()._execute(r,d)
        if (r['role']=='cb' and self.state.institutions.cb_departed) or (r['role']=='fin' and self.state.institutions.fin_departed):
            r.update(status='REJECTED',reason='office departed',actual=0.,executed=d.isoformat());return
        a=r['amount'];actual=a;status='EXECUTED'
        if k in ('auction2','auction10'):
            t=2 if k=='auction2' else 10
            y2=clamp(self.state.yield_2y+self.announced_rate-self.state.rate,.5,50)
            y10=self.yield_quote
            ref=y2 if t==2 else y10
            b=self.settlement.auction(self.state,d,t,a,ref,self.society.risk_appetite,self.society.allocation,rng(self.state.seed,d,'daily-auction:'+k))
            actual=b['accepted']
            new2,new10,feedback=auction_feedback(self.state,y2,y10,{'books':[b]})
            self.yield_quote=new10
            self.equity_quote*=exp(clamp(-.02*(new2-y2)-.04*(new10-y10),-.04,.04))
            self._publish('daily_auction_result',d.isoformat()+':'+k,d+DAY,feedback)
        elif k=='budget_payment':
            actual=self.settlement.pay(d,a)
        elif k=='bank_recovery':
            b=next(b for b in self.state.banks if b.name==r['target'])
            report=self.inspection_reports.get(b.name)
            from datetime import date
            if not report or (d-date.fromisoformat(report['date'])).days>60 or report['capital_ratio_pct']>=9:
                status='REJECTED';r['reason']='no current adverse supervisory evidence';actual=0.
            elif rng(self.state.seed,d,'private-recap:'+b.name).random()<clamp(self.society.risk_appetite/100,.1,.8):
                actual=self.settlement.private_recap(d,b,.10,self.state.sector_indices[-1])
                self.new_shares+=actual/self.state.sector_indices[-1]
                status='EXECUTED' if actual>1e-12 else 'REJECTED'
            else:status='REJECTED';actual=0.;r['reason']='private investors declined'
        elif k in ('consult_board','consult_cabinet'):
            names=('board_hawks','board_doves') if k=='consult_board' else ('government','duma','federation_council')
            for name in names:
                pos=self.agents.positions.get(name)
                if pos:
                    gain=rng(self.state.seed,d,'consult:'+name).uniform(-1,2)
                    pos['support']=clamp(pos['support']+gain,0,100)
            self.agents.journal.append({'date':d.isoformat(),'actor':'ЦБ' if k=='consult_board' else 'Минфин','message':'Консультации состоялись; обязательного согласия не получено.','origin':'FICTIONAL'})
        if k in ('auction2','auction10','budget_payment'):
            status='REJECTED' if actual<=1e-12 else 'PARTIAL' if actual+1e-12<a else 'EXECUTED'
        self._sync()
        r.update(status=status,actual=actual,executed=d.isoformat())
    def _process_day(self,d):
        messages=self.agents.observe(self.state.seed,d,self.publications,self.announced_rate,self.society.public_confidence,self.society.risk_appetite,self.escalation.active(d))
        if messages:
            p=self.agents.positions['foreign']
            pressure=clamp(.35*(self.society.risk_appetite-50)/50-.4*int(self.escalation.active(d))+.1*(p['support']-50)/50,-.6,.6)
            draw=rng(self.state.seed,d,'foreign-actor-choice').uniform(-1,1)+pressure
            signal=1 if draw>.5 else -1 if draw<-.5 else 0
            self.foreign_signal=clamp(self.foreign_signal+signal,-3,3)
            if signal:
                self.agents.journal.append({'date':d.isoformat(),'actor':LABELS['foreign'],'message':'Уточнены условия торговых расчётов.','origin':'FICTIONAL'})
                self._reaction('fx',.15*signal)
            # Independent editorial tone changes perceived risk, not underlying facts.
            tone=rng(self.state.seed,d,'media-tone').choice((-.25,0,.25))
            self._reaction('equity',tone)
            # Bank shareholders may offer a small private recap on their own
            # initiative, once per month; no failed bank, no public subsidy.
            troubled=sorted((b for b in self.state.banks if b.status in ('watch','resolution') and b.equity/b.rwa<.09),key=lambda b:(b.equity/b.rwa,b.name))
            if troubled and self.private_recap_attempted_turn!=self.state.turn:
                self.private_recap_attempted_turn=self.state.turn
                b=troubled[0]
                if rng(self.state.seed,d,'bank-shareholders:'+b.name).random()<clamp(self.society.risk_appetite/125,.05,.6):
                    a=self.settlement.private_recap(d,b,.025,self.state.sector_indices[-1])
                    if a>0:
                        self.new_shares+=a/self.state.sector_indices[-1]
                        self.agents.journal.append({'date':d.isoformat(),'actor':'Акционеры банковской группы '+b.name,'message':'Подписан добровольный частный взнос; зачисление капитала на закрытии месяца.','origin':'FICTIONAL'})
            # Firms independently express financing interest; no forced IPO.
            candidates=[f for f in self.state.firms if f.status=='active' and f.name not in self.listed and f.name.split(' / borrower-',1)[0] in ('Нефтегазовый сектор','Металлургия','Девелоперы','Транспорт','Розница')]
            if candidates and rng(self.state.seed,d,'firm-agenda').random()<.35:
                firm=max(candidates,key=lambda f:f.debt/max(.001,f.ebitda))
                self.agents.journal.append({'date':d.isoformat(),'actor':firm.name,'message':'Готова рассмотреть варианты привлечения собственного капитала.','origin':'FICTIONAL'})
        super()._process_day(d)
        if d.weekday()<5:
            prices={k:p*self.equity_quote/max(self.state.stock_index,1e-9) for k,p in zip(SECTORS,self.state.sector_indices)}
            self.settlement.secondary(d,prices,self.society.allocation,rng(self.state.seed,d,'secondary-choice'))
        self._sync()
        self.settlement.check(self.capitalization.quantities)
    def _make_lab(self):
        a=super()._make_lab()
        return AgentLab(**vars(a),settlement=self.settlement,agents=self.agents,foreign_signal=self.foreign_signal)
    def _close_month(self):
        old=self.state
        injections=self.settlement.pending_bank_capital
        capital=fsum(injections.values())
        if capital:
            banks=tuple(replace(b,equity=b.equity+injections.get(b.name,0.)) for b in old.banks)
            self.state=replace(old,banks=banks,bank_capital=fsum(b.equity for b in banks))
            self.facilities.cash+=capital
            self.facilities.log.append({'date':self.day.isoformat(),'kind':'private_bank_capital','amount':capital})
        self.settlement.pending_bank_capital={}
        super()._close_month()
        n,l=self.closed_months[-1]
        monthly=self.settlement.settle_month(old,n,l)
        for f in n.firms:
            if f.status=='bankrupt' and f.name in self.listed:
                self.settlement.delist(f.name,self.day);self.listed.discard(f.name)
        self._sync();self.settlement.check(self.capitalization.quantities)
        l['version']=VERSION;l['settlement']=monthly|{'private_recap_applied':capital}
        l['capitalization']=self.capitalization.view(n.sector_indices)
        # Replaced same-day publication, not an extra contradictory release.
        for p in self.publications:
            if p['kind']=='market_capitalization' and p['due']==self.day:p['value']=l['capitalization']
        self.foreign_signal=0.
    def view(self):
        v=super().view()
        v['version']=VERSION
        v['settlement']=self.settlement.view(dict(zip(SECTORS,self.state.sector_indices)))
        v['settlement']['settlement_transactions']=[dict(t) for t in self.settlement.log[-20:]]
        v['agents']=self.agents.view()
        h=v['context_help']
        for k,t in NEW_TOOLS.items():h['actions'][k]={'label':t.label,'role':t.role,'min':t.low,'max':t.high,'staff_cost':t.cost,'review_days':t.delay,'target':t.target,'help':t.help,'info_icon':'info'}
        h['metrics'].update({k:{'help':text,'info_icon':'info'} for k,text in HELP.items()})
        return v
