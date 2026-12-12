"""Shared by the modules that build on almanac debug3d browser: what they take from it lives here, so no test module imports another."""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_fly_browser import GL_ARGS, PLACE, READY_MS, VIEW, served  # noqa: E402,F401


def _open(pw, served, query):
    br = pw.chromium.launch(args=GL_ARGS)
    ctx = br.new_context(viewport=VIEW, device_scale_factor=1, has_touch=True, is_mobile=True, service_workers="block")
    ctx.add_init_script("try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}" % (PLACE, PLACE))
    pg = ctx.new_page()
    requested = []
    pg.on("request", lambda r: requested.append(r.url))
    pg.goto(served + "/" + query + "#almanac", wait_until="load")
    pg.wait_for_function("() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'", timeout=READY_MS)
    pg.evaluate("openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=READY_MS, polling=200)
    return br, pg, requested
