"""Independent paired candidate comparisons and fiscal approval diagnostics."""
import argparse,json,statistics
from pathlib import Path
from dataclasses import replace
from .core import Fin,advance
from .game14 import AdvisorSession
from .structural_session16 import StructuralSession,Assumptions,VERSION
from .research16_4 import observations,policy
from .headquarters15 import released_reports,known_targets
from .research import accounting
from .capitalization16 import snapshot
from .saves16 import verify_engine
from .macro_lab import SCENARIOS

SEEDS=range(165000,165003)
POLICIES=('status_quo','market_development')
VARIANTS={'reference':None,'candidate':Assumptions(),
          'low':Assumptions(max_monthly_capex=.006,elasticity=.20,represented_output_share=.15,install_months=6),
          'high':Assumptions(max_monthly_capex=.018,elasticity=.40,represented_output_share=.35,install_months=2)}
PROBE_MONTHS=(1,4,12,24)
class FiscalProbeSession(AdvisorSession):
    """Research-only one-close counterfactual, actual agents and actual voting."""
    def _make_lab(self):
        lab=super()._make_lab();s=self.state
        if s.turn+1 not in PROBE_MONTHS or s.institutions.fin_departed:return lab
        cb=self._monthly_cb(s)
        ref=Fin(long_share=self.fin_proposal.long_share)
        a,la=advance(s,cb,ref,lab=lab);accounting(s,a,la)
        for k,fin in [('spending_up',replace(ref,spending_adjustment=.2)),
                      ('spending_down',replace(ref,spending_adjustment=-.2)),
                      ('vat_up',replace(ref,vat_delta=1.))]:
            b,lb=advance(s,cb,fin,lab=lab);accounting(s,b,lb)
            bill=lb['politics']['fiscal_bill']
            self.probes.append({'month':s.turn+1,'instrument':k,'approved':bill['approved'],
                'rejected_stage':next((q['stage'] for q in bill['stages'] if not q['passed']),None),
                'growth_delta':b.gdp_growth-a.gdp_growth,'inflation_delta':b.inflation-a.inflation,
                'deficit_delta':lb['deficit']-la['deficit'],'arrears_delta':b.arrears-a.arrears,
                'debt_delta':b.debt-a.debt,'approved_impulse':lb['research_macro']['fiscal_impulse_pct_gdp_annualized'],
                'vat_current':b.tax_policy.vat,'tax_scheduled':any(e['type']=='tax_reform_approved' for e in lb['events']),
                'effective_turn':b.pending_reform.effective_turn if b.pending_reform else None})
        return lab

def run(seed,scenario,name,variant):
    params=VARIANTS[variant]
    if params is None:
        x=FiscalProbeSession.create(seed,scenario);x.probes=[]
    else:x=StructuralSession.create(seed,scenario,params)
    v=x.view();memory={};old=x.state;rows=[]
    while not x.finished():
        active={r:not getattr(x.state.institutions,r+'_departed') for r in ('cb','fin')}
        obs=observations(v,released_reports(x,v),known_targets(x,v,'fin'),active)
        a,b,orders=policy(name,obs,memory)
        memory.setdefault('issued',set()).update(o['target'] for o in v['authority']['pending_orders'] if o['role']=='fin' and o['kind'] in ('ipo','spo') and o.get('actual',0)>0)
        before=len(x.closed_months);v=x.step(a,b,orders=orders)
        if len(x.closed_months)>before:
            n,l=x.closed_months[-1];accounting(old,n,l);old=n
            row={'turn':n.turn,'growth':n.gdp_growth,'cpi':n.inflation,'rate':n.rate,'debt':n.debt,
                 'arrears':n.arrears,'cap_gdp':snapshot(x).ratio,'bank_capital_pct':100*n.bank_capital/n.bank_rwa,
                 'credit_loss':n.cumulative_credit_loss,'real_income':n.real_income,
                 'fin_confidence':n.political_fin,'fin_departed':n.institutions.fin_departed,
                 'cb_departed':n.institutions.cb_departed,'severe':x.escalation.start is not None}
            if params is not None:row.update(l['structural'])
            rows.append(row)
        x.settlement.check(x.capitalization.quantities)
    assert len(rows)==49
    assert abs(x.fx_book.cb_fx+x.fx_book.fin_fx+x.fx_book.bank_fx-58)<1e-8
    if params is not None:
        assert abs(sum(r['capex_paid'] for r in rows)-x.supplier_receipts)<1e-8
        assert abs(sum(r['listing_existing_value'] for r in rows)-x.listing_existing_value)<1e-8
    return {'scenario':scenario,'seed':seed,'policy':name,'variant':variant,'months':rows,
            'probes':x.probes if params is None else []}

KEYS=('growth','cpi','rate','debt','arrears','cap_gdp','bank_capital_pct','credit_loss','real_income','fin_confidence')
def report(rows):
    by={(r['scenario'],r['seed'],r['policy'],r['variant']):r for r in rows}
    keys={(s,seed,p,v) for s in SCENARIOS for seed in SEEDS for p in POLICIES for v in VARIANTS}
    assert len(rows)==len(by)==len(keys) and set(by)==keys
    out=[]
    for scope in ('all',*SCENARIOS):
        for v in ('candidate','low','high'):
            paired=[(by[s,i,p,'reference'],by[s,i,p,v]) for s in SCENARIOS if scope in ('all',s) for i in SEEDS for p in POLICIES]
            assert all(a['months'][-1]['severe']==b['months'][-1]['severe'] for a,b in paired)
            horizons={}
            for h in (1,3,6,12,24,49):
                horizons[str(h)]={k:statistics.mean(b['months'][h-1][k]-a['months'][h-1][k] for a,b in paired) for k in KEYS}
            flows={k:statistics.mean(sum(m[k] for m in b['months']) for _,b in paired)
                   for k in ('capex_paid','capital_commissioned','capital_depreciation','listing_existing_value','primary_proceeds_month')}
            out.append({'scope':scope,'variant':v,'pairs':len(paired),'horizons':horizons,'mean_cumulative_flows':flows})
    probes=[z for r in rows if r['variant']=='reference' for z in r['probes']]
    audit={}
    for k in ('spending_up','spending_down','vat_up'):
        tried=[q for q in probes if q['instrument']==k];yes=[q for q in tried if q['approved']]
        audit[k]={'n':len(tried),'approved':len(yes),'scheduled_tax':sum(z['tax_scheduled'] for z in yes),
                  'conditional_mean':{j:statistics.mean(z[j] for z in yes) if yes else None for j in ('growth_delta','inflation_delta','deficit_delta','arrears_delta','debt_delta','approved_impulse')}}
    return {'engine':VERSION,'campaigns':len(rows),'pairs':len(rows)-len(rows)//4,'monthly_closes':49*len(rows),
            'groups':out,'fiscal_probe':audit}

def main():
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='cmd',required=True)
    s=sub.add_parser('shard');s.add_argument('--index',type=int,required=True);s.add_argument('--output',type=Path,required=True)
    s=sub.add_parser('aggregate');s.add_argument('--input',type=Path,required=True);s.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();verify_engine()
    if a.cmd=='shard':
        scenario=SCENARIOS[a.index];rows=[]
        for seed in SEEDS:
            for name in POLICIES:
                for variant in VARIANTS:
                    row=run(seed,scenario,name,variant);rows.append(row)
                    print('GAME164C_PATH',scenario,seed,name,variant,json.dumps(row['months'][-1],ensure_ascii=False),flush=True)
        a.output.write_text(json.dumps(rows,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    else:
        files=sorted(a.input.rglob('structural-*.json'));assert len(files)==4
        result=report([r for f in files for r in json.loads(f.read_text())])
        a.output.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
        print('GAME164C_META '+json.dumps({k:v for k,v in result.items() if k!='groups'},ensure_ascii=False))
        for g in result['groups']:
            print('GAME164C_GROUP '+json.dumps(g,ensure_ascii=False))
if __name__=='__main__':main()
