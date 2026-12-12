"""One page never runs the 3D view's files of two builds, and one part of a frame that throws never freezes the view.

A phone kept a page of an older build open across a deploy. Its 3D view (almanac-earth.js) was the old build's, kept in its caches
at the old build's address, and every file it fetched later was the new build's, answered by the server under the OLD address
(the server ignored the key) and kept there. The old view then called into new lazy files and the other way round, threw on
every frame, and the view froze.

Now: an Almanac script or stylesheet asked for at the key of another build is refused (409, never stored), so a page of an older
build finds its later files missing and reloads into the new build instead of running the two together. A frame whose parts
throw goes on drawing.

Run: pytest tests/test_almanac_build_skew_browser.py -v
"""

import os
import sys
import urllib.error
import urllib.request

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from tests.kit_almanac_go_sheet_browser import PORTRAIT, _open  # noqa: E402
from tests.kit_almanac_places_browser import GL_ARGS, library  # noqa: E402,F401  (library is a fixture)

LAZY = "/static/almanac-worldorbits.js"
EARTH = "/static/almanac-earth.js"
STALE_KEY = "zimi-v1.0.0-00000000"
NEXT_BUILD = "zimi-v9.9.9-next"


def _get(base, path):
    try:
        with urllib.request.urlopen(base + path) as r:
            return r.status, r.headers.get("Cache-Control"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Cache-Control"), b""


def test_an_almanac_file_at_another_builds_key_is_refused_and_never_stored(library):
    import zimi.http as http

    build, own = http._asset_version(), http._static_hash("almanac-earth.js")
    for path in (LAZY, EARTH, "/static/almanac.css"):
        code, cache, _ = _get(library, path + "?v=" + STALE_KEY)
        assert code == 409 and cache == "no-store", (path, code, cache)
        assert _get(library, path + "?v=" + build)[0] == 200, path
        assert _get(library, path)[0] == 200, path
    assert _get(library, EARTH + "?v=" + own)[0] == 200
    assert _get(library, EARTH + "?v=deadbeef")[0] == 409
    # A key that is a plain number is an old address kept by a page, and what is not the Almanac's is left alone.
    assert _get(library, EARTH + "?v=45")[0] == 200
    assert _get(library, "/static/app.css?v=" + STALE_KEY)[0] == 200


def test_a_page_of_an_older_build_does_not_get_the_new_builds_lazy_file(library):
    """A real worker in charge; the deploy lands under the open page (the server's build changes)."""
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    import zimi.http as http

    real = http._asset_version
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        ctx = br.new_context(viewport=PORTRAIT)
        pg = ctx.new_page()
        pg.goto(library + "/", wait_until="load")
        pg.wait_for_function("() => !!navigator.serviceWorker.controller || true", timeout=30_000)
        pg.wait_for_function("() => typeof _almAsset === 'function' && !!(window.__ZIMI_CONFIG || {}).build")
        pg.evaluate("() => { window.__olderPage = true; }")
        http._asset_version = lambda: NEXT_BUILD
        try:
            try:
                ran = pg.evaluate(
                    """(src) => new Promise(function (resolve) {
                      var el = document.createElement('script');
                      el.src = _almAsset(src);
                      el.onload = function () { resolve(typeof _aeWorldOrbitNow === 'function'); };
                      el.onerror = function () { resolve(false); };
                      document.head.appendChild(el);
                    })""",
                    LAZY,
                )
            except PlaywrightError as e:
                # The page heard of the new build (the refused file, or the live stream's tick) and reloaded into it
                # before the script's error came back: the other right answer (the old page ran nothing of it).
                if "context was destroyed" not in str(e):
                    raise
                ran = False
            # The caches belong to the origin, not the page, so any page of it can read them; a reloaded page (its HTML
            # still names this process's build, so it may hear the new one and reload once more) is read once it is up.
            for _ in range(5):
                try:
                    pg.wait_for_function("() => typeof caches === 'object' && document.readyState === 'complete'", timeout=30_000)
                    kept = pg.evaluate(
                        """async () => { for (const k of await caches.keys()) for (const r of await (await caches.open(k)).keys())
                          if (r.url.indexOf('almanac-worldorbits.js?v=zimi-v') > 0 && r.url.indexOf('9.9.9') < 0) return r.url; return ''; }"""
                    )
                    break
                except PlaywrightError as e:
                    if "context was destroyed" not in str(e):
                        raise
            else:
                raise AssertionError("the page kept reloading")
        finally:
            http._asset_version = real
        br.close()
    assert ran is False, "the old page ran the new build's lazy file under its own key"
    assert not kept, "and it was kept at the old key: %s" % kept


def test_a_part_of_a_frame_that_throws_does_not_stop_the_frames(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        ctx, pg, errors = _open(br, library, PORTRAIT)
        messages = []
        pg.on("console", lambda m: messages.append(m.text) if m.type == "error" else None)
        pg.evaluate(
            """() => { window.__draws = 0; var d = _aeDraw;
              _aeDraw = function () { window.__draws++; return d.apply(this, arguments); };
              _aeStepKeyTurn = function () { throw new Error('keyturn broke'); };
              _aeRedraw(); }"""
        )
        pg.wait_for_function("() => window.__draws > 20", timeout=30_000)
        after = pg.evaluate("() => window.__draws")
        pg.wait_for_timeout(500)
        assert pg.evaluate("() => window.__draws") > after, "frames kept coming after the throw"
        br.close()
    assert not [e for e in errors if "keyturn" in e], "the throw did not leave the frame: %s" % errors
    assert len([m for m in messages if "keyturn broke" in m]) == 1, "told once: %s" % messages


def test_a_probe_table_without_places_reads_as_nowhere(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        ctx, pg, errors = _open(br, library, PORTRAIT)
        got = pg.evaluate(
            "() => [_aeTrackAt({ jd0: 0, jd1: 9e9, s: [] }, 100), _aeTrackAt({ jd0: 0, jd1: 9e9 }, 100), _aeTrackAt({ jd0: 0, jd1: 9e9, s: [[0, 0,0,0, 0,0,0]] }, 100)]"
        )
        assert got == [None, None, None], got
        br.close()


def test_go_to_io_works_without_the_probe_function(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        ctx, pg, errors = _open(br, library, PORTRAIT)
        pg.evaluate("() => { window._aeAddProbe = undefined; }")
        pg.evaluate("() => { _aeGoPick('io'); }")
        pg.wait_for_function("() => _ae.target === 'io' || _ae.preset === 'io'", timeout=30_000)
        pg.wait_for_timeout(1500)
        assert pg.evaluate("() => _ae.target === 'io' || _ae.preset === 'io'")
        assert not errors, errors
        br.close()
