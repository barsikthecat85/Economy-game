"""Independent same-seed policy impulse audit of the accepted engine.

No new economic parameters. Actual proposals pass the ordinary calendar,
approval, staff, collateral, cash and issuer-consent mechanisms.
"""
from pathlib import Path
from dataclasses import replace
from math import fsum,isfinite
from statistics import mean,median
import argparse,json
from .game14 import AdvisorSession,VERSION
from .calendar_lab import CBAction,FinAction
from .authority12 import Order
from .core import clamp
from .headquarters15 import released_reports,known_targets
from .research16_4 import observations,policy
from .capitalization16 import snapshot
from .research import accounting
from .saves16 import verify_engine,digest,SOURCE_REVISION

P=json.loads((Path(__file__).resolve().parents[1]/'research/game16_4b_transmission_protocol.json').read_text())
NAMES=('reference',*P['interventions'])
ORDER_PULSES={'repo':('repo7',.5),'fx_sale':('cb_fx',-.25),'prudential_ease':('prudential_review',-.25),'infrastructure':('infrastructure_review',0.),'ipo':('ipo',.05)}
METRICS=('rate','cpi','expectations','growth','usd','stress','bank_capital_pct','bank_cash',
         'debt','arrears','budget_deficit','coupon_due','gross_issuance','principal_arrears',
         'fund','real_income','unemployment','cb_confidence','fin_confidence','cap_gdp',
         'primary_proceeds','credit_loss','bond_loss','defaulted_principal','refinancing',
         'principal_due','firm_cash','firm_interest','demand_gap','price_gap','fiscal_impulse',
         'regional_arrears','sfr_arrears','fin_penalty_arrears','fin_growth_contribution',
         'fin_other_contribution','fin_confidence_residual')

def pulse(name,o,a,b,orders,mark):
    """Offer exactly one incremental action. mark is external experiment metadata."""
    if name=='reference' or mark:return a,b,orders
    if name in ('rate_up','rate_down'):
        if not o['active']['cb'] or not o['meeting'] or a.rate is None:return a,b,orders
        base=a.rate;proposal=clamp(base+(1. if name=='rate_up' else -1.),1,35)
        if proposal==base:return a,b,orders
        mark.update(date=o['date'],kind='rate',base=base,proposal=proposal)
        return replace(a,rate=proposal),b,orders
    if name in ('spending_up','spending_down','vat_up'):
        if not o['active']['fin'] or b.proposal is None:return a,b,orders
        field='vat_delta' if name=='vat_up' else 'spending_adjustment'
        delta=1. if name=='vat_up' else .2 if name=='spending_up' else -.2
        base=getattr(b.proposal,field);proposal=clamp(base+delta,-3,3) if field=='vat_delta' else clamp(base+delta,-.4,.4)
        if proposal==base:return a,b,orders
        mark.update(date=o['date'],kind='fiscal',field=field,base=base,proposal=proposal)
        return a,FinAction(replace(b.proposal,**{field:proposal})),orders
    kind,amount=ORDER_PULSES[name];tool=o['tools'][kind];role=tool['role'];target=None
    if not o['active'][role]:return a,b,orders
    if name=='ipo':
        candidates=sorted(f['name'] for f in o['firms'] if f['name'] in o['targets']
              and not f['name'].endswith(('borrower-A','borrower-B')) and f['status']=='active'
              and f['rating'] in ('AAA','AA','A','BBB','BB'))
        if not candidates:return a,b,orders
        target=candidates[0]
    if (kind,target) in o['pending']:return a,b,orders
    existing=next((z for z in orders if (z.kind,z.target)==(kind,target)),None)
    base=existing.amount if existing else 0.
    if existing:
        if name!='repo':return a,b,orders
        amount=min(2.,base+.5)
        new=tuple(replace(z,amount=amount) if z==existing else z for z in orders)
    else:
        used=sum(o['tools'][z.kind]['cost'] for z in orders if z.role==role)
        if used+tool['cost']>o['staff'][role] or len(orders)>=8:return a,b,orders
        new=(*orders,Order(role,kind,amount,target))
    mark.update(date=o['date'],kind='order',instrument=kind,target=target,base=base,proposal=amount)
    return a,b,new

def month_row(x,old,n,l):
    fiscal=l['fiscal'];m=l['research_macro'];i=n.institutions
    fr=[f for f in l['corporate'] if not f.get('suspended')]
    # Explicit components of the existing political confidence formula.
    # Residual includes pre-vote trust adjustment and clipping, NOT an
    # attributed shock or an estimate of causal effect.
    growth_term=.25*n.gdp_growth
    arrears_term=-2*min(3,n.arrears)
    other=-.8*i.household_pressure-.45*i.regional_pressure-.35*i.security_spending_pressure-(.25 if not l['politics']['fiscal_bill']['approved'] else 0)
    residual=n.political_fin-old.political_fin-growth_term-arrears_term-other
    row=dict(month=n.turn,period=l['calendar']['period'],rate=n.rate,cpi=n.inflation,
        expectations=n.expectations,growth=n.gdp_growth,usd=n.usd,stress=n.stress,
        bank_capital_pct=100*n.bank_capital/n.bank_rwa,bank_cash=n.bank_liquidity,
        debt=n.debt,arrears=n.arrears,budget_deficit=l['deficit'],coupon_due=fiscal['coupon_due'],
        gross_issuance=fiscal['gross_issuance'],principal_arrears=fiscal['principal_arrears'],
        fund=n.fund,real_income=n.real_income,unemployment=n.unemployment,
        cb_confidence=n.political_cb,fin_confidence=n.political_fin,cap_gdp=snapshot(x).ratio,
        primary_proceeds=x.issued_proceeds,credit_loss=n.cumulative_credit_loss,bond_loss=n.cumulative_bond_loss,
        defaulted_principal=fsum(e['loss']/.55 for e in l['events'] if e['type']=='default'),
        refinancing=fsum(f['refinancing'] for f in fr),principal_due=fsum(f['principal_due'] for f in fr),
        firm_cash=fsum(f.cash for f in n.firms),firm_interest=fsum(f['interest_due'] for f in fr),
        demand_gap=m['demand_gap_pp'],price_gap=m['price_gap_pp'],fiscal_impulse=m['fiscal_impulse_pct_gdp_annualized'],
        regional_arrears=fsum(r.arrears for r in n.regions),sfr_arrears=n.sfr_arrears,
        fin_penalty_arrears=arrears_term,fin_growth_contribution=growth_term,
        fin_other_contribution=other,fin_confidence_residual=residual,
        fin_departed=i.fin_departed,cb_departed=i.cb_departed,systemic=n.systemic_crisis,
        bill_approved=l['politics']['fiscal_bill']['approved'],bill_required=l['politics']['fiscal_bill']['required'],
        board_approved=l['politics']['board']['approved'],
        vat=n.tax_policy.vat,prudential=x.prudential,
        fiscal_funding={'revenue':l['revenue'],'spending':l['spending'],'opening_arrears':old.arrears,
                        'fund_draw':l['fund_draw'],'cash_used':l['cash_used'],'net_issuance':l['net_issuance'],
                        'surplus':l['surplus_to_cash'],'closing_arrears':n.arrears,
                        'debt_ceiling':fiscal['debt_ceiling'],'principal_due':fiscal['principal_due'],
                        'principal_paid':fiscal['principal_paid'],'auction_offered':fiscal['auction']['offered'],
                        'auction_accepted':fiscal['auction']['accepted']})
    assert all(isfinite(row[k]) for k in METRICS)
    assert abs(old.political_fin+growth_term+arrears_term+other+residual-n.political_fin)<1e-8
    return row

def run(seed,scenario,name):
    x=AdvisorSession.create(seed,scenario);v=x.view();memory={};mark={};rows=[];old=x.state
    # Fiscal proposal must persist through the chosen monthly close even when
    # the reference strategy refreshes its proposal on each weekly window.
    fiscal_turn=None;order_id=None
    while not x.finished():
        active={r:not getattr(x.state.institutions,r+'_departed') for r in ('cb','fin')}
        obs=observations(v,released_reports(x,v),known_targets(x,v,'fin'),active)
        a,b,orders=policy(P['reference'],obs,memory)
        was_marked=bool(mark)
        a,b,orders=pulse(name,obs,a,b,orders,mark)
        just=bool(mark) and not was_marked
        if just:
            mark['month']=len(x.closed_months)+1
            if mark['kind']=='fiscal':fiscal_turn=len(x.closed_months)
            elif mark['kind']=='order':
                j=next(i for i,z in enumerate(orders) if z.kind==mark['instrument'] and z.target==mark['target'])
                order_id=len(x.orders)+j+1
        if fiscal_turn==len(x.closed_months) and b.proposal is not None:
            b=FinAction(replace(b.proposal,**{mark['field']:mark['proposal']}))
        before=len(x.closed_months);board_before=len(x.board_history)
        v=x.step(a,b,orders=orders)
        if just and mark['kind']=='rate':
            assert len(x.board_history)==board_before+1
            vote=x.board_history[-1]
            mark.update(accepted=vote['approved'],actual=x.announced_rate,votes_for=vote['for'])
        if len(x.closed_months)>before:
            n,l=x.closed_months[-1];accounting(old,n,l)
            rows.append(month_row(x,old,n,l));old=n
            if fiscal_turn==before:
                mark.update(accepted=l['politics']['fiscal_bill']['approved'],
                            actual_package=l['politics']['fiscal_bill']['approved'],
                            rejection_stage=next((s['stage'] for s in l['politics']['fiscal_bill']['stages'] if not s['passed']),None))
        x.settlement.check(x.capitalization.quantities)
    assert len(rows)==49
    assert abs(x.fx_book.cb_fx+x.fx_book.fin_fx+x.fx_book.bank_fx-58)<1e-8
    if order_id is not None:
        o=next(z for z in x.orders if z['id']==order_id)
        mark.update(status=o['status'],actual=o.get('actual'),reason=o.get('reason'),
                    accepted=o['status'] in ('EXECUTED','PARTIAL'))
    if mark and mark['kind']=='fiscal':
        mark['final_vat']=rows[-1]['vat']
    return {'scenario':scenario,'seed':seed,'treatment':name,'intervention':mark or None,
            'severe':x.escalation.start is not None,'months':rows}

def pairs(rows):
    by={(r['scenario'],r['seed'],r['treatment']):r for r in rows}
    expected={(s,i,t) for s in P['scenarios'] for i in range(P['seed_start'],P['seed_start']+P['seed_count']) for t in NAMES}
    assert len(by)==len(rows)==len(expected) and set(by)==expected
    result=[]
    for s,i,t in sorted(expected):
        if t=='reference':continue
        ref=by[s,i,'reference'];alt=by[s,i,t]
        assert ref['severe']==alt['severe']
        mark=alt['intervention'];horizons={}
        # Calendar-relative comparisons from start of the campaign; record
        # actual intervention month to avoid treating pre-action months as response.
        for h in P['horizons']:
            a,b=ref['months'][h-1],alt['months'][h-1]
            horizons[str(h)]={k:b[k]-a[k] for k in METRICS}
        result.append({'scenario':s,'seed':i,'treatment':t,'intervention':mark,'severe':alt['severe'],
                       'delta':horizons,'after_intervention':{str(h):bool(mark and h>=mark['month']) for h in P['horizons']}})
    return result

def summarize(rows):
    pr=pairs(rows);out=[]
    for scope in ('all',*P['scenarios']):
        for t in P['interventions']:
            a=[r for r in pr if r['treatment']==t and (scope=='all' or r['scenario']==scope)]
            tried=[r for r in a if r['intervention']];accepted=[r for r in tried if r['intervention'].get('accepted')]
            horizons={}
            for h in map(str,P['horizons']):
                eligible=[r for r in a if r['after_intervention'][h]]
                # unconditional ITT includes rejection and non-submission.
                def stat(rr,k):
                    if not rr:return None
                    v=[r['delta'][h][k] for r in rr]
                    return {'mean':mean(v),'median':median(v),'min':min(v),'max':max(v),'positive':sum(z>1e-9 for z in v),'negative':sum(z< -1e-9 for z in v)}
                horizons[h]={'n':len(a),'after_intervention':len(eligible),
                    'itt':{k:stat(a,k) for k in METRICS},
                    'accepted_descriptive':{k:stat([r for r in accepted if r['after_intervention'][h]],k) for k in METRICS}}
            out.append({'scope':scope,'treatment':t,'n':len(a),'submitted':len(tried),'accepted':len(accepted),'horizons':horizons})
    refs=[r for r in rows if r['treatment']=='reference']
    # Audit recurring political/fiscal pressure from reference paths only.
    diagnostic={}
    for s in P['scenarios']:
        paths=[r for r in refs if r['scenario']==s];m=[z for r in paths for z in r['months']]
        diagnostic[s]={'paths':len(paths),'fin_departures':sum(r['months'][-1]['fin_departed'] for r in paths),
            'monthly_mean':{k:mean(z[k] for z in m) for k in ('growth','demand_gap','price_gap','fiscal_impulse','arrears','principal_arrears','fin_penalty_arrears','fin_growth_contribution','fin_other_contribution','fin_confidence_residual','defaulted_principal','refinancing','principal_due')}}
    return {'protocol_sha256':digest(P),'engine':VERSION,'campaigns':len(rows),'pairs':len(pr),
            'monthly_closes':49*len(rows),'groups':out,'reference_diagnostics':diagnostic}

def main():
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='cmd',required=True)
    s=sub.add_parser('shard');s.add_argument('--index',type=int,required=True);s.add_argument('--output',type=Path,required=True)
    s=sub.add_parser('aggregate');s.add_argument('--input',type=Path,required=True);s.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();verify_engine();assert P['engine']==VERSION and P['source']==SOURCE_REVISION
    if a.cmd=='shard':
        assert 0<=a.index<len(P['scenarios'])
        scenario=P['scenarios'][a.index];rows=[]
        for seed in range(P['seed_start'],P['seed_start']+P['seed_count']):
            for treatment in NAMES:
                row=run(seed,scenario,treatment);rows.append(row)
                print('GAME164B_PATH',scenario,seed,treatment,json.dumps(row['intervention'],ensure_ascii=False,allow_nan=False),flush=True)
        a.output.write_text(json.dumps({'protocol_sha256':digest(P),'rows':rows},ensure_ascii=False,allow_nan=False),encoding='utf-8')
    else:
        parts=[json.loads(f.read_text()) for f in sorted(a.input.rglob('transmission-*.json'))]
        assert len(parts)==len(P['scenarios']) and all(p['protocol_sha256']==digest(P) for p in parts)
        report=summarize([r for p in parts for r in p['rows']])
        a.output.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding='utf-8')
        print('GAME164B_META '+json.dumps({k:v for k,v in report.items() if k!='groups'}))
        for g in report['groups']:
            if g['scope']=='all':
                print('GAME164B_RESPONSE '+json.dumps({'treatment':g['treatment'],'n':g['n'],'submitted':g['submitted'],'accepted':g['accepted'],
                    'horizons':{h:{k:v['itt'][k]['mean'] for k in ('rate','cpi','growth','usd','bank_cash','arrears','fin_confidence','cap_gdp','primary_proceeds','demand_gap','price_gap')} for h,v in g['horizons'].items()}}))
if __name__=='__main__':main()
