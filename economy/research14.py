"""Offline GAME-14 adviser evaluation, four full scenario paths."""
import argparse,json
from .game14 import AdvisorSession,VERSION
from .calendar_lab import CBAction,FinAction,START
from .authority12 import Order
from .corporate_lab import strategy
from .macro_lab import SCENARIOS
from .research import accounting

def run_campaign(seed,scenario):
    x=AdvisorSession.create(seed,scenario)
    old=x.state;last_week=-1
    while not x.finished():
        cb,fin=strategy(x.state,'balanced')
        a=CBAction(cb.rate if x.meeting() else None) if not x.state.institutions.cb_departed else CBAction()
        b=FinAction(fin) if not x.state.institutions.fin_departed else FinAction()
        week=(x.day-START).days//7;orders=[]
        if week!=last_week:
            last_week=week
            if not x.state.institutions.cb_departed:
                if x.facilities.cash<1 and x.facilities.repo_principal<1.5:orders.append(Order('cb','repo7',.25))
                if week%8==0:orders.append(Order('cb','cb_fx',-.10 if x.state.inflation>6 else .10))
                if week%16==0:orders.append(Order('cb','forecast_cb',0,'monetary'))
            if not x.state.institutions.fin_departed:
                if week%4==0:orders.append(Order('fin','auction2' if week%8==0 else 'auction10',.05))
                elif x.settlement.escrow>.005:orders.append(Order('fin','budget_payment',.03))
                if week%16==0:orders.append(Order('fin','forecast_fin',0,'fiscal'))
        before=len(x.closed_months)
        x.step(a,b,orders=tuple(orders))
        if len(x.closed_months)>before:
            n,l=x.closed_months[-1];accounting(old,n,l);old=n
            assert l['version']==VERSION
        x.settlement.check(x.capitalization.quantities)
    assert len(x.closed_months)==49
    assert len(x.policy_evaluations)+len(x.policy_pending)==49
    assert len({r['forecast_id'] for r in x.desk.evaluations})==len(x.desk.evaluations)
    assert abs(x.fx_book.cb_fx+x.fx_book.fin_fx+x.fx_book.bank_fx-58)<1e-8
    return {'scenario':scenario,'seed':seed,'months':49,'decisions':x.steps,'forecasts':len(x.desk.forecasts),
            'scored':len(x.desk.evaluations),'policy_evaluated':len(x.policy_evaluations),
            'policy_pending':len(x.policy_pending),'quality':x.desk.quality()}
def run(seeds=1):
    if not 1<=seeds<=10:raise ValueError('1–10 seeds')
    rows=[run_campaign(seed,s) for s in SCENARIOS for seed in range(1000,1000+seeds)]
    return {'version':VERSION,'campaigns':len(rows),'monthly_transitions':49*len(rows),
            'forecasts':sum(r['forecasts'] for r in rows),'scored':sum(r['scored'] for r in rows),
            'policy_evaluated':sum(r['policy_evaluated'] for r in rows),'rows':rows}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seeds',type=int,default=1)
    print(json.dumps(run(p.parse_args().seeds),ensure_ascii=False,allow_nan=False))
