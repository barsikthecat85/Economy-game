"""Two browser contexts, actual PostgreSQL, response loss and process restart."""
import os,subprocess,sys,time,urllib.request
from psycopg.conninfo import conninfo_to_dict
from playwright.sync_api import sync_playwright,expect
from economy.storage16 import ResearchDB

URL='http://127.0.0.1:8797'
DSN=os.environ['ECONOMY_RESEARCH16_TEST_DSN']
def start():
    env={**os.environ,'ECONOMY_RESEARCH16_DSN':DSN,'ECONOMY_RESEARCH16_ORIGIN':URL}
    proc=subprocess.Popen([sys.executable,'-m','uvicorn','economy.server16:factory','--factory','--host','127.0.0.1','--port','8797'],env=env)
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
    assert cfg.get('dbname')=='economy_research16_test' and cfg.get('host')=='127.0.0.1'
    ResearchDB(DSN).init();proc=start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            desktop=browser.new_context(viewport={'width':1440,'height':900})
            mobile=browser.new_context(viewport={'width':390,'height':844})
            a=desktop.new_page();b=mobile.new_page();errors=[]
            for p in (a,b):
                p.on('pageerror',lambda e:errors.append(str(e)))
                p.goto(URL)
            auth(a,'browser16_cb');auth(b,'browser16_fin')
            a.locator('#create-form input[name=name]').fill('Совместная кампания')
            a.locator('#create-form input[name=partner_login]').fill('browser16_fin')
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
            a2=fresh.new_page();a2.on('pageerror',lambda e:errors.append(str(e)));a2.goto(URL)
            auth(a2,'browser16_cb','Войти');open_first(a2)
            expect(a2.locator('#turn')).to_contain_text('Ход 1')
            for p in (a2,b):assert p.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
            assert not errors,errors
            browser.close()
        print('GAME16.2 BROWSER PASS: two accounts, desktop/mobile, invitation, lost response, idempotent retry, one crisis turn, restart and reconnect')
    finally:stop(proc)
if __name__=='__main__':run()
