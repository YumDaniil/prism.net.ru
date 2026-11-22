from __future__ import annotations

import json
import statistics
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "versions" / "v4"
OUT = Path(__file__).resolve().parent
URL = (SITE / "index.html").as_uri()

INIT_SCRIPT = r"""
(() => {
  const nativeRaf = window.requestAnimationFrame.bind(window);
  window.__profileEnabled = false;
  window.__frameIntervals = [];
  window.__animationWork = [];
  let previousTimestamp = null;
  const sampleFrames = (timestamp) => {
    if (!window.__profileEnabled) return;
    if (previousTimestamp !== null) window.__frameIntervals.push(timestamp - previousTimestamp);
    previousTimestamp = timestamp;
    nativeRaf(sampleFrames);
  };
  window.__startFrameProfile = () => {
    previousTimestamp = null;
    window.__frameIntervals = [];
    window.__animationWork = [];
    window.__profileEnabled = true;
    nativeRaf(sampleFrames);
  };
  window.__stopFrameProfile = () => { window.__profileEnabled = false; };
  window.requestAnimationFrame = (callback) => {
    if (!callback || !['animate', 'animatePrism'].includes(callback.name)) return nativeRaf(callback);
    return nativeRaf((timestamp) => {
      const start = performance.now();
      callback(timestamp);
      if (window.__profileEnabled) window.__animationWork.push(performance.now() - start);
    });
  };
})();
"""


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int((len(ordered) - 1) * fraction))], 3)


results = []
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)
    for width, height, label in [(1440, 900, "desktop"), (390, 844, "mobile")]:
        context = browser.new_context(
            viewport={"width": width, "height": height}, reduced_motion="no-preference"
        )
        page = context.new_page()
        page.add_init_script(INIT_SCRIPT)
        page.goto(URL, wait_until="networkidle")
        page.wait_for_function("document.documentElement.classList.contains('motion-ready')")
        page.wait_for_timeout(500)
        page.evaluate("window.__startFrameProfile()")
        page.mouse.move(width * 0.7, height * 0.55)
        for _ in range(10):
            page.mouse.wheel(0, 650)
            page.wait_for_timeout(55)
        page.wait_for_timeout(700)
        samples = page.evaluate(
            """() => ({frames:window.__frameIntervals, work:window.__animationWork})"""
        )
        page.evaluate("window.__stopFrameProfile()")
        intervals = [float(value) for value in samples["frames"]]
        work = [float(value) for value in samples["work"]]
        result = {
            "viewport": label,
            "frame_count": len(intervals),
            "animation_callback_count": len(work),
            "frame_interval_ms": {
                "median": percentile(intervals, 0.5),
                "p95": percentile(intervals, 0.95),
                "max": round(max(intervals), 3) if intervals else None,
                "over_24ms": sum(value > 24 for value in intervals),
                "over_33ms": sum(value > 33 for value in intervals),
                "over_50ms": sum(value > 50 for value in intervals),
            },
            "animation_callback_ms": {
                "median": percentile(work, 0.5),
                "p95": percentile(work, 0.95),
                "max": round(max(work), 3) if work else None,
            },
        }
        results.append(result)
        context.close()
    browser.close()

report = {"site": str(SITE), "results": results}
(OUT / "performance-optimized.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
print(json.dumps(report, ensure_ascii=False, indent=2))
