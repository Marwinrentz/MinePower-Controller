"""Scrollen und Blättern unter Last: Wie gleichmäßig kommen die Bilder, während neue Messwerte eintreffen?

    python e2e/perf_scroll.py <port> [<port> ...]

Fährt je Seite viermal mit echter Touch-Geste auf und ab (CPU gebremst) und
schickt dabei jede Sekunde einen Snapshot mit geänderten Werten. Gemessen:
längster Abstand zwischen zwei Bildern, Zahl der Aussetzer (> 34 ms) und
Rechenzeit des Hauptthreads.
"""
import copy
import os
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from playwright.sync_api import sync_playwright
from mock import Mock
from shots import launch, phone_context

PAGES = os.environ.get("PAGES", "/,/warmwasser,/auto,/batterie,/einstellungen?tab=battery").split(",")
RATE = int(os.environ.get("RATE", "6"))
REC = """() => { const f = window.__f = []; let l = performance.now(); window.__on = true;
  const k = () => { const n = performance.now(); f.push(n - l); l = n; if (window.__on) requestAnimationFrame(k); };
  requestAnimationFrame(k); }"""


def vary(snap, i):
    s = copy.deepcopy(snap)
    s["pv_power"] += 37 * i
    s["house_power"] += 11 * i
    for d in s["devices"]:
        if d.get("data", {}).get("power"):
            d["data"]["power"] += 9 * i
    return s


def swipe(page, s, up):
    """Ein Wisch mit echten Berührungen. `Input.synthesizeScrollGesture` taugt
    nicht: Als Touch bewegt es die Seite hier gar nicht."""
    y, step = (660, -26) if up else (240, 26)
    s.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": 190, "y": y}]})
    for k in range(1, 17):
        s.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": 190, "y": y + k * step}]})
        page.wait_for_timeout(12)
    s.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    page.wait_for_timeout(350)                       # auslaufen lassen


with sync_playwright() as p:
    b = launch(p, "chromium")
    out = {}
    for run in range(int(os.environ.get("N", "3"))):
        for port in (sys.argv[1:] if run % 2 else sys.argv[:0:-1]):
            for path in PAGES:
                c = phone_context(b, "iphone15", "light")
                page = c.new_page()
                page.emulate_media(reduced_motion="no-preference")
                mock = Mock(page, "all_devices", theme="light", freeze_time=False)
                page.goto(f"http://localhost:{port}{path}", wait_until="networkidle")
                page.wait_for_timeout(1500)
                s = c.new_cdp_session(page)
                s.send("Performance.enable")
                s.send("Emulation.setCPUThrottlingRate", {"rate": RATE})
                m = lambda: {x["name"]: x["value"] for x in s.send("Performance.getMetrics")["metrics"]}
                base, a = copy.deepcopy(mock.snapshot), m()
                page.evaluate(REC)
                page.evaluate("() => { window.__s = 0; addEventListener('scroll', () => window.__s++, { passive: true }); }")
                for i in range(1, 9):
                    mock.push(vary(base, i))
                    swipe(page, s, up=i % 4 in (1, 2))
                f = page.evaluate("() => { window.__on = false; return window.__f; }")
                z = m()
                assert page.evaluate("window.__s") > 20 or "einstellungen" in path, f"{path}: Seite hat nicht gescrollt"
                out.setdefault((path, port), []).append((
                    max(f), sum(x > 34 for x in f), sum(x - 16.7 for x in f if x > 34),
                    (z["TaskDuration"] - a["TaskDuration"]) * 1000 / (z["Timestamp"] - a["Timestamp"])))
                c.close()
    print("Seite, Stand: längster Aussetzer ms | Aussetzer | verlorene ms | Rechenzeit ms je s")
    for k, v in sorted(out.items()):
        print(k, [round(st.median(x)) for x in zip(*v)], flush=True)
print("load", os.getloadavg(), flush=True)
os._exit(0)
