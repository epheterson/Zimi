"""A file of the Almanac that does not come is asked for again, and the page says so when it still does not come.

The 3D view's later files (the ground, the sheets, the far moons) are fetched at the first thing that needs them. A page
left open across a deploy asked for them at its own build's address, the server refused them, and nothing happened: the
tap did nothing, no words, and a promise nobody held was rejected. A server restarting under the page did the same.

Now every such file goes through one loader (almanac.js _almScript, _almScriptsInOrder): a second ask a moment later; then,
with a newer build out, a reload into it at once (what was asked for can never come on this page); otherwise words on
screen. Nothing is left rejected with no one to hear it.

Run: pytest tests/test_almanac_lazy_load_browser.py -v
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from tests.kit_almanac_go_sheet_browser import PORTRAIT  # noqa: E402
from tests.kit_almanac_places_browser import GL_ARGS, library  # noqa: E402,F401  (library is a fixture)

LAZY = "almanac-worldorbits.js"
STAND_FIRST = "almanac-terrain.js"
WORDS = "Couldn't load that"
LOAD_ONE = "(f) => _aeLoadJs(_almAsset('/static/' + f))"


def _page(browser, base):
    """The Almanac open with the 3D view's first files in (not the view itself: nothing here draws)."""
    ctx = browser.new_context(viewport=PORTRAIT, has_touch=True, is_mobile=True, service_workers="block")
    ctx.add_init_script(
        "window.__unheard = []; window.addEventListener('unhandledrejection', function (e) { window.__unheard.push(String(e.reason)); });"
    )
    pg = ctx.new_page()
    pg.goto(base + "/#almanac", wait_until="load")
    pg.wait_for_function("() => typeof _aeLoadJs === 'function' && typeof _aeStandReady === 'function'", timeout=120_000)
    return ctx, pg


def _fail(pg, name, times):
    """The first `times` asks for a file fail at the network; later ones go through. Returns the list of asks."""
    asks = []

    def handle(route):
        asks.append(route.request.url)
        if len(asks) <= times:
            route.abort()
        else:
            route.continue_()

    pg.route("**/" + name + "*", handle)
    return asks


def _said(pg):
    return pg.evaluate("(w) => document.body.innerText.indexOf(w) >= 0", WORDS)


def test_a_file_that_fails_once_comes_at_the_second_ask(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        ctx, pg = _page(br, library)
        asks = _fail(pg, LAZY, 1)
        assert pg.evaluate(LOAD_ONE, LAZY) is True
        assert len(asks) == 2, asks
        assert pg.evaluate("() => typeof _aeWorldOrbitNow === 'function'")
        assert not _said(pg), "a file that came says nothing"
        assert pg.evaluate("() => window.__unheard") == []
        br.close()


def test_a_file_that_never_comes_says_so_and_the_next_ask_tries_again(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        ctx, pg = _page(br, library)
        asks = _fail(pg, LAZY, 2)
        assert pg.evaluate(LOAD_ONE, LAZY) is False
        assert len(asks) == 2, asks
        pg.wait_for_function("(w) => document.body.innerText.indexOf(w) >= 0", arg=WORDS, timeout=10_000)
        assert pg.evaluate(LOAD_ONE, LAZY) is True, "the next ask is a new try"
        assert pg.evaluate("() => window.__unheard") == []
        br.close()


def test_the_grounds_files_come_in_order_at_the_second_ask(library):
    """Stand's files run in order as one scope: all fail (a server restarting), all are asked for again, in order."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        ctx, pg = _page(br, library)
        count = pg.evaluate("() => AE_STAND_SRCS.length")
        names = pg.evaluate("() => AE_STAND_SRCS.map(function (s) { return s.replace(/^.*\\//, '').replace(/\\?.*$/, ''); })")
        seen = []
        for n in names:
            asks = _fail(pg, n, 1)
            seen.append(asks)
        assert pg.evaluate("() => _aeStandReady().then(function () { return _aeStandLoaded; })") is True
        assert all(len(a) == 2 for a in seen), [len(a) for a in seen]
        assert count > 3 and pg.evaluate("() => typeof _aeStandStart === 'function'")
        assert not _said(pg)
        assert pg.evaluate("() => window.__unheard") == []
        br.close()


def test_the_ground_that_never_comes_says_so_with_nothing_left_unheard(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        ctx, pg = _page(br, library)
        asks = _fail(pg, STAND_FIRST, 99)
        # The ways in that nobody waits on (a pinch past the stop, the flight's approach) and one that is waited on.
        got = pg.evaluate(
            """() => { _aeStandReady().catch(function () {}); return _aeStandAt('earth', 10, 10).then(function (ok) { return ok; }); }"""
        )
        assert got is False
        pg.wait_for_function("(w) => document.body.innerText.indexOf(w) >= 0", arg=WORDS, timeout=10_000)
        pg.wait_for_timeout(300)
        assert pg.evaluate("() => window.__unheard") == []
        assert pg.evaluate("() => _aeStandLoaded") is False
        # Each file runs only after the one before it ran: the failed first file was asked for again, and nothing after it ran
        # (a later file run without the names an earlier one declares breaks half way).
        assert len(asks) >= 2, asks
        assert pg.evaluate("() => typeof _aeStandStart") == "undefined"
        br.close()


def test_a_refused_file_on_an_older_page_reloads_into_the_new_build_once(library):
    """The deploy lands under the open page: its lazy file is refused, and it reloads at once, in use or not. The server
    here still renders the old page, so the reload does not help: the second refusal says so and does not reload again."""
    from playwright.sync_api import sync_playwright

    import zimi.http as http

    real = http._asset_version
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        ctx, pg = _page(br, library)
        pg.evaluate("() => { window.__first = true; document.dispatchEvent(new Event('pointerdown')); }")   # the page is in use
        http._asset_version = lambda: "zimi-v9.9.9-next"
        try:
            with pg.expect_navigation(timeout=30_000):
                pg.evaluate("(f) => { _aeLoadJs(_almAsset('/static/' + f)); }", LAZY)
            pg.wait_for_function("() => typeof _aeLoadJs === 'function'", timeout=120_000)
            assert pg.evaluate("() => window.__first") is None, "the page was loaded again"
            assert pg.evaluate("() => sessionStorage.getItem('zimi_update_tried')") == "zimi-v9.9.9-next"
            assert pg.evaluate(LOAD_ONE, LAZY) is False
            pg.wait_for_function("(w) => document.body.innerText.indexOf(w) >= 0", arg=WORDS, timeout=10_000)
            pg.wait_for_timeout(1500)
            assert pg.evaluate("() => typeof _aeLoadJs === 'function' && !window.__first"), "no second reload"
        finally:
            http._asset_version = real
        br.close()
