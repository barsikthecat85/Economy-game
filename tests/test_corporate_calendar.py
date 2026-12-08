import unittest,math,json
from dataclasses import replace
from datetime import date,timedelta
from economy.core import CB,Fin,start,advance
from economy.credit import schedule
from economy.balance_lab import lab_start as previous_start
from economy.corporate_lab import CorporateLab,lab_start,advance_lab,strategy,sector,SECTOR_DEBT
from economy.calendar_lab import CalendarSession,CBAction,FinAction,START,END,meetings,incident
from economy.research import accounting
from economy.research09_3 import calendar_campaign

class CorporateTest(unittest.TestCase):
    def test_opening_aggregates(self):
        old=previous_start();new=lab_start()
        self.assertEqual(len(new.firms),48)
        self.assertEqual(len(set(f.name for f in new.firms)),48)
        for f in old.firms:
            peers=[x for x in new.firms if sector(x)==f.name]
            self.assertEqual(len(peers),8)
            for attr in ('debt','cash','ebitda','fixed_assets'):
                self.assertAlmostEqual(sum(getattr(x,attr) for x in peers),getattr(f,attr))
            for attr in ('floating','bank_share'):
                self.assertAlmostEqual(sum(x.debt*getattr(x,attr) for x in peers),f.debt*getattr(f,attr))
            self.assertGreater(len(set(x.rating for x in peers)),1)
            for p in peers:self.assertAlmostEqual(sum(schedule(p)),p.debt)
    def test_exposure_weighted_shock(self):
        s=lab_start();f=s.firms[0]
        events=[{'type':'default','firm':f.name,'loss':.55*f.debt}]
        count,loss=CorporateLab().default_impact(s,events)
        self.assertAlmostEqual(loss[sector(f)],f.debt/SECTOR_DEBT[sector(f)])
        self.assertGreater(count,0);self.assertLess(count,1)
        self.assertAlmostEqual(sum(loss.values()),.24)
    def test_workout_conserves_debt(self):
        f=replace(lab_start().firms[0],cash=0)
        m=schedule(f);interest=.002;op=.003
        new,amount=CorporateLab().workout(f,m,interest,op,0,.5)
        self.assertGreater(amount,0)
        self.assertAlmostEqual(sum(m),sum(new))
        self.assertAlmostEqual(new[0]+amount,m[0])
        self.assertEqual(CorporateLab().workout(replace(f,missed=.01),m,interest,op,0,.5),(m,0.))
    def test_supplier_weighted(self):
        s=lab_start();f=next(x for x in s.firms if sector(x)=='Металлургия')
        p=next(x for x in s.firms if sector(x)=='Девелоперы')
        linked=next(x for x in s.firms if sector(x)=='Транспорт')
        self.assertEqual(CorporateLab().supplier_pressure(f,s.firms),0)
        peers=tuple(replace(x,status='default') if x.name==linked.name else x for x in s.firms)
        self.assertAlmostEqual(CorporateLab().supplier_pressure(f,peers),.18*.24)
    def test_replay_and_accounting(self):
        for scenario in ('baseline','credit_crisis','trade_crisis','oil_crash'):
            s=lab_start(23,scenario);b=s
            for _ in range(49):
                n,l=advance_lab(s,*strategy(s,'balanced'),scenario)
                m,k=advance_lab(b,*strategy(b,'balanced'),scenario)
                self.assertEqual((n,l),(m,k));accounting(s,n,l)
                for f in n.firms:self.assertAlmostEqual(math.fsum(schedule(f))+f.missed_principal,f.debt,places=7)
                s,b=n,m

class CalendarTest(unittest.TestCase):
    def test_known_meetings(self):
        dates=dict(meetings())
        self.assertEqual(dates[date(2026,12,18)],'PUBLISHED_SCHEDULE')
        self.assertEqual(sum(d.year==2027 for d in dates),8)
        self.assertEqual(sum(d.year==2028 for d in dates),8)
        self.assertEqual(len(dates),33)
        self.assertEqual(dates[date(2027,4,30)],'PUBLISHED_SCHEDULE')
    def test_meeting_and_invalid_actions(self):
        x=CalendarSession.create(4);old=x.view()
        with self.assertRaises(ValueError):x.step(CBAction(rate=10))
        self.assertEqual(x.view(),old)
        x.step(CBAction(repo_request=.5));self.assertEqual(x.repo_request,.5)
        x.step(CBAction(repo_request=.5));self.assertEqual(x.day,date(2026,12,18))
        self.assertEqual(x.repo_request,.5);self.assertEqual(x.state.turn,0)
        x.step(CBAction(rate=13.5))
        self.assertEqual(len(x.board_history),1)
        self.assertIn(x.announced_rate,(14,13.5))
        pub=[p for p in x.view()['publications'] if p['kind']=='key_rate_decision'][0]
        self.assertNotIn('votes_for',pub['value']);self.assertNotIn('reference_model_rate',pub['value'])
        self.assertFalse(any(p['kind']=='meeting_summary' for p in x.view()['publications']))
        self.assertEqual(x.state.turn,0)
    def test_daily_crisis_and_emergency(self):
        x=CalendarSession.create(4,'credit_crisis')
        self.assertTrue(x.crisis())
        x.step(CBAction(rate=14,emergency=True))
        self.assertEqual(x.day,START+timedelta(days=1))
        with self.assertRaises(ValueError):x.step(CBAction(rate=15,emergency=True))
        for _ in range(6):x.step()
        self.assertFalse(x.crisis());self.assertEqual(x.state.turn,0);self.assertEqual(x.daily_steps,7)
    def test_delayed_publication_and_private_fields(self):
        x=CalendarSession.create(4)
        case=x.view()['news'][-1]
        x.step(CBAction(inspect=case['id']))
        v=x.view()
        self.assertTrue(any(p['kind']=='inspection' for p in v['publications']))
        self.assertNotIn('latent',v);self.assertNotIn('state',v)
        self.assertTrue(all('magnitude' not in n and 'channel' not in n and 'due' not in n for n in v['news']))
        while x.state.turn<1:x.step()
        self.assertFalse(any(p['kind']=='cpi_yoy' and p['period']=='2026-12' for p in x.view()['publications']))
        while x.day<date(2027,1,10):x.step()
        self.assertTrue(any(p['kind']=='cpi_yoy' and p['period']=='2026-12' for p in x.view()['publications']))
    def test_calendar_full_campaign(self):
        r=calendar_campaign(1000,'baseline')
        self.assertEqual(r['monthly_closes'],49)
        self.assertEqual(r['days'],(END-START).days)
        self.assertEqual(r['board_meetings'],33)
        self.assertGreater(r['decisions'],212)
    def test_deterministic_news_independent_of_cadence(self):
        a=CalendarSession.create(11);b=CalendarSession.create(11,'credit_crisis')
        while a.day<date(2027,1,1):a.step()
        while b.day<date(2027,1,1):b.step()
        self.assertEqual(a.news,b.news)
    def test_calendar_replay(self):
        a=CalendarSession.create(12);b=CalendarSession.create(12)
        for _ in range(15):
            self.assertEqual(a.step(),b.step())
            self.assertEqual(a.state,b.state)
