"""Tab-Leiste als Glas-Pille (seit 3.6): Antippen und Wischen wechseln die
Seite, die Markierung folgt, „Mehr" öffnet das Blatt."""
from __future__ import annotations


def _pill_box(page):
    return page.locator(".tabbar-pill").bounding_box()


def test_tap_switches_page(phone):
    ph = phone()
    page = ph.open("/")
    ph.tap(page.locator(".tabbar .tab", has_text="Batterie"))
    page.wait_for_timeout(400)
    assert page.url.rstrip("/").endswith("/batterie")
    assert page.locator(".tabbar .tab.active").inner_text().strip().startswith("Batterie")


def test_swipe_across_pill_navigates(phone):
    ph = phone()
    page = ph.open("/")
    b = _pill_box(page)
    y = b["y"] + b["height"] / 2
    # Von "Übersicht" (erstes Viertel) bis zum dritten Ziel wischen
    ph.swipe(b["x"] + b["width"] * 0.12, y, b["x"] + b["width"] * 0.62, y)
    page.wait_for_timeout(500)
    assert page.url.rstrip("/").endswith("/warmwasser"), page.url


def test_more_opens_sheet(phone):
    ph = phone()
    page = ph.open("/")
    ph.tap(page.locator(".tab-more"))
    page.wait_for_timeout(400)
    assert page.locator(".more-sheet").count() > 0
