"""Actual browser and PostgreSQL, solo first at /economy/, both offices."""
import os,subprocess,sys,time,urllib.request
from psycopg.conninfo import conninfo_to_dict
from playwright.sync_api import sync_playwright,expect
from economy.storage18 import ResearchDB

DSN=os.environ['ECONOMY_RESEARCH18_TEST_DSN']
ORIGIN='http://127.0.0.1:8796';URL=ORIGIN+'/economy/'
PASSWORD='solo-browser-password'
def start():
    env=os.environ|{'ECONOMY_RESEARCH18_DSN':DSN,'ECONOMY_RESEARCH18_ORIGIN':ORIGIN,'ECONOMY_RESEARCH18_PREFIX':'/economy'}
    p=subprocess.Popen([sys.executable,'-m','uvicorn','economy.server18:factory','--factory','--host','127.0.0.1','--port','8796','--no-access-log'],env=env)
    try:
        for _ in range(100):
            try:
                with urllib.request.urlopen(URL+'healthz',timeout=.5) as r:
                    if r.status==200:return p
            except OSError:time.sleep(.15)
            if p.poll() is not None:raise RuntimeError('server exited')
        raise RuntimeError('not ready')
    except BaseException:stop(p);raise
def stop(p):
    if p.poll() is None:p.terminate();p.wait(timeout=10)
def auth(page,login,mode):
    page.locator('#auth-form input[name=login]').fill(login)
    page.locator('#auth-form input[name=password]').fill(PASSWORD)
    page.get_by_role('button',name=mode,exact=True).click()
    expect(page.locator('#lobby')).to_be_visible(timeout=15000)
def main():
    cfg=conninfo_to_dict(DSN)
    assert cfg.get('dbname')=='economy_research18_test' and cfg.get('host')=='127.0.0.1'
    ResearchDB(DSN).init();p=start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            for role,width in (('cb',1440),('fin',320)):
                login='solo_browser21_'+role
                ctx=browser.new_context(viewport={'width':width,'height':900})
                page=ctx.new_page();errors=[];requests=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.on('request',lambda r:requests.append((r.url,r.resource_type)))
                page.goto(URL);auth(page,login,'Регистрация')
                expect(page.locator('[name=scenario]')).to_have_count(0)
                expect(page.locator('[name=partner_login]')).to_have_count(0)
                icon=page.get_by_role('button',name='Справка: Одиночная игра')
                icon.click();expect(page.get_by_role('dialog')).to_be_visible()
                page.keyboard.press('Escape');expect(icon).to_be_focused()
                page.locator('#create-form input[name=name]').fill('Одиночная '+role)
                page.locator('#create-form select[name=role]').select_option(role)
                page.get_by_role('button',name='Начать игру').click()
                expect(page.locator('#network-context')).to_contain_text('Ход 0')
                expect(page.locator('#network-context')).to_contain_text('Без ограничения времени')
                expect(page.locator('body')).to_have_class('desk21')
                expect(page.locator('#decision')).to_be_visible()
                expect(page.locator('.desk-primary')).to_be_visible()
                if role=='cb':
                    expect(page.locator('#desk-rate-input')).to_be_visible()
                    expect(page.locator('#desk-rate-input')).not_to_have_attribute('name','rate')
                    page.locator('#desk-rate-input').fill('13.25')
                    page.locator('#desk-save-rate').click()
                    expect(page.locator('#desk-draft-status')).to_contain_text('13.25')
                    page.reload()
                    expect(page.locator('#desk-rate-input')).to_have_value('13.25')
                    page.locator('[data-tool="cb_fx"]').click()
                    expect(page.locator('[name=kind0]')).to_have_value('cb_fx')
                    page.locator('[name=kind0]').select_option('')
                else:
                    expect(page.locator('[name=vat_delta]')).to_be_visible()
                    page.locator('[data-tool="auction2"]').click()
                    expect(page.locator('[name=kind0]')).to_have_value('auction2')
                    page.locator('[name=kind0]').select_option('')
                gid=page.url.split('/campaigns/')[1].split('/')[0]
                for section in ('overview','calendar','news','market','society','banks','fiscal','advisors','crisis','journal','decision'):
                    page.locator('nav a[href="#'+section+'"]').click()
                    expect(page.locator('#'+section)).to_be_visible()
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),(role,section)
                page.locator('nav a[href="#decision"]').click()
                expect(page.locator('#network-form button[type=submit]')).to_be_enabled()
                receipts=[]
                def lose(route):
                    response=route.fetch();assert response.status==200
                    receipts.append(response.json());route.abort()
                page.route('**/decisions',lose)
                page.get_by_role('button',name='Подать решение',exact=True).click()
                expect(page.locator('#network-message')).to_contain_text('Связь потеряна',timeout=15000)
                page.unroute('**/decisions',lose)
                assert len(receipts)==1 and receipts[0]['outcome']=='COMMITTED'
                # Retry without a second committed transition.
                expect(page.locator('#network-retry')).to_be_visible()
                page.locator('#network-retry').click()
                expect(page.locator('#network-context')).to_contain_text('Ход 1')
                stop(p);p=start();ctx.close()
                fresh=browser.new_context(viewport={'width':width,'height':900})
                page=fresh.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(URL);auth(page,login,'Войти')
                page.get_by_role('button',name='Продолжить',exact=True).click()
                expect(page.locator('#network-context')).to_contain_text('Ход 1')
                assert '/campaigns/'+gid+'/terminal' in page.url
                page.locator('nav a[href="#decision"]').click()
                page.get_by_role('button',name='Подать решение',exact=True).click()
                expect(page.locator('#network-context')).to_contain_text('Ход 2')
                page.locator('nav a[href="#market"]').click()
                expect(page.locator('.desk-market')).to_have_count(3)
                expect(page.locator('.desk-channel-grid')).to_be_visible()
                expect(page.locator('.desk-facts')).to_be_visible()
                expect(page.locator('#market > details.desk-disclosure')).not_to_have_attribute('open','')
                page.locator('#market > details.desk-disclosure > summary').click()
                expect(page.locator('#market > details.desk-disclosure')).to_have_attribute('open','')
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
                page.locator('nav a[href="#decision"]').click()
                expect(page.locator('#desk-advance')).to_be_enabled()
                # Run an explicit bounded advance, or stop before meeting/crisis.
                import json
                oldrev=json.loads(page.locator('#network-context').get_attribute('data-context'))['revision']
                page.locator('#desk-advance').click()
                expect(page.locator('#network-message')).to_contain_text('останов',ignore_case=True,timeout=20000)
                import json
                rev=json.loads(page.locator('#network-context').get_attribute('data-context'))['revision']
                assert oldrev<=rev<=oldrev+6
                page.get_by_role('link',name='К списку кампаний').click()
                expect(page.locator('#lobby')).to_be_visible()
                page.get_by_role('button',name='Выйти',exact=True).click()
                expect(page.locator('#auth')).to_be_visible()
                assert not errors,errors
                assert all(u.startswith(URL) for u,k in requests if k in ('document','script','stylesheet','fetch','xhr')),requests
                fresh.close()
                print('GAME21 BROWSER PASS '+role+' width='+str(width),flush=True)
            browser.close()
    finally:stop(p)
if __name__=='__main__':main()
