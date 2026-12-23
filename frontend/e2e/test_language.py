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
