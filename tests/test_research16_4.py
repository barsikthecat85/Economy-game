import unittest
from copy import deepcopy
from economy.research16_4 import P,POLICIES,cells,split,policy,observations
from economy.report16_4 import train_model,score,validate,describe
from economy.game14 import AdvisorSession
from economy.headquarters15 import released_reports,known_targets

class PairedBalance16Test(unittest.TestCase):
    def test_registered_matrix(self):
        grid=cells();self.assertEqual(len(grid),100)
        self.assertEqual(len(grid)*(len(POLICIES)-1),500)
        self.assertEqual(sum(split(seed)=='train' for _,seed in grid),60)
        self.assertEqual(sum(split(seed)=='holdout' for _,seed in grid),40)
        chunks=[grid[i::P['shards']] for i in range(P['shards'])]
        self.assertEqual(sum(map(len,chunks)),100)
        self.assertEqual(len({x for chunk in chunks for x in chunk}),100)
        with self.assertRaises(AssertionError):validate([])
    def test_observed_only_and_authority(self):
        x=AdvisorSession.create(160400,'credit_crisis')
        v=x.view()
        o=observations(v,released_reports(x,v),known_targets(x,v,'fin'),{'cb':True,'fin':True})
        for forbidden in ('seed','scenario','latent','state','future','closed_months'):
            self.assertNotIn(forbidden,o)
        for name in POLICIES:
            memory={}
            a,b,orders=policy(name,deepcopy(o),memory)
            y=AdvisorSession.create(160400,'credit_crisis')
            y.step(a,b,orders=orders)
            _,_,again=policy(name,o,memory);self.assertFalse(again)
            off=o|{'active':{'cb':False,'fin':False}}
            a,b,orders=policy(name,off,{})
            self.assertIsNone(a.rate);self.assertIsNone(b.proposal);self.assertFalse(orders)
    def test_challenger_fit_and_score(self):
        # Original point 8, persistence 4, truth 5: registered grid picks .25.
        train=[['monetary','short',8.,4.,3.,9.,5.,15] for _ in range(40)]
        model=train_model(train)
        self.assertEqual(model['alpha'],.25)
        self.assertEqual(model['halfwidth'],0.)
        test=[['monetary','short',8.,4.,3.,9.,6.,15]]
        result=score(test,model,'monetary')
        self.assertEqual(result['challenger']['mae'],1.)
        self.assertEqual(result['challenger']['coverage_pct'],0.)
        self.assertEqual(result['original']['mae'],2.)
        self.assertEqual(result['persistence']['mae'],2.)
    def test_distributions(self):
        self.assertEqual(describe([1,2,3])['median'],2)
        self.assertIsNone(describe([]))
