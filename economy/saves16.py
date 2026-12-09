"""GAME-16 research save contract, not connected to production or HTTP.

Only trusted server-side callers may use the private envelope. Replay stores
explicit decisions, not arbitrary serialized objects. The pinned source
manifest refuses silent changes to an accepted engine.
"""
from copy import deepcopy
from dataclasses import asdict, fields, is_dataclass
from datetime import date
from hashlib import sha1,sha256
from pathlib import Path
from math import isfinite
import json
from threading import RLock
from types import MappingProxyType
from .core import Fin,VERSION as LEGACY_VERSION
from .calendar_lab import CBAction,FinAction
from .authority12 import Order
from .game14 import AdvisorSession,VERSION
from .macro_lab import SCENARIOS

SCHEMA=1
RNG_CONTRACT='calendar-v1+legacy-core-v0.5.0'
SOURCE_REVISION='f3f4688076693f12adf710d40fe01f01f7cc32f9'
ENGINE_REGISTRY=MappingProxyType({
    LEGACY_VERSION:('production-db','existing persistence loader only'),
    VERSION:('replay-v1',SOURCE_REVISION),
})
MANIFEST=MappingProxyType({
'economy/__init__.py':'48c056c1e75e0fd77cef841bda73927a42cf5d8e',
'economy/game14.py':'c1418b5f5a4e7e5ec56ea107313f3ef64565f67b',
'economy/game13.py':'bd5fa86f77a0efe4c574c7d18547493d56640f8c',
'economy/game12_fx.py':'a6578553fe965bf76c777bb5ea730702356088ff',
'economy/game12.py':'4546d3019e6dc3a411cb9403200ef7eae98dc482',
'economy/game11.py':'2b34579d13c466707620a0fef1d109d7c4eb04e3',
'economy/calendar_lab.py':'6d561bea5736593be8fb8d3d531a692be0f599b5',
'economy/core.py':'dee3dc8804e0f87f7f72b21ba6facc3c979febc0',
'economy/authority12.py':'c860b29d0304a0ed5b5111586cbbd4810bc6d943',
'economy/advisors14.py':'4cefa6217180b1879bc5d0d6986b3df15fc58503',
'economy/agents13.py':'155a53e02f8e5299684b3a863445db8d9081e023',
'economy/settlement13.py':'b8e240dbbb13e14704b5ca17e75f7ff7b1740a35',
'economy/fx12.py':'a143ad9b17c3a9843f4af5aaa36766aeea294572',
'economy/escalation12.py':'0e0081eb09ede8a23e6ea4f98b03a44eb00361ce',
'economy/facilities12.py':'c017329e2ba35237cc0203d676bb52b6b9c434de',
'economy/events11.py':'78d196e2dc8d094fe28a9793ced2125a37f2fc00',
'economy/society11.py':'6134d61c29d55276c3ba11ee34b686c8d6c629da',
'economy/market_feedback11.py':'778c8b8cc7960268cedece88aee87c36a4831394',
'economy/market_engine.py':'ea70378947a938951fbfab95e683153048313822',
'economy/corporate_lab.py':'dcfc9753db945843561fd30e16a9370423e1da26',
'economy/balance_lab.py':'60db8fd25c6e9f4d7c0129c30f35457e541e23fa',
'economy/macro_lab.py':'4b189060d824408a6fcfbc4ea7674f68b2429150',
'economy/macro_history.py':'5650c538a82966226a8bd215b0aea04f27089a9f',
'economy/credit.py':'6f206baad884f40fcda2903275594c6f711e0b65',
'economy/fiscal.py':'745626ad085210b817a8befaa860decb7f1cc1cb',
'economy/external.py':'13adc45002bf1cdd15d014789e16728e1bd79944',
'economy/institutions.py':'a052024e3d5eace541dbe50fa756526e0cc92717',
'economy/calibration.py':'327973738d06741d4b549734f1ca3dc772be13dd',
'economy/reference09_2.py':'d01cf9c2c16fe208d10c8a26e553e7011da6d3c7',
'data/start.json':'3887e2f9a73c594630665577630d2815976e0c13',
'data/calendar_research.json':'d612fb154aa0e7b80258fd2a27424c3874b703f5',
'data/events11.json':'1d462c48fb3391f0e31f3a38b2a1569e2203ab23',
'data/macro_history.json':'baf8313bb0f8ee56f55c6a8e5ace0e489bd4f507',
'data/fiscal_baseline.json':'c7a8cfd3d265d1b9c6a48b949cc3804b10134dcc',
'data/external_baseline.json':'bcd3975ad86499a43949bd80bcb3e32dd2a8c506',
'data/ruonia_calibration.json':'2fe60814588dc8d1a68d009415bb853821e11ad7',
'data/macro_reference09_2.json':'e6291059373b5d8260fed90dc1bdb08e350886d1',
})
ROLES=('cb','fin')
MAX_STEPS=1500
MAX_SAVE_BYTES=8*1024*1024
ROOT=Path(__file__).resolve().parents[1]

def canonical(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(obj):
    return sha256(canonical(obj).encode('utf-8')).hexdigest()
def verify_engine(root=ROOT):
    # Git blob identity, computed from bytes; SHA256 identifies the manifest.
    for path,expected in MANIFEST.items():
        raw=(root/path).read_bytes()
        blob=sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
        if blob!=expected:raise ValueError('engine source differs: '+path)
    return digest(dict(MANIFEST))

def private_state(obj):
    """Stable tagged encoding for a checksum only; never deserialized."""
    if obj is None or type(obj) in (str,int,bool):return obj
    if type(obj) is float:
        if not isfinite(obj):raise ValueError('nonfinite state')
        return obj
    if isinstance(obj,date):return ['date',obj.isoformat()]
    if is_dataclass(obj):
        return ['dataclass',type(obj).__module__,type(obj).__qualname__,[[f.name,private_state(getattr(obj,f.name))] for f in fields(obj)]]
    if type(obj) is dict:
        return ['map',sorted([[private_state(k),private_state(v)] for k,v in obj.items()],key=lambda row:canonical(row[0]))]
    if type(obj) in (list,tuple):
        return [type(obj).__name__,[private_state(v) for v in obj]]
    if type(obj) in (set,frozenset):
        return [type(obj).__name__,sorted((private_state(v) for v in obj),key=canonical)]
    raise ValueError('unsupported engine state type: '+type(obj).__name__)
def state_digest(session):
    return digest(private_state(session))

def exact(obj,keys):
    if type(obj) is not dict or set(obj)!=set(keys):raise ValueError('invalid fields')
    return obj
def number(x):
    if type(x) not in (int,float) or not isfinite(x):raise ValueError('invalid number')
    return x
def optional_number(x):
    return None if x is None else number(x)
def text_or_none(x):
    if x is not None and (type(x) is not str or not x or len(x)>256):raise ValueError('invalid target')
    return x

def parse_move(role,move):
    exact(move,('decision','orders'))
    d=move['decision'];orders=move['orders']
    if type(orders) is not list or len(orders)>4:raise ValueError('invalid order list')
    if role=='cb':
        exact(d,('rate','emergency'))
        if type(d['emergency']) is not bool:raise ValueError('invalid emergency')
        action=CBAction(rate=optional_number(d['rate']),emergency=d['emergency'])
    elif role=='fin':
        if d is None:action=FinAction()
        else:
            exact(d,[f.name for f in fields(Fin)])
            action=FinAction(Fin(**{k:number(v) for k,v in d.items()}))
    else:raise ValueError('invalid role')
    parsed=[]
    for o in orders:
        exact(o,('kind','amount','target'))
        kind=text_or_none(o['kind'])
        if kind is None:raise ValueError('invalid instrument')
        parsed.append(Order(role,kind,number(o['amount']),text_or_none(o['target'])))
    return action,tuple(parsed)

def empty(role):
    return {'decision':{'rate':None,'emergency':False} if role=='cb' else None,'orders':[]}
def move_for(role,action=None,orders=()):
    if role=='cb':
        a=action or CBAction()
        if type(a) is not CBAction or a.repo_request is not None or a.prudential is not None or a.inspect is not None:raise ValueError('unsupported CB fields')
        d={'rate':a.rate,'emergency':a.emergency}
    elif role=='fin':
        a=action or FinAction()
        if type(a) is not FinAction:raise ValueError('wrong finance action')
        d=asdict(a.proposal) if a.proposal is not None else None
    else:raise ValueError('invalid role')
    if any(type(o) is not Order or o.role!=role for o in orders):raise ValueError('wrong order role')
    result={'decision':d,'orders':[{'kind':o.kind,'amount':o.amount,'target':o.target} for o in orders]}
    parse_move(role,result)
    return result

def transition(session,moves):
    exact(moves,ROLES)
    cb,oc=parse_move('cb',moves['cb']);fin,of=parse_move('fin',moves['fin'])
    candidate=deepcopy(session)
    candidate.step(cb,fin,orders=oc+of)
    if candidate.day<=session.day:raise ValueError('nonadvancing transition')
    return candidate

class Campaign:
    """Fixed two-role research campaign and an in-process atomic barrier.

    The caller must provide an identity authenticated outside this module.
    Multi-process transaction and persistence remain separate release gates.
    """
    def __init__(self,seed,scenario,players):
        if type(seed) is not int or not 0<=seed<2**63 or scenario not in SCENARIOS:raise ValueError('invalid scenario or seed')
        exact(players,ROLES)
        if any(type(p) is not str or not p or len(p)>128 for p in players.values()) or players['cb']==players['fin']:raise ValueError('invalid players')
        self.source=verify_engine()
        self.seed=seed;self.scenario=scenario;self.players=dict(players)
        self.session=AdvisorSession.create(seed,scenario)
        self.history=[];self.pending={};self._lock=RLock()
    @property
    def revision(self):return len(self.history)
    def _active(self):
        return tuple(r for r in ROLES if not getattr(self.session.state.institutions,r+'_departed'))
    def _authorize(self,player,role):
        if role not in ROLES or self.players[role]!=player:raise ValueError('unauthorized role')
    def submit(self,player,role,revision,move):
        with self._lock:
            self._authorize(player,role)
            if type(revision) is not int or revision!=self.revision:raise ValueError('stale revision')
            if self.session.finished() or self.revision>=MAX_STEPS:raise ValueError('campaign ended')
            if role not in self._active():raise ValueError('office departed')
            # Validate schema before copy; normalize/copy to detach caller input.
            parse_move(role,move);move=deepcopy(move)
            if role in self.pending:
                if self.pending[role]==move:return 'PENDING'
                raise ValueError('already submitted')
            # Exact engine validation on a detached transition. No outcome is
            # returned to the caller; private results are discarded.
            single={r:empty(r) for r in ROLES};single[role]=move
            transition(self.session,single)
            pending={**self.pending,role:move}
            for r in ROLES:
                if r not in self._active():pending[r]=empty(r)
            if set(pending)!=set(ROLES):
                self.pending=pending;return 'PENDING'
            self._commit(pending)
            return 'COMMITTED'
    def advance_departed(self,revision):
        """Trusted server only: continue if both offices have departed."""
        with self._lock:
            if type(revision) is not int or revision!=self.revision or self._active() or self.session.finished() or self.revision>=MAX_STEPS:raise ValueError('cannot advance')
            self._commit({r:empty(r) for r in ROLES})
    def _commit(self,moves):
        next_session=transition(self.session,moves)
        record={'revision':self.revision,'date':self.session.day.isoformat(),
                'moves':deepcopy(moves),'next_date':next_session.day.isoformat(),
                'state_sha256':state_digest(next_session)}
        self.history.append(record);self.session=next_session;self.pending={}
    def public_view(self,player,role):
        with self._lock:
            self._authorize(player,role)
            v=self.session.view()
            allowed=('date','next_date','crisis','meeting','emergency_available','announced_rate','usd_indicative',
                     'publications','news','market_tape','monthly_closes','finished','society','capitalization','indicative_market','external_crisis','version')
            out={k:deepcopy(v[k]) for k in allowed}
            a=v['authority'];ad=v['advisors']
            out['authority']={'staff_remaining':a['staff_remaining'][role],
                'pending_orders':[deepcopy(o) for o in a['pending_orders'] if o['role']==role]}
            if role=='cb':out['authority']['disclosure_report']=deepcopy(a['disclosure_report'])
            out['advisors']={k:[deepcopy(z) for z in ad[k] if ad['departments'][z['department']]['role']==role] for k in ('forecasts','recommendations')}
            out['advisors']['investigations']=[deepcopy(z) for z in ad['investigations'] if z['role']==role]
            out['revision']=self.revision;out['submitted']=role in self.pending
            out['own_pending']=deepcopy(self.pending.get(role));out['office_active']=role in self._active()
            return out
    def export_private(self):
        with self._lock:
            payload={'schema':SCHEMA,'engine':VERSION,'engine_revision':SOURCE_REVISION,'manifest_sha256':self.source,
                'rng_contract':RNG_CONTRACT,'seed':self.seed,'scenario':self.scenario,'players':dict(self.players),
                'revision':self.revision,'history':deepcopy(self.history),'pending':deepcopy(self.pending),
                'state_sha256':state_digest(self.session)}
            return canonical({'payload':payload,'sha256':digest(payload)})

def no_duplicates(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError('duplicate JSON key')
        out[k]=v
    return out
def reject_constant(value):
    raise ValueError('nonfinite JSON value')
def restore_private(raw):
    """Trusted storage only. Hash detects corruption, not malicious tampering."""
    if type(raw) is not str or len(raw.encode('utf-8'))>MAX_SAVE_BYTES:raise ValueError('invalid save size')
    outer=json.loads(raw,object_pairs_hook=no_duplicates,parse_constant=reject_constant)
    exact(outer,('payload','sha256'));p=outer['payload']
    exact(p,('schema','engine','engine_revision','manifest_sha256','rng_contract','seed','scenario','players','revision','history','pending','state_sha256'))
    if type(p['schema']) is not int or p['schema']!=SCHEMA or p['engine']!=VERSION or p['engine_revision']!=SOURCE_REVISION or p['rng_contract']!=RNG_CONTRACT:raise ValueError('unsupported save version')
    if outer['sha256']!=digest(p):raise ValueError('save checksum mismatch')
    if type(p['history']) is not list or type(p['revision']) is not int or p['revision']!=len(p['history']) or not 0<=p['revision']<=MAX_STEPS:raise ValueError('invalid history')
    x=Campaign(p['seed'],p['scenario'],p['players'])
    if x.source!=p['manifest_sha256']:raise ValueError('manifest mismatch')
    for row in p['history']:
        exact(row,('revision','date','moves','next_date','state_sha256'))
        if type(row['revision']) is not int or row['revision']!=x.revision or row['date']!=x.session.day.isoformat():raise ValueError('broken history order')
        x._commit(row['moves'])
        if x.history[-1]!=row:raise ValueError('replay divergence')
    if state_digest(x.session)!=p['state_sha256']:raise ValueError('final state mismatch')
    if type(p['pending']) is not dict or len(p['pending'])>1 or any(r not in x._active() for r in p['pending']):raise ValueError('invalid pending barrier')
    for role,move in p['pending'].items():
        if x.submit(x.players[role],role,x.revision,move)!='PENDING':raise ValueError('invalid pending state')
    return x
