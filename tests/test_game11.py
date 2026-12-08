import unittest,math,json
from collections import Counter
from datetime import timedelta
from dataclasses import replace
from economy.events11 import catalog,select,COUNTS,followup
from economy.calendar_lab import START,CBAction
from economy.game11 import EventSession,EventMarketLab
from economy.society11 import Society,HOUSEHOLDS,INVESTORS
from economy.market_feedback11 import auction_feedback,Capitalization
from economy.corporate_lab import lab_start
from economy.core import CB,Fin,advance
from economy.research import accounting
from economy.research11 import run_campaign

class EventTests(unittest.TestCase):
    def test_catalog(self):
        c=catalog();self.assertEqual(len(c),220);self.assertEqual(Counter(x.category for x in c),COUNTS)
        self.assertEqual(len({x.body for x in c}),220);self.assertEqual(len({x.title for x in c}),220)
    def test_cooldown_determinism_and_no_effect(self):
        last={};neutral=0;contrary=0
        for i in range(1485):
            d=START+timedelta(days=i);x=select(12,d,last)
            self.assertEqual(x,select(12,d,last))
            if x['template'] in last:self.assertGreaterEqual((d-last[x['template']]).days,28)
            last[x['template']]=d
            neutral+=int(x['magnitude']==0);contrary+=int(x['bias']*x['magnitude']<0)
            if x['channel']=='none':self.assertEqual((x['magnitude'],x['expected']),(0,0))
            self.assertGreaterEqual((x['due']-d).days,3)
            self.assertLessEqual((x['due']-d).days,14)
            self.assertEqual(followup(x)['parent_id'],x['id'])
        self.assertGreater(len(last),200);self.assertGreater(neutral,300);self.assertGreater(contrary,30)
    def test_no_future_and_inspection(self):
        x=EventSession.create(4);before=x.view();self.assertEqual(before,x.view())
        self.assertEqual(x.cases,{})
        key=before['news'][-1]['id'];x.step(CBAction(inspect=key))
        v=x.view()
        self.assertTrue(any(p['kind']=='inspection' for p in v['publications']))
        for n in v['news']:
            self.assertFalse(set(n)&{'magnitude','expected','bias','channel','due'})
        self.assertNotIn('cases',v);self.assertNotIn('latent',v);self.assertNotIn('seed',v)
        for e in x.latent:self.assertGreaterEqual(e['due'],x.day)
    def test_same_news_under_daily_vs_weekly(self):
        a=EventSession.create(19);b=EventSession.create(19,'credit_crisis')
        while a.state.turn<1:a.step()
        while b.state.turn<1:b.step()
        self.assertEqual(a.cases,b.cases);self.assertEqual(a.news,b.news)
    def test_replay(self):
        a=EventSession.create(31);b=EventSession.create(31)
        for i in range(20):
            self.assertEqual(a.step(),b.step())
            self.assertEqual(a.state,b.state)
        self.assertEqual(a.cases,b.cases)
    def test_market_surprise_and_neutral(self):
        x=EventSession.create(1)
        a=x.view();x._reaction('none',2);self.assertEqual(a,x.view())
        x._reaction('geo',-1)
        self.assertLess(x.equity_quote,a['indicative_market']['stock_index'])
        self.assertGreater(x.yield_quote,a['indicative_market']['yield_10y'])
        self.assertLess(x.society.risk_appetite,50)
        self.assertLess(x.society.household['equity_households'],x.society.household['workers'])
    def test_household_divergence_and_allocation(self):
        s=lab_start();a=Society();n=replace(s,rate=20,inflation=4,expectations=4)
        a.month(s,n,{},0)
        self.assertGreater(a.household['savers'],a.household['borrowers'])
        self.assertAlmostEqual(sum(HOUSEHOLDS.values()),1);self.assertAlmostEqual(sum(INVESTORS.values()),1)
        a.reallocate(n);old=a.allocation['retail']['equities']
        a.reallocate(replace(n,yield_10y=n.yield_10y+3))
        self.assertLess(a.allocation['retail']['equities'],old)
        self.assertAlmostEqual(sum(a.allocation['retail'].values()),1)
    def test_auction_counterfactual(self):
        s=lab_start()
        def book(t,offer,demand,accepted,cut):
            return dict(tenor=t,offer=offer,demand=demand,accepted=accepted,cutoff_yield=cut)
        strong={'books':[book(2,1,3,1,13.7),book(10,1,3,1,13.7)]}
        weak={'books':[book(2,1,.4,.4,14.7),book(10,1,.4,.4,14.7)]}
        empty={'books':[book(2,0,1,0,None),book(10,1,.2,0,None)]}
        a,b,la=auction_feedback(s,14,14,strong);c,d,lb=auction_feedback(s,14,14,weak)
        self.assertLess(b,14);self.assertGreater(d,14)
        self.assertGreater(d,b)
        a,b,l=auction_feedback(s,14,14,empty)
        self.assertEqual(a,14);self.assertIsNone(l['tenors']['2']['coverage'])
        self.assertGreater(b,14);self.assertIsNone(l['tenors']['10']['tail_pp'])
        self.assertEqual(l['tenors']['10']['status'],'NO_FILL')
    def test_cap_identity(self):
        s=lab_start();c=Capitalization();a=c.view(s.sector_indices)
        self.assertAlmostEqual(a['capitalization_gdp_pct'],25)
        b=c.view(tuple(p*2 for p in s.sector_indices))
        self.assertAlmostEqual(b['capitalization_trn'],2*a['capitalization_trn'])
        self.assertAlmostEqual(sum(b['sector_value_trn'].values()),b['capitalization_trn'])
        c.advance(replace(s,gdp_growth=2,inflation=4),31)
        self.assertLess(c.view(s.sector_indices)['capitalization_gdp_pct'],25)
    def test_full_campaign(self):
        r=run_campaign(1000,'credit_crisis')
        self.assertEqual(r['primary_events'],1485);self.assertEqual(r['months'],49)
        self.assertGreater(r['unique_templates'],200);self.assertGreater(r['neutral'],300)

    def test_auction_reprices_accounting_market_without_refunding(self):
        class NoFeedback(EventMarketLab):
            def auction_feedback(self,s,y2,y10,auction):
                return y2,y10,{'origin':'CONTROL','tenors':{}}
        s=lab_start(1000)
        cb=CB(s.rate);fin=Fin()
        a,l=advance(s,cb,fin,lab=EventMarketLab(announced_rate=s.rate))
        b,m=advance(s,cb,fin,lab=NoFeedback(announced_rate=s.rate))
        accounting(s,a,l);accounting(s,b,m)
        self.assertEqual(l['auction'],m['auction'])
        self.assertEqual((a.debt,a.cash,a.fund),(b.debt,b.cash,b.fund))
        self.assertNotEqual(a.yield_10y,b.yield_10y)
        self.assertNotEqual(a.bond_index,b.bond_index)
        self.assertNotEqual(a.stock_index,b.stock_index)
        self.assertEqual(l['market']['days'][-1]['yield_10y'],a.yield_10y)
