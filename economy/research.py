"""Offline research reports; no database, networking or web server."""
import argparse,json,math,statistics
from .core import start,advance,npc,CB,Fin
from .macro_history import report as historical_report
from .macro_lab import lab_start,advance_lab,strategy,SCENARIOS,STRATEGIES,LAB_VERSION

def accounting(s,n,l):
    checks=(l['deficit']+s.arrears-(l['fund_draw']+l['net_issuance']+l['cash_used']+l['arrears']-l['surplus_to_cash']),
            n.debt-s.debt-l['net_issuance'],s.fund-n.fund-l['fund_draw'],
            n.bank_capital-math.fsum(b.equity for b in n.banks))
    if any(not math.isfinite(x) or abs(x)>1e-7 for x in checks): raise AssertionError(('accounting',checks))
    if any(not math.isfinite(x) or x<0 for x in (n.bank_capital,n.bank_rwa,n.cash,n.fund,n.debt,n.usd,n.bank_liquidity)): raise AssertionError('bounds')
    if not 1<=n.rate<=35 or not -5<=n.inflation<=60 or not -15<=n.gdp_growth<=12: raise AssertionError('macro bounds')

def campaign(seed,scenario,name,legacy=False,variant=None):
    initial,step,policy=(lab_start,advance_lab,strategy) if variant is None else (variant.lab_start,variant.advance_lab,variant.strategy)
    s=start(seed) if legacy else initial(seed,scenario)
    opening_debt=math.fsum(f.debt for f in s.firms); defaulted_principal=0.; funded_recap=0.; last_crisis_turn=0; high_cpi_months=0
    defaults=0; crises=0; approved=0; rejected=0; proposals=0; rate_sum=0; accepted_impulse=0.; inflation_abs=0.; growth_sum=0.; accepted_spending=0.; first_departure=None; cb_departure=None; fin_departure=None
    for _ in range(49):
        cb,fin=(npc(s,'cb'),npc(s,'fin')) if legacy else policy(s,name)
        if s.institutions.cb_departed:cb=npc(s,'cb')
        if s.institutions.fin_departed:fin=npc(s,'fin')
        n,l=advance(s,cb,fin) if legacy else step(s,cb,fin,scenario)
        accounting(s,n,l)
        defaults+=sum(e['type']=='default' for e in l['events']); crises+=int(n.systemic_crisis)
        defaulted_principal+=sum(e['loss']/.55 for e in l['events'] if e['type']=='default')
        funded_recap+=l['fiscal']['recap_actual']
        if n.systemic_crisis:last_crisis_turn=n.turn
        high_cpi_months+=int(n.inflation>8)
        if cb.rate!=s.rate:
            proposals+=1; approved+=int(l['politics']['board']['approved'])
        if l['politics']['fiscal_bill']['required']:
            rejected+=int(not l['politics']['fiscal_bill']['approved'])
        if l['politics']['fiscal_bill']['approved']:accepted_spending+=fin.spending_adjustment
        accepted_impulse+=l.get('research_macro',{}).get('fiscal_impulse_pct_gdp_annualized',0.)
        rate_sum+=n.rate; inflation_abs+=abs(n.inflation-4); growth_sum+=n.gdp_growth
        if n.institutions.cb_departed and cb_departure is None:cb_departure=n.turn
        if n.institutions.fin_departed and fin_departure is None:fin_departure=n.turn
        if first_departure is None and (cb_departure or fin_departure):first_departure=n.turn
        s=n
    return {'inflation':s.inflation,'growth':s.gdp_growth,'mean_growth':growth_sum/49,
            'mean_abs_inflation_gap':inflation_abs/49,'mean_rate':rate_sum/49,'rate':s.rate,'debt':s.debt,'fund':s.fund,
            'arrears':s.arrears,'usd':s.usd,'default_events':defaults,'crisis_months':crises,
            'cb_survived':int(cb_departure is None),'fin_survived':int(fin_departure is None),
            'both_survived':int(first_departure is None),'first_departure_turn':first_departure or 49,
            'rate_proposals':proposals,'approved_rate_changes':approved,'rejected_fiscal_bills':rejected,
            'accepted_discretionary_spending_trn':accepted_spending,
            'mean_fiscal_impulse_pct_gdp':accepted_impulse/49,'credit_loss':s.cumulative_credit_loss,'bond_loss':s.cumulative_bond_loss,
            'defaulted_principal_pct_opening':100*defaulted_principal/opening_debt,
            'funded_recap_trn':funded_recap,'last_crisis_turn':last_crisis_turn,
            'crisis_free_end':int(not s.systemic_crisis),'high_cpi_months':high_cpi_months,
            'cb_confidence_end':s.political_cb,'fin_confidence_end':s.political_fin}

def aggregate(rows):
    return {k:round(statistics.mean(r[k] for r in rows),4) for k in rows[0]}

def run(seeds=20):
    if not 2<=seeds<=100:raise ValueError('2–100 deterministic seeds')
    results=[]
    ids=range(1000,1000+seeds)
    legacy=[campaign(i,'baseline','legacy_npc',True) for i in ids]
    results.append({'scenario':'baseline','strategy':'legacy_0.5.0','means':aggregate(legacy)})
    for scenario in SCENARIOS:
        for name in STRATEGIES:
            rows=[campaign(i,scenario,name) for i in ids]
            results.append({'scenario':scenario,'strategy':name,'means':aggregate(rows),
                            'ranges':{k:[round(min(r[k] for r in rows),3),round(max(r[k] for r in rows),3)] for k in ('inflation','growth','debt','default_events','first_departure_turn')}})
    return {'origin':'SIMULATED_RESEARCH','engine':LAB_VERSION,'seed_range':[1000,999+seeds],
            'campaigns':len(results)*seeds,'turns':len(results)*seeds*49,'history':historical_report(),'results':results}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--seeds',type=int,default=20);a=p.parse_args()
    print(json.dumps(run(a.seeds),ensure_ascii=False,allow_nan=False))
