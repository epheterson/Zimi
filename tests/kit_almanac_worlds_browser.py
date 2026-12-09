"""Shared by the modules that build on almanac worlds browser: what they take from it lives here, so no test module imports another."""

import os
import sys
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from tests.kit_almanac_places_browser import GL_ARGS, PLACE, READY_MS  # noqa: E402
from tests.kit_almanac_planets_browser import served  # noqa: E402,F401  (a fixture)
GROUND_MS = 180_000


@pytest.fixture(scope="module")
def page(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        ctx = br.new_context(**pw.devices["iPhone 15 Pro"], service_workers="block")
        ctx.add_init_script(
            "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
            % (PLACE, PLACE)
        )
        pg = ctx.new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.goto(served + "/#almanac", wait_until="load")
        pg.wait_for_function(
            "() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'",
            timeout=120_000,
        )
        pg.evaluate("openAlmanacEarth({ target: 'earth' })")
        pg.wait_for_function(
            "() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen && !_ae.fly",
            timeout=READY_MS,
            polling=200,
        )
        yield pg
        br.close()


def _settled(pg, js="() => !_ae.fly"):
    pg.wait_for_function(
        "() => { _ae.dirty = true; _aeKick(); return (%s)(); }" % js,
        timeout=GROUND_MS,
        polling=300,
    )


def _to(pg, preset):
    pg.evaluate("(p) => _aePreset(p)", preset)
    _settled(pg)
