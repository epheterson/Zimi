"""Zimi's own ZIMs in a real kiwix-serve: the Games, the Almanac and its HD flavour each start with no page error.

The other tests open the own ZIMs through Zimi (and its ?raw=1, which serves only the ZIM's files). Kiwix is what the
community will open them with: its own URLs (/content/<book>/), its viewer (the page in an iframe under Kiwix's bar),
its Random. In 1.15.3 the Almanac broke there and nowhere else (a name its shell never declared). This is that
promise checked against the real server.

kiwix-serve is found at $KIWIX_SERVE or on PATH; without it the test skips, unless ZIMI_REQUIRE_KIWIX_SERVE=1 (CI,
which installs kiwix-tools first), where a missing binary fails.

Run: pytest tests/test_own_zims_kiwix_serve.py -v
"""

import contextlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from browser_slots import WEBGL_ARGS
GL_ARGS = WEBGL_ARGS + ['--disable-accelerated-2d-canvas']
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
PLACE = '{"lat":37.77,"lon":-122.42,"name":"San Francisco"}'
READY_MS = 240_000
MONTH = "2026-11"
RANDOM_TRIES = 12
#: Games pages opened in Kiwix: one of each kind the shelf has (cards, board, a Logic puzzle).
GAME_PAGES = ("solitaire.html", "chess.html", "puzzles/net.html")
#: Errors Kiwix's own viewer throws (kiwix-tools 3.8.2), never a book's page: it names its iframe's onload handler
#: before its script defines it ("on_content_load is not defined" on a fast frame load), and reads the framed page's
#: body for its scroll position before the frame has one ("Cannot read properties of null (reading 'scrollTop')").
#: Either can happen on any viewer load, so every viewer step drops both, and only those.
VIEWER_ERRORS = ("on_content_load is not defined", "(reading 'scrollTop')")


def _not_viewer(errors):
    """The page errors that are not Kiwix's viewer's own (VIEWER_ERRORS)."""
    return [e for e in errors if not any(v in e for v in VIEWER_ERRORS)]


def _kiwix_serve():
    path = os.environ.get("KIWIX_SERVE") or shutil.which("kiwix-serve")
    if path and os.access(path, os.X_OK):
        return path
    if os.environ.get("ZIMI_REQUIRE_KIWIX_SERVE") == "1":
        pytest.fail("kiwix-serve is required here and was not found")
    pytest.skip("kiwix-serve is not installed (set KIWIX_SERVE)")


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def _kiwix_serving(binary, zims):
    """kiwix-serve over every .zim in `zims`: yields its base address, stops it afterwards."""
    port = _free_port()
    proc = subprocess.Popen(
        [binary, "--address=127.0.0.1", "--port=%d" % port]
        + sorted(str(p) for p in zims.glob("*.zim")),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    base = "http://127.0.0.1:%d" % port
    deadline = time.time() + 30
    while True:
        try:
            urllib.request.urlopen(base + "/catalog/v2/entries", timeout=2).read()
            break
        except OSError:
            if proc.poll() is not None or time.time() > deadline:
                proc.kill()
                pytest.fail(
                    "kiwix-serve did not start: %s"
                    % proc.stderr.read().decode(errors="replace")[-500:]
                )
            time.sleep(0.2)
    try:
        yield base
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@pytest.fixture(scope="module")
def kiwix(tmp_path_factory):
    """kiwix-serve over the three own ZIMs as a release builds them: {base, books: {kind: book name}}."""
    binary = _kiwix_serve()
    from zimi import ownzims
    from tests.kit_almanac_hd_browser import _build_hd

    import build_almanac_maxi

    tmp = tmp_path_factory.mktemp("kiwix_own")
    zims = tmp / "zims"
    zims.mkdir()
    own = {o.name: o for o in ownzims.OWN}
    books = {
        "games": "zimi_games_%s" % MONTH,
        "almanac": "zimi_almanac_%s" % MONTH,
        "maxi": build_almanac_maxi.FILE_FMT[:-4] % MONTH,
    }
    # ZIMI_KIWIX_TEST_FILES=games=<path>,almanac=<path>: the files a release (or an openZIM request) ships, as they are,
    # instead of fresh builds; the HD flavour's tests skip then.
    given = dict(
        kv.split("=", 1)
        for kv in os.environ.get("ZIMI_KIWIX_TEST_FILES", "").split(",")
        if "=" in kv
    )
    if given:
        books = {}
        for kind, path in given.items():
            books[kind] = os.path.basename(path)[: -len(".zim")]
            shutil.copyfile(path, str(zims / os.path.basename(path)))
    else:
        ownzims.write_zim(own["zimi_games"], str(zims / (books["games"] + ".zim")))
        ownzims.write_zim(own["zimi_almanac"], str(zims / (books["almanac"] + ".zim")))
        _build_hd(str(tmp / "stage"), str(tmp / "tiles.zim"))
        build_almanac_maxi.build(str(tmp / "tiles.zim"), str(zims), month=MONTH)
    with _kiwix_serving(binary, zims) as base:
        yield {"base": base, "books": books}


@pytest.fixture(scope="module")
def browser():
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        yield br
        br.close()


def _page(browser):
    ctx = browser.new_context(
        viewport=VIEW,
        device_scale_factor=2,
        has_touch=True,
        is_mobile=True,
        service_workers="block",
    )
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); } catch (e) {}" % PLACE
    )
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    return ctx, pg, errors


def _content_frame(pg, book):
    """The viewer's iframe once it holds the book's page."""
    deadline = time.time() + 60
    while time.time() < deadline:
        for f in pg.frames:
            if "/content/%s/" % book in f.url:
                return f
        pg.wait_for_timeout(200)
    raise AssertionError(
        "the viewer never loaded %s: %s" % (book, [f.url for f in pg.frames])
    )


@pytest.mark.parametrize("kind", ["almanac", "maxi"])
def test_the_almanac_starts_in_kiwix_and_its_3d_view_opens(browser, kiwix, kind):
    if kind not in kiwix["books"]:
        pytest.skip("no %s file among ZIMI_KIWIX_TEST_FILES" % kind)
    book = kiwix["books"][kind]
    ctx, pg, errors = _page(browser)
    reqs = []
    pg.on("request", lambda r: reqs.append(r.url))
    try:
        # As a person opens it: Kiwix's viewer, the page in its iframe.
        pg.goto(kiwix["base"] + "/viewer#" + book, wait_until="load")
        fr = _content_frame(pg, book)
        fr.wait_for_function(
            "() => typeof openAlmanacEarth === 'function'", timeout=120_000
        )
        # The page itself is drawn: the Moon's card and the month.
        fr.wait_for_function(
            "() => !!document.querySelector('#almanac-head') && document.body.innerText.trim().length > 200",
            timeout=120_000,
        )
        fr.evaluate("openAlmanacEarth({ target: 'earth' })")
        fr.wait_for_function(
            "() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen",
            timeout=READY_MS,
            polling=200,
        )
        if kind == "maxi":
            # The sharp tiles come from the book itself, through Kiwix's own URLs.
            fr.wait_for_function(
                "() => { _ae.dirty = true; _aeKick(); return !!_ae.gl.hd; }",
                timeout=60_000,
                polling=250,
            )
        else:
            fr.wait_for_timeout(2000)
            assert fr.evaluate("_ae.gl.hd") is None
        # Nothing of the page went outside the book (a stray absolute /static/ is a 404 in Kiwix).
        stray = [
            u
            for u in reqs
            if u.startswith(kiwix["base"])
            and "/content/%s/" % book not in u
            and u != "%s/content/%s" % (kiwix["base"], book)
            and "/raw/%s/meta/" % book not in u
            and "/skin/" not in u
            and "/viewer" not in u
            and "/catalog/" not in u
            and "/search" not in u
            and "/random" not in u
        ]
        assert not stray, stray[:5]
        assert _not_viewer(errors) == [], errors
    finally:
        ctx.close()


def test_the_games_shelf_and_a_game_of_each_kind_start_in_kiwix(browser, kiwix):
    if "games" not in kiwix["books"]:
        pytest.skip("no games file among ZIMI_KIWIX_TEST_FILES")
    book = kiwix["books"]["games"]
    with open(
        os.path.join(ROOT, "zimi", "builtin", "games", "games.json"), encoding="utf-8"
    ) as f:
        shelf = json.load(f)
    ctx, pg, errors = _page(browser)
    try:
        pg.goto(kiwix["base"] + "/viewer#" + book, wait_until="load")
        fr = _content_frame(pg, book)
        # Every game on the shelf is a link on the page. Kiwix's viewer rewrites a book's links to its own
        # "/viewer#<book>/<path>" (kiwix-tools 3.8), so a link counts by the path after the book's name.
        want = sorted({g["path"] for g in shelf})
        fr.wait_for_function(
            "([want, book]) => { var cut = '/viewer#' + book + '/'; var have = new Set(Array.from(document.querySelectorAll('a[href]'), a => { var h = a.getAttribute('href'); return h.indexOf(cut) === 0 ? h.slice(cut.length) : h; })); return want.every(p => have.has(p)); }",
            arg=[want, book],
            timeout=60_000,
        )
        # Only the viewer step drops the viewer's own errors; every game page below is opened bare, on its own.
        assert _not_viewer(errors) == [], errors
        del errors[:]
        for page in GAME_PAGES:
            pg.goto(kiwix["base"] + "/content/%s/%s" % (book, page), wait_until="load")
            pg.wait_for_timeout(1500)
            assert pg.evaluate("document.body.innerText.trim().length") > 0, page
            assert errors == [], (page, errors)
    finally:
        ctx.close()


@pytest.mark.parametrize("kind", ["games", "almanac", "maxi"])
def test_kiwix_random_lands_on_a_front_article(kiwix, kind):
    """Random in Kiwix lands on what zimi.txt's Articles names: a game or the Almanac, never a licence or a tile."""
    if kind not in kiwix["books"]:
        pytest.skip("no %s file among ZIMI_KIWIX_TEST_FILES" % kind)
    book = kiwix["books"][kind]
    seen = set()
    for _ in range(RANDOM_TRIES):
        with urllib.request.urlopen(
            kiwix["base"] + "/random?content=" + book, timeout=10
        ) as r:
            path = r.geturl().split("/content/%s/" % book, 1)[1].split("?")[0]
        seen.add(path)
    assert all(p.endswith(".html") for p in seen), seen
    assert not [
        p for p in seen if p in ("about.html", "puzzles.html") or p.startswith("hd/")
    ], seen
    if kind != "games":
        assert seen == {"index.html"}, seen


@pytest.fixture(scope="module")
def kiwix_games(tmp_path_factory):
    """kiwix-serve over the Games ZIM alone, built fresh (or the ZIMI_KIWIX_TEST_FILES games file): {base, book}."""
    binary = _kiwix_serve()
    from zimi import ownzims

    zims = tmp_path_factory.mktemp("kiwix_games")
    given = dict(
        kv.split("=", 1)
        for kv in os.environ.get("ZIMI_KIWIX_TEST_FILES", "").split(",")
        if "=" in kv
    )
    if "games" in given:
        book = os.path.basename(given["games"])[: -len(".zim")]
        shutil.copyfile(given["games"], str(zims / (book + ".zim")))
    else:
        book = "zimi_games_%s" % MONTH
        own = {o.name: o for o in ownzims.OWN}
        ownzims.write_zim(own["zimi_games"], str(zims / (book + ".zim")))
    with _kiwix_serving(binary, zims) as base:
        yield {"base": base, "book": book}


#: How far the framed page's bottom edge is from the window's bottom, and whether the viewer's toolbar is out of the way.
FRAME_GAP = """() => { const f = document.getElementById('content_iframe'), bar = document.getElementById('kiwixtoolbar');
  const vv = window.visualViewport ? window.visualViewport.height : window.innerHeight;
  return { gap: Math.round(vv - f.getBoundingClientRect().bottom), hidden: bar.style.position === 'fixed' }; }"""


def test_a_game_fills_the_height_under_kiwix_viewer_toolbar(browser, kiwix_games):
    """kiwix-serve's viewer sizes the frame to the window minus the toolbar and 4px, and slides the toolbar away without sizing the
    frame again once the page inside scrolls: a white strip under a table that fills the screen (Blackjack's felt). The page keeps
    the frame to the bottom of the window, toolbar shown or gone."""
    book = kiwix_games["book"]
    ctx, pg, errors = _page(browser)
    try:
        pg.goto(kiwix_games["base"] + "/viewer#%s/blackjack.html" % book, wait_until="load")
        fr = _content_frame(pg, book)
        fr.wait_for_function("() => document.documentElement.classList.contains('gs-ready')", timeout=60_000)
        pg.wait_for_function("() => document.getElementById('content_iframe').style.height !== ''", timeout=10_000)
        assert pg.evaluate(FRAME_GAP)["gap"] == 0
        # The shelf scrolls: the viewer takes its toolbar away, and the frame still reaches the bottom.
        pg.goto(kiwix_games["base"] + "/viewer#%s/index.html" % book, wait_until="load")
        fr = _content_frame(pg, book)
        fr.wait_for_function("() => document.documentElement.classList.contains('gs-js')", timeout=60_000)
        # (The shelf has to be tall enough to scroll that far: its rows are drawn after the script is ready, later on a slow runner.)
        fr.wait_for_function("() => document.documentElement.scrollHeight > innerHeight + 400", timeout=60_000)
        fr.evaluate("() => window.scrollTo(0, 400)")
        pg.wait_for_function("() => document.getElementById('kiwixtoolbar').style.position === 'fixed'", timeout=30_000)
        pg.wait_for_function("(js) => (%s)().gap === 0" % FRAME_GAP.strip(), timeout=10_000)
        assert pg.evaluate(FRAME_GAP) == {"gap": 0, "hidden": True}
        assert _not_viewer(errors) == [], errors
    finally:
        ctx.close()
