from pathlib import Path
from playwright.sync_api import sync_playwright
HERE=Path(__file__).resolve().parent; ROOT=HERE.parent
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless=True)
    for w,h in [(1440,1000),(390,844)]:
        c=b.new_context(viewport={'width':w,'height':h}, locale='ru-RU'); page=c.new_page()
        page.goto((ROOT/'index.html').as_uri(), wait_until='load'); page.wait_for_timeout(1000)
        page.evaluate('document.querySelector("#projects").scrollIntoView({block:"start"});'); page.wait_for_timeout(700)
        print('\n',w,page.evaluate('''() => [...document.querySelectorAll('.project-card')].map((e,i)=>{const r=e.getBoundingClientRect(); const s=getComputedStyle(e); return {i, cls:e.className, rect:{top:r.top,left:r.left,width:r.width,height:r.height,bottom:r.bottom}, display:s.display, opacity:s.opacity, visibility:s.visibility, grid:s.gridTemplateColumns, transform:s.transform, text:e.querySelector('.project-card__title')?.innerText}})'''))
        print('page', page.evaluate('({scrollY,docH:document.documentElement.scrollHeight, bodyH:document.body.scrollHeight})'))
        c.close()
    b.close()
