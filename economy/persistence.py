"""PostgreSQL storage; one transaction per command; no game state in process memory."""
from contextlib import contextmanager
from threading import BoundedSemaphore
from hashlib import sha256, scrypt
from hmac import compare_digest
from pathlib import Path
import json, os, secrets, re
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from .core import CB,Fin,VERSION,encode,decode,start
from .session import Session

SCHEMA=Path(__file__).with_name('schema.sql')
LOGIN=re.compile(r'[a-z0-9_]{3,32}',re.ASCII)
TOKEN=re.compile(r'[A-Za-z0-9_-]{43}',re.ASCII)
def token(): return secrets.token_urlsafe(32)
def digest(value): return sha256(value.encode()).hexdigest()
def valid_token(value): return isinstance(value,str) and TOKEN.fullmatch(value) is not None
def password_hash(password):
    salt=secrets.token_bytes(16)
    return salt.hex()+':'+scrypt(password.encode(),salt=salt,n=16384,r=8,p=1,dklen=32).hex()
def password_ok(password,stored):
    try:
        salt,h=stored.split(':')
        result=scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1,dklen=32)
        return compare_digest(result,bytes.fromhex(h))
    except (ValueError,TypeError): return False

def jsonstate(s): return Jsonb(json.loads(encode(s)))
def state(obj): return decode(json.dumps(obj,ensure_ascii=False))
def decision(role,payload): return (CB if role=='cb' else Fin)(**payload)
def finished(s,role): return s.turn>=49 or (s.institutions.cb_departed if role=='cb' else s.institutions.fin_departed)

class DBBusy(RuntimeError): pass

class DB:
    def __init__(self,dsn):
        if not dsn: raise ValueError('ECONOMY_DATABASE_URL required')
        self.dsn=dsn
        limit=int(os.getenv('ECONOMY_DB_CONCURRENCY','3'))
        if not 1<=limit<=3: raise ValueError('DB concurrency must be 1–3')
        self.slots=BoundedSemaphore(limit)
    @contextmanager
    def tx(self):
        if not self.slots.acquire(timeout=3): raise DBBusy('database busy')
        try:
            with psycopg.connect(self.dsn,row_factory=dict_row,connect_timeout=5) as conn:
                conn.execute("SET LOCAL statement_timeout = '10s'")
                conn.execute("SET LOCAL lock_timeout = '5s'")
                yield conn
        finally:
            self.slots.release()
    def init(self):
        with self.tx() as c:
            c.execute("SELECT pg_advisory_xact_lock(6040701)")
            c.execute(SCHEMA.read_text(encoding='utf-8'),prepare=False)
    def rate_limit(self,key,limit=12):
        # Commit before authentication outcome, so failed attempts count too.
        with self.tx() as c:
            c.execute("DELETE FROM eg_auth_limits WHERE until_at < now()")
            row=c.execute("""INSERT INTO eg_auth_limits(key,hits,until_at) VALUES(%s,1,now()+interval '10 minutes')
                ON CONFLICT(key) DO UPDATE SET hits=eg_auth_limits.hits+1
                RETURNING hits""",(key,)).fetchone()
            return row['hits']<=limit
    def create_user(self,login,password,max_users=200):
        h=password_hash(password)
        with self.tx() as c:
            c.execute("SELECT pg_advisory_xact_lock(6040702)")
            if c.execute("SELECT count(*) AS n FROM eg_users").fetchone()['n']>=max_users: return None
            uid=token()
            row=c.execute("INSERT INTO eg_users(id,login,password_hash) VALUES(%s,%s,%s) ON CONFLICT(login) DO NOTHING RETURNING id,login",(uid,login,h)).fetchone()
            return row
    def authenticate(self,login,password):
        with self.tx() as c:
            row=c.execute("SELECT id,login,password_hash FROM eg_users WHERE login=%s",(login,)).fetchone()
        # Dummy hash work for unknown login.
        h=row['password_hash'] if row else '00'*16+':'+'00'*32
        good=password_ok(password,h)
        return {'id':row['id'],'login':row['login']} if row and good else None
    def issue_session(self,uid):
        raw=token()
        with self.tx() as c:
            c.execute("SELECT id FROM eg_users WHERE id=%s FOR UPDATE",(uid,))
            c.execute("DELETE FROM eg_sessions WHERE expires_at<=now()")
            c.execute("""DELETE FROM eg_sessions WHERE token_hash IN (SELECT token_hash FROM eg_sessions
                WHERE user_id=%s ORDER BY expires_at DESC OFFSET 4)""",(uid,))
            c.execute("INSERT INTO eg_sessions VALUES(%s,%s,now()+interval '7 days')",(digest(raw),uid))
        return raw
    def user(self,raw):
        if not valid_token(raw): return None
        with self.tx() as c:
            return c.execute("""SELECT u.id,u.login FROM eg_sessions s JOIN eg_users u ON u.id=s.user_id
             WHERE s.token_hash=%s AND s.expires_at>now()""",(digest(raw),)).fetchone()
    def logout(self,raw):
        if valid_token(raw):
            with self.tx() as c: c.execute("DELETE FROM eg_sessions WHERE token_hash=%s",(digest(raw),))

def lock_user(c,uid):
    c.execute("SELECT id FROM eg_users WHERE id=%s FOR UPDATE",(uid,))
def quota(c,uid):
    return c.execute("SELECT count(*) AS n FROM eg_players WHERE user_id=%s",(uid,)).fetchone()['n']<8

def create_game(c,uid,name,role,mode,seed,contest=None,invite=None):
    key=token(); s=start(seed)
    c.execute("""INSERT INTO eg_games(id,owner_id,name,mode,engine,state,initial_state,turn,contest_id,invite_hash)
      VALUES(%s,%s,%s,%s,%s,%s,%s,0,%s,%s)""",(key,uid,name,mode,VERSION,jsonstate(s),jsonstate(s),contest,digest(invite) if invite else None))
    c.execute("INSERT INTO eg_players VALUES(%s,%s,%s)",(key,role,uid))
    return key

def game_row(c,key,uid,lock=False):
    # Lock only game row; membership predicate doesn't expose non-member games.
    return c.execute("""SELECT g.*,p.role FROM eg_games g JOIN eg_players p ON p.game_id=g.id
      WHERE g.id=%s AND p.user_id=%s"""+(" FOR UPDATE OF g" if lock else ""),(key,uid)).fetchone()

def load_session(c,row,history=True):
    if row['engine']!=VERSION: raise ValueError('Несовместимая версия ядра')
    players={r['role']:r['user_id'] for r in c.execute("SELECT role,user_id FROM eg_players WHERE game_id=%s",(row['id'],)).fetchall()}
    pending={r['role']:decision(r['role'],r['payload']) for r in c.execute("SELECT role,payload FROM eg_decisions WHERE game_id=%s AND turn=%s",(row['id'],row['turn'])).fetchall()}
    session=Session(state(row['state']),'cooperative' if row['mode']=='cooperative' else 'solo',players,pending)
    if history:
        for h in c.execute("SELECT * FROM eg_turns WHERE game_id=%s ORDER BY turn",(row['id'],)).fetchall():
            session.history.append({'turn':h['turn']-1,'state':state(h['state']),'ledger':h['ledger'],'decisions':{k:decision(k,v) for k,v in h['decisions'].items()}})
    return session

def score(s,role):
    # Game score only; identical formula for both roles, completion separate.
    return round(max(0,100-4*abs(s.inflation-4)-3*max(0,2-s.gdp_growth)-min(30,5*s.arrears)-20*int(s.systemic_crisis)-10*int(s.institutions.cb_departed if role=='cb' else s.institutions.fin_departed)),2)
