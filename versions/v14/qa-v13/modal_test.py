from pathlib import Path
from playwright.sync_api import sync_playwright
HERE=Path(__file__).resolve().parent; ROOT=HERE.parent
URL=(ROOT/'index.html').as_uri()
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless=True)
    for w,h,name in [(1440,1000,'1440'),(390,844,'390')]:
        c=b.new_context(viewport={'width':w,'height':h}, locale='ru-RU', accept_downloads=True)
        page=c.new_page(); errors=[]; downloads=[]; bad=[]
        page.on('pageerror', lambda e: errors.append('PAGE '+str(e)))
        page.on('console', lambda m: errors.append('CONSOLE '+m.text) if m.type=='error' else None)
        page.on('response', lambda r: bad.append((r.status, r.url)) if r.status>=400 else None)
        page.on('download', lambda d: downloads.append(d))
        page.goto(URL, wait_until='load'); page.wait_for_timeout(500)
        print(name, 'initial overflow', page.evaluate('document.documentElement.scrollWidth-document.documentElement.clientWidth'), 'modal hidden', page.locator('#project-modal').is_hidden())
        page.locator('[data-project-open="compare"]').click(); page.wait_for_timeout(500)
        print(name, 'open', page.locator('#project-modal').is_visible(), 'title', page.locator('#project-modal-title').inner_text(), 'desc', page.locator('#project-modal-description').inner_text()[:40], 'site', page.locator('#project-modal-site').get_attribute('href'), 'focus', page.evaluate('document.activeElement.className'))
        page.screenshot(path=str(HERE/f'v13-modal-{name}.png'), full_page=False)
        page.locator('#project-modal-demo').click(); page.wait_for_timeout(250)
        print(name, 'menu', page.locator('#project-download-menu').is_visible(), 'opts', page.locator('#project-download-menu [role="menuitem"]').all_inner_texts())
        page.screenshot(path=str(HERE/f'v13-menu-{name}.png'), full_page=False)
        page.locator('#project-download-menu [data-platform="macOS"]').click(); page.wait_for_timeout(250)
        print(name, 'note', page.locator('#project-modal-note').inner_text(), 'downloads', len(downloads), 'menu visible', page.locator('#project-download-menu').is_visible())
        page.keyboard.press('Escape'); page.wait_for_timeout(350)
        print(name, 'closed', page.locator('#project-modal').is_hidden(), 'trigger focus', page.evaluate('document.activeElement.getAttribute("data-project-open")'))
        page.locator('[data-project-open="exif"]').click(); page.wait_for_timeout(300)
        print(name, 'second title', page.locator('#project-modal-title').inner_text(), 'second site', page.locator('#project-modal-site').get_attribute('href'))
        page.locator('.project-modal__backdrop').click(position={'x':5,'y':5}); page.wait_for_timeout(350)
        print(name, 'backdrop closed', page.locator('#project-modal').is_hidden(), 'overflow', page.evaluate('document.documentElement.scrollWidth-document.documentElement.clientWidth'), 'errors', errors, 'bad', bad)
        c.close()
    b.close()
