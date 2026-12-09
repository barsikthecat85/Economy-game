"""Browser acceptance for isolated GAME-15, no DB or deployment."""
import subprocess,sys,time,socket
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

def run(role,port,browser):
    proc=subprocess.Popen([sys.executable,'-m','economy.headquarters15','--role',role,'--port',str(port)])
    url=f'http://127.0.0.1:{port}/'
    try:
        for _ in range(60):
            try:
                with urlopen(url,timeout=2) as res:
                    assert res.status==200
                break
            except OSError:time.sleep(.2)
        else:raise AssertionError('headquarters not ready')
        page=browser.new_page(viewport={'width':1280,'height':900})
        errors=[];page.on('pageerror',lambda err:errors.append(str(err)))
        page.goto(url)
        assert page.locator('h1').inner_text()==('Председатель Центрального банка' if role=='cb' else 'Министр финансов')
        before=page.locator('.date b').inner_text()
        help=page.locator('.help summary').first
        help.focus();page.keyboard.press('Enter')
        assert page.locator('.help[open]').count()==1
        page.keyboard.press('Escape')
        assert page.locator('.help[open]').count()==0
        assert help.evaluate('(e)=>e===document.activeElement')
        page.locator('nav a[href="#decision"]').click()
        page.locator('[name=kind0]').select_option('guidance' if role=='cb' else 'debt_mix')
        page.locator('[name=amount0]').fill('0.1')
        page.get_by_role('button',name='Применить решения и завершить ход').click()
        page.wait_for_url(url+'#journal')
        assert page.locator('.date b').inner_text()!=before
        assert page.locator('#journal tbody tr').count()>0
        page.locator('#journal-search').fill('NO_MATCH_123')
        assert page.locator('#journal tbody tr:visible').count()==0
        for width in (390,320):
            page.set_viewport_size({'width':width,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
        page.locator('nav a[href="#market"]').click()
        if page.locator('[data-series]').count():
            box=page.locator('[data-series]').first
            name=box.get_attribute('data-series')
            box.uncheck()
            assert not page.locator('#series-'+name).is_visible()
            box.check()
        assert not errors,errors
        page.close()
    finally:
        proc.terminate();proc.wait(timeout=10)
if __name__=='__main__':
    with sync_playwright() as p:
        browser=p.chromium.launch()
        for role,port in [('cb',8795),('fin',8796)]:run(role,port,browser)
        browser.close()
    print('GAME15 DESKTOP MOBILE BOTH ROLES PASS')
