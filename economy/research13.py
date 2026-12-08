"""Offline verification of actual settlement and autonomous actor variant."""
import argparse,json,math
from economy.game13 import AgentSession,VERSION
from economy.calendar_lab import CBAction,FinAction,START
from economy.authority12 import Order
from economy.corporate_lab import strategy
from economy.macro_lab import SCENARIOS
from economy.research import accounting

def run_campaign(seed,scenario):
    x=AgentSession.create(seed,scenario)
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
            if not x.state.institutions.fin_departed:
                if week%4==0:orders.append(Order('fin','auction2' if week%8==0 else 'auction10',.05))
                elif x.settlement.escrow>.005:orders.append(Order('fin','budget_payment',.03))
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
                elif k=='fx_trade':cash+=tx['rub_trn']
                elif k=='private_bank_capital':cash+=tx['amount']
            assert abs(cash-z['facility_cash_close'])<1e-8
            f=l['settlement'];assert abs(f['daily_auction_gross']+f['residual_auction_gross']-l['fiscal']['gross_issuance'])<1e-8
            assert l['repo']['new']==0 and n.repo_outstanding==0
        x.settlement.check(x.capitalization.quantities)
    assert len(x.closed_months)==49
    assert abs(x.fx_book.cb_fx+x.fx_book.fin_fx+x.fx_book.bank_fx-58)<1e-8
    return {'scenario':scenario,'seed':seed,'months':49,'decisions':x.steps,'actor_messages':len(x.agents.journal),
        'ofz_issued':x.settlement.total_ofz,'budget_payments':x.settlement.total_budget_payments,
        'coupons_received':x.settlement.total_coupon,'principal_redeemed':x.settlement.total_redemption,
        'secondary_turnover':x.settlement.turnover,'delisted':x.settlement.delisted,
        'private_recap':x.settlement.total_bank_capital,'investor_cash':x.investor_cash,
        'severe_conflict_occurred':x.escalation.start is not None,'cap_gdp_pct':x.view()['capitalization']['capitalization_gdp_pct']}
def run(seeds=1):
    if not 1<=seeds<=10:raise ValueError('1–10 seeds')
    rows=[run_campaign(seed,s) for s in SCENARIOS for seed in range(1000,1000+seeds)]
    return {'version':VERSION,'campaigns':len(rows),'monthly_transitions':49*len(rows),'rows':rows}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seeds',type=int,default=1)
    print(json.dumps(run(p.parse_args().seeds),ensure_ascii=False,allow_nan=False))
