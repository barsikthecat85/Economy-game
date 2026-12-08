"""Retrospective CPI diagnostics, not a causal policy estimate or forecast."""
from pathlib import Path
from functools import lru_cache
import json, math, statistics

@lru_cache(maxsize=1)
def history():
    data=json.loads((Path(__file__).resolve().parents[1]/'data/macro_history.json').read_text())
    rows=tuple(tuple(r) for r in data['rows'])
    prev=None
    for month,rate,cpi in rows:
        year,m=map(int,month.split('-'))
        idx=year*12+m-1
        if not 1<=m<=12 or month>data['as_of'][:7] or (prev is not None and idx!=prev+1): raise ValueError('missing or unavailable month')
        if not all(math.isfinite(x) and 0<=x<=100 for x in (rate,cpi)): raise ValueError('invalid observations')
        prev=idx
    if len(rows)<60: raise ValueError('insufficient sample')
    return rows

def samples(rows):
    # Forecast target month t using only observations <=t-1. CPI is revised,
    # publication vintage not available; conditional retrospective one-step test.
    for i in range(18,len(rows)):
        month,_,y=rows[i]
        p=rows[i-1][2]
        gap=statistics.mean(r-c-4 for _,r,c in rows[i-18:i-8])
        yield month,p,gap,y

def predict(p,gap,alpha,beta):
    return p+alpha*(4-p)-beta*gap

def metrics(rows,alpha,beta):
    errors=[predict(p,gap,alpha,beta)-y for _,p,gap,y in rows]
    return {'n':len(errors),'mae_pp':statistics.mean(abs(e) for e in errors),
            'rmse_pp':math.sqrt(statistics.mean(e*e for e in errors)),
            'bias_pp':statistics.mean(errors)}

def fit(rows):
    # Small constrained grid, no tuning on held-out months.
    return min(((a/100,b/100) for a in range(21) for b in range(13)),
               key=lambda ab:metrics(rows,*ab)['rmse_pp'])

def report():
    rows=list(samples(history()))
    train=[r for r in rows if r[0]<'2025-01']
    test=[r for r in rows if r[0]>='2025-01']
    a,b=fit(train)
    out={'origin':'RETROSPECTIVE_CONDITIONAL','observations':len(history()),
         'fit':{'alpha':a,'beta':b,'start':train[0][0],'end':train[-1][0]},
         'train':{'start':train[0][0],'end':train[-1][0]},
         'holdout':{'start':test[0][0],'end':test[-1][0]}}
    for label,subset in [('train',train),('holdout',test)]:
        out[label].update(fitted=metrics(subset,a,b),persistence=metrics(subset,0,0),anchor_only=metrics(subset,.06,0))
    out['beats_persistence_holdout']=out['holdout']['fitted']['mae_pp']<out['holdout']['persistence']['mae_pp']
    return out
