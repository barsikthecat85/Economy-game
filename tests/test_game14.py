import unittest,random,json
from datetime import timedelta
from economy.calendar_lab import START,CBAction,FinAction
from economy.authority12 import Order
from economy.advisors14 import Desk,DEPARTMENTS,snapshot
from economy.game14 import AdvisorSession,TOOLS14,VERSION
from economy.game13 import AgentSession
from economy.research import accounting
from economy.briefing12 import briefing

class DeskTests(unittest.TestCase):
    def test_vintage_no_future_and_disagreement(self):
        future=dict(kind='cpi_yoy',period='2026-12',due=START+timedelta(days=30),value=50)
        a=snapshot([future],START,14,83,50,50,False)
        b=snapshot([],START,14,83,50,50,False)
        self.assertEqual(a,b)
        desk=Desk()
        self.assertGreater(desk.recommendation('monetary',a)['suggested'],0)
        self.assertLess(desk.recommendation('stability',a)['suggested'],0)
        self.assertLess(desk.recommendation('fiscal',a)['suggested'],0)
        self.assertGreater(desk.recommendation('economy',a)['suggested'],0)
        f=desk.forecast('monetary',a,START,random.Random(1))
        self.assertLessEqual(f['low'],f['point']);self.assertGreaterEqual(f['high'],f['point'])
        desk.score([future],START);self.assertEqual(desk.evaluations,[])
        before=dict(f)
        desk.score([future],future['due'])
        desk.score([future|{'value':1,'due':future['due']+timedelta(days=1)}],future['due']+timedelta(days=1))
        self.assertEqual(f,before);self.assertEqual(len(desk.evaluations),1)
        self.assertAlmostEqual(desk.quality()['monetary']['mae'],abs(f['point']-50))
        self.assertEqual(desk.quality()['stability']['sample'],0)
        self.assertIsNone(desk.quality()['stability']['mae'])
    def test_uncertainty_increases_during_crisis(self):
        a=snapshot([],START,14,83,50,50,False)
        b=snapshot([],START,14,83,50,50,True)
        d=Desk();f=d.forecast('monetary',a,START,random.Random(2));g=d.forecast('monetary',b,START,random.Random(2))
        self.assertGreater(g['high']-g['low'],f['high']-f['low'])
    def test_investigation_no_latent_access(self):
        desk=Desk()
        key='test'
        news=[dict(id=key,title='Слух',body='Не подтверждено',category='information')]
        a=desk.investigate('cb',key,news,START)
        self.assertEqual(a['confidence'],'LOW')
        news.append(dict(id=key+':update',parent_id=key,body='Уточнение'))
        b=desk.investigate('fin',key,news,START)
        self.assertEqual(b['confidence'],'LIMITED')
        self.assertNotIn('magnitude',json.dumps(b))
        self.assertEqual(len(a['evidence']),1)

class SessionTests(unittest.TestCase):
    def test_requests_roles_resources_help(self):
        x=AdvisorSession.create(4);before=x.view()
        self.assertEqual(len(x.desk.forecasts),8)
        for o in (Order('cb','forecast_cb',0,'fiscal'),Order('fin','forecast_cb',0,'monetary'),Order('fin','investigate_fin',0,'unknown')):
            with self.assertRaises(ValueError):x.step(orders=(o,))
            self.assertEqual(x.view(),before)
        key=before['news'][-1]['id']
        x.step(orders=(Order('cb','forecast_cb',0,'monetary'),Order('fin','investigate_fin',0,key)))
        self.assertEqual(x.staff_remaining('cb'),4)
        self.assertEqual(x.orders[0]['status'],'PENDING')
        for _ in range(10):
            if all(o['status']!='PENDING' for o in x.orders):break
            x.step()
        self.assertTrue(any(f['source']=='requested' for f in x.desk.forecasts))
        self.assertTrue(x.desk.investigations)
        self.assertTrue(set(TOOLS14)<=set(x.view()['context_help']['actions']))
        self.assertTrue(set(x.view()['advisors'])<=set(x.view()['context_help']['metrics']))
        for role in ('cb','fin'):
            html=briefing(x,role)
            self.assertIn('Прогнозы департаментов',html)
            for t in TOOLS14.values():
                if t.role==role:self.assertIn(t.label,html)
    def test_advisory_layer_does_not_change_actual_economy(self):
        a=AdvisorSession.create(5);b=AgentSession.create(5)
        for _ in range(75):
            a.step();b.step()
            self.assertEqual(a.state,b.state)
            self.assertEqual(a.settlement,b.settlement)
            self.assertEqual(a.fx_book,b.fx_book)
        self.assertTrue(a.policy_evaluations)
        self.assertEqual(len(a.policy_evaluations)+len(a.policy_pending),len(a.closed_months))
        for p in a.policy_evaluations:
            self.assertEqual(p['origin'],'CONDITIONAL_MODEL_COUNTERFACTUAL')
            for k,ref in p['delta_vs_reference'].items():
                for m,d in ref.items():self.assertAlmostEqual(d,p['actual'][m]-p[k][m])
            self.assertLessEqual(p['available_on'],a.day.isoformat())
        self.assertNotIn('policy_pending',a.view())
        self.assertNotIn('comparison',a.view())
    def test_no_counterfactual_before_release(self):
        x=AdvisorSession.create(3)
        while x.state.turn<1:x.step()
        self.assertEqual(len(x.policy_pending),1)
        self.assertEqual(x.view()['advisors']['policy_evaluations'],[])
        self.assertFalse(any(f['metric']=='cpi_yoy' for f in x.desk.evaluations))
        while not x.policy_evaluations:x.step()
        self.assertEqual(x.policy_evaluations[0]['period'],'2026-12')
    def test_replay_and_full_campaign(self):
        from economy.research14 import run_campaign
        a,b=AdvisorSession.create(4),AdvisorSession.create(4)
        for _ in range(20):self.assertEqual(a.step(),b.step())
        r=run_campaign(1000,'baseline')
        self.assertEqual(r['months'],49);self.assertGreater(r['scored'],250)
        self.assertGreater(r['policy_evaluated'],40)
