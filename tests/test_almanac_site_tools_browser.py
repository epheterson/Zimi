"""The landing site's tools, driven with real clicks (Apollo 11 on the Moon, a phone-sized touch screen).

Directions must open every time it is asked for: from the drive menu after a drive, and from the compass on foot afterwards (the drive's file
has loaded by then, and a loader that only acts on its first ask left both dead). On foot after "Walk around" the rover is waiting, so the
one way back to it is "Get back in", not a second rover button. The directions list is nearest first and short; the strip, the pill and the
list speak one unit system; a vehicle at rest reads "0", and a menu a tap opened draws no keyboard focus ring.

Run: pytest tests/test_almanac_site_tools_browser.py -v -p no:randomly
"""

import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from browser_slots import WEBGL_ARGS

from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
from tests.phonekit import phone_args  # noqa: E402

# Local gate: a site's tools after a drive and on foot.
pytestmark = pytest.mark.local_gate
READY_MS = 300_000
SHOWN = 8  # the directions list opens on this many places


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi.http import ZimHandler
    from playwright.sync_api import sync_playwright

    tmp = tmp_path_factory.mktemp("sitetools")
    (tmp / "zims").mkdir()
    (tmp / "data").mkdir()
    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    httpd = None
    try:
        srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(tmp / "zims"), str(tmp / "data")
        srv.load_cache(force=True)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        with sync_playwright() as p:
            browser = p.chromium.launch(args=WEBGL_ARGS)
            try:
                ctx = browser.new_context(**phone_args(VIEW), service_workers="block")
                pg = ctx.new_page()
                pg.goto("http://127.0.0.1:%d/#almanac" % httpd.server_address[1], wait_until="load")
                pg.wait_for_function("() => typeof openAlmanacEarth === 'function'", timeout=120_000)
                pg.evaluate("openAlmanacEarth({ target: 'earth' })")
                pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=READY_MS, polling=200)
                pg.evaluate("() => new Promise((ok) => { _aePreset('moon'); _aeWhenSites(() => setTimeout(ok, 300)); })")
                pg.evaluate("() => _aeSiteVisit('moon', _aeLm.moon.filter((r) => r[0] === 'Apollo 11')[0], true)")
                pg.wait_for_function("() => _ae.site && _ae.site.rover && _ae.site.fr && typeof _asDirOpen === 'function'", timeout=READY_MS, polling=100)
                yield pg
            finally:
                browser.close()
    finally:
        if httpd:
            httpd.shutdown()
            httpd.server_close()
        srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old


def _list_open(pg):
    return pg.evaluate("() => { var l = document.getElementById('as-dirlist'); return !!l && !l.hidden && l.querySelectorAll('button[data-dir]').length; }")


def _tap_menu_item(pg, sel):
    pg.tap("#as-menu-btn")
    pg.wait_for_function("() => !document.getElementById('as-menu').hidden", timeout=5_000)
    pg.tap(sel)


def _close_list(pg):
    pg.evaluate("() => { var l = document.getElementById('as-dirlist'); if (l) l.hidden = true; }")


def _in_the_rover(pg):
    """The site entered afresh with the rover under the visitor: the state every test starts from, whatever ran before it."""
    pg.evaluate("() => _aeSiteVisit('moon', _aeLm.moon.filter((r) => r[0] === 'Apollo 11')[0], true)")
    pg.wait_for_function("() => _ae.site && _ae.site.rover && _ae.site.fr && _ae.site.drive && typeof _asDirOpen === 'function'", timeout=READY_MS, polling=100)
    _landed(pg)


def _landed(pg):
    """The arrival's drop is over: until then the site's tools are put away (as-wait), and on a slow frame rate the drop takes a while."""
    pg.wait_for_function("() => _ae.site && _ae.site.phase === 'stand' && _ae.site.placed && !document.querySelector('.as-hud.as-wait')", timeout=READY_MS, polling=200)


def _walk(pg):
    """ "Walk around" from the drive menu, then the drone's way down to the ground: the compass's directions button is an on-foot control."""
    _tap_menu_item(pg, '#as-menu [data-as-go="walk"]')
    pg.wait_for_function("() => _ae.site.eye && _ae.site.eye.on && !_ae.site.drive", timeout=30_000)
    pg.wait_for_function("() => _aeHostFootOn(_ae.site)", timeout=READY_MS, polling=200)
    _landed(pg)


def _on_foot(pg):
    """The same entry, then "Walk around": the visitor on foot with the rover waiting."""
    _in_the_rover(pg)
    _walk(pg)


def test_directions_open_from_the_drive_menu_then_from_the_compass_on_foot(page):
    _in_the_rover(page)
    for _ in range(2):  # the second ask is the one the loader used to drop
        _tap_menu_item(page, '#as-menu [data-as-go="dir"]')
        page.wait_for_function("() => { var l = document.getElementById('as-dirlist'); return l && !l.hidden && l.querySelector('button[data-dir]'); }", timeout=5_000)
        assert _list_open(page) > 0
        _close_list(page)
    _walk(page)
    for _ in range(2):
        page.tap("#as-dirbtn")
        page.wait_for_function("() => { var l = document.getElementById('as-dirlist'); return l && !l.hidden && l.querySelector('button[data-dir]'); }", timeout=5_000)
        assert _list_open(page) > 0
        _close_list(page)


def test_on_foot_the_waiting_rover_has_one_button_not_two(page):
    _on_foot(page)
    s = page.evaluate("() => ({ out: _ae.site.outOf, take: document.getElementById('as-takedrive').hidden, back: document.getElementById('as-eye').hidden, label: document.getElementById('as-eye').title })")
    assert s["out"] and s["take"] and not s["back"], s


def test_the_list_is_nearest_first_and_short(page):
    _on_foot(page)
    page.evaluate("() => { var l = document.getElementById('as-dirlist'); if (l) l.hidden = true; _asDirOpen(_ae.site); }")
    rows = page.evaluate("() => Array.prototype.map.call(document.querySelectorAll('#as-dirlist button[data-dir]'), (b) => b.firstChild.textContent)")
    assert 0 < len(rows) <= SHOWN, rows
    assert page.evaluate("() => !!document.getElementById('as-dirmore')")
    page.tap("#as-dirmore")
    more = page.evaluate("() => Array.prototype.map.call(document.querySelectorAll('#as-dirlist button[data-dir]'), (b) => b.firstChild.textContent)")
    assert len(more) > len(rows) and more[:len(rows)] == rows, (rows, more)
    d = page.evaluate("() => { var st = _ae.site, h = _asDirHere(st); return _asDirRows(st, h).map((r) => r.d); }")
    assert d == sorted(d) and d[0] < d[-1], d[:12]
    _close_list(page)


def test_the_strip_speaks_the_pills_units(page):
    _on_foot(page)
    for imperial, want, bad in ((True, ("ft", "mi"), (" m", "km")), (False, ("m", "km"), ("ft", "mi"))):
        page.evaluate("(v) => { window._impWas = window._impWas || _aeImperial; _aeImperial = () => v; var st = _ae.site; var b = document.getElementById('as-strip'); if (b) b.dataset.k = ''; _asStrip(st); }", imperial)
        texts = page.evaluate("() => Array.prototype.map.call(document.querySelectorAll('#as-strip small'), (s) => s.textContent).filter(Boolean)")
        assert texts, "the strip names distances"
        for t in texts:
            unit = t.split()[-1] if " " in t else t.lstrip("0123456789.,")
            assert unit in want, (imperial, t)
    page.evaluate("() => { _aeImperial = window._impWas; }")


def test_at_rest_the_speed_reads_zero_without_decimals(page):
    _on_foot(page)
    page.evaluate("() => { var st = _ae.site; st.rover.v = 0; st.speedAt = 0; var seen = ''; var was = window._aeHudRead; window._aeHudRead = function (t) { seen = t; }; _asSpeedShow(st); window._aeHudRead = was; window._speedSeen = seen; }")
    seen = page.evaluate("() => window._speedSeen")
    assert seen.startswith("0 ") and "." not in seen.split(" ")[0], seen


def test_a_tap_opened_menu_draws_no_focus_ring_and_a_key_brings_it(page):
    _on_foot(page)
    page.evaluate("() => _asDirSet(_ae.site, null)")
    page.tap("#as-dirbtn")
    page.wait_for_function("() => { var l = document.getElementById('as-dirlist'); return l && !l.hidden && l.querySelector('button'); }", timeout=5_000)
    ring = lambda: page.evaluate("() => { var a = document.activeElement; return a ? getComputedStyle(a).outlineStyle : 'none'; }")
    assert ring() == "none"
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowUp")
    page.evaluate("() => { var b = document.querySelector('#as-dirlist button'); b.blur(); b.focus(); }")
    assert ring() == "solid"
    _close_list(page)


def test_on_foot_no_edge_dots_hang_in_the_sky(page):
    _on_foot(page)
    page.wait_for_function("() => _ae.site.eye && _ae.site.eye.on", timeout=10_000)
    page.evaluate("() => { _asDots(_ae.site); }")
    bad = page.evaluate("""() => { var st = _ae.site, bad = [];
      Array.prototype.forEach.call(document.querySelectorAll('#as-dots i'), (i) => {
        if (i.style.display === 'none' || !i._part) return;
        var sc = _asPartScreen(st, i._part);
        if (!(sc.front && sc.x > 0 && sc.x < _ae.w && sc.y > 0 && sc.y < _ae.h)) bad.push(i.title);
      });
      return bad; }""")
    assert bad == [], bad


def test_the_site_card_is_whole_beside_the_tools(page):
    _on_foot(page)
    s = page.evaluate("""() => { var i = document.getElementById('ah-info'), lines = Array.prototype.slice.call(i.children);
      return lines.filter((c) => c.textContent).map((c) => [c.scrollWidth > c.clientWidth + 1, c.textContent]); }""")
    assert s and not any(cut for cut, _ in s), s
    ri = page.evaluate("() => document.getElementById('ah-info').getBoundingClientRect().toJSON()")
    rt = page.evaluate("() => document.querySelector('.as-tools-end').getBoundingClientRect().toJSON()")
    assert ri["bottom"] <= rt["top"] + 1 or ri["right"] <= rt["left"], (ri, rt)
