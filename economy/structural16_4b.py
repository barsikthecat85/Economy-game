"""Research-only accounting primitives for a future structural variant.

No economic parameters chosen here, no automatic funding, no engine hooks.
Values are synthetic RUB trn; explicit counterparties conserve transaction cash.
The small ledger is a scoped accounting prototype, not a national SFC model.
"""
from dataclasses import dataclass,replace
from math import fsum,isfinite
from datetime import date

def nonnegative(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not isfinite(x) or x<0:
        raise ValueError('finite nonnegative amount required')
    return float(x)

@dataclass(frozen=True)
class HouseholdBank:
    deposit:float
    bank_cash:float
    investor_cash:float
    def __post_init__(self):
        for x in (self.deposit,self.bank_cash,self.investor_cash):nonnegative(x)
    def withdraw_for_investment(self,requested,liquidity_floor):
        # Liability extinguished and corresponding bank settlement cash moved
        # to a separately tracked investment cash account. No new money.
        amount=min(nonnegative(requested),self.deposit,max(0.,self.bank_cash-nonnegative(liquidity_floor)))
        return replace(self,deposit=self.deposit-amount,bank_cash=self.bank_cash-amount,investor_cash=self.investor_cash+amount),amount

@dataclass(frozen=True)
class FirmCapital:
    cash:float
    productive_assets:float
    supplier_cash:float
    work_in_progress:float=0.
    def __post_init__(self):
        for x in (self.cash,self.productive_assets,self.supplier_cash,self.work_in_progress):nonnegative(x)
    def invest(self,requested,cash_buffer,capacity,installation_share):
        # Asset acquisition at actual paid cost; supplier receives cash.
        # Buffer protects debt service. Installation share is supplied by
        # scenario, not inferred from desired GDP; remaining is work in progress.
        if not 0<=nonnegative(installation_share)<=1:raise ValueError('installation share')
        paid=min(nonnegative(requested),max(0.,self.cash-nonnegative(cash_buffer)),nonnegative(capacity))
        installed=paid*installation_share
        return replace(self,cash=self.cash-paid,productive_assets=self.productive_assets+installed,supplier_cash=self.supplier_cash+paid,work_in_progress=self.work_in_progress+paid-installed),{'paid':paid,'installed':installed,'work_in_progress':paid-installed}

    def commission(self,amount):
        actual=min(nonnegative(amount),self.work_in_progress)
        return replace(self,work_in_progress=self.work_in_progress-actual,productive_assets=self.productive_assets+actual),actual
    def depreciate(self,fraction):
        if not 0<=nonnegative(fraction)<=1:raise ValueError('depreciation fraction')
        amount=self.productive_assets*fraction
        return replace(self,productive_assets=self.productive_assets-amount),amount

@dataclass(frozen=True)
class Equity:
    outstanding:float
    listed:bool
    passive_shares:float
    investor_shares:float
    firm_cash:float
    investor_cash:float
    def __post_init__(self):
        for x in (self.outstanding,self.passive_shares,self.investor_shares,self.firm_cash,self.investor_cash):nonnegative(x)
        if abs(self.outstanding-self.passive_shares-self.investor_shares)>1e-8:raise ValueError('share identity')
        if type(self.listed) is not bool:raise ValueError('listed flag')
    def cap(self,price):
        return self.outstanding*nonnegative(price) if self.listed else 0.
    def admit(self,*,consent,eligible):
        # Listing existing equity alone is neither a cash transfer nor new shares.
        if type(consent) is not bool or type(eligible) is not bool:raise ValueError('explicit consent and eligibility')
        return replace(self,listed=True) if consent and eligible else self
    def issue(self,amount,price,*,consent,eligible):
        if type(consent) is not bool or type(eligible) is not bool:raise ValueError('explicit consent and eligibility')
        amount=nonnegative(amount);price=nonnegative(price)
        if price==0:raise ValueError('positive price')
        paid=min(amount,self.investor_cash) if consent and eligible and self.listed else 0.
        q=paid/price
        return replace(self,outstanding=self.outstanding+q,investor_shares=self.investor_shares+q,
                       firm_cash=self.firm_cash+paid,investor_cash=self.investor_cash-paid),paid

def enterprise_equity(fcf_next,wacc,growth,net_debt):
    """Illustrative steady-state unlevered FCF valuation; not traded price.

    Rates as fractions. Reject non-convergent perpetuities; no hidden floor
    on the discount spread or multiplier calibrated to the capitalization goal.
    Net debt may be negative (net cash). Nonpositive FCF is out of this model.
    """
    for x in (fcf_next,wacc):nonnegative(x)
    if fcf_next<=0 or not isfinite(growth) or not isfinite(net_debt) or not wacc>growth or growth<=-1:
        raise ValueError('steady-state valuation assumptions invalid')
    return max(0.,fcf_next/(wacc-growth)-net_debt)

@dataclass(frozen=True)
class NominalQuarter:
    year:int
    quarter:int
    real_flow:float
    deflator:float
    def __post_init__(self):
        if type(self.year) is not int or type(self.quarter) is not int or not 1<=self.quarter<=4:raise ValueError('quarter')
        if nonnegative(self.real_flow)<=0 or nonnegative(self.deflator)<=0:raise ValueError('positive GDP flow/deflator')
    @property
    def nominal(self):return self.real_flow*self.deflator
    @property
    def ordinal(self):return self.year*4+self.quarter-1

def trailing_gdp(quarters):
    if len(quarters)!=4 or any(b.ordinal!=a.ordinal+1 for a,b in zip(quarters,quarters[1:])):
        raise ValueError('four consecutive quarterly GDP flows required')
    return fsum(q.nominal for q in quarters)
