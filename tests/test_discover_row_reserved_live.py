"""Home's Discover row holds its final height from the first paint, so nothing under it moves while the cards load.

The row used to start empty and grow as the cards arrived, pushing the whole page down. Now Home draws placeholder
cards at the real cards' size, and the real cards replace them in place. This samples every frame of a cold load (the
cards' requests held, so the placeholders are seen for certain), a Home redrawn while they are still out, the cards'
arrival, and a warm load from the day's cache, on an emulated iPhone and on a desktop with a mouse, and fails if the
row's height or the top of what comes after it changes by more than a pixel, or if a real card does not fit its height.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_discover_row_reserved_live.py -v
"""

import json
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import zimi.renderer as renderer  # noqa: E402
import zimi.server as srv  # noqa: E402
from tests.kit_home_apps_live import HOME  # noqa: E402

# One entry per frame in which the row's height or the place of what follows it changed.
RECORD = r"""
(() => { const T = window.__dr = []; let last = '';
 function snap() { const r = document.getElementById('discover-row'); if (!r) return;
  let n = r.nextElementSibling; while (n && !n.offsetHeight) n = n.nextElementSibling;
  const rb = r.getBoundingClientRect();
  const o = { h: Math.round(rb.height * 10) / 10, below: n ? Math.round((n.getBoundingClientRect().top - rb.top) * 10) / 10 : null,
    loading: !!r.querySelector('.dc-loading'), cards: r.querySelectorAll('.discover-card').length };
  const k = JSON.stringify(o); if (k !== last) { last = k; T.push(o); } }
 function loop() { snap(); requestAnimationFrame(loop); }
 document.addEventListener('DOMContentLoaded', () => requestAnimationFrame(loop));
})();
"""

CONTEXTS = {
    "phone": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2),
    "desktop": dict(viewport={"width": 1280, "height": 800}),
}

# What /random answers for each source: a quote, an On this day with its event, and plain cards with long words, so
# the tallest kinds of card are all in the row.
LONG = "An unusually long title that needs both of its two lines and then some more words to be cut off at the end"
CARDS = {
    "wikiquote": {"path": "A/Q", "title": "Someone", "blurb": " ".join(["A quote that runs on for a while."] * 8), "attribution": "Someone"},
    "wikipedia": {"path": "A/W", "title": LONG, "blurb": LONG, "event_text": LONG, "event_year": 1969},
    "xkcd": {"path": "A/X", "title": LONG, "blurb": LONG, "thumbnail": "/no-such-thumb.png"},
}


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    from conftest_zim import build_fixture_zim

    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("discoverrow")
    zdir, data = tmp / "zims", tmp / "data"
    zdir.mkdir()
    data.mkdir()
    for n in ("wikipedia_en", "wikiquote_en_all_maxi", "xkcd_en_all", "devdocs_en_python"):
        build_fixture_zim(str(zdir / (n + "_2026-01.zim")), {"Name": n, "Title": n.title(), "Language": "eng"})
    mp = pytest.MonkeyPatch()
    mp.setenv("ZIMI_APPS", ",".join(srv.APP_NAMES))
    mp.setattr(srv, "ZIM_DIR", str(zdir))
    mp.setattr(srv, "ZIMI_DATA_DIR", str(data))
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/" % httpd.server_address[1]
    httpd.shutdown()
    mp.undo()


def _answer(route):
    zim = route.request.url.split("zim=", 1)[1].split("&", 1)[0]
    card = next((c for k, c in CARDS.items() if zim.startswith(k)), None)
    route.fulfill(status=200 if card else 404, content_type="application/json", body=json.dumps(card or {"error": "none"}))


def _stable(frames, what):
    hs = sorted({f["h"] for f in frames})
    belows = sorted({f["below"] for f in frames if f["below"] is not None})
    assert hs and hs[-1] - hs[0] <= 1, ("%s: the row's height changed" % what, frames)
    assert not belows or belows[-1] - belows[0] <= 1, ("%s: what follows the row moved" % what, frames)
    return hs[0]


@pytest.mark.parametrize("kind", sorted(CONTEXTS))
def test_the_discover_row_keeps_its_height_from_the_first_paint(served, kind):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            ctx = br.new_context(color_scheme="dark", service_workers="block", **CONTEXTS[kind])
            ctx.add_init_script(RECORD)
            # One handler for the whole test: it holds each request until the cards are let in, then answers it once.
            # (Swapping handlers with unroute lets the held requests fall through, and answering them again fails.)
            held, gate = [], {"open": False}

            def _hold(route):
                if gate["open"]:
                    _answer(route)
                else:
                    held.append(route)

            ctx.route("**/random?*", _hold)
            pg = ctx.new_page()
            pg.goto(served, wait_until="commit")
            pg.wait_for_function(HOME, timeout=60000)
            pg.wait_for_function("() => document.querySelector('#discover-row .dc-loading')", timeout=15000)
            pg.wait_for_timeout(300)
            assert held, "Discover asked for no cards: the fixture library feeds no slot"
            # Home drawn again while the cards are still out: the row stays as it was (it once drew empty).
            pg.evaluate("() => renderHome()")
            pg.wait_for_timeout(300)
            assert pg.evaluate("() => document.querySelectorAll('#discover-row .discover-card').length") > 0
            first = pg.evaluate("window.__dr")
            assert first[0]["h"] > 0 and first[0]["loading"], first[0]
            # Now the cards.
            gate["open"] = True
            while held:
                _answer(held.pop(0))
            pg.wait_for_function("() => !document.querySelector('#discover-row .dc-loading')", timeout=20000)
            pg.wait_for_timeout(800)
            frames = pg.evaluate("window.__dr")
            assert not frames[-1]["loading"] and frames[-1]["cards"] >= 2, frames[-1]
            cold = _stable(frames, "cold load")
            # Every real card holds what it shows: the fixed height does not cut a card off.
            over = pg.evaluate(
                "() => [...document.querySelectorAll('#discover-row .discover-card')]"
                ".filter(c => c.scrollHeight > c.clientHeight + 1).map(c => c.className + ' ' + c.scrollHeight + '>' + c.clientHeight)"
            )
            assert not over, over
            # A second visit draws from the day's cache: the same height again, from its first frame.
            pg2 = ctx.new_page()
            pg2.goto(served, wait_until="commit")
            pg2.wait_for_function(HOME, timeout=60000)
            pg2.wait_for_timeout(800)
            warm = _stable(pg2.evaluate("window.__dr"), "warm load")
            assert abs(warm - cold) <= 1, (cold, warm)
        finally:
            br.close()


def test_the_placeholders_do_not_shimmer_under_reduced_motion(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            ctx = br.new_context(reduced_motion="reduce", service_workers="block", **CONTEXTS["phone"])
            ctx.route("**/random?*", lambda route: None)  # held for good: the placeholders stay
            pg = ctx.new_page()
            pg.goto(served)
            pg.wait_for_function(HOME, timeout=60000)
            pg.wait_for_selector("#discover-row .dc-skel", state="attached", timeout=15000)
            assert pg.evaluate("() => getComputedStyle(document.querySelector('#discover-row .dc-skel')).animationName") == "none"
        finally:
            br.close()
