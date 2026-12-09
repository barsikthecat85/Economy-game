"""Private, bounded, allowlisted checkpoints for the pinned research engine.

The journal remains authoritative. Never accept checkpoints from a client.
No pickle, executable constructors selected by user input, or dynamic module
names from serialized data. The fixed manifest defines the trusted classes.
"""
from datetime import date
from dataclasses import fields,is_dataclass
from importlib import import_module
from functools import lru_cache
import json,zlib,logging
from .saves18 import (Campaign,IntegratedSession,MANIFEST,VERSION,SOURCE_REVISION,SCHEMA,RNG_CONTRACT,
    MAX_SAVE_BYTES,MAX_STEPS,canonical,digest,private_state,state_digest,exact,no_duplicates,reject_constant,
    restore_private,parse_move)

INTERVAL=8
MAX_RAW=64*1024*1024
MAX_COMPRESSED=16*1024*1024
LOG=logging.getLogger(__name__)

@lru_cache(maxsize=1)
def types():
    out={}
    for path in MANIFEST:
        if not path.startswith('economy/') or not path.endswith('.py'):continue
        module=import_module(path[:-3].replace('/','.'))
        for cls in vars(module).values():
            if isinstance(cls,type) and is_dataclass(cls) and cls.__module__==module.__name__:
                out[(cls.__module__,cls.__qualname__)]=cls
    return out

def decode(node,depth=0):
    if depth>100:raise ValueError('checkpoint nesting')
    if node is None or type(node) in (str,int,bool,float):return node
    if type(node) is not list or not node:raise ValueError('invalid checkpoint node')
    tag=node[0]
    if tag=='date' and len(node)==2:return date.fromisoformat(node[1])
    if tag=='dataclass' and len(node)==4:
        cls=types().get((node[1],node[2]))
        if cls is None:raise ValueError('unapproved checkpoint type')
        fs=fields(cls)
        if [f.name for f in fs]!=[row[0] for row in node[3]]:raise ValueError('checkpoint fields')
        args={k:decode(v,depth+1) for k,v in node[3]}
        obj=cls(**{f.name:args[f.name] for f in fs if f.init})
        for f in fs:
            if not f.init and getattr(obj,f.name)!=args[f.name]:raise ValueError('derived checkpoint field')
        return obj
    if len(node)!=2 or type(node[1]) is not list:raise ValueError('checkpoint collection')
    if tag=='map':
        out={}
        for k,v in node[1]:
            k=decode(k,depth+1)
            if k in out:raise ValueError('duplicate checkpoint key')
            out[k]=decode(v,depth+1)
        return out
    factory={'list':list,'tuple':tuple,'set':set,'frozenset':frozenset}.get(tag)
    if factory is None:raise ValueError('unknown checkpoint tag')
    return factory(decode(v,depth+1) for v in node[1])

def ordered_state(obj):
    # Preserve dictionary insertion order as well as exact types. The canonical
    # state checksum sorts mappings, but future engine iteration may use order.
    if type(obj) is dict:return ['map',[[ordered_state(k),ordered_state(v)] for k,v in obj.items()]]
    if is_dataclass(obj):
        return ['dataclass',type(obj).__module__,type(obj).__qualname__,[[f.name,ordered_state(getattr(obj,f.name))] for f in fields(obj)]]
    if type(obj) in (list,tuple):return [type(obj).__name__,[ordered_state(v) for v in obj]]
    return private_state(obj)

def make_checkpoint(campaign):
    if not campaign.revision or campaign.pending:raise ValueError('checkpoint requires committed boundary')
    state=ordered_state(campaign.session)
    anchor=campaign.history[-1]['state_sha256']
    if state_digest(campaign.session)!=anchor:raise ValueError('checkpoint state mismatch')
    payload={'format':2,'engine':VERSION,'source':SOURCE_REVISION,'manifest':campaign.source,
             'revision':campaign.revision,'prefix_sha256':digest(campaign.history),'state_sha256':anchor,'ordered_sha256':digest(state),'state':state}
    raw=canonical(payload).encode('utf-8')
    if len(raw)>MAX_RAW:raise ValueError('checkpoint too large')
    packed=zlib.compress(raw,3)
    if len(packed)>MAX_COMPRESSED:raise ValueError('compressed checkpoint too large')
    return packed

def unpack(packed):
    if not isinstance(packed,(bytes,bytearray,memoryview)) or len(packed)>MAX_COMPRESSED:raise ValueError('invalid checkpoint size')
    d=zlib.decompressobj()
    raw=d.decompress(bytes(packed),MAX_RAW+1)
    if len(raw)>MAX_RAW or not d.eof or d.unconsumed_tail or d.unused_data:raise ValueError('invalid compressed checkpoint')
    return json.loads(raw,object_pairs_hook=no_duplicates,parse_constant=reject_constant)

def restore_fast(raw,packed):
    if packed is None:return restore_private(raw)
    if type(raw) is not str or len(raw.encode('utf-8'))>MAX_SAVE_BYTES:raise ValueError('invalid save size')
    outer=json.loads(raw,object_pairs_hook=no_duplicates,parse_constant=reject_constant)
    exact(outer,('payload','sha256'));p=outer['payload']
    exact(p,('schema','engine','engine_revision','manifest_sha256','rng_contract','seed','scenario','players','revision','history','pending','state_sha256'))
    if type(p['schema']) is not int or p['schema']!=SCHEMA or p['engine']!=VERSION or p['engine_revision']!=SOURCE_REVISION or p['rng_contract']!=RNG_CONTRACT or digest(p)!=outer['sha256']:raise ValueError('invalid envelope')
    history=p['history'];rev=p['revision']
    if type(rev) is not int or type(history) is not list or not 0<=rev<=MAX_STEPS or rev!=len(history):raise ValueError('invalid history')
    ck=unpack(packed)
    exact(ck,('format','engine','source','manifest','revision','prefix_sha256','state_sha256','ordered_sha256','state'))
    n=ck['revision']
    if type(n) is not int or not 1<=n<=rev or ck['format']!=2 or ck['engine']!=VERSION or ck['source']!=SOURCE_REVISION or ck['manifest']!=p['manifest_sha256']:raise ValueError('invalid checkpoint version')
    if digest(history[:n])!=ck['prefix_sha256'] or history[n-1]['state_sha256']!=ck['state_sha256'] or digest(ck['state'])!=ck['ordered_sha256']:raise ValueError('checkpoint anchor mismatch')
    x=Campaign(p['seed'],p['scenario'],p['players'])
    if x.source!=p['manifest_sha256']:raise ValueError('manifest mismatch')
    session=decode(ck['state'])
    if type(session) is not IntegratedSession or session.state.seed!=x.seed or session.day.isoformat()!=history[n-1]['next_date'] or state_digest(session)!=ck['state_sha256']:raise ValueError('checkpoint decoded state mismatch')
    x.session=session;x.history=history[:n]
    for row in history[n:]:
        exact(row,('revision','date','moves','next_date','state_sha256'))
        if row['revision']!=x.revision or row['date']!=x.session.day.isoformat():raise ValueError('broken history order')
        x._commit(row['moves'])
        if x.history[-1]!=row:raise ValueError('replay divergence')
    if state_digest(x.session)!=p['state_sha256']:raise ValueError('final state mismatch')
    if type(p['pending']) is not dict or len(p['pending'])>1 or any(r not in x._active() for r in p['pending']):raise ValueError('invalid pending barrier')
    for role,move in p['pending'].items():
        if x.submit(x.players[role],role,x.revision,move)!='PENDING':raise ValueError('invalid pending state')
    return x

def restore_with_fallback(raw,packed):
    if packed is not None:
        try:return restore_fast(raw,packed)
        except (ValueError,TypeError,KeyError,IndexError,OverflowError,RecursionError,zlib.error):
            LOG.warning('Research checkpoint rejected; replaying authoritative journal')
    return restore_private(raw)
