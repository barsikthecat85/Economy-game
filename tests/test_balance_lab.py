import unittest,math
from dataclasses import replace
from economy.core import CB,Fin,start,advance
from economy.credit import schedule
from economy.macro_lab import lab_start as prior_start,advance_lab as prior_advance
from economy.balance_lab import BalanceLab,lab_start,advance_lab,strategy,staggered_schedule
from economy.reference09_2 import report,anchors
from economy.research import accounting

class BalanceTests(unittest.TestCase):
    def test_reference(self):
        r=report()
        self.assertEqual(len(r['historical']),5)
        self.assertEqual(r['holdout_year'],2025)
        self.assertEqual(r['holdout_n_per_series'],1)
        self.assertEqual(anchors()['bank_retained_profit_2025_trn'],1.8)
        self.assertAlmostEqual(r['historical'][-1]['deficit_pct_gdp'],2.626,places=2)
    def test_maturity_and_principal(self):
        s=lab_start(); old=prior_start()
        self.assertEqual([f.debt for f in s.firms],[f.debt for f in old.firms])
        for i,f in enumerate(s.firms):
            self.assertAlmostEqual(math.fsum(schedule(f)),f.debt)
            self.assertLess(max(schedule(f)),.07*f.debt)
            self.assertEqual(max(range(60),key=lambda j:f.maturities[j]),8+i*7)
    def test_rollover_channels(self):
        f=lab_start().firms[0]; lab=BalanceLab()
        normal=lab.rollover(f,.4,14,2,0,0,.65,1,.6)
        stress=lab.rollover(f,.9,25,.5,.5,.2,.9,.2,.6)
        self.assertGreater(normal,stress);self.assertGreater(stress,0)
        self.assertLessEqual(normal,1)
    def test_distress_no_forgiveness(self):
        lab=BalanceLab();f=lab_start().firms[0]
        self.assertEqual(lab.firm_status(f,.01,2),'technical')
        self.assertEqual(lab.firm_status(replace(f,distress_months=2),.01,2),'default')
        self.assertEqual(lab.firm_status(f,0,2),'active')
    def test_bank_earnings_and_rescue(self):
        s=lab_start();lab=BalanceLab()
        self.assertAlmostEqual(lab.bank_income(s,14,1,.45),.15)
        self.assertLess(lab.bank_income(s,30,-12,1),0)
        crisis=lab_start(5,'credit_crisis')
        cb,fin=strategy(crisis,'balanced')
        self.assertGreater(fin.recap_budget,0);self.assertGreater(cb.liquidity,0)
        n,l=advance_lab(crisis,cb,fin,'credit_crisis')
        accounting(crisis,n,l)
        self.assertLessEqual(l['fiscal']['recap_actual'],l['fiscal']['recap_funded']+1e-8)
    def test_inflation_accountability(self):
        s=replace(lab_start(),turn=15)
        bad=replace(s,inflation=12,expectations=12,rate=4)
        good=replace(s,inflation=4,expectations=4,rate=8,gdp_growth=2)
        events=[];lab=BalanceLab()
        self.assertLess(lab.accountability(s,bad,{},events).political_cb,s.political_cb)
        self.assertGreater(lab.accountability(s,good,{},[]).political_cb,s.political_cb)
        self.assertEqual(events[0]['type'],'lab_price_stability_review')
        self.assertEqual(lab.accountability(replace(s,turn=3),bad,{},[]).political_cb,s.political_cb)
    def test_replay_and_accounting(self):
        for scenario in ('baseline','credit_crisis','oil_crash','trade_crisis'):
            s=lab_start(17,scenario);b=s
            for _ in range(49):
                n,l=advance_lab(s,*strategy(s,'balanced'),scenario)
                m,k=advance_lab(b,*strategy(b,'balanced'),scenario)
                self.assertEqual((n,l),(m,k));accounting(s,n,l)
                for f in n.firms:self.assertAlmostEqual(math.fsum(schedule(f))+f.missed_principal,f.debt,places=7)
                s,b=n,m
    def test_paired_external(self):
        a=prior_start(19,'oil_crash');b=lab_start(19,'oil_crash')
        for _ in range(12):
            a,_=prior_advance(a,CB(14),Fin(),'oil_crash')
            b,_=advance_lab(b,CB(14),Fin(),'oil_crash')
            self.assertEqual((a.external,a.war,a.sanctions,a.oil),(b.external,b.war,b.sanctions,b.oil))
