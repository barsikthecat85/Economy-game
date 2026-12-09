"""Small independent matched campaign smoke; no tuning or attainment threshold."""
import json
from economy.structural_session16 import StructuralSession
from economy.supply_session16 import SupplySession
from economy.research16_4 import observations,policy
from economy.headquarters15 import released_reports,known_targets
from economy.research import accounting
from economy.saves16 import verify_engine
from economy.macro_lab import SCENARIOS

def run(cls,seed,scenario):
    x=cls.create(seed,scenario);v=x.view();memory={};old=x.state;rows=[]
    while not x.finished():
        active={r:not getattr(x.state.institutions,r+'_departed') for r in ('cb','fin')}
        obs=observations(v,released_reports(x,v),known_targets(x,v,'fin'),active)
        a,b,orders=policy('status_quo',obs,memory)
        before=len(x.closed_months);v=x.step(a,b,orders=orders)
        if len(x.closed_months)>before:
            n,l=x.closed_months[-1];accounting(old,n,l);old=n
            row={'turn':n.turn,'oil':n.oil,'growth':n.gdp_growth,'inflation':n.inflation,
                 'usd':n.usd,'debt':n.debt,'arrears':n.arrears,'credit_loss':n.cumulative_credit_loss,
                 'bank_capital_pct':100*n.bank_capital/n.bank_rwa}
            if 'supply' in l:row.update(l['supply'])
            rows.append(row)
        x.settlement.check(x.capitalization.quantities)
    assert len(rows)==49
    assert abs(x.fx_book.cb_fx+x.fx_book.fin_fx+x.fx_book.bank_fx-58)<1e-8
    return rows,x.escalation.start is not None,getattr(getattr(x,'supply',None),'count',0)

def main():
    verify_engine();out=[]
    for i,scenario in enumerate(SCENARIOS):
        seed=166100+i
        a,war,_=run(StructuralSession,seed,scenario)
        b,war2,n=run(SupplySession,seed,scenario)
        assert war==war2
        keys=('oil','growth','inflation','usd','debt','arrears','credit_loss','bank_capital_pct')
        diffs=[{k:v[k]-u[k] for k in keys} for u,v in zip(a,b)]
        row={'seed':seed,'scenario':scenario,'events':n,'months':49,
             'peak_shortage_pct':max(x['fuel_shortage_pct'] for x in b),
             'peak_global_oil_pressure':max(x['global_oil_pressure'] for x in b),
             'peak_digital_gap_pct':max(x['digital_gap_pct'] for x in b),
             'peak_power_gap_pct':max(x['power_gap_pct'] for x in b),
             'peak_logistics_gap_pct':max(x['logistics_gap_pct'] for x in b),
             'max_inflation_delta':max(x['inflation'] for x in diffs),
             'min_growth_delta':min(x['growth'] for x in diffs),
             'terminal_delta':diffs[-1],'reference':a,'supply':b}
        out.append(row)
        print('GAME164D_PAIR '+json.dumps({k:v for k,v in row.items() if k not in ('reference','supply')},allow_nan=False),flush=True)
    assert len(out)==4 and sum(x['events'] for x in out)>0
    with open('supply16-report.json','w',encoding='utf-8') as f:json.dump(out,f,allow_nan=False)
    print('GAME164D COMPLETE 4 pairs 8 paths 392 months',flush=True)
if __name__=='__main__':main()
