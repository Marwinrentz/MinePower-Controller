"""Tarif-Seite: Kopf mit Strommast und Preis, darunter bleibt das Preisdiagramm."""
from __future__ import annotations


def test_price_chart_stays_below_hero(phone):
    ph = phone(scenario="tibber")
    page = ph.open("/tarif")
    page.locator(".price-scene").wait_for(state="visible")
    chart = page.locator(".page canvas, .page .echarts, .page [_echarts_instance_]").first
    chart.wait_for(state="visible", timeout=8000)
    hero = page.locator(".price-scene").bounding_box()
    box = chart.bounding_box()
    assert box["height"] > 80
    assert box["y"] > hero["y"] + hero["height"] - 1


def test_no_chart_without_prices(phone):
    ph = phone()
    page = ph.open("/tarif")
    page.locator(".price-scene").wait_for(state="visible")
    page.wait_for_timeout(500)
    assert page.locator(".page canvas").count() == 0
