"""Going somewhere from the ground in the 3D view, on an iPhone: Search stands in its corner on foot too, and a city picked there is one
jump away. The view climbs off the ground, flies across and comes down, and the walker stands at the city; from the Moon's ground the
jump goes to the Earth.

Run: pytest tests/test_almanac_land_go_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.kit_almanac_fly_browser import READY_MS, served  # noqa: E402,F401
from tests.test_almanac_rover_earth_browser import GROUND_MS, _open  # noqa: E402

pytestmark = pytest.mark.local_gate

PARIS = 48.86
# Every phase the ground goes through, in order, from just before the pick: 'ground', 'ascend', 'flight' (between grounds), 'descend', 'ground'.
WATCH = """() => { window._hop = []; const look = () => {
  const st = _ae.stand, now = st ? st.mode : (_ae.standPending || _ae.fly) ? 'flight' : 'none';
  if (window._hop[window._hop.length - 1] !== now) window._hop.push(now);
}; look(); window._hopAt = setInterval(look, 50); }"""
ONE_JUMP = ["ground", "ascend", "flight", "descend", "ground"]
AT_PARIS = "(lat) => !!(_ae.stand && _ae.stand.mode === 'ground' && Math.abs(_ae.stand.lat - lat) < 0.1)"
FIND_SHOWN = "() => { const f = document.getElementById('ae-find'); return !!f && !!f.offsetParent && getComputedStyle(f).visibility !== 'hidden'; }"


def _stand(pg, key, lat, lon):
    pg.evaluate("([k, la, lo]) => _aeStandAt(k, la, lo)", [key, lat, lon])
    pg.wait_for_function("() => _ae.stand && _ae.stand.live && _ae.stand.mode === 'ground'", timeout=GROUND_MS, polling=200)


def _jump_to_paris(pg):
    assert pg.evaluate(FIND_SHOWN), "Search stands in its corner on foot"
    pg.tap("#ae-find")
    pg.wait_for_function("() => _aeGoUp()", timeout=10_000)
    pg.fill("#ae-go-q", "Paris")
    pg.wait_for_selector("#ae-go-found [data-ae-place='0']", state="visible", timeout=30_000)
    assert pg.evaluate("() => _ae.placeFound[0].label").startswith("Paris")
    pg.evaluate(WATCH)
    pg.tap("#ae-go-found [data-ae-place='0']")
    pg.wait_for_function(AT_PARIS, arg=PARIS, timeout=GROUND_MS, polling=200)
    return pg.evaluate("() => { clearInterval(window._hopAt); return window._hop; }")


def test_on_foot_search_finds_a_city_and_the_walker_stands_there_after_one_jump(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _open(served, pw)
        try:
            _stand(pg, "earth", 26.1, 25.6)
            seen = _jump_to_paris(pg)
            assert seen == ONE_JUMP, ("up, across, down, standing: one jump", seen)
            assert pg.evaluate("() => _ae.stand.key") == "earth" and abs(pg.evaluate("() => _ae.stand.lon") - 2.35) < 0.1
            assert pg.evaluate("() => !_aeGoUp() && _aeMode() === 'stand'"), "the sheet is away and the walker stands"
            assert pg.evaluate(FIND_SHOWN), "and Search is there for the next one"
            assert not pg.errors, pg.errors
        finally:
            br.close()


def test_from_the_moons_ground_a_city_on_the_earth_is_one_jump(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _open(served, pw)
        try:
            _stand(pg, "moon", 8, 30)
            seen = _jump_to_paris(pg)
            assert seen == ONE_JUMP, seen
            assert pg.evaluate("() => _ae.stand.key") == "earth"
            assert not pg.errors, pg.errors
        finally:
            br.close()
