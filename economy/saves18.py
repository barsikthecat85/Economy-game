"""GAME-18 versioned, isolated replay contract. No legacy migration."""
from copy import deepcopy
from hashlib import sha1
from threading import RLock
from types import MappingProxyType
import json
from .saves16 import (Campaign as PreviousCampaign, MANIFEST as PREVIOUS_MANIFEST,
    ENGINE_REGISTRY as PREVIOUS_REGISTRY, ROOT, LEGACY_VERSION, ROLES, MAX_STEPS,
    MAX_SAVE_BYTES, canonical,digest,private_state,state_digest,exact,parse_move,
    empty,move_for,no_duplicates,reject_constant,SCENARIOS)
from .integrated17 import IntegratedSession,VERSION

SCHEMA=2
SOURCE_REVISION='da3dddacf461a759623cb24a8b20166b8f1beba3'
RNG_CONTRACT='calendar-v1+legacy-core-v0.5.0+aggregate-supply-shock-v1+integrated17'
MANIFEST=MappingProxyType(dict(PREVIOUS_MANIFEST)|{"economy/integrated17.py":"fa04f20138f88cf9a4a98b7ff51f760b6689041e","economy/structural_session16.py":"5879dfb36536d1cf6cef0d12f2d9ddbbfc7ef401","economy/structural16_4b.py":"697c753e0594c41f9e3629a9554811301efcba58","economy/supply_session16.py":"9ce7390851dfa028e11007e01576c0a8d504672f","economy/supply16_4d.py":"1462ddd6422952e9c0d24ece8d5f5bdcec351454"})
ENGINE_REGISTRY=MappingProxyType(dict(PREVIOUS_REGISTRY)|{VERSION:('replay-v2',SOURCE_REVISION)})
def verify_engine(root=ROOT):
    for path,expected in MANIFEST.items():
        raw=(root/path).read_bytes()
        blob=sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
        if blob!=expected:raise ValueError('engine source differs: '+path)
    return digest(dict(MANIFEST))

class Campaign(PreviousCampaign):
    """Fixed roles and original transaction barrier; new pinned session."""
    def __init__(self,seed,scenario,players):
        if type(seed) is not int or not 0<=seed<2**63 or scenario not in SCENARIOS:raise ValueError('invalid scenario or seed')
        exact(players,ROLES)
        if any(type(p) is not str or not p or len(p)>128 for p in players.values()) or players['cb']==players['fin']:raise ValueError('invalid players')
        self.source=verify_engine()
        self.seed=seed;self.scenario=scenario;self.players=dict(players)
        self.session=IntegratedSession.create(seed,scenario)
        self.history=[];self.pending={};self._lock=RLock()
    def public_view(self,player,role):
        with self._lock:
            out=super().public_view(player,role)
            v=self.session.view()
            for k in ('structural','supply_report','supply_notices','game17','gdp17'):
                out[k]=deepcopy(v[k])
            return out
    def export_private(self):
        with self._lock:
            payload={'schema':SCHEMA,'engine':VERSION,'engine_revision':SOURCE_REVISION,'manifest_sha256':self.source,
                'rng_contract':RNG_CONTRACT,'seed':self.seed,'scenario':self.scenario,'players':dict(self.players),
                'revision':self.revision,'history':deepcopy(self.history),'pending':deepcopy(self.pending),
                'state_sha256':state_digest(self.session)}
            return canonical({'payload':payload,'sha256':digest(payload)})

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
