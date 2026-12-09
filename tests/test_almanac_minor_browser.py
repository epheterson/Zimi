"""The minor bodies in the Almanac's 3D view (zimi/static/almanac-minor.js), in headless Chromium at a phone's size.

Every new moon and dwarf planet is a place in the Go to list, flown to with an arrival card and a facts sheet whose rows are all
listed in the Constants; the dwarfs and the two moons that need more than a circle sit on the orbit their elements give. The
sheet's own checks live in test_almanac_bodyinfo_browser.py (which also fails on a row the Constants lack), the numbers against
Horizons in test_almanac_minor.cjs.

Screenshots (390x844) go to SHOTS_DIR when it is set.

Run: pytest tests/test_almanac_minor_browser.py -v
"""

from tests.kit_almanac_bodyinfo_browser import GL_ARGS, PHONE, PLACE, ROOT, open_view, page, served  # noqa: E402,F401

import os
import sys

import pytest

sys.path.insert(0, ROOT)

SHOTS = os.environ.get("SHOTS_DIR")
MOONS = ["deimos", "amalthea", "hyperion", "phoebe", "miranda", "ariel", "umbriel", "titania", "oberon", "proteus", "nereid", "nix", "hydra"]
DWARFS = ["eris", "haumea", "makemake", "sedna"]


@pytest.fixture(autouse=True)
def minor_bodies_in(page):
    """The minor bodies' file comes with the first ask for the far bodies (_aeTracksLoad): wait until they are in the scene."""
    page.evaluate("() => _aeTracksLoad()")
    page.wait_for_function(
        "() => typeof AMN_KEYS !== 'undefined' && AMN_KEYS.length === 17 && !!(_ae.gl.planets.sedna && _ae.gl.planets.nereid)", timeout=60_000, polling=100
    )


def sheet(pg, key):
    pg.evaluate("(k) => { _ae.arrived = k; _aeRenderCard(); _aeOpenInfo(k); }", key)
    return pg.evaluate(
        "() => Object.fromEntries([...document.querySelectorAll('#ae-info [data-bi]')].map(r => [r.dataset.bi, r.querySelector('dd').textContent]))"
    )


def test_each_new_body_is_in_the_go_to_list_with_a_disc(page):
    keys = page.evaluate("() => _aeGoGroups().flatMap(g => g[1])")
    for k in MOONS + DWARFS:
        assert k in keys, k
    # a body with no disc in the sprite sheet is a shaded ball of its own colour, not the Sun's cell
    for k in MOONS + DWARFS:
        html = page.evaluate("(k) => _aeGoDisc(k)", k)
        assert "background-image:var(--g)" in html, (k, html)


def test_each_new_body_has_a_sheet_with_its_facts_and_a_blurb(page):
    for k in MOONS + DWARFS:
        rows = sheet(page, k)
        for need in ("diameter", "found"):
            assert rows.get(need), (k, sorted(rows))
        assert rows.get("year") or rows.get("day"), (k, sorted(rows))
        assert not any(v.strip().startswith("0 sec") for v in rows.values()), (k, rows)   # a backwards orbit (Uranus's moons) is still a period
        blurb = page.evaluate("() => document.querySelector('#ae-info .ae-info-blurb').textContent")
        assert len(blurb) > 20, (k, blurb)
        title = page.evaluate("() => document.querySelector('#ae-info-title').textContent")
        assert title.lower().startswith(k[:3]), (k, title)
        page.evaluate("() => _aeCloseInfo(true)")


def test_the_dwarfs_and_the_far_moons_are_drawn_where_their_elements_put_them(page):
    out = page.evaluate(
        """() => {
          _aeUpdatePlanets(_ae.scene);
          const S = _ae.gl, res = {};
          for (const k of ['eris', 'haumea', 'makemake', 'sedna', 'phoebe', 'nereid', 'titania']) {
            const p = S.planets[k];
            res[k] = { pos: p && p.pos, mesh: !!(p && p.mesh) };
          }
          return res;
        }"""
    )
    for k, v in out.items():
        assert v["mesh"] and v["pos"] and all(abs(c) < 1e9 for c in v["pos"]), (k, v)
    # Haumea's mesh is squeezed along its short axes
    sx, sy, sz = page.evaluate(
        "() => { const e = _ae.gl.planets.haumea.mesh.matrix.elements; return [Math.hypot(e[0], e[1], e[2]), Math.hypot(e[4], e[5], e[6]), Math.hypot(e[8], e[9], e[10])]; }"
    )
    assert abs(sy / sx - 852 / 1161) < 1e-6 and abs(sz / sx - 513 / 1161) < 1e-6, (sx, sy, sz)


@pytest.mark.local_gate  # flights to new bodies
def test_arrival_and_card_at_two_new_bodies(page):
    for body in ("titania", "haumea"):
        page.evaluate("(k) => _aePreset(k)", body)
        page.wait_for_function("() => !_ae.fly", timeout=60_000, polling=100)
        page.wait_for_timeout(1500)
        assert page.evaluate("() => _ae.target") == body
        assert page.evaluate("() => !!document.querySelector('#ae-card, .ae-card')")
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            page.screenshot(path="%s/minor-%s-arrival.png" % (SHOTS, body))
        page.evaluate("() => document.getElementById('ae-info-btn').click()")
        page.wait_for_timeout(900)
        assert page.evaluate("() => !!document.querySelector('#ae-info .ae-info-dl')")
        if SHOTS:
            page.screenshot(path="%s/minor-%s-sheet.png" % (SHOTS, body))
        page.click("#ae-info-x")
