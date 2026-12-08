"""Actual browser smoke, run against local uvicorn in CI."""
import os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright, expect

URL='http://127.0.0.1:8765/economy'
def ready():
    for _ in range(100):
        try:
            with urllib.request.urlopen(URL+'/healthz',timeout=.5) as r:
                if r.status==200: return
        except OSError: time.sleep(.15)
    raise RuntimeError('server did not start')

def run():
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for width,height,role in [(1440,900,'cb'),(390,844,'fin')]:
            context=browser.new_context(viewport={'width':width,'height':height})
            page=context.new_page(); errors=[]
            page.on('pageerror',lambda e: errors.append(str(e)))
            page.goto(URL+'/')
            page.locator('#auth-form input[name=login]').fill('browser_'+role)
            page.locator('#auth-form input[name=password]').fill('browser-test-password')
            page.get_by_role('button',name='Регистрация').click()
            expect(page.locator('#create-form')).to_be_visible()
            page.locator('#game-name').fill('Кампания '+role)
            page.locator('input[name=role][value='+role+']').check()
            page.get_by_role('button',name='Начать кампанию').click()
            expect(page.locator('#game-title')).to_have_text('Кампания '+role)
            expect(page.locator('#turn-label')).to_have_text('Ход 0 / 49')
            help_icon=page.locator('#kpis').get_by_role('button',name='Справка: Ключевая ставка')
            help_icon.click()
            dialog=page.get_by_role('dialog')
            expect(dialog).to_be_visible()
            expect(dialog).to_contain_text('Основная ставка')
            page.keyboard.press('Escape')
            expect(dialog).not_to_be_visible()
            expect(help_icon).to_be_focused()
            for key in ('markets','firms','banks','budget','external','politics','news','sources','decision'):
                page.locator('[data-section='+key+']').click()
                expect(page.locator('#section h2')).to_be_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'),key
            fields=page.locator('#decision-form .decision-field')
            assert fields.count()==(3 if role=='cb' else 12)
            for i in range(fields.count()):
                row=fields.nth(i); inp=row.locator('input'); original=inp.input_value()
                row.get_by_role('button',name='Справка:',exact=False).click()
                expect(dialog).to_be_visible()
                assert len(dialog.locator('#context-help-body').inner_text())>60
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
                dialog.get_by_role('button',name='Закрыть').click()
                expect(dialog).not_to_be_visible()
                assert inp.input_value()==original
                expect(page.locator('#turn-label')).to_have_text('Ход 0 / 49')
            if role=='cb': page.locator('#field-rate').fill('15')
            else: page.locator('#field-vat_delta').fill('1')
            page.get_by_role('button',name='Принять решение и завершить ход').click()
            expect(page.locator('#turn-label')).to_have_text('Ход 1 / 49')
            for section in ('overview','markets','budget'):
                page.locator('[data-section='+section+']').click()
                count=page.evaluate("""() => {
                    let count=0;
                    for (const chart of document.querySelectorAll('.chart-wrap')) {
                        const plot=chart.querySelector('svg.chart');
                        if (!plot) continue;
                        for (const item of chart.querySelectorAll('.legend-item')) {
                            const key=item.dataset.series;
                            const sample=item.querySelector('line');
                            const line=plot.querySelector('polyline[data-series="'+key+'"]');
                            const dot=plot.querySelector('circle[data-series="'+key+'"]');
                            if (!dot || dot.getAttribute('fill')!==sample.getAttribute('stroke')) throw Error('legend/dot '+key);
                            if (line && ['stroke','stroke-width','stroke-dasharray'].some(a=>line.getAttribute(a)!==sample.getAttribute(a))) throw Error('legend/line '+key);
                            count++;
                        }
                    }
                    return count;
                }""")
                assert count>0,section
            for key in ('markets','firms','banks','budget','external','politics','news','journal'):
                page.locator('[data-section='+key+']').click()
                expect(page.locator('#section h2')).to_be_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'),key
            expect(page.locator('details summary')).to_contain_text('Ход 1')
            page.reload()
            expect(page.locator('#game-list')).to_contain_text('Кампания '+role)
            page.get_by_role('button',name='Открыть').click()
            expect(page.locator('#turn-label')).to_have_text('Ход 1 / 49')
            assert not errors,errors
            context.close()
        browser.close()
    print('Browser smoke PASS: desktop 1440, mobile 390, both roles, all sections, actual turn and reload')

if __name__=='__main__':
    proc=subprocess.Popen([sys.executable,'-m','uvicorn','economy.server:factory','--factory','--host','127.0.0.1','--port','8765'])
    try: ready(); run()
    finally: proc.terminate(); proc.wait(timeout=10)
