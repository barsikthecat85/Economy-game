"""Presentation-only contracts on real sessions and synthetic disclosed facts."""
import unittest
from math import expm1
from economy.saves18 import Campaign,verify_engine
from economy.terminal18 import CooperativeHeadquarters
from economy.command21 import market,rate_control,actions,latest
from economy.calendar_lab import meetings

def network():
    return dict(id='fixture',mode='solo',submitted=False,deadline_expired=False,decision_until='2099-01-01',renew_requested=False,observation_only=False)
class Command21(unittest.TestCase):
    def test_solo_pages_preserve_sections_and_all_tools(self):
        for role in ('cb','fin'):
            x=Campaign(170100,'baseline',{'cb':'a','fin':'b'})
            v=x.session.view();h=CooperativeHeadquarters(role,session=x.session)
            page=h.page(network=network())
            self.assertIn('class="desk21"',page)
            for section in ('overview','decision','calendar','news','market','society','banks','fiscal','advisors','crisis','journal'):
                self.assertEqual(page.count('id="'+section+'"'),1)
            for key,tool in v['context_help']['actions'].items():
                if tool['role']==role:self.assertIn('data-tool="'+key+'"',page)
                else:self.assertNotIn('data-tool="'+key+'"',page)
            self.assertEqual(page.count('class="formgrid slot"'),4)
            self.assertIn('id="desk-advance"',page)
            self.assertIn('id="network-form"',page)
            self.assertIn('id="desk-feedback"',page)
            self.assertNotIn('name="scenario"',page)
            self.assertNotIn('seed',page.split('data-context="',1)[1].split('">',1)[0])
            self.assertEqual('id="desk-rate-input"' in page,role=='cb')
            self.assertEqual('name="vat_delta"' in page,role=='fin')
            coop=h.page(network=network()|{'mode':'cooperative'})
            self.assertNotIn('class="desk21"',coop)
            self.assertNotIn('id="desk-advance"',coop)
            self.assertEqual(verify_engine(),x.source)
    def test_rate_permission_and_draft(self):
        x=Campaign(170100,'baseline',{'cb':'a','fin':'b'})
        v=x.session.view()
        ordinary=rate_control(v|{'meeting':None,'emergency_available':False})
        self.assertIn('id="desk-rate-input"',ordinary)
        self.assertNotIn('name="rate"',ordinary)
        self.assertNotIn('name="emergency"',ordinary)
        self.assertIn('name="rate"',rate_control(v|{'meeting':'PUBLISHED_SCHEDULE'}))
        emergency=rate_control(v|{'meeting':None,'emergency_available':True})
        self.assertIn('name="rate"',emergency);self.assertIn('name="emergency"',emergency)
    def test_market_actual_observations_and_exact_fx_impulse(self):
        x=Campaign(170100,'baseline',{'cb':'a','fin':'b'});v=x.session.view()
        v['date']='2026-12-10'
        v['fx']['fx_transactions']=[{'date':'2026-12-09','role':'cb','fx_bn':-.5,'log_impact':-.003},{'date':'2099-01-01','role':'fin','fx_bn':1.,'log_impact':.1}]
        tape=[{'date':'2026-12-08','usd':80.,'stock_index':100.,'yield_10y':13.},
              {'date':'2026-12-09','usd':82.,'stock_index':99.,'yield_10y':13.25},
              {'date':'2099-01-01','usd':999999.,'stock_index':999999.,'yield_10y':999999.}]
        html=market(v,tape,'2026-12-08')
        for s in ('+2.50 %','-1.00 %','+0.25 п.п.',f'{100*expm1(-.003):+.3f}%','не атрибуция','не полное разложение'):
            self.assertIn(s.lower(),html.lower())
        self.assertNotIn('2099-01-01',html);self.assertNotIn('999999',html)
        self.assertNotIn('прямой модельный импульс',market(v,tape,'2026-12-10'))
    def test_future_publication_not_used(self):
        x=Campaign(170100,'baseline',{'cb':'a','fin':'b'});v=x.session.view()
        v['publications'].append({'kind':'cpi_yoy','period':'2099-01','due':'2099-02-01','value':99.})
        self.assertNotEqual((latest(v,'cpi_yoy') or {}).get('value'),99.)
