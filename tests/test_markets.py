import unittest
from economy.core import start, advance, CB, Fin, encode
from economy.markets import yield_at, fixed_bond, market_snapshot, auction_report

class MarketTests(unittest.TestCase):
    def test_anchors_and_interpolation(self):
        s=start()
        for t,y in ((1/12,s.ruonia),(2,s.yield_2y),(10,s.yield_10y),(15,s.yield_10y)):
            self.assertAlmostEqual(yield_at(s,t),y)
        self.assertAlmostEqual(yield_at(s,6),(s.yield_2y+s.yield_10y)/2)
    def test_zero_coupon(self):
        q=fixed_bond(0,10,20)
        self.assertAlmostEqual(q.price,1000/1.1**10)
        self.assertAlmostEqual(q.macaulay_years,10)
    def test_price_and_dv01(self):
        q=fixed_bond(12,14,10)
        self.assertGreater(q.price,fixed_bond(12,15,10).price)
        central=(fixed_bond(12,13.99,10).price-fixed_bond(12,14.01,10).price)/2
        self.assertAlmostEqual(q.dv01,central,places=5)
    def test_invalid_inputs(self):
        for n in (True,0,1.5,61):
            with self.assertRaises(ValueError): fixed_bond(12,14,n)
        with self.assertRaises(ValueError): fixed_bond(12,float('nan'),10)
    def test_read_only_and_funding(self):
        s=start(); before=encode(s); m=market_snapshot(s)
        self.assertEqual(encode(s),before); self.assertEqual(m['origin'],'SIMULATED')
        n,l=advance(s,CB(14),Fin())
        self.assertAlmostEqual(auction_report(l)['net_issuance_trn'],n.debt-s.debt)
if __name__=='__main__': unittest.main()
