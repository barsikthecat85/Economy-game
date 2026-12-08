import unittest, math
from dataclasses import replace
from economy.core import start,advance,CB,Fin,encode,decode,npc
from economy.calibration import calibration,fit
from economy.market_engine import auction,repo,trading_days,WEIGHTS,grade_yields
import random

class EngineTests(unittest.TestCase):
    def test_calibration(self):
        c=calibration(); self.assertEqual(c['n'],39)
        self.assertAlmostEqual(c['mean_spread_pp'],-0.25153846153846154)
        self.assertGreater(c['sigma_pp'],0)
        with self.assertRaises(ValueError): fit([['2026-12-07','2026-12-08',14,13.81]],'2026-12-07')
    def test_auction(self):
        a=auction(2,.6,.4,14,16,2,random.Random(1))
        self.assertAlmostEqual(a['accepted'],sum(b['accepted'] for b in a['books']))
        for b in a['books']:
            self.assertLessEqual(b['accepted'],b['offer']+1e-10)
            self.assertLessEqual(b['accepted'],b['demand']+1e-10)
            for x in b['bids']: self.assertLessEqual(x['accepted'],x['demand'])
    def test_repo(self):
        r=repo(1,12,2,2,14,.5,1)
        self.assertAlmostEqual(r['interest'],.01)
        self.assertLessEqual(r['new'],r['limit'])
        self.assertAlmostEqual(r['liquidity'],2-r['repaid']+r['new'])
        s=repo(1,12,0,2,14,.5,1)
        self.assertEqual(s['new'],0); self.assertAlmostEqual(s['outstanding'],1.01)
    def test_calendar(self):
        self.assertEqual(trading_days(0)[0],'2026-12-09')
        self.assertEqual(trading_days(48)[-1],'2030-12-31')
    def test_integration(self):
        s=start(); n,l=advance(s,CB(14,1),Fin())
        self.assertEqual((n,l),advance(s,CB(14,1),Fin()))
        self.assertEqual(n,decode(encode(n)))
        self.assertAlmostEqual(l['auction']['accepted'],l['fiscal']['gross_issuance'])
        self.assertAlmostEqual(n.repo_outstanding,l['repo']['outstanding'])
        days=l['market']['days']; last=days[-1]
        for k in ('ruonia','yield_2y','yield_10y','usd','stock_index'):
            self.assertAlmostEqual(last[k],getattr(n,k))
        self.assertAlmostEqual(last['corporate_index'],n.corp_index)
        self.assertAlmostEqual(last['government_index'],n.bond_index)
        self.assertAlmostEqual(n.stock_index,sum(w*x for w,x in zip(WEIGHTS,n.sector_indices)))
        self.assertEqual(len(days),len(trading_days(0)))
        self.assertTrue(all(d['origin']=='SIMULATED' for d in days))
    def test_ratings(self):
        ys=list(grade_yields(15,4).values()); self.assertEqual(ys,sorted(ys)); self.assertEqual(len(ys),6)
    def test_isolated_games(self):
        a=start(1); b=start(2); before=encode(b)
        for i in range(12): a,_=advance(a,npc(a,'cb'),npc(a,'fin'))
        self.assertEqual(encode(b),before)
if __name__=='__main__': unittest.main()
