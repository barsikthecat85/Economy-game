"""Path-only regression: explicit mount, secure scoped cookies, unchanged engine."""
import os,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict
from economy.server18 import build_app,COOKIE
from economy.storage18 import ResearchDB
from economy.saves18 import verify_engine
from economy.saves18 import empty
from deploy.game19.preflight import main as preflight

DSN=os.getenv('ECONOMY_RESEARCH18_TEST_DSN')
ORIGIN='https://stocks-lab.ru'
H={'Origin':ORIGIN,'X-Economy-Action':'1'}
P='/economy'
class Config191(unittest.TestCase):
    def test_preflight_exact_pair(self):
        for origin,prefix,valid in [(ORIGIN,P,True),(ORIGIN,'',False),('https://beta.example.test',P,False),('https://beta.example.test','',True),(ORIGIN,'/other',False)]:
            with tempfile.TemporaryDirectory() as d:
                f=Path(d)/'env';f.write_text('GAME19_DB_PASSWORD='+'a'*64+'\nGAME19_ORIGIN='+origin+'\nGAME19_PREFIX='+prefix+'\n');f.chmod(0o600)
                with patch('sys.argv',['preflight',str(f)]),patch('deploy.game19.preflight.subprocess.run') as run:
                    if valid:
                        preflight();run.assert_called_once()
                    else:
                        with self.assertRaises(SystemExit):preflight()
                        run.assert_not_called()
    def test_bad_prefix_rejected(self):
        for prefix in ('/economy/','//economy','/api','/economy/../'):
            with self.assertRaises(ValueError):build_app('dbname=economy_research18_test',ORIGIN,base_path=prefix)

@unittest.skipUnless(DSN,'dedicated CI database required')
class Path191(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg=conninfo_to_dict(DSN)
        assert cfg.get('dbname')=='economy_research18_test' and cfg.get('host')=='127.0.0.1'
        ResearchDB(DSN).init();verify_engine()
    def test_secure_path_and_root_compatibility(self):
        a,b,c=[TestClient(build_app(DSN,ORIGIN,base_path=P),base_url=ORIGIN) for _ in range(3)]
        self.assertEqual(a.get(P,follow_redirects=False).status_code,308)
        self.assertEqual(a.get(P,follow_redirects=False).headers['location'],P+'/')
        html=a.get(P+'/').text
        for path in ('research18.js','research18.css'):
            self.assertIn(P+'/'+path,html)
            self.assertEqual(a.get(P+'/'+path).status_code,200)
            self.assertEqual(a.get('/'+path).status_code,404)
        for path in ('/','/healthz','/api/v2/me','/economy-other/','/economy/api/me','/economy/api/v1/me'):
            self.assertEqual(a.get(path).status_code,404,path)
        self.assertEqual(a.get(P+'/healthz').status_code,200)
        names=['p191_'+uuid4().hex[:16] for _ in range(3)]
        def post(cli,path,body,h=H):return cli.post(P+'/api/v2'+path,json=body,headers=h)
        for cli,name in zip((a,b,c),names):
            res=post(cli,'/register',{'login':name,'password':'path191-fixture-password'})
            self.assertEqual(res.status_code,201,res.text)
            cookie=res.headers['set-cookie'].lower()
            for word in ('path=/economy/','secure','httponly','samesite=strict'):self.assertIn(word,cookie)
            self.assertNotIn('domain=',cookie)
        self.assertEqual(a.get(P+'/api/v2/me').json()['login'],names[0])
        self.assertEqual(post(a,'/logout',{},H|{'Origin':ORIGIN+P}).status_code,403)
        self.assertEqual(post(a,'/logout',{},H|{'Origin':'https://other.invalid'}).status_code,403)
        g=post(a,'/campaigns',{'request_id':str(uuid4()),'name':'Path beta','role':'cb','scenario':'baseline','partner_login':names[1]})
        self.assertEqual(g.status_code,201,g.text);path='/campaigns/'+g.json()['id']
        self.assertEqual(post(b,path+'/accept',{}).status_code,200)
        self.assertEqual(c.get(P+'/api/v2'+path+'/terminal').status_code,404)
        page=a.get(P+'/api/v2'+path+'/terminal')
        self.assertEqual(page.status_code,200)
        for x in ('href="/economy/cooperative/"','href="/economy/terminal18.css"','src="/economy/terminal18.js"'):self.assertIn(x,page.text)
        self.assertNotIn('href="/"',page.text)
        self.assertEqual(a.get(P+'/terminal18.js').status_code,200)
        self.assertEqual(a.get(P+'/terminal18.css').status_code,200)
        self.assertEqual(post(a,path+'/decisions',{'request_id':str(uuid4()),'revision':0,'move':empty('cb')}).status_code,200)
        self.assertEqual(post(b,path+'/decisions',{'request_id':str(uuid4()),'revision':0,'move':empty('fin')}).status_code,200)
        self.assertEqual(a.get(P+'/api/v2'+path).json()['revision'],1)
        res=post(a,'/logout',{});self.assertEqual(res.status_code,204)
        self.assertIn('path=/economy/',res.headers['set-cookie'].lower())
        self.assertEqual(a.get(P+'/api/v2/me').status_code,401)
        self.assertEqual(b.get(P+'/api/v2/me').status_code,200)
        root=TestClient(build_app(DSN,'http://127.0.0.1:8796',base_path=''),base_url='http://127.0.0.1:8796')
        self.assertEqual(root.get('/healthz').status_code,200)
        self.assertIn('src="/research18.js"',root.get('/').text)
        self.assertEqual(root.get(P+'/').status_code,404)
