from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path.cwd(); URL=(ROOT/'index.html').as_uri()
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless=True)
    for w,h in [(1440,1000),(390,844),(320,780)]:
        c=b.new_context(viewport={'width':w,'height':h}, locale='ru-RU'); page=c.new_page()
        page.goto(URL); page.wait_for_timeout(400); page.locator('#projects').scroll_into_view_if_needed(); page.wait_for_timeout(300)
        page.locator('[data-project-open="compare"]').click(); page.wait_for_timeout(400)
        print(w, 'closed panel', page.locator('.project-modal__panel').bounding_box(), 'scroll', page.evaluate('({sh:document.querySelector(".project-modal__panel").scrollHeight, ch:document.querySelector(".project-modal__panel").clientHeight})'))
        page.locator('#project-modal-demo').click(); page.wait_for_timeout(250)
        print(w, 'open panel', page.locator('.project-modal__panel').bounding_box(), 'scroll', page.evaluate('({sh:document.querySelector(".project-modal__panel").scrollHeight, ch:document.querySelector(".project-modal__panel").clientHeight})'))
        print(w, 'menu', page.locator('#project-download-menu').bounding_box(), 'demo', page.locator('#project-modal-demo').bounding_box(), 'viewport', page.evaluate('({w:innerWidth,h:innerHeight})'))
        c.close()
    b.close()
