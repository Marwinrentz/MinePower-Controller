"""Schnelle Einzel-Screenshots für die Entwicklung.

    python e2e/quick.py <ausgabe.png> <route> [profil] [szenario] [theme] [voll]

Profil wie in shots.PHONES oder "desktop". Erwartet den Vite-Dev-Server
(MINEPOWER_UI, Standard :5173). Alles ist gemockt.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
from mock import Mock  # noqa: E402
from shots import UI, launch, phone_context  # noqa: E402


def main():
    out, route = sys.argv[1], sys.argv[2]
    profile = sys.argv[3] if len(sys.argv) > 3 else "iphone15"
    scenario = sys.argv[4] if len(sys.argv) > 4 else "sun"
    theme = sys.argv[5] if len(sys.argv) > 5 else "light"
    full = len(sys.argv) > 6 and sys.argv[6] == "voll"
    with sync_playwright() as p:
        browser = launch(p, os.environ.get("E2E_ENGINES", "chromium").split(",")[0])
        if profile == "desktop":
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="de-DE", timezone_id="Europe/Berlin")
        else:
            ctx = phone_context(browser, profile, theme)
        page = ctx.new_page()
        Mock(page, scenario, theme=theme)
        page.goto(UI + route, wait_until="networkidle")
        page.wait_for_timeout(900)
        page.screenshot(path=out, full_page=full)
    os._exit(0)


if __name__ == "__main__":
    main()
