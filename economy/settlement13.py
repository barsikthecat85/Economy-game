"""Finite synthetic investor and treasury settlement sleeve, RUB trn.
Pre-issued OFZ are included exactly once in the existing monthly funding ledger.
No connection to real accounts or national investment assets.
"""
from dataclasses import dataclass,field
from math import fsum,isfinite
from .core import clamp
from .fiscal import plan,initial_debt
from .market_engine import SECTORS
from .corporate_lab import sector
from .game12 import SECTOR_MAP

ACTORS=('retail','funds','banks','other')
CASH_WEIGHTS=(.30,.35,.25,.10)
BANK_EQUITY='sector:banks'
def sector_key(name):
    return 'banks' if name==BANK_EQUITY else SECTOR_MAP[name.split(' / borrower-',1)[0]]

@dataclass
class Account:
    cash:float
    equity:dict=field(default_factory=dict)
    @property
    def shares(self):return fsum(self.equity.values())

@dataclass
class Claim:
    owner:str
    principal:float
    coupon:float
    lot_index:int=-1
    book_index:int=-1
    interest_arrears:float=0.

@dataclass
class Settlement:
    accounts:dict=field(default_factory=lambda:{k:Account(2*w) for k,w in zip(ACTORS,CASH_WEIGHTS)})
    passive:dict=field(default_factory=dict)
    claims:list=field(default_factory=list)
    prebooks:list=field(default_factory=list)
    escrow:float=0.
    prepaid:float=0.
    gross:float=0.
    total_primary:float=0.
    total_ofz:float=0.
    total_budget_payments:float=0.
    total_bank_capital:float=0.
    total_coupon:float=0.
    total_redemption:float=0.
    turnover:float=0.
    delisted:int=0
    log:list=field(default_factory=list)
    pending_bank_capital:dict=field(default_factory=dict)

    @property
    def cash(self):return fsum(a.cash for a in self.accounts.values())
    def initialize(self,s,quantities,listed):
        for i,k in enumerate(SECTORS):
            names=sorted(f.name for f in s.firms if f.name in listed and SECTOR_MAP.get(sector(f))==k) if k!='banks' else [BANK_EQUITY]
            if not names:raise ValueError('missing opening listed sector')
            for name in names:
                total=quantities[i]/len(names)
                self.passive[name]=total*.98
                for a,w in zip(self.accounts.values(),(.65,.25,.02,.08)):a.equity[name]=total*.02*w
    def quantity(self,name):return self.passive.get(name,0.)+fsum(a.equity.get(name,0.) for a in self.accounts.values())
    def quantities(self):
        return tuple(fsum(q for a in self.accounts.values() for name,q in a.equity.items() if sector_key(name)==k)+fsum(q for name,q in self.passive.items() if sector_key(name)==k) for k in SECTORS)
    def primary(self,name,amount,price):
        opening=self.cash
        if not 0<=amount<=opening+1e-10 or price<=0:raise ValueError('primary funding')
        if amount<=0:return
        for a in self.accounts.values():
            part=amount*a.cash/opening
            a.cash-=part;a.equity[name]=a.equity.get(name,0.)+part/price
        self.total_primary+=amount
    def auction(self,s,d,tenor,offer,reference,risk,allocations,random):
        cap=plan(d.year).get('debt_ceiling',float('inf'))
        # Conservative headroom, without anticipating month-end redemptions.
        offer=min(offer,max(0.,cap-s.debt-self.gross),max(0.,.20-self.gross))
        bids=[]
        for k,a in self.accounts.items():
            desired=allocations.get(k,{}).get('ofz',.25)
            qty=min(a.cash*.18,a.cash*desired*.40)
            y=reference+.15+.45*s.stress+.25*(50-risk)/50+random.uniform(-.12,.12)
            bids.append((max(.5,y),k,qty))
        accepted=0.;cut=None;alloc=[];remaining=offer
        for y,k,qty in sorted(bids):
            take=min(remaining,qty) if y<=reference+1.25 else 0.
            remaining=max(0.,remaining-take);accepted+=take
            if take>0:cut=y
            alloc.append(dict(buyer=k,bid_yield=y,demand=qty,accepted=take))
        book=dict(tenor=tenor,offer=offer,demand=fsum(x[2] for x in bids),accepted=accepted,cutoff_yield=cut,bids=alloc)
        ix=len(self.prebooks)
        self.prebooks.append(book)
        for a in alloc:
            q=a['accepted']
            if q>0:
                self.accounts[a['buyer']].cash-=q
                self.claims.append(Claim(a['buyer'],q,cut,book_index=ix))
        self.escrow+=accepted;self.gross+=accepted;self.total_ofz+=accepted
        self.log.append(dict(date=d.isoformat(),kind='auction',**book))
        return book
    def pay(self,d,amount):
        actual=min(amount,self.escrow,max(0.,.15-self.prepaid))
        self.escrow-=actual;self.prepaid+=actual;self.total_budget_payments+=actual
        self.log.append(dict(date=d.isoformat(),kind='budget_payment',amount=actual))
        return actual
    def private_recap(self,d,b,amount,price):
        # Private investor capital at risk, no government funds or synthetic
        # equity injection into an already failed bank.
        if b.status=='failed' or b.equity/b.rwa>=.09:return 0.
        need=max(0,.09*b.rwa-b.equity-self.pending_bank_capital.get(b.name,0.))
        actual=min(amount,need,self.cash*.10)
        if actual<=1e-12:return 0.
        opening=self.cash
        for a in self.accounts.values():
            part=actual*a.cash/opening
            a.cash-=part
            a.equity[BANK_EQUITY]=a.equity.get(BANK_EQUITY,0.)+part/price
        self.pending_bank_capital[b.name]=self.pending_bank_capital.get(b.name,0.)+actual
        self.total_bank_capital+=actual
        self.log.append(dict(date=d.isoformat(),kind='private_bank_recap',bank=b.name,amount=actual))
        return actual
    def secondary(self,d,prices,desired,random):
        # Bilateral matched equity trades; no short selling, no borrowing or
        # extra shares. Bounded orders are determined by desired allocations.
        cash0=self.cash;qty0=self.quantities();traded=0.
        names=sorted({n for a in self.accounts.values() for n in a.equity if self.quantity(n)>1e-12})
        if not names:return 0.
        name=names[random.randrange(len(names))];price=prices[sector_key(name)]
        if price<=0:raise ValueError('price')
        def gap(k):
            a=self.accounts[k]
            value=fsum(q*prices[sector_key(n)] for n,q in a.equity.items())
            bonds=fsum(c.principal for c in self.claims if c.owner==k)
            wealth=a.cash+value+bonds
            return desired.get(k,{}).get('equities',.25)*wealth-value
        buy=max(ACTORS,key=gap);sell=min(ACTORS,key=gap)
        if buy==sell or gap(buy)<=0 or gap(sell)>=0:return 0.
        a,b=self.accounts[buy],self.accounts[sell]
        qty=min(.025/price,a.cash/price,b.equity.get(name,0.),gap(buy)/price,-gap(sell)/price)
        if qty<=1e-12:return 0.
        traded=qty*price
        a.cash-=traded;b.cash+=traded
        a.equity[name]=a.equity.get(name,0.)+qty;b.equity[name]-=qty
        self.turnover+=traded
        self.log.append(dict(date=d.isoformat(),kind='secondary_equity',issuer=name,buyer=buy,seller=sell,price=price,shares=qty,amount=traded))
        assert abs(self.cash-cash0)<1e-9 and all(abs(x-y)<1e-9 for x,y in zip(qty0,self.quantities()))
        return traded
    def delist(self,name,d):
        q=self.quantity(name)
        if q<=1e-12:return 0.
        for a in self.accounts.values():a.equity.pop(name,None)
        self.passive.pop(name,None)
        self.delisted+=1
        self.log.append(dict(date=d.isoformat(),kind='delist_bankrupt',issuer=name,shares_written_off=q))
        return q
    def settle_month(self,s,n,ledger):
        # Reconstruct the exact FIFO lot order used by fiscal.roll_debt.
        lots=s.debt_lots or initial_debt(s.debt)
        left=ledger['fiscal']['principal_paid'];mapping={};redeemed={};new_index=0
        for i,lot in sorted(enumerate(lots),key=lambda p:p[1].months):
            paid=min(lot.principal,max(0,left)) if lot.months<=1 else 0.
            left-=paid;redeemed[i]=paid/lot.principal
            if lot.months>1 or lot.principal-paid>1e-12:
                mapping[i]=new_index;new_index+=1
        assert abs(left)<1e-8
        # Prior/current coupons are allocated a proportional share of ordinary
        # obligations paid; arrears are claims, not cash. Prepaid ordinary
        # expense excluded from this allocation, since it is already settled.
        due=max(0.,ledger['spending']+s.arrears-self.prepaid)
        fraction=1-clamp(ledger['arrears']/max(due,1e-12),0,1)
        coupon_paid=0.;principal_paid=0.
        book_indices={}
        for i,b in enumerate(ledger['auction']['books']):
            if b['accepted']>0:book_indices[i]=new_index;new_index+=1
        assert new_index==len(n.debt_lots)
        for c in self.claims:
            if c.lot_index>=0:
                i=c.lot_index
                interest=c.interest_arrears+c.principal*c.coupon/1200
                paid=interest*fraction
                c.interest_arrears=interest-paid
                redemption=c.principal*redeemed[i]
                c.principal-=redemption
                self.accounts[c.owner].cash+=paid+redemption
                coupon_paid+=paid;principal_paid+=redemption
                c.lot_index=mapping.get(i,-2)
            elif c.lot_index==-2:
                paid=c.interest_arrears*fraction;c.interest_arrears-=paid
                self.accounts[c.owner].cash+=paid;coupon_paid+=paid
            else:
                c.lot_index=book_indices[c.book_index];c.book_index=-1
        self.claims=[c for c in self.claims if c.principal+c.interest_arrears>1e-10]
        self.total_coupon+=coupon_paid;self.total_redemption+=principal_paid
        assert coupon_paid<=ledger['spending']+s.arrears-ledger['arrears']-self.prepaid+1e-8
        assert principal_paid<=ledger['fiscal']['principal_paid']+1e-8
        assert self.prepaid<=ledger['spending']+s.arrears-ledger['arrears']+1e-8
        assert abs(self.escrow+self.prepaid-self.gross)<1e-8
        report={'daily_auction_gross':self.gross,'budget_prepaid':self.prepaid,'escrow_swept':self.escrow,
                'residual_auction_gross':ledger['fiscal']['gross_issuance']-self.gross,
                'tracked_coupon_paid':coupon_paid,'tracked_principal_paid':principal_paid}
        assert report['residual_auction_gross']>=-1e-8
        self.escrow=self.prepaid=self.gross=0.;self.prebooks.clear()
        return report
    def check(self,quantities):
        assert all(isfinite(a.cash) and a.cash>=-1e-9 and all(q>=-1e-9 and isfinite(q) for q in a.equity.values()) for a in self.accounts.values())
        assert all(abs(a-b)<1e-8 for a,b in zip(self.quantities(),quantities))
        assert abs(self.cash-(2-self.total_primary-self.total_ofz-self.total_bank_capital+self.total_coupon+self.total_redemption))<1e-8
        assert abs(self.escrow+self.prepaid-self.gross)<1e-8
    def view(self,prices):
        return {'portfolio_accounts':{k:{'cash':a.cash,'equity_value':fsum(q*prices[sector_key(n)] for n,q in a.equity.items()),'ofz_principal':fsum(c.principal for c in self.claims if c.owner==k),'coupon_arrears':fsum(c.interest_arrears for c in self.claims if c.owner==k),'equity_positions':dict(a.equity)} for k,a in self.accounts.items()},
                'passive_equity_value':fsum(q*prices[sector_key(n)] for n,q in self.passive.items()),
                'daily_auction_gross':self.gross,'budget_prepaid':self.prepaid,'treasury_escrow':self.escrow,
                'secondary_turnover':self.turnover,'delisted_issuers':self.delisted,'private_recap_total':self.total_bank_capital,
                'pending_private_recap':dict(self.pending_bank_capital),'tracked_coupons_received':self.total_coupon,
                'tracked_redemptions_received':self.total_redemption}
