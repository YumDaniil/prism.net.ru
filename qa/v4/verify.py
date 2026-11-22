from __future__ import annotations

import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "versions" / "v4"
OUT = Path(__file__).resolve().parent
URL = (SITE / "index.html").as_uri()
PULSE_INIT_SCRIPT = r"""
(() => {
  const originalArc = CanvasRenderingContext2D.prototype.arc;
  const originalStroke = CanvasRenderingContext2D.prototype.stroke;
  window.__prismPulseSamples = [];
  CanvasRenderingContext2D.prototype.arc = function(...args) {
    if (this.canvas?.id === 'prism-scene') this.__prismLastArcRadius = args[2];
    return originalArc.apply(this, args);
  };
  CanvasRenderingContext2D.prototype.stroke = function(...args) {
    const color = String(this.strokeStyle).replaceAll(' ', '');
    const prefix = 'rgba(232,196,134,';
    if (this.canvas?.id === 'prism-scene' && color.startsWith(prefix) && color.endsWith(')') && this.lineWidth >= 1.19 && this.lineWidth <= 1.61) {
      window.__prismPulseSamples.push({radius:this.__prismLastArcRadius, alpha:Number(color.slice(prefix.length, -1)), time:performance.now()});
    }
    return originalStroke.apply(this, args);
  };
})();
"""

failures: list[str] = []
report: dict = {
    "site": str(SITE),
    "url": URL,
    "checks": {},
    "page_errors": [],
    "console_errors": [],
    "external_requests": [],
}


def check(name: str, condition: bool, details=None) -> None:
    report["checks"][name] = {"passed": bool(condition), "details": details}
    if not condition:
        failures.append(name)


def attach_monitors(page) -> None:
    page.on("pageerror", lambda error: report["page_errors"].append(str(error)))
    page.on(
        "console",
        lambda message: report["console_errors"].append(message.text)
        if message.type == "error"
        else None,
    )
    page.on(
        "request",
        lambda request: report["external_requests"].append(request.url)
        if request.url.startswith(("http://", "https://"))
        else None,
    )


def layout_metrics(page) -> dict:
    return page.evaluate(
        """() => {
          const rect = (selector) => {
            const el = document.querySelector(selector);
            if (!el) return null;
            const r = el.getBoundingClientRect();
            return {left:r.left, right:r.right, top:r.top, bottom:r.bottom,
                    width:r.width, height:r.height, scrollWidth:el.scrollWidth,
                    clientWidth:el.clientWidth};
          };
          return {
            viewport: {width: innerWidth, height: innerHeight},
            document: {width: document.documentElement.scrollWidth,
                       bodyWidth: document.body.scrollWidth,
                       height: document.documentElement.scrollHeight},
            heroCopy: rect('.hero__copy'),
            scrollCue: rect('.hero__scroll'),
            title: rect('.hero__title'),
            prism: rect('#scroll-prism'),
            motionReady: document.documentElement.classList.contains('motion-ready'),
            motionCanvas: (() => {
              const canvas = document.querySelector('#prism-scene');
              if (!canvas) return null;
              const style = getComputedStyle(canvas);
              return {width:canvas.width, height:canvas.height,
                      opacity:style.opacity, display:style.display};
            })(),
            nav: rect('#site-nav'),
            projectEmpty: rect('.projects__empty'),
            footer: rect('.site-footer'),
            prismOpacity: getComputedStyle(document.querySelector('#scroll-prism')).opacity,
            reveals: {total: document.querySelectorAll('[data-reveal]').length,
                      shown: document.querySelectorAll('[data-reveal].is-visible').length}
          };
        }"""
    )


def canvas_signature(page) -> int | None:
    return page.evaluate(
        """() => {
          const canvas = document.querySelector('#prism-scene');
          if (!canvas || !canvas.width || !canvas.height) return null;
          const context = canvas.getContext('2d');
          const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
          let signature = 0;
          for (let y = 0; y < canvas.height; y += 19) {
            for (let x = 0; x < canvas.width; x += 19) {
              const index = (y * canvas.width + x) * 4;
              signature = (signature + pixels[index] * 3
                + pixels[index + 1] * 5 + pixels[index + 2] * 7) % 2147483647;
            }
          }
          return signature;
        }"""
    )


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)

    # Desktop baseline and visual capture.
    desktop_context = browser.new_context(
        viewport={"width": 1440, "height": 900}, reduced_motion="no-preference"
    )
    desktop = desktop_context.new_page()
    attach_monitors(desktop)
    desktop.add_init_script(PULSE_INIT_SCRIPT)
    desktop.goto(URL, wait_until="networkidle")
    desktop.wait_for_function(
        "document.querySelector('.hero__copy')?.classList.contains('is-visible')"
    )
    desktop.wait_for_timeout(1000)
    desktop_metrics = layout_metrics(desktop)
    desktop.screenshot(path=str(OUT / "desktop-top.png"), full_page=False)
    check(
        "desktop_layout_1440",
        desktop_metrics["document"]["width"] == 1440,
        desktop_metrics,
    )
    check("page_title", desktop.title() == "Prism — цифровое яснее", desktop.title())
    check(
        "motion_scene_visible_at_top",
        desktop_metrics["motionReady"]
        and desktop_metrics["motionCanvas"] is not None
        and desktop_metrics["motionCanvas"]["width"] > 0
        and float(desktop_metrics["motionCanvas"]["opacity"]) >= 0.9,
        desktop_metrics["motionCanvas"],
    )
    first_frame = canvas_signature(desktop)
    desktop.wait_for_timeout(650)
    second_frame = canvas_signature(desktop)
    check(
        "canvas_scene_changes_over_time",
        first_frame is not None and second_frame != first_frame,
        {"first": first_frame, "second": second_frame},
    )

    # A mouse pulse must stay compact, expand from zero, and dissolve completely.
    desktop.mouse.click(210, 210)
    desktop.wait_for_function("window.__prismPulseSamples.length > 0")
    desktop.wait_for_timeout(220)
    desktop.screenshot(path=str(OUT / "desktop-pulse.png"), full_page=False)
    desktop.wait_for_timeout(1180)
    pulse_count_before_settle = desktop.evaluate("window.__prismPulseSamples.length")
    desktop.wait_for_timeout(250)
    pulse_stats = desktop.evaluate(
        """() => {
          const samples = window.__prismPulseSamples;
          return {
            count:samples.length,
            countAfterSettle:window.__prismPulseSamples.length,
            maxRadius:Math.max(...samples.map(sample => sample.radius)),
            firstRadius:samples[0]?.radius,
            firstAlpha:samples[0]?.alpha,
            lastAlpha:samples.at(-1)?.alpha,
            timeSpan:samples.at(-1)?.time - samples[0]?.time
          };
        }"""
    )
    pulse_stats["countBeforeSettle"] = pulse_count_before_settle
    check(
        "click_pulse_stays_small_then_dissolves",
        pulse_stats["count"] >= 10
        and pulse_stats["maxRadius"] >= 20
        and pulse_stats["maxRadius"] <= 70
        and pulse_stats["firstRadius"] <= 10
        and pulse_stats["lastAlpha"] <= 0.04
        and pulse_stats["lastAlpha"] < pulse_stats["firstAlpha"]
        and pulse_stats["countAfterSettle"] == pulse_stats["countBeforeSettle"],
        pulse_stats,
    )

    # Scroll must drive the page indicator, prism transform and SVG beam.
    desktop.evaluate("window.scrollTo(0, document.documentElement.scrollHeight / 2)")
    desktop.wait_for_function(
        "parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--page-progress')) > 0.4"
    )
    desktop.wait_for_timeout(100)
    middle_scroll = desktop.evaluate(
        """() => ({
          progress: parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--page-progress')),
          rotation: getComputedStyle(document.documentElement).getPropertyValue('--scroll-rotation').trim(),
          scale: getComputedStyle(document.documentElement).getPropertyValue('--scroll-scale').trim(),
          opacity: getComputedStyle(document.documentElement).getPropertyValue('--scroll-opacity').trim(),
          beamDasharray: document.querySelector('#beam-path').style.strokeDasharray,
          beamDashoffset: document.querySelector('#beam-path').style.strokeDashoffset
        })"""
    )
    desktop.wait_for_timeout(950)
    desktop.screenshot(path=str(OUT / "desktop-scroll.png"), full_page=False)
    check(
        "scroll_drives_prism_and_beam",
        middle_scroll["progress"] > 0.4
        and middle_scroll["beamDasharray"]
        and middle_scroll["beamDashoffset"]
        and middle_scroll["rotation"],
        middle_scroll,
    )
    desktop.evaluate(
        """() => {
          window.__prismRotationSamples = [];
          window.__samplePrismMotion = true;
          const prism = document.querySelector('#scroll-prism');
          const sample = () => {
            if (!window.__samplePrismMotion) return;
            window.__prismRotationSamples.push(
              parseFloat(prism.style.getPropertyValue('--scroll-rotation')) || 0
            );
            requestAnimationFrame(sample);
          };
          requestAnimationFrame(sample);
          document.documentElement.style.scrollBehavior = 'auto';
          window.scrollTo(0, document.documentElement.scrollHeight);
        }"""
    )
    desktop.wait_for_function(
        "parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--page-progress')) > 0.99"
    )
    desktop.wait_for_timeout(850)
    scroll_motion = desktop.evaluate(
        """() => {
          window.__samplePrismMotion = false;
          const values = window.__prismRotationSamples;
          const deltas = values.slice(1).map((value, index) => Math.abs(value - values[index]));
          return {
            sampleCount:values.length,
            maxRotationStep:deltas.length ? Math.max(...deltas) : null,
            finalRotation:values.at(-1),
            progress:parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--page-progress'))
          };
        }"""
    )
    desktop.screenshot(path=str(OUT / "desktop-scroll-settled.png"), full_page=False)
    check(
        "prism_scroll_motion_is_smoothed",
        scroll_motion["sampleCount"] >= 20
        and scroll_motion["maxRotationStep"] <= 32
        and abs(scroll_motion["finalRotation"] - 540) <= 2
        and scroll_motion["progress"] > 0.99,
        scroll_motion,
    )
    desktop.wait_for_function(
        "document.querySelectorAll('[data-reveal].is-visible').length === document.querySelectorAll('[data-reveal]').length"
    )
    desktop.wait_for_timeout(950)
    desktop.evaluate(
        "document.documentElement.style.scrollBehavior = 'auto'; window.scrollTo(0, 0)"
    )
    desktop.wait_for_function("window.scrollY === 0")
    desktop.wait_for_timeout(850)
    desktop.screenshot(path=str(OUT / "desktop-revealed.png"), full_page=True)
    reveal_counts = desktop.evaluate(
        "({all:document.querySelectorAll('[data-reveal]').length, shown:document.querySelectorAll('[data-reveal].is-visible').length})"
    )
    check("all_scroll_reveals_appear", reveal_counts["all"] == reveal_counts["shown"], reveal_counts)
    desktop_context.close()

    # Mobile layout, menu interactions and scroll behavior.
    mobile_context = browser.new_context(
        viewport={"width": 390, "height": 844}, reduced_motion="no-preference"
    )
    mobile = mobile_context.new_page()
    attach_monitors(mobile)
    mobile.add_init_script(PULSE_INIT_SCRIPT)
    mobile.goto(URL, wait_until="networkidle")
    mobile.wait_for_function(
        "document.querySelector('.hero__copy')?.classList.contains('is-visible')"
    )
    mobile.wait_for_timeout(1000)
    mobile_metrics = layout_metrics(mobile)
    mobile.screenshot(path=str(OUT / "mobile-top.png"), full_page=False)
    check(
        "mobile_layout_390_no_horizontal_overflow",
        mobile_metrics["document"]["width"] == 390
        and mobile_metrics["document"]["bodyWidth"] == 390,
        mobile_metrics,
    )
    check(
        "mobile_primary_content_fits",
        mobile_metrics["heroCopy"]["left"] >= -1
        and mobile_metrics["heroCopy"]["right"] <= 391
        and mobile_metrics["title"]["right"] <= 391
        and mobile_metrics["projectEmpty"]["right"] <= 391,
        {
            "heroCopy": mobile_metrics["heroCopy"],
            "title": mobile_metrics["title"],
            "projectEmpty": mobile_metrics["projectEmpty"],
        },
    )
    mobile.mouse.click(320, 620)
    mobile.wait_for_function("window.__prismPulseSamples.length > 0")
    mobile.wait_for_timeout(220)
    mobile.screenshot(path=str(OUT / "mobile-pulse.png"), full_page=False)
    mobile.wait_for_timeout(1180)
    mobile_pulse_count = mobile.evaluate("window.__prismPulseSamples.length")
    mobile.wait_for_timeout(250)
    mobile_pulse = mobile.evaluate(
        """() => {
          const samples = window.__prismPulseSamples;
          return {
            count:samples.length,
            countAfterSettle:window.__prismPulseSamples.length,
            maxRadius:Math.max(...samples.map(sample => sample.radius)),
            firstRadius:samples[0]?.radius,
            firstAlpha:samples[0]?.alpha,
            lastAlpha:samples.at(-1)?.alpha
          };
        }"""
    )
    mobile_pulse["countBeforeSettle"] = mobile_pulse_count
    check(
        "mobile_click_pulse_stays_bounded_and_dissolves",
        mobile_pulse["count"] >= 10
        and mobile_pulse["maxRadius"] >= 15
        and mobile_pulse["maxRadius"] <= 47
        and mobile_pulse["firstRadius"] <= 10
        and mobile_pulse["lastAlpha"] <= 0.04
        and mobile_pulse["lastAlpha"] < mobile_pulse["firstAlpha"]
        and mobile_pulse["countAfterSettle"] == mobile_pulse["countBeforeSettle"],
        mobile_pulse,
    )
    check(
        "mobile_scroll_cue_fits_first_viewport",
        mobile_metrics["heroCopy"] is not None
        and mobile_metrics["scrollCue"]["top"] >= 0
        and mobile_metrics["scrollCue"]["bottom"] <= 844,
        mobile_metrics["scrollCue"],
    )
    menu_closed = mobile.evaluate(
        "({hidden:document.querySelector('#site-nav').hidden, expanded:document.querySelector('#menu-toggle').getAttribute('aria-expanded'), display:getComputedStyle(document.querySelector('#site-nav')).display})"
    )
    mobile.locator("#menu-toggle").click()
    mobile.wait_for_function(
        "document.querySelector('#menu-toggle').getAttribute('aria-expanded') === 'true' && !document.querySelector('#site-nav').hidden"
    )
    menu_open = mobile.evaluate(
        "({hidden:document.querySelector('#site-nav').hidden, expanded:document.querySelector('#menu-toggle').getAttribute('aria-expanded'), label:document.querySelector('#menu-toggle').getAttribute('aria-label'), display:getComputedStyle(document.querySelector('#site-nav')).display})"
    )
    mobile.keyboard.press("Escape")
    mobile.wait_for_function(
        "document.querySelector('#menu-toggle').getAttribute('aria-expanded') === 'false' && document.querySelector('#site-nav').hidden"
    )
    escape_state = mobile.evaluate(
        "({hidden:document.querySelector('#site-nav').hidden, expanded:document.querySelector('#menu-toggle').getAttribute('aria-expanded'), focusReturned:document.activeElement.id === 'menu-toggle'})"
    )
    mobile.locator("#menu-toggle").click()
    mobile.locator("#site-nav a[href='#idea']").click()
    mobile.wait_for_function(
        "document.querySelector('#menu-toggle').getAttribute('aria-expanded') === 'false' && document.querySelector('#site-nav').hidden"
    )
    link_state = mobile.evaluate(
        "({hidden:document.querySelector('#site-nav').hidden, expanded:document.querySelector('#menu-toggle').getAttribute('aria-expanded'), hash:location.hash})"
    )
    check(
        "mobile_menu_closed_and_aria_synced",
        menu_closed["hidden"] and menu_closed["expanded"] == "false" and menu_closed["display"] == "none",
        menu_closed,
    )
    check(
        "mobile_menu_opens",
        not menu_open["hidden"]
        and menu_open["expanded"] == "true"
        and menu_open["label"] == "Закрыть меню"
        and menu_open["display"] == "flex",
        menu_open,
    )
    check(
        "escape_closes_and_restores_focus",
        escape_state["hidden"]
        and escape_state["expanded"] == "false"
        and escape_state["focusReturned"],
        escape_state,
    )
    check(
        "nav_link_closes_menu",
        link_state["hidden"]
        and link_state["expanded"] == "false"
        and link_state["hash"] == "#idea",
        link_state,
    )
    mobile.evaluate("window.scrollTo(0, document.documentElement.scrollHeight / 2)")
    mobile.wait_for_function(
        "parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--page-progress')) > 0.4"
    )
    mobile.wait_for_timeout(100)
    mobile_scroll_metrics = layout_metrics(mobile)
    mobile.wait_for_timeout(950)
    mobile.screenshot(path=str(OUT / "mobile-scroll.png"), full_page=False)
    check(
        "mobile_scroll_no_horizontal_overflow",
        mobile_metrics["document"]["width"] == 390
        and mobile_scroll_metrics["document"]["width"] == 390,
        {"top": mobile_metrics["document"], "scrolled": mobile_scroll_metrics["document"]},
    )
    mobile.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    mobile.wait_for_function(
        "document.querySelectorAll('[data-reveal].is-visible').length === document.querySelectorAll('[data-reveal]').length"
    )
    mobile.wait_for_timeout(950)
    mobile.evaluate(
        "document.activeElement?.blur(); document.documentElement.style.scrollBehavior = 'auto'; window.scrollTo(0, 0)"
    )
    mobile.wait_for_function("window.scrollY === 0")
    mobile.screenshot(path=str(OUT / "mobile-revealed.png"), full_page=True)
    mobile_reveal_counts = mobile.evaluate(
        "({all:document.querySelectorAll('[data-reveal]').length, shown:document.querySelectorAll('[data-reveal].is-visible').length})"
    )
    check(
        "all_mobile_scroll_reveals_appear",
        mobile_reveal_counts["all"] == mobile_reveal_counts["shown"],
        mobile_reveal_counts,
    )
    mobile_context.close()

    # Narrow phones must keep the headline, replay control and scroll cue in bounds.
    narrow_context = browser.new_context(
        viewport={"width": 320, "height": 740}, reduced_motion="no-preference"
    )
    narrow = narrow_context.new_page()
    attach_monitors(narrow)
    narrow.goto(URL, wait_until="networkidle")
    narrow.wait_for_function(
        "document.querySelector('.hero__copy')?.classList.contains('is-visible')"
    )
    narrow.wait_for_timeout(700)
    narrow_metrics = layout_metrics(narrow)
    caption_metrics = narrow.evaluate(
        """() => {
          const box = (selector) => {
            const r = document.querySelector(selector).getBoundingClientRect();
            return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width};
          };
          return {label:box('.hero__caption-label'), replay:box('#scene-replay'), visual:box('.hero__visual')};
        }"""
    )
    narrow.screenshot(path=str(OUT / "mobile-320-top.png"), full_page=False)
    check(
        "narrow_mobile_no_overflow_and_cues_fit",
        narrow_metrics["document"]["width"] == 320
        and narrow_metrics["document"]["bodyWidth"] == 320
        and narrow_metrics["title"]["right"] <= 321
        and narrow_metrics["scrollCue"]["bottom"] <= 740
        and caption_metrics["label"]["right"] <= caption_metrics["replay"]["left"] + 1
        and caption_metrics["replay"]["right"] <= caption_metrics["visual"]["right"] + 1,
        {"layout": narrow_metrics, "caption": caption_metrics},
    )
    narrow_context.close()

    # Reduced motion must reveal all copy and keep the artwork static.
    reduced_context = browser.new_context(
        viewport={"width": 390, "height": 844}, reduced_motion="reduce"
    )
    reduced = reduced_context.new_page()
    attach_monitors(reduced)
    reduced.goto(URL, wait_until="networkidle")
    reduced.wait_for_function(
        "document.querySelectorAll('[data-reveal].is-visible').length === document.querySelectorAll('[data-reveal]').length"
    )
    reduced_state = reduced.evaluate(
        """() => ({
          revealOpacity: getComputedStyle(document.querySelector('[data-reveal]')).opacity,
          transform: getComputedStyle(document.querySelector('#scroll-prism')).transform,
          motionReady: document.documentElement.classList.contains('motion-ready'),
          canvasDisplay: getComputedStyle(document.querySelector('#prism-scene')).display,
          scrollBehavior: getComputedStyle(document.documentElement).scrollBehavior,
          progress: getComputedStyle(document.documentElement).getPropertyValue('--page-progress').trim()
        })"""
    )
    check(
        "reduced_motion_readable_and_static",
        all(
            float(reduced_state[key]) == expected
            for key, expected in (("revealOpacity", 1.0),)
        )
        and reduced_state["scrollBehavior"] == "auto"
        and float(reduced_state["progress"]) == 0.0
        and not reduced_state["motionReady"]
        and reduced_state["canvasDisplay"] == "none",
        reduced_state,
    )
    reduced_context.close()

    # Without JS, progressive-enhancement CSS must leave every section readable.
    nojs_context = browser.new_context(
        viewport={"width": 390, "height": 844}, java_script_enabled=True
    )
    nojs = nojs_context.new_page()
    attach_monitors(nojs)
    nojs.route(
        "**/site.js",
        lambda route: route.fulfill(
            status=200, content_type="application/javascript", body=""
        ),
    )
    nojs.goto(URL, wait_until="networkidle")
    nojs_state = nojs.evaluate(
        """() => ({
          hasJsClass: document.documentElement.classList.contains('js'),
          total: document.querySelectorAll('[data-reveal]').length,
          opacities: [...document.querySelectorAll('[data-reveal]')].map(el => getComputedStyle(el).opacity),
          documentWidth: document.documentElement.scrollWidth
        })"""
    )
    check(
        "no_js_content_remains_visible",
        not nojs_state["hasJsClass"]
        and all(float(value) >= 0.99 for value in nojs_state["opacities"])
        and nojs_state["documentWidth"] == 390,
        nojs_state,
    )
    nojs_context.close()

    # The page must not load any remote fonts, images, or other resources.
    check("no_external_requests", not report["external_requests"], report["external_requests"])
    check("no_page_errors", not report["page_errors"], report["page_errors"])
    check("no_console_errors", not report["console_errors"], report["console_errors"])

    browser.close()

report["verdict"] = "PASS" if not failures else "FAIL"
report["failed_checks"] = failures
(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
if failures:
    raise SystemExit(1)
