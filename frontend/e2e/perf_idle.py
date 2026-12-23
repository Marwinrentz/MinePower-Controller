"""Dauerlast der Übersicht ohne Bedienung: Rechenzeit je Sekunde und gemalte Bilder.

    python e2e/perf_idle.py <port> [<port> ...]
"""
import os
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from playwright.sync_api import sync_playwright
from mock import Mock
from shots import launch, phone_context

KEYS = ("TaskDuration", "ScriptDuration", "LayoutDuration", "RecalcStyleDuration")
with sync_playwright() as p:
    b = launch(p, "chromium")
    out = {}
    for i in range(int(os.environ.get("N", "4"))):
        for port in sys.argv[1:]:
            for view in ("haus", "fluss"):
                c = phone_context(b, "iphone15", "light")
                page = c.new_page()
                page.emulate_media(reduced_motion="no-preference")
                Mock(page, "all_devices", theme="light")
                page.goto(f"http://localhost:{port}/", wait_until="networkidle")
                if view == "fluss":
                    page.click(".hs-tap")
                page.wait_for_timeout(2500)
                s = c.new_cdp_session(page)
                s.send("Performance.enable")
                s.send("Emulation.setCPUThrottlingRate", {"rate": 4})
                m = lambda: {x["name"]: x["value"] for x in s.send("Performance.getMetrics")["metrics"]}
                a = m()
                page.wait_for_timeout(4000)
                z = m()
                out.setdefault((view, port), []).append([(z[k] - a[k]) * 1000 / (z["Timestamp"] - a["Timestamp"]) for k in KEYS])
                c.close()
    for k, v in sorted(out.items()):
        print(k, "ms je s:", dict(zip(KEYS, [round(st.median(x)) for x in zip(*v)])), flush=True)
print("load", os.getloadavg(), flush=True)
os._exit(0)
