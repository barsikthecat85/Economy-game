import unittest
from dataclasses import replace
from datetime import timedelta
from economy.calendar_lab import START
from economy.core import CB,Fin,advance
from economy.structural_session16 import StructuralSession
from economy.supply16_4d import Supply,SupplyParameters,Disruption,KINDS
from economy.supply_session16 import SupplySession,SupplyLab,VERSION
from economy.terminal16_4d import SupplyHeadquarters
from economy.research import accounting
from economy.saves16 import verify_engine,ENGINE_REGISTRY

class Supply16Test(unittest.TestCase):
    def test_inventory_and_recovery(self):
        p=SupplyParameters(event_probability=0,buffer_max=.2)
        x=Supply(p);x.active=[Disruption('fuel',.15,START,15)]
        for i in range(10):
            x.daily(1,START+timedelta(days=i))
        self.assertAlmostEqual(x.fuel_inventory,0)
        self.assertGreater(x.month()['fuel_shortage_pct'],0)
        self.assertEqual(x.month()['global_oil_pressure'],0)
        for i in range(10,30):x.daily(1,START+timedelta(days=i))
        self.assertAlmostEqual(x.fuel_inventory,.2)
        self.assertFalse(x.active)
        x.close(x.month())
        x.daily(1,START+timedelta(days=30))
        self.assertEqual(x.month()['fuel_shortage_pct'],0)
        self.assertEqual(x.month()['fuel_cost_pressure'],0)
    def test_independent_supply_channels(self):
        for kind in KINDS:
            x=Supply(SupplyParameters(event_probability=0))
            x.active=[Disruption(kind,.10,START,15)]
            x.daily(1,START)
            r=x.month()
            self.assertEqual(r['global_oil_pressure']>0,kind=='global_supply')
            self.assertEqual(r['digital_gap_pct']>0,kind=='digital')
            self.assertEqual(r['power_gap_pct']>0,kind=='power')
            self.assertEqual(r['logistics_gap_pct']>0,kind=='logistics')
    def test_seed_repeatability(self):
        a,b=Supply(),Supply()
        for i in range(1200):
            d=START+timedelta(days=i)
            self.assertEqual(a.daily(17,d),b.daily(17,d))
        self.assertEqual(a,b)
        self.assertGreater(a.count,0)
    def test_disabled_reference_equivalence(self):
        x=StructuralSession.create(166000,'baseline')
        y=SupplySession.create(166000,'baseline',supply_parameters=SupplyParameters(enabled=False))
        for _ in range(30):
            self.assertEqual(x.step(),y.step())
            self.assertEqual(x.state,y.state)
        self.assertEqual(x.closed_months,y.closed_months)
        self.assertNotIn(VERSION,ENGINE_REGISTRY)
        verify_engine()
    def test_pure_macro_channels_and_premium_unwind(self):
        x=SupplySession.create(166000,'baseline',supply_parameters=SupplyParameters(event_probability=0))
        s=x.state
        lab=x._make_lab()
        neutral,nl=advance(s,CB(s.rate,0,0),Fin(),lab=lab)
        oil,ol=advance(s,CB(s.rate,0,0),Fin(),lab=replace(lab,oil_premium=.03))
        self.assertGreater(oil.oil,neutral.oil)
        # Compare external function on identical base inputs: constant
        # premium is not reapplied, its disappearance reverses the increment.
        result=(s.external,s.war,s.sanctions,60.,[])
        b=lab.external(s,result)[3]
        self.assertAlmostEqual(replace(lab,oil_premium=.03,previous_oil_premium=.03).external(s,result)[3],b)
        self.assertLess(replace(lab,previous_oil_premium=.03).external(s,result)[3],b)
        fuel,fl=advance(s,CB(s.rate,0,0),Fin(),lab=replace(lab,fuel_shortage=2.,fuel_cost=3.))
        self.assertEqual(fuel.oil,neutral.oil)
        self.assertLess(fl['research_macro']['supply_growth_contribution'],0)
        self.assertGreater(fl['research_macro']['supply_cpi_contribution'],0)
        digital,dl=advance(s,CB(s.rate,0,0),Fin(),lab=replace(lab,digital_gap=2.))
        self.assertEqual(digital.oil,neutral.oil)
        self.assertLess(dl['research_macro']['supply_growth_contribution'],0)
        for a,l in ((oil,ol),(fuel,fl),(digital,dl)):accounting(s,a,l)
    def test_actual_calendar_report_and_help(self):
        x=SupplySession.create(166000,'baseline',supply_parameters=SupplyParameters(event_probability=0))
        x.supply.active=[Disruption('fuel',.1,x.day,20)]
        self.assertIsNone(x.view()['supply_report'])
        while len(x.closed_months)<2:x.step()
        for n,l in x.closed_months:
            self.assertEqual(l['version'],VERSION)
            self.assertGreaterEqual(l['supply']['fuel_shortage_pct'],0)
        v=x.view()
        self.assertEqual(v['supply_report']['period'],'2026-12')
        self.assertTrue(all(p['due']<=v['date'] for p in v['publications']))
        for role in ('cb','fin'):
            page=SupplyHeadquarters(role,x).page()
            self.assertIn('Перебои поставок и инфраструктурные риски',page)
            self.assertIn('Справка: Дефицит топлива, %',page)
        x.settlement.check(x.capitalization.quantities)
