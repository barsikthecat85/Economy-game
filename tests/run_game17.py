"""Independent matched full campaigns; no target or win criterion."""
import json
from economy.integrated17 import IntegratedSession
from economy.supply_session16 import SupplySession
from economy.research16_4 import observations,policy
from economy.headquarters15 import released_reports,known_targets
from economy.research import accounting
from economy.saves16 import verify_engine
from economy.macro_lab import SCENARIOS

def run(cls,seed,scenario,name):
    x=cls.create(seed,scenario);v=x.view();memory={};old=x.state;rows=[]
    while not x.finished():
        active={r:not getattr(x.state.institutions,r+'_departed') for r in ('cb','fin')}
        obs=observations(v,released_reports(x,v),known_targets(x,v,'fin'),active)
        a,b,orders=policy(name,obs,memory)
        memory.setdefault('issued',set()).update(o['target'] for o in v['authority']['pending_orders'] if o['role']=='fin' and o['kind'] in ('ipo','spo') and o.get('actual',0)>0)
        before=len(x.closed_months);v=x.step(a,b,orders=orders)
        if len(x.closed_months)>before:
            n,l=x.closed_months[-1];accounting(old,n,l);old=n
            row={'turn':n.turn,'growth':n.gdp_growth,'inflation':n.inflation,'rate':n.rate,'usd':n.usd,
                 'arrears':n.arrears,'debt':n.debt,'credit_loss':n.cumulative_credit_loss,
                 'bank_capital_pct':100*n.bank_capital/n.bank_rwa,'capitalization_trn':l['capitalization']['capitalization_trn'],
                 'cap_gdp_pct':l['capitalization']['capitalization_gdp_pct'],'capex':l['structural']['capex_paid'],
                 'severe':x.escalation.start is not None}
            if 'game17' in l:row.update(l['game17'])
            rows.append(row)
        x.settlement.check(x.capitalization.quantities)
    assert len(rows)==49
    assert abs(x.fx_book.cb_fx+x.fx_book.fin_fx+x.fx_book.bank_fx-58)<1e-8
    return rows

def main():
    verify_engine();out=[]
    for i,scenario in enumerate(SCENARIOS):
        for seed in range(170100+i*2,170102+i*2):
            for name in ('status_quo','coordinated'):
                a=run(SupplySession,seed,scenario,name);b=run(IntegratedSession,seed,scenario,name)
                assert a[-1]['severe']==b[-1]['severe']
                keys=('growth','inflation','rate','usd','arrears','debt','credit_loss','bank_capital_pct','capitalization_trn')
                horizons={str(h):{k:b[h-1][k]-a[h-1][k] for k in keys} for h in (1,3,6,12,24,49)}
                row={'seed':seed,'scenario':scenario,'policy':name,'horizons':horizons,
                     'new_savings':sum(z['new_savings'] for z in b),'repair_paid':sum(z['repair_paid'] for z in b),
                     'net_deposit_flow':sum(z['net_deposit_flow'] for z in b),
                     'digital_deferred':sum(z['digital_deferred'] for z in b),
                     'valuation_feedback':sum(z['valuation_feedback'] for z in b)/49,
                     'reference':a,'candidate':b}
                print('GAME17_PAIR '+json.dumps({k:v for k,v in row.items() if k not in ('reference','candidate')},allow_nan=False),flush=True);out.append(row)
    assert len(out)==16
    with open('game17-report.json','w',encoding='utf-8') as f:json.dump(out,f,allow_nan=False)
    print('GAME17 COMPLETE 16 pairs 32 paths 1568 months',flush=True)
if __name__=='__main__':main()
