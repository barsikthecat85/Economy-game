"""Isolated PostgreSQL store for the GAME-18 research API.

No legacy DB, schema, credentials, or deployment integration. Every mutation
runs under a PostgreSQL transaction; campaign row locks arbitrate processes.
"""
from contextlib import contextmanager
from copy import copy,deepcopy
from threading import RLock
from pathlib import Path
from secrets import randbits
from hmac import compare_digest
from uuid import UUID
import os
from psycopg.conninfo import conninfo_to_dict
from .persistence import DB, LOGIN, token, valid_token, digest as token_digest, password_hash, password_ok
from .saves18 import Campaign, restore_private, digest, canonical, parse_move, VERSION, ROLES, MAX_STEPS, verify_engine
from .macro_lab import SCENARIOS
from .npc20 import office_move,VERSION as NPC_VERSION
from .saves18 import empty

NPC_ID='internal:npc20'
NPC_LOGIN='!internal:npc20'
from .headquarters15 import known_targets
from .checkpoints18 import INTERVAL, make_checkpoint, restore_with_fallback
from datetime import timedelta
import logging
LOG=logging.getLogger(__name__)

SCHEMA_FILE=Path(__file__).with_name('schema18.sql')
DATABASES=('economy_research18','economy_research18_test')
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
        if not dsn:raise ValueError('ECONOMY_RESEARCH18_DSN required')
        cfg=conninfo_to_dict(dsn)
        if cfg.get('dbname') not in DATABASES:raise ValueError('dedicated research database required')
        self.database=cfg['dbname']
        super().__init__(dsn)
        self._cache_lock=RLock();self._cache=None
    @contextmanager
    def tx(self,require_schema=True):
        with super().tx() as c:
            if c.execute('SELECT current_database() AS name').fetchone()['name']!=self.database:
                raise Unavailable('wrong database')
            # Reject a database containing legacy game tables even if named
            # like a research DB. Never run DDL or touch any legacy table.
            if c.execute("SELECT EXISTS(SELECT 1 FROM pg_class WHERE relname LIKE 'eg\\_%' ESCAPE '\\' AND relkind IN ('r','p')) AS legacy").fetchone()['legacy']:
                raise Unavailable('legacy database detected')
            if c.execute("SELECT EXISTS(SELECT 1 FROM pg_class WHERE left(relname,4)='r16_' AND relkind IN ('r','p')) AS prior").fetchone()['prior']:raise Unavailable('previous research database detected')
            c.execute("SET LOCAL search_path TO public, pg_catalog")
            if require_schema:
                self.check_schema(c)
                if not c.execute("SELECT to_regclass('public.r18_lifecycle') IS NOT NULL AND to_regclass('public.r18_checkpoints') IS NOT NULL AND to_regclass('public.r20_solo') IS NOT NULL AS ready").fetchone()['ready']:raise Unavailable('research extension not initialized')
            yield c
    def init(self):
        with self.tx(require_schema=False) as c:
            c.execute('SELECT pg_advisory_xact_lock(6041802)')
            if c.execute("SELECT to_regclass('public.r18_meta') AS rel").fetchone()['rel']:
                self.check_schema(c)
            c.execute(SCHEMA_FILE.read_text(encoding='utf-8'),prepare=False)
            self.check_schema(c)
    def check_schema(self,c):
        row=c.execute('SELECT schema_version FROM r18_meta WHERE singleton').fetchone()
        if not row or row['schema_version']!=1:raise Unavailable('unsupported schema')
    def health(self):
        with self.tx():pass
    def rate_limit(self,key,limit=12):
        with self.tx() as c:
            c.execute('DELETE FROM r18_auth_limits WHERE until_at<=now()')
            row=c.execute("""INSERT INTO r18_auth_limits(key,hits,until_at) VALUES(%s,1,now()+interval '10 minutes')
                ON CONFLICT(key) DO UPDATE SET hits=r18_auth_limits.hits+1
                RETURNING hits""",(key,)).fetchone()
            return row['hits']<=limit
    def create_user(self,login,password,max_users=200):
        if not LOGIN.fullmatch(login):raise ValueError('invalid login')
        h=password_hash(password)
        with self.tx() as c:
            c.execute('SELECT pg_advisory_xact_lock(6041803)')
            if c.execute('SELECT count(*) AS n FROM r18_users WHERE id<>%s',(NPC_ID,)).fetchone()['n']>=max_users:return None
            return c.execute('INSERT INTO r18_users(id,login,password_hash) VALUES(%s,%s,%s) ON CONFLICT(login) DO NOTHING RETURNING id,login',(token(),login,h)).fetchone()
    def authenticate(self,login,password):
        if not LOGIN.fullmatch(login):return None
        with self.tx() as c:
            row=c.execute('SELECT id,login,password_hash FROM r18_users WHERE login=%s',(login,)).fetchone()
        h=row['password_hash'] if row else '00'*16+':'+'00'*32
        good=password_ok(password,h)
        return {'id':row['id'],'login':row['login']} if row and good else None
    def issue_session(self,uid):
        if uid==NPC_ID:raise ValueError('internal participant')
        raw=token()
        with self.tx() as c:
            c.execute('SELECT id FROM r18_users WHERE id=%s FOR UPDATE',(uid,))
            c.execute('DELETE FROM r18_sessions WHERE expires_at<=now()')
            c.execute("""DELETE FROM r18_sessions WHERE token_hash IN (SELECT token_hash FROM r18_sessions
                WHERE user_id=%s ORDER BY expires_at DESC OFFSET 4)""",(uid,))
            c.execute("INSERT INTO r18_sessions VALUES(%s,%s,now()+interval '7 days')",(token_digest(raw),uid))
        return raw
    def user(self,raw):
        if not valid_token(raw):return None
        with self.tx() as c:
            return c.execute("""SELECT u.id,u.login FROM r18_sessions s JOIN r18_users u ON u.id=s.user_id
                 WHERE s.token_hash=%s AND s.expires_at>now() AND u.id<>%s""",(token_digest(raw),NPC_ID)).fetchone()
    def logout(self,raw):
        if valid_token(raw):
            with self.tx() as c:c.execute('DELETE FROM r18_sessions WHERE token_hash=%s',(token_digest(raw),))
    def member(self,c,key,uid,lock=False):
        if not valid_token(key):raise Missing('campaign')
        if lock:
            # Acquire the campaign lock first, then read a fresh READ COMMITTED
            # snapshot. Joining lifecycle in the locking statement can return
            # stale renewal flags if another transaction only changes lifecycle.
            locked=c.execute("""SELECT g.id FROM r18_campaigns g JOIN r18_members m ON m.campaign_id=g.id
                WHERE g.id=%s AND m.user_id=%s FOR UPDATE OF g""",(key,uid)).fetchone()
            if not locked:raise Missing('campaign')
        row=c.execute("""SELECT g.*,m.role,s.policy_version AS solo_policy,l.invite_status,l.invite_until,l.decision_until,l.renew_cb,l.renew_fin,clock_timestamp() AS db_now FROM r18_campaigns g JOIN r18_members m ON m.campaign_id=g.id JOIN r18_lifecycle l ON l.campaign_id=g.id LEFT JOIN r20_solo s ON s.campaign_id=g.id
                 WHERE g.id=%s AND m.user_id=%s""",(key,uid)).fetchone()
        if not row:raise Missing('campaign')
        if row['engine']!=VERSION:raise Unavailable('unsupported engine')
        return row
    def members(self,c,key):
        return {r['role']:r['user_id'] for r in c.execute('SELECT role,user_id FROM r18_members WHERE campaign_id=%s',(key,)).fetchall()}
    def summary(self,row,uid):
        status=row['invite_status']
        if status=='PENDING' and row['invite_until']<=row['db_now']:status='EXPIRED'
        due=row['decision_until'];solo=row.get('solo_policy') is not None
        if solo and row['solo_policy']!=NPC_VERSION:raise Unavailable('unsupported NPC policy')
        return {'id':row['id'],'name':row['name'],'role':row['role'],'scenario':row['scenario'],'engine':row['engine'],
                'mode':'solo' if solo else 'cooperative','revision':row['revision'],'waiting':status!='ACCEPTED','owner':row['owner_id']==uid,
                'invite_status':status,'invite_until':row['invite_until'].isoformat(),
                'decision_until':due.isoformat() if due else None,'deadline_expired':not solo and due is not None and due<=row['db_now'],
                'renew_requested':row['renew_'+row['role']]}
    def list(self,uid):
        with self.tx() as c:
            rows=c.execute("""SELECT g.id,g.name,g.scenario,g.engine,g.revision,g.accepted_at,g.owner_id,m.role,s.policy_version AS solo_policy,l.invite_status,l.invite_until,l.decision_until,l.renew_cb,l.renew_fin,clock_timestamp() AS db_now
                 FROM r18_campaigns g JOIN r18_members m ON m.campaign_id=g.id JOIN r18_lifecycle l ON l.campaign_id=g.id LEFT JOIN r20_solo s ON s.campaign_id=g.id
                 WHERE m.user_id=%s ORDER BY g.created_at DESC""",(uid,)).fetchall()
            return [self.summary(r,uid) for r in rows]
    def create(self,uid,key,name,role,scenario,partner_login):
        request_key(key)
        if type(name) is not str or not 1<=len(name.strip())<=64 or role not in ROLES or scenario not in SCENARIOS or type(partner_login) is not str or not LOGIN.fullmatch(partner_login):raise ValueError('invalid campaign')
        name=name.strip()
        fingerprint=digest({'name':name,'role':role,'scenario':scenario,'partner_login':partner_login})
        with self.tx() as c:
            partner=c.execute('SELECT id FROM r18_users WHERE login=%s',(partner_login,)).fetchone()
            if not partner or partner['id']==uid:raise Conflict('invalid partner')
            # Lock in one deterministic order; prevents quota races/deadlocks.
            users=sorted([uid,partner['id']])
            c.execute('SELECT id FROM r18_users WHERE id=ANY(%s) ORDER BY id FOR UPDATE',(users,)).fetchall()
            prior=c.execute('SELECT id,creation_hash FROM r18_campaigns WHERE owner_id=%s AND creation_key=%s',(uid,key)).fetchone()
            if prior:
                if not compare_digest(prior['creation_hash'],fingerprint):raise Conflict('key reused')
                return self.summary(self.member(c,prior['id'],uid),uid)
            for person in users:
                if c.execute("SELECT count(*) AS n FROM r18_members m JOIN r18_lifecycle l ON l.campaign_id=m.campaign_id WHERE m.user_id=%s AND (l.invite_status='ACCEPTED' OR (l.invite_status='PENDING' AND l.invite_until>clock_timestamp()))",(person,)).fetchone()['n']>=8:raise Conflict('campaign quota')
            game=token();seed=randbits(63)
            c.execute("""INSERT INTO r18_campaigns(id,owner_id,creation_key,creation_hash,name,engine,scenario,seed)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",(game,uid,key,fingerprint,name,VERSION,scenario,seed))
            other='fin' if role=='cb' else 'cb'
            c.execute('INSERT INTO r18_members VALUES(%s,%s,%s),(%s,%s,%s)',(game,role,uid,game,other,partner['id']))
            c.execute("INSERT INTO r18_lifecycle(campaign_id,invite_status,invite_until) VALUES(%s,'PENDING',clock_timestamp()+interval '48 hours')",(game,))
            return self.summary(self.member(c,game,uid),uid)
    def create_solo(self,uid,key,name,role):
        request_key(key)
        if uid==NPC_ID or type(name) is not str or not 1<=len(name.strip())<=64 or role not in ROLES:raise ValueError('invalid campaign')
        name=name.strip();fingerprint=digest({'name':name,'role':role,'mode':'solo'})
        with self.tx() as c:
            c.execute('SELECT id FROM r18_users WHERE id=%s FOR UPDATE',(uid,))
            prior=c.execute('SELECT id,creation_hash FROM r18_campaigns WHERE owner_id=%s AND creation_key=%s',(uid,key)).fetchone()
            if prior:
                if not compare_digest(prior['creation_hash'],fingerprint):raise Conflict('key reused')
                return self.summary(self.member(c,prior['id'],uid),uid)
            if c.execute("SELECT count(*) AS n FROM r18_members m JOIN r18_lifecycle l ON l.campaign_id=m.campaign_id WHERE m.user_id=%s AND (l.invite_status='ACCEPTED' OR (l.invite_status='PENDING' AND l.invite_until>clock_timestamp()))",(uid,)).fetchone()['n']>=8:raise Conflict('campaign quota')
            # Reserved login is outside the public login grammar. No password,
            # no session, no public registration or invitation path.
            c.execute('INSERT INTO r18_users(id,login,password_hash) VALUES(%s,%s,%s) ON CONFLICT(id) DO NOTHING',(NPC_ID,NPC_LOGIN,'disabled'))
            npc=c.execute('SELECT login,password_hash FROM r18_users WHERE id=%s',(NPC_ID,)).fetchone()
            if npc!={'login':NPC_LOGIN,'password_hash':'disabled'}:raise Unavailable('internal identity collision')
            game=token();seed=randbits(63);other='fin' if role=='cb' else 'cb'
            x=Campaign(seed,'baseline',{role:uid,other:NPC_ID})
            c.execute("""INSERT INTO r18_campaigns(id,owner_id,creation_key,creation_hash,name,engine,scenario,seed,envelope,accepted_at)
                VALUES(%s,%s,%s,%s,%s,%s,'baseline',%s,%s,now())""",(game,uid,key,fingerprint,name,VERSION,seed,x.export_private()))
            c.execute('INSERT INTO r18_members VALUES(%s,%s,%s),(%s,%s,%s)',(game,role,uid,game,other,NPC_ID))
            c.execute("INSERT INTO r18_lifecycle(campaign_id,invite_status,invite_until,decision_until) VALUES(%s,'ACCEPTED',clock_timestamp(),clock_timestamp()+interval '24 hours')",(game,))
            c.execute('INSERT INTO r20_solo(campaign_id,policy_version) VALUES(%s,%s)',(game,NPC_VERSION))
            return self.summary(self.member(c,game,uid),uid)
    def accept(self,uid,key):
        with self.tx() as c:
            row=self.member(c,key,uid,True)
            if row['owner_id']==uid:raise Conflict('partner must accept')
            if row['accepted_at'] is None:
                if self.summary(row,uid)['invite_status']!='PENDING':raise Conflict('invitation inactive')
                x=Campaign(row['seed'],row['scenario'],self.members(c,key))
                raw=x.export_private()
                c.execute('UPDATE r18_campaigns SET envelope=%s,accepted_at=now(),updated_at=now() WHERE id=%s',(raw,key))
                c.execute("UPDATE r18_lifecycle SET invite_status='ACCEPTED',decision_until=clock_timestamp()+%s WHERE campaign_id=%s",(self.duration(x),key))
            return self.summary(self.member(c,key,uid),uid)
    @staticmethod
    def duration(x):return timedelta(hours=2 if x.session.crisis() else 24)
    def invitation(self,uid,key,action):
        if action not in ('decline','cancel'):raise ValueError('invalid invitation action')
        with self.tx() as c:
            row=self.member(c,key,uid,True)
            if (action=='cancel')!=(row['owner_id']==uid):raise Conflict('wrong invitation role')
            status='DECLINED' if action=='decline' else 'CANCELLED'
            if row['invite_status']==status:return self.summary(row,uid)
            if self.summary(row,uid)['invite_status']!='PENDING':raise Conflict('invitation inactive')
            c.execute('UPDATE r18_lifecycle SET invite_status=%s WHERE campaign_id=%s',(status,key))
            return self.summary(self.member(c,key,uid),uid)
    def renew(self,uid,key,revision,deadline):
        if type(revision) is not int or type(deadline) is not str:raise ValueError('invalid renewal')
        with self.tx() as c:
            row=self.member(c,key,uid,True);status=self.summary(row,uid)
            if revision!=row['revision'] or deadline!=status['decision_until'] or not status['deadline_expired']:raise Conflict('stale or premature renewal')
            x=self.load(c,row)
            if x.session.finished():raise Conflict('campaign ended')
            col='renew_cb' if row['role']=='cb' else 'renew_fin'
            c.execute('UPDATE r18_lifecycle SET '+col+'=true WHERE campaign_id=%s',(key,))
            row=self.member(c,key,uid)
            if row['renew_cb'] and row['renew_fin']:
                c.execute('UPDATE r18_lifecycle SET decision_until=clock_timestamp()+%s,renew_cb=false,renew_fin=false WHERE campaign_id=%s',(self.duration(x),key))
            return self.summary(self.member(c,key,uid),uid)
    @staticmethod
    def _clone(x):
        # A detached snapshot. Never return the cached mutable session.
        y=copy(x);y._lock=RLock();y.session=deepcopy(x.session)
        y.history=deepcopy(x.history);y.pending=deepcopy(x.pending);y.players=dict(x.players)
        return y
    def _remember(self,key,raw,x):
        # One entry per store instance. The exact persisted envelope is the
        # key, not revision alone (pending moves share a revision). A failed
        # transaction cannot publish a different envelope to another reader.
        snapshot=self._clone(x)
        with self._cache_lock:self._cache=(key,raw,snapshot)
    def load(self,c,row):
        if row['accepted_at'] is None or row['envelope'] is None:raise Conflict('waiting for partner')
        raw=row['envelope'];key=row['id']
        with self._cache_lock:cached=self._cache
        try:
            if cached is not None and cached[0]==key and cached[1]==raw:
                if verify_engine()!=cached[2].source:raise ValueError('manifest mismatch')
                x=self._clone(cached[2])
            else:
                ck=c.execute('SELECT packed FROM r18_checkpoints WHERE campaign_id=%s AND revision<=%s',(key,row['revision'])).fetchone()
                x=restore_with_fallback(raw,ck['packed'] if ck else None)
                self._remember(key,raw,x)
        except (ValueError,TypeError,KeyError,OverflowError,RecursionError) as exc:raise Unavailable('invalid private save') from exc
        if (NPC_ID in x.players.values()) != (row.get('solo_policy') is not None):raise Unavailable('inconsistent solo identity')
        if row.get('solo_policy') is not None:
            if row['solo_policy']!=NPC_VERSION or x.players.get(row['role'])==NPC_ID or x.players.get('fin' if row['role']=='cb' else 'cb')!=NPC_ID or x.pending:raise Unavailable('invalid solo metadata')
        if x.revision!=row['revision'] or x.seed!=row['seed'] or x.scenario!=row['scenario'] or x.players!=self.members(c,key):
            raise Unavailable('save metadata mismatch')
        return x
    def view(self,uid,key):
        with self.tx() as c:
            row=self.member(c,key,uid,True)
            out=self.summary(row,uid)
            if out['waiting']:return out
            x=self.load(c,row);role=row['role']
            v=x.public_view(uid,role)
            v['observation_only']=not x.session.finished() and (role not in x._active() if out['mode']=='solo' else not x._active())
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
            receipt=c.execute("""SELECT request_hash,revision,result_revision,outcome FROM r18_receipts
                 WHERE campaign_id=%s AND role=%s AND request_key=%s""",(key,role,request)).fetchone()
            if receipt:
                if not compare_digest(receipt['request_hash'],fingerprint):raise Conflict('request key reused')
                return {k:receipt[k] for k in ('revision','result_revision','outcome')}
            if row['revision']!=revision:raise Conflict('stale revision')
            if self.summary(row,uid)['deadline_expired']:raise Conflict('deadline expired')
            if c.execute('SELECT 1 FROM r18_receipts WHERE campaign_id=%s AND role=%s AND revision=%s',(key,role,revision)).fetchone():
                raise Conflict('already submitted')
            x=self.load(c,row)
            if role not in x._active() or x.session.finished():raise Conflict('office unavailable')
            if row.get('solo_policy') is not None:
                other='fin' if role=='cb' else 'cb'
                # Decide before seeing the human proposal. Both moves are
                # committed in the same DB transaction with one human receipt.
                agent=office_move(x,other)
                outcome=x.submit(uid,role,revision,move)
                if outcome=='PENDING':outcome=x.submit(NPC_ID,other,revision,agent)
                if outcome!='COMMITTED':raise Unavailable('solo barrier incomplete')
            else:outcome=x.submit(uid,role,revision,move)
            return self._persist_receipt(c,key,role,request,revision,fingerprint,x,outcome)

    def observe(self,uid,key,request,revision):
        """One explicit spectator step only after both offices have departed."""
        request_key(request)
        if type(revision) is not int or not 0<=revision<MAX_STEPS:raise ValueError('invalid revision')
        fingerprint=digest({'revision':revision,'operation':'observe'})
        with self.tx() as c:
            row=self.member(c,key,uid,True);role=row['role']
            receipt=c.execute("""SELECT request_hash,revision,result_revision,outcome FROM r18_receipts
                 WHERE campaign_id=%s AND role=%s AND request_key=%s""",(key,role,request)).fetchone()
            if receipt:
                if not compare_digest(receipt['request_hash'],fingerprint):raise Conflict('request key reused')
                return {k:receipt[k] for k in ('revision','result_revision','outcome')}
            if row['revision']!=revision:raise Conflict('stale revision')
            x=self.load(c,row)
            if x.pending or x.session.finished():raise Conflict('observation unavailable')
            if row.get('solo_policy') is not None:
                if role in x._active():raise Conflict('observation unavailable')
                other='fin' if role=='cb' else 'cb'
                if other in x._active():
                    if x.submit(NPC_ID,other,revision,office_move(x,other))!='COMMITTED':raise Unavailable('solo observation incomplete')
                else:x.advance_departed(revision)
            else:
                if x._active():raise Conflict('observation unavailable')
                x.advance_departed(revision)
            return self._persist_receipt(c,key,role,request,revision,fingerprint,x,'COMMITTED')

    def _persist_receipt(self,c,key,role,request,revision,fingerprint,x,outcome):
        raw=x.export_private()
        c.execute('UPDATE r18_campaigns SET envelope=%s,revision=%s,updated_at=now() WHERE id=%s',(raw,x.revision,key))
        if outcome=='COMMITTED':
            c.execute('UPDATE r18_lifecycle SET decision_until=clock_timestamp()+%s,renew_cb=false,renew_fin=false WHERE campaign_id=%s',(self.duration(x),key))
            if x.revision%INTERVAL==0:
                try:packed=make_checkpoint(x)
                except (ValueError,TypeError,OverflowError,RecursionError):LOG.warning('Checkpoint not created; journal retained')
                else:c.execute('INSERT INTO r18_checkpoints(campaign_id,revision,packed) VALUES(%s,%s,%s) ON CONFLICT(campaign_id) DO UPDATE SET revision=excluded.revision,packed=excluded.packed,created_at=now()',(key,x.revision,packed))
        c.execute("""INSERT INTO r18_receipts(campaign_id,role,request_key,request_hash,revision,result_revision,outcome)
             VALUES(%s,%s,%s,%s,%s,%s,%s)""",(key,role,request,fingerprint,revision,x.revision,outcome))
        self._remember(key,raw,x)
        return {'revision':revision,'result_revision':x.revision,'outcome':outcome}

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--init',action='store_true',required=True);p.parse_args()
    ResearchDB(os.environ.get('ECONOMY_RESEARCH18_DSN')).init()
    print('GAME-18 research schema ready')
