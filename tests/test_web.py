import unittest
from fastapi.testclient import TestClient
from economy.web import create_app
from economy.session import Session
from economy.core import CB,Fin

ACTION={'X-Economy-Action':'1'}

class WebTests(unittest.TestCase):
    def setUp(self):
        self.app=create_app()
        self.a=TestClient(self.app)
        self.b=TestClient(self.app)

    def create(self,client=None,role='cb',seed=42,name='Тест'):
        client=client or self.a
        r=client.post('/api/games',json={'role':role,'seed':seed,'name':name},headers=ACTION)
        self.assertEqual(r.status_code,201,r.text)
        return r.json()

    def move(self,g,values,client=None):
        return (client or self.a).post('/api/games/'+g['id']+'/decision',json={'turn':g['turn'],'values':values},headers=ACTION)

    def test_assets_and_headers(self):
        r=self.a.get('/')
        self.assertEqual(r.status_code,200)
        self.assertIn('Economy Game',r.text)
        self.assertIn("script-src 'self'",r.headers['content-security-policy'])
        self.assertEqual(r.headers['cache-control'],'no-store')
        for path in ('/assets/app.js','/assets/style.css','/healthz'):
            self.assertEqual(self.a.get(path).status_code,200)

    def test_exact_engine_cb(self):
        g=self.create()
        s=Session.create('solo','test','cb',42)
        ledger=s.submit('test','cb',0,CB(14,0.2,0))
        r=self.move(g,{'rate':14,'liquidity':.2,'prudential':0})
        self.assertEqual(r.status_code,200,r.text); d=r.json()
        self.assertEqual(d['turn'],1)
        for k in ('rate','inflation','debt','stock_index','gdp_growth','fund'):
            self.assertEqual(d['state'][k],getattr(s.state,k))
        self.assertEqual(d['latest']['deficit'],ledger['deficit'])
        self.assertEqual(d['latest']['market']['days'],ledger['market']['days'])
        self.assertEqual(len(d['journal']),1)
        self.assertNotIn('seed',d['state'])
        self.assertEqual(self.a.get('/api/games/'+g['id']).json(),d)

    def test_exact_engine_fin(self):
        g=self.create(role='fin',seed=17)
        session=Session.create('solo','test','fin',17)
        session.submit('test','fin',0,Fin(vat_delta=1,recap_budget=.1))
        r=self.move(g,{'vat_delta':1,'recap_budget':.1})
        self.assertEqual(r.status_code,200,r.text)
        d=r.json()
        self.assertEqual(d['state']['debt'],session.state.debt)
        self.assertEqual(d['latest']['politics']['board']['proposal'],session.history[-1]['decisions']['cb'].rate)

    def test_isolation_and_delete(self):
        g=self.create()
        h=self.create(self.b,role='fin')
        self.assertNotEqual(g['id'],h['id'])
        self.assertEqual([x['id'] for x in self.a.get('/api/games').json()['games']],[g['id']])
        for method,path in [('get','/api/games/'+g['id']),('delete','/api/games/'+g['id'])]:
            r=getattr(self.b,method)(path,headers=ACTION)
            self.assertEqual(r.status_code,404)
        self.assertEqual(self.move(g,{'rate':14},self.b).status_code,404)
        self.assertEqual(self.move(g,{'rate':14}).status_code,200)
        self.assertEqual(self.b.get('/api/games/'+h['id']).json()['turn'],0)
        self.assertEqual(self.a.delete('/api/games/'+g['id'],headers=ACTION).status_code,204)
        self.assertEqual(self.a.get('/api/games/'+g['id']).status_code,404)

    def test_multiple_campaigns_same_browser(self):
        g=self.create(seed=1); h=self.create(seed=2)
        self.assertEqual(len(self.a.get('/api/games').json()['games']),2)
        self.assertEqual(self.move(g,{'rate':14}).status_code,200)
        self.assertEqual(self.a.get('/api/games/'+h['id']).json()['turn'],0)

    def test_validation_stale_and_csrf(self):
        self.assertEqual(self.a.post('/api/games',json={'role':'cb'}).status_code,403)
        g=self.create()
        for bad in ({'rate':99},{'rate':14,'vat_delta':2},{},{'rate':'14'},{'rate':True}):
            self.assertEqual(self.move(g,bad).status_code,422,bad)
        self.assertEqual(self.a.post('/api/games/'+g['id']+'/decision',json={'turn':0,'values':{'rate':14}}).status_code,403)
        self.assertEqual(self.move(g,{'rate':14}).status_code,200)
        self.assertEqual(self.move(g,{'rate':14}).status_code,409)
        self.assertEqual(self.a.get('/api/games/'+g['id']).json()['turn'],1)

    def test_store_limit(self):
        client=TestClient(create_app(max_games=1))
        self.create(client)
        self.assertEqual(client.post('/api/games',json={'role':'cb'},headers=ACTION).status_code,503)

    def test_initial_provenance(self):
        g=self.create()
        self.assertIsNone(g['latest'])
        self.assertEqual(g['observed']['rate']['value'],g['state']['rate'])
        self.assertEqual(g['market']['origin'],'SIMULATED')
        self.assertEqual(g['timeline'][0]['period'],'2026-12-08')
        self.assertEqual(g['engine_version'],'0.5.0')
if __name__=='__main__': unittest.main()
