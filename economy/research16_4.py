"""GAME-16.4 preregistered paired campaigns using the unchanged GAME-14 engine.

Strategies consume released observations only. Ex-post outcome measurement may
inspect the simulator, never the policy function. No economic coefficients are
changed and all seed/scenario cells must complete.
"""
import argparse,json,math,statistics
from pathlib import Path
from datetime import date
from calendar import monthrange
from collections import Counter
from .game14 import AdvisorSession,VERSION
from .calendar_lab import CBAction,FinAction,START
from .authority12 import Order
from .core import Fin,clamp
from .headquarters15 import released_reports,known_targets
from .capitalization16 import snapshot,bridge
from .advisors14 import METRICS,DEPARTMENTS
from .saves16 import verify_engine,digest,SOURCE_REVISION
from .research import accounting
from .macro_lab import SCENARIOS

PROTOCOL_PATH=Path(__file__).resolve().parents[1]/'research/game16_4_protocol.json'
P=json.loads(PROTOCOL_PATH.read_text(encoding='utf-8'))
POLICIES=(P['reference'],*P['alternatives'])
TH=P['thresholds']

def cells():
    assert tuple(P['scenarios'])==SCENARIOS and P['engine']==VERSION and P['engine_source']==SOURCE_REVISION
    return [(s,i) for s in SCENARIOS for i in range(P['seed_start'],P['seed_start']+P['seed_count'])]

def split(seed):
    return 'train' if seed-P['seed_start']<P['train_count'] else 'holdout'

def observations(v,reports,targets,active):
    """No state, scenario, seed, latent incidents or future outcomes in policy input."""
    last={}
    for p in v['publications']:
        if p['kind'] not in METRICS:continue
        if p['kind'] not in last or (p['period'],p['due'])>(last[p['kind']]['period'],last[p['kind']]['due']):
            last[p['kind']]=p
    def val(kind):
        p=last.get(kind)
        if p is None:return METRICS[kind][1]
        return float(p['value']['deficit'] if kind=='budget' else p['value'])
    return {'date':v['date'],'meeting':bool(v['meeting']),'crisis':bool(v['crisis']),
        'severe':bool(v['external_crisis']['severe_conflict_active']),'rate':v['announced_rate'],
        'cpi':val('cpi_yoy'),'growth':val('quarter_growth_proxy'),'capital':val('bank_capital_ratio'),
        'budget':val('budget'),'usd':v['usd_indicative'],'usd_close':val('usd_close'),
        'risk':v['society']['risk_appetite'],'yield10':v['indicative_market']['yield_10y'],
        'cash':v['authority']['facilities']['free_liquidity'],'escrow':v['settlement']['treasury_escrow'],
        'staff':dict(v['authority']['staff_remaining']),'pending':[(z['kind'],z['target']) for z in v['authority']['pending_orders'] if z['status']=='PENDING'],
        'tools':{k:{'cost':t['staff_cost'],'role':t['role']} for k,t in v['context_help']['actions'].items()},
        'firms':reports.get('firms',[]),'targets':targets['firm'],'active':active}

def policy(name,o,memory):
    if name not in POLICIES:raise ValueError('unknown policy')
    rate,cpi,growth,capital=o['rate'],o['cpi'],o['growth'],o['capital']
    # Reference: gradual published-data reaction, conservative fiscal stance,
    # same liquidity backstop as alternatives. All proposals require approval.
    target=8+1.25*(cpi-4)+.35*(growth-2.2)
    limit=.75
    spend=-.1 if o['budget']>.7 else 0.
    tax=0.;recap=0.;social=0.;long=.35 if o['yield10']>16 else .6
    if name=='inflation_first':
        target=8+1.65*(cpi-4)+.15*(growth-2.2);limit=1.
        spend=-.15 if cpi>5 else spend
    elif name=='growth_stability':
        target=8+1.05*(cpi-4)+.75*(growth-2.2)-.35*max(0,12-capital)
        spend=.2 if growth<2 and cpi<7 and o['budget']<.9 else spend
        recap=.25 if capital<10 else 0.
    elif name=='fiscal_consolidation':
        spend=-.3 if o['budget']>.35 else -.1
        tax=.3 if o['budget']>.7 and growth>0 else 0.
        long=.35 if o['yield10']>16 else .65
    elif name=='coordinated':
        target=8+1.35*(cpi-4)+.55*(growth-2.2)-.25*max(0,11-capital)
        spend=.15 if growth<2 and cpi<6 and o['budget']<.7 else -.15 if o['budget']>.7 else 0.
        recap=.2 if capital<10 else 0.
        social=.025 if growth<1 and o['budget']<.5 else 0.
    # No proposal outside a regular meeting; no access to future votes.
    cb=CBAction(rate=clamp(rate+clamp(target-rate,-limit,limit),1,35)) if o['active']['cb'] and o['meeting'] else CBAction()
    fin=FinAction(Fin(spending_adjustment=spend,tax_adjustment=tax,long_share=long,recap_budget=recap,social_delta=social)) if o['active']['fin'] else FinAction()
    day=date.fromisoformat(o['date']);week=(day-START).days//7
    if memory.get('week')==week:return cb,fin,()
    memory['week']=week
    budget=dict(o['staff']);pending=set(tuple(z) for z in o['pending']);orders=[]
    def add(kind,amount=0,target=None):
        t=o['tools'][kind];role=t['role']
        if not o['active'][role] or budget[role]<t['cost'] or (kind,target) in pending:return
        budget[role]-=t['cost'];pending.add((kind,target));orders.append(Order(role,kind,amount,target))
    if o['cash']<1:add('repo7',.25)
    if week%4==0:add('auction2' if long<.5 else 'auction10',.05)
    elif o['escrow']>.005:add('budget_payment',.03)
    if name=='inflation_first' and week%4==0:add('guidance',.5 if cpi>5 else -.25)
    if name in ('growth_stability','coordinated') and week%4==0:
        add('consult_board');add('consult_cabinet')
        if capital<10:add('prudential_review',-.2)
    if name=='coordinated' and week%8==0:
        if o['usd']>1.04*o['usd_close']:add('cb_fx',-.10);add('fin_fx',-.05)
        elif o['usd']<.96*o['usd_close']:add('cb_fx',.10)
    if name in ('market_development','coordinated') and week%4==0:
        add('infrastructure_review')
        # Voluntary issue, based only on released eligible company data and
        # public/synthetic names. Existing engine checks listing and consent.
        candidates=sorted(f['name'] for f in o['firms'] if f['name'] in o['targets'] and f['status']=='active' and f['rating'] in ('AAA','AA','A','BBB','BB'))
        if candidates:
            name_=candidates[(week//4)%len(candidates)]
            listed=name_.endswith(('borrower-A','borrower-B')) or name_ in memory.get('issued',set())
            add('spo' if listed else 'ipo',.05,name_)
    return cb,fin,tuple(orders)

def forecast_rows(x):
    by_id={f['id']:f for f in x.desk.forecasts}
    rows=[]
    for e in x.desk.evaluations:
        f=by_id[e['forecast_id']]
        year,month=map(int,f['target_period'].split('-'))
        horizon=(date(year,month,monthrange(year,month)[1])-date.fromisoformat(f['issued'])).days
        rows.append([f['department'],'short' if horizon<=P['forecast']['horizon_days'] else 'long',
                     f['point'],f['benchmark'],f['low'],f['high'],e['actual'],horizon])
    return rows

def run_campaign(seed,scenario,name):
    x=AdvisorSession.create(seed,scenario)
    opening=snapshot(x);old=x.state;memory={};crisis_days=0;daily=0
    v=x.view()
    while not x.finished():
        active={r:not getattr(x.state.institutions,r+'_departed') for r in ('cb','fin')}
        # Executed own issuance reports are observable. Never use hidden
        # issuer willingness, future settlement or the seed in policy.
        memory.setdefault('issued',set()).update(o['target'] for o in v['authority']['pending_orders'] if o['role']=='fin' and o['kind'] in ('ipo','spo') and o.get('actual',0)>0)
        obs=observations(v,released_reports(x,v),known_targets(x,v,'fin'),active)
        a,b,orders=policy(name,obs,memory)
        before=len(x.closed_months);d=x.day;crisis=x.crisis()
        v=x.step(a,b,orders=orders)
        if crisis:crisis_days+=(x.day-d).days
        daily+=int((x.day-d).days==1)
        if len(x.closed_months)>before:
            n,l=x.closed_months[-1];accounting(old,n,l);old=n
            assert l['version']==VERSION
        x.settlement.check(x.capitalization.quantities)
    assert len(x.closed_months)==49 and x.state.turn==49
    assert abs(x.fx_book.cb_fx+x.fx_book.fin_fx+x.fx_book.bank_fx-58)<1e-8
    assert len(x.policy_pending)+len(x.policy_evaluations)==49
    s=x.state;closes=x.closed_months;end=snapshot(x);attribution=bridge(opening,end)
    cap=100*s.bank_capital/s.bank_rwa;growth=statistics.mean(n.gdp_growth for n,_ in closes)
    debt_ratio=100*s.debt/end.gdp
    surviving=not(s.institutions.cb_departed or s.institutions.fin_departed)
    criteria={'inflation':TH['inflation_low']<=s.inflation<=TH['inflation_high'],
        'growth':growth>=TH['mean_growth_min'],'stability':cap>=TH['capital_ratio_min'] and not s.systemic_crisis,
        'fiscal':debt_ratio<=TH['debt_gdp_max'] and s.arrears<=TH['arrears_max'],
        'both_roles':surviving,'capitalization':end.ratio>=TH['capitalization_gdp_min']}
    issues=[o for o in x.orders if o['kind'] in ('ipo','spo')]
    row={'scenario':scenario,'seed':seed,'split':split(seed),'policy':name,'months':49,'decisions':x.steps,
        'daily_transitions':daily,'crisis_days':crisis_days,'crisis_months':sum(n.systemic_crisis for n,_ in closes),
        'severe':x.escalation.start is not None,'cap_gdp_pct':end.ratio,'cap_trn':end.cap,'gdp_proxy_trn':end.gdp,
        'debt_gdp_pct':debt_ratio,'debt_trn':s.debt,'arrears_trn':s.arrears,'fund_trn':s.fund,
        'inflation':s.inflation,'growth_end':s.gdp_growth,'growth_mean':growth,
        'mean_inflation_gap':statistics.mean(abs(n.inflation-4) for n,_ in closes),'rate':s.rate,'usd':s.usd,
        'bank_capital_ratio':cap,'credit_loss':s.cumulative_credit_loss,'bond_loss':s.cumulative_bond_loss,
        'real_income':s.real_income,'unemployment':s.unemployment,'both_survived':surviving,
        'cb_survived':not s.institutions.cb_departed,'fin_survived':not s.institutions.fin_departed,
        'default_events':sum(e['type']=='default' for _,l in closes for e in l['events']),
        'recap_trn':sum(l['fiscal']['recap_actual'] for _,l in closes),'private_recap_trn':x.settlement.total_bank_capital,
        'issued_proceeds_trn':x.issued_proceeds,'issue_requests':len(issues),
        'issue_successes':sum(o.get('actual',0)>0 for o in issues),'delisted':x.settlement.delisted,
        'secondary_turnover_trn':x.settlement.turnover,'investor_cash_trn':x.investor_cash,
        'order_status':dict(Counter(o['status'] for o in x.orders)),
        'criteria':criteria,'joint_macro':all(v for k,v in criteria.items() if k!='capitalization'),
        'joint_all':all(criteria.values()),'bridge_pp':attribution['components_pp'],
        'policy_evaluated':len(x.policy_evaluations),'forecasts_total':len(x.desk.forecasts),
        'forecasts':forecast_rows(x)}
    return row

def run_shard(index):
    grid=cells();n=P['shards']
    if not 0<=index<n:raise ValueError('invalid shard')
    verify_engine()
    rows=[]
    for scenario,seed in grid[index::n]:
        for name in POLICIES:
            row=run_campaign(seed,scenario,name);rows.append(row)
            print('GAME164_PATH '+json.dumps({k:v for k,v in row.items() if k!='forecasts'},ensure_ascii=False,allow_nan=False),flush=True)
    return {'protocol_sha256':digest(P),'engine':VERSION,'shard':index,'rows':rows}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--shard',type=int,required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    result=run_shard(args.shard);args.output.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding='utf-8')
