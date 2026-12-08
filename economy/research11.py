"""Full offline calendar paths, no networking/database."""
import argparse,json,math
from collections import Counter
from .game11 import EventSession,VERSION
from .calendar_lab import CBAction,FinAction,START,END
from .corporate_lab import strategy
from .research import accounting
from .macro_lab import SCENARIOS
from .events11 import catalog

def run_campaign(seed,scenario):
    x=EventSession.create(seed,scenario)
    old=x.state
    for _ in range((END-START).days+1):
        if x.finished():break
        cb,fin=strategy(x.state,'balanced')
        a=CBAction(cb.rate if x.meeting() else None,cb.liquidity,cb.prudential) if not x.state.institutions.cb_departed else CBAction()
        b=FinAction(fin) if not x.state.institutions.fin_departed else FinAction()
        before=len(x.closed_months)
        x.step(a,b)
        if len(x.closed_months)>before:
            n,l=x.closed_months[-1];accounting(old,n,l);old=n
            assert l['version']==VERSION
            assert abs(sum(l['capitalization']['sector_value_trn'].values())-l['capitalization']['capitalization_trn'])<1e-8
            for v in l['society']['target_allocation'].values():assert abs(sum(v.values())-1)<1e-12
            for b in l['research_auction_feedback']['tenors'].values():assert .5<=b['secondary_after']<=50
    assert x.finished() and len(x.closed_months)==49
    assert len(x.cases)==(END-START).days
    assert x.resolved_count+len(x.latent)==len(x.cases)
    return {'seed':seed,'scenario':scenario,'decisions':x.steps,'crisis_days':x.daily_steps,'months':49,
            'primary_events':len(x.cases),'resolved':x.resolved_count,'neutral':x.neutral_count,
            'unique_templates':len(x.last_seen),'geopolitical_events':sum(e['category']=='geopolitics' for e in x.cases.values()),
            'capitalization_gdp_pct':x.view()['capitalization']['capitalization_gdp_pct'],
            'public_confidence':x.society.public_confidence,'risk_appetite':x.society.risk_appetite,
            'inflation':x.state.inflation,'growth':x.state.gdp_growth,'credit_loss':x.state.cumulative_credit_loss}

def run(seeds=4):
    if not 1<=seeds<=20:raise ValueError('1–20 seeds')
    rows=[run_campaign(seed,s) for s in SCENARIOS for seed in range(1000,1000+seeds)]
    return {'origin':'SIMULATED_RESEARCH','version':VERSION,'templates':len(catalog()),'categories':dict(Counter(t.category for t in catalog())),
            'campaigns':len(rows),'monthly_transitions':sum(r['months'] for r in rows),
            'primary_events':sum(r['primary_events'] for r in rows),'resolved':sum(r['resolved'] for r in rows),
            'neutral':sum(r['neutral'] for r in rows),'rows':rows}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--seeds',type=int,default=4);a=p.parse_args()
    print(json.dumps(run(a.seeds),ensure_ascii=False,allow_nan=False))
