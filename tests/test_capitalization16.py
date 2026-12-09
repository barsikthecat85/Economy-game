import unittest
from economy.capitalization16 import Snapshot,snapshot,bridge
from economy.game14 import AdvisorSession
from economy.market_engine import SECTORS

class Capitalization16Test(unittest.TestCase):
    def test_pure_price_quantity_denominator(self):
        n=len(SECTORS)
        a=Snapshot((100.,)*n,(.5,)*n,1000.)
        b=Snapshot((120.,)*n,(.6,)*n,1100.)
        result=bridge(a,b)
        self.assertAlmostEqual(result['components_trn']['price_trn'],10*n)
        self.assertAlmostEqual(result['components_trn']['quantity_trn'],10*n)
        self.assertAlmostEqual(result['components_trn']['interaction_trn'],2*n)
        self.assertLess(result['components_pp']['gdp_denominator_pp'],0)
        self.assertAlmostEqual(sum(result['components_pp'].values()),b.ratio-a.ratio)
    def test_delisting_and_unchanged(self):
        n=len(SECTORS)
        a=Snapshot((100.,)*n,(.5,)*n,1000.)
        b=Snapshot((100.,)*n,(0.,)+(.5,)*(n-1),1000.)
        self.assertAlmostEqual(bridge(a,b)['components_trn']['quantity_trn'],-50)
        self.assertTrue(all(v==0 for v in bridge(a,a)['components_pp'].values()))
    def test_live_identity(self):
        for scenario in ('baseline','credit_crisis'):
            x=AdvisorSession.create(1000,scenario);a=snapshot(x)
            for _ in range(20):
                x.step()
                if x.closed_months:break
            self.assertTrue(x.closed_months)
            x.settlement.check(x.capitalization.quantities)
            b=snapshot(x)
            z=bridge(a,b)
            self.assertAlmostEqual(sum(z['components_pp'].values()),b.ratio-a.ratio)
    def test_invalid_inputs(self):
        n=len(SECTORS)
        for prices,quantities,gdp in [((0.,)*n,(.5,)*n,100.),((100.,)*n,(-1.,)*n,100.),((100.,)*n,(.5,)*n,0.)]:
            with self.assertRaises(ValueError):Snapshot(prices,quantities,gdp)
