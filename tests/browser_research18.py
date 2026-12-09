"""Two browser contexts, actual PostgreSQL, response loss and process restart."""
import os,subprocess,sys,time,urllib.request
from psycopg.conninfo import conninfo_to_dict
from playwright.sync_api import sync_playwright,expect
from economy.storage18 import ResearchDB

ORIGIN=os.environ.get('GAME191_BROWSER_ORIGIN','http://127.0.0.1:8796')
PREFIX=os.environ.get('GAME191_BROWSER_PREFIX','')
URL=ORIGIN+PREFIX
LOBBY=URL+'/cooperative/'
DSN=os.environ['ECONOMY_RESEARCH18_TEST_DSN']
def start():
    env={**os.environ,'ECONOMY_RESEARCH18_DSN':DSN,'ECONOMY_RESEARCH18_ORIGIN':ORIGIN,'ECONOMY_RESEARCH18_PREFIX':PREFIX}
    proc=subprocess.Popen([sys.executable,'-m','uvicorn','economy.server18:factory','--factory','--host','127.0.0.1','--port','8796'],env=env)
    try:
        for _ in range(100):
            try:
                with urllib.request.urlopen(URL+'/healthz',timeout=.5) as r:
                    if r.status==200:return proc
            except OSError:time.sleep(.15)
            if proc.poll() is not None:raise RuntimeError('research server exited')
        raise RuntimeError('research server not ready')
    except BaseException:
        stop(proc);raise
def stop(proc):
    if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
def auth(page,login,mode='Регистрация'):
    page.locator('#auth-form input[name=login]').fill(login)
    page.locator('#auth-form input[name=password]').fill('browser-research-password')
    page.get_by_role('button',name=mode,exact=True).click()
    expect(page.locator('#lobby')).to_be_visible()
    expect(page.locator('main')).to_have_attribute('aria-busy','false')
def open_first(page):
    page.get_by_role('button',name='Открыть',exact=True).click()
    expect(page.locator('#game')).to_be_visible()
    expect(page.locator('main')).to_have_attribute('aria-busy','false')
def run():
    cfg=conninfo_to_dict(DSN)
    assert cfg.get('dbname')=='economy_research18_test' and cfg.get('host')=='127.0.0.1'
    ResearchDB(DSN).init();proc=start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            desktop=browser.new_context(viewport={'width':1440,'height':900})
            mobile=browser.new_context(viewport={'width':390,'height':844})
            a=desktop.new_page();b=mobile.new_page();errors=[]
            requests=[]
            for p in (a,b):
                p.on('request',lambda req:requests.append((req.url,req.resource_type)))
                p.on('pageerror',lambda e:errors.append(str(e)))
                p.goto(LOBBY)
            auth(a,'browser18_cb');auth(b,'browser18_fin')
            if PREFIX:
                for context in (desktop,mobile):
                    cookies=context.cookies(URL+'/')
                    assert any(c['name']=='economy_research18_v2' and c['path']==PREFIX+'/' and c['httpOnly'] for c in cookies)
                    assert not any(c['name']=='economy_research18_v2' for c in context.cookies(ORIGIN+'/'))
                assert a.url==LOBBY and b.url==LOBBY
            a.locator('#create-form input[name=name]').fill('Совместная кампания')
            a.locator('#create-form input[name=partner_login]').fill('browser18_fin')
            a.locator('#create-form select[name=scenario]').select_option('credit_crisis')
            a.get_by_role('button',name='Пригласить партнёра').click()
            expect(a.locator('#barrier')).to_have_text('Ожидание согласия приглашённого игрока')
            b.get_by_role('button',name='Обновить кампании').click()
            open_first(b)
            expect(b.locator('#role')).to_have_text('Министр финансов')
            b.get_by_role('button',name='Принять приглашение').click()
            expect(b.locator('#turn')).to_contain_text('Кризисный режим')
            a.get_by_role('button',name='Обновить состояние').click()
            expect(a.locator('#role')).to_have_text('Председатель ЦБ')
            expect(a.locator('#turn')).to_contain_text('Ход 0')
            expect(a.locator('main')).to_have_attribute('aria-busy','false')
            for p in (a,b):
                expect(p.locator('#move-form')).to_be_visible()
                assert p.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
                icon=p.get_by_role('button',name='Справка: Ключевая ставка, %')
                icon.click();expect(p.get_by_role('dialog')).to_be_visible()
                p.keyboard.press('Escape');expect(p.get_by_role('dialog')).not_to_be_visible();expect(icon).to_be_focused()
            a.locator('[name=kind0]').select_option('guidance')
            a.locator('[name=amount0]').fill('0.2')
            # Server commits the first submission, but browser loses the response.
            receipts=[]
            def lose(route):
                response=route.fetch()
                assert response.status==200
                receipts.append(response.json())
                route.abort()
            a.route('**/decisions',lose)
            a.get_by_role('button',name='Подать решение').click()
            expect(a.locator('#retry')).to_be_visible()
            # Wait for the interception handler (rather than an arbitrary sleep).
            expect(a.locator('#message')).to_contain_text('Связь потеряна',timeout=10000)
            a.unroute('**/decisions',lose)
            assert len(receipts)==1 and receipts[0]['outcome']=='PENDING'
            a.reload();expect(a.locator('#lobby')).to_be_visible();open_first(a)
            expect(a.locator('#barrier')).to_contain_text('Ваше решение сохранено')
            expect(a.locator('#retry')).to_be_visible()
            a.get_by_role('button',name='Повторить отправку с тем же идентификатором').click()
            expect(a.locator('#retry')).not_to_be_visible()
            expect(a.locator('#turn')).to_contain_text('Ход 0')
            expect(a.locator('main')).to_have_attribute('aria-busy','false')
            b.get_by_role('button',name='Обновить состояние').click()
            expect(b.locator('#turn')).to_contain_text('Ход 0')
            expect(b.locator('main')).to_have_attribute('aria-busy','false')
            b.locator('[name=kind0]').select_option('debt_mix')
            b.locator('[name=amount0]').fill('0.4')
            b.get_by_role('button',name='Подать решение').click()
            expect(b.locator('#turn')).to_contain_text('Ход 1')
            a.get_by_role('button',name='Обновить состояние').click()
            expect(a.locator('#turn')).to_contain_text('Ход 1')
            # Restart the entire API process, then authenticate in a fresh context.
            stop(proc);proc=start()
            b.reload();expect(b.locator('#lobby')).to_be_visible();open_first(b)
            expect(b.locator('#turn')).to_contain_text('Ход 1')
            desktop.close()
            fresh=browser.new_context(viewport={'width':1440,'height':900})
            a2=fresh.new_page();a2.on('request',lambda req:requests.append((req.url,req.resource_type)));a2.on('pageerror',lambda e:errors.append(str(e)));a2.goto(LOBBY)
            auth(a2,'browser18_cb','Войти');open_first(a2)
            expect(a2.locator('#turn')).to_contain_text('Ход 1')
            for p in (a2,b):
                assert p.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
                p.get_by_role('link',name='Открыть полный штаб').click()
                expect(p.locator('#network-barrier')).to_be_visible()
                assert p.locator('nav a').count()==11
                for section in ('overview','calendar','news','market','society','banks','fiscal','advisors','crisis','journal','decision'):
                    p.locator('nav a[href="#'+section+'"]').click()
                    expect(p.locator('#'+section)).to_be_visible()
                    assert p.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),section
                for section,ident,count in (('society','game17-society',8),('market','game17-market',8),('fiscal','game17-fiscal',7),('banks','structural-report',9),('crisis','supply-report',9)):
                    p.locator('nav a[href="#'+section+'"]').click()
                    report=p.locator('#'+ident)
                    expect(report).to_be_visible()
                    expect(report.locator('summary')).to_have_count(count)
                    icon=report.locator('summary').first
                    icon.focus();p.keyboard.press('Enter')
                    expect(report.locator('details[open] [role=note]')).to_be_visible()
                    p.keyboard.press('Escape');expect(icon).to_be_focused()
                    if p==b:
                        p.set_viewport_size({'width':320,'height':844})
                        assert p.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),section
                        p.set_viewport_size({'width':390,'height':844})
                p.locator('nav a[href="#decision"]').click()
                expect(p.locator('#network-form button[type=submit]')).to_be_enabled()
                assert p.locator('#network-form .slot').count()==4
                p.locator('#network-form .slot').first.locator('select').first.select_option('guidance' if p==a2 else 'debt_mix')
                p.locator('#network-form [name=amount0]').fill('0.2' if p==a2 else '0.4')
                hint=p.locator('#network-form .slot-help summary').first
                hint.click();expect(p.locator('#network-form .slot-help details[open]')).to_have_count(1)
                p.keyboard.press('Escape');expect(p.locator('#network-form .slot-help details[open]')).to_have_count(0)
            a2.get_by_role('button',name='Подать решение',exact=True).click()
            expect(a2.locator('#network-barrier')).to_contain_text('Ваше решение сохранено')
            b.get_by_role('button',name='Подать решение',exact=True).click()
            expect(b.locator('#network-context')).to_contain_text('Ход 2')
            a2.get_by_role('button',name='Обновить состояние').click()
            expect(a2.locator('#network-context')).to_contain_text('Ход 2')
            for p in (a2,b):
                p.locator('nav a[href="#market"]').click()
                expect(p.locator('[data-series]')).to_have_count(3)
                series=p.locator('[data-series]').first
                group=p.locator('#series-'+series.get_attribute('data-series'))
                series.uncheck();expect(group.locator('circle').first).to_have_css('visibility','hidden')
                series.check();expect(group.locator('circle').first).to_have_css('visibility','visible')
            gid=a2.url.split('/campaigns/')[1].split('/')[0]
            with ResearchDB(DSN).tx() as conn:
                conn.execute("UPDATE r18_lifecycle SET decision_until=clock_timestamp()-interval '1 second' WHERE campaign_id=%s",(gid,))
            for p in (a2,b):
                p.get_by_role('button',name='Обновить состояние').click()
                expect(p.locator('#network-barrier')).to_contain_text('Срок истёк')
            a2.get_by_role('button',name='Согласовать продление').click()
            expect(a2.get_by_role('button',name='Подтвердить продление повторно')).to_be_visible()
            b.get_by_role('button',name='Согласовать продление').click()
            expect(b.locator('#network-barrier')).not_to_contain_text('Срок истёк')
            a2.get_by_role('button',name='Обновить состояние').click()
            expect(a2.locator('#network-context')).to_contain_text('Ход 2')
            expect(a2.locator('#network-barrier')).not_to_contain_text('Срок истёк')
            if PREFIX:
                for url,kind in requests:
                    if kind in ('document','script','stylesheet','fetch','xhr'):
                        assert url==URL or url.startswith(URL+'/'),(kind,url)
                a2.get_by_role('link',name='К списку кампаний').click()
                expect(a2.locator('#lobby')).to_be_visible()
                assert a2.url==LOBBY
                a2.get_by_role('button',name='Выйти',exact=True).click()
                expect(a2.locator('#auth')).to_be_visible()
                assert not any(c['name']=='economy_research18_v2' for c in fresh.cookies(URL+'/'))
                print('GAME191 PREFIX BROWSER PASS: all requests confined to /economy/, cookie scope, logout and return link')
            assert not errors,errors
            browser.close()
        print('GAME18 BROWSER PASS: two accounts, desktop/mobile, invitation, lost response, idempotent retry, one crisis turn, restart, reconnect, complete GAME-18 terminal and 41 information icons, chart legend and deadline consent')
    finally:stop(proc)
if __name__=='__main__':run()
