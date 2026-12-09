"""Targeted release guards, cache correctness and spectator authorization."""
import unittest,os,json
from unittest.mock import patch
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from psycopg.conninfo import conninfo_to_dict
from fastapi.testclient import TestClient
from economy.storage18 import ResearchDB,Conflict,Unavailable
from economy.saves18 import empty,Campaign,verify_engine,state_digest
from economy.server18 import build_app,COOKIE

DSN=os.getenv('ECONOMY_RESEARCH18_TEST_DSN')
ORIGIN='http://127.0.0.1:8796'
H={'Origin':ORIGIN,'X-Economy-Action':'1'}
def key():return str(uuid4())

@unittest.skipUnless(DSN,'dedicated CI database required')
class Beta19(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg=conninfo_to_dict(DSN)
        assert cfg.get('dbname')=='economy_research18_test' and cfg.get('host')=='127.0.0.1'
        cls.db=ResearchDB(DSN);cls.db.init()
    def fixture(self):
        names=['b19_'+uuid4().hex[:16] for _ in range(3)]
        users=[self.db.create_user(n,'beta-fixture-password') for n in names]
        a,b,c=users
        gid=self.db.create(a['id'],key(),'Beta fixture','cb','baseline',b['login'])['id']
        self.db.accept(b['id'],gid)
        return a,b,c,gid
    def test_exact_envelope_cache_and_cross_process(self):
        a,b,_,g=self.fixture()
        with self.db.tx() as c:
            row=self.db.member(c,g,a['id'],True)
            x=self.db.load(c,row);original=x.export_private()
            x.session.state=replace(x.session.state,rate=x.session.state.rate+1)
            y=self.db.load(c,row)
            self.assertEqual(y.export_private(),original)
        ka=key();m=empty('cb')
        other=ResearchDB(DSN)
        self.assertEqual(other.submit(a['id'],g,ka,0,m)['outcome'],'PENDING')
        self.assertEqual(self.db.view(a['id'],g)['state']['own_pending'],m)
        self.assertIsNone(self.db.view(b['id'],g)['state']['own_pending'])
        self.assertEqual(self.db.submit(b['id'],g,key(),0,empty('fin'))['outcome'],'COMMITTED')
        self.assertEqual(other.view(a['id'],g)['revision'],1)
        # A cached object cannot mask corruption of the authoritative envelope.
        with self.db.tx() as c:
            row=self.db.member(c,g,a['id']);raw=row['envelope']
            c.execute('UPDATE r18_campaigns SET envelope=%s WHERE id=%s',('{}',g))
        try:
            with self.assertRaises(Unavailable):self.db.view(a['id'],g)
        finally:
            with self.db.tx() as c:c.execute('UPDATE r18_campaigns SET envelope=%s WHERE id=%s',(raw,g))
        self.assertEqual(self.db.view(a['id'],g)['revision'],1)
    def test_spectator_refused_while_office_active(self):
        a,b,c,g=self.fixture()
        for u in (a,b):
            with self.assertRaises(Conflict):self.db.observe(u['id'],g,key(),0)
        self.assertEqual(self.db.view(a['id'],g)['revision'],0)
    def test_security_and_headers(self):
        app=build_app(DSN,ORIGIN);a,b,c=[TestClient(app,base_url=ORIGIN) for _ in range(3)]
        names=['sec19_'+uuid4().hex[:15] for _ in range(3)]
        password='security-fixture-password'
        def post(cli,path,body,h=H):return cli.post('/api/v2'+path,json=body,headers=h)
        for cli,name in zip((a,b,c),names):
            self.assertEqual(post(cli,'/register',{'login':name,'password':password}).status_code,201)
        g=post(a,'/campaigns',{'request_id':key(),'name':'Literal <b>Beta</b>','role':'cb','scenario':'baseline','partner_login':names[1]})
        self.assertEqual(g.status_code,201,g.text);path='/campaigns/'+g.json()['id']
        self.assertEqual(post(b,path+'/accept',{}).status_code,200)
        for p in (path,path+'/terminal'):
            self.assertEqual(c.get('/api/v2'+p).status_code,404)
        self.assertEqual(post(c,path+'/observe',{'request_id':key(),'revision':0}).status_code,404)
        self.assertEqual(post(a,path+'/observe',{'request_id':key(),'revision':0}).status_code,409)
        self.assertEqual(post(a,path+'/decisions',{'request_id':key(),'revision':0,'move':empty('cb')},H|{'Origin':'https://other.invalid'}).status_code,403)
        self.assertEqual(post(a,path+'/decisions',{'request_id':key(),'revision':0,'move':empty('cb')},H|{'Sec-Fetch-Site':'cross-site'}).status_code,403)
        self.assertEqual(post(a,path+'/decisions',{'request_id':key(),'revision':0,'move':empty('cb'),'seed':1}).status_code,422)
        self.assertEqual(a.get('/api/v2'+path,headers={'Host':'other.invalid'}).status_code,400)
        self.assertEqual(a.get('/api/v1/campaigns').status_code,404)
        self.assertEqual(a.get('/openapi.json').status_code,404)
        m=empty('cb');m['decision']['emergency']=False
        self.assertEqual(post(a,path+'/decisions',{'request_id':key(),'revision':0,'move':m}).status_code,200)
        response=b.get('/api/v2'+path)
        self.assertIsNone(response.json()['state']['own_pending'])
        for bad in ('"seed"','"players"','"state_sha256"','"manifest_sha256"','"envelope"','"policy_pending"','"latent"','"capital_queue"'):
            self.assertNotIn(bad,response.text)
        page=b.get('/api/v2'+path+'/terminal')
        self.assertEqual(page.status_code,200)
        self.assertIn("frame-ancestors 'none'",page.headers['content-security-policy'])
        self.assertEqual(page.headers['cache-control'],'no-store')
        self.assertEqual(page.headers['x-frame-options'],'DENY')
        self.assertNotIn('<script>',page.text)
        https=TestClient(build_app(DSN,'https://beta.example.invalid'),base_url='https://beta.example.invalid')
        res=post(https,'/login',{'login':names[0],'password':password},H|{'Origin':'https://beta.example.invalid'})
        self.assertEqual(res.status_code,200)
        cookie=res.headers['set-cookie'].lower()
        for attr in ('secure','httponly','samesite=strict'):self.assertIn(attr,cookie)
