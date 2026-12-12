"""A landmark found in Go to (the Grand Canyon) has the place card's See it, as a landmark tapped on the globe does, and the
globe names it once: the picked place's own label, not that and the Landmarks layer's name over it. A tap on the layer's
name while a searched place's card is up opens that landmark's card, with See it, and See it takes the view down to the
drone stop.

Run: pytest tests/test_almanac_goto_landmark_see_it_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_fly_browser import GL_ARGS, PLACE, READY_MS, VIEW, served  # noqa: E402,F401
import pytest

# Local gate: See it taking the view down to a landmark.
pytestmark = pytest.mark.local_gate

NAME = "Grand Canyon"


def _open_earth(pg, served):
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function("() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'", timeout=READY_MS)
    pg.evaluate("openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=READY_MS, polling=200)
    pg.evaluate("_aePreset('earth')")
    pg.wait_for_function("() => !_ae.fly && _ae.target === 'earth'", timeout=READY_MS, polling=500)
    pg.evaluate("() => document.getElementById('ae-lm-btn').click()")   # the Landmarks layer on
    pg.wait_for_function("() => !!(_aeLm && _aeLm.earth && _aeLm.earth.length)", timeout=120_000, polling=300)


def _pick_from_go_to(pg):
    # What Go to does with the row a person taps: the landmark the search found for the name.
    pg.evaluate("_aeWarmUi()")
    pg.wait_for_function("() => _aeUiReady('_aePlacePick')", timeout=120_000, polling=300)
    pg.evaluate("(n) => _aePlacePick(_aePlaceLandmarks(n).filter(p => p.name === n)[0])", NAME)
    pg.wait_for_function("() => !_ae.fly && !!_ae.place", timeout=120_000, polling=300)


def test_a_landmark_found_in_go_to_has_see_it_named_once_and_its_globe_name_opens_with_see_it(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx = br.new_context(viewport=VIEW, device_scale_factor=1, has_touch=True, is_mobile=True, service_workers="block")
            ctx.add_init_script("try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}" % (PLACE, PLACE))
            pg = ctx.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            _open_earth(pg, served)
            _pick_from_go_to(pg)

            # From Go to: the card has See it.
            pg.wait_for_function("() => !!document.querySelector('#ae-card:not([hidden]) #ae-lm-see')", timeout=120_000, polling=300)
            box = pg.evaluate("() => { const r = document.getElementById('ae-lm-see').getBoundingClientRect(); return [r.width, r.height]; }")
            assert box[1] >= 40 and box[0] >= 40, box   # a finger's size

            # On the globe the place is named once.
            pg.wait_for_timeout(1500)
            shown = pg.evaluate("""(n) => {
                const vis = el => !el.hidden && el.offsetParent !== null && getComputedStyle(el).visibility !== 'hidden';
                const lms = [...document.querySelectorAll('#ae-lms .ae-lm')].filter(el => vis(el) && el.textContent === n).length;
                const pl = document.getElementById('ae-lbl-place');
                return { lms: lms, place: !!pl && vis(pl) && pl.textContent.trim() === n };
            }""", NAME)
            assert shown["place"] and shown["lms"] == 0, shown

            # The layer's name tapped with the searched place's card up (as before the place was picked): that landmark's card, with See it.
            pg.evaluate("(n) => _aeLmOpen('earth', _aeLm.earth.filter(r => r[0] === n)[0])", NAME)
            pg.wait_for_function("() => !!_ae.lm && !_ae.place && !!document.querySelector('#ae-card:not([hidden]) #ae-lm-see')", timeout=120_000, polling=300)

            # See it from the Go to card goes down to the drone stop over the place.
            _pick_from_go_to(pg)
            pg.wait_for_function("() => !!document.querySelector('#ae-card:not([hidden]) #ae-lm-see')", timeout=120_000, polling=300)
            pg.evaluate("() => document.getElementById('ae-lm-see').click()")
            pg.wait_for_function("() => _ae.stand && _ae.stand.mode === 'drone'", timeout=240_000, polling=500)
            assert not errors, errors
        finally:
            br.close()
