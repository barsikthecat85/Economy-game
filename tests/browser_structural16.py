"""Both roles: actual local structural terminal, release lag, accessible hints."""
import subprocess,sys,time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

def run(role,port,browser):
    proc=subprocess.Popen([sys.executable,'-m','economy.terminal16_4c','--role',role,'--port',str(port)])
    url=f'http://127.0.0.1:{port}/'
    try:
        for _ in range(80):
            try:
                with urlopen(url,timeout=2) as res:
                    assert res.status==200
                break
            except OSError:
                if proc.poll() is not None:raise AssertionError('terminal exited')
                time.sleep(.15)
        else:raise AssertionError('structural terminal not ready')
        page=browser.new_page(viewport={'width':1280 if role=='cb' else 390,'height':900})
        errors=[];page.on('pageerror',lambda err:errors.append(str(err)))
        page.goto(url)
        assert page.locator('header small').inner_text().endswith('0.12.0-structural-experimental')
        page.locator('nav a[href="#banks"]').click()
        report=page.locator('#structural-report')
        expect(report).to_contain_text('Первый отчёт ожидает плановой публикации')
        hint=report.get_by_label('Справка: Оплаченные инвестиции')
        hint.focus();page.keyboard.press('Enter')
        expect(report.locator('details[open]')).to_have_count(1)
        expect(report.locator('details[open] [role=note]')).to_contain_text('Уменьшают денежные средства предприятия')
        page.keyboard.press('Escape');expect(report.locator('details[open]')).to_have_count(0)
        expect(hint).to_be_focused()
        for _ in range(55):
            page.locator('nav a[href="#decision"]').click()
            old=page.locator('.date b').inner_text()
            page.get_by_role('button',name='Применить решения и завершить ход').click()
            page.wait_for_url(url+'#journal')
            expect(page.locator('.date b')).not_to_have_text(old)
            page.locator('nav a[href="#banks"]').click()
            if 'Период: 2026-12' in report.inner_text():break
        else:raise AssertionError('initial release missing')
        expect(report.locator('dd')).to_have_count(9)
        assert all(t!='—' for t in report.locator('dd').all_inner_texts())
        for width in (390,320):
            page.set_viewport_size({'width':width,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
        assert not errors,errors
        print('GAME164C BROWSER PASS '+role,flush=True)
        page.close()
    finally:
        proc.terminate();proc.wait(timeout=10)
if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for role,port in [('cb',8798),('fin',8799)]:run(role,port,browser)
        browser.close()
