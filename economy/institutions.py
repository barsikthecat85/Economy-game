"""Fictional offices, not assessments or predictions of real people."""
from dataclasses import dataclass, asdict

def clip(x,a,b): return min(b,max(a,x))

@dataclass(frozen=True)
class Institutions:
    household_pressure:float=.35
    business_pressure:float=.35
    regional_pressure:float=.30
    security_spending_pressure:float=.40
    cb_warning_months:int=0
    fin_warning_months:int=0
    cb_departed:bool=False
    fin_departed:bool=False
    cb_resignation_pending:bool=False

def board_vote(s,proposal,rng):
    # Full assumed attendance; chair plus 14 fictional directors.
    reference=clip(9+.52*(s.expectations-4)+.24*(s.inflation-4)-.40*max(0,-s.gdp_growth),1,35)
    reference=clip(reference,s.rate-2,s.rate+2)
    voters=[]
    for i in range(14):
        preferred=clip(reference+rng.gauss(0,1.5),1,35)
        improvement=abs(s.rate-preferred)-abs(proposal-preferred)
        p=clip(.67+.16*improvement+.003*(s.political_cb-50)-.055*max(0,abs(proposal-s.rate)-1),.05,.97)
        voters.append(rng.random()<p if proposal!=s.rate else True)
    votes=1+sum(voters); approved=votes>=8
    return (proposal if approved else s.rate),{'origin':'SIMULATED','proposal':proposal,'reference_model_rate':reference,'present':15,'for':votes,'against':15-votes,'approved':approved}

def fiscal_approval(s,fin,rng):
    i=s.institutions
    tax_raise=max(0,fin.vat_delta+fin.tax_adjustment)+max(0,fin.cit_delta)+max(0,fin.pit_delta)
    net_spend=fin.spending_adjustment+fin.social_delta+fin.region_transfer+fin.defense_delta+fin.recap_budget
    size=abs(net_spend)+.05*tax_raise+.10*abs(fin.extraction_delta)+abs(fin.pension_delta)
    legislation=any((fin.spending_adjustment,fin.social_delta,fin.region_transfer,fin.defense_delta,fin.recap_budget,fin.fund_draw,fin.vat_delta,fin.tax_adjustment,fin.cit_delta,fin.pit_delta,fin.extraction_delta,fin.pension_delta))
    if not legislation: return True,{'origin':'SIMULATED','required':False,'stages':[],'approved':True}
    base=clip(.72+.003*(s.political_fin-50)-.22*size-.08*i.household_pressure*tax_raise-.10*i.business_pressure*max(0,fin.cit_delta)-.12*i.regional_pressure*max(0,-fin.region_transfer)-.15*i.security_spending_pressure*max(0,-fin.defense_delta),.08,.97)
    stages=[]
    for name,p in (('government',base),('duma',clip(base+.09,.08,.98)),('federation_council',clip(base+.12-.14*i.regional_pressure,.08,.98)),('president_signature',clip(base+.13,.08,.98))):
        passed=rng.random()<p
        stages.append({'stage':name,'passed':passed})
        if not passed: break
    approved=len(stages)==4 and all(x['passed'] for x in stages)
    return approved,{'origin':'SIMULATED','required':True,'stages':stages,'approved':approved}

def political_update(s,n,fiscal,board,bill,rng):
    i=s.institutions; events=[]
    household=clip(.82*i.household_pressure+.18*clip((n.inflation-4)/12+max(0,n.unemployment-3)/10+min(.3,n.sfr_arrears),0,1),0,1)
    business=clip(.82*i.business_pressure+.18*clip((n.rate-8)/25+max(0,-n.gdp_growth)/12+min(.3,fiscal['recap_actual']),0,1),0,1)
    regional=clip(.82*i.regional_pressure+.18*clip(sum(x.arrears for x in n.regions)/2,0,1),0,1)
    security=clip(.85*i.security_spending_pressure+.15*n.war,0,1)
    cb_cap=clip(s.political_cb+.35*(s.inflation-n.inflation)-.40*household-.6*business-1.6*n.systemic_crisis+(.2 if board['approved'] else -.35),0,100)
    fin_cap=clip(s.political_fin+.25*n.gdp_growth-.8*household-.45*regional-.35*security-2*min(3,n.arrears)-(.25 if not bill['approved'] else 0),0,100)
    cb_warn=i.cb_warning_months+1 if cb_cap<30 else 0
    fin_warn=i.fin_warning_months+1 if fin_cap<30 else 0
    if cb_warn==1: events.append({'type':'institutional_review','role':'cb','fictional':True})
    if fin_warn==1: events.append({'type':'institutional_review','role':'fin','fictional':True})
    cb_departed=i.cb_departed; fin_departed=i.fin_departed; pending=i.cb_resignation_pending
    # Poor economic outcomes alone are not statutory grounds to dismiss a CBR chair.
    if not cb_departed:
        if not pending and cb_warn>=3 and rng.random()<.22:
            pending=True; events.append({'type':'cb_voluntary_resignation_submitted','fictional':True})
        elif pending and rng.random()<.75:
            cb_departed=True; pending=False
            events.append({'type':'office_departure','role':'cb','procedure':'voluntary resignation; presidential submission; Duma resolution','fictional':True})
    if not fin_departed and fin_warn>=3 and rng.random()<.25:
        fin_departed=True
        events.append({'type':'office_departure','role':'fin','procedure':'presidential dismissal of minister','fictional':True})
    return Institutions(household,business,regional,security,cb_warn,fin_warn,cb_departed,fin_departed,pending),cb_cap,fin_cap,events

def political_report(i,cb_cap,fin_cap,board,bill):
    return {'origin':'SIMULATED','board':board,'fiscal_bill':bill,'institutional_state':asdict(i),'player_office_capital':{'cb':cb_cap,'fin':fin_cap}}
