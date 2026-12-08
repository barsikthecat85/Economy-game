"""Submonthly aggregate bank/central-bank facility ledger, RUB trn.
Only this variant uses this ledger; legacy monthly repo is disabled.
Daily simple interest ACT/365, fixed at origination. Weekends settle in simulation.
"""
from dataclasses import dataclass,field
from datetime import timedelta
from math import fsum,isfinite

@dataclass
class Loan:
    principal:float
    rate:float
    due:object
    accrued:float=0.

@dataclass
class Facilities:
    cash:float
    repos:list=field(default_factory=list)
    deposits:list=field(default_factory=list)
    haircut:float=.20
    reserve_floor:float=.10
    period_income:float=0.
    log:list=field(default_factory=list)
    @property
    def repo_principal(self):return fsum(x.principal for x in self.repos)
    @property
    def repo_interest(self):return fsum(x.accrued for x in self.repos)
    @property
    def deposit_principal(self):return fsum(x.principal for x in self.deposits)
    def collateral_limit(self,s):
        return min(2.,max(0,min(s.debt*.15,s.bank_rwa*.05)*(1-self.haircut)))
    def advance_repo(self,d,amount,rate,s):
        if any(x.due<=d for x in self.repos):return 0.
        granted=min(amount,max(0,self.collateral_limit(s)-self.repo_principal-self.repo_interest))
        if granted>1e-12:
            self.repos.append(Loan(granted,rate,d+timedelta(days=7)))
            self.cash+=granted
            self.log.append(dict(date=d.isoformat(),kind='repo_advance',principal=granted))
        return granted
    def place_deposit(self,d,amount,rate):
        granted=min(amount,max(0,self.cash-self.reserve_floor))
        if granted>1e-12:
            self.deposits.append(Loan(granted,max(0,rate),d+timedelta(days=1)))
            self.cash-=granted
            self.log.append(dict(date=d.isoformat(),kind='deposit_place',principal=granted))
        return granted
    def settle(self,d):
        # Deposit maturities before repo repayment. Interest is recognized on
        # accrual, not a second time on cash settlement.
        keep=[]
        for x in self.deposits:
            if x.due>d:keep.append(x);continue
            self.cash+=x.principal+x.accrued
            self.log.append(dict(date=d.isoformat(),kind='deposit_mature',principal=x.principal,interest=x.accrued))
        self.deposits=keep
        keep=[]
        for x in self.repos:
            if x.due>d:keep.append(x);continue
            ip=min(self.cash,x.accrued);self.cash-=ip;x.accrued-=ip
            p=min(self.cash,x.principal);self.cash-=p;x.principal-=p
            self.log.append(dict(date=d.isoformat(),kind='repo_repay',principal=p,interest=ip,arrears=x.principal+x.accrued))
            if x.principal+x.accrued>1e-10:keep.append(x)
        self.repos=keep
    def accrue(self,d):
        repo=fsum(x.principal*x.rate/36500 for x in self.repos)
        deposit=fsum(x.principal*x.rate/36500 for x in self.deposits)
        for x in self.repos:x.accrued+=x.principal*x.rate/36500
        for x in self.deposits:x.accrued+=x.principal*x.rate/36500
        self.period_income+=deposit-repo
        if repo or deposit:self.log.append(dict(date=d.isoformat(),kind='interest_accrual',repo_interest=repo,deposit_interest=deposit))
    def reconcile(self,new_cash):
        # The existing monthly model changes aggregate free liquidity. Expose
        # that residual explicitly; don't pretend it is a detailed bank ledger.
        delta=new_cash-self.cash
        self.cash=new_cash
        self.period_income=0.
        return delta
    def view(self,s,d):
        return dict(free_liquidity=self.cash,repo_principal=self.repo_principal,repo_interest=self.repo_interest,
            repo_arrears=fsum(x.principal+x.accrued for x in self.repos if x.due<d),
            cb_deposits=self.deposit_principal,collateral_limit=self.collateral_limit(s),
            haircut_pct=100*self.haircut,reserve_floor=self.reserve_floor,period_net_interest=self.period_income)
