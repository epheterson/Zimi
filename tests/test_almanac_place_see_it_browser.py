"""A place card on a world one can stand on (a city on the Earth) has the site card's one verb, See it, and it takes the view down to the place: Stand here's own way down, held
at the drone stop first.

Run: pytest tests/test_almanac_place_see_it_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_fly_browser import GL_ARGS, PLACE, READY_MS, VIEW, served  # noqa: E402,F401
import pytest

# Local gate: See it taking the view down to a place.
pytestmark = pytest.mark.local_gate


def test_a_city_card_on_the_earth_has_see_it_and_it_goes_down_to_the_drone_stop(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx = br.new_context(viewport=VIEW, device_scale_factor=1, has_touch=True, is_mobile=True, service_workers="block")
            ctx.add_init_script("try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}" % (PLACE, PLACE))
            pg = ctx.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(served + "/#almanac", wait_until="load")
            pg.wait_for_function("() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'", timeout=READY_MS)
            pg.evaluate("openAlmanacEarth({ target: 'earth' })")
            pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=READY_MS, polling=200)
            pg.evaluate("_aePreset('earth')")
            pg.wait_for_function("() => !_ae.fly && _ae.target === 'earth'", timeout=READY_MS, polling=500)
            pg.evaluate("() => document.getElementById('ae-lm-btn').click()")
            # The hand-checked rows come first; the cities ride in the larger list merged after its own fetch.
            pg.wait_for_function("() => !!(_aeLm && _aeLm.earth && _aeLm.earth.some(x => x[3] === 'city'))", timeout=120_000, polling=300)
            pg.evaluate("() => { const r = _aeLm.earth.filter(x => x[3] === 'city')[0]; _aeLmOpen('earth', r); }")
            pg.wait_for_function("() => !!document.getElementById('ae-lm-see')", timeout=120_000, polling=300)
            box = pg.evaluate("() => { const r = document.getElementById('ae-lm-see').getBoundingClientRect(); return [r.width, r.height]; }")
            assert box[1] >= 40 and box[0] >= 40, box   # a finger's size
            pg.evaluate("() => document.getElementById('ae-lm-see').click()")
            pg.wait_for_function("() => _ae.stand && _ae.stand.mode === 'drone'", timeout=240_000, polling=500)
            assert not errors, errors
        finally:
            br.close()
