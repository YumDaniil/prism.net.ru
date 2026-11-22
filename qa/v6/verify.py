from __future__ import annotations

import json
from html.parser import HTMLParser
from pathlib import Path
from playwright.sync_api import sync_playwright


class DocumentAudit(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        values = dict(attrs)
        if "id" in values:
            self.ids.append(values["id"])
        if "href" in values:
            self.hrefs.append(values["href"])


ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "versions" / "v6"
OUT = Path(__file__).resolve().parent
URL = (SITE / "index.html").as_uri()
TARGET = "https://prism.net.ru/projects/prism-site-compare/"
report: dict = {"site": str(SITE), "url": URL, "checks": {}, "page_errors": [], "console_errors": [], "external_requests": []}
failures: list[str] = []


def check(name: str, passed: bool, details=None) -> None:
    report["checks"][name] = {"passed": bool(passed), "details": details}
    if not passed:
        failures.append(name)


audit = DocumentAudit()
audit.feed((SITE / "index.html").read_text(encoding="utf-8"))
duplicates = sorted({value for value in audit.ids if audit.ids.count(value) > 1})
check("html_ids_are_unique", not duplicates, duplicates)
check("project_link_is_exact_and_unique", audit.hrefs.count(TARGET) == 1, audit.hrefs.count(TARGET))
check("local_assets_exist", all((SITE / asset).is_file() for asset in ("favicon.svg", "site.css", "site.js")),
      {asset: (SITE / asset).is_file() for asset in ("favicon.svg", "site.css", "site.js")})


def attach_monitors(page) -> None:
    page.on("pageerror", lambda error: report["page_errors"].append(str(error)))
    page.on("console", lambda msg: report["console_errors"].append(msg.text) if msg.type == "error" else None)
    page.on("request", lambda request: report["external_requests"].append(request.url)
            if request.url.startswith(("http://", "https://")) else None)


def verify_page(page, width: int, height: int, screenshot: Path) -> dict:
    attach_monitors(page)
    page.set_viewport_size({"width": width, "height": height})
    page.goto(URL, wait_until="load")
    page.locator(".project-card").scroll_into_view_if_needed()
    page.wait_for_function("document.querySelector('.project-card')?.classList.contains('is-visible')")
    page.wait_for_timeout(950)
    state = page.evaluate("""() => {
      const card = document.querySelector('.project-card');
      const link = card?.querySelector('.project-card__link');
      const rect = card?.getBoundingClientRect();
      const skipLink = document.querySelector('.skip-link');
      const skipRect = skipLink?.getBoundingClientRect();
      const anchors = [...document.querySelectorAll('a[href^="#"]')].map(a => a.getAttribute('href'));
      return {
        title: document.title,
        cardCount: document.querySelectorAll('.project-card').length,
        cardTitle: card?.querySelector('h3')?.textContent.trim(),
        href: link?.getAttribute('href'),
        status: card?.querySelector('.project-card__status')?.textContent.trim(),
        featureCount: card?.querySelectorAll('.project-card__features li').length,
        noOldEmptyState: !document.querySelector('.projects__empty'),
        noHorizontalOverflow: document.documentElement.scrollWidth <= innerWidth + 1 && document.body.scrollWidth <= innerWidth + 1,
        cardInViewport: rect ? rect.left >= -1 && rect.right <= innerWidth + 1 : false,
        skipLinkHiddenWhenNotFocused: skipRect ? skipRect.bottom <= 0 : false,
        brokenAnchors: anchors.filter(href => !document.getElementById(href.slice(1))),
        previewWidth: card?.querySelector('.project-preview')?.getBoundingClientRect().width
      };
    }""")
    page.evaluate("""() => {
      document.querySelectorAll('[data-reveal]').forEach((element) => element.classList.add('is-visible'));
      window.scrollTo(0, 0);
    }""")
    page.wait_for_timeout(950)
    page.screenshot(path=str(screenshot), full_page=True, animations="disabled")
    return state


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)
    desktop_context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="no-preference")
    desktop = desktop_context.new_page()
    desktop_state = verify_page(desktop, 1440, 900, OUT / "desktop.png")
    check("desktop_title", desktop_state["title"] == "Prism — цифровое проще", desktop_state["title"])
    check("one_project_card", desktop_state["cardCount"] == 1, desktop_state["cardCount"])
    check("project_name", desktop_state["cardTitle"] == "Prism Site Compare", desktop_state["cardTitle"])
    check("exact_destination", desktop_state["href"] == TARGET, desktop_state["href"])
    check("honest_page_status", desktop_state["status"] == "Страница готовится", desktop_state["status"])
    check("three_features", desktop_state["featureCount"] == 3, desktop_state["featureCount"])
    check("old_empty_state_removed", desktop_state["noOldEmptyState"], desktop_state["noOldEmptyState"])
    check("desktop_no_horizontal_overflow", desktop_state["noHorizontalOverflow"], desktop_state)
    check("desktop_card_fits_viewport", desktop_state["cardInViewport"], desktop_state)
    check("desktop_skip_link_stays_hidden", desktop_state["skipLinkHiddenWhenNotFocused"], desktop_state["skipLinkHiddenWhenNotFocused"])
    check("internal_anchors_resolve", not desktop_state["brokenAnchors"], desktop_state["brokenAnchors"])
    check("preview_has_width", bool(desktop_state["previewWidth"] and desktop_state["previewWidth"] > 200), desktop_state["previewWidth"])

    mobile_context = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    mobile = mobile_context.new_page()
    mobile_state = verify_page(mobile, 390, 844, OUT / "mobile.png")
    check("mobile_no_horizontal_overflow", mobile_state["noHorizontalOverflow"], mobile_state)
    check("mobile_card_fits_viewport", mobile_state["cardInViewport"], mobile_state)
    check("mobile_skip_link_stays_hidden", mobile_state["skipLinkHiddenWhenNotFocused"], mobile_state["skipLinkHiddenWhenNotFocused"])
    check("mobile_destination_matches", mobile_state["href"] == TARGET, mobile_state["href"])
    menu = mobile.locator("#menu-toggle")
    menu.click()
    menu_open = menu.get_attribute("aria-expanded") == "true" and mobile.locator("#site-nav").is_visible()
    check("mobile_menu_opens", menu_open, {"expanded": menu.get_attribute("aria-expanded"), "visible": mobile.locator("#site-nav").is_visible()})
    mobile.locator('#site-nav a[href="#projects"]').click()
    mobile.wait_for_timeout(900)
    menu_closed = menu.get_attribute("aria-expanded") == "false"
    check("project_nav_closes_mobile_menu", menu_closed, {"expanded": menu.get_attribute("aria-expanded"), "hash": mobile.evaluate("location.hash")})
    anchor_position = mobile.evaluate("""() => {
      const section = document.querySelector('#projects').getBoundingClientRect();
      const header = document.querySelector('#site-header').getBoundingClientRect();
      return {sectionTop:section.top, headerBottom:header.bottom, unobscured:section.top >= header.bottom - 1};
    }""")
    check("project_anchor_clears_sticky_header", anchor_position["unobscured"], anchor_position)

    narrow_context = browser.new_context(viewport={"width": 320, "height": 740}, reduced_motion="reduce")
    narrow = narrow_context.new_page()
    narrow_state = verify_page(narrow, 320, 740, OUT / "mobile-320.png")
    check("narrow_mobile_no_horizontal_overflow", narrow_state["noHorizontalOverflow"], narrow_state)
    check("narrow_mobile_project_link_matches", narrow_state["href"] == TARGET, narrow_state["href"])

    check("no_uncaught_page_errors", not report["page_errors"], report["page_errors"])
    check("no_console_errors", not report["console_errors"], report["console_errors"])
    check("no_external_requests", not report["external_requests"], report["external_requests"])
    browser.close()

report["summary"] = {"passed": len(report["checks"]) - len(failures), "failed": len(failures), "failure_names": failures}
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report["summary"], ensure_ascii=False))
print(f"Report: {OUT / 'report.json'}")
print(f"Screenshots: {OUT / 'desktop.png'}; {OUT / 'mobile.png'}; {OUT / 'mobile-320.png'}")
raise SystemExit(1 if failures else 0)
