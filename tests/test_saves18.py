import json,unittest
from concurrent.futures import ThreadPoolExecutor
from economy.saves18 import (Campaign,restore_private,empty,move_for,state_digest,
    ENGINE_REGISTRY,MANIFEST,VERSION,LEGACY_VERSION,verify_engine,digest,canonical)
from economy.calendar_lab import CBAction,FinAction
from economy.authority12 import Order
from economy.core import Fin

PLAYERS={'cb':'user-a','fin':'user-b'}

class Save18Test(unittest.TestCase):
    def create(self,scenario='baseline'):
        return Campaign(1000,scenario,PLAYERS)
    def pair(self,x,cb=None,fin=None):
        revision=x.revision
        a=x.submit('user-a','cb',revision,cb or empty('cb'))
        self.assertEqual(a,'PENDING')
        self.assertEqual(x.submit('user-b','fin',revision,fin or empty('fin')),'COMMITTED')
    def test_registry_and_manifest(self):
        self.assertEqual(ENGINE_REGISTRY[LEGACY_VERSION][0],'production-db')
        self.assertEqual(ENGINE_REGISTRY[VERSION][0],'replay-v2')
        self.assertEqual(verify_engine(),digest(dict(MANIFEST)))
        with self.assertRaises(TypeError):ENGINE_REGISTRY['new']=('new','new')
    def test_pending_save_and_role_isolation(self):
        x=self.create()
        cb=move_for('cb',orders=(Order('cb','guidance',.15),))
        before=state_digest(x.session)
        self.assertEqual(x.submit('user-a','cb',0,cb),'PENDING')
        self.assertEqual(x.submit('user-a','cb',0,cb),'PENDING')
        self.assertEqual(state_digest(x.session),before)
        a=x.public_view('user-a','cb');b=x.public_view('user-b','fin')
        self.assertEqual(a['own_pending'],cb)
        self.assertIsNone(b['own_pending'])
        self.assertFalse(b['submitted'])
        self.assertNotIn('disclosure_report',b['authority'])
        for bad in ('seed','history','policy_pending','manifest_sha256','players','latent','foreign_signal'):
            self.assertNotIn(bad,b)
        with self.assertRaises(ValueError):x.public_view('user-a','fin')
        y=restore_private(x.export_private())
        self.assertEqual(y.export_private(),x.export_private())
        fin=move_for('fin',FinAction(Fin(long_share=.4)),(Order('fin','auction2',.02),))
        for z in (x,y):self.assertEqual(z.submit('user-b','fin',0,fin),'COMMITTED')
        self.assertEqual(x.export_private(),y.export_private())
        self.assertEqual(x.revision,1)
    def test_permutation_and_concurrent_barrier(self):
        x=self.create();y=self.create();z=self.create()
        cb=move_for('cb',orders=(Order('cb','repo7',.1),))
        fin=move_for('fin',orders=(Order('fin','auction2',.02),))
        self.pair(x,cb,fin)
        self.assertEqual(y.submit('user-b','fin',0,fin),'PENDING')
        self.assertEqual(y.submit('user-a','cb',0,cb),'COMMITTED')
        with ThreadPoolExecutor(max_workers=2) as pool:
            a=pool.submit(z.submit,'user-a','cb',0,cb)
            b=pool.submit(z.submit,'user-b','fin',0,fin)
            self.assertEqual(sorted([a.result(),b.result()]),['COMMITTED','PENDING'])
        self.assertEqual(x.export_private(),y.export_private())
        self.assertEqual(x.export_private(),z.export_private())
    def test_reject_invalid_atomically(self):
        x=self.create();before=x.export_private()
        invalid=[{'decision':{'rate':50,'emergency':False},'orders':[]},
                 {'decision':{'rate':None,'emergency':False},'orders':[{'kind':'auction2','amount':.02,'target':None}]},
                 {'decision':{'rate':None,'emergency':False},'orders':[{'kind':'guidance','amount':True,'target':None}]}]
        for move in invalid:
            with self.assertRaises(ValueError):x.submit('user-a','cb',0,move)
            self.assertEqual(x.export_private(),before)
        with self.assertRaises(ValueError):x.submit('user-b','cb',0,empty('cb'))
        self.pair(x)
        with self.assertRaises(ValueError):x.submit('user-a','cb',0,empty('cb'))
    def test_monthly_and_crisis_replay(self):
        for scenario in ('baseline','credit_crisis'):
            x=self.create(scenario);crisis_days=0
            for _ in range(24):
                if x.session.finished():break
                d=x.session.day;crisis=x.session.crisis()
                self.pair(x)
                if crisis:
                    self.assertEqual((x.session.day-d).days,1);crisis_days+=1
                if x.session.closed_months and (scenario=='baseline' or crisis_days):break
            self.assertTrue(x.session.closed_months)
            if scenario=='credit_crisis':self.assertGreater(crisis_days,0)
            y=restore_private(x.export_private())
            self.assertEqual(state_digest(x.session),state_digest(y.session))
            self.assertEqual(x.export_private(),y.export_private())
            self.pair(x);self.pair(y)
            self.assertEqual(x.export_private(),y.export_private())
    def test_cross_version_rejection(self):
        from economy.saves16 import Campaign as Old,restore_private as old_restore
        old=Old(1000,'baseline',PLAYERS)
        with self.assertRaises(ValueError):restore_private(old.export_private())
        with self.assertRaises(ValueError):old_restore(self.create().export_private())
    def test_corruption_and_version(self):
        x=self.create();self.pair(x)
        data=json.loads(x.export_private())
        data['payload']['seed']=99
        with self.assertRaises(ValueError):restore_private(canonical(data))
        data=json.loads(x.export_private())
        data['payload']['engine']=LEGACY_VERSION;data['sha256']=digest(data['payload'])
        with self.assertRaises(ValueError):restore_private(canonical(data))
        data=json.loads(x.export_private())
        data['payload']['history'][0]['state_sha256']='0'*64;data['sha256']=digest(data['payload'])
        with self.assertRaises(ValueError):restore_private(canonical(data))
        with self.assertRaises(ValueError):restore_private('{"payload":{},"payload":{},"sha256":"x"}')

if __name__=='__main__':unittest.main()
