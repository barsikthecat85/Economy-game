import unittest
from dataclasses import replace
from economy.core import Firm
from economy.game14 import AdvisorSession
from economy.structural_session16 import StructuralSession,Assumptions,invest_month,VERSION
from economy.terminal16_4c import StructuralHeadquarters
from economy.research import accounting
from economy.saves16 import verify_engine,ENGINE_REGISTRY

class StructuralSession16Test(unittest.TestCase):
    def firm(self):
        return Firm('test',1.,2.,3.,.5,.5,fixed_assets=10.,maturities=(.1,)*10,rating='BBB')
    def test_paid_capex_and_installation_lag(self):
        p=Assumptions(depreciation_annual=0)
        f=self.firm();g,q,r=invest_month(f,[],0,5,1,.1,p)
        self.assertGreater(r['paid'],0)
        self.assertEqual(r['commissioned'],0)
        self.assertEqual(g.ebitda,f.ebitda)
        self.assertAlmostEqual(g.cash+r['paid'],f.cash)
        self.assertAlmostEqual(g.fixed_assets,f.fixed_assets+r['paid'])
        self.assertEqual(q[0][0],3)
        for t in (1,2):
            g,q,r=invest_month(g,q,t,5,1,.1,p)
            self.assertEqual(r['commissioned'],0)
        old=g;g,q,r=invest_month(g,q,3,5,1,.1,p)
        self.assertGreater(r['commissioned'],0)
        self.assertGreater(g.ebitda,old.ebitda)
        self.assertAlmostEqual(r['opening_installed']+r['commissioned'],r['closing_installed'])
    def test_higher_rate_cash_buffer_and_failed_issuer(self):
        f=self.firm();p=Assumptions()
        _,_,low=invest_month(f,[],0,5,1,.1,p)
        _,_,high=invest_month(f,[],0,35,5,.9,p)
        self.assertGreater(low['paid'],high['paid'])
        _,_,illiquid=invest_month(replace(f,cash=.01),[],0,5,1,.1,p)
        self.assertEqual(illiquid['paid'],0)
        dead=replace(f,status='bankrupt')
        self.assertEqual(invest_month(dead,[],0,5,1,.1,p)[0],dead)
    def test_disabled_equivalent(self):
        x=AdvisorSession.create(165000,'credit_crisis')
        y=StructuralSession.create(165000,'credit_crisis',Assumptions(enabled=False))
        for _ in range(24):
            self.assertEqual(x.step(),y.step())
            self.assertEqual(x.state,y.state)
        self.assertEqual(x.closed_months,y.closed_months)
        self.assertNotIn(VERSION,ENGINE_REGISTRY)
        verify_engine()
    def test_calendar_release_and_accounting(self):
        x=StructuralSession.create(165000,'baseline')
        self.assertIsNone(x.view()['structural'])
        old=x.state
        while len(x.closed_months)<2:
            before=len(x.closed_months)
            x.step()
            if len(x.closed_months)>before:
                n,l=x.closed_months[-1];accounting(old,n,l);old=n
                self.assertEqual(l['version'],VERSION)
                self.assertGreaterEqual(l['structural']['capex_paid'],0)
                self.assertEqual(l['structural']['capital_commissioned'],0)
                self.assertTrue(all(p['due']<=x.day.isoformat() for p in x.view()['publications']))
            x.settlement.check(x.capitalization.quantities)
        v=x.view()
        self.assertEqual(v['version'],VERSION)
        self.assertEqual(v['structural']['period'],'2026-12')
        self.assertGreaterEqual(x.supplier_receipts,v['structural']['value']['capex_paid'])
        for role in ('cb','fin'):
            html=StructuralHeadquarters(role,x).page()
            self.assertIn('Инвестиции и производственный капитал',html)
            self.assertIn('Справка: Оплаченные инвестиции',html)
            self.assertIn('2026-12',html)
    def test_ipo_existing_and_cash_are_separate(self):
        # Exercise the actual instrument path under original consent/demand
        # constraints. Search a fixed small set; do not force consent or funds.
        from economy.authority12 import Order
        x=StructuralSession.create(165000,'baseline')
        submitted=False
        for _ in range(100):
            if x.finished():break
            eligible=[f for f in x.state.firms if f.name not in x.listed and f.status=='active' and f.rating in ('AAA','AA','A','BBB','BB') and f.name.split(' / borrower-',1)[0] in ('Нефтегазовый сектор','Металлургия','Девелоперы','Транспорт','Розница')]
            if eligible and not submitted and x.staff_remaining('fin')>=2:
                target=eligible[0].name
                x.step(orders=(Order('fin','ipo',.05,target),))
                submitted=True
            else:x.step()
            if x.listing_records:break
            if submitted and x.orders[-1]['status']=='REJECTED':submitted=False
        self.assertTrue(x.listing_records)
        rec=x.listing_records[0]
        self.assertGreater(rec['primary_proceeds'],0)
        self.assertAlmostEqual(x.issued_proceeds,x.settlement.total_primary)
        self.assertAlmostEqual(x.listing_existing_shares,sum(z['existing_shares'] for z in x.listing_records))
        x.settlement.check(x.capitalization.quantities)
