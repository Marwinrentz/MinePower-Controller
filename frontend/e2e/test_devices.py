"""Geräteart: Handy, Tablet und Desktop bekommen den passenden Rahmen und
dieselben Knöpfe. Dazu Push-Mitteilungen für das eigene Gerät."""
from __future__ import annotations

import pytest

from mock import Mock

IPAD = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"


@pytest.fixture
def device(browser):
    contexts = []

    def make(width, height, *, touch, ua=None, scenario="all_devices", base="", **kw):
        import os
        ctx = browser.new_context(viewport={"width": width, "height": height}, has_touch=touch, is_mobile=touch and not ua,
                                  locale="de-DE", timezone_id="Europe/Berlin", reduced_motion="reduce",
                                  **({"user_agent": ua} if ua else {}), **kw)
        if ua == IPAD:
            ctx.add_init_script("Object.defineProperty(navigator, 'maxTouchPoints', { get: () => 5 })")
        contexts.append(ctx)
        page = ctx.new_page()
        mock = Mock(page, scenario)
        ui = os.environ.get("MINEPOWER_UI", "http://localhost:5173")

        def go(path="/"):
            page.goto(ui + path, wait_until="networkidle")
            return page
        return go, mock, ctx

    yield make
    for c in contexts:
        c.close()


@pytest.mark.parametrize("w,h,touch,ua,layout", [
    (393, 852, True, None, "phone"), (852, 393, True, None, "phone"),
    (820, 1180, True, None, "tablet"), (1180, 820, True, None, "tablet"),
    (1366, 1024, True, IPAD, "tablet"),            # iPad Pro quer gibt sich als Mac aus
    (1440, 900, False, None, "desktop"),
])
def test_layout_follows_the_device(device, w, h, touch, ua, layout):
    page = device(w, h, touch=touch, ua=ua)[0]()
    assert page.evaluate("document.documentElement.dataset.layout") == layout
    assert page.locator(".sidebar").is_visible() == (layout == "desktop" or (w > h and h < 540))
    if layout == "tablet":
        assert page.locator(".tabbar .tab", has_text="Tarif").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_tablet_switches_when_the_window_changes(device):
    go, _, _ = device(1440, 900, touch=False)
    page = go()
    page.set_viewport_size({"width": 800, "height": 1000})
    page.locator(".tabbar").wait_for(state="visible")
    assert page.evaluate("document.documentElement.dataset.layout") == "tablet"
    page.set_viewport_size({"width": 1440, "height": 900})
    page.locator(".sidebar").wait_for(state="visible")


@pytest.mark.parametrize("path", ["/", "/auto", "/warmwasser", "/batterie", "/tarif", "/statistik", "/diagnose",
                                  "/einstellungen?tab=devices", "/einstellungen?tab=appearance"])
def test_buttons_share_one_height(device, path):
    """Alle normalen Knöpfe sind gleich hoch, auf Handy und Desktop."""
    for w, h, touch in ((393, 852, True), (1440, 900, False)):
        page = device(w, h, touch=touch)[0](path)
        heights = page.evaluate("""() => [...document.querySelectorAll('#root .btn')].filter((b) => b.offsetParent && !b.closest('.sidebar'))
            .map((b) => [Math.round(b.getBoundingClientRect().height), b.innerText.trim() || b.title])""")
        assert all(x == 48 for x, _ in heights), heights


FAKE_PUSH = """
  window.__sub = null;
  const make = () => ({ endpoint: 'https://web.push.apple.com/x', options: {}, unsubscribe: async () => { window.__sub = null; return true; },
    toJSON: () => ({ endpoint: 'https://web.push.apple.com/x', keys: { p256dh: 'p', auth: 'a' } }) });
  PushManager.prototype.getSubscription = async () => window.__sub;
  PushManager.prototype.subscribe = async () => (window.__sub = make());
"""


def test_push_can_be_switched_per_topic(device):
    go, mock, ctx = device(393, 852, touch=True, permissions=["notifications"])
    ctx.add_init_script(FAKE_PUSH)
    page = go("/einstellungen?tab=appearance")
    card = page.locator(".push-card")
    assert card.locator("[role=switch]").count() == 1
    card.locator("[role=switch]").first.click()
    card.get_by_text("Strom wird günstig").wait_for(state="visible")
    assert mock.writes[-1][1] == "push/subscription"
    assert mock.writes[-1][2]["topics"] == ["price", "car", "battery", "surplus", "fault"]
    card.locator("[role=switch]").nth(3).click()              # Batterie voll
    page.wait_for_timeout(300)
    assert mock.writes[-1][2]["topics"] == ["price", "car", "surplus", "fault"]
    card.locator("[role=switch]").first.click()
    page.wait_for_timeout(300)
    assert mock.writes[-1][1] == "push/unsubscribe" and card.locator("[role=switch]").count() == 1


def test_push_explains_itself_in_the_iphone_browser(device):
    page = device(393, 852, touch=True, ua=IPHONE)[0]("/einstellungen?tab=appearance")
    assert page.get_by_text("Home-Bildschirm").is_visible()


def test_notifications_page_is_gone(device):
    page = device(1440, 900, touch=False)[0]("/einstellungen")
    assert page.get_by_text("Benachrichtigungen").count() == 0
