"""A GPU that keeps taking the context back sets the 3D view aside: the plain line stands over a still Earth, and none of the live scene's names (a world's
landmark labels) float over it.

Run: pytest tests/test_almanac_context_lost_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_fly_browser import GL_ARGS, PLACE, READY_MS, VIEW, served  # noqa: E402,F401

LOSE = """() => { const c = document.getElementById('ae-canvas'), gl = c.getContext('webgl2') || c.getContext('webgl'); window.__ext = gl.getExtension('WEBGL_lose_context'); window.__ext.loseContext(); }"""


def test_a_view_set_aside_after_repeated_context_loss_shows_no_scene_names(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx = br.new_context(viewport=VIEW, device_scale_factor=1, has_touch=True, is_mobile=True, service_workers="block")
            ctx.add_init_script("try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}" % (PLACE, PLACE))
            pg = ctx.new_page()
            pg.goto(served + "/#almanac", wait_until="load")
            pg.wait_for_function("() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'", timeout=READY_MS)
            pg.evaluate("openAlmanacEarth({ target: 'moon' })")
            pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=READY_MS, polling=200)
            pg.evaluate("_aePreset('moon')")
            pg.wait_for_function("() => !_ae.fly && _ae.target === 'moon'", timeout=READY_MS, polling=500)
            pg.evaluate("() => document.getElementById('ae-lm-btn').click()")   # the landmark names are on
            pg.wait_for_function("() => document.querySelectorAll('#ae-lms .ae-lm').length > 0", timeout=60_000, polling=300)
            for _ in range(3):
                pg.evaluate(LOSE)
                pg.wait_for_timeout(500)
                pg.evaluate("() => { try { window.__ext.restoreContext(); } catch (e) {} }")
                pg.wait_for_timeout(6000)
            pg.wait_for_function("() => !!_ae.capStatic", timeout=60_000, polling=300)
            shown = pg.evaluate(
                "() => ['ae-lms', 'ae-labels'].map(i => { const e = document.getElementById(i); return [i, !!e && getComputedStyle(e).display !== 'none']; })"
            )
            assert shown == [["ae-lms", False], ["ae-labels", False]], shown
        finally:
            br.close()
