"""Englische Oberfläche: nichts bleibt deutsch stehen."""
from __future__ import annotations

import re

import pytest

GERMAN = re.compile(r"[äöüÄÖÜß]|\b(und|oder|nicht|wird|Gerät|Netz|Strom|Leistung|Laden|Speichern|Uhr|kein|keine|heute|Bezug)\b")
# Namen, die der Nutzer vergibt, und die Sprachwahl selbst
NAMES = re.compile(r"\(Simulation\)|Deutsch|Heizstab|Wärmepumpe|Klima|Wohnzimmer")


@pytest.mark.parametrize("path", ["/", "/auto", "/warmwasser", "/batterie", "/tarif", "/statistik", "/diagnose",
                                  "/einstellungen?tab=battery", "/einstellungen?tab=regulation", "/einstellungen?tab=appearance"])
def test_no_german_left(phone, path):
    ph = phone(scenario="sun")
    ph.ctx.add_init_script("localStorage.setItem('mp_lang', 'en')")
    page = ph.open(path)
    page.wait_for_timeout(500)
    assert page.evaluate("document.documentElement.lang") == "en"
    left = [line for line in page.locator("body").inner_text().split("\n") if GERMAN.search(line) and not NAMES.search(line)]
    assert not left, left


def test_change_server_only_in_android_app(phone):
    """„Server ändern“ gibt es nur in der Android-App und ruft deren Brücke."""
    ph = phone(scenario="sun")
    ph.ctx.add_init_script("if (sessionStorage.app) window.MinePowerApp = { postMessage: (m) => { window.sent = m; } }")
    page = ph.open("/")
    button = page.locator(".more-sheet .btn.wide")
    page.get_by_role("button", name="Mehr").click()
    page.wait_for_timeout(500)
    assert button.count() == 0
    page.evaluate("sessionStorage.app = 1")
    page.reload()
    page.get_by_role("button", name="Mehr").click()
    page.wait_for_timeout(500)
    button.click()
    assert page.evaluate("window.sent") == '{"type":"server"}'
