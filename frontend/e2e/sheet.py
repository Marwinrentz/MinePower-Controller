"""Handy-Screenshot mit geöffnetem Blatt „Mehr“.

    python e2e/sheet.py <ausgabe.png> [profil] [szenario] [theme]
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
    out = sys.argv[1]
    profile = sys.argv[2] if len(sys.argv) > 2 else "iphone15"
    scenario = sys.argv[3] if len(sys.argv) > 3 else "sun"
    theme = sys.argv[4] if len(sys.argv) > 4 else "light"
    with sync_playwright() as p:
        browser = launch(p, os.environ.get("E2E_ENGINES", "chromium").split(",")[0])
        ctx = phone_context(browser, profile, theme)
        page = ctx.new_page()
        Mock(page, scenario, theme=theme)
        page.goto(UI + "/", wait_until="networkidle")
        page.wait_for_timeout(600)
        page.locator(".tab-more").click()
        page.wait_for_selector(".msheet .action-bar")
        page.wait_for_timeout(700)
        page.screenshot(path=out)
    os._exit(0)


if __name__ == "__main__":
    main()
