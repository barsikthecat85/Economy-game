"""Offline paired corporate benchmark and calendar campaign smoke."""
import argparse,json,math
from .research import campaign,aggregate,accounting
from .macro_lab import SCENARIOS,STRATEGIES
from . import balance_lab as previous,corporate_lab as candidate
from .calendar_lab import CalendarSession,CBAction,FinAction,START,END
from .core import CB,Fin,npc

def calendar_campaign(seed=1000,scenario='baseline'):
    x=CalendarSession.create(seed,scenario)
    covered=0; last=START; old=x.state
    while not x.finished():
        cb,fin=candidate.strategy(x.state,'balanced')
        rate=cb.rate if x.meeting() and not x.state.institutions.cb_departed else None
        a=CBAction(rate,cb.liquidity,cb.prudential) if not x.state.institutions.cb_departed else CBAction()
        b=FinAction(fin) if not x.state.institutions.fin_departed else FinAction()
        before=len(x.closed_months)
        x.step(a,b)
        assert last<x.day
        covered+=(x.day-last).days;last=x.day
        if len(x.closed_months)>before:
            assert len(x.closed_months)==before+1
            n,l=x.closed_months[-1];accounting(old,n,l);old=n
    assert covered==(END-START).days and len(x.closed_months)==49
    assert sum(l['calendar']['days_covered'] for _,l in x.closed_months)==covered
    return {'scenario':scenario,'seed':seed,'decisions':x.steps,'daily_crisis_decisions':x.daily_steps,
            'monthly_closes':len(x.closed_months),'days':covered,'board_meetings':len(x.board_history),
            'news_items':len(x.news),'indicative_quote_days':len(x.tape),
            'inflation_end':x.state.inflation,'growth_end':x.state.gdp_growth,'credit_loss':x.state.cumulative_credit_loss}

def run(seeds=20):
    if not 2<=seeds<=100:raise ValueError('2–100 seeds')
    groups=[];ids=range(1000,1000+seeds)
    cases=[('baseline','legacy_0.5.0')]+[(s,t) for s in SCENARIOS for t in STRATEGIES]
    for scenario,name in cases:
        control=name=='legacy_0.5.0'
        a=[campaign(i,scenario,name,legacy=control,variant=previous) for i in ids]
        b=a if control else [campaign(i,scenario,name,variant=candidate) for i in ids]
        aa,bb=aggregate(a),aggregate(b)
        groups.append({'scenario':scenario,'strategy':name,'previous':aa,'candidate':bb,
                       'delta':{k:round(bb[k]-aa[k],4) for k in aa},
                       'paired_lower_defaulted_debt':sum(y['defaulted_principal_pct_opening']<x['defaulted_principal_pct_opening'] for x,y in zip(a,b))})
    return {'origin':'SIMULATED_RESEARCH','engine':candidate.LAB_VERSION,'seed_range':[1000,999+seeds],
            'candidate_campaigns':len(cases)*seeds,'candidate_turns':len(cases)*seeds*49,
            'control_paths_reused':seeds,'groups':groups,
            'calendar':[calendar_campaign(1000,s) for s in SCENARIOS]}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--seeds',type=int,default=20);a=p.parse_args()
    print(json.dumps(run(a.seeds),ensure_ascii=False,allow_nan=False))
