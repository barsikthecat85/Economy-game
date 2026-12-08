import unittest, math
from dataclasses import replace
from economy.core import start,advance,CB,Fin,encode,decode,VERSION,npc
from economy.macro_history import history,samples,fit,report
from economy.macro_lab import *
from economy.research import accounting,campaign

class MacroLabTests(unittest.TestCase):
    def test_history_and_holdout(self):
        rows=history()
        self.assertEqual(len(rows),118)
        self.assertEqual(rows[0],('2017-01',10,5))
        self.assertEqual(rows[-1],('2026-10',14,6.87))
        r=report()
        self.assertEqual(r['fit']['fitted']['n'] if 'fitted' in r['fit'] else r['train']['fitted']['n'],78)
        self.assertEqual(r['holdout']['fitted']['n'],22)
        self.assertEqual((r['fit']['alpha'],r['fit']['beta']),(.06,.07))
        self.assertFalse(r['beats_persistence_holdout'])
        self.assertAlmostEqual(r['holdout']['persistence']['mae_pp'],.3777272727)
    def test_legacy_default(self):
        s=start(2); n,l=advance(s,CB(14),Fin())
        self.assertEqual(VERSION,'0.5.0')
        self.assertEqual(len(n.rate_lag),6); self.assertNotIn('research_macro',l)
        self.assertEqual(n,decode(encode(n)))
        with self.assertRaises(ValueError):advance_lab(s,CB(14),Fin())
    def test_lag_impulse(self):
        lag=(8.,)*18
        self.assertEqual(pressure(lag,4),(0,0))
        changed=lag[:-1]+(12.,)
        self.assertEqual(pressure(changed,4),(0,0))
        changed=lag[:-3]+(12.,)*3
        self.assertGreater(pressure(changed,4)[0],0);self.assertEqual(pressure(changed,4)[1],0)
        changed=lag[:-9]+(12.,)*9
        self.assertGreater(pressure(changed,4)[1],0)
        self.assertLess(inflation_step(6,4,4,2.2,0,0,0),inflation_step(6,4,0,2.2,0,0,0))
        self.assertGreater(inflation_step(6,4,0,2.2,.1,0,0),inflation_step(6,4,0,2.2,0,0,0))
    def test_fiscal_impulse_and_decisions(self):
        s=lab_start(); f=Fin(spending_adjustment=.2)
        self.assertEqual(fiscal_impulse(s,f,False),0)
        self.assertAlmostEqual(fiscal_impulse(s,f,True),240/235.067)
        self.assertEqual(fiscal_impulse(s,Fin(fund_draw=.4,recap_budget=.5,long_share=.2),True),0)
        e=s.external;t={'cash_balance':4.5,'goods_balance':11.5}
        l=Lab(); args=(s,14)
        base=l.macro(*args,Fin(),True,s.tax_policy,e,s.war,s.sanctions,t,0)
        spend=l.macro(*args,f,True,s.tax_policy,e,s.war,s.sanctions,t,0)
        denied=l.macro(*args,f,False,s.tax_policy,e,s.war,s.sanctions,t,0)
        cut=l.macro(*args,Fin(spending_adjustment=-.2),True,s.tax_policy,e,s.war,s.sanctions,t,0)
        self.assertGreater(spend[2],base[2]);self.assertEqual(denied,base);self.assertLess(cut[2],base[2])
    def test_scenarios_and_replay(self):
        for scenario in SCENARIOS:
            s=lab_start(42,scenario);b=s
            self.assertEqual(len(s.rate_lag),18)
            for i in range(49):
                n,l=advance_lab(s,*strategy(s,'balanced'),scenario)
                m,k=advance_lab(b,*strategy(b,'balanced'),scenario)
                self.assertEqual((n,l),(m,k))
                accounting(s,n,l)
                self.assertEqual(l['version'],LAB_VERSION)
                if i==3 and scenario=='oil_crash':self.assertIn('lab_oil_crash',[e['type'] for e in l['events']])
                if i==3 and scenario=='trade_crisis':self.assertIn('lab_trade_crisis',[e['type'] for e in l['events']])
                s,b=n,m
    def test_same_seed_exogenous(self):
        a=lab_start(17,'trade_crisis');b=a
        for _ in range(12):
            a,_=advance_lab(a,CB(10),Fin(),'trade_crisis')
            b,_=advance_lab(b,CB(20),Fin(spending_adjustment=.3),'trade_crisis')
            self.assertEqual((a.external,a.war,a.sanctions,a.oil),(b.external,b.war,b.sanctions,b.oil))
    def test_credit_initial_shock(self):
        a=lab_start(42);b=lab_start(42,'credit_crisis')
        self.assertAlmostEqual(b.bank_capital,a.bank_capital*.5)
        self.assertEqual(b.bank_liquidity,.4)
        self.assertAlmostEqual(b.bank_capital,math.fsum(x.equity for x in b.banks))
    def test_liquidity_buffer(self):
        s=replace(lab_start(),bank_liquidity=2.)
        self.assertAlmostEqual(Lab().free_liquidity(s,0,s.stress),2.)
        self.assertLess(Lab().free_liquidity(s,1,s.stress),2.)
    def test_full_policy_campaign(self):
        r=campaign(1000,'baseline','balanced')
        self.assertTrue(math.isfinite(r['inflation']))
        self.assertLessEqual(r['approved_rate_changes'],r['rate_proposals'])
        self.assertIn(r['both_survived'],(0,1))
