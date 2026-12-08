"""GAME-02B stylized market clearing, collateral and trading paths.
Money in RUB trillions; yields in annual percent. No live market data.
"""
from datetime import date,timedelta
from math import exp,log,fsum
from .calibration import calibration

SECTORS=('oil_gas','metals','developers','transport','retail','banks')
WEIGHTS=(.30,.15,.10,.10,.15,.20)
GRADES=('AAA','AA','A','BBB','BB','B')
MULTIPLIERS=(.35,.55,.80,1.15,1.65,2.4)

def bound(x,a,b): return min(b,max(a,x))

def auction(required,long_share,stress,y2,y10,liquidity,rng):
    """Two uniform-yield books, accepted low required yields first.
    Offer is gross par-equivalent funding; no actual security identifiers.
    """
    books=[]
    for tenor,share,ref in ((2,1-long_share,y2),(10,long_share,y10)):
        offer=required*share
        bids=[]
        for name,base,markup in (('banks',.36,.1),('funds',.32,.25),('households',.16,.5),('other',.20,.7)):
            demand=base*(1-.65*stress)*(.6+.4*min(liquidity/2,1))* (1.15 if tenor==2 else .85)*rng.uniform(.8,1.2)
            quote=max(.01,ref+markup+.8*stress+rng.gauss(0,.15))
            bids.append((quote,name,demand))
        remaining=offer; accepted=0.; cut=None; allocations=[]
        for quote,name,qty in sorted(bids):
            allocation=min(qty,remaining) if quote<=ref+1.25 else 0.
            remaining=max(0.,remaining-allocation); accepted+=allocation
            if allocation>0: cut=quote
            allocations.append({'buyer':name,'bid_yield':quote,'demand':qty,'accepted':allocation})
        books.append({'tenor':tenor,'offer':offer,'demand':fsum(b[2] for b in bids),'accepted':accepted,'cutoff_yield':cut,'bids':allocations})
    return {'books':books,'accepted':fsum(b['accepted'] for b in books),'offered':required}

def repo(old,old_rate,liquid,requested,rate,stress,collateral):
    """One-month facility, collateral haircut, unpaid principal/interest rolled as arrears.
    New advances forbidden while repayment is overdue. Collateral not sold here.
    """
    interest=old*old_rate/1200
    due=old+interest; repaid=min(liquid,due); left=due-repaid
    haircut=.08+.22*stress
    limit=collateral*(1-haircut)
    new=min(requested,max(0,limit-left)) if left<1e-10 else 0.
    outstanding=left+new
    return {'opening':old,'interest':interest,'repaid':repaid,'arrears':left,'new':new,
            'outstanding':outstanding,'haircut':haircut,'collateral':collateral,'limit':limit,
            'margin_shortfall':max(0,outstanding-limit),'liquidity':liquid-repaid+new,'rate':rate}

def ruonia_target(rate,liquidity):
    return bound(rate+bound(calibration()['mean_spread_pp']+.18*(2-liquidity),-.9,.9),0,40)

def trading_days(turn):
    # First period starts after the 8 December close; weekends only, no holiday calendar.
    month=12+turn
    year=2026+(month-1)//12; month=(month-1)%12+1
    d=date(year,month,9 if turn==0 else 1); out=[]
    while d.month==month:
        if d.weekday()<5: out.append(d.isoformat())
        d+=timedelta(days=1)
    return out

def bridge(a,b,n,sigma,rng):
    # conditioned path: noisy intra-month observations, exactly the closing target.
    shocks=[rng.gauss(0,sigma) for _ in range(n)]
    total=fsum(shocks); accum=0.; out=[]
    for i,x in enumerate(shocks,1):
        accum+=x
        out.append(a+(b-a)*i/n+accum-total*i/n)
    out[-1]=b
    return out

def grade_yields(y,spread):
    return {g:y+spread*m for g,m in zip(GRADES,MULTIPLIERS)}

def daily_market(s,n,ledger,rng_for):
    days=trading_days(s.turn); count=len(days)
    def path(name,a,b,sigma): return bridge(a,b,count,sigma,rng_for(s,'daily:'+name))
    ru=path('ruonia',s.ruonia,n.ruonia,calibration()['sigma_pp'])
    y2=path('2y',s.yield_2y,n.yield_2y,.08); y10=path('10y',s.yield_10y,n.yield_10y,.07)
    fx=path('fx',log(s.usd),log(n.usd),.008)
    # Aggregate equity index stays fixed-weight weighted sum of sector levels.
    dr=n.yield_10y-s.yield_10y; oil=log(n.oil/s.oil); risk=n.stress-s.stress
    firm_default={e.get('firm') for e in ledger['events'] if e['type']=='default'}
    names=('Нефтегазовый сектор','Металлургия','Девелоперы','Транспорт','Розница','')
    oil_beta=(.65,.20,0,.10,-.1,0); duration=(2,3,7,4,3,4)
    levels=[]; divs=[]; sector_paths=[]
    for i,k in enumerate(SECTORS):
        shock=rng_for(s,'sector:'+k).gauss(0,.025)
        loss=.30 if names[i] in firm_default else 0
        if 'research_sector_losses' in ledger:
            loss=.30*ledger['research_sector_losses'].get(names[i],0.)
        if k=='banks': loss+=min(.5,ledger['bank_loss']/max(s.bank_capital,.01))
        # price index excluding dividends; dividends separate illustrative yield.
        change=.006*n.gdp_growth+oil_beta[i]*oil-duration[i]*dr/100-.18*risk-loss+shock
        if 'research_market_risk' in ledger:
            change+=ledger['research_market_risk'].get(k,0.)
        close=max(.001,s.sector_indices[i]*exp(bound(change,-2,2)))
        levels.append(close); divs.append(s.sector_indices[i]*(.005 if k in ('oil_gas','metals','banks') else .002)*max(0,1-loss*2))
        sector_paths.append(path(k,log(s.sector_indices[i]),log(close),.012))
    # Corporate total return proxy, including realized modeled bond losses once.
    exposure=fsum(f.debt*(1-f.bank_share) for f in s.firms if f.status not in ('default','bankrupt'))
    loss_ratio=min(.95,ledger['bond_loss']/max(exposure,.001))
    old3=s.yield_2y+(s.yield_10y-s.yield_2y)/8+s.credit_spread
    new3=n.yield_2y+(n.yield_10y-n.yield_2y)/8+n.credit_spread
    corp=s.corp_index*max(.01,(1-2.5*(new3-old3)/100+new3/1200)*(1-loss_ratio))
    corp_path=path('corporate',log(s.corp_index),log(corp),.003)
    gov_path=path('government',log(s.bond_index),log(n.bond_index),.002)
    rows=[]
    for i,day in enumerate(days):
        equities={k:exp(sector_paths[j][i]) for j,k in enumerate(SECTORS)}
        rows.append({'date':day,'origin':'SIMULATED','ruonia':bound(ru[i],0,40),'yield_2y':bound(y2[i],.5,50),'yield_10y':bound(y10[i],.5,50),'usd':exp(fx[i]),'equities':equities,'stock_index':fsum(w*equities[k] for w,k in zip(WEIGHTS,SECTORS)),'corporate_index':exp(corp_path[i]),'government_index':exp(gov_path[i])})
    return tuple(levels),corp,{'origin':'SIMULATED','days':rows,'dividends_index_points':dict(zip(SECTORS,divs)),'grade_yields_pct':grade_yields(new3-n.credit_spread,n.credit_spread),'corporate_loss_ratio':loss_ratio}
