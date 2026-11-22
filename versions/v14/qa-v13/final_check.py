from pathlib import Path
from playwright.sync_api import sync_playwright
HERE=Path(__file__).resolve().parent; ROOT=HERE.parent
URL=(ROOT/'index.html').as_uri()
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless=True)
    c=b.new_context(viewport={'width':1440,'height':1000}, locale='ru-RU')
    page=c.new_page(); errors=[]
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda m: errors.append(m.text) if m.type=='error' else None)
    page.goto(URL, wait_until='load'); page.wait_for_timeout(500)
    page.locator('#projects').scroll_into_view_if_needed(); page.wait_for_timeout(700)
    page.screenshot(path=str(HERE/'v13-projects-1440.png'), full_page=False)
    print('open buttons', page.locator('[data-project-open]').count(), 'href anchors in cards', page.locator('.project-card__copy a.project-card__link').count(), 'errors', errors)
    # keyboard open and menu
    page.locator('[data-project-open="compare"]').focus(); page.keyboard.press('Enter'); page.wait_for_timeout(400)
    print('modal open via keyboard', page.locator('#project-modal').is_visible(), 'focus', page.evaluate('document.activeElement.id || document.activeElement.className'))
    page.locator('#project-modal-demo').click(); page.wait_for_timeout(200)
    page.locator('#project-download-menu [data-platform="Windows"]').click(); page.wait_for_timeout(200)
    print('windows note', page.locator('#project-modal-note').inner_text())
    page.keyboard.press('Escape'); page.wait_for_timeout(350)
    print('closed', page.locator('#project-modal').is_hidden(), 'errors', errors)
    c.close(); b.close()
