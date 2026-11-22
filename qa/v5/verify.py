from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "versions" / "v5"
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


def normalized_paths(paths) -> tuple[str, ...]:
    return tuple(sorted(" ".join(path.replace(",", " ").split()) for path in paths if path))


def normalized_view_box(value: str | None) -> str:
    return " ".join((value or "").replace(",", " ").split())


def mark_signature(mark: dict | None) -> tuple[str, tuple[str, ...]] | None:
    if not mark:
        return None
    return normalized_view_box(mark.get("viewBox")), normalized_paths(mark.get("paths", []))


def geometry_signature(mark: dict | None) -> tuple[str, tuple[str, ...]] | None:
    if not mark:
        return None
    shapes = tuple(
        sorted(json.dumps(shape, sort_keys=True, separators=(",", ":")) for shape in mark.get("shapes", []))
    )
    return normalized_view_box(mark.get("viewBox")), shapes


def local_svg_signature(path: Path) -> tuple[str, tuple[str, ...]] | None:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None
    if root.tag.rsplit("}", 1)[-1].lower() != "svg":
        return None
    paths = [
        element.attrib.get("d", "")
        for element in root.iter()
        if element.tag.rsplit("}", 1)[-1].lower() == "path"
    ]
    return normalized_view_box(root.attrib.get("viewBox")), normalized_paths(paths)


def local_site_svg(href: str) -> Path | None:
    parsed = urlparse(href)
    if parsed.scheme != "file" or parsed.netloc not in ("", "localhost"):
        return None
    candidate = Path(unquote(parsed.path)).resolve()
    try:
        candidate.relative_to(SITE.resolve())
    except ValueError:
        return None
    return candidate if candidate.suffix.lower() == ".svg" and candidate.is_file() else None


def brand_marks(page) -> dict:
    return page.evaluate(
        """() => {
          const mark = (selector) => {
            const svg = document.querySelector(selector);
            if (!svg) return null;
            return {
              viewBox: svg.getAttribute('viewBox'),
              paths: [...svg.querySelectorAll('path')].map(path => path.getAttribute('d') || ''),
              shapes: [...svg.querySelectorAll('path, circle, ellipse, line, polyline, polygon, rect')].map(shape => {
                const attributes = ['d','cx','cy','r','rx','ry','x','y','width','height','points','x1','x2','y1','y2','transform'];
                const geometry = {};
                attributes.forEach(name => {
                  if (shape.hasAttribute(name)) geometry[name] = shape.getAttribute(name);
                });
                return {tag:shape.localName, geometry};
              })
            };
          };
          return {
            header: mark('.site-header .brand__mark'),
            footer: mark('.site-footer .brand__mark'),
            empty: mark('.projects__empty-symbol svg'),
            favicons: [...document.querySelectorAll('link[rel]')]
              .filter(link => link.relList.contains('icon'))
              .map(link => ({href:link.href, type:link.type || ''}))
          };
        }"""
    )


def header_state(page) -> dict:
    return page.evaluate(
        """() => {
          const header = document.querySelector('#site-header');
          if (!header) return null;
          const rect = header.getBoundingClientRect();
          const style = getComputedStyle(header);
          return {
            top:rect.top,
            position:style.position,
            backgroundColor:style.backgroundColor,
            backdropFilter:style.backdropFilter || style.webkitBackdropFilter,
            boxShadow:style.boxShadow,
            borderBottomColor:style.borderBottomColor,
            borderBottomWidth:style.borderBottomWidth,
            minHeight:style.minHeight,
            paddingTop:style.paddingTop,
            paddingBottom:style.paddingBottom,
            color:style.color
          };
        }"""
    )


def back_to_top_state(page) -> dict:
    return page.evaluate(
        """() => {
          const button = document.querySelector('#back-to-top');
          if (!button) return {exists:false, visible:false, name:'', hasSvgArrow:false};
          const style = getComputedStyle(button);
          const rect = button.getBoundingClientRect();
          const opacity = Number.parseFloat(style.opacity || '1');
          const visible = !button.hidden && style.display !== 'none'
            && style.visibility !== 'hidden' && opacity > 0.01
            && rect.width > 0 && rect.height > 0
            && rect.bottom > 0 && rect.top < innerHeight;
          const labelledBy = (button.getAttribute('aria-labelledby') || '')
            .split(/\\s+/).filter(Boolean)
            .map(id => document.getElementById(id)?.textContent || '').join(' ').trim();
          const name = (button.getAttribute('aria-label') || labelledBy
            || button.innerText || button.textContent || '').trim();
          const svg = button.querySelector('svg');
          return {
            exists:true,
            visible,
            name,
            ariaHidden:button.getAttribute('aria-hidden') === 'true',
            hasSvgArrow:Boolean(svg && svg.querySelector('path, polyline, polygon, line')),
            tagName:button.tagName.toLowerCase(),
            top:rect.top,
            bottom:rect.bottom,
            scrollY,
            maxScroll:Math.max(0, document.documentElement.scrollHeight - innerHeight),
            atBottom:scrollY >= Math.max(0, document.documentElement.scrollHeight - innerHeight) - 2
          };
        }"""
    )


def removed_hero_controls_state(page) -> dict:
    return page.evaluate(
        """() => ({
          scrollCueCount:document.querySelectorAll('.hero__scroll').length,
          scrollCueTextPresent:(document.body.textContent || '').includes('Сцена меняется при прокрутке'),
          replayIdCount:document.querySelectorAll('#scene-replay').length,
          replayButtonCount:[...document.querySelectorAll('button')].filter(button => {
            const label = [button.getAttribute('aria-label') || '', button.textContent || ''].join(' ').trim();
            return /\\bПовторить\\b/i.test(label);
          }).length
        })"""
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
    desktop_brand_marks = brand_marks(desktop)
    header_mark = mark_signature(desktop_brand_marks["header"])
    header_geometry = geometry_signature(desktop_brand_marks["header"])
    footer_geometry = geometry_signature(desktop_brand_marks["footer"])
    empty_geometry = geometry_signature(desktop_brand_marks["empty"])
    check(
        "header_footer_brand_marks_match",
        header_geometry is not None
        and bool(header_geometry[0])
        and bool(header_geometry[1])
        and header_geometry == footer_geometry,
        {"header": header_geometry, "footer": footer_geometry},
    )
    check(
        "project_empty_symbol_matches_brand_mark",
        header_geometry is not None
        and bool(header_geometry[0])
        and bool(header_geometry[1])
        and header_geometry == empty_geometry,
        {"brand": header_geometry, "empty": empty_geometry},
    )

    favicon_candidates = []
    for favicon in desktop_brand_marks["favicons"]:
        favicon_path = local_site_svg(favicon["href"])
        favicon_mark = local_svg_signature(favicon_path) if favicon_path else None
        favicon_candidates.append(
            {
                **favicon,
                "local_path": str(favicon_path) if favicon_path else None,
                "is_local_svg": favicon_path is not None,
                "matches_header_mark": header_mark is not None
                and bool(header_mark[0])
                and bool(header_mark[1])
                and favicon_mark == header_mark,
            }
        )
    report["favicon_candidates"] = favicon_candidates
    check(
        "favicon_linked",
        bool(desktop_brand_marks["favicons"]),
        desktop_brand_marks["favicons"],
    )
    check(
        "favicon_is_local_svg",
        any(candidate["is_local_svg"] for candidate in favicon_candidates),
        favicon_candidates,
    )
    check(
        "favicon_mark_matches_header",
        any(candidate["matches_header_mark"] for candidate in favicon_candidates),
        favicon_candidates,
    )

    removed_controls = removed_hero_controls_state(desktop)
    check(
        "hero_scroll_cue_removed",
        removed_controls["scrollCueCount"] == 0
        and not removed_controls["scrollCueTextPresent"],
        removed_controls,
    )
    check(
        "hero_replay_button_removed",
        removed_controls["replayIdCount"] == 0
        and removed_controls["replayButtonCount"] == 0,
        removed_controls,
    )
    header_at_top = header_state(desktop)
    check(
        "header_starts_at_top",
        header_at_top is not None and abs(header_at_top["top"]) <= 1,
        header_at_top,
    )
    back_to_top_at_top = back_to_top_state(desktop)
    check(
        "back_to_top_hidden_at_top",
        not back_to_top_at_top["visible"],
        back_to_top_at_top,
    )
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
    header_after_scroll = header_state(desktop)
    header_style_fields = (
        "backgroundColor",
        "backdropFilter",
        "boxShadow",
        "borderBottomColor",
        "borderBottomWidth",
        "minHeight",
        "paddingTop",
        "paddingBottom",
        "color",
    )
    header_style_changes = {
        field: {"at_top": header_at_top.get(field), "scrolled": header_after_scroll.get(field)}
        for field in header_style_fields
        if header_at_top and header_after_scroll and header_at_top.get(field) != header_after_scroll.get(field)
    }
    check(
        "header_stays_pinned_and_changes_style_after_scroll",
        header_after_scroll is not None
        and header_after_scroll["position"] in ("sticky", "fixed")
        and abs(header_after_scroll["top"]) <= 1
        and bool(header_style_changes),
        {"at_top": header_at_top, "scrolled": header_after_scroll, "style_changes": header_style_changes},
    )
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

    desktop.evaluate(
        "document.documentElement.style.scrollBehavior = 'auto'; window.scrollTo(0, document.documentElement.scrollHeight)"
    )
    desktop.wait_for_function(
        "window.scrollY >= Math.max(0, document.documentElement.scrollHeight - innerHeight) - 2"
    )
    desktop.wait_for_timeout(400)
    back_to_top_at_bottom = back_to_top_state(desktop)
    check(
        "back_to_top_appears_at_bottom",
        back_to_top_at_bottom["exists"]
        and back_to_top_at_bottom["tagName"] == "button"
        and back_to_top_at_bottom["atBottom"]
        and back_to_top_at_bottom["visible"],
        back_to_top_at_bottom,
    )
    check(
        "back_to_top_has_accessible_name_and_svg_arrow",
        bool(back_to_top_at_bottom["name"])
        and not back_to_top_at_bottom.get("ariaHidden", False)
        and back_to_top_at_bottom["hasSvgArrow"],
        back_to_top_at_bottom,
    )

    desktop.evaluate("window.scrollTo(0, 0)")
    desktop.wait_for_function("window.scrollY === 0")
    desktop.wait_for_timeout(400)
    back_to_top_after_up_scroll = back_to_top_state(desktop)
    check(
        "back_to_top_hides_when_returning_up",
        not back_to_top_after_up_scroll["visible"],
        back_to_top_after_up_scroll,
    )

    desktop.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    desktop.wait_for_function(
        "window.scrollY >= Math.max(0, document.documentElement.scrollHeight - innerHeight) - 2"
    )
    desktop.wait_for_timeout(400)
    back_to_top_before_click = back_to_top_state(desktop)
    if back_to_top_before_click["visible"]:
        try:
            desktop.locator("#back-to-top").click(timeout=2500)
            desktop.wait_for_function("window.scrollY <= 1", timeout=8000)
            desktop.wait_for_timeout(400)
            back_to_top_after_click = back_to_top_state(desktop)
            check(
                "back_to_top_click_scrolls_to_top",
                back_to_top_after_click["scrollY"] <= 1
                and not back_to_top_after_click["visible"],
                {"before_click": back_to_top_before_click, "after_click": back_to_top_after_click},
            )
        except Exception as error:
            check(
                "back_to_top_click_scrolls_to_top",
                False,
                {"before_click": back_to_top_before_click, "error": str(error)},
            )
    else:
        check(
            "back_to_top_click_scrolls_to_top",
            False,
            {"before_click": back_to_top_before_click, "skipped": "button not visible at bottom"},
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
    mobile_back_to_top_at_top = back_to_top_state(mobile)
    check(
        "mobile_back_to_top_hidden_at_top_390",
        not mobile_back_to_top_at_top["visible"],
        mobile_back_to_top_at_top,
    )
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
    mobile.evaluate(
        "document.documentElement.style.scrollBehavior = 'auto'; window.scrollTo(0, document.documentElement.scrollHeight)"
    )
    mobile.wait_for_function(
        "window.scrollY >= Math.max(0, document.documentElement.scrollHeight - innerHeight) - 2"
    )
    mobile.wait_for_function(
        "document.querySelectorAll('[data-reveal].is-visible').length === document.querySelectorAll('[data-reveal]').length"
    )
    mobile.wait_for_timeout(950)
    mobile_back_to_top_at_bottom = back_to_top_state(mobile)
    check(
        "mobile_back_to_top_appears_at_bottom_390",
        mobile_back_to_top_at_bottom["exists"]
        and mobile_back_to_top_at_bottom["atBottom"]
        and mobile_back_to_top_at_bottom["visible"],
        mobile_back_to_top_at_bottom,
    )
    check(
        "mobile_back_to_top_accessible_name_and_svg_arrow_390",
        bool(mobile_back_to_top_at_bottom["name"])
        and not mobile_back_to_top_at_bottom.get("ariaHidden", False)
        and mobile_back_to_top_at_bottom["hasSvgArrow"],
        mobile_back_to_top_at_bottom,
    )
    mobile.evaluate(
        "document.activeElement?.blur(); document.documentElement.style.scrollBehavior = 'auto'; window.scrollTo(0, 0)"
    )
    mobile.wait_for_function("window.scrollY === 0")
    mobile.wait_for_timeout(400)
    mobile_back_to_top_after_up_scroll = back_to_top_state(mobile)
    check(
        "mobile_back_to_top_hides_after_returning_up_390",
        not mobile_back_to_top_after_up_scroll["visible"],
        mobile_back_to_top_after_up_scroll,
    )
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

    # Narrow phones must keep the headline and remaining hero caption in bounds.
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
    narrow_back_to_top_at_top = back_to_top_state(narrow)
    caption_metrics = narrow.evaluate(
        """() => {
          const box = (selector) => {
            const r = document.querySelector(selector).getBoundingClientRect();
            return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width};
          };
          return {label:box('.hero__caption-label'), visual:box('.hero__visual')};
        }"""
    )
    narrow.screenshot(path=str(OUT / "mobile-320-top.png"), full_page=False)
    check(
        "narrow_mobile_back_to_top_hidden_at_top_320",
        not narrow_back_to_top_at_top["visible"],
        narrow_back_to_top_at_top,
    )
    check(
        "narrow_mobile_no_overflow_and_caption_fits",
        narrow_metrics["document"]["width"] == 320
        and narrow_metrics["document"]["bodyWidth"] == 320
        and narrow_metrics["title"]["right"] <= 321
        and caption_metrics["label"]["left"] >= caption_metrics["visual"]["left"] - 1
        and caption_metrics["label"]["right"] <= caption_metrics["visual"]["right"] + 1,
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
