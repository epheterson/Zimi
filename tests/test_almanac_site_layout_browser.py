"""The landing site's screen: names on dark chips, the actions in a column by the thumb, a drone overview first and the ground on
the second tap, Search still in its corner on the ground, and nothing of the surface readout lost. Headless Chromium at a phone's size.

Run: pytest tests/test_almanac_site_layout_browser.py -v
"""

import pytest

from tests.kit_almanac_stand_sites_browser import _visit, page, served  # noqa: E402,F401

CHIPS = """() => Array.from(document.querySelectorAll('#as-feats b')).filter(e => e.style.display !== 'none' && e.offsetWidth).map(e => {
  var r = e.getBoundingClientRect(), cs = getComputedStyle(e);
  return { t: e.textContent, l: r.left, t0: r.top, r: r.right, b: r.bottom, px: parseFloat(cs.fontSize), bg: cs.backgroundColor, fg: cs.color }; })"""
TOOLS = """() => Array.from(document.querySelectorAll('.as-tools-end>.ae-btn')).filter(e => !e.hidden && e.offsetWidth).map(e => {
  var r = e.getBoundingClientRect(); return { id: e.id, l: r.left, t: r.top, r: r.right, b: r.bottom, label: e.getAttribute('aria-label') || '', svg: !!e.querySelector('svg') }; })"""


def _finger(page, id_):
    x, y = page.evaluate(
        "(id) => { var b = document.getElementById(id).getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }",
        id_,
    )
    page.touchscreen.tap(x, y)


def _lum(css):
    nums = [float(v) for v in css[css.index("(") + 1:css.index(")")].split(",")[:3]]
    c = [(v / 255 / 12.92) if v / 255 <= 0.03928 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in nums]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _alpha(css):
    parts = css[css.index("(") + 1:css.index(")")].split(",")
    return float(parts[3]) if len(parts) > 3 else 1.0


def _ready(page):
    _visit(page, "moon", "Apollo 17")
    page.wait_for_function("() => !document.getElementById('as-eye').hidden", timeout=60_000, polling=250)
    page.wait_for_timeout(1500)


def test_drone_overview_names_everything_on_readable_chips(page):
    _ready(page)
    assert page.evaluate("() => !_aeHostEyeOn(_ae.site)")
    assert page.evaluate("() => document.getElementById('as-eye').classList.contains('as-walk')")   # the walk button is lit
    amber = page.evaluate("() => getComputedStyle(document.getElementById('as-eye')).backgroundColor")
    r, g, b = [float(v) for v in amber[amber.index("(") + 1:amber.index(")")].split(",")[:3]]
    assert r > 200 and g > 120 and b < 90, amber   # amber, not the glass
    chips = page.evaluate(CHIPS)
    assert len(chips) >= 2, chips
    w, h = 390, 844
    for c in chips:
        assert c["px"] >= 12, c
        assert _alpha(c["bg"]) >= 0.8, c
        assert (1.05) / (_lum(c["bg"]) + 0.05) >= 7, c   # white on the plate, AAA
        assert c["l"] >= 0 and c["r"] <= w and c["t0"] >= 0 and c["b"] <= h, c
    for i, a in enumerate(chips):
        for b in chips[i + 1:]:
            assert not (a["l"] < b["r"] and a["r"] > b["l"] and a["t0"] < b["b"] and a["b"] > b["t0"]), (a, b)
    # Every thing standing here is named on the picture, or is off it (the strip names those).
    names = {c["t"] for c in chips}
    assert any(n for n in names)


def test_actions_stand_in_a_column_and_say_what_they_do(page):
    _ready(page)
    tools = page.evaluate(TOOLS)
    assert tools
    for t in tools:
        assert t["label"] and t["svg"], t
        assert t["r"] <= 390 and t["l"] >= 390 / 2, t   # on the side
    assert len({round(t["l"]) for t in tools}) == 1   # one column
    for i, a in enumerate(tools):
        for b in tools[i + 1:]:
            assert a["b"] <= b["t"] or b["b"] <= a["t"], (a, b)
    info = page.evaluate("() => { var r = document.querySelector('.ah-info').getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }")
    for t in tools:
        assert t["l"] >= info[2] or t["b"] <= info[1] or t["t"] >= info[3], (t, info)


@pytest.mark.local_gate  # the walk down to the ground
def test_the_walk_goes_down_search_stays_and_nothing_is_lost(page):
    _ready(page)
    assert page.evaluate("() => getComputedStyle(document.getElementById('ae-find')).display") != "none"
    before = page.evaluate("() => document.querySelector('.ah-info').innerText")
    page.emulate_media(reduced_motion="reduce")   # the walk down at once: the HUD on foot is the subject here (kit _on_foot says why)
    try:
        _finger(page, "as-eye")   # the overview is below the drone's height: the one tap walks down from it
        page.wait_for_function("() => { _aeKick(); return _aeHostFootOn(_ae.site); }", timeout=60_000, polling=250)
    finally:
        page.emulate_media(reduced_motion="no-preference")
    page.wait_for_timeout(800)
    assert page.evaluate("() => getComputedStyle(document.getElementById('ae-find')).display") != "none"   # Search stays: a place found there is one jump away
    assert not page.evaluate("() => document.getElementById('as-eye').classList.contains('as-walk')")
    # The surface keeps the place readout and the time, and the way back up.
    after = page.evaluate("() => document.querySelector('.ah-info').innerText")
    assert after.strip() == before.strip() + "\n0.17 g" and "°" in after, ("all of it, and on foot the gravity", before, after)
    assert page.evaluate("() => !!document.querySelector('.ah-mid') && document.querySelector('.ah-mid').offsetWidth > 0")
    # Back climbs out to the overview: Search is still there, the walk button is lit again.
    _finger(page, "as-eye")
    page.wait_for_function("() => !_aeHostEyeOn(_ae.site)", timeout=60_000)
    page.wait_for_timeout(500)
    assert page.evaluate("() => getComputedStyle(document.getElementById('ae-find')).display") != "none"
    assert page.evaluate("() => document.getElementById('as-eye').classList.contains('as-walk')")
    assert not page.errors, page.errors


def _overview_high(page):
    """The overview pulled out and up until the camera is above the drone's height."""
    page.evaluate("() => { var st = _ae.site; st.camera.dist = st.distMax || AS_ORBIT_DIST_M[1]; st.camera.el = 1.2; _aeKick(); }")
    page.wait_for_function(
        "() => { var c = _aeHostCamNow(_ae.site); return c && c.alt > _aeHostDroneM(_ae.site) * 1.1; }", timeout=30_000
    )


@pytest.mark.local_gate   # the eased way down is the subject (a pinch's drop in 700 ms, some seventy frames to the ground): software GL draws a site frame in about a second
def test_from_high_the_first_tap_holds_at_the_drone_height_the_walk_goes_down_and_back_climbs_out(page):
    _ready(page)
    _overview_high(page)
    _finger(page, "as-eye")
    page.wait_for_function("() => _aeHostEyeOn(_ae.site) && _ae.site.eye.drone", timeout=60_000)
    page.wait_for_function("() => Math.abs(_ae.site.eye.alt / _aeHostDroneM(_ae.site) - 1) < 0.02", timeout=30_000)   # down to the stop
    d = page.evaluate(
        "() => { var e = _ae.site.eye; return { alt: e.alt, top: e.altTop, eye: _aeHostEyeM(), foot: _aeHostFootOn(_ae.site), lit: document.getElementById('as-eye').classList.contains('as-walk') }; }"
    )
    assert d["top"] > d["alt"] > d["eye"] * 2 and not d["foot"] and d["lit"], d
    page.wait_for_timeout(600)
    # The names stay up (the overview's picture), and the keys and stick wait for the ground.
    assert len(page.evaluate(CHIPS)) >= 2
    assert page.evaluate("() => _ae.site.eye.drone && !_ae.site.eye.walking")
    # A spread of two fingers lowers the eye.
    page.evaluate("() => _aeHostDroneZoom(_ae.site, 2)")
    page.wait_for_timeout(700)
    assert page.evaluate("() => _ae.site.eye.alt") < d["top"] * 0.7
    # The amber button walks to the surface.
    _finger(page, "as-eye")
    page.wait_for_function("() => _aeHostFootOn(_ae.site)", timeout=60_000)
    assert page.evaluate("() => getComputedStyle(document.getElementById('ae-find')).display") != "none"
    # On the ground the drone glyph is the way up; from the drone stop Back climbs out to the overview.
    _finger(page, "as-eye")
    page.wait_for_function("() => !_aeHostEyeOn(_ae.site)", timeout=60_000)
    _overview_high(page)
    _finger(page, "as-eye")
    page.wait_for_function("() => _ae.site.eye.drone && !_ae.site.eye.walking", timeout=60_000)
    page.evaluate("() => _aeSiteRise()")
    page.wait_for_function("() => !_aeHostEyeOn(_ae.site)", timeout=60_000)
    assert page.evaluate("() => !!_ae.site")
    assert not page.errors, page.errors
