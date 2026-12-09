"""Isolated PostgreSQL store for the GAME-16.2 research API.

No legacy DB, schema, credentials, or deployment integration. Every mutation
runs under a PostgreSQL transaction; campaign row locks arbitrate processes.
"""
from contextlib import contextmanager
from pathlib import Path
from secrets import randbits
from hmac import compare_digest
from uuid import UUID
import os
from psycopg.conninfo import conninfo_to_dict
from .persistence import DB, LOGIN, token, valid_token, digest as token_digest, password_hash, password_ok
from .saves16 import Campaign, restore_private, digest, canonical, parse_move, VERSION, ROLES, MAX_STEPS
from .macro_lab import SCENARIOS
from .headquarters15 import known_targets

SCHEMA_FILE=Path(__file__).with_name('schema16.sql')
DATABASES=('economy_research16','economy_research16_test')
class Conflict(ValueError):pass
class Missing(ValueError):pass
class Unavailable(RuntimeError):pass

def request_key(raw):
    if type(raw) is not str or len(raw)!=36:raise ValueError('invalid request key')
    try:u=UUID(raw)
    except ValueError:raise ValueError('invalid request key') from None
    if str(u)!=raw or u.version!=4:raise ValueError('invalid request key')
    return raw

class ResearchDB(DB):
    def __init__(self,dsn):
        if not dsn:raise ValueError('ECONOMY_RESEARCH16_DSN required')
        cfg=conninfo_to_dict(dsn)
        if cfg.get('dbname') not in DATABASES:raise ValueError('dedicated research database required')
        self.database=cfg['dbname']
        super().__init__(dsn)
    @contextmanager
    def tx(self,require_schema=True):
        with super().tx() as c:
            if c.execute('SELECT current_database() AS name').fetchone()['name']!=self.database:
                raise Unavailable('wrong database')
            # Reject a database containing legacy game tables even if named
            # like a research DB. Never run DDL or touch any legacy table.
            if c.execute("SELECT EXISTS(SELECT 1 FROM pg_class WHERE relname LIKE 'eg\\_%' ESCAPE '\\' AND relkind IN ('r','p')) AS legacy").fetchone()['legacy']:
                raise Unavailable('legacy database detected')
            c.execute("SET LOCAL search_path TO public, pg_catalog")
            if require_schema:self.check_schema(c)
            yield c
    def init(self):
        with self.tx(require_schema=False) as c:
            c.execute('SELECT pg_advisory_xact_lock(6041602)')
            if c.execute("SELECT to_regclass('public.r16_meta') AS rel").fetchone()['rel']:
                self.check_schema(c)
            c.execute(SCHEMA_FILE.read_text(encoding='utf-8'),prepare=False)
            self.check_schema(c)
    def check_schema(self,c):
        row=c.execute('SELECT schema_version FROM r16_meta WHERE singleton').fetchone()
        if not row or row['schema_version']!=1:raise Unavailable('unsupported schema')
    def health(self):
        with self.tx():pass
    def rate_limit(self,key,limit=12):
        with self.tx() as c:
            c.execute('DELETE FROM r16_auth_limits WHERE until_at<=now()')
            row=c.execute("""INSERT INTO r16_auth_limits(key,hits,until_at) VALUES(%s,1,now()+interval '10 minutes')
                ON CONFLICT(key) DO UPDATE SET hits=r16_auth_limits.hits+1
                RETURNING hits""",(key,)).fetchone()
            return row['hits']<=limit
    def create_user(self,login,password,max_users=200):
        if not LOGIN.fullmatch(login):raise ValueError('invalid login')
        h=password_hash(password)
        with self.tx() as c:
            c.execute('SELECT pg_advisory_xact_lock(6041603)')
            if c.execute('SELECT count(*) AS n FROM r16_users').fetchone()['n']>=max_users:return None
            return c.execute('INSERT INTO r16_users(id,login,password_hash) VALUES(%s,%s,%s) ON CONFLICT(login) DO NOTHING RETURNING id,login',(token(),login,h)).fetchone()
    def authenticate(self,login,password):
        with self.tx() as c:
            row=c.execute('SELECT id,login,password_hash FROM r16_users WHERE login=%s',(login,)).fetchone()
        h=row['password_hash'] if row else '00'*16+':'+'00'*32
        good=password_ok(password,h)
        return {'id':row['id'],'login':row['login']} if row and good else None
    def issue_session(self,uid):
        raw=token()
        with self.tx() as c:
            c.execute('SELECT id FROM r16_users WHERE id=%s FOR UPDATE',(uid,))
            c.execute('DELETE FROM r16_sessions WHERE expires_at<=now()')
            c.execute("""DELETE FROM r16_sessions WHERE token_hash IN (SELECT token_hash FROM r16_sessions
                WHERE user_id=%s ORDER BY expires_at DESC OFFSET 4)""",(uid,))
            c.execute("INSERT INTO r16_sessions VALUES(%s,%s,now()+interval '7 days')",(token_digest(raw),uid))
        return raw
    def user(self,raw):
        if not valid_token(raw):return None
        with self.tx() as c:
            return c.execute("""SELECT u.id,u.login FROM r16_sessions s JOIN r16_users u ON u.id=s.user_id
                 WHERE s.token_hash=%s AND s.expires_at>now()""",(token_digest(raw),)).fetchone()
    def logout(self,raw):
        if valid_token(raw):
            with self.tx() as c:c.execute('DELETE FROM r16_sessions WHERE token_hash=%s',(token_digest(raw),))
    def member(self,c,key,uid,lock=False):
        if not valid_token(key):raise Missing('campaign')
        row=c.execute("""SELECT g.*,m.role FROM r16_campaigns g JOIN r16_members m ON m.campaign_id=g.id
                 WHERE g.id=%s AND m.user_id=%s"""+(' FOR UPDATE OF g' if lock else ''),(key,uid)).fetchone()
        if not row:raise Missing('campaign')
        if row['engine']!=VERSION:raise Unavailable('unsupported engine')
        return row
    def members(self,c,key):
        return {r['role']:r['user_id'] for r in c.execute('SELECT role,user_id FROM r16_members WHERE campaign_id=%s',(key,)).fetchall()}
    def summary(self,row,uid):
        return {'id':row['id'],'name':row['name'],'role':row['role'],'scenario':row['scenario'],'engine':row['engine'],
                'revision':row['revision'],'waiting':row['accepted_at'] is None,'owner':row['owner_id']==uid}
    def list(self,uid):
        with self.tx() as c:
            rows=c.execute("""SELECT g.id,g.name,g.scenario,g.engine,g.revision,g.accepted_at,g.owner_id,m.role
                 FROM r16_campaigns g JOIN r16_members m ON m.campaign_id=g.id
                 WHERE m.user_id=%s ORDER BY g.created_at DESC""",(uid,)).fetchall()
            return [self.summary(r,uid) for r in rows]
    def create(self,uid,key,name,role,scenario,partner_login):
        request_key(key)
        if type(name) is not str or not 1<=len(name.strip())<=64 or role not in ROLES or scenario not in SCENARIOS or type(partner_login) is not str or not LOGIN.fullmatch(partner_login):raise ValueError('invalid campaign')
        name=name.strip()
        fingerprint=digest({'name':name,'role':role,'scenario':scenario,'partner_login':partner_login})
        with self.tx() as c:
            partner=c.execute('SELECT id FROM r16_users WHERE login=%s',(partner_login,)).fetchone()
            if not partner or partner['id']==uid:raise Conflict('invalid partner')
            # Lock in one deterministic order; prevents quota races/deadlocks.
            users=sorted([uid,partner['id']])
            c.execute('SELECT id FROM r16_users WHERE id=ANY(%s) ORDER BY id FOR UPDATE',(users,)).fetchall()
            prior=c.execute('SELECT id,creation_hash FROM r16_campaigns WHERE owner_id=%s AND creation_key=%s',(uid,key)).fetchone()
            if prior:
                if not compare_digest(prior['creation_hash'],fingerprint):raise Conflict('key reused')
                return self.summary(self.member(c,prior['id'],uid),uid)
            for person in users:
                if c.execute('SELECT count(*) AS n FROM r16_members WHERE user_id=%s',(person,)).fetchone()['n']>=8:raise Conflict('campaign quota')
            game=token();seed=randbits(63)
            c.execute("""INSERT INTO r16_campaigns(id,owner_id,creation_key,creation_hash,name,engine,scenario,seed)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",(game,uid,key,fingerprint,name,VERSION,scenario,seed))
            other='fin' if role=='cb' else 'cb'
            c.execute('INSERT INTO r16_members VALUES(%s,%s,%s),(%s,%s,%s)',(game,role,uid,game,other,partner['id']))
            return self.summary(self.member(c,game,uid),uid)
    def accept(self,uid,key):
        with self.tx() as c:
            row=self.member(c,key,uid,True)
            if row['owner_id']==uid:raise Conflict('partner must accept')
            if row['accepted_at'] is None:
                x=Campaign(row['seed'],row['scenario'],self.members(c,key))
                raw=x.export_private()
                c.execute('UPDATE r16_campaigns SET envelope=%s,accepted_at=now(),updated_at=now() WHERE id=%s',(raw,key))
            return self.summary(self.member(c,key,uid),uid)
    def load(self,c,row):
        if row['accepted_at'] is None or row['envelope'] is None:raise Conflict('waiting for partner')
        try:x=restore_private(row['envelope'])
        except (ValueError,TypeError,KeyError,OverflowError) as exc:raise Unavailable('invalid private save') from exc
        if x.revision!=row['revision'] or x.seed!=row['seed'] or x.scenario!=row['scenario'] or x.players!=self.members(c,row['id']):
            raise Unavailable('save metadata mismatch')
        return x
    def view(self,uid,key):
        with self.tx() as c:
            row=self.member(c,key,uid,True)
            out=self.summary(row,uid)
            if out['waiting']:return out
            x=self.load(c,row);role=row['role']
            v=x.public_view(uid,role)
            full=x.session.view();help=full['context_help']
            v['context_help']={'actions':{k:t for k,t in help['actions'].items() if t['role']==role},'metrics':help['metrics']}
            v['targets']=known_targets(x.session,full,role)
            # Role-scoped decision context only; no full internal state or raw save.
            if role=='fin':
                from dataclasses import asdict
                v['current_fiscal_proposal']=asdict(x.session.fin_proposal)
            return out|{'state':v}
    def submit(self,uid,key,request,revision,move):
        request_key(request)
        if type(revision) is not int or not 0<=revision<MAX_STEPS:raise ValueError('invalid revision')
        with self.tx() as c:
            row=self.member(c,key,uid,True);role=row['role']
            # No client-supplied role. Normalize JSON before hashing; exact
            # retry returns original receipt even after the second player commits.
            parse_move(role,move)
            fingerprint=digest({'revision':revision,'move':move})
            receipt=c.execute("""SELECT request_hash,revision,result_revision,outcome FROM r16_receipts
                 WHERE campaign_id=%s AND role=%s AND request_key=%s""",(key,role,request)).fetchone()
            if receipt:
                if not compare_digest(receipt['request_hash'],fingerprint):raise Conflict('request key reused')
                return {k:receipt[k] for k in ('revision','result_revision','outcome')}
            if row['revision']!=revision:raise Conflict('stale revision')
            if c.execute('SELECT 1 FROM r16_receipts WHERE campaign_id=%s AND role=%s AND revision=%s',(key,role,revision)).fetchone():
                raise Conflict('already submitted')
            x=self.load(c,row)
            if role not in x._active() or x.session.finished():raise Conflict('office unavailable')
            outcome=x.submit(uid,role,revision,move)
            raw=x.export_private()
            c.execute('UPDATE r16_campaigns SET envelope=%s,revision=%s,updated_at=now() WHERE id=%s',(raw,x.revision,key))
            c.execute("""INSERT INTO r16_receipts(campaign_id,role,request_key,request_hash,revision,result_revision,outcome)
                 VALUES(%s,%s,%s,%s,%s,%s,%s)""",(key,role,request,fingerprint,revision,x.revision,outcome))
            return {'revision':revision,'result_revision':x.revision,'outcome':outcome}

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--init',action='store_true',required=True);p.parse_args()
    ResearchDB(os.environ.get('ECONOMY_RESEARCH16_DSN')).init()
    print('GAME-16 research schema ready')
