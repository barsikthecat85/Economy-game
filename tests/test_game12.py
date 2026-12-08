import unittest,math,json
from dataclasses import replace
from datetime import timedelta
from economy.calendar_lab import START,END,CBAction,FinAction
from economy.game12 import AuthoritySession,STAFF_LIMIT,VERSION
from economy.authority12 import Order,TOOLS,help_catalog
from economy.facilities12 import Facilities
from economy.briefing12 import briefing
from economy.research import accounting

class FacilityTests(unittest.TestCase):
    def test_exact_interest_and_repayment(self):
        x=AuthoritySession.create();f=Facilities(1.)
        self.assertAlmostEqual(f.advance_repo(START,.5,14.,x.state),.5)
        for i in range(7):
            d=START+timedelta(days=i);f.settle(d);f.accrue(d)
        interest=.5*14/36500*7
        self.assertAlmostEqual(f.repo_interest,interest)
        f.settle(START+timedelta(days=7))
        self.assertAlmostEqual(f.repo_principal,0)
        self.assertAlmostEqual(f.cash,1-interest)
        self.assertAlmostEqual(f.period_income,-interest)
    def test_deposit_and_floor(self):
        f=Facilities(.6,reserve_floor=.2)
        self.assertAlmostEqual(f.place_deposit(START,1.,10.),.4)
        self.assertAlmostEqual(f.cash,.2)
        f.accrue(START);f.settle(START+timedelta(days=1))
        self.assertAlmostEqual(f.cash,.6+.4*10/36500)
        self.assertAlmostEqual(f.period_income,.4*10/36500)
        self.assertEqual(f.deposit_principal,0)
    def test_arrears_block_new_and_collateral(self):
        x=AuthoritySession.create();f=Facilities(0.)
        cap=f.collateral_limit(x.state)
        self.assertAlmostEqual(f.advance_repo(START,9.,14.,x.state),cap)
        self.assertEqual(f.advance_repo(START,.1,14.,x.state),0)
        for i in range(7):f.accrue(START+timedelta(days=i))
        f.cash=.1
        d=START+timedelta(days=7);f.settle(d)
        self.assertGreater(f.repo_principal,0)
        self.assertEqual(f.advance_repo(d,.1,14.,x.state),0)

class AuthorityTests(unittest.TestCase):
    def test_atomic_validation_and_staff(self):
        x=AuthoritySession.create();before=x.view()
        for orders in [(Order('fin','repo7',.1),),(Order('cb','repo7',float('nan')),),(Order('cb','bank_inspection',0,'unknown'),),(Order('cb','resolution_referral',0,'universal'),Order('cb','haircut',.2),Order('cb','reserve_buffer',.1))]:
            with self.assertRaises(ValueError):x.step(orders=orders)
            self.assertEqual(x.view(),before)
        with self.assertRaises(ValueError):x.step(CBAction(repo_request=.1))
        with self.assertRaises(ValueError):x.step(CBAction(prudential=.1))
        self.assertEqual(x.view(),before)
        x.step(orders=(Order('cb','haircut',.35),Order('cb','guidance',.5)))
        self.assertEqual(x.staff_remaining('cb'),STAFF_LIMIT-3)
        self.assertEqual(x.facilities.haircut,.20)
        self.assertEqual(x.orders[0]['status'],'PENDING')
        self.assertEqual(x.day,START+timedelta(days=3))
        x.step()
        self.assertEqual(x.facilities.haircut,.35)
    def test_supervision_without_evidence(self):
        x=AuthoritySession.create()
        x.step(orders=(Order('cb','bank_prescription',0,'universal'),))
        x.step()
        self.assertEqual(x.orders[0]['status'],'REJECTED')
        self.assertEqual(x.prudential,0)
    def test_fiscal_proposal_not_payment(self):
        x=AuthoritySession.create();s=x.state
        x.step(orders=(Order('fin','reserve_plan',.3),Order('fin','debt_mix',.8)))
        self.assertEqual(x.orders[0]['status'],'MONTHLY_PROPOSAL')
        self.assertEqual(x.fin_proposal.fund_draw,.3)
        self.assertEqual(x.fin_proposal.long_share,.8)
        self.assertEqual(x.state.fund,s.fund)
        self.assertEqual(x.state.debt,s.debt)
        while x.state.turn<1:x.step()
        n,l=x.closed_months[-1];accounting(s,n,l)
        self.assertEqual(x.fin_proposal,type(x.fin_proposal)())
        self.assertIn(x.orders[0]['status'],('PACKAGE_APPROVED','PACKAGE_REJECTED'))
    def test_issuance_identity_and_once(self):
        # Find a consenting synthetic active issuer deterministically; do not
        # bypass review or use fake investor money.
        found=None
        for seed in range(1000,1020):
            x=AuthoritySession.create(seed)
            candidates=[f for f in x.state.firms if f.name not in x.listed and f.name.startswith('Нефтегазовый сектор') and f.rating in ('AAA','AA','A','BBB','BB')]
            if not candidates:continue
            f=candidates[0];initial=x.capitalization.view(x.state.sector_indices)['capitalization_trn']
            x.step(orders=(Order('fin','ipo',.05,f.name),))
            while x.orders[0]['status']=='PENDING':x.step()
            if x.issued_proceeds>0:found=(x,f,initial);break
        self.assertIsNotNone(found);x,f,initial=found
        cash=x.issued_proceeds
        self.assertAlmostEqual(x.investor_cash+cash,2)
        self.assertAlmostEqual(sum(x.pending_issuer_cash.values()),cash)
        self.assertIn(f.name,x.listed)
        self.assertAlmostEqual(x.capitalization.view(x.state.sector_indices)['capitalization_trn']-initial,cash)
        while x.state.turn<1:x.step()
        self.assertAlmostEqual(x.closed_months[-1][1]['authority']['issuer_cash_applied'],cash)
        self.assertEqual(x.pending_issuer_cash,{})
        while x.state.turn<2:x.step()
        self.assertEqual(x.closed_months[-1][1]['authority']['issuer_cash_applied'],0)
    def test_help_and_preview(self):
        x=AuthoritySession.create();v=x.view();h=v['context_help']
        self.assertEqual(set(h['actions']),set(TOOLS))
        self.assertTrue(all(y['help'] and y['info_icon']=='info' for y in h['actions'].values()))
        self.assertTrue(set(v['authority']['facilities'])<=set(h['metrics']))
        self.assertTrue(set(v['authority'])-{'facilities'}<=set(h['metrics']))
        for role in ('cb','fin'):
            html=briefing(x,role)
            self.assertEqual(html.count('<summary'),html.count('ⓘ'))
            for t in TOOLS.values():
                if t.role==role:self.assertIn(t.label,html)
    def test_replay_and_cash_conservation(self):
        a=AuthoritySession.create(5);b=AuthoritySession.create(5);old=a.state
        for i in range(50):
            orders=(Order('cb','repo7',.25),) if i==0 else ()
            self.assertEqual(a.step(orders=orders),b.step(orders=orders))
            self.assertEqual(a.state,b.state)
        for n,l in a.closed_months:
            accounting(old,n,l);old=n
            z=l['authority'];cash=z['facility_cash_open']+z['monthly_liquidity_residual']
            for tx in z['facility_transactions']:
                k=tx['kind']
                if k=='repo_advance':cash+=tx['principal']
                if k=='repo_repay':cash-=tx['principal']+tx['interest']
                if k=='deposit_place':cash-=tx['principal']
                if k=='deposit_mature':cash+=tx['principal']+tx['interest']
            self.assertAlmostEqual(cash,z['facility_cash_close'])
            self.assertEqual(l['repo']['new'],0)
            self.assertEqual(n.repo_outstanding,0)
            self.assertEqual(l['version'],VERSION)

    def test_guidance_changes_expectations_not_rate(self):
        a=AuthoritySession.create(4);b=AuthoritySession.create(4)
        rate=a.announced_rate
        a.step(orders=(Order('cb','guidance',1),));b.step()
        self.assertEqual(a.announced_rate,rate)
        self.assertLess(a.guidance_shift,b.guidance_shift)
        self.assertLess(a.equity_quote,b.equity_quote)
        while a.state.turn<1:a.step()
        while b.state.turn<1:b.step()
        self.assertLess(a.state.expectations,b.state.expectations)
    def test_interest_carries_across_close(self):
        x=AuthoritySession.create();f=Facilities(.5)
        d=START+timedelta(days=21)
        f.advance_repo(d,.25,12,x.state)
        for i in range(3):f.accrue(d+timedelta(days=i))
        first=f.period_income;f.reconcile(f.cash)
        for i in range(3,7):f.accrue(d+timedelta(days=i))
        self.assertAlmostEqual(first+f.period_income,-.25*12/36500*7)
        f.settle(d+timedelta(days=7))
        self.assertAlmostEqual(f.cash,.5+first+f.period_income)
