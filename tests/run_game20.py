"""Four full natural campaigns: two human offices x two fixed CI seeds.
No forced crisis, no target selection, no result-based seed replacement.
The human makes neutral decisions; counterpart uses role-scoped observations.
Economic transitions directly exercised, separate storage/browser tests verify API.
"""
import json,math
from economy.saves18 import Campaign,empty,parse_move,verify_engine
from economy.npc20 import office_move
from economy.research import accounting
from economy.calendar_lab import END
from economy.storage18 import NPC_ID

def run(role,seed):
    other='fin' if role=='cb' else 'cb'
    x=Campaign(seed,'baseline',{role:'human',other:NPC_ID})
    old=x.session.state;turns=0;decisions=0;events={};positive=negative=0
    while not x.session.finished():
        active=x._active()
        move=office_move(x,other)
        if move!=empty(other):decisions+=1
        moves={role:empty(role),other:move}
        cb,oc=parse_move('cb',moves['cb']);fin,of=parse_move('fin',moves['fin'])
        n=len(x.session.closed_months)
        x.session.step(cb,fin,orders=oc+of)
        turns+=1
        if len(x.session.closed_months)>n:
            state,log=x.session.closed_months[-1];accounting(old,state,log);old=state
            for event in log['events']:
                k=event['type'];events[k]=events.get(k,0)+1
        x.session.settlement.check(x.session.capitalization.quantities)
        assert abs(x.session.fx_book.cb_fx+x.session.fx_book.fin_fx+x.session.fx_book.bank_fx-58)<1e-8
        assert turns<1500
    assert x.session.day==END and len(x.session.closed_months)==49 and decisions>0
    st=x.session.state
    return {'human_role':role,'seed':seed,'turns':turns,'months':49,'agent_decisions':decisions,
            'events':events,'cpi':st.inflation,'growth':st.gdp_growth,'cb_departed':st.institutions.cb_departed,'fin_departed':st.institutions.fin_departed}
def main():
    verify_engine();results=[]
    for role in ('cb','fin'):
        for seed in (170100,170101):
            row=run(role,seed);results.append(row)
            print('GAME20_PATH '+json.dumps(row,ensure_ascii=False,allow_nan=False),flush=True)
    assert sum(r['months'] for r in results)==196
    print('GAME20_CAMPAIGNS PASS: 4 paths, 196 monthly closes, no forced crisis or outcome fitting',flush=True)
if __name__=='__main__':main()
