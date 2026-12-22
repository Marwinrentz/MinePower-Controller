"""Handy-Übersicht in ihren Zuständen: Haus, Energiefluss, Übergang, gescrollt.

    python e2e/stage_shots.py <zielordner> [szenario] [theme] [profil]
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
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    scenario = sys.argv[2] if len(sys.argv) > 2 else "all_devices"
    theme = sys.argv[3] if len(sys.argv) > 3 else "dark"
    profile = sys.argv[4] if len(sys.argv) > 4 else "iphone15"
    with sync_playwright() as p:
        browser = launch(p, os.environ.get("E2E_ENGINES", "chromium").split(",")[0])
        page = phone_context(browser, profile, theme).new_page()
        page.emulate_media(reduced_motion="no-preference")   # hier geht es um die Übergänge
        Mock(page, scenario, theme=theme)
        page.goto(UI + "/", wait_until="networkidle")
        # Update-Hinweis gehört zu den Testdaten (Version 3.0.0), nicht zur Übersicht
        page.add_style_tag(content=".main > .banner { display: none !important; }")
        page.wait_for_timeout(1200)

        def shot(name):
            page.screenshot(path=str(out / f"{name}.png"))

        shot("1-haus")
        for name, y in (("2-scroll-kurz", 80), ("2-scroll-halb", 190), ("3-scroll-weit", 330), ("4-liste", 620)):
            page.evaluate(f"window.scrollTo(0, {y})")
            page.wait_for_timeout(500)
            shot(name)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(400)
        page.evaluate("document.querySelector('.hs-tap').click()")
        page.wait_for_timeout(110)
        shot("5-wechsel")
        page.wait_for_timeout(1000)
        shot("6-fluss")
        page.evaluate("window.scrollTo(0, 190)")
        page.wait_for_timeout(500)
        shot("7-fluss-scroll")
    os._exit(0)


if __name__ == "__main__":
    main()
