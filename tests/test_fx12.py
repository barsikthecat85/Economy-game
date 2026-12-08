import unittest,math
from datetime import timedelta
from unittest.mock import patch
from economy.calendar_lab import START,END
from economy.game12_fx import FXSession,FXLab,FX_TOOLS,VERSION
from economy.game12 import AuthoritySession
from economy.authority12 import Order
from economy.fx12 import FXBook
from economy.facilities12 import Facilities
from economy.escalation12 import Escalation,DAILY_HAZARD
from economy.research import accounting

class FXTests(unittest.TestCase):
    def test_settlement_and_limits(self):
        f=Facilities(1.);b=FXBook()
        qty,impact=b.trade('cb',-1,80,f,START,.5)
        self.assertEqual(qty,-1);self.assertLess(impact,0)
        self.assertAlmostEqual(f.cash,.92);self.assertEqual(b.cb_fx,39)
        self.assertAlmostEqual(b.cb_rub_issued,-.08)
        qty,impact=b.trade('fin',.5,80,f,START,.5)
        self.assertEqual(qty,.5);self.assertGreater(impact,0)
        self.assertAlmostEqual(f.cash,.96);self.assertAlmostEqual(b.fin_rub,.16)
        self.assertAlmostEqual(b.cb_fx+b.fin_fx+b.bank_fx,58.)
        self.assertAlmostEqual(f.cash+b.fin_rub-b.cb_rub_issued,1.2)
        b.cb_fx=0
        self.assertEqual(b.trade('cb',-1,80,f,START,.5),(0.,0.))
        f.cash=f.reserve_floor
        self.assertEqual(b.trade('fin',-.5,80,f,START,.5),(0.,0.))
    def test_orders_role_delay_and_help(self):
        x=FXSession.create(4);before=x.view()
        with self.assertRaises(ValueError):x.step(orders=(Order('fin','cb_fx',-.5),))
        self.assertEqual(x.view(),before)
        x.step(orders=(Order('cb','cb_fx',-.5),Order('fin','fin_fx',-.25)))
        self.assertEqual(x.orders[0]['status'],'EXECUTED')
        self.assertEqual(x.orders[1]['status'],'PENDING')
        self.assertEqual(x.day,START+timedelta(days=3))
        x.step()
        self.assertEqual(x.orders[1]['status'],'EXECUTED')
        self.assertAlmostEqual(x.fx_book.cb_fx,39.5);self.assertAlmostEqual(x.fx_book.fin_fx,2.75)
        h=x.view()['context_help']
        self.assertTrue(set(FX_TOOLS)<=set(h['actions']))
        self.assertTrue(set(x.view()['fx'])<=set(h['metrics']))
        self.assertTrue(set(x.view()['external_crisis'])<=set(h['metrics']))
    def test_previous_version_unchanged(self):
        x=AuthoritySession.create(4)
        with self.assertRaises(ValueError):x.step(orders=(Order('cb','cb_fx',.5),))
    def test_hazard_determinism_and_frequency(self):
        count=0
        for seed in range(100):
            a=Escalation()
            for i in range((END-START).days):
                if a.update(seed,START+timedelta(days=i))=='onset':count+=1;break
        self.assertGreater(count,0);self.assertLess(count,60)
        self.assertGreater(DAILY_HAZARD,0)
    def test_crisis_interrupt_and_public_information(self):
        x=FXSession.create(4)
        with patch('economy.escalation12.DAILY_HAZARD',1.):
            x.step()
        self.assertEqual(x.day,START+timedelta(days=1));self.assertTrue(x.crisis())
        self.assertNotIn('end',x.view()['external_crisis'])
        self.assertNotIn('duration',x.view()['external_crisis'])
        self.assertTrue(any(p['kind']=='external_crisis_notice' for p in x.view()['publications']))
        old=x.state
        while x.state.turn<1:x.step()
        n,l=x.closed_months[-1];accounting(old,n,l)
        self.assertGreater(l['severe_conflict_days'],0)
        self.assertTrue(any(e['type']=='severe_external_crisis' for e in l['events']))
        self.assertEqual(l['version'],VERSION)
    def test_monthly_cash_and_replay(self):
        a=FXSession.create(5);b=FXSession.create(5);old=a.state
        orders=(Order('cb','cb_fx',-.5),Order('fin','fin_fx',.2))
        self.assertEqual(a.step(orders=orders),b.step(orders=orders))
        while a.state.turn<1:self.assertEqual(a.step(),b.step())
        n,l=a.closed_months[-1];accounting(old,n,l)
        z=l['authority'];cash=z['facility_cash_open']+z['monthly_liquidity_residual']
        for t in z['facility_transactions']:
            if t['kind']=='fx_trade':cash+=t['rub_trn']
        self.assertAlmostEqual(cash,z['facility_cash_close'])
        self.assertAlmostEqual(a.fx_book.cb_fx+a.fx_book.fin_fx+a.fx_book.bank_fx,58.)

    def test_full_campaign_with_severe_crisis_and_fx(self):
        from economy.briefing12 import briefing
        x=FXSession.create(4);old=x.state
        # Forced onset only in this test, normal deterministic hazard elsewhere.
        with patch('economy.escalation12.DAILY_HAZARD',1.):
            x.step(orders=(Order('cb','cb_fx',-.25),Order('fin','fin_fx',-.1)))
        self.assertIn('Валютная интервенция ЦБ',briefing(x,'cb'))
        self.assertIn('Валютная операция Минфина',briefing(x,'fin'))
        self.assertIn('Масштабная эскалация',briefing(x,'cb'))
        while not x.finished():x.step()
        self.assertEqual(len(x.closed_months),49)
        self.assertGreaterEqual(x.daily_steps,89)
        self.assertFalse(x.escalation.active(x.day))
        self.assertEqual(sum(l['severe_conflict_days'] for _,l in x.closed_months),x.escalation.duration)
        for n,l in x.closed_months:
            accounting(old,n,l);old=n
            z=l['authority'];cash=z['facility_cash_open']+z['monthly_liquidity_residual']
            for t in z['facility_transactions']:
                if t['kind']=='fx_trade':cash+=t['rub_trn']
            self.assertAlmostEqual(cash,z['facility_cash_close'])
            self.assertEqual(l['repo']['new'],0)
        self.assertAlmostEqual(x.fx_book.cb_fx+x.fx_book.fin_fx+x.fx_book.bank_fx,58.)
