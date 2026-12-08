"""Offline scenario verification for the expanded authority variant."""
import argparse,json,math
from .game12 import AuthoritySession,VERSION,SECTOR_MAP
from .authority12 import Order
from .calendar_lab import CBAction,FinAction,END,START
from .corporate_lab import strategy,sector
from .macro_lab import SCENARIOS
from .research import accounting

def run_campaign(seed,scenario):
    x=AuthoritySession.create(seed,scenario);old=x.state;issued=0.;last_week=-1
    while not x.finished():
        cb,fin=strategy(x.state,'balanced')
        a=CBAction(cb.rate if x.meeting() else None) if not x.state.institutions.cb_departed else CBAction()
        b=FinAction(fin) if not x.state.institutions.fin_departed else FinAction()
        orders=[]
        week=(x.day-START).days//7
        if week!=last_week:
            last_week=week
            if not x.state.institutions.cb_departed:
                if x.facilities.cash<1 and x.facilities.repo_principal<1.5:orders.append(Order('cb','repo7',.25))
                elif x.facilities.cash>2:orders.append(Order('cb','deposit1',.1))
                if week%4==0:orders.append(Order('cb','guidance',.3 if x.state.inflation>6 else -.2))
            if not x.state.institutions.fin_departed and week%13==0:
                fs=[f for f in x.state.firms if sector(f) in SECTOR_MAP and f.status=='active' and f.rating in ('AAA','AA','A','BBB','BB') and f.name not in x.listed]
                if fs:orders.append(Order('fin','ipo',.05,fs[0].name))
        before=len(x.closed_months)
        x.step(a,b,orders=tuple(orders))
        if len(x.closed_months)>before:
            n,l=x.closed_months[-1];accounting(old,n,l);old=n
            z=l['authority'];cash=z['facility_cash_open']+z['monthly_liquidity_residual']
            for tx in z['facility_transactions']:
                k=tx['kind']
                if k=='repo_advance':cash+=tx['principal']
                elif k=='repo_repay':cash-=tx['principal']+tx['interest']
                elif k=='deposit_place':cash-=tx['principal']
                elif k=='deposit_mature':cash+=tx['principal']+tx['interest']
            assert abs(cash-z['facility_cash_close'])<1e-8
            assert l['repo']['new']==0 and n.repo_outstanding==0
            issued+=z['issuer_cash_applied']
            assert math.isfinite(x.total_return_index) and x.total_return_index>0
    assert len(x.closed_months)==49
    assert abs(x.investor_cash+x.issued_proceeds-2)<1e-8
    assert abs(issued+sum(x.pending_issuer_cash.values())-x.issued_proceeds)<1e-8
    return {'scenario':scenario,'seed':seed,'decisions':x.steps,'months':49,'orders':len(x.orders),
            'repo_advances':sum(t['principal'] for t in x.facilities.log if t['kind']=='repo_advance'),
            'deposit_placements':sum(t['principal'] for t in x.facilities.log if t['kind']=='deposit_place'),
            'issued_proceeds':x.issued_proceeds,'listed_count':len(x.listed),'investor_cash':x.investor_cash,
            'total_return_index':x.total_return_index,'capitalization_gdp_pct':x.view()['capitalization']['capitalization_gdp_pct'],
            'inflation':x.state.inflation,'growth':x.state.gdp_growth,'cb_departed':x.state.institutions.cb_departed,'fin_departed':x.state.institutions.fin_departed}

def run(seeds=2):
    if not 1<=seeds<=10:raise ValueError('1–10 seeds')
    rows=[run_campaign(seed,s) for s in SCENARIOS for seed in range(1000,1000+seeds)]
    return {'version':VERSION,'origin':'SIMULATED_RESEARCH','campaigns':len(rows),'monthly_transitions':49*len(rows),
            'orders':sum(r['orders'] for r in rows),'rows':rows}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seeds',type=int,default=2)
    print(json.dumps(run(p.parse_args().seeds),ensure_ascii=False,allow_nan=False))
