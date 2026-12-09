"""Shared by the modules that build on almanac ux3d browser: what they take from it lives here, so no test module imports another."""

import os
import sys
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from tests.kit_almanac_places_browser import (
    GL_ARGS,
    READY_MS,
    no_map,
)  # noqa: E402,F401  (no_map is a fixture)
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
LA = '{"lat":34.05,"lon":-118.24,"name":"Los Angeles"}'


def _open(browser, base, view=VIEW, dpr=2, routes=(), still=False):
    ctx = browser.new_context(
        reduced_motion="reduce" if still else "no-preference",
        viewport=view,
        device_scale_factor=dpr,
        has_touch=True,
        is_mobile=True,
        service_workers="block",
    )
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); localStorage.setItem('zimi_cap', 'full'); } catch (e) {}"
        % LA
    )
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    for pattern, handler in routes:
        pg.route(pattern, handler)
    pg.goto(base + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'",
        timeout=120_000,
    )
    return ctx, pg


def _open_3d(pg):
    pg.evaluate("openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function(
        "() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen && !_ae.fly",
        timeout=READY_MS,
        polling=200,
    )


def _three_d(no_map, still):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg = _open(br, no_map, still=still)
            _open_3d(pg)
            yield pg
        finally:
            br.close()


@pytest.fixture
def three_d(no_map):
    yield from _three_d(no_map, False)


@pytest.fixture
def three_d_still(no_map):
    """The same page with reduced motion on: every move lands at once, so a test of where things stand reaches the ground in seconds."""
    yield from _three_d(no_map, True)
