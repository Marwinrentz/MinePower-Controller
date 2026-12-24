"""Handy-Übersicht (Hausszene + Geräteliste), Wand-Ansicht und Boost bei Steuerung „Aus“."""
from __future__ import annotations


def test_scene_shows_only_present_devices(phone):
    page = phone(scenario="all_devices").open("/")
    page.locator(".hs-art").wait_for(state="visible")
    assert page.locator(".hs-part.in").count() == 5
    away = phone(scenario="car_away").open("/")
    away.locator(".hs-art").wait_for(state="visible")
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
    btn = page.locator(".quick-water .heat-boost", has_text="Boost starten")
    btn.wait_for(state="visible")
    assert btn.is_enabled()
    # „Aus“ ist markiert, eine Betriebsart schaltet die Steuerung wieder ein
    assert page.locator(".quick-water .segment button", has_text="Aus").get_attribute("aria-checked") == "true"
    ph.tap(page.locator(".quick-water .segment button", has_text="Nur Sonne"))
    page.wait_for_timeout(300)
    assert ph.actions()[-1][2] == {"action": "set_mode", "value": "pv_only"}
    page.goto(page.url.rstrip("/") + "/warmwasser", wait_until="networkidle")
    assert page.locator(".btn", has_text="Boost starten").first.is_enabled()


def test_every_device_has_controls(phone):
    ph = phone(scenario="all_devices")
    page = ph.open("/")
    page.locator(".hd").first.wait_for(state="visible")
    assert page.locator(".hd .segment").count() == 5
    ph.tap(page.locator(".quick-water .segment button", has_text="Aus").first)
    page.wait_for_timeout(300)
    assert ph.actions()[-1][2] == {"action": "set_mode", "value": "off"}
    ph.tap(page.locator(".quick-battery .segment button", has_text="Halten"))
    ph.tap(page.locator(".msheet .mbtn.primary"))
    page.wait_for_timeout(400)
    assert ph.actions()[-1][1].endswith("battery/manual")
    assert ph.actions()[-1][2] == {"action": "no_discharge", "minutes": 60}


def test_house_is_default_and_switches_to_flow_and_back(phone):
    ph = phone(scenario="all_devices", reduced=False)
    page = ph.open("/")
    house, flow = page.locator(".stage-pane.house"), page.locator(".stage-pane.flow")
    house.wait_for(state="visible")
    assert flow.count() == 0
    ph.tap(page.locator(".hs-tap"))
    page.wait_for_timeout(1000)
    assert flow.is_visible() and not house.is_visible()
    ph.tap(page.locator(".pflow-node.tone-house"))
    page.wait_for_timeout(1000)
    assert house.is_visible() and not flow.is_visible()
    ph.tap(page.locator(".vsw button").nth(1))
    page.wait_for_timeout(1000)
    assert flow.is_visible()


def test_house_on_top_then_switch_then_info(phone):
    """Reihenfolge Haus, Schalter, Infobox, Geräte; der Schalter springt beim Wechsel nicht."""
    for profile in ("iphone15", "android360"):
        ph = phone(profile=profile, scenario="all_devices", reduced=False)
        page = ph.open("/")
        page.locator(".hd").first.wait_for(state="visible")
        top = "s => document.querySelector(s).getBoundingClientRect().top"
        tops = [page.evaluate(top, s) for s in (".stage", ".vsw", ".hm-head", ".hd")]
        assert tops == sorted(tops)
        ph.tap(page.locator(".vsw button").nth(1))
        page.evaluate("window.scrollTo(0, 0)")   # das Antippen scrollt im Test mit
        page.wait_for_timeout(1000)
        assert abs(page.evaluate(top, ".vsw") - tops[1]) < 1
        # Energiefluss passt ganz über den Schalter
        assert page.evaluate("""Math.max(...[...document.querySelectorAll('.pflow-node')]
          .map(e => e.getBoundingClientRect().bottom)) <= document.querySelector('.vsw').getBoundingClientRect().top + 1""")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_stage_hides_behind_the_cards_and_bar_appears(phone):
    page = phone(scenario="all_devices", reduced=False).open("/")
    bar = page.locator(".hm-bar")
    assert not bar.is_visible()
    page.evaluate("window.scrollTo(0, 800)")
    page.wait_for_timeout(600)
    assert bar.is_visible()
    # Knapp außerhalb bleibt es bereit, damit es beim Zurückscrollen nicht nachhängt
    assert page.locator(".stage").is_visible()
    # Erst weit weg wird das Haus ausgeblendet und kostet nichts mehr
    page.evaluate("window.scrollTo(0, 1700)")
    page.wait_for_timeout(600)
    assert not page.locator(".stage").is_visible()
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(600)
    assert not bar.is_visible() and page.locator(".stage").is_visible()


def test_house_moves_slower_than_the_cards_without_script(phone):
    """Das Haus zieht halb so schnell wie die Karten und liegt hinter ihnen.
    Kein Skript bewegt es: Safari zeigte das als Ruckeln."""
    for profile in ("iphone15", "android360"):
        page = phone(profile=profile, scenario="all_devices", reduced=False).open("/")
        page.locator(".hd").first.wait_for(state="visible")
        page.add_style_tag(content=".update-banner { display: none !important; }")
        page.wait_for_timeout(200)
        top = "s => document.querySelector(s).getBoundingClientRect().top"
        before = [page.evaluate(top, s) for s in (".stage-box", ".hm-head", ".hd")]
        page.evaluate("window.scrollTo(0, 200)")
        page.wait_for_timeout(300)
        after = [page.evaluate(top, s) for s in (".stage-box", ".hm-head", ".hd")]
        house, *cards = [x - y for x, y in zip(before, after)]
        assert all(abs(c - 200) < 2 for c in cards) and 80 < house < 120
        assert page.locator(".stage").get_attribute("style") in (None, "")
        # Wo sich Haus und Infobox überlagern, liegt die Infobox oben
        assert page.evaluate("""() => {
          window.scrollTo(0, 330);
          const r = document.querySelector('.hm-head').getBoundingClientRect();
          return !!document.elementFromPoint(r.left + r.width / 2, r.top + 12)?.closest('.hm-head, .hm-right, .hm > *:not(.stage)');
        }""")


def test_house_and_values_return_together(phone):
    """Beim Zurückscrollen ist das Haus samt Werten sofort da, nicht erst am Anschlag."""
    page = phone(scenario="all_devices", reduced=False).open("/")
    page.locator(".hd").first.wait_for(state="visible")
    page.add_style_tag(content=".update-banner { display: none !important; }")
    page.evaluate("window.scrollTo(0, 1900)")
    page.wait_for_timeout(500)
    page.evaluate("window.scrollTo(0, 900)")
    page.wait_for_timeout(200)
    assert page.locator(".stage").is_visible()
    for y in (300, 150, 60):
        page.evaluate(f"window.scrollTo(0, {y})")
        page.wait_for_timeout(100)
        assert page.locator(".hs-tag.tl").evaluate("e => getComputedStyle(e).opacity") == "1"
        off = page.evaluate("document.querySelector('.stage-box').getBoundingClientRect().top + scrollY / 2")
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(100)
        assert abs(off - page.evaluate("document.querySelector('.stage-box').getBoundingClientRect().top")) < 2


def _focus_overflow(page):
    return page.evaluate("""() => {
      const bad = [];
      for (const d of document.querySelectorAll('.wf-store, .wf-streams > div')) {
        const box = d.getBoundingClientRect(), dd = d.querySelector('dd');
        for (const e of [dd, ...dd.children]) if (e.getBoundingClientRect().right > box.right + 1) bad.push(d.innerText);
        if (dd.scrollWidth > dd.clientWidth + 1) bad.push(d.innerText);
      }
      const last = [...document.querySelectorAll('.wf-bar')].pop().getBoundingClientRect().bottom;
      if (last > document.querySelector('.wall-actions').getBoundingClientRect().top) bad.push('Fußzeile');
      if (document.documentElement.scrollHeight > innerHeight || document.documentElement.scrollWidth > innerWidth) bad.push('scrollt');
      return bad; }""")


def test_wall_focus_switches_and_is_remembered(phone):
    ph = phone(scenario="all_devices", reduced=False)
    ph.page.set_viewport_size({"width": 1180, "height": 820})
    page = ph.open("/wall")
    house, focus = page.locator(".wall-pane.house"), page.locator(".wall-pane.focus")
    assert house.is_visible() and focus.count() == 0
    before = page.locator(".wall .vsw").bounding_box()
    ph.tap(page.locator(".wall .vsw button").nth(1))
    page.wait_for_timeout(900)
    assert focus.is_visible() and not house.is_visible()
    assert page.locator(".wall .vsw").bounding_box() == before       # der Schalter springt nicht
    page.reload()
    page.locator(".wf-store").first.wait_for(state="visible")
    ph.tap(page.locator(".wf-house"))
    page.wait_for_timeout(900)
    assert house.is_visible() and not focus.is_visible()


def test_wall_focus_is_readable_from_five_metres(phone):
    """Ziffern mindestens 9 mm (Sehwinkel über 6'), auf einem 11-Zoll-Tablet 0,194 mm je Pixel."""
    for w, h in ((1180, 820), (1024, 768), (820, 1180), (1920, 1080)):
        ph = phone(scenario="all_devices")
        ph.page.add_init_script("localStorage.setItem('mp_wall_view', 'focus')")
        ph.page.set_viewport_size({"width": w, "height": h})
        page = ph.open("/wall")
        page.locator(".wf-store").first.wait_for(state="visible")
        assert not _focus_overflow(page), (w, h)
        sizes = page.evaluate("[...document.querySelectorAll('.wf dd')].map(e => parseFloat(getComputedStyle(e).fontSize) * 0.727)")
        assert min(sizes) * 0.194 >= 9, (w, h, sizes)


def test_wall_shows_grid_balance(phone):
    ph = phone(scenario="all_devices")
    ph.page.set_viewport_size({"width": 1280, "height": 800})
    page = ph.open("/wall")
    page.locator(".nb-pin").wait_for(state="visible")
    assert "Netz" in (page.locator(".nb").get_attribute("aria-label") or "")


def test_night_sky_with_moon_in_both_themes(phone):
    for theme in ("light", "dark"):
        page = phone(scenario="all_night", theme=theme).open("/")
        page.locator(".hs-night.in .hs-moon").wait_for(state="visible")
        assert page.locator(".sky.night").count() == 1
        # Werte stehen hell auf dunklem Himmel, die Seite bleibt im gewählten Design
        color = page.locator(".hs-tag.tl .hs-tag-value").evaluate("e => getComputedStyle(e).color")
        assert min(int(v) for v in color[4:-1].split(",")) > 200
        assert page.evaluate("document.documentElement.dataset.theme") == theme


def test_sky_stays_behind_the_cards(phone):
    """Der Himmel steht fest, die Karten schieben sich darüber. Ist die Bühne weg, ist er es auch."""
    page = phone(scenario="all_night", theme="light").open("/")
    sky = page.locator(".hm > .sky")
    box = sky.bounding_box()
    assert box["x"] == 0 and box["y"] == 0 and box["width"] == page.evaluate("document.documentElement.clientWidth")
    # Hinter den Karten liegt schon der Seitengrund, ausgeblendet wird erst weiter unten
    page.evaluate("window.scrollTo(0, 900)")
    page.wait_for_timeout(500)
    cover = page.locator(".stage-cover").bounding_box()
    assert cover["y"] + 56 < 0 and cover["y"] + cover["height"] > box["height"]
    page.evaluate("window.scrollTo(0, 1900)")
    page.wait_for_timeout(500)
    assert not sky.is_visible()


def test_chart_legend_never_covers_the_axis(phone):
    """Mit vielen Geräten lag die zweite Zeile der Legende auf den Uhrzeiten."""
    for profile in ("android360", "iphone15"):
        page = phone(profile=profile, scenario="all_devices").open("/")
        page.locator(".chart-legend").first.scroll_into_view_if_needed()
        rects = page.evaluate("""() => [...document.querySelectorAll('.chart-legend')].map(l => [
          l.getBoundingClientRect().top - l.previousElementSibling.getBoundingClientRect().bottom,
          l.scrollWidth - l.clientWidth])""")
        assert rects and all(gap >= 0 and over <= 0 for gap, over in rects)


def test_charts_never_appear_while_scrolling(phone):
    """Der Aufbau eines Diagramms kostet am Handy spürbar Zeit. Er wartet, bis die Seite ruht."""
    ph = phone(scenario="all_devices", reduced=False)
    page = ph.open("/warmwasser")
    assert page.evaluate("""() => new Promise((done) => {
        let n = 0, seen = 0;
        const id = setInterval(() => {
            window.scrollBy(0, n++ % 2 ? -40 : 40);
            seen = Math.max(seen, document.querySelectorAll('.chart-wrap canvas').length);
            if (n > 25) { clearInterval(id); done(seen); }
        }, 60);
    })""") <= page.locator(".chart-wrap canvas").count()
    page.locator(".chart-wrap canvas").first.wait_for(state="attached")


def test_page_animations_pause_behind_the_menu(phone):
    """Stromfluss läuft, steht hinter dem offenen Menü still und läuft danach weiter."""
    ph = phone(scenario="all_devices", reduced=False)
    page = ph.open("/")
    moves = """() => new Promise((done) => {
        const all = [...document.querySelectorAll("#root canvas.fl-canvas")];
        const shot = () => all.map((c) => c.toDataURL()).join();
        const before = shot();
        setTimeout(() => done(all.length > 0 && shot() !== before), 500);
    })"""
    assert page.evaluate(moves)
    page.locator(".tab-more").click()
    page.wait_for_timeout(600)
    assert page.locator("#root canvas.fl-canvas").count() > 0
    assert not page.evaluate(moves)
    page.keyboard.press("Escape")
    page.wait_for_timeout(800)
    assert page.evaluate(moves)
