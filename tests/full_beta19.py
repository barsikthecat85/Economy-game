"""Complete two-account HTTP campaign, mid-game logical backup and real restore.
CI-only disposable PostgreSQL; fixed fixture seed set before acceptance.
No privileged changes to campaign after start. Agents may leave office.
"""
import os,json,sys,time,statistics,tempfile,subprocess
from pathlib import Path
from uuid import uuid4
from hashlib import sha256
from dataclasses import asdict
from math import isfinite
from concurrent.futures import ThreadPoolExecutor
import httpx
from psycopg.conninfo import conninfo_to_dict,make_conninfo
from economy.storage18 import ResearchDB
from economy.saves18 import empty,restore_private,verify_engine
from economy.core import Fin
from economy.research import accounting
from economy.calendar_lab import END
from playwright.sync_api import sync_playwright,expect

URL='http://127.0.0.1:8796'
H={'Origin':URL,'X-Economy-Action':'1'}
PASSWORD='beta19-disposable-password'
NAMES=('beta19_cb','beta19_fin','beta19_guest')
SEED=170100
SCENARIO='baseline'
CID=os.environ.get('GAME19_CI_POSTGRES_CONTAINER','')
DSN=os.environ['ECONOMY_RESEARCH18_TEST_DSN']
def key():return str(uuid4())
def docker(*args,data=None):
    return subprocess.run(['docker','exec','-i',CID,*args],input=data,stdout=subprocess.PIPE,check=True).stdout
def backup_restore(dsn):
    assert os.environ.get('GITHUB_ACTIONS')=='true' and CID
    cfg=conninfo_to_dict(dsn);assert cfg['dbname']=='economy_research18_test' and cfg['host']=='127.0.0.1'
    user=cfg['user'];src=cfg['dbname'];dst='economy_research18'
    assert docker('psql','-U',user,'-d',src,'-Atc','SELECT current_database()').decode().strip()==src
    assert docker('psql','-U',user,'-d',src,'-Atc',"SELECT count(*) FROM pg_database WHERE datname='economy_research18'").strip()==b'0'
    start=time.perf_counter()
    dump=docker('pg_dump','-U',user,'-d',src,'--no-owner','--no-acl','-Fc')
    checksum=sha256(dump).hexdigest()
    assert len(dump)>0
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'beta19.dump';path.write_bytes(dump)
        assert sha256(path.read_bytes()).hexdigest()==checksum
        docker('pg_restore','--list',data=path.read_bytes())
        docker('createdb','-U',user,dst)
        docker('pg_restore','-U',user,'-d',dst,'--no-owner','--no-acl','--exit-on-error','--single-transaction',data=path.read_bytes())
    # Compare every logical row, including users, hashed sessions, receipts,
    # deadlines, envelope and bytea checkpoint, not just row counts.
    tables=('meta','users','sessions','auth_limits','campaigns','members','receipts','lifecycle','checkpoints')
    old,new=ResearchDB(dsn),ResearchDB(make_conninfo(dsn,dbname=dst))
    with old.tx() as a,new.tx() as b:
        for t in tables:
            q='SELECT row_to_json(t)::text AS row FROM r18_'+t+' t ORDER BY row_to_json(t)::text'
            assert a.execute(q).fetchall()==b.execute(q).fetchall(),t
    print('GAME19_BACKUP '+json.dumps({'bytes':len(dump),'sha256':checksum,'tables':len(tables),'restore_seconds':round(time.perf_counter()-start,3)}),flush=True)
    return make_conninfo(dsn,dbname=dst)

def start(dsn):
    env={**os.environ,'ECONOMY_RESEARCH18_DSN':dsn,'ECONOMY_RESEARCH18_ORIGIN':URL}
    p=subprocess.Popen([sys.executable,'-m','uvicorn','economy.server18:factory','--factory','--host','127.0.0.1','--port','8796','--no-access-log'],env=env)
    try:
        for _ in range(100):
            try:
                if httpx.get(URL+'/healthz',timeout=.5).status_code==200:return p
            except httpx.HTTPError:pass
            if p.poll() is not None:raise RuntimeError('server exited')
            time.sleep(.15)
        raise RuntimeError('server not ready')
    except BaseException:stop(p);raise
def stop(p):
    if p.poll() is None:p.terminate();p.wait(timeout=10)
def stats(a):
    s=sorted(a)
    return {'n':len(s),'median_ms':round(statistics.median(s)*1000,2),'p95_ms':round(s[min(len(s)-1,int(.95*len(s)))]*1000,2),'max_ms':round(max(s)*1000,2)} if s else {}
def browser_final(gid):
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for role,name,width in zip(('cb','fin'),NAMES,(1440,320)):
            page=browser.new_page(viewport={'width':width,'height':900})
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(URL+'/cooperative/')
            page.locator('#auth-form input[name=login]').fill(name)
            page.locator('#auth-form input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='Войти',exact=True).click()
            expect(page.locator('#lobby')).to_be_visible(timeout=20000)
            expect(page.locator('#campaign-list')).to_contain_text('GAME-19 <b>Бета</b>')
            page.goto(URL+'/api/v2/campaigns/'+gid+'/terminal')
            expect(page.locator('#network-barrier')).to_contain_text('Кампания завершена.')
            expect(page.locator('#network-form')).to_have_count(0)
            for section in ('overview','calendar','news','market','society','banks','fiscal','advisors','crisis','journal','decision'):
                page.locator('nav a[href="#'+section+'"]').click()
                expect(page.locator('#'+section)).to_be_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),(role,section)
            page.locator('nav a[href="#market"]').click()
            panel=page.locator('#game17-market');expect(panel).to_be_visible()
            assert all(x!='—' for x in panel.locator('dd').all_inner_texts())
            icon=panel.locator('summary').first;icon.focus();page.keyboard.press('Enter')
            expect(panel.locator('details[open] [role=note]')).to_be_visible()
            page.keyboard.press('Escape');expect(icon).to_be_focused()
            assert not errors,errors
            page.close()
        browser.close()
    print('GAME19 FINAL BROWSER PASS: completed campaign desktop and 320px, all panels, help and no decision form',flush=True)

def main():
    cfg=conninfo_to_dict(DSN)
    assert os.environ.get('GITHUB_ACTIONS')=='true' and cfg['dbname']=='economy_research18_test' and cfg['host']=='127.0.0.1'
    verify_engine();db=ResearchDB(DSN);db.init();proc=start(DSN)
    clients=[httpx.Client(base_url=URL,headers=H,timeout=60) for _ in NAMES]
    a,b,guest=clients;latency={'read':[],'submit':[],'observe':[]};restored=False;mid_pending=False
    def req(client,method,path,body=None,expect_code=200,metric=None):
        t=time.perf_counter()
        response=client.request(method,'/api/v2'+path,**({'json':body} if body is not None else {}))
        if metric:latency[metric].append(time.perf_counter()-t)
        assert response.status_code==expect_code,(method,path.split('/')[-1],response.status_code,response.text[:500])
        return response.json() if response.content else None
    def get(cli):return req(cli,'GET',path,metric='read')
    def send(cli,rev,move,request_id=None):
        body={'request_id':request_id or key(),'revision':rev,'move':move}
        return body,req(cli,'POST',path+'/decisions',body,metric='submit')
    try:
        for cli,name in zip(clients,NAMES):
            req(cli,'POST','/register',{'login':name,'password':PASSWORD},201)
        g=req(a,'POST','/campaigns',{'request_id':key(),'name':'GAME-19 <b>Бета</b>','role':'cb','scenario':SCENARIO,'partner_login':NAMES[1]},201)
        gid=g['id'];path='/campaigns/'+gid
        # The sole fixture adjustment: preregistered seed before partner consent.
        with db.tx() as c:c.execute('UPDATE r18_campaigns SET seed=%s WHERE id=%s AND accepted_at IS NULL',(SEED,gid))
        req(b,'POST',path+'/accept',{})
        req(guest,'GET',path,expect_code=404)
        req(guest,'GET',path+'/terminal',expect_code=404)
        req(a,'POST',path+'/observe',{'revision':0,'request_id':key()},409)
        v=get(a);rev=0;turns_by_role={'cb':0,'fin':0};spectator=0;last_date=v['state']['date'];last_period='';start_time=time.perf_counter()
        backup_raw=None;old_dsn=DSN
        while not v['state']['finished']:
            s=v['state'];assert v['revision']==rev and s['revision']==rev and rev<1500
            assert s['date']==last_date
            if s['observation_only']:
                body={'revision':rev,'request_id':key()}
                receipt=req(a,'POST',path+'/observe',body,metric='observe')
                assert receipt['outcome']=='COMMITTED'
                if spectator==0:
                    assert req(a,'POST',path+'/observe',body)==receipt
                    req(b,'POST',path+'/observe',{'revision':rev,'request_id':key()},409)
                    req(a,'POST',path+'/decisions',{'revision':rev+1,'request_id':key(),'move':empty('cb')},409)
                spectator+=1
            else:
                # The two policy clients use published information only.
                # Read finance state when CB inactive or at monthly policy refresh.
                fin=get(b);fs=fin['state']
                assert fs['revision']==rev and fs['date']==s['date']
                assert not s['submitted'] and not fs['submitted']
                actions=[]
                if s['office_active']:
                    cb=empty('cb')
                    if s['meeting']:
                        cpi=next((p['value'] for p in reversed(s['publications']) if p['kind']=='cpi_yoy'),4.)
                        target=8+1.25*(cpi-4)
                        cb['decision']['rate']=max(1.,min(35.,s['announced_rate']+max(-.75,min(.75,target-s['announced_rate']))))
                    if rev==0:cb['orders']=[{'kind':'guidance','amount':.15,'target':None}]
                    actions.append((a,'cb',cb))
                if fs['office_active']:
                    move=empty('fin')
                    period=fs['date'][:7]
                    if period!=last_period:
                        deficit=next((p['value']['deficit'] for p in reversed(fs['publications']) if p['kind']=='budget'),0.)
                        move['decision']=asdict(Fin(spending_adjustment=-.1 if deficit>.7 else 0.,long_share=.35 if fs['indicative_market']['yield_10y']>16 else .6))
                        last_period=period
                    if rev==0:move['orders']=[{'kind':'debt_mix','amount':.5,'target':None}]
                    actions.append((b,'fin',move))
                assert actions
                for i,(cli,role,move) in enumerate(actions):
                    body,receipt=send(cli,rev,move)
                    turns_by_role[role]+=1
                    assert receipt['outcome']==('COMMITTED' if i==len(actions)-1 else 'PENDING'),receipt
                    if i==0 and len(actions)==2 and rev in (0,8):
                        partner=get(b if cli is a else a)
                        assert partner['state']['own_pending'] is None and partner['revision']==rev
                    if rev==8 and i==0 and not restored:
                        # Backup while a submitted decision is waiting. Preserve
                        # the idempotency receipt and exact private state.
                        mid_pending=receipt['outcome']=='PENDING'
                        with db.tx() as c:
                            backup_raw=c.execute('SELECT envelope FROM r18_campaigns WHERE id=%s',(gid,)).fetchone()['envelope']
                            ck=c.execute('SELECT revision FROM r18_checkpoints WHERE campaign_id=%s',(gid,)).fetchone()
                            assert ck and ck['revision']==8
                        stop(proc);new_dsn=backup_restore(DSN);db=ResearchDB(new_dsn);proc=start(new_dsn)
                        # Existing authenticated HTTP sessions survive; exact
                        # retry returns original receipt, no duplicate execution.
                        assert req(cli,'POST',path+'/decisions',body)==receipt
                        with db.tx() as c:assert c.execute('SELECT envelope FROM r18_campaigns WHERE id=%s',(gid,)).fetchone()['envelope']==backup_raw
                        restored=True
                        print('GAME19 RESTORED pending='+str(mid_pending)+' revision='+str(rev),flush=True)
            rev+=1
            v=get(a);assert v['revision']==rev
            assert v['state']['date']>last_date
            last_date=v['state']['date']
            if rev%25==0:print('GAME19_PROGRESS '+json.dumps({'revision':rev,'date':last_date,'months':v['state']['monthly_closes'],'spectator':spectator,'elapsed_s':round(time.perf_counter()-start_time,1)}),flush=True)
        assert restored and mid_pending and last_date==END.isoformat() and v['state']['monthly_closes']==49
        assert turns_by_role['cb']>0 and turns_by_role['fin']>0
        with db.tx() as c:
            row=c.execute('SELECT * FROM r18_campaigns WHERE id=%s',(gid,)).fetchone()
            raw=row['envelope'];uid=db.members(c,gid)['cb']
            x=db.load(c,row)
            receipt_count=c.execute('SELECT count(*) AS n FROM r18_receipts WHERE campaign_id=%s',(gid,)).fetchone()['n']
        assert receipt_count==sum(turns_by_role.values())+spectator
        with ResearchDB(old_dsn).tx() as c:assert c.execute('SELECT envelope FROM r18_campaigns WHERE id=%s',(gid,)).fetchone()['envelope']==backup_raw
        # Replay entire journal from start, independent of cache and checkpoints.
        replay_start=time.perf_counter();y=restore_private(raw);replay_s=time.perf_counter()-replay_start
        assert y.export_private()==raw and x.export_private()==raw
        old=x.session.closed_months[0][0]
        for n,l in x.session.closed_months[1:]:accounting(old,n,l);old=n
        x.session.settlement.check(x.session.capitalization.quantities)
        assert abs(x.session.fx_book.cb_fx+x.session.fx_book.fin_fx+x.session.fx_book.bank_fx-58)<1e-8
        req(a,'POST',path+'/decisions',{'revision':rev,'request_id':key(),'move':empty('cb')},409)
        req(a,'POST',path+'/observe',{'revision':rev,'request_id':key()},409)
        # Fresh authenticated concurrent readers exercise same late-game cache
        # key and PostgreSQL lock; no synthetic extra game transition.
        def read(i):
            t=time.perf_counter()
            with httpx.Client(base_url=URL,headers=H,cookies=dict(clients[i%2].cookies),timeout=60) as cli:
                assert cli.get('/api/v2'+path).json()['revision']==rev
            return time.perf_counter()-t
        with ThreadPoolExecutor(max_workers=3) as pool:reads=list(pool.map(read,range(12)))
        browser_final(gid)
        n=x.session.state;report={'seed':SEED,'scenario':SCENARIO,'revision':rev,'months':49,'end':last_date,
            'role_submissions':turns_by_role,'spectator_steps':spectator,'receipts':receipt_count,
            'restored_pending':mid_pending,'journal_bytes':len(raw.encode()),'full_replay_seconds':round(replay_s,3),
            'http':{k:stats(a) for k,a in latency.items()},'late_concurrent_reads':stats(reads),
            'elapsed_seconds':round(time.perf_counter()-start_time,2),'inflation':n.inflation,'growth':n.gdp_growth,'debt':n.debt,
            'cb_departed':n.institutions.cb_departed,'fin_departed':n.institutions.fin_departed}
        print('GAME19_COMPLETE '+json.dumps(report,allow_nan=False),flush=True)
        Path('game19-report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    finally:
        for cli in clients:cli.close()
        stop(proc)
if __name__=='__main__':main()
