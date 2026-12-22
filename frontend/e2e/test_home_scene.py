"""Handy-Übersicht (Hausszene + Geräteliste), Wand-Ansicht und Boost bei Steuerung „Aus“."""
from __future__ import annotations


def test_scene_shows_only_present_devices(phone):
    page = phone(scenario="all_devices").open("/")
    page.locator(".hs-svg").wait_for(state="visible")
    assert page.locator(".hs-part.in").count() == 5
    away = phone(scenario="car_away").open("/")
    away.locator(".hs-svg").wait_for(state="visible")
    # Auto unterwegs, keine Wärmepumpe/Klima: nur Speicher und Warmwasser
    assert away.locator(".hs-part.in").count() == 2


def test_device_list_has_every_device_and_no_overflow(phone):
    page = phone(profile="android360", scenario="all_devices").open("/")
    page.locator(".hd").first.wait_for(state="visible")
    assert page.locator(".hd").count() == 5
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    # Statustexte und Knöpfe laufen nicht aus ihrer Karte
    assert page.evaluate("""[...document.querySelectorAll('.hd .btn, .hd .segment, .hd-head, .hd-figures')]
      .every(e => e.scrollWidth <= e.clientWidth + 1)""")


def test_wall_fits_one_screen_with_five_devices(phone):
    ph = phone(scenario="all_devices")
    ph.page.set_viewport_size({"width": 1280, "height": 800})
    page = ph.open("/wall")
    page.locator(".wall-row").first.wait_for(state="visible")
    page.wait_for_timeout(400)
    last = page.locator(".wall-row").last.bounding_box()
    foot = page.locator(".wall-foot").bounding_box()
    assert last["y"] + last["height"] <= foot["y"] + 1
    assert foot["y"] + foot["height"] <= 800


def test_boost_can_be_started_while_control_is_off(phone):
    ph = phone(scenario="water_off")
    page = ph.open("/")
    btn = page.locator(".quick-water .btn").first
    btn.wait_for(state="visible")
    assert btn.is_enabled()
    page.goto(page.url.rstrip("/") + "/warmwasser", wait_until="networkidle")
    assert page.locator(".btn", has_text="Boost starten").first.is_enabled()
