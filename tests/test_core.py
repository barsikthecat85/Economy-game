import unittest, math
from dataclasses import replace
from economy.core import *
from economy.session import Session

class Core(unittest.TestCase):
    def test_roundtrip(self): self.assertEqual(start(),decode(encode(start())))
    def test_replay(self):
        a=start(); b=start()
        for _ in range(24):
            a,la=advance(a,npc(a,'cb'),npc(a,'fin')); b,lb=advance(b,npc(b,'cb'),npc(b,'fin'))
            self.assertEqual((a,la),(b,lb))
    def test_validation(self):
        for rate in [float('nan'),float('inf'),True,0,40]:
            with self.assertRaises(ValueError): advance(start(),CB(rate),Fin())
    def test_budget_identity_and_bounds(self):
        for seed in range(30):
            s=start(seed)
            for i in range(49):
                n,l=advance(s,npc(s,'cb'),npc(s,'fin'))
                self.assertAlmostEqual(l['deficit']+s.arrears,l['fund_draw']+l['net_issuance']+l['cash_used']+l['arrears']-l['surplus_to_cash'])
                self.assertAlmostEqual(n.debt-s.debt,l['net_issuance']); self.assertAlmostEqual(s.fund-n.fund,l['fund_draw'])
                self.assertGreaterEqual(n.bank_capital,0); self.assertGreaterEqual(n.cash,0); self.assertGreaterEqual(n.fund,0)
                self.assertTrue(math.isfinite(n.usd)); self.assertGreater(n.usd,0); self.assertGreaterEqual(n.cumulative_credit_loss,s.cumulative_credit_loss)
                s=n
    def test_default_cascade(self):
        s=start(); f=replace(s.firms[-1],cash=0,ebitda=.001,debt=3,status='technical',missed=.1)
        s=replace(s,firms=(f,)); n,l=advance(s,CB(14),Fin())
        self.assertEqual(n.firms[0].status,'default'); self.assertGreater(l['bank_loss'],0); self.assertGreater(l['bond_loss'],0)
        n,l2=advance(n,CB(14),Fin()); self.assertEqual(l2['bank_loss'],0)
        self.assertEqual(l2['bond_loss'],0)
    def test_lag(self):
        s=start(); n,l=advance(s,CB(15),Fin()); self.assertEqual(n.rate_lag[-1],15 if l['politics']['board']['approved'] else s.rate); self.assertEqual(n.rate_lag[0],14)
    def test_solo(self):
        s=Session.create('solo','alice','cb'); self.assertIsNotNone(s.submit('alice','cb',0,CB(14))); self.assertEqual(s.state.turn,1)
    def test_coop_barrier(self):
        s=Session.create('cooperative','alice','cb'); s.join('bob','fin')
        self.assertIsNone(s.submit('alice','cb',0,CB(14))); self.assertEqual(s.state.turn,0)
        with self.assertRaises(ValueError): s.submit('alice','fin',0,Fin())
        with self.assertRaises(ValueError): s.submit('alice','cb',0,CB(14))
        self.assertIsNotNone(s.submit('bob','fin',0,Fin())); self.assertEqual(s.state.turn,1)
        with self.assertRaises(ValueError): s.submit('bob','fin',0,Fin())
    def test_coop_order(self):
        a=Session.create('cooperative','a','cb'); b=Session.create('cooperative','a','cb')
        for s in (a,b): s.join('b','fin')
        a.submit('a','cb',0,CB(14)); a.submit('b','fin',0,Fin()); b.submit('b','fin',0,Fin()); b.submit('a','cb',0,CB(14)); self.assertEqual(a.state,b.state)
if __name__=='__main__': unittest.main()
