import unittest
from dataclasses import replace
from economy.integrated17 import LinkedSettlement,QuarterlyGDP,IntegratedSession,Parameters,fiscal_allocation,recovery_fraction,fundamental,VERSION
from economy.supply_session16 import SupplySession
from economy.terminal17 import IntegratedHeadquarters
from economy.research import accounting
from economy.saves16 import verify_engine,ENGINE_REGISTRY

class Integrated17Test(unittest.TestCase):
    def test_matched_deposit_cash_and_constraints(self):
        x=LinkedSettlement()
        before=x.cash;cash,net,delay,unfilled=x.transfer(1.,0.,1.,.25,.5)
        self.assertAlmostEqual(net,-.3)
        self.assertAlmostEqual(cash, .7)
        self.assertAlmostEqual(x.deposits,.3)
        self.assertAlmostEqual(x.cash,before+.3)
        self.assertAlmostEqual(delay,.3)
        x.check(x.quantities())
        cash,net,_,_=x.transfer(cash,1.,1.,.25,1.)
        self.assertGreater(net,0);x.check(x.quantities())
    def test_quarter_flow_and_publication(self):
        x=IntegratedSession.create(170000,'baseline')
        self.assertEqual(x.view()['gdp17']['period'],'2026-Q3')
        old=x.state
        while len(x.closed_months)<3:
            before=len(x.closed_months);v=x.step()
            if len(x.closed_months)>before:
                n,l=x.closed_months[-1];accounting(old,n,l);old=n
                self.assertEqual(l['version'],VERSION)
                self.assertGreaterEqual(l['game17']['repair_paid'],0)
                self.assertLessEqual(l['game17']['repair_paid'],l['game17']['repair_earmarked']+1e-9)
            x.settlement.check(x.capitalization.quantities)
            self.assertTrue(all(p['due']<=v['date'] for p in v['publications']))
        self.assertEqual(x.view()['gdp17']['period'],'2026-Q4')
        self.assertGreater(x.view()['gdp17']['value']['trailing_nominal_gdp_trn'],0)
        self.assertAlmostEqual(x.supplier_receipts,x.supplier_receipts-x.supplier_distributed+x.merchant_receipts+x.settlement.new_savings)
        for role in ('cb','fin'):
            html=IntegratedHeadquarters(role,x).page()
            self.assertIn('game17-society',html)
            self.assertIn('game17-market',html)
            self.assertIn('game17-fiscal',html)
            self.assertIn('Справка: Восстановление оплачено',html)
    def test_fiscal_allocation_not_extra_spending(self):
        f={'spending':3.,'arrears':1.}
        flow={'expense_parts':{'economic_policy':.4}}
        a=fiscal_allocation(f,flow,0.,0.,.2)
        self.assertAlmostEqual(a['repair_paid'],.2*2/3)
        self.assertAlmostEqual(a['repair_earmarked']+a['other_economic_appropriation'],.4)
        self.assertAlmostEqual(a['repair_paid']+a['repair_unfunded'],.2)
        self.assertEqual(f['spending'],3.)
    def test_recovery_requires_actual_paid_amount(self):
        zero={'repair_paid':0.,'economic_appropriation':.4}
        small=zero|{'repair_paid':.01}
        large=zero|{'repair_paid':.2}
        self.assertEqual(recovery_fraction(zero),0.)
        self.assertGreater(recovery_fraction(small),0.)
        self.assertGreater(recovery_fraction(large),recovery_fraction(small))
        self.assertLessEqual(recovery_fraction(large),.15)
    def test_fundamental_rate_and_debt(self):
        s=IntegratedSession.create().state
        f=replace(s.firms[0],status='active',ebitda=4.,fixed_assets=5.,debt=1.,cash=.5)
        v=fundamental(f,s);self.assertGreater(v,0)
        self.assertLess(fundamental(f,replace(s,yield_10y=s.yield_10y+5)),v)
        self.assertLess(fundamental(replace(f,debt=2.),s),v)
        self.assertIsNone(fundamental(replace(f,status='default'),s))
    def test_disabled_equivalent(self):
        x=SupplySession.create(170000,'credit_crisis')
        y=IntegratedSession.create(170000,'credit_crisis',params17=Parameters(enabled=False))
        for _ in range(30):
            self.assertEqual(x.step(),y.step());self.assertEqual(x.state,y.state)
        self.assertEqual(x.closed_months,y.closed_months)
        self.assertNotIn(VERSION,ENGINE_REGISTRY);verify_engine()
