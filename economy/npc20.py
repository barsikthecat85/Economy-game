"""Rule-based independent offices, using only role-scoped released information.

No session, seed, future events, hidden balances, player pending move, target
outcome or random look-ahead. Recorded decisions are replayed, never regenerated.
The engine still approves/rejects proposals and can remove an official.
"""
from .core import Fin,clamp
from .calendar_lab import CBAction,FinAction
from .saves18 import empty,move_for
from .authority12 import Order

VERSION='released-policy-v1'
DEFAULTS={'cpi_yoy':6.9,'quarter_growth_proxy':.8,'bank_capital_ratio':14.,'budget':.45}
def indicators(observation):
    """Select newest eligible vintage; do not treat future releases as available."""
    last={}
    for p in observation['publications']:
        if p['kind'] not in DEFAULTS or p['due']>observation['date']:continue
        k=p['kind']
        if k not in last or (p['period'],p['due'])>(last[k]['period'],last[k]['due']):last[k]=p
    return {k:float(last[k]['value']['deficit'] if k=='budget' else last[k]['value']) if k in last else v for k,v in DEFAULTS.items()}

def choose(role,observation):
    if role not in ('cb','fin'):raise ValueError('unknown office')
    if not observation['office_active']:return empty(role)
    z=indicators(observation)
    cpi,growth,capital,deficit=(z[k] for k in DEFAULTS)
    rate=observation['announced_rate'];yield10=observation['indicative_market']['yield_10y']
    # As in the prior published-data research policies, objectives are
    # intentionally different. CB prioritizes inflation and bank stability;
    # finance balances debt cost, fiscal sustainability and growth.
    if role=='cb':
        target=8+1.35*(cpi-4)+.25*(growth-2.2)-.35*max(0,11-capital)
        change=clamp(target-rate,-.75,.75)
        decision=CBAction(rate=clamp(rate+change,1,35)) if observation['meeting'] else CBAction()
        # At ordinary meetings, one communication action, subject to resource.
        orders=[]
        if observation['meeting'] and abs(change)>=.25 and observation['authority']['staff_remaining']>=1:
            if not any(o['kind']=='guidance' and o['status']=='PENDING' for o in observation['authority']['pending_orders']):
                orders=[Order('cb','guidance',.25 if change>0 else -.25)]
        return move_for('cb',decision,orders)
    spend=-.15 if deficit>.7 else .15 if growth<1.5 and cpi<7 and deficit<.45 else 0.
    taxes=.25 if deficit>.9 and growth>0 else 0.
    recap=.2 if capital<10 else 0.
    long=.35 if yield10>16 else .6
    return move_for('fin',FinAction(Fin(spending_adjustment=spend,tax_adjustment=taxes,
        recap_budget=recap,long_share=long,social_delta=.02 if growth<0 and deficit<.45 else 0.)))

def office_move(campaign,role):
    # Adapter is the only layer with access to Campaign. Choose receives a
    # detached, role-filtered observation before any human submission.
    v=campaign.public_view(campaign.players[role],role)
    return choose(role,v)
