"""Shared by the modules that build on almanac go sheet browser: what they take from it lives here, so no test module imports another."""

import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from tests.kit_almanac_places_browser import (  # noqa: E402,F401  (library is a fixture)
    GL_ARGS,
    PLACE,
    READY_MS,
    _landed,
    _rows,
    library,
)
from tests.phonekit import PHONE_VIEW as PORTRAIT  # noqa: E402
LANDSCAPE = {"width": 844, "height": 390}
# A visualViewport that follows the window until __kb(px) says a keyboard covers that much of its foot.
KEYBOARD_STAND_IN = """
(function () {
  var t = new EventTarget(), covered = 0, o = { offsetTop: 0, offsetLeft: 0, pageTop: 0, pageLeft: 0, scale: 1 };
  var f = { addEventListener: t.addEventListener.bind(t), removeEventListener: t.removeEventListener.bind(t), dispatchEvent: t.dispatchEvent.bind(t) };
  Object.keys(o).forEach(function (k) { Object.defineProperty(f, k, { get: function () { return o[k]; } }); });
  Object.defineProperty(f, 'width', { get: function () { return innerWidth; } });
  Object.defineProperty(f, 'height', { get: function () { return innerHeight - covered; } });
  Object.defineProperty(window, 'visualViewport', { value: f, configurable: true });
  window.__kb = function (px) { covered = px; t.dispatchEvent(new Event('resize')); };
})();
"""


def _open(browser, base, view, scheme="light", maps=True, requests=None, lang=None, theme=None):
    ctx = browser.new_context(
        viewport=view,
        device_scale_factor=2,
        has_touch=True,
        is_mobile=True,
        service_workers="block",
        color_scheme=scheme,
    )
    ctx.add_init_script(KEYBOARD_STAND_IN)
    if requests is not None:
        ctx.on("request", lambda r: requests.append(r.url))
    if lang:
        ctx.add_init_script('try { localStorage.setItem("zimi_ui_lang", %r); } catch (e) {}' % lang)
    if theme:  # the app's own theme (auto, dark, light, red), apart from the browser's colour scheme
        ctx.add_init_script('try { localStorage.setItem("zimi_app_theme", %r); } catch (e) {}' % theme)
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); sessionStorage.setItem('zimi_almanac_location', %r); } catch (e) {}"
        % (PLACE, PLACE)
    )
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(base + "/#almanac", wait_until="load")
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
    return ctx, pg, errors
