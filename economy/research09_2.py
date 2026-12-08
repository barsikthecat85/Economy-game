"""Paired offline benchmark. Same seed/role rules and horizon as GAME-09."""
import argparse,json,statistics
from .research import campaign,aggregate
from .macro_lab import SCENARIOS,STRATEGIES
from . import balance_lab as candidate
from .reference09_2 import report as reference_report

def run(seeds=20):
    if not 2<=seeds<=100:raise ValueError('2–100 seeds')
    ids=range(1000,1000+seeds); groups=[]
    cases=[('baseline','legacy_0.5.0')]+[(s,t) for s in SCENARIOS for t in STRATEGIES]
    for scenario,name in cases:
        legacy=name=='legacy_0.5.0'
        a=[campaign(i,scenario,name,legacy) for i in ids]
        b=a if legacy else [campaign(i,scenario,name,variant=candidate) for i in ids]
        aa,bb=aggregate(a),aggregate(b)
        groups.append({'scenario':scenario,'strategy':name,'previous':aa,'candidate':bb,
            'delta':{k:round(bb[k]-aa[k],4) for k in aa},
            'paired_improvements':{k:sum(y[k]<x[k] for x,y in zip(a,b)) for k in ('default_events','defaulted_principal_pct_opening','crisis_months','mean_abs_inflation_gap')}})
    # Diagnostic gates, no tuning of observed data and no claim of empirical causality.
    lookup={(g['scenario'],g['strategy']):g for g in groups}
    base=lookup['baseline','balanced'];crisis=lookup['credit_crisis','balanced'];easy=lookup['baseline','easing']
    gates={
        'baseline_fewer_defaults':base['candidate']['default_events']<base['previous']['default_events'],
        'baseline_lower_defaulted_principal':base['candidate']['defaulted_principal_pct_opening']<base['previous']['defaulted_principal_pct_opening'],
        'bank_crisis_shorter':crisis['candidate']['crisis_months']<crisis['previous']['crisis_months'],
        'bank_crisis_some_recovery':crisis['candidate']['crisis_free_end']>0,
        'persistent_easing_confidence_cost':easy['candidate']['cb_confidence_end']<easy['previous']['cb_confidence_end']}
    return {'origin':'SIMULATED_RESEARCH','engine':candidate.LAB_VERSION,'seed_range':[1000,999+seeds],
            'candidate_campaigns':len(cases)*seeds,'candidate_turns':len(cases)*seeds*49,
            'note':'20 legacy control paths reused; 480 distinct research paths per version; candidate and previous fully paired; post-departure NPC continuation',
            'gates':gates,'reference':reference_report(),'groups':groups}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--seeds',type=int,default=20);a=p.parse_args()
    print(json.dumps(run(a.seeds),ensure_ascii=False,allow_nan=False))
