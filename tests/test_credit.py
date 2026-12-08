import unittest, math
from dataclasses import replace
from economy.core import start,advance,CB,Fin,encode,decode,npc
from economy.credit import *

class CreditTests(unittest.TestCase):
    def test_schedule_and_cash_identity(self):
        s=start()
        for _ in range(24):
            n,l=advance(s,npc(s,'cb'),npc(s,'fin'))
            for f,r in zip(n.firms,l['corporate']):
                self.assertAlmostEqual(sum(schedule(f))+f.missed_principal,f.debt)
                b=r['balance']; self.assertAlmostEqual(b['assets'],b['equity']+b['debt']+b['interest_arrears'])
                if not r.get('suspended'):
                    self.assertAlmostEqual(r['opening_cash']+r['operating_cash']+r['refinancing']+r['unpaid'],f.cash+r['interest_due']+r['principal_due'])
            for b in l['banking']['balances']:
                self.assertAlmostEqual(b['assets'],b['equity']+b['deposits_and_other_funding']+b['repo_liability'])
                self.assertGreaterEqual(b['deposits_and_other_funding'],-1e-9)
            self.assertAlmostEqual(sum(b.equity for b in n.banks),n.bank_capital)
            self.assertEqual(n,decode(encode(n))); s=n
    def test_supplier_chain(self):
        s=start(); customer=replace(s.firms[2],status='default')
        firms=tuple(customer if f.name==customer.name else f for f in s.firms)
        self.assertGreater(supplier_pressure(s.firms[1],firms),0)
        self.assertEqual(supplier_pressure(s.firms[1],s.firms),0)
    def test_grades(self):
        self.assertEqual(implied_grade(2,0,.01,.1,'default'),'D')
        self.assertEqual(grade_move('AAA','B','active'),'A')
        self.assertEqual(grade_move('D','AA','active'),'CCC')
    def test_bank_network_and_no_repeat(self):
        banks=(Bank('universal',.01,60),Bank('corporate',.01,36),Bank('regional',3,24))
        n,l=bank_transition(banks,3.02,120,120,0,[('Девелоперы',2)])
        self.assertGreater(l['interbank_loss'],0)
        self.assertTrue(any(b.status=='failed' for b in n))
        n2,l2=bank_transition(n,sum(b.equity for b in n),120,120,0,[])
        self.assertEqual(l2['interbank_loss'],0)
    def test_recap(self):
        bs=(Bank('universal',2,60,'resolution'),Bank('corporate',4,36),Bank('regional',0,24,'failed'))
        n,e,used=recapitalize(bs,.5)
        self.assertAlmostEqual(used,.5); self.assertAlmostEqual(n[0].equity,2.5)
        self.assertEqual(n[2].status,'failed'); self.assertEqual(len(e),1)
    def test_restructure_or_bankruptcy_no_repeat(self):
        s=start(); f=replace(s.firms[0],status='default',distress_months=3,rating='D')
        s=replace(s,firms=(f,)); n,l=advance(s,CB(14),Fin())
        self.assertIn(n.firms[0].status,('active','bankrupt'))
        self.assertEqual(l['bond_loss'],0)
        if n.firms[0].status=='active': self.assertAlmostEqual(n.firms[0].debt,.45*f.debt)
    def test_fiscal_support(self):
        s=start()
        bs=tuple(replace(b,equity=.04*b.rwa,status='resolution') for b in s.banks)
        s=replace(s,banks=bs,bank_capital=sum(b.equity for b in bs),political_fin=100)
        outcomes=[]
        for seed in range(10):
            n,l=advance(replace(s,seed=seed),CB(14),Fin(recap_budget=.4))
            r=l['banking']; outcomes.append(r['recap_funded'])
            self.assertLessEqual(r['recap_funded'],.4+1e-9)
            self.assertAlmostEqual(l['deficit']+s.arrears,l['fund_draw']+l['net_issuance']+l['cash_used']+l['arrears']-l['surplus_to_cash'])
        self.assertGreater(max(outcomes),0)
    def test_crisis_and_credit_supply(self):
        s=start(); bs=tuple(replace(b,equity=0,status='resolution') for b in s.banks)
        s=replace(s,banks=bs,bank_capital=0)
        n,l=advance(s,CB(14),Fin())
        self.assertTrue(n.systemic_crisis); self.assertLess(l['banking']['credit_supply'],.65)
if __name__=='__main__': unittest.main()
