"""Offline GAME-11 calendar variant; never imported by the deployed web application."""
from dataclasses import dataclass,field,replace
from math import exp,log,fsum
from .core import clamp
from .calendar_lab import CalendarLab,CalendarSession,rng,DAY,END
from .events11 import select,followup
from .society11 import Society
from .market_feedback11 import Capitalization,auction_feedback
from .market_engine import SECTORS,WEIGHTS

VERSION='0.8.0-events-research'
SECTOR_CHANNELS={
    'bank':('banks',),'credit':('developers','banks'),'household':('retail','developers'),
    'equity':SECTORS,'industry':('metals','transport'),'fx':('oil_gas','metals'),
    'policy':SECTORS,'geo':SECTORS,'yield':('developers','banks'),'none':()}
SECTOR_BETA=(.8,1.,1.4,1.1,.9,1.2)

@dataclass(frozen=True)
class EventMarketLab(CalendarLab):
    risk_shift:float=0.
    sector_news:tuple=(0.,)*6
    confidence:float=50.
    risk_appetite:float=50.
    trust_cb:float=50.
    trust_fin:float=50.
    def auction_feedback(self,s,y2,y10,auction):
        return auction_feedback(s,y2,y10,auction)
    def market_risk(self,s,n):
        return {k:clamp(self.risk_shift*b+v,-.08,.08) for k,b,v in zip(SECTORS,SECTOR_BETA,self.sector_news)}
    def macro(self,*args,**kwargs):
        stress,usd,growth,expectations,cpi,report=super().macro(*args,**kwargs)
        demand=clamp((self.confidence-50)*.012,-.35,.35)
        risk=clamp((50-self.risk_appetite)*.001,-.03,.03)
        report.update(society_demand_impulse=demand,investor_stress_impulse=risk)
        return clamp(stress+risk,0,1),usd,clamp(growth+demand,-15,12),expectations,cpi,report
    def accountability(self,s,n,board,events):
        old=super().accountability(s,n,board,events)
        return replace(old,political_cb=clamp(old.political_cb+(self.trust_cb-50)*.012,0,100),
                       political_fin=clamp(old.political_fin+(self.trust_fin-50)*.012,0,100))

@dataclass
class EventSession(CalendarSession):
    society:Society=field(default_factory=Society)
    capitalization:Capitalization=field(default_factory=Capitalization)
    last_seen:dict=field(default_factory=dict,repr=False)
    cases:dict=field(default_factory=dict,repr=False)
    sector_news:list=field(default_factory=lambda:[0.]*6,repr=False)
    risk_shift:float=0.
    equity_quote:float=100.
    yield_quote:float=14.
    resolved_count:int=0
    neutral_count:int=0

    @classmethod
    def create(cls,seed=20261208,scenario='baseline'):
        x=super().create(seed,scenario)
        x.equity_quote=x.state.stock_index;x.yield_quote=x.state.yield_10y
        x.society.reallocate(x.state)
        return x
    def _incident(self,d):
        return select(self.state.seed,d,self.last_seen)
    def _lookup_incident(self,key):
        root=key.removesuffix(':update')
        if root in self.cases:return self.cases[root]
        event=self._incident(self.day)
        if event['id']==root:return event
        raise ValueError('unknown case')
    def _make_lab(self):
        return EventMarketLab(self.scenario,self.announced_rate,self.board_record,self.fx_shock,self.stress_shock,
            self.risk_shift,tuple(self.sector_news),self.society.public_confidence,self.society.risk_appetite,
            self.society.trust_cb,self.society.trust_fin)
    def _reaction(self,channel,signal):
        if channel=='none':return
        self.society.news(channel,signal)
        self.risk_shift=clamp(self.risk_shift+.003*signal,-.06,.06)
        for i,k in enumerate(SECTORS):
            if k in SECTOR_CHANNELS[channel]:self.sector_news[i]=clamp(self.sector_news[i]+.002*signal,-.04,.04)
        if channel in ('fx','geo'):
            self.fx_shock=clamp(self.fx_shock-.0015*signal,-.03,.03)
            self.quote*=exp(clamp(-.0015*signal,-.01,.01))
        if channel in ('bank','credit','geo','policy'):self.stress_shock=clamp(self.stress_shock-.002*signal,-.03,.03)
        # Indicative quotes respond to information when it arrives, never to
        # unreleased outcomes. These are not accounting prices or actual trades.
        self.equity_quote*=exp(clamp(.003*signal,-.015,.015))
        self.yield_quote=clamp(self.yield_quote-.035*signal,.5,50)
    def _process_day(self,d):
        x=self._incident(d)
        self.last_seen[x['template']]=d;self.cases[x['id']]=x
        self.news.append({k:x[k] for k in ('id','title','body','category')}|{'date':d.isoformat(),'origin':'FICTIONAL'})
        self.latent.append(x)
        # Initial pricing is based on expectations, later reaction on surprise.
        # Their sum equals the realized signed signal, absent clipping/decay.
        self._reaction(x['channel'],x['expected'])
        pending=[]
        for e in self.latent:
            if e['due']<=d:
                self._reaction(e['channel'],e['magnitude']-e['expected'])
                self.resolved_count+=1
                self.neutral_count+=int(e['magnitude']==0)
                self.news.append(followup(e)|{'category':e['category'],'origin':'FICTIONAL'})
            else:pending.append(e)
        self.latent=pending
        self.society.daily_decay()
        self.society.reallocate(replace(self.state,rate=self.announced_rate,yield_10y=self.yield_quote))
        self.daily_rate_sum+=self.announced_rate;self.days_in_month+=1
        if d.weekday()<5:
            r=rng(self.state.seed,d,'event11:quotes')
            self.quote*=exp(clamp(r.gauss(0,.004)-.0003*(self.announced_rate-self.state.rate),-.025,.025))
            self.equity_quote*=exp(clamp(r.gauss(0,.006),-.025,.025))
            self.yield_quote=clamp(self.yield_quote+r.gauss(0,.04)+.015*(self.announced_rate-self.state.rate),.5,50)
            self.tape.append({'date':d.isoformat(),'usd':self.quote,'stock_index':self.equity_quote,
                              'yield_10y':self.yield_quote,'origin':'SIMULATED_INDICATIVE'})
    def _close_month(self):
        s=self.state
        super()._close_month()
        n,l=self.closed_months[-1]
        stock_return=100*(n.stock_index/s.stock_index-1)
        self.society.month(s,n,l['research_auction_feedback'],stock_return)
        self.capitalization.advance(n,l['calendar']['days_covered'])
        l['version']=VERSION;l['society']=self.society.view();l['capitalization']=self.capitalization.view(n.sector_indices)
        # Auction results now known, unlike prospective daily indicative prices.
        self._publish('ofz_auction_result',l['calendar']['period'],self.day,l['research_auction_feedback'])
        self._publish('market_capitalization',l['calendar']['period'],self.day,l['capitalization'])
        self.equity_quote=n.stock_index;self.yield_quote=n.yield_10y
        self.risk_shift=0.;self.sector_news=[0.]*6
    def view(self):
        v=super().view()
        v['society']=self.society.view()
        # Copying the already released month-end cap does not expose pending GDP.
        v['capitalization']=self.capitalization.view(self.state.sector_indices)
        v['indicative_market']={'stock_index':self.equity_quote,'yield_10y':self.yield_quote,'origin':'SIMULATED_INDICATIVE'}
        v['version']=VERSION
        return v
