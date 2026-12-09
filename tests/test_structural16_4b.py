import unittest
from dataclasses import replace
from economy.structural16_4b import HouseholdBank,FirmCapital,Equity,NominalQuarter,trailing_gdp,enterprise_equity
from economy.research16_4b import P,NAMES,run,pairs,pulse
from economy.macro_lab import pressure

class Structural16BTest(unittest.TestCase):
    def test_savings_cash_liability_and_liquidity(self):
        x=HouseholdBank(10.,3.,1.)
        y,paid=x.withdraw_for_investment(8.,1.)
        self.assertEqual(paid,2)
        self.assertEqual(y.deposit,8)
        self.assertEqual(y.bank_cash,1)
        self.assertEqual(y.investor_cash,3)
        self.assertEqual(x.bank_cash+x.investor_cash,y.bank_cash+y.investor_cash)
        self.assertEqual(y.withdraw_for_investment(1.,1.)[1],0)
    def test_funded_investment_installation_and_depreciation(self):
        x=FirmCapital(2.,10.,1.)
        y,a=x.invest(3.,1.,2.,.25)
        self.assertEqual(a,{'paid':1.,'installed':.25,'work_in_progress':.75})
        self.assertEqual(x.cash+x.supplier_cash,y.cash+y.supplier_cash)
        self.assertEqual(x.cash+x.productive_assets+x.work_in_progress,y.cash+y.productive_assets+y.work_in_progress)
        z,actual=y.commission(.5)
        self.assertEqual(actual,.5)
        self.assertEqual(z.productive_assets,10.75)
        self.assertEqual(z.work_in_progress,.25)
        q,d=z.depreciate(.1)
        self.assertAlmostEqual(q.productive_assets+d,z.productive_assets)
    def test_listing_distinct_from_primary_financing(self):
        x=Equity(10,False,10,0,1,2)
        self.assertEqual(x.cap(3),0)
        self.assertEqual(x.admit(consent=False,eligible=True),x)
        y=x.admit(consent=True,eligible=True)
        self.assertEqual(y.cap(3),30)
        self.assertEqual(y.firm_cash,x.firm_cash)
        self.assertEqual(y.outstanding,x.outstanding)
        z,paid=y.issue(4,2,consent=True,eligible=True)
        self.assertEqual(paid,2)
        self.assertEqual(z.outstanding,11)
        self.assertEqual(z.firm_cash+z.investor_cash,y.firm_cash+y.investor_cash)
        self.assertEqual(z.outstanding,z.passive_shares+z.investor_shares)
        self.assertEqual(z.issue(1,2,consent=False,eligible=True)[1],0)
    def test_valuation_reacts_to_rate_profit_and_debt(self):
        base=enterprise_equity(1,.12,.02,3)
        self.assertLess(enterprise_equity(1,.14,.02,3),base)
        self.assertGreater(enterprise_equity(1.2,.12,.02,3),base)
        self.assertLess(enterprise_equity(1,.12,.02,4),base)
        with self.assertRaises(ValueError):enterprise_equity(1,.02,.02,3)
    def test_four_quarters_not_annualized_proxy(self):
        q=[NominalQuarter(2026,3,50,1),NominalQuarter(2026,4,50,1.1),
           NominalQuarter(2027,1,50,1.2),NominalQuarter(2027,2,50,1.3)]
        self.assertAlmostEqual(trailing_gdp(q),230)
        with self.assertRaises(ValueError):trailing_gdp([q[0],q[0],q[2],q[3]])
    def test_interest_lag_windows(self):
        lag=(10.,)*18
        self.assertEqual(pressure(lag,6),(0.,0.))
        for months in (1,2):
            self.assertEqual(pressure(lag[:-months]+(12.,)*months,6),(0.,0.))
        demand,prices=pressure(lag[:-3]+(12.,)*3,6)
        self.assertGreater(demand,0);self.assertEqual(prices,0)
        demand,prices=pressure(lag[:-9]+(12.,)*9,6)
        self.assertGreater(demand,0);self.assertGreater(prices,0)
    def test_preregistered_protocol(self):
        self.assertEqual(len(P['scenarios'])*P['seed_count']*(len(NAMES)-1),240)
        with self.assertRaises(AssertionError):pairs([])
