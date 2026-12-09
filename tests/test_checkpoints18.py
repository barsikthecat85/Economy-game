import json,unittest,zlib
from unittest.mock import patch
from economy.checkpoints18 import (make_checkpoint,restore_fast,restore_with_fallback,decode,ordered_state,unpack)
from economy.saves18 import Campaign,empty,canonical,digest,state_digest,restore_private,move_for
from economy.authority12 import Order

PLAYERS={'cb':'cb-user','fin':'fin-user'}

class Checkpoint18Test(unittest.TestCase):
    def fixture(self,scenario='baseline'):
        x=Campaign(1000,scenario,PLAYERS)
        for i in range(8):x._commit({'cb':empty('cb'),'fin':empty('fin')})
        ck=make_checkpoint(x)
        for i in range(3):x._commit({'cb':empty('cb'),'fin':empty('fin')})
        x.submit(PLAYERS['cb'],'cb',x.revision,move_for('cb',orders=(Order('cb','guidance',.15),)))
        return x,ck
    def test_roundtrip_suffix_and_next_turn(self):
        for scenario in ('baseline','credit_crisis'):
            x,ck=self.fixture(scenario);raw=x.export_private()
            calls=[];original=Campaign._commit
            def counted(obj,moves):
                calls.append(obj.revision);return original(obj,moves)
            with patch.object(Campaign,'_commit',counted):y=restore_fast(raw,ck)
            self.assertEqual(calls,[8,9,10])
            self.assertEqual(y.export_private(),raw)
            self.assertEqual(y.export_private(),restore_private(raw).export_private())
            for z in (x,y):z.submit(PLAYERS['fin'],'fin',z.revision,empty('fin'))
            self.assertEqual(x.export_private(),y.export_private())
    def test_fallback_and_anchor(self):
        x,ck=self.fixture();raw=x.export_private()
        for bad in (b'bad',ck+b'extra'):
            with self.assertRaises((ValueError,zlib.error)):restore_fast(raw,bad)
            self.assertEqual(restore_with_fallback(raw,bad).export_private(),raw)
        p=unpack(ck);p['prefix_sha256']='0'*64
        bad=zlib.compress(canonical(p).encode())
        with self.assertRaises(ValueError):restore_fast(raw,bad)
        self.assertEqual(restore_with_fallback(raw,bad).export_private(),raw)
        tampered=json.loads(raw);tampered['payload']['state_sha256']='0'*64
        tampered['sha256']=digest(tampered['payload'])
        with self.assertRaises(ValueError):restore_with_fallback(canonical(tampered),ck)
    def test_allowlist_and_order(self):
        with self.assertRaises(ValueError):decode(['dataclass','os','system',[]])
        obj={'z':1,'a':{'b':2,'a':3}}
        restored=decode(ordered_state(obj))
        self.assertEqual(list(restored),['z','a'])
        self.assertEqual(list(restored['a']),['b','a'])
    def test_no_pending_checkpoint(self):
        x,ck=self.fixture()
        with self.assertRaises(ValueError):make_checkpoint(x)
