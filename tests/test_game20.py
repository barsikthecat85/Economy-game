"""Solo-first authorization, atomic moves, replay and old-save preservation."""
import os,unittest,json
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from unittest.mock import patch
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict
from economy.storage18 import ResearchDB,NPC_ID,NPC_LOGIN,Conflict,Unavailable
from economy.server18 import build_app
from economy.saves18 import Campaign,empty,restore_private,verify_engine
from economy.npc20 import choose,office_move,indicators

DSN=os.getenv('ECONOMY_RESEARCH18_TEST_DSN')
ORIGIN='https://stocks-lab.ru';P='/economy';H={'Origin':ORIGIN,'X-Economy-Action':'1'}
def key():return str(uuid4())
class Policy20(unittest.TestCase):
    def test_role_observation_and_future_release(self):
        x=Campaign(170100,'baseline',{'cb':'human','fin':NPC_ID})
        v=x.public_view(NPC_ID,'fin')
        self.assertNotIn('seed',v);self.assertNotIn('state',v)
        self.assertTrue(all(o['role']=='fin' for o in v['authority']['pending_orders']))
        baseline=choose('fin',v)
        # A future-dated release cannot influence decisions.
        q=deepcopy(v);q['publications'].append({'kind':'budget','period':'2099-12','due':'2100-01-01','value':{'deficit':99.}})
        self.assertEqual(choose('fin',q),baseline)
        q['publications'].append({'kind':'budget','period':'2026-12','due':v['date'],'value':{'deficit':2.}})
        self.assertNotEqual(choose('fin',q),baseline)
        self.assertEqual(office_move(x,'fin'),baseline)
        # No access to other role's pending decision.
        x.pending['cb']={'decision':{'rate':35.,'emergency':False},'orders':[]}
        self.assertEqual(office_move(x,'fin'),baseline)
        q['office_active']=False;self.assertEqual(choose('fin',q),empty('fin'))
    def test_dynamic_random_seed_not_preselected(self):
        a=Campaign(170100,'baseline',{'cb':'a','fin':'b'})
        b=Campaign(170101,'baseline',{'cb':'a','fin':'b'})
        # Check multiple days, not one potentially coincident headline.
        from datetime import timedelta
        self.assertNotEqual([a.session._incident(a.session.day+timedelta(days=i)) for i in range(10)],
                            [b.session._incident(b.session.day+timedelta(days=i)) for i in range(10)])
        self.assertEqual(verify_engine(),a.source)

@unittest.skipUnless(DSN,'dedicated CI database required')
class Solo20(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg=conninfo_to_dict(DSN)
        assert cfg.get('dbname')=='economy_research18_test' and cfg.get('host')=='127.0.0.1'
        cls.db=ResearchDB(DSN);cls.db.init()
    def users(self,n):
        return [self.db.create_user('solo20_'+uuid4().hex[:15],'solo-fixture-password') for _ in range(n)]
    def test_both_roles_commit_retry_restart_and_checkpoint(self):
        a,=self.users(1)
        for role in ('cb','fin'):
            k=key();g=self.db.create_solo(a['id'],k,role,role);gid=g['id']
            self.assertEqual(g['mode'],'solo');self.assertEqual(g['scenario'],'baseline')
            self.assertFalse(g['waiting']);self.assertFalse(g['deadline_expired'])
            self.assertEqual(self.db.create_solo(a['id'],k,role,role),g)
            with self.assertRaises(Conflict):self.db.create_solo(a['id'],k,'different',role)
            with self.db.tx() as c:
                c.execute("UPDATE r18_lifecycle SET decision_until=clock_timestamp()-interval '2 days' WHERE campaign_id=%s",(gid,))
                row=self.db.member(c,gid,a['id']);x=self.db.load(c,row);other='fin' if role=='cb' else 'cb'
                expected=office_move(x,other)
            self.assertFalse(self.db.view(a['id'],gid)['deadline_expired'])
            req=key();move=empty(role)
            out=self.db.submit(a['id'],gid,req,0,move)
            self.assertEqual(out,{'revision':0,'result_revision':1,'outcome':'COMMITTED'})
            restarted=ResearchDB(DSN);self.assertEqual(restarted.submit(a['id'],gid,req,0,move),out)
            self.assertEqual(restarted.view(a['id'],gid)['revision'],1)
            with self.assertRaises(Conflict):restarted.submit(a['id'],gid,key(),0,move)
            with self.assertRaises(Conflict):restarted.observe(a['id'],gid,key(),1)
            for rev in range(1,9):
                self.assertEqual(restarted.submit(a['id'],gid,key(),rev,move)['result_revision'],rev+1)
            with self.db.tx() as c:
                row=self.db.member(c,gid,a['id'])
                x=self.db.load(c,row);self.assertFalse(x.pending)
                self.assertEqual(x.history[0]['moves'][other],expected)
                self.assertEqual(x.export_private(),restore_private(row['envelope']).export_private())
                self.assertEqual(c.execute('SELECT revision FROM r18_checkpoints WHERE campaign_id=%s',(gid,)).fetchone()['revision'],8)
                self.assertEqual(c.execute('SELECT count(*) AS n FROM r18_receipts WHERE campaign_id=%s',(gid,)).fetchone()['n'],9)
            self.assertIsNone(self.db.authenticate(NPC_LOGIN,'solo-fixture-password'))
            with self.assertRaises(ValueError):self.db.issue_session(NPC_ID)
    def test_atomic_failure_and_duplicate_concurrency(self):
        a,=self.users(1);gid=self.db.create_solo(a['id'],key(),'Atomic','cb')['id']
        with patch('economy.storage18.office_move',side_effect=RuntimeError('agent failure')):
            with self.assertRaises(RuntimeError):self.db.submit(a['id'],gid,key(),0,empty('cb'))
        self.assertEqual(self.db.view(a['id'],gid)['revision'],0)
        rid=key()
        def send(_):return ResearchDB(DSN).submit(a['id'],gid,rid,0,empty('cb'))
        with ThreadPoolExecutor(max_workers=2) as pool:out=list(pool.map(send,range(2)))
        self.assertEqual(out[0],out[1]);self.assertEqual(self.db.view(a['id'],gid)['revision'],1)
    def test_existing_coop_pending_unchanged_after_init(self):
        a,b=self.users(2)
        g=self.db.create(a['id'],key(),'Old save','cb','credit_crisis',b['login']);gid=g['id']
        self.db.accept(b['id'],gid);self.db.submit(a['id'],gid,key(),0,empty('cb'))
        with self.db.tx() as c:raw=self.db.member(c,gid,a['id'])['envelope']
        self.db.init()
        with self.db.tx() as c:
            row=self.db.member(c,gid,a['id']);self.assertEqual(row['envelope'],raw);self.assertIsNone(row['solo_policy'])
        self.assertEqual(self.db.view(a['id'],gid)['mode'],'cooperative')
        self.assertEqual(self.db.submit(b['id'],gid,key(),0,empty('fin'))['outcome'],'COMMITTED')
    def test_api_no_scenario_no_partner_no_privilege(self):
        a,b=[TestClient(build_app(DSN,ORIGIN,base_path=P),base_url=ORIGIN) for _ in range(2)]
        def post(cli,path,body,h=H):return cli.post(P+'/api/v2'+path,json=body,headers=h)
        for cli in (a,b):
            self.assertEqual(post(cli,'/register',{'login':'api20_'+uuid4().hex[:15],'password':'solo-fixture-password'}).status_code,201)
        form=a.get(P+'/').text
        self.assertIn('Новая игра',form);self.assertNotIn('name="scenario"',form);self.assertNotIn('name="partner_login"',form)
        args={'request_id':key(),'name':'Solo','role':'fin'}
        for extra in ({'scenario':'credit_crisis'},{'seed':42},{'partner_login':'other'}):
            self.assertEqual(post(a,'/solo',args|extra).status_code,422)
        g=post(a,'/solo',args);self.assertEqual(g.status_code,201,g.text)
        gid=g.json()['id'];p='/campaigns/'+gid
        self.assertEqual(b.get(P+'/api/v2'+p).status_code,404)
        self.assertEqual(post(b,p+'/decisions',{'request_id':key(),'revision':0,'move':empty('fin')}).status_code,404)
        self.assertEqual(post(a,p+'/observe',{'request_id':key(),'revision':0}).status_code,409)
        self.assertEqual(post(a,p+'/accept',{}).status_code,409)
        self.assertEqual(post(a,p+'/decisions',{'request_id':key(),'revision':0,'move':empty('fin')},H|{'Origin':'https://other.invalid'}).status_code,403)
        self.assertEqual(post(a,p+'/decisions',{'request_id':key(),'revision':0,'move':empty('fin')}).json()['outcome'],'COMMITTED')
        v=a.get(P+'/api/v2'+p).json()
        self.assertEqual(v['revision'],1);self.assertIsNone(v['state']['own_pending'])
        self.assertNotIn('seed',v['state'])
        html=a.get(P+'/api/v2'+p+'/terminal').text
        self.assertIn('Одиночный экономический штаб',html);self.assertIn('Без ограничения времени',html)
        self.assertNotIn('id="network-renew"',html)
        self.assertIn('href="/economy/"',html)
