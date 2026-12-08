"""Sparse historical reference diagnostics; annual observations, no causal fit."""
from pathlib import Path
from functools import lru_cache
import json,math,statistics
@lru_cache(maxsize=1)
def _load():
    d=json.loads((Path(__file__).resolve().parents[1]/'data/macro_reference09_2.json').read_text())
    rows=d['annual']
    if [r[0] for r in rows]!=list(range(2021,2026)): raise ValueError('year coverage')
    for year,gdp,growth,rev,spend,fx,profit in rows:
        if not all(math.isfinite(x) for x in (gdp,growth,rev,spend,fx)) or min(gdp,rev,spend,fx)<=0:raise ValueError('invalid observation')
        if profit is not None and not math.isfinite(profit):raise ValueError('invalid profit')
    if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in d['anchors'].values()):raise ValueError('invalid anchor')
    return d

def anchors():return dict(_load()['anchors'])
def report():
    d=_load(); rows=d['annual']; train=rows[:-1]; test=rows[-1]
    # Simple reference models, fitted only through 2024. Not integrated into the
    # future structural simulation or presented as a validation of it.
    g=statistics.mean(r[2] for r in train)
    rev=statistics.mean(r[3]/r[1] for r in train)
    spend=statistics.mean(r[4]/r[1] for r in train)
    fxdrift=statistics.mean(math.log(b[5]/a[5]) for a,b in zip(train,train[1:]))
    profit=statistics.mean(r[6] for r in train if r[6] is not None)
    pairs=[
       ('real_gdp_growth_pct',test[2],g,train[-1][2]),
       ('usd_rub_end_year',test[5],train[-1][5]*math.exp(fxdrift),train[-1][5]),
       ('federal_revenue_trn_conditional_gdp',test[3],test[1]*rev,test[1]*train[-1][3]/train[-1][1]),
       ('federal_spending_trn_conditional_gdp',test[4],test[1]*spend,test[1]*train[-1][4]/train[-1][1]),
       ('bank_net_profit_trn',test[6],profit,train[-1][6])]
    return {'origin':'RETROSPECTIVE_SPARSE_REFERENCE','train_years':[2021,2024],'holdout_year':2025,
      'holdout_n_per_series':1,'conditional_budget_uses_realized_nominal_gdp':True,
      'historical':[{'year':y,'gdp_trn':gdp,'real_growth_pct':gg,'usd_rub':fx,'revenue_trn':r,'spending_trn':s,'deficit_pct_gdp':100*(s-r)/gdp,'bank_net_profit_trn':p} for y,gdp,gg,r,s,fx,p in rows],
      'holdout':[{'metric':k,'actual':a,'reference':b,'persistence':c,'reference_abs_error':abs(a-b),'persistence_abs_error':abs(a-c)} for k,a,b,c in pairs],
      'anchors':anchors()}
