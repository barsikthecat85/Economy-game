import os, unittest, secrets
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from economy.server import build_app
from economy.persistence import DB,state
from economy.core import CB,Fin,advance

DSN=os.getenv('ECONOMY_TEST_DATABASE_URL')
P='/economy/api'
H={'X-Economy-Action':'1'}

@unittest.skipUnless(DSN,'requires isolated PostgreSQL test DB')
class PersistentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db=DB(DSN); cls.db.init()
    def setUp(self):
        with self.db.tx() as c:
            c.execute('TRUNCATE eg_users,eg_sessions,eg_games,eg_players,eg_decisions,eg_turns,eg_contests,eg_auth_limits CASCADE')
        self.app=build_app(DSN,secure=False)
        self.a=self.account('alice'); self.b=self.account('bob')
    def account(self,login):
        a=TestClient(self.app)
        r=a.post(P+'/register',json={'login':login,'password':'a-strong-password'},headers=H)
        self.assertEqual(r.status_code,201,r.text)
        self.assertIn('Path=/economy/',r.headers['set-cookie'])
        self.assertIn('HttpOnly',r.headers['set-cookie'])
        return a
    def create(self,mode='solo',role='cb'):
        r=self.a.post(P+'/games',json={'mode':mode,'role':role,'name':'Кампания'},headers=H)
        self.assertEqual(r.status_code,201,r.text)
        return r.json()
    def join(self,g):
        r=self.b.post(P+'/join',json={'invite':g['invite']},headers=H)
        self.assertEqual(r.status_code,201,r.text)
        return r.json()
    def move(self,a,g,values):
        return a.post(P+'/games/'+g['id']+'/decision',json={'turn':g['turn'],'values':values},headers=H)
    def get(self,a,g):
        r=a.get(P+'/games/'+g['id']); self.assertEqual(r.status_code,200,r.text); return r.json()
    def test_auth_restart_logout(self):
        g=self.create()
        n=self.move(self.a,g,{'rate':14}); self.assertEqual(n.status_code,200,n.text)
        fresh=TestClient(build_app(DSN,secure=False))
        self.assertEqual(fresh.get(P+'/games').status_code,401)
        self.assertEqual(fresh.post(P+'/login',headers=H,json={'login':'alice','password':'wrong-password'}).status_code,401)
        self.assertEqual(fresh.post(P+'/login',headers=H,json={'login':'alice','password':'a-strong-password'}).status_code,200)
        self.assertEqual(self.get(fresh,g)['turn'],1)
        self.assertEqual(fresh.post(P+'/logout',headers=H).status_code,204)
        self.assertEqual(fresh.get(P+'/me').status_code,401)
    def test_isolation_and_validation(self):
        g=self.create()
        self.assertEqual(self.b.get(P+'/games').json()['games'],[])
        self.assertEqual(self.b.get(P+'/games/'+g['id']).status_code,404)
        self.assertEqual(self.move(self.b,g,{'rate':14}).status_code,404)
        self.assertEqual(self.move(self.a,g,{'vat_delta':1}).status_code,422)
        self.assertEqual(self.a.post(P+'/games/'+g['id']+'/decision',json={'turn':0,'values':{'rate':14}}).status_code,403)
        self.assertEqual(self.a.post(P+'/games/'+g['id']+'/decision',json={'turn':0,'values':{'rate':14}},headers={**H,'Sec-Fetch-Site':'cross-site'}).status_code,403)
        self.assertNotIn('seed',g['state'])
    def test_coop_barrier_and_atomicity(self):
        g=self.create('cooperative')
        self.assertTrue(g['waiting_for_partner'])
        self.assertEqual(self.move(self.a,g,{'rate':14}).status_code,409)
        b=self.join(g)
        self.assertEqual(b['role'],'fin')
        self.assertEqual(self.b.post(P+'/join',json={'invite':g['invite']},headers=H).status_code,404)
        r=self.move(self.a,g,{'rate':15}); self.assertEqual(r.status_code,200,r.text)
        self.assertTrue(r.json()['submitted']); self.assertEqual(r.json()['turn'],0)
        hidden=self.get(self.b,b); self.assertFalse(hidden['submitted']); self.assertEqual(hidden['journal'],[])
        self.assertEqual(self.move(self.a,g,{'rate':16}).status_code,409)
        r=self.move(self.b,b,{'vat_delta':1}); self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['turn'],1)
        self.assertEqual(self.get(self.a,g)['journal'][0]['decisions']['cb']['rate'],15)
        with self.db.tx() as c:
            row=c.execute('SELECT initial_state FROM eg_games WHERE id=%s',(g['id'],)).fetchone()
            expected,_=advance(state(row['initial_state']),CB(15),Fin(vat_delta=1))
            self.assertEqual(r.json()['state']['inflation'],expected.inflation)
            self.assertEqual(c.execute('SELECT count(*) AS n FROM eg_turns').fetchone()['n'],1)
    def test_concurrent_duplicate(self):
        g=self.create()
        # Separate HTTP clients simulate concurrent workers with same login session.
        clients=[TestClient(self.app,cookies=dict(self.a.cookies)) for _ in range(2)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes=list(pool.map(lambda a:self.move(a,g,{'rate':14}).status_code,clients))
        self.assertEqual(sorted(codes),[200,409])
        self.assertEqual(self.get(self.a,g)['turn'],1)
    def test_competition(self):
        g=self.create('competition'); b=self.join(g)
        self.assertNotEqual(g['id'],b['id']); self.assertEqual(g['role'],b['role'])
        self.assertEqual(self.b.post(P+'/join',json={'invite':g['invite']},headers=H).status_code,409)
        ra=self.move(self.a,g,{'rate':10}); rb=self.move(self.b,b,{'rate':20})
        self.assertEqual(ra.status_code,200,ra.text); self.assertEqual(rb.status_code,200,rb.text)
        self.assertEqual(ra.json()['state']['external'],rb.json()['state']['external'])
        self.assertEqual(ra.json()['state']['oil'],rb.json()['state']['oil'])
        self.assertEqual(self.a.get(P+'/games/'+g['id']+'/results').status_code,409)
        self.assertEqual(self.a.delete(P+'/games/'+g['id'],headers=H).status_code,409)
        # Finish both entries by advancing real engine until completion or departure.
        for client,game in ((self.a,ra.json()),(self.b,rb.json())):
            while not game['ended']:
                r=self.move(client,game,{'rate':14})
                self.assertEqual(r.status_code,200,r.text); game=r.json()
        results=self.a.get(P+'/games/'+g['id']+'/results').json()['results']
        self.assertEqual({x['login'] for x in results},{'alice','bob'})
    def test_prefix(self):
        self.assertEqual(self.a.get('/economy/').status_code,200)
        self.assertEqual(self.a.get('/economy/assets/app.js').status_code,200)
        self.assertEqual(self.a.get('/api/games').status_code,404)
        self.assertEqual(self.a.get('/economy/healthz').json()['storage'],'postgresql')
