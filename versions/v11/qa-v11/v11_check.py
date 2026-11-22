from pathlib import Path
from playwright.sync_api import sync_playwright
HERE=Path(__file__).resolve().parent; ROOT=HERE.parent
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless=True)
    for w,h,name in [(1440,1000,'v11-1440'),(960,900,'v11-960'),(680,900,'v11-680'),(390,844,'v11-390')]:
        c=b.new_context(viewport={'width':w,'height':h}, locale='ru-RU')
        page=c.new_page(); errors=[]
        page.on('pageerror', lambda e: errors.append('pageerror: '+str(e)))
        page.on('console', lambda m: errors.append('console: '+m.text) if m.type=='error' else None)
        page.goto((ROOT/'index.html').as_uri(), wait_until='load'); page.wait_for_timeout(1200)
        page.evaluate('window.scrollTo(0, document.querySelector("#projects").offsetTop)'); page.wait_for_timeout(700)
        print(name, page.evaluate('({sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth,cards:document.querySelectorAll(".project-card").length,links:[...document.querySelectorAll(".project-card__link")].map(a=>a.href)})'), errors)
        page.screenshot(path=str(HERE/f'{name}.png'), full_page=True)
        c.close()
    b.close()
