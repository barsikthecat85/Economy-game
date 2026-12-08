import unittest, random, math
from dataclasses import replace
from economy.core import start,advance,CB,Fin,npc,encode,decode
from economy.external import External, external_step, trade
from economy.institutions import Institutions, board_vote, fiscal_approval, political_update
from economy.session import Session

class ConstantRandom:
    def __init__(self,x): self.x=x
    def random(self): return self.x
    def gauss(self,mean,sigma): return mean

class InstitutionsTests(unittest.TestCase):
    def test_board_majority(self):
        s=start()
        r,b=board_vote(s,15,ConstantRandom(0))
        self.assertEqual((r,b['for'],b['against']),(15,15,0))
        r,b=board_vote(s,25,ConstantRandom(.999))
        self.assertEqual((r,b['for'],b['approved']),(s.rate,1,False))
    def test_fiscal_stages(self):
        s=start()
        ok,b=fiscal_approval(s,Fin(vat_delta=1),ConstantRandom(0))
        self.assertTrue(ok)
        self.assertEqual([x['stage'] for x in b['stages']],['government','duma','federation_council','president_signature'])
        ok,b=fiscal_approval(s,Fin(vat_delta=1),ConstantRandom(.999))
        self.assertFalse(ok); self.assertEqual(len(b['stages']),1)
        self.assertTrue(fiscal_approval(s,Fin(),ConstantRandom(.999))[0])
    def test_rejected_proposal_not_effective(self):
        for seed in range(50):
            s=start(seed); n,l=advance(s,CB(14),Fin(vat_delta=2))
            if not l['politics']['fiscal_bill']['approved']:
                self.assertEqual(n.tax_policy.vat,22); self.assertIsNone(n.pending_reform); return
        self.fail('expected a rejected proposal in seed sample')
    def test_external_replay_and_bounds(self):
        a,b=start(17),start(17)
        for _ in range(49):
            a,la=advance(a,CB(10),Fin(vat_delta=-1))
            b,lb=advance(b,CB(24),Fin(vat_delta=2))
            self.assertEqual((a.external,a.war,a.sanctions,a.oil),(b.external,b.war,b.sanctions,b.oil))
            self.assertIn(a.external.phase,('active','talks','ceasefire','settlement'))
            self.assertTrue(all(0<=x<=1 for x in (a.war,a.sanctions,a.external.progress,a.external.payment_friction)))
            self.assertEqual(a,decode(encode(a)))
    def test_trade_accounting(self):
        s=start()
        for _ in range(49):
            n,l=advance(s,npc(s,'cb'),npc(s,'fin')); t=l['external']['trade']
            self.assertAlmostEqual(t['goods_balance'],t['exports']-t['imports'])
            self.assertAlmostEqual(t['current_account_proxy'],t['goods_balance']+t['services_balance']+t['income_balance'])
            self.assertAlmostEqual(n.export_receivables,s.export_receivables+t['deferred_exports']-t['receivables_recovered'])
            self.assertAlmostEqual(t['cash_exports'],t['exports']-t['deferred_exports']+t['receivables_recovered'])
            self.assertAlmostEqual(sum(x['exports'] for x in t['partners_assumed'].values()),t['exports'])
            self.assertAlmostEqual(l['deficit']+s.arrears,l['net_issuance']+l['fund_draw']+l['cash_used']+l['arrears']-l['surplus_to_cash'])
            self.assertGreaterEqual(n.export_receivables,0); s=n
    def test_sanctions_channels(self):
        e=External()
        base=trade(e,60,83.2502,1,0)
        worse=trade(replace(e,energy=.95,payment_friction=.9,technology=.95),60,83.2502,1,0)
        self.assertLess(worse['exports'],base['exports'])
        self.assertLess(worse['imports'],base['imports'])
        self.assertLess(worse['cash_exports']/worse['exports'],base['cash_exports']/base['exports'])
    def test_ceasefire_not_automatic_relief(self):
        e=External(phase='ceasefire',progress=.75)
        for seed in range(20):
            n,war,sanctions,oil,events=external_step(e,.65,60,random.Random(seed))
            self.assertGreaterEqual(sanctions,.65-1e-12)
    def test_office_procedure(self):
        s=start(); i=replace(s.institutions,cb_warning_months=3,fin_warning_months=3)
        s=replace(s,institutions=i,political_cb=0,political_fin=0)
        n=replace(s,inflation=20,arrears=2)
        board={'approved':True}; bill={'approved':True}; fiscal={'recap_actual':0}
        inst,c,f,e=political_update(s,n,fiscal,board,bill,ConstantRandom(0))
        self.assertTrue(inst.cb_resignation_pending); self.assertFalse(inst.cb_departed)
        self.assertTrue(inst.fin_departed)
        s=replace(s,institutions=inst)
        inst,c,f,e=political_update(s,n,fiscal,board,bill,ConstantRandom(0))
        self.assertTrue(inst.cb_departed)
        self.assertTrue(any(x.get('procedure','').startswith('voluntary resignation') for x in e))
    def test_coop_departure_and_solo_end(self):
        game=Session.create('cooperative','a','cb'); game.join('b','fin')
        game.state=replace(game.state,institutions=replace(game.state.institutions,cb_departed=True))
        with self.assertRaises(ValueError): game.submit('a','cb',0,CB(14))
        self.assertIsNotNone(game.submit('b','fin',0,Fin()))
        self.assertEqual(game.state.turn,1)
        solo=Session.create('solo','a','cb')
        solo.state=replace(solo.state,institutions=replace(solo.state.institutions,cb_departed=True))
        with self.assertRaises(ValueError): solo.submit('a','cb',0,CB(14))
if __name__=='__main__': unittest.main()
