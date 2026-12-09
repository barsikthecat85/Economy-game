"""Aggregate completed matrix cells, evaluate paired policy and holdout forecasts."""
import argparse,json,math,statistics
from pathlib import Path
from collections import defaultdict
from .research16_4 import P,POLICIES,cells,split
from .advisors14 import DEPARTMENTS,METRICS
from .saves16 import digest

def percentile(values,q):
    if not values:return None
    a=sorted(values);i=(len(a)-1)*q;j=int(i)
    return a[j]+(a[min(j+1,len(a)-1)]-a[j])*(i-j)

def describe(values):
    if not values:return None
    return {'min':min(values),'p10':percentile(values,.1),'median':statistics.median(values),'p90':percentile(values,.9),'max':max(values),'mean':statistics.mean(values)}

def validate(parts):
    required={(s,i,p) for s,i in cells() for p in POLICIES}
    seen={};shards=set()
    for part in parts:
        assert part['protocol_sha256']==digest(P) and part['engine']==P['engine']
        shard=part['shard'];assert type(shard) is int and 0<=shard<P['shards'] and shard not in shards
        shards.add(shard)
        expected={(s,i,p) for s,i in cells()[shard::P['shards']] for p in POLICIES}
        actual=set()
        for row in part['rows']:
            k=(row['scenario'],row['seed'],row['policy'])
            assert k in expected and k not in actual and k not in seen and row['months']==49 and row['split']==split(row['seed'])
            actual.add(k);seen[k]=row
        assert actual==expected
    assert shards==set(range(P['shards'])) and set(seen)==required
    for s,i in cells():
        assert len({seen[s,i,p]['severe'] for p in POLICIES})==1,'exogenous severe event pairing diverged'
    return seen

METRIC_KEYS=('cap_gdp_pct','inflation','growth_mean','debt_gdp_pct','bank_capital_ratio','mean_inflation_gap',
             'credit_loss','bond_loss','crisis_months','crisis_days','arrears_trn','fund_trn','real_income',
             'unemployment','issued_proceeds_trn','issue_successes','delisted','recap_trn','private_recap_trn',
             'secondary_turnover_trn','default_events','investor_cash_trn')
PAIR_KEYS=('cap_gdp_pct','growth_mean','mean_inflation_gap','debt_gdp_pct','bank_capital_ratio','credit_loss','crisis_months','arrears_trn','issued_proceeds_trn','real_income')

def summarize(rows):
    if not rows:return {'n':0}
    return {'n':len(rows),'distribution':{k:describe([r[k] for r in rows]) for k in METRIC_KEYS},
        'criteria_hits':{k:sum(r['criteria'][k] for r in rows) for k in rows[0]['criteria']},
        'joint_macro':sum(r['joint_macro'] for r in rows),'joint_all':sum(r['joint_all'] for r in rows),
        'both_survived':sum(r['both_survived'] for r in rows),'severe':sum(r['severe'] for r in rows),
        'mean_bridge_pp':{k:statistics.mean(r['bridge_pp'][k] for r in rows) for k in rows[0]['bridge_pp']},
        'issue_requests':sum(r['issue_requests'] for r in rows),'issue_successes':sum(r['issue_successes'] for r in rows)}

def paired(seen,grid,policy):
    pairs=[(seen[s,i,P['reference']],seen[s,i,policy]) for s,i in grid]
    if not pairs:return {'n':0}
    return {'n':len(pairs),'delta':{k:describe([b[k]-a[k] for a,b in pairs]) for k in PAIR_KEYS},
        'cap_improved':sum(b['cap_gdp_pct']>a['cap_gdp_pct'] for a,b in pairs),
        'cap_reached':sum(b['criteria']['capitalization'] for _,b in pairs),
        'joint_macro_gained':sum(not a['joint_macro'] and b['joint_macro'] for a,b in pairs),
        'joint_macro_lost':sum(a['joint_macro'] and not b['joint_macro'] for a,b in pairs),
        'joint_all_gained':sum(not a['joint_all'] and b['joint_all'] for a,b in pairs),
        'joint_all_lost':sum(a['joint_all'] and not b['joint_all'] for a,b in pairs)}

def train_model(rows):
    # Train only reference-policy rows from designated train seeds. No future
    # actuals enter the engine or application; fit an offline challenger.
    assert rows and len(rows)>=P['forecast']['min_train']
    def err(alpha):return statistics.mean(abs(b+alpha*(p-b)-a) for _,_,p,b,l,h,a,d in rows)
    alpha=min(P['forecast']['alphas'],key=lambda x:(err(x),x))
    residual=sorted(abs(b+alpha*(p-b)-a) for _,_,p,b,l,h,a,d in rows)
    n=len(rows);rank=min(n,math.ceil((n+1)*P['forecast']['nominal_coverage']))
    return {'alpha':alpha,'halfwidth':residual[rank-1],'train_n':n,'train_mae':err(alpha)}

def score(rows,model,dep):
    if not rows:return {'n':0}
    _,_,lo,hi=METRICS[DEPARTMENTS[dep][2]]
    def metrics(errors,inside,width):
        return {'mae':statistics.mean(abs(e) for e in errors),'rmse':math.sqrt(statistics.mean(e*e for e in errors)),
                'bias':statistics.mean(errors),'coverage_pct':100*statistics.mean(inside) if inside is not None else None,
                'mean_width':statistics.mean(width) if width is not None else None}
    old=[];base=[];new=[];old_in=[];new_in=[];old_width=[];new_width=[]
    for _,_,point,benchmark,low,high,actual,horizon in rows:
        center=min(hi,max(lo,benchmark+model['alpha']*(point-benchmark)))
        left=max(lo,center-model['halfwidth']);right=min(hi,center+model['halfwidth'])
        old.append(point-actual);base.append(benchmark-actual);new.append(center-actual)
        old_in.append(low<=actual<=high);new_in.append(left<=actual<=right)
        old_width.append(high-low);new_width.append(right-left)
    return {'n':len(rows),'original':metrics(old,old_in,old_width),'persistence':metrics(base,None,None),'challenger':metrics(new,new_in,new_width)}

def calibration(seen):
    rows_by=defaultdict(list)
    for (scenario,seed,policy),r in seen.items():
        for f in r['forecasts']:
            rows_by[(scenario,split(seed),policy,f[0],f[1])].append(f)
    result=[]
    for dep in DEPARTMENTS:
        for horizon in ('short','long'):
            def collect(scenarios,stage,policies,horizons):
                return [f for s in scenarios for p in policies for h in horizons for f in rows_by[s,stage,p,dep,h]]
            train=collect(P['scenarios'],'train',[P['reference']],[horizon])
            test=collect(P['scenarios'],'holdout',[P['reference']],[horizon])
            if not test:continue
            if len(train)<P['forecast']['min_train']:
                train=collect(P['scenarios'],'train',[P['reference']],['short','long']);pooled=True
            else:pooled=False
            if len(train)<P['forecast']['min_train']:continue
            model=train_model(train)
            alternative=collect(P['scenarios'],'holdout',P['alternatives'],[horizon])
            scenarios={}
            for s in P['scenarios']:
                own=collect([s],'holdout',[P['reference']],[horizon])
                other=collect([t for t in P['scenarios'] if t!=s],'train',[P['reference']],[horizon])
                if len(other)<P['forecast']['min_train']:
                    other=collect([t for t in P['scenarios'] if t!=s],'train',[P['reference']],['short','long'])
                scenarios[s]={'holdout':score(own,model,dep),'leave_scenario_out':score(own,train_model(other),dep) if len(other)>=P['forecast']['min_train'] else None}
            result.append({'department':dep,'metric':DEPARTMENTS[dep][2],'horizon':horizon,'pooled_horizons':pooled,
                           'model':model,'holdout_reference':score(test,model,dep),'holdout_alternatives':score(alternative,model,dep),'scenario':scenarios})
    return result

def report(parts):
    seen=validate(parts);rows=list(seen.values());grid=cells()
    groups=[];comparisons=[]
    strata={'all':grid,**{s:[(t,i) for t,i in grid if t==s] for s in P['scenarios']},
            'severe':[(s,i) for s,i in grid if seen[s,i,P['reference']]['severe']],
            'no_severe':[(s,i) for s,i in grid if not seen[s,i,P['reference']]['severe']]}
    for stratum,g in strata.items():
        for p in POLICIES:
            groups.append({'stratum':stratum,'policy':p,**summarize([seen[s,i,p] for s,i in g])})
            if p!=P['reference']:comparisons.append({'stratum':stratum,'policy':p,**paired(seen,g,p)})
    return {'protocol_sha256':digest(P),'engine':P['engine'],'campaigns':len(rows),'pairs':len(grid)*(len(POLICIES)-1),
        'monthly_closes':sum(r['months'] for r in rows),'decision_transitions':sum(r['decisions'] for r in rows),
        'severe_cells':len(strata['severe']),'cap_hits':sum(r['criteria']['capitalization'] for r in rows),
        'joint_all':sum(r['joint_all'] for r in rows),'cap_max':max(r['cap_gdp_pct'] for r in rows),
        'forecasts_total':sum(r['forecasts_total'] for r in rows),'forecasts_scored':sum(len(r['forecasts']) for r in rows),
        'groups':groups,'paired':comparisons,'calibration':calibration(seen),
        'limitations':['Synthetic GDP proxy and opening 25% assumption; no official trailing GDP or actual stock universe correction.',
                       'Shared reference paths and forecast rows are correlated; descriptive sample statistics, not independent probabilities.',
                       'Challenger is offline; coverage target is empirical on simulated training errors, not a real-world confidence level.',
                       'No economic coefficient, scenario hazard or difficulty setting changed.']}

def compact(r):
    print('GAME164_META '+json.dumps({k:v for k,v in r.items() if k not in ('groups','paired','calibration')},ensure_ascii=False))
    for g in r['groups']:
        if not g['n']:continue
        d=g['distribution']
        print('GAME164_GROUP '+json.dumps({'stratum':g['stratum'],'policy':g['policy'],'n':g['n'],
            'cap':d['cap_gdp_pct'],'growth':d['growth_mean']['mean'],'inflation':d['inflation']['mean'],
            'debt_gdp':d['debt_gdp_pct']['mean'],'bank_capital':d['bank_capital_ratio']['mean'],
            'macro_hits':g['joint_macro'],'all_hits':g['joint_all'],'cap_hits':g['criteria_hits']['capitalization'],
            'both_survived':g['both_survived'],'mean_bridge_pp':g['mean_bridge_pp'],
            'issue_requests':g['issue_requests'],'issue_successes':g['issue_successes']},ensure_ascii=False))
    for p in r['paired']:
        if p['n']:print('GAME164_PAIR '+json.dumps({'stratum':p['stratum'],'policy':p['policy'],'n':p['n'],
            'mean_delta':{k:v['mean'] for k,v in p['delta'].items()},'cap_improved':p['cap_improved'],
            'macro_gained':p['joint_macro_gained'],'macro_lost':p['joint_macro_lost']},ensure_ascii=False))
    for c in r['calibration']:
        print('GAME164_FORECAST '+json.dumps({k:v for k,v in c.items() if k!='scenario'},ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    paths=sorted(a.input.rglob('shard-*.json'))
    data=report([json.loads(f.read_text(encoding='utf-8')) for f in paths])
    a.output.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    compact(data)
