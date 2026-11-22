from pathlib import Path
from playwright.sync_api import sync_playwright
HERE=Path('.').resolve()
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless=True)
    for w,h,name in [(1440,1000,'v12-1440'),(390,844,'v12-390')]:
        c=b.new_context(viewport={'width':w,'height':h}, locale='ru-RU'); page=c.new_page(); errors=[]
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto((HERE/'index.html').as_uri(), wait_until='load'); page.wait_for_timeout(700)
        page.evaluate('document.querySelector("#projects").scrollIntoView({block:"start"})'); page.wait_for_timeout(700)
        print(name, page.locator('#projects-title').inner_text(), '| overflow', page.evaluate('document.documentElement.scrollWidth-document.documentElement.clientWidth'), '| errors', errors)
        page.screenshot(path=str(HERE/f'{name}.png'))
        c.close()
    b.close()
