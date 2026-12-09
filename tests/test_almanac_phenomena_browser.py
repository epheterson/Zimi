"""The walker's weight readout and Mars's dust devils on the page (almanac-weight.js, almanac-dust.js). Headless Chromium at a phone's size, software GL.
The numbers themselves are tests/test_almanac_weight.cjs and tests/test_almanac_dust.cjs; here the page shows them: on foot the readout says the world's
gravity and what the person weighs, tapping the weight takes the person's own (kept, and the figure follows the height), and over Mars's ground in its
season at midday devils wander in the stated sizes.

Run: pytest tests/test_almanac_phenomena_browser.py -v   (ZIMI_SHOTS=<dir> keeps the screenshots)
"""

import os

import pytest

from tests.kit_almanac_stand_sites_browser import _visit, page, served  # noqa: E402,F401

SOL_MS = 88775244
LANDING_MS = 1613681018000   # Perseverance, Ls about 5 degrees at its local afternoon
SHOTS = os.environ.get("ZIMI_SHOTS")


def _shot(pg, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        pg.screenshot(path=os.path.join(SHOTS, name + ".png"))


def _eye(pg):
    pg.wait_for_function("() => !document.getElementById('as-eye').hidden", timeout=60_000, polling=250)
    pg.evaluate("() => { if (!_ae.site.eye || !_ae.site.eye.on) document.getElementById('as-eye').click(); }")
    pg.wait_for_function("() => _ae.site.eye && _ae.site.eye.on", timeout=30_000)
    pg.evaluate("() => { if (_ae.site.eye.drone) document.getElementById('as-eye').click(); }")   # the first tap holds at the drone's height; the next walks on down
    pg.wait_for_function("() => _aeHostFootOn(_ae.site)", timeout=240_000, polling=250)   # (the walk down from the drone is drawn frame by frame)


def test_the_readout_says_gravity_and_weight_on_the_moon_and_mars_and_keeps_your_own(page):
    page.evaluate("() => { localStorage.removeItem('zimi_almanac_body'); localStorage.setItem('zimi_almanac_units', 'm'); }")   # (the form speaks kilograms and centimetres; a rerun after a timeout starts as nobody)
    _visit(page, "moon", "Apollo 17")
    _eye(page)
    page.wait_for_function("() => !!document.getElementById('ae-weight')", timeout=30_000)
    assert page.evaluate("() => document.getElementById('ae-weight').textContent") == "0.17 g"   # closed: the one short item
    page.evaluate("() => document.querySelector('.ae-weight-short').click()")
    moon = page.evaluate("() => document.getElementById('ae-weight').textContent")
    assert "1.62" in moon and "0.17" in moon, moon
    _shot(page, "weight-moon")
    page.evaluate("() => document.querySelector('.ae-weight-you').click()")
    page.fill("#ae-weight-kg", "90")
    page.fill("#ae-weight-cm", "190")
    page.evaluate("() => document.querySelector('.ae-weight-done').click()")
    stored = page.evaluate("() => localStorage.getItem('zimi_almanac_body')")
    assert stored == '{"kg":90,"cm":190}', stored
    k = page.evaluate("() => _aeWalkerScale()")
    assert abs(k - 1.9 / 1.78) < 0.01, k
    page.evaluate("() => _aeKick()")
    page.wait_for_timeout(500)
    eye_h = page.evaluate("() => _asCameraLocal(_ae.site, 0.016).pos[2] - _asGroundAt(_ae.site, _ae.site.eye.x, _ae.site.eye.y, false)")
    assert abs(eye_h - 1.7 * k) < 0.05, eye_h
    _visit(page, "mars", "Perseverance")
    _eye(page)
    page.wait_for_function("() => (document.getElementById('ae-weight') || {}).textContent && document.getElementById('ae-weight').dataset.key === 'mars'", timeout=30_000)
    assert page.inner_text("#ae-weight").strip() == "34 kg", "closed, once the person has said: their own weight there"
    page.evaluate("() => document.querySelector('.ae-weight-short').click()")
    mars = page.inner_text("#ae-weight")
    assert "3.7" in mars and "0.38" in mars, mars
    _shot(page, "weight-mars")
    page.evaluate("() => { localStorage.removeItem('zimi_almanac_body'); localStorage.removeItem('zimi_almanac_units'); }")


@pytest.mark.local_gate  # dust devils moving over the ground
def test_dust_devils_wander_over_marss_ground_in_season_in_the_stated_sizes(page):
    _visit(page, "mars", "Perseverance")
    page.evaluate("(ms) => _aeGoTo(ms)", LANDING_MS + 167 * SOL_MS)   # a quarter of a Mars year on, the same local afternoon
    _eye(page)
    page.wait_for_function(
        "() => { var d = _ae.site.devils; return !!d && d.slots.filter(s => s.mesh.visible).length >= 1; }", timeout=120_000, polling=500)
    page.wait_for_timeout(1500)
    info = page.evaluate(
        """() => { var d = _ae.site.devils, vis = d.slots.filter(s => s.mesh.visible);
          return { ls: d.ls, n: vis.length, widths: vis.map(s => s.uni.dims.value.x), fades: vis.map(s => s.uni.fade.value) }; }"""
    )
    rng = page.evaluate("() => AE_PHEN.dustD")
    assert 60 < info["ls"] < 130, info
    assert info["n"] >= 1 and all(rng[0] <= w <= rng[1] for w in info["widths"]), info
    _shot(page, "dust-devils")
    assert not page.errors, page.errors[:3]
