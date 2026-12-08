import unittest, math, random
from dataclasses import replace
from economy.core import start,advance,CB,Fin,npc,encode,decode
from economy.fiscal import *
from economy.market_engine import auction

class FiscalTests(unittest.TestCase):
    def test_plan_and_pit(self):
        p=plan(2027)
        self.assertAlmostEqual(p['spending']-p['revenue'],5.4432357258)
        self.assertEqual(p['cutoff'],50); self.assertEqual(plan(2026)['cutoff'],59)
        self.assertEqual(plan(2030)['origin'],'SIMULATED_EXTRAPOLATION')
        self.assertAlmostEqual(pit(2.4),.312)
        self.assertAlmostEqual(pit(5),.702)
        self.assertAlmostEqual(pit(6),.882)
        self.assertAlmostEqual(pit(20),3.402)
    def test_lag_and_persistence(self):
        s=start(); tax,pending,e=reforms(s,Fin(vat_delta=2),True)
        self.assertEqual(tax.vat,22); self.assertEqual(pending.effective_turn,3)
        s=replace(s,pending_reform=pending,turn=2)
        tax,pending,e=reforms(s,Fin(),False); self.assertEqual(tax.vat,22)
        tax,pending,e=reforms(replace(s,turn=3),Fin(),False)
        self.assertEqual(tax.vat,24); self.assertIsNone(pending)
        tax2,_,_=reforms(replace(s,turn=4,tax_policy=tax,pending_reform=None),Fin(),False)
        self.assertEqual(tax2,tax)
    def test_debt_calendar(self):
        lots=(DebtLot(1,1,12),DebtLot(2,2,12))
        self.assertEqual(debt_due(lots),(1,.03))
        n=roll_debt(lots,.4,[{'accepted':.2,'tenor':2,'cutoff_yield':14}])
        self.assertAlmostEqual(sum(x.principal for x in n),2.8)
        self.assertAlmostEqual(sum(x.principal for x in n if x.months==0),.6)
    def test_consolidation_and_funding(self):
        for seed in range(5):
            s=start(seed)
            for _ in range(49):
                n,l=advance(s,npc(s,'cb'),npc(s,'fin'))
                f=l['fiscal']; local=f['local']; con=local['consolidated_partial']; sfr=local['sfr']
                self.assertAlmostEqual(n.debt,sum(x.principal for x in n.debt_lots))
                self.assertAlmostEqual(n.debt-s.debt,f['gross_issuance']-f['principal_paid'])
                self.assertAlmostEqual(f['gross_issuance'],l['auction']['accepted'])
                self.assertAlmostEqual(f['principal_due'],f['principal_paid']+f['principal_arrears'])
                self.assertAlmostEqual(n.fund,s.fund+f['fund_deposit']-f['fund_withdrawal'])
                self.assertAlmostEqual(con['spending']-con['revenue'],l['deficit']+local['region_spending']-local['region_revenue']+sfr['spending']-sfr['revenue'])
                for r in local['regions']:
                    self.assertAlmostEqual(r['deficit']+r['opening_arrears'],r['net_debt']-r['cash_change']+r['arrears'])
                self.assertAlmostEqual(sfr['spending']-sfr['revenue']+s.sfr_arrears,s.sfr_reserve-n.sfr_reserve+n.sfr_arrears)
                self.assertEqual(n,decode(encode(n))); s=n
    def test_budget_rule_direction(self):
        s=start(); fin=Fin()
        low=fiscal_flows(s,s.tax_policy,1,5,30,83,.65,True,fin,.3)
        high=fiscal_flows(s,s.tax_policy,1,5,80,83,.65,True,fin,.3)
        self.assertLess(low['oil_gap'],0); self.assertGreater(high['oil_gap'],0)
        a=funding(s,fin,True,low,.1,.4,14,15,2,random.Random(1),auction,0)
        self.assertGreater(a['fund_withdrawal'],0)
    def test_tax_response(self):
        s=start(); p=Tax()
        a=fiscal_flows(s,p,1,5,60,83,.65,True,Fin(),.3)
        b=fiscal_flows(s,replace(p,vat=24,cit=28,pit_shift=1),1,5,60,83,.65,True,Fin(),.3)
        for k in ('vat','profit_tax','personal_income_tax'): self.assertGreater(b['revenue_parts'][k],a['revenue_parts'][k])
        self.assertLess(b['profit_base'],a['profit_base'])
if __name__=='__main__': unittest.main()
