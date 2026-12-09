"""Real loopback browser, both roles, all new panels and keyboard help."""
import subprocess,sys,time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
def run(role,port,browser):
    proc=subprocess.Popen([sys.executable,'-m','economy.terminal17','--role',role,'--port',str(port)])
    url=f'http://127.0.0.1:{port}/'
    try:
        for _ in range(80):
            try:
                with urlopen(url,timeout=2) as res:assert res.status==200
                break
            except OSError:
                if proc.poll() is not None:raise AssertionError('terminal exited')
                time.sleep(.15)
        else:raise AssertionError('terminal not ready')
        page=browser.new_page(viewport={'width':1280 if role=='cb' else 390,'height':900})
        errors=[];page.on('pageerror',lambda err:errors.append(str(err)))
        page.goto(url)
        expect(page.locator('header small')).to_contain_text('0.14.0-integrated-experimental')
        for section,count in (('society',8),('market',8),('fiscal',7)):
            page.locator('nav a[href="#'+section+'"]').click()
            panel=page.locator('#game17-'+section)
            expect(panel).to_be_visible();expect(panel.locator('summary')).to_have_count(count)
            hint=panel.locator('summary').first;hint.focus();page.keyboard.press('Enter')
            expect(panel.locator('details[open] [role=note]')).to_be_visible()
            page.keyboard.press('Escape');expect(panel.locator('details[open]')).to_have_count(0)
            expect(hint).to_be_focused()
        for _ in range(55):
            page.locator('nav a[href="#decision"]').click()
            old=page.locator('.date b').inner_text()
            page.get_by_role('button',name='Применить решения и завершить ход').click()
            page.wait_for_url(url+'#journal')
            expect(page.locator('.date b')).not_to_have_text(old)
            page.locator('nav a[href="#society"]').click()
            if '2026-12' in page.locator('#game17-society').inner_text():break
        else:raise AssertionError('monthly release missing')
        assert all(t!='—' for t in page.locator('#game17-society dd').all_inner_texts())
        for width in (390,320):
            page.set_viewport_size({'width':width,'height':844})
            for section in ('society','market','fiscal','crisis','banks'):
                page.locator('nav a[href="#'+section+'"]').click()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'), (section,width,page.evaluate('''() => Array.from(document.querySelectorAll("main *")).filter(e=>e.getBoundingClientRect().right>innerWidth+1 && e.getBoundingClientRect().width>0 && !e.closest(".scroll")).slice(0,12).map(e=>[e.tagName,e.className?.baseVal||e.className,e.getBoundingClientRect().right])'''))
        assert not errors,errors
        print('GAME17 BROWSER PASS '+role,flush=True)
        page.close()
    finally:proc.terminate();proc.wait(timeout=10)
if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for role,port in [('cb',8798),('fin',8799)]:run(role,port,browser)
        browser.close()
