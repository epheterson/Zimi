"""The small bodies in the Almanac's 3D view (zimi/static/almanac-small.js), in headless Chromium at a phone's size.

The three clouds are drawn in the Planets view and answer the layer switches there (round discs over the locate button); the comets are in the Go to list with a sheet, and a
comet near the Sun has two tails, the ion one pointing straight away from the Sun. The numbers (counts, positions against Horizons,
the tails' lengths) are in test_almanac_small.cjs.

Screenshots (390x844) go to SHOTS_DIR when it is set.

Run: pytest tests/test_almanac_small_browser.py -v
"""

from tests.kit_almanac_bodyinfo_browser import GL_ARGS, PHONE, PLACE, ROOT, open_view, page, served  # noqa: E402,F401

import os
import sys

import pytest

sys.path.insert(0, ROOT)

SHOTS = os.environ.get("SHOTS_DIR")
COMETS = ["halley", "encke", "tempel1", "borrelly", "wirtanen", "churyumov", "hartley2"]
ENCKE_PERIHELION_JD = 2461446.73   # 2027-07-21 (the elements' own perihelion time)
JD_UNIX_EPOCH = 2440587.5


@pytest.fixture(autouse=True)
def small_bodies_in(page):
    """The small bodies' file comes with the minor bodies (almanac-minor.js): wait until the comets are in the scene."""
    page.evaluate("() => _aeTracksLoad()")
    page.wait_for_function("() => typeof SMC_KEYS !== 'undefined' && !!(_ae.gl.planets.encke && _ae.gl.planets.halley)", timeout=60_000, polling=100)


def shot(pg, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        pg.screenshot(path="%s/small-%s.png" % (SHOTS, name))


def planets_view(pg):
    pg.evaluate("() => _aePreset('planets')")
    pg.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !_ae.fly; }", timeout=60_000, polling=200)


def filled(pg, key):
    return pg.evaluate("(k) => { const L = _sms[k]; return !!(L && L.cloud && L.cloud.visible && L.fill == null && L.drawn === L.n) ? L.n : 0; }", key)


def set_layers(pg, on):
    pg.evaluate("(on) => { SMS_LAYERS.forEach((k) => _smsSet(k, on.includes(k))); }", on)


def test_the_clouds_are_drawn_in_the_planets_view_and_follow_their_switches(page):
    set_layers(page, ["neo", "trojans", "kuiper", "comets"])
    planets_view(page)
    for k, n in (("neo", 4801), ("trojans", 7461), ("kuiper", 3963)):
        page.wait_for_function("(k) => { _ae.dirty = true; _aeKick(); const L = _sms[k]; return !!(L && L.cloud && L.cloud.visible && L.fill == null && L.drawn === L.n); }", arg=k, timeout=60_000, polling=200)
        assert filled(page, k) == n, k
    shot(page, "planets-all")
    # the Trojans' cloud lies round Jupiter's distance as drawn, and ahead of and behind it (the squeeze keeps the angles)
    tj = page.evaluate(
        """() => { const S = _ae.gl, a = _sms.trojans.cloud.geometry.attributes.position.array, sun = _aeSunShown(_ae.scene), p = S.planets.jupiter.pos,
          rj = Math.hypot(p[0] - sun[0], p[1] - sun[1], p[2] - sun[2]), d = [];
          for (let i = 0; i < _sms.trojans.n; i += 20) d.push(Math.hypot(a[i*3], a[i*3+1], a[i*3+2]) / rj);
          d.sort((x, y) => x - y); return { lo: d[Math.floor(d.length * 0.05)], hi: d[Math.floor(d.length * 0.95)] }; }"""
    )
    assert 0.85 < tj["lo"] and tj["hi"] < 1.15, tj
    # a switch hides its layer, and what is on is kept with the person
    page.evaluate("() => document.querySelector('[data-small=\"neo\"]').click()")
    page.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !_sms.neo.cloud.visible; }", timeout=10_000, polling=100)
    assert page.evaluate("() => localStorage.getItem(SK.ALM_SMALL)") == "trojans,kuiper,comets"
    assert page.evaluate("() => document.querySelector('[data-small=\"neo\"]').getAttribute('aria-pressed')") == "false"
    assert page.evaluate("() => _sms.trojans.cloud.visible && _sms.kuiper.cloud.visible")
    set_layers(page, ["neo", "trojans", "comets"])   # the defaults again: the Kuiper belt is off
    page.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !_sms.kuiper.cloud.visible && _sms.neo.cloud.visible; }", timeout=10_000, polling=100)


# The switches and the controls they could crowd: each one's box (the view's px), and the locate button's.
SWITCHES = """() => { const box = (e) => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height }; };
  const shown = (e) => !!e && !e.hidden && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden' && !e.closest('[hidden]');
  const sw = [...document.querySelectorAll('#ae-small [data-small]')].filter(shown);
  const others = [...document.querySelectorAll('.ah-hero,.ah-minor,#ae-back,#ae-pin,#ah-info,#ae-views')].filter(e => shown(e) && !e.closest('#ae-small')).map(e => ({ id: e.id || e.className, b: box(e) }));
  const loc = document.getElementById('ae-locate');
  return { switches: sw.map(e => ({ k: e.dataset.small, label: e.getAttribute('aria-label'), title: e.title, round: getComputedStyle(e).borderRadius, b: box(e) })),
    locate: shown(loc) ? box(loc) : null, minor: AH_MINOR_PX, others: others }; }"""


def _overlap(a, b):
    return a["l"] < b["r"] - 1 and b["l"] < a["r"] - 1 and a["t"] < b["b"] - 1 and b["t"] < a["b"] - 1


def test_the_switches_are_only_in_the_planets_view(page):
    page.evaluate("() => _aePreset('earth')")
    page.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !_ae.fly && _ae.target === 'earth'; }", timeout=60_000, polling=200)
    assert page.evaluate("() => !document.getElementById('ae-small') || document.getElementById('ae-small').hidden")
    page.evaluate("() => _aePreset('sun')")   # the Sun's own view is a world's view: no belts' switches there
    page.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !_ae.fly && _ae.target === 'sun'; }", timeout=60_000, polling=200)
    page.wait_for_timeout(300)
    assert page.evaluate("() => !document.getElementById('ae-small') || document.getElementById('ae-small').hidden")
    planets_view(page)
    page.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !!document.getElementById('ae-small') && !document.getElementById('ae-small').hidden; }", timeout=10_000, polling=100)
    shot(page, "switches")
    got = page.evaluate(SWITCHES)
    assert [s["label"] for s in got["switches"]] == ["Near-Earth", "Trojans", "Kuiper belt", "Comets"], got
    assert all(s["title"] == s["label"] for s in got["switches"]), got   # (the name on hover)
    loc = got["locate"]
    assert loc, got
    for s in got["switches"]:
        b = s["b"]
        assert abs(b["w"] - got["minor"]) < 1 and abs(b["h"] - got["minor"]) < 1, s   # the corner's small disc, its size
        assert abs((b["l"] + b["r"]) / 2 - (loc["l"] + loc["r"]) / 2) < 1 and b["b"] <= loc["t"], (s, loc)   # in a column right over the locate button
        assert not [o for o in got["others"] if _overlap(b, o["b"])], (s, [o for o in got["others"] if _overlap(b, o["b"])])


def test_each_comet_is_in_the_go_to_list_with_a_sheet(page):
    keys = page.evaluate("() => _aeGoGroups().filter(g => g[0] === 'alm_go_comets').flatMap(g => g[1])")
    assert keys == COMETS
    for k in COMETS:
        page.evaluate("(k) => { _ae.arrived = k; _aeRenderCard(); _aeOpenInfo(k); }", k)
        rows = page.evaluate("() => Object.fromEntries([...document.querySelectorAll('#ae-info [data-bi]')].map(r => [r.dataset.bi, r.querySelector('dd').textContent]))")
        assert rows.get("diameter") and rows.get("found") and rows.get("year"), (k, sorted(rows))
        assert page.evaluate("() => document.querySelector('#ae-info .ae-info-blurb').textContent.length") > 20, k
        page.evaluate("() => _aeCloseInfo(true)")


def test_a_comet_near_the_sun_has_tails_pointing_away_from_it(page):
    set_layers(page, ["neo", "trojans", "comets"])
    page.evaluate("(ms) => { _almFocus = new Date(ms); _almClockSetRate(1); _ae.dirty = true; _aeKick(); }", (ENCKE_PERIHELION_JD - JD_UNIX_EPOCH) * 86400000 - 3 * 86400000)
    planets_view(page)
    page.wait_for_function("() => { _ae.dirty = true; _aeKick(); return _smcCloud && _smcCloud.geometry.drawRange.count > 100; }", timeout=30_000, polling=200)
    out = page.evaluate(
        """() => { const S = _ae.gl, a = _smcCloud.geometry.attributes.position.array, sun = _aeSunShown(_ae.scene), p = S.planets.encke.pos;
          const rel = (i) => [a[i*3] - sun[0], a[i*3+1] - sun[1], a[i*3+2] - sun[2]], nuc = [p[0] - sun[0], p[1] - sun[1], p[2] - sun[2]];
          const n = _smcCloud.geometry.drawRange.count, tip = rel(1 + SMC_TAIL_POINTS), r = (v) => Math.hypot(v[0], v[1], v[2]);
          return { n, nucR: r(nuc), ionTipR: r(tip), cos: (tip[0]*nuc[0] + tip[1]*nuc[1] + tip[2]*nuc[2]) / r(tip) / r(nuc) }; }"""
    )
    assert out["n"] > 100, out   # (Halley, asleep, is the one coma before Encke's coma, ion and dust points)
    assert out["ionTipR"] > out["nucR"] and out["cos"] > 0.99, out   # the ion tail's far end lies on the line from the Sun through the nucleus, beyond it
    shot(page, "planets-encke-date")
    page.evaluate("() => _aePreset('encke')")
    page.wait_for_function("() => !_ae.fly && _ae.target === 'encke'", timeout=60_000, polling=100)
    page.wait_for_timeout(1500)
    shot(page, "encke-perihelion")


def test_the_trojans_alone_are_two_swarms_by_jupiter(page):
    set_layers(page, ["trojans"])
    planets_view(page)
    page.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !!(_sms.trojans && _sms.trojans.cloud && _sms.trojans.drawn === _sms.trojans.n); }", timeout=60_000, polling=200)
    assert page.evaluate("() => !_sms.neo.cloud || !_sms.neo.cloud.visible")
    shot(page, "trojans-only")
    set_layers(page, ["neo", "trojans", "comets"])


WHEN_MS = 1793750400000   # 2026-11-04: Encke is inside the ice line, the other six asleep beyond it


def at_when(pg):
    pg.evaluate("(ms) => { _almFocus = new Date(ms); _almClockSetRate(1); _ae.dirty = true; _aeKick(); }", WHEN_MS)


def test_every_comet_reads_in_the_planets_view_not_only_the_awake_one(page):
    set_layers(page, ["neo", "trojans", "comets"])
    at_when(page)
    planets_view(page)
    page.wait_for_function("(keys) => { _ae.dirty = true; _aeKick(); return keys.every((k) => _ae.gl.planets[k].orbit.visible); }", arg=COMETS, timeout=30_000, polling=200)
    heads = page.evaluate(
        """() => { const a = _smcCloud.geometry.attributes, n = _smcCloud.geometry.drawRange.count, out = [];
          for (let i = 0; i < n; i++) if (Math.abs(a.aColor.array[i*3] - SMC_COMA_COLOR[0]) < 1e-3 && Math.abs(a.aColor.array[i*3+2] - SMC_COMA_COLOR[2]) < 1e-3) out.push(a.aAlpha.array[i]);
          return out; }"""
    )
    assert len(heads) == len(COMETS), heads
    assert min(heads) >= 0.6, heads   # a sleeping comet's head is no fainter dot than the asteroids'
    lines = page.evaluate("(keys) => keys.map((k) => _ae.gl.planets[k].orbit.material.opacity)", COMETS)
    planet = page.evaluate("() => _ae.gl.planets.jupiter.orbit.material.opacity")
    assert all(0 < o < planet for o in lines), (lines, planet)   # a comet's path, fainter than a planet's
    marks = "(keys) => keys.map((k) => { const el = document.getElementById('ae-bm-' + k); return !!el && !el.hidden && !el.classList.contains('ae-bm-quiet'); })"
    page.wait_for_function("(keys) => { _ae.dirty = true; _aeKick(); return (" + marks + ")(keys).every(Boolean); }", arg=COMETS, timeout=10_000, polling=100)   # each one marked, and named where there is room
    set_layers(page, ["neo", "trojans"])
    page.wait_for_function("(keys) => { _ae.dirty = true; _aeKick(); return keys.every((k) => !_ae.gl.planets[k].orbit.visible); }", arg=COMETS, timeout=10_000, polling=100)
    set_layers(page, ["neo", "trojans", "comets"])


def test_the_planets_orbits_are_drawn_in_the_planets_view(page):
    at_when(page)
    planets_view(page)
    page.wait_for_function("() => { _ae.dirty = true; _aeKick(); return ['mercury', 'jupiter', 'neptune'].every((k) => _ae.gl.planets[k].orbit.visible) && _ae.gl.earthOrbit.orbit.visible; }", timeout=30_000, polling=200)
    least = page.evaluate(
        "() => Math.min(...['mercury', 'venus', 'earth', 'mars', 'jupiter', 'saturn', 'uranus', 'neptune']"
        ".map((k) => (k === 'earth' ? _ae.gl.earthOrbit : _ae.gl.planets[k]).orbit.material.opacity))"
    )
    assert least >= 0.15, least   # a line a phone shows, not a hairline at a tenth


def test_the_time_capsule_is_even_round_its_slider(page):
    planets_view(page)
    page.evaluate("() => _aePinSet(true)")
    page.wait_for_function("() => { const p = document.getElementById('ae-pin'); return p.classList.contains('ae-pin-open') && !p.classList.contains('ae-pin-growing') && !!p.querySelector('.alm-spd-marks'); }", timeout=5_000, polling=50)
    page.wait_for_timeout(300)   # (the 180 ms grow)
    g = page.evaluate(
        """() => { const p = document.getElementById('ae-pin'), r = (s) => p.querySelector(s).getBoundingClientRect(), pin = p.getBoundingClientRect();
          return { above: r('.alm-spd').top - r('.alm-ck-l').bottom, below: pin.bottom - r('.alm-spd-marks').bottom }; }"""
    )
    page.evaluate("() => _aePinSet(false)")
    assert g["above"] <= 2, g   # the date line's own height is the room over the slider
    assert g["below"] >= 6, g   # and the marks under it are not on the capsule's edge
