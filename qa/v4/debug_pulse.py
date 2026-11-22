from pathlib import Path
import json
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
URL = (ROOT / "versions/v4/index.html").as_uri()
INIT = r"""
(() => {
  const arc = CanvasRenderingContext2D.prototype.arc;
  const stroke = CanvasRenderingContext2D.prototype.stroke;
  window.__debugCanvas = [];
  window.__debugPointers = [];
  CanvasRenderingContext2D.prototype.arc = function(...a) {
    if (this.canvas?.id === 'prism-scene') this.__lastArc = a[2];
    return arc.apply(this,a);
  };
  CanvasRenderingContext2D.prototype.stroke = function(...a) {
    if (this.canvas?.id === 'prism-scene' && window.__debugCanvas.length < 5000)
      window.__debugCanvas.push({color:String(this.strokeStyle),width:this.lineWidth,blur:this.shadowBlur,radius:this.__lastArc,alpha:this.globalAlpha});
    return stroke.apply(this,a);
  };
  addEventListener('pointerdown', e => window.__debugPointers.push({x:e.clientX,y:e.clientY,target:e.target?.tagName}));
})();
"""
with sync_playwright() as p:
    b=p.chromium.launch(headless=True)
    page=b.new_page(viewport={"width":1440,"height":900})
    page.add_init_script(INIT)
    page.goto(URL,wait_until='networkidle')
    page.wait_for_function("document.documentElement.classList.contains('motion-ready')")
    page.wait_for_timeout(350)
    page.mouse.click(210,210)
    page.wait_for_timeout(300)
    data=page.evaluate("({pointers:window.__debugPointers, strokes:window.__debugCanvas.slice(-35)})")
    print(json.dumps(data,indent=2))
    b.close()
