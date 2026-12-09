"""The Planets view's orbit lines: thin for every planet, full weight for the chosen body and its moons, a dwarf planet's only when chosen; and,
for a mouse only, a world's name and distance over its disc in the row.

On the shipped files, served by Zimi, in headless Chromium with software GL.

Run: pytest tests/test_almanac_planets_orbits_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tests.kit_almanac_phone_defects_browser import (  # noqa: E402,F401
    GL_ARGS,
    PLACE,
    READY_MS,
    _page,
    browser,
    served,
)

OPEN = "() => typeof _aeIsOpen !== 'undefined' && _aeIsOpen && _aeReady() && !_ae.fly"
DESKTOP = {"width": 1280, "height": 800}
THIN = 0.6   # almanac-earth.js AE_ORBIT_THIN: a planet line nobody chose, in the Planets view


def _planets_view(pg):
    pg.wait_for_function("() => typeof _aeLoadThree === 'function'", timeout=60_000)
    pg.evaluate("() => openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function(OPEN, timeout=READY_MS, polling=200)
    pg.evaluate("() => _aePreset('planets')")
    pg.wait_for_function("() => !_ae.fly && _ae.preset === 'planets'", timeout=120_000, polling=200)
    pg.wait_for_function("() => !!_ae.gl.planets.mars && !!_ae.gl.planets.pluto && !!_ae.gl.planets.io", timeout=60_000, polling=200)
    pg.wait_for_timeout(600)


# How much of each line the view gives now, and what the line itself is drawn with after a frame.
SHOW = """(keys) => { _ae.dirty = true; _aeKick(); return Object.fromEntries(keys.map(k => {
  const p = _ae.gl.planets[k], o = p && p.orbit;
  return [k, { show: _aeOrbitShow(k), visible: !!o && o.visible, opacity: o ? o.material.opacity : null }];
})); }"""
KEYS = ["mars", "jupiter", "io"]


def _dwarfs(pg):
    """The dwarf planets that have an orbit line: how much of it the view gives, and what it is drawn with. (A comet's line follows its switch: test_almanac_small_browser.py.)"""
    return pg.evaluate(
        "() => Object.fromEntries(AE_PLANETS.filter(b => b.track && !b.parent && !b.comet && _ae.gl.planets[b.key] && _ae.gl.planets[b.key].orbit).map(b => { const o = _ae.gl.planets[b.key].orbit;"
        " return [b.key, { show: _aeOrbitShow(b.key), visible: o.visible, opacity: o.material.opacity }]; }))"
    )


def _lines(pg):
    pg.wait_for_timeout(500)
    return pg.evaluate(SHOW, KEYS)


def test_every_planet_line_is_thin_and_dwarfs_and_moons_have_none_until_chosen(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _planets_view(pg)
        got = _lines(pg)
        assert abs(got["mars"]["show"] - THIN) < 1e-6 and got["mars"]["visible"], got["mars"]
        assert got["mars"]["opacity"] < 0.2, got["mars"]   # thin: a share of the full line's strength
        assert got["io"]["show"] == 0 and not got["io"]["visible"], got["io"]
        dwarfs = _dwarfs(pg)
        assert dwarfs, "the dwarf planets with a line of their own"
        for k, v in dwarfs.items():
            assert v["show"] == 0 and not v["visible"], (k, v)
        assert errors == [], errors
    finally:
        ctx.close()


def test_the_chosen_body_and_its_moons_stand_out_and_a_chosen_dwarf_shows_its_own(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _planets_view(pg)
        pg.evaluate("() => { _ae.arrived = 'jupiter'; }")
        got = _lines(pg)
        assert got["jupiter"]["show"] == 1 and got["io"]["show"] == 1 and got["io"]["visible"], got   # the planet's line and its moons'
        assert got["jupiter"]["opacity"] > 0.3 and got["mars"]["opacity"] < 0.2, got
        assert all(v["show"] == 0 for v in _dwarfs(pg).values()), _dwarfs(pg)
        dwarf = next(iter(_dwarfs(pg)))
        pg.evaluate("(k) => { _ae.arrived = k; }", dwarf)
        got = _lines(pg)
        own = _dwarfs(pg)[dwarf]
        assert own["show"] == 1 and own["visible"] and own["opacity"] > 0.3, own
        assert abs(got["jupiter"]["show"] - THIN) < 1e-6 and got["io"]["show"] == 0, got
        pg.evaluate("() => { _ae.arrived = null; _ae.orbitFly = { from: 'sun', to: 'mars', endAt: null }; }")   # the two ends of a flight under way
        got = _lines(pg)
        assert got["mars"]["show"] == 1 and abs(got["jupiter"]["show"] - THIN) < 1e-6, got
        assert errors == [], errors
    finally:
        ctx.close()


def _desktop(browser, served):
    ctx = browser.new_context(viewport=DESKTOP, service_workers="block", locale="en-US")
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}" % (PLACE, PLACE)
    )
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(served + "/#almanac", wait_until="load")
    return ctx, pg, errors


def test_hovering_a_disc_in_the_row_with_a_mouse_names_the_world_and_says_how_far(browser, served):
    ctx, pg, errors = _desktop(browser, served)
    try:
        _planets_view(pg)
        assert pg.evaluate("() => document.querySelector('#ae-views [data-ae-view=mars]').hasAttribute('title')") is False   # one label, not two
        pg.hover("#ae-views [data-ae-view=mars]")
        pg.wait_for_function("() => { const t = document.getElementById('ae-tip'); return !t.hidden && /km|mi|AU/.test(t.textContent); }", timeout=30_000, polling=100)
        got = pg.evaluate(
            "() => { const t = document.getElementById('ae-tip'), r = t.getBoundingClientRect(), d = document.querySelector('#ae-views [data-ae-view=mars]').getBoundingClientRect();"
            " return { text: t.textContent, name: t.querySelector('b').textContent, above: r.bottom <= d.top + 1, inside: r.left >= 0 && r.right <= innerWidth, w: innerWidth }; }"
        )
        assert got["name"] == "Mars" and got["above"] and got["inside"], got
        pg.mouse.move(5, 5)
        pg.wait_for_function("() => document.getElementById('ae-tip').hidden", timeout=10_000, polling=100)
        assert errors == [], errors
    finally:
        ctx.close()


def test_a_touch_on_a_disc_shows_no_label(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _planets_view(pg)
        pg.evaluate(
            "() => { const b = document.querySelector('#ae-views [data-ae-view=mars]');"
            " b.dispatchEvent(new PointerEvent('pointerover', { bubbles: true, pointerType: 'touch' })); }"
        )
        pg.wait_for_timeout(300)
        assert pg.evaluate("() => document.getElementById('ae-tip').hidden")
        assert errors == [], errors
    finally:
        ctx.close()


def test_the_label_goes_when_the_view_changes_under_a_still_mouse(browser, served):
    """A mouse that has not moved sends no pointerout: the label over a disc goes with the row it named, whether the lit world moved or the row was rebuilt."""
    ctx, pg, errors = _desktop(browser, served)
    try:
        for change in ("() => _aePreset('moon')", "() => _aeMissionStart('apollo11')"):
            _planets_view(pg)
            pg.mouse.move(5, 5)
            pg.hover("#ae-views [data-ae-view=mars]")
            pg.wait_for_function("() => !document.getElementById('ae-tip').hidden", timeout=30_000, polling=100)
            # the mouse stays where it is; only the view changes (pointer events that follow a layout change are stopped, as a still mouse sends none)
            pg.evaluate("() => { window.__still = (e) => e.stopPropagation(); document.getElementById('ae-chips').addEventListener('pointerover', window.__still, true); }")
            pg.evaluate(change)
            pg.wait_for_function("() => document.getElementById('ae-tip').hidden", timeout=30_000, polling=100)
            pg.evaluate("() => document.getElementById('ae-chips').removeEventListener('pointerover', window.__still, true)")
            pg.mouse.move(5, 5)
        assert errors == [], errors
    finally:
        ctx.close()
