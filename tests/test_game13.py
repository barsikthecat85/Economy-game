import unittest,math,random,json
from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch
from economy.calendar_lab import START,CBAction,FinAction
from economy.core import Fin
from economy.authority12 import Order
from economy.game12_fx import FXSession
from economy.game13 import AgentSession,NEW_TOOLS,VERSION
from economy.settlement13 import Settlement,ACTORS
from economy.agents13 import Agents
from economy.market_engine import SECTORS
from economy.research import accounting
from economy.briefing12 import briefing

class SettlementTests(unittest.TestCase):
    def test_prefunding_payment_and_monthly_credit(self):
        x=AgentSession.create(4);old=x.state
        x.step(orders=(Order('fin','auction2',.08),))
        while x.orders[0]['status']=='PENDING':x.step()
        gross=x.settlement.gross
        self.assertGreater(gross,0)
        self.assertAlmostEqual(x.settlement.cash,2-gross)
        self.assertAlmostEqual(x.state.debt,old.debt)
        self.assertAlmostEqual(x.settlement.escrow,gross)
        x.step(orders=(Order('fin','budget_payment',.05),))
        paid=x.settlement.prepaid
        self.assertGreater(paid,0)
        self.assertAlmostEqual(x.settlement.escrow+paid,gross)
        while x.state.turn==0:x.step()
        n,l=x.closed_months[-1];accounting(old,n,l)
        z=l['settlement']
        self.assertAlmostEqual(z['daily_auction_gross'],gross)
        self.assertAlmostEqual(z['budget_prepaid'],paid)
        self.assertAlmostEqual(z['daily_auction_gross']+z['residual_auction_gross'],l['fiscal']['gross_issuance'])
        self.assertEqual(x.settlement.gross,0)
        self.assertTrue(all(c.lot_index>=0 for c in x.settlement.claims))
        self.assertAlmostEqual(sum(c.principal for c in x.settlement.claims),gross)
        # First coupon enters the portfolio at the next monthly close.
        while x.state.turn<2:x.step()
        self.assertGreaterEqual(x.settlement.total_coupon,0)
        x.settlement.check(x.capitalization.quantities)
    def test_secondary_conserves_cash_and_shares(self):
        x=AgentSession.create(9);m=x.settlement
        cash=m.cash;qty=m.quantities()
        desired={k:{'equities':1. if k=='banks' else 0.} for k in ACTORS}
        price=dict(zip(SECTORS,x.state.sector_indices))
        traded=0
        for i in range(10):traded+=m.secondary(START+timedelta(days=i),price,desired,random.Random(i))
        self.assertGreater(traded,0)
        self.assertAlmostEqual(m.cash,cash)
        for a,b in zip(m.quantities(),qty):self.assertAlmostEqual(a,b)
        name=sorted(x.listed)[0];q=m.quantity(name)
        self.assertGreater(q,0)
        self.assertAlmostEqual(m.delist(name,START),q)
        self.assertEqual(m.quantity(name),0)
        self.assertAlmostEqual(m.cash,cash)
        self.assertAlmostEqual(m.delist(name,START),0)
    def test_private_recap_is_finite_equity_purchase(self):
        x=AgentSession.create(8,'credit_crisis');m=x.settlement
        b=replace(x.state.banks[0],equity=.04*x.state.banks[0].rwa,status='resolution')
        cash=m.cash;q=m.quantities()[-1];a=m.private_recap(START,b,.1,100)
        self.assertGreater(a,0);self.assertAlmostEqual(m.cash,cash-a)
        self.assertAlmostEqual(m.quantities()[-1]-q,a/100)
        self.assertEqual(m.private_recap(START,replace(b,status='failed'),.1,100),0)
        m.check(m.quantities())
    def test_primary_ownership(self):
        x=AgentSession.create(9);m=x.settlement;name=sorted(x.listed)[0];q=m.quantity(name)
        m.primary(name,.05,100)
        self.assertAlmostEqual(m.quantity(name)-q,.0005)
        self.assertAlmostEqual(m.cash,1.95)
        m.check(m.quantities())

class AgentTests(unittest.TestCase):
    def test_roles_and_help(self):
        x=AgentSession.create();before=x.view()
        with self.assertRaises(ValueError):x.step(orders=(Order('cb','auction2',.05),))
        self.assertEqual(x.view(),before)
        with self.assertRaises(ValueError):FXSession.create().step(orders=(Order('fin','auction2',.05),))
        h=before['context_help']
        self.assertTrue(set(NEW_TOOLS)<=set(h['actions']))
        self.assertTrue(set(before['settlement'])|set(before['agents'])<=set(h['metrics']))
        for role in ('cb','fin'):
            html=briefing(x,role)
            for k,t in NEW_TOOLS.items():
                if t.role==role:self.assertIn(t.label,html)
            self.assertIn('Портфели инвесторов',html)
            self.assertIn('Сообщения агентов',html)
    def test_agents_use_only_released_data(self):
        a,b=Agents(),Agents()
        future={'kind':'cpi_yoy','value':99,'due':START+timedelta(days=7)}
        a.observe(1,START,[future],14,50,50,False)
        b.observe(1,START,[],14,50,50,False)
        self.assertEqual(a.positions,b.positions)
        self.assertNotEqual(a.positions['board_hawks']['preferred_rate'],a.positions['board_doves']['preferred_rate'])
        self.assertNotIn('positions',a.view())
        self.assertNotIn('preferred_rate',json.dumps(a.view()))
        a.observe(1,START+timedelta(days=7),[future],14,50,50,False)
        self.assertEqual(a.positions['government']['observed_cpi'],99)
    def test_independent_approval_and_voting(self):
        x=AgentSession.create();a=x.agents
        a.observe(1,START,[],14,50,50,False)
        rate,b=a.board(x.state,13,random.Random(1))
        self.assertEqual(b['for']+b['against'],15)
        self.assertEqual(b['approved'],b['for']>=8)
        self.assertEqual(rate,13 if b['approved'] else x.state.rate)
        approved,r=a.fiscal(x.state,Fin(spending_adjustment=.1),random.Random(2))
        self.assertTrue(r['required'])
        self.assertEqual(approved,len(r['stages'])==4 and all(s['passed'] for s in r['stages']))
        self.assertEqual([s['stage'] for s in r['stages']],['government','duma','federation_council','president_signature'][:len(r['stages'])])
    def test_replay_and_severe_crisis(self):
        a,b=AgentSession.create(4),AgentSession.create(4)
        orders=(Order('fin','auction10',.05),Order('cb','cb_fx',-.15))
        with patch('economy.escalation12.DAILY_HAZARD',1.):
            self.assertEqual(a.step(orders=orders),b.step(orders=orders))
        self.assertTrue(a.crisis());self.assertEqual(a.day,START+timedelta(days=1))
        for _ in range(40):
            self.assertEqual(a.step(),b.step())
            self.assertEqual(a.state,b.state)
        self.assertTrue(a.agents.journal)
        self.assertNotIn('duration',a.view()['external_crisis'])
        self.assertAlmostEqual(a.fx_book.cb_fx+a.fx_book.fin_fx+a.fx_book.bank_fx,58.)
        a.settlement.check(a.capitalization.quantities)
        self.assertEqual(a.closed_months[-1][1]['version'],VERSION)
    def test_full_campaign(self):
        from economy.research13 import run_campaign
        r=run_campaign(1000,'baseline')
        self.assertEqual(r['months'],49)
        self.assertGreater(r['ofz_issued'],0)
        self.assertGreater(r['actor_messages'],0)
