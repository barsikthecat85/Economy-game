"""Integration tests against a separately provisioned disposable database only."""
import os,unittest,json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from psycopg import connect
from psycopg.conninfo import conninfo_to_dict
from psycopg.errors import RaiseException
from fastapi.testclient import TestClient
from economy.storage18 import ResearchDB,Conflict,Missing,Unavailable
from economy.server18 import build_app,COOKIE
from economy.saves18 import empty,move_for,restore_private
from economy.authority12 import Order

DSN=os.environ.get('ECONOMY_RESEARCH18_TEST_DSN')
ORIGIN='http://127.0.0.1:8796'
HEADERS={'Origin':ORIGIN,'X-Economy-Action':'1'}
PASSWORD='research-only-password'
def key():return str(uuid4())
def login():return 'r_'+uuid4().hex[:20]

class Isolation18Test(unittest.TestCase):
    def test_refuse_legacy_name(self):
        for dsn in ('postgresql://localhost/economy_game','postgresql://localhost/economy_test','dbname=postgres','dbname=economy_research16','dbname=economy_research16_test',''):
            with self.assertRaises(ValueError):ResearchDB(dsn)
    def test_explicit_origin(self):
        for origin in ('','http://example.org','https://example.org/path'):
            with self.assertRaises(ValueError):build_app('dbname=economy_research18_test',origin=origin)

@unittest.skipUnless(DSN,'dedicated research integration database not configured')
class Storage18Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg=conninfo_to_dict(DSN)
        if cfg.get('dbname')!='economy_research18_test' or cfg.get('host')!='127.0.0.1':raise RuntimeError('disposable research test DB required')
        cls.db=ResearchDB(DSN);cls.db.init()
    def users(self):
        return [self.db.create_user(login(),PASSWORD) for _ in range(3)]
    def campaign(self,scenario='baseline'):
        a,b,c=self.users()
        g=self.db.create(a['id'],key(),'Исследование','cb',scenario,b['login'])
        self.db.accept(b['id'],g['id'])
        return a,b,c,g['id']
    def test_invitation_create_retry_and_membership(self):
        a,b,c=self.users();k=key()
        args=(a['id'],k,'Партнёрство','fin','baseline',b['login'])
        g=self.db.create(*args);gid=g['id']
        self.assertEqual(self.db.create(*args),g)
        with self.assertRaises(Conflict):self.db.create(a['id'],k,'Другое','fin','baseline',b['login'])
        self.assertTrue(self.db.view(a['id'],gid)['waiting'])
        self.assertEqual(self.db.list(b['id'])[0]['role'],'cb')
        with self.assertRaises(Missing):self.db.view(c['id'],gid)
        with self.assertRaises(Missing):self.db.accept(c['id'],gid)
        with self.assertRaises(Conflict):self.db.accept(a['id'],gid)
        with self.assertRaises(Conflict):self.db.submit(a['id'],gid,key(),0,empty('fin'))
        self.assertFalse(self.db.accept(b['id'],gid)['waiting'])
        self.assertFalse(self.db.accept(b['id'],gid)['waiting'])
        self.assertEqual(self.db.view(a['id'],gid)['revision'],0)
    def test_cross_connection_barrier_receipts_and_restart(self):
        a,b,c,gid=self.campaign();cb=move_for('cb',orders=(Order('cb','guidance',.15),))
        fin=move_for('fin',orders=(Order('fin','debt_mix',.5),));ka,kb=key(),key()
        one,two=ResearchDB(DSN),ResearchDB(DSN)
        with ThreadPoolExecutor(max_workers=2) as pool:
            fa=pool.submit(one.submit,a['id'],gid,ka,0,cb)
            fb=pool.submit(two.submit,b['id'],gid,kb,0,fin)
            ra,rb=fa.result(),fb.result()
        self.assertEqual(sorted([ra['outcome'],rb['outcome']]),['COMMITTED','PENDING'])
        restarted=ResearchDB(DSN)
        for u,k,m,receipt in [(a,ka,cb,ra),(b,kb,fin,rb)]:
            self.assertEqual(restarted.submit(u['id'],gid,k,0,m),receipt)
            self.assertEqual(restarted.view(u['id'],gid)['revision'],1)
        with self.assertRaises(Conflict):restarted.submit(a['id'],gid,ka,0,empty('cb'))
        with self.assertRaises(Conflict):restarted.submit(a['id'],gid,key(),0,cb)
        with restarted.tx() as c:
            row=restarted.member(c,gid,a['id'])
            x=restore_private(row['envelope'])
            self.assertEqual(x.revision,1)
            self.assertEqual(c.execute('SELECT count(*) AS n FROM r18_receipts WHERE campaign_id=%s',(gid,)).fetchone()['n'],2)
    def test_pending_privacy_invalid_and_retry(self):
        a,b,c,gid=self.campaign('credit_crisis');ka=key()
        cb=move_for('cb',orders=(Order('cb','guidance',.15),))
        self.assertEqual(self.db.submit(a['id'],gid,ka,0,cb)['outcome'],'PENDING')
        for u in (a,b):
            v=ResearchDB(DSN).view(u['id'],gid)
            self.assertEqual(v['revision'],0);self.assertEqual(v['state']['crisis'],True)
            s=json.dumps(v,ensure_ascii=False)
            for forbidden in ('"seed"','"players"','"state_sha256"','"latent"','"policy_pending"','"foreign_signal"','"envelope"','"manifest_sha256"'):
                self.assertNotIn(forbidden,s)
            self.assertTrue(all(t['role']==v['role'] for t in v['state']['context_help']['actions'].values()))
        self.assertIsNone(self.db.view(b['id'],gid)['state']['own_pending'])
        self.assertEqual(self.db.view(a['id'],gid)['state']['own_pending'],cb)
        with self.assertRaises(ValueError):self.db.submit(b['id'],gid,key(),0,{'decision':{'rate':14,'emergency':False},'orders':[]})
        self.assertEqual(self.db.view(a['id'],gid)['revision'],0)
        self.assertTrue(self.db.view(a['id'],gid)['state']['submitted'])
        self.assertEqual(self.db.submit(b['id'],gid,key(),0,empty('fin'))['outcome'],'COMMITTED')
        self.assertEqual(self.db.view(a['id'],gid)['revision'],1)
    def test_actual_transaction_rollback_after_envelope_update(self):
        a,b,c,gid=self.campaign();ka,kb=key(),key()
        self.db.submit(a['id'],gid,ka,0,empty('cb'))
        with self.db.tx() as conn:
            conn.execute("""CREATE OR REPLACE FUNCTION r18_test_fail() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN IF NEW.outcome='COMMITTED' THEN RAISE EXCEPTION 'injected test failure'; END IF; RETURN NEW; END $$""")
            conn.execute('CREATE TRIGGER r18_test_fail BEFORE INSERT ON r18_receipts FOR EACH ROW EXECUTE FUNCTION r18_test_fail()')
        try:
            with self.assertRaises(RaiseException):self.db.submit(b['id'],gid,kb,0,empty('fin'))
            self.assertEqual(self.db.view(a['id'],gid)['revision'],0)
            self.assertTrue(self.db.view(a['id'],gid)['state']['submitted'])
            self.assertFalse(self.db.view(b['id'],gid)['state']['submitted'])
        finally:
            with self.db.tx() as conn:
                conn.execute('DROP TRIGGER r18_test_fail ON r18_receipts')
                conn.execute('DROP FUNCTION r18_test_fail()')
        self.assertEqual(self.db.submit(b['id'],gid,kb,0,empty('fin'))['outcome'],'COMMITTED')
        self.assertEqual(self.db.view(a['id'],gid)['revision'],1)
    def test_legacy_table_guard(self):
        # Deliberately create a sentinel only in disposable research DB.
        with connect(DSN) as conn:conn.execute('CREATE TABLE eg_guard_test(i int)')
        try:
            with self.assertRaises(Unavailable):self.db.init()
            with self.assertRaises(Unavailable):self.db.health()
        finally:
            with connect(DSN) as conn:conn.execute('DROP TABLE eg_guard_test')
    def test_previous_research_table_guard(self):
        with connect(DSN) as conn:conn.execute('CREATE TABLE r16_guard_test(i int)')
        try:
            with self.assertRaises(Unavailable):self.db.init()
            with self.assertRaises(Unavailable):self.db.health()
        finally:
            with connect(DSN) as conn:conn.execute('DROP TABLE r16_guard_test')
    def test_api_security_and_reconnect(self):
        app=build_app(DSN,ORIGIN);a,b,c=[TestClient(app,base_url=ORIGIN) for _ in range(3)]
        names=[login() for _ in range(3)]
        def post(client,path,body,headers=HEADERS):return client.post('/api/v2'+path,json=body,headers=headers)
        for cli,name in zip((a,b,c),names):
            self.assertEqual(post(cli,'/register',{'login':name,'password':PASSWORD}).status_code,201)
        cookies=a.cookies.get(COOKIE)
        self.assertTrue(cookies)
        self.assertEqual(post(a,'/campaigns',{},headers={}).status_code,403)
        self.assertEqual(a.post('/api/v2/campaigns',content='{"x":1,"x":2}',headers=HEADERS|{'Content-Type':'application/json'}).status_code,422)
        self.assertEqual(a.post('/api/v2/campaigns',content='x'*17000,headers=HEADERS|{'Content-Type':'application/json'}).status_code,413)
        args={'request_id':key(),'name':'API','role':'cb','scenario':'baseline','partner_login':names[1]}
        g=post(a,'/campaigns',args);self.assertEqual(g.status_code,201,g.text);gid=g.json()['id']
        path='/campaigns/'+gid
        self.assertEqual(c.get('/api/v2'+path).status_code,404)
        self.assertEqual(post(c,path+'/accept',{}).status_code,404)
        self.assertEqual(post(b,path+'/accept',{}).status_code,200)
        body={'request_id':key(),'revision':0,'move':empty('cb')}
        result=post(a,path+'/decisions',body);self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()['outcome'],'PENDING')
        self.assertEqual(post(a,'/logout',{}).status_code,204)
        self.assertEqual(a.get('/api/v2'+path).status_code,401)
        fresh=TestClient(build_app(DSN,ORIGIN),base_url=ORIGIN)
        self.assertEqual(post(fresh,'/login',{'login':names[0],'password':PASSWORD}).status_code,200)
        self.assertEqual(fresh.get('/api/v2'+path).json()['state']['own_pending'],body['move'])
        self.assertEqual(post(b,path+'/decisions',{'request_id':key(),'revision':0,'move':empty('fin')}).json()['outcome'],'COMMITTED')
        self.assertEqual(post(fresh,path+'/decisions',body).json(),result.json())
        self.assertEqual(fresh.get('/api/v2'+path).json()['revision'],1)
        # Cookie belongs to distinct research app; not valid after logout.
        old=TestClient(app,base_url=ORIGIN,cookies={COOKIE:cookies})
        self.assertEqual(old.get('/api/v2/me').status_code,401)

    def test_invite_expiry_decline_cancel_and_deadline_renewal(self):
        a,b,c=self.users()
        def create(name):return self.db.create(a['id'],key(),name,'cb','credit_crisis',b['login'])['id']
        declined=create('Отклонение')
        with self.assertRaises(Conflict):self.db.invitation(a['id'],declined,'decline')
        self.assertEqual(self.db.invitation(b['id'],declined,'decline')['invite_status'],'DECLINED')
        self.assertEqual(self.db.invitation(b['id'],declined,'decline')['invite_status'],'DECLINED')
        with self.assertRaises(Conflict):self.db.accept(b['id'],declined)
        cancelled=create('Отмена')
        self.assertEqual(self.db.invitation(a['id'],cancelled,'cancel')['invite_status'],'CANCELLED')
        expired=create('Истечение')
        with self.db.tx() as conn:conn.execute("UPDATE r18_lifecycle SET invite_until=clock_timestamp()-interval '1 second' WHERE campaign_id=%s",(expired,))
        self.assertEqual(self.db.view(b['id'],expired)['invite_status'],'EXPIRED')
        with self.assertRaises(Conflict):self.db.accept(b['id'],expired)
        gid=create('Кризис');start=self.db.accept(b['id'],gid)
        self.assertFalse(start['deadline_expired'])
        ka=key();receipt=self.db.submit(a['id'],gid,ka,0,empty('cb'))
        with self.db.tx() as conn:conn.execute("UPDATE r18_lifecycle SET decision_until=clock_timestamp()-interval '1 second' WHERE campaign_id=%s",(gid,))
        state=self.db.view(a['id'],gid);due=state['decision_until']
        self.assertTrue(state['deadline_expired'])
        self.assertEqual(self.db.submit(a['id'],gid,ka,0,empty('cb')),receipt)
        with self.assertRaises(Conflict):self.db.submit(b['id'],gid,key(),0,empty('fin'))
        self.assertTrue(self.db.renew(a['id'],gid,0,due)['renew_requested'])
        self.assertTrue(self.db.view(a['id'],gid)['state']['submitted'])
        self.assertFalse(self.db.renew(b['id'],gid,0,due)['deadline_expired'])
        with self.assertRaises(Conflict):self.db.renew(b['id'],gid,0,due)
        self.assertEqual(self.db.submit(b['id'],gid,key(),0,empty('fin'))['outcome'],'COMMITTED')
        self.assertEqual(self.db.view(a['id'],gid)['revision'],1)
        # Second expiry: both roles renew simultaneously from independent DB
        # connections. Exactly one renewal, no lost consent or game transition.
        with self.db.tx() as conn:conn.execute("UPDATE r18_lifecycle SET decision_until=clock_timestamp()-interval '1 second' WHERE campaign_id=%s",(gid,))
        due=self.db.view(a['id'],gid)['decision_until']
        with ThreadPoolExecutor(max_workers=2) as pool:
            fa=pool.submit(ResearchDB(DSN).renew,a['id'],gid,1,due)
            fb=pool.submit(ResearchDB(DSN).renew,b['id'],gid,1,due)
            results=(fa.result(),fb.result())
        self.assertEqual(sorted(z['deadline_expired'] for z in results),[False,True])
        self.assertFalse(self.db.view(a['id'],gid)['deadline_expired'])
        self.assertEqual(self.db.view(a['id'],gid)['revision'],1)
    def test_checkpoint_transaction_and_fallback(self):
        a,b,c,gid=self.campaign()
        for i in range(9):
            self.db.submit(a['id'],gid,key(),i,empty('cb'))
            self.db.submit(b['id'],gid,key(),i,empty('fin'))
        with self.db.tx() as conn:
            ck=conn.execute('SELECT revision,packed FROM r18_checkpoints WHERE campaign_id=%s',(gid,)).fetchone()
            self.assertEqual(ck['revision'],8);self.assertGreater(len(ck['packed']),0)
            row=self.db.member(conn,gid,a['id'])
            self.assertEqual(self.db.load(conn,row).export_private(),restore_private(row['envelope']).export_private())
            conn.execute('UPDATE r18_checkpoints SET packed=%s WHERE campaign_id=%s',(b'bad',gid))
        self.assertEqual(ResearchDB(DSN).view(a['id'],gid)['revision'],9)
