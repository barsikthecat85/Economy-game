import unittest
from economy.headquarters15 import Headquarters,released_reports,chart
from economy.game14 import AdvisorSession

class HeadquartersTest(unittest.TestCase):
    def form(self,h,**kwargs):
        return {k:[str(v)] for k,v in dict(token=h.token,revision=h.revision,**kwargs).items()}
    def test_roles_and_orders(self):
        for role,kind in [('cb','guidance'),('fin','debt_mix')]:
            h=Headquarters(role);date=h.session.day
            p=h.page()
            self.assertIn('ⓘ',p)
            self.assertIn('value="'+kind+'"',p)
            forbidden='debt_mix' if role=='cb' else 'guidance'
            self.assertNotIn('value="'+forbidden+'"',p)
            h.submit(self.form(h,kind0=kind,amount0=.1))
            self.assertGreater(h.session.day,date)
            self.assertEqual(h.session.orders[0]['kind'],kind)
            self.assertEqual(h.revision,1)
            self.assertIn('Журнал решений',h.page())
    def test_invalid_is_atomic(self):
        h=Headquarters('cb');before=h.session.view()
        for fields in [dict(kind0='auction2',amount0=.01),dict(kind0='repo7',amount0='nan'),dict(kind0='forecast_cb',target0='fiscal'),dict(kind0='investigate_cb',target0='unknown')]:
            with self.assertRaises(ValueError):h.submit(self.form(h,**fields))
            self.assertEqual(h.session.view(),before)
            self.assertEqual(h.revision,0)
        f=self.form(h);h.submit(f)
        with self.assertRaises(ValueError):h.submit(f)
    def test_public_report_gate(self):
        h=Headquarters('fin')
        self.assertEqual(released_reports(h.session,h.session.view()),{})
        for _ in range(20):
            h.submit(self.form(h))
            v=h.session.view();report=released_reports(h.session,v)
            if 'period' in report:
                self.assertIn(report['period'],[p['period'] for p in v['publications'] if p['kind']=='bank_capital_ratio'])
                self.assertNotIn('floating',report['firms'][0])
                self.assertNotIn('distressed_months',report['banks'][0])
                break
        else:self.fail('no public report')
    def test_secret_fields_and_chart(self):
        h=Headquarters('cb')
        p=h.page()
        for bad in ('policy_pending','foreign_signal','private_recap_attempted_turn','trend_weight','seed-derived','latent'):
            self.assertNotIn(bad,p)
        c=chart([dict(date='2026-12-08',usd=80,stock_index=100,yield_10y=14),dict(date='2026-12-09',usd=82,stock_index=101,yield_10y=15)])
        self.assertEqual(c.count('stroke="#56c4eb"'),2)
        self.assertEqual(c.count('stroke-dasharray="7 4"'),2)
    def test_crisis_step(self):
        from datetime import timedelta
        x=AdvisorSession.create()
        x.crisis_until=x.day+timedelta(days=3)
        h=Headquarters('cb',x);d=x.day
        self.assertIn('Ежедневный кризисный режим',h.page())
        h.submit(self.form(h))
        self.assertEqual(h.session.day,d+timedelta(days=1))
