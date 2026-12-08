"""Synthetic credit and bank network. Amounts RUB trn, rates annual percent.
No issuer ratings or real-world forecasts. Pure functions; no mutable global state.
"""
from dataclasses import dataclass, replace, asdict
from math import fsum

GRADES=('AAA','AA','A','BBB','BB','B','CCC','D')
GRADE_SPREAD=(.35,.55,.8,1.15,1.65,2.4,3.5,5)
SECTOR_LINKS={
 'Нефтегазовый сектор':('Транспорт','Металлургия'),
 'Металлургия':('Девелоперы','Транспорт'),
 'Девелоперы':('Металлургия','ВДО / малые компании'),
 'Транспорт':('Нефтегазовый сектор','Розница'),
 'Розница':('Транспорт','ВДО / малые компании'),
 'ВДО / малые компании':('Розница','Девелоперы'),
}
def bound(x,a,b): return min(b,max(a,x))

def initial_schedule(debt, months=36):
    # Equal-sized monthly maturities plus a concentrated balloon in month 12.
    if debt<=0: return (0.,)*months
    amounts=[debt*.75/months]*months
    amounts[11]+=debt*.25
    return tuple(amounts)

def schedule(f):
    principal=max(0,f.debt-f.missed_principal)
    if not f.maturities: return initial_schedule(principal)
    if abs(fsum(f.maturities)-principal)>1e-8: raise ValueError('inconsistent debt schedule')
    return f.maturities

def supplier_pressure(f,firms):
    statuses={x.name:x.status for x in firms}
    return min(.4,fsum(.18 if statuses.get(k) in ('default','bankrupt') else .08 if statuses.get(k)=='technical' else 0 for k in SECTOR_LINKS.get(f.name,())))

def implied_grade(debt,cash,ebitda,interest,status):
    if status in ('default','bankrupt'): return 'D'
    if status=='technical': return 'CCC'
    leverage=max(0,debt-cash)/max(ebitda,.001)
    cover=ebitda/12/max(interest,.000001)
    risk=max(leverage/1.1, 5/max(.1,cover)-1)
    return GRADES[min(6,max(0,int(risk)))]

def grade_move(old,target,status):
    if target=='D' or status=='technical': return target
    a,b=GRADES.index(old),GRADES.index(target)
    return GRADES[max(0,min(6,a+max(-1,min(2,b-a))))]

def firm_balance(f):
    # Fixed/other nonfinancial assets are stylized; equity is accounting residual.
    assets=f.cash+f.fixed_assets
    liabilities=f.debt+max(0,f.missed-f.missed_principal)
    return {'origin':'SIMULATED','assets':assets,'cash':f.cash,'fixed_assets':f.fixed_assets,'debt':f.debt,
            'interest_arrears':max(0,f.missed-f.missed_principal),'equity':assets-liabilities,
            'ebitda_annual':f.ebitda,'rating':f.rating,'status':f.status,'maturity_next_12m':fsum(schedule(f)[:12])+f.missed_principal,
            'bank_debt':f.debt*f.bank_share,'bond_debt':f.debt*(1-f.bank_share)}

@dataclass(frozen=True)
class Bank:
    name:str
    equity:float
    rwa:float
    status:str='active'
    distressed_months:int=0
    uncovered_loss:float=0

PROFILES=(('universal',.50,.50,1.),('corporate',.30,.30,1.4),('regional',.20,.20,1.8))
def initial_banks(capital,rwa):
    return tuple(Bank(name,capital*w,rwa*rw) for name,w,rw,_ in PROFILES)

def credit_supply(banks):
    if not banks: return 1.
    total=fsum(b.rwa for b in banks)
    return bound(fsum(b.rwa*(0 if b.status=='failed' else .2 if b.status=='resolution' else .6 if b.status=='watch' else 1) for b in banks)/max(total,1e-9),.05,1)

def bank_transition(banks,capital,rwa,new_rwa,operating_profit,default_losses):
    """Corporate losses allocated once using stylized concentration weights.
    Interbank loss waterfall on newly failed banks only. Uncovered losses explicit.
    No insurance payout, transfer of deposits or resolution asset disposal yet.
    """
    bs=banks or initial_banks(capital,rwa); size=fsum(b.rwa for b in bs)
    weights=[b.rwa/max(size,1e-9) for b in bs]
    direct=[0.]*len(bs); inter=[0.]*len(bs)
    for sector,loss in default_losses:
        risks=[(1.7 if (sector=='Девелоперы' and b.name=='corporate') or (sector=='ВДО / малые компании' and b.name=='regional') else 1.)*w for b,w in zip(bs,weights)]
        total=fsum(risks)
        for i,v in enumerate(risks): direct[i]+=loss*v/max(total,1e-9)
    eq=[b.equity+(0 if b.status=='failed' else operating_profit*w)-loss for b,w,loss in zip(bs,weights,direct)]
    rwas=[max(1e-6,new_rwa*w) for w in weights]
    failed={i for i,b in enumerate(bs) if b.status=='failed'}
    newly=set()
    # Existing resolution receives two further turns before failure; immediate insolvency possible.
    while True:
        candidates={i for i,b in enumerate(bs) if i not in failed and i not in newly and (eq[i]<0 or (b.distressed_months>=2 and eq[i]/rwas[i]<.025))}
        if not candidates: break
        for j in sorted(candidates):
            newly.add(j)
            for i,b in enumerate(bs):
                if i!=j and i not in failed:
                    # Synthetic unsecured claims; haircut 60%, no repeated recognition.
                    loss=.006*rwas[j]*weights[i]/max(1-weights[j],1e-9)
                    inter[i]+=loss; eq[i]-=loss
    out=[]; events=[]
    for i,b in enumerate(bs):
        ratio=eq[i]/rwas[i]
        status='failed' if i in failed|newly else 'resolution' if ratio<.05 else 'watch' if ratio<.09 else 'active'
        if status!=b.status: events.append({'type':'bank_'+status,'bank':b.name,'fictional':True})
        out.append(replace(b,equity=max(0,eq[i]),rwa=rwas[i],status=status,distressed_months=0 if status=='active' else b.distressed_months+1,uncovered_loss=b.uncovered_loss+max(0,-eq[i])))
    return tuple(out),{'corporate_losses':dict(zip((b.name for b in bs),direct)),'interbank_losses':dict(zip((b.name for b in bs),inter)),'interbank_loss':fsum(inter),'events':events}

def recap_need(banks):
    return fsum(max(0,.09*b.rwa-b.equity) for b in banks if b.status in ('watch','resolution'))

def recapitalize(banks,amount):
    out=[]; events=[]; left=amount
    for b in sorted(banks,key=lambda x:(x.equity/x.rwa,x.name)):
        inject=min(left,max(0,.09*b.rwa-b.equity)) if b.status in ('watch','resolution') else 0
        left-=inject; equity=b.equity+inject
        status=('active' if equity/b.rwa>=.09-1e-12 else 'watch' if equity/b.rwa>=.05 else 'resolution') if inject else b.status
        if inject: events.append({'type':'bank_recapitalization','bank':b.name,'amount':inject,'fictional':True})
        out.append(replace(b,equity=equity,status=status,distressed_months=0 if status=='active' else b.distressed_months))
    by_name={b.name:b for b in out}
    return tuple(by_name[b.name] for b in banks),events,amount-left

def bank_balances(banks,liquidity,repo_balance):
    total=fsum(b.rwa for b in banks); rows=[]
    for b in banks:
        w=b.rwa/max(total,1e-9); cash=liquidity*w
        # Constructed balance sheet view, not full double-entry sector accounts.
        loans=.85*b.rwa; securities=.15*b.rwa
        other=max(.1*b.rwa,b.equity+repo_balance*w-loans-securities-cash)
        assets=cash+loans+securities+other
        deposits=assets-b.equity-repo_balance*w
        rows.append({**asdict(b),'origin':'SIMULATED','capital_ratio_pct':100*b.equity/b.rwa,'cash':cash,'loans_proxy':loans,'securities_proxy':securities,'other_assets':other,'assets':assets,'deposits_and_other_funding':deposits,'repo_liability':repo_balance*w})
    return rows
