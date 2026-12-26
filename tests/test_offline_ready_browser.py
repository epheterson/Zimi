"""Zimi in a phone's browser is ready offline at any moment, and a deploy never takes away what it had.

A real server (in this process, so a test can deploy a new build: another asset hash, so another worker), the games ZIM
built from the working tree, a real browser with the service worker in charge, the network cut by the browser's offline
mode at a moment the server counts (it sees every keeping request, the worker's included).

1. Keep everything, deploy a new build, cut the network half way through what the deploy sets off, reload: every game
   on the shelf (games.json, all of them) opens and draws its board, the Almanac opens and its 3D view opens.
2. The same with two deploys in a row.
3. Drop Pin offline, with a map round kept from before, plays on its own world outline at once: never a blank frame.
4. Offline, a game this device has not kept says so on its shelf tile and does not open; the offline pill's menu says
   where the games and the Almanac stand.

Each fails on the worker before this one: its activate dropped the games with the old build's cache and fetched them
again, and the cut left the shelf with nothing behind it.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_offline_ready_browser.py -v
     (OFFLINE_READY_ENGINES=chromium,webkit to add WebKit; it is skipped where it is not installed or runs no worker;
      OFFLINE_READY_ALL_GAMES=1 walks all of games.json instead of a dozen of different kinds)
"""

import json
import os
import re
import sys
import threading
import time
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from tests.phonekit import PHONE_VIEW  # noqa: E402

WAIT_MS = 60_000
KEEP_WAIT_S = 240   # the games whole (~1,050 files) and the Almanac's files, kept ahead of time on a fresh profile
CUT_AFTER = 40   # keeping requests the server answers after a deploy before the network goes: part way, never all
GAMES_DIR = os.path.join(ROOT, "zimi", "builtin", "games")
ALL_GAME_PAGES = sorted({g["path"] for g in json.load(open(os.path.join(GAMES_DIR, "games.json"), encoding="utf-8")) if g.get("path")})
# By default a dozen of different kinds (cards, a board with its engine, tiles, a map, a wasm puzzle, a city, an arcade
# canvas, words, pictures, an SVG board, pass-the-phone, a kids' page); OFFLINE_READY_ALL_GAMES=1 walks every game.
SHORT_WALK = ["solitaire.html", "chess.html", "2048.html", "droppin.html", "puzzles/net.html", "zimcity.html", "snake.html",
              "fiveletters.html", "jigsaw.html", "chinesecheckers.html", "bluff.html", "coloring.html"]
GAME_PAGES = ALL_GAME_PAGES if os.environ.get("OFFLINE_READY_ALL_GAMES") == "1" else [p for p in SHORT_WALK if p in ALL_GAME_PAGES]
WALK_PACE_MS = 250   # WebKit allows 100 history entries in 10 s, and each open pushes one
# A game, then the same game once more, alone, with time (a stalled machine, a slow wasm). OFFLINE_READY_AGAIN_MS=0
# skips the second try (a run on older code that is expected to fail everywhere, to prove the test).
DRAWN_MS, DRAWN_AGAIN_MS = 20_000, int(os.environ.get("OFFLINE_READY_AGAIN_MS", "60000"))
ENGINES = [e for e in os.environ.get("OFFLINE_READY_ENGINES", "chromium").split(",") if e]

# What a game drew, read in its frame. Never drawn: the page is not ready (gs-ready), it is Zimi's offline page, or the
# shell's "failed to start" alert is up. Drawn: a sheet with buttons (a setup pane, players to name, a picture to choose),
# a board-sized canvas, a board-sized SVG with its pieces in it (Chinese Checkers' marbles), or at least four painted
# things outside the bar: a picture, a button, a word, or a box with a colour or picture of its own (2048's cells, a
# jigsaw's pieces, a word game's card). A page that ran no script draws none of these: its containers share the page's
# own background. The walk asks it online first, so a game it cannot see start is told apart from one that fails offline.
DRAWN_JS = """() => {
  const d = document;
  if (!d.documentElement.classList.contains('gs-ready')) return false;
  if (d.querySelector('meta[name="zimi-offline"]') || d.querySelector('.gs-start-alert')) return false;
  const box = el => el.getBoundingClientRect();
  const seen = el => { const r = box(el); return r.width > 4 && r.height > 4; };
  if ([...d.querySelectorAll('.gs-sheet:not([hidden]) button, .ar-sheet:not([hidden]) button')].some(seen)) return true;
  const BOARD = 120, SHAPES = 'circle,ellipse,path,rect,polygon,polyline,line,use,image,text', NONE = /^(transparent|rgba\\(0, 0, 0, 0\\))$/;
  const painted = el => {
    if (/^(canvas|img|button|input|video|select|svg)$/i.test(el.tagName)) return true;
    if (el.childNodes.length === 1 && el.firstChild.nodeType === 3 && el.textContent.trim()) return true;
    const cs = getComputedStyle(el);
    if (cs.backgroundImage && cs.backgroundImage !== 'none') return true;
    return !NONE.test(cs.backgroundColor) && !!el.parentElement && getComputedStyle(el.parentElement).backgroundColor !== cs.backgroundColor;
  };
  let n = 0;
  for (const el of d.querySelectorAll('body *')) {
    if (el.closest('.ar-bar, .gs-sheet, .ar-sheet, script, style') || !seen(el)) continue;
    const r = box(el), tag = el.tagName.toLowerCase();
    if (tag === 'canvas' && r.width >= BOARD && r.height >= BOARD) return true;
    if (tag === 'svg' && r.width >= BOARD && r.height >= BOARD && el.querySelectorAll(SHAPES).length >= 3) return true;
    if (el instanceof SVGElement && tag !== 'svg') continue;   // a board's pieces count with their board
    if (painted(el) && ++n >= 4) return true;
  }
  return false;
}"""
# A label drawn as its raw id (a kept page of one version beside the strings of another): "shelf.sort.age", "drop.findOnMap".
RAW_KEY_JS = r"""() => (document.body.innerText.match(/(^|\s)(shell|shelf|play|round|cards|game|drop|lang|learn|explain)\.[a-z][A-Za-z.]+/) || [''])[0].trim()"""


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    """The server, and a way to deploy a new build to it (deploy(n): another asset hash, so another worker)."""
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + a browser are not usable here")
    from http.server import ThreadingHTTPServer

    import games_library_fixture as fx
    import zimi.http as http
    import zimi.server as srv

    tmp = tmp_path_factory.mktemp("offready")
    (tmp / "zims").mkdir()
    (tmp / "data").mkdir()
    fx.games_zim(str(tmp / "zims"))
    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(tmp / "zims"), str(tmp / "data")
    srv.load_cache(force=True)
    counts = {"keep": 0}

    class Counting(http.ZimHandler):
        def do_GET(self):
            if self.headers.get("X-Zimi-Keep") == "1" or self.path.startswith(("/static/almanac", "/static/earth/", "/own-offline")):
                counts["keep"] += 1
            return super().do_GET()

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Counting)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    real = (http._ASSET_BUNDLE_HASH, http.SEARCH_UI_HTML, http.ZimHandler._index_etag)
    # The walk opens a game a second, each a dozen or more files: faster than any person, over the per-minute budget for
    # /w/ (the server answered "rate limited" and the game said it failed to start). The budget is not what is tested.
    real_rate = http.RATE_LIMIT_CONTENT
    http.RATE_LIMIT_CONTENT = real_rate * 100

    def deploy(n):
        http._ASSET_BUNDLE_HASH = real[0][:-2] + "%02d" % n
        http.SEARCH_UI_HTML = re.sub(r"build:'[^']*'", "build:'%s'" % http._asset_version(), real[1])
        http.ZimHandler._index_etag = '"z-deploy-%d"' % n
        with http.ZimHandler._static_cache_lock:
            http.ZimHandler._static_cache.pop("sw.js", None)

    yield {"url": "http://127.0.0.1:%d" % httpd.server_address[1], "deploy": deploy, "counts": counts}
    httpd.shutdown()
    http._ASSET_BUNDLE_HASH, http.SEARCH_UI_HTML, http.ZimHandler._index_etag = real
    http.RATE_LIMIT_CONTENT = real_rate
    with http.ZimHandler._static_cache_lock:
        http.ZimHandler._static_cache.pop("sw.js", None)
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old
    srv.load_cache(force=True)


@pytest.fixture(scope="module")
def pw():
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as p:
        yield p


@pytest.fixture(params=ENGINES)
def phone(request, pw, served):
    from browser_slots import WEBGL_ARGS

    kind = getattr(pw, request.param)
    try:
        br = kind.launch(args=WEBGL_ARGS) if request.param == "chromium" else kind.launch()
    except Exception as e:
        pytest.skip("%s is not installed here: %s" % (request.param, e))
    ctx = br.new_context(viewport=PHONE_VIEW, device_scale_factor=1, has_touch=True, is_mobile=request.param == "chromium")
    page = ctx.new_page()
    page.goto(served["url"] + "/", wait_until="load", timeout=WAIT_MS)
    try:
        page.wait_for_function("() => !!navigator.serviceWorker && !!navigator.serviceWorker.controller", timeout=WAIT_MS)
    except Exception:
        br.close()
        pytest.skip("%s runs no service worker here" % request.param)
    yield ctx, page
    ctx.close()
    br.close()


def _kept_anywhere(page, path):
    return page.evaluate(
        "async (p) => { for (const k of await caches.keys()) if (await (await caches.open(k)).match(p, { ignoreSearch: true })) return true; return false; }", path)


def _cache_report(page):
    """Which caches hold the shelf's page and how many of the games' files each holds (for a failure's message)."""
    return page.evaluate(
        "async () => { const out = {}; for (const k of await caches.keys()) { const ks = (await (await caches.open(k)).keys()).map(r => new URL(r.url).pathname);"
        " out[k] = { shelf: ks.includes('/w/zimi_games/index.html'), games: ks.filter(p => p.startsWith('/w/zimi_games/')).slice(0, 12), marks: ks.filter(p => p.startsWith('/_kept/')) }; } return out; }")


def _frame_report(page):
    """The reader frame's address, title, first words, and whether the worker controls it (a frame it does not control
    is never kept, whatever the worker does)."""
    return page.evaluate(
        "() => { const f = document.getElementById('reader-frame'); if (!f) return 'no frame'; try { const w = f.contentWindow;"
        " return { href: w.location.href, title: f.contentDocument.title || '', controlled: !!(w.navigator.serviceWorker && w.navigator.serviceWorker.controller),"
        " text: (f.contentDocument.body ? f.contentDocument.body.innerText : '').slice(0, 300) }; } catch (e) { return 'unreadable: ' + e; } }")


def _own_files(served):
    return json.load(urllib.request.urlopen(served["url"] + "/own-offline?zim=zimi_games"))["paths"]


def _wait_all_kept(page, served):
    """Everything the games are made of, and the Almanac's files, in the device's caches (whichever: this is not how, only that)."""
    want = _own_files(served)
    deadline = time.time() + KEEP_WAIT_S
    while time.time() < deadline:
        missing = page.evaluate(
            "async (want) => { const have = new Set(); for (const k of await caches.keys()) for (const r of await (await caches.open(k)).keys()) have.add(new URL(r.url).pathname);"
            " return want.filter(p => !have.has(p)).length + (have.has('/static/almanac.js') ? 0 : 1); }", want)
        if not missing:
            return
        page.wait_for_timeout(1000)
    raise AssertionError("not everything was kept in %d s (%d missing)" % (KEEP_WAIT_S, missing))


def _deploy_and_cut(ctx, page, served, n, cut_after=CUT_AFTER, wait_s=90):
    """Deploy build n, have the page find its new worker, and cut the network once the server has answered `cut_after`
    keeping requests (or the work went quiet before that: then there was little to do, and the cut comes anyway)."""
    served["counts"]["keep"] = 0
    served["deploy"](n)
    page.evaluate("() => navigator.serviceWorker.getRegistration().then(r => r && r.update()).catch(() => {})")
    deadline, last, quiet_since = time.time() + wait_s, -1, time.time()
    while time.time() < deadline and served["counts"]["keep"] < cut_after:
        if served["counts"]["keep"] != last:
            last, quiet_since = served["counts"]["keep"], time.time()
        elif time.time() - quiet_since > 15:
            break
        page.wait_for_timeout(50)
    ctx.set_offline(True)
    return served["counts"]["keep"]


def _app_offline(page, served):
    page.goto(served["url"] + "/", wait_until="load", timeout=WAIT_MS)
    page.wait_for_function("() => typeof openArticle === 'function' && typeof openAlmanac === 'function'", timeout=WAIT_MS)


def _game_frame(page, path):
    page.wait_for_function(
        "(p) => { const f = document.getElementById('reader-frame'); try { return !!f && f.contentWindow.location.pathname === '/w/zimi_games/' + p && f.contentDocument.readyState === 'complete'; } catch (e) { return false; } }",
        arg=path, timeout=30_000)
    return next(f for f in page.frames if f.url.split("#")[0].split("?")[0].endswith("/w/zimi_games/" + path))


def _open_game(page, path, timeout):
    """One game opened in the reader, as a tap opens it: '' when its board is drawn and no label is a raw id, else why not."""
    frame = None
    try:
        page.wait_for_timeout(WALK_PACE_MS)
        page.evaluate("(p) => openArticle('zimi_games', p, p)", path)
        frame = _game_frame(page, path)
        frame.wait_for_function(DRAWN_JS, timeout=timeout, polling=250)
        raw = frame.evaluate(RAW_KEY_JS)
        return "raw label " + raw if raw else ""
    except Exception as e:
        return str(e).splitlines()[0][:160] + " " + _frame_state(frame)


def _frame_state(frame):
    """What a game's frame holds when the question says no (for the failure's message)."""
    if frame is None:
        return "(no frame)"
    try:
        return "detached" if frame.is_detached() else frame.evaluate(
            "() => JSON.stringify({ url: location.pathname, ready: document.documentElement.classList.contains('gs-ready'), alert: !!document.querySelector('.gs-start-alert'),"
            " offline: !!document.querySelector('meta[name=\"zimi-offline\"]'), els: document.querySelectorAll('body *').length, text: document.body ? document.body.innerText.slice(0, 80) : '' })")
    except Exception as e:
        return "(unreadable: %s)" % str(e).splitlines()[0][:80]


def _walk_every_game(page):
    """Each game of the walk, then each one that did not answer once more, alone and with more time: a game that fails
    twice is a failure, with both reasons; one that answers the second time was a stalled machine or a slow start."""
    bad = []
    for path in GAME_PAGES:
        why = _open_game(page, path, DRAWN_MS)
        if why and not DRAWN_AGAIN_MS:
            bad.append((path, why))
        elif why:
            page.evaluate("() => openArticle('zimi_games', 'index.html', 'Games')")   # away from it, so the second open loads it afresh
            page.wait_for_timeout(1000)
            again = _open_game(page, path, DRAWN_AGAIN_MS)
            if again:
                bad.append((path, why, again))
    return bad


def _almanac_and_its_3d_open(page):
    page.evaluate("() => openAlmanac()")
    page.wait_for_function("() => typeof _almanacLoaded !== 'undefined' && _almanacLoaded && _almanacOpen", timeout=WAIT_MS)
    page.wait_for_function("() => typeof openAlmanacEarth === 'function'", timeout=120_000)
    page.evaluate("() => openAlmanacEarth()")
    page.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen", timeout=240_000, polling=500)


def test_after_a_deploy_cut_half_way_every_game_and_the_almanac_open_offline(phone, served):
    ctx, page = phone
    _wait_all_kept(page, served)
    # The same question online first: a game it never sees start is the question's fault, not the offline copy's.
    unseen_online = _walk_every_game(page)
    asked = _deploy_and_cut(ctx, page, served, 1)
    _app_offline(page, served)
    bad = _walk_every_game(page)
    online_names = {b[0] for b in unseen_online}
    assert not [b for b in bad if b[0] not in online_names], "offline after a deploy cut part way (%d keeping requests answered), these started online and not offline: %r" % (
        asked, [b for b in bad if b[0] not in online_names])
    assert not unseen_online, "the test's question does not see these games start even online (fix the question): %r" % unseen_online
    _almanac_and_its_3d_open(page)


def test_after_two_deploys_in_a_row_every_game_and_the_almanac_open_offline(phone, served):
    ctx, page = phone
    _wait_all_kept(page, served)
    # The first deploy's worker is still at work when the second arrives.
    served["counts"]["keep"] = 0
    served["deploy"](2)
    page.evaluate("() => navigator.serviceWorker.getRegistration().then(r => r && r.update()).catch(() => {})")
    deadline = time.time() + 30
    while time.time() < deadline and served["counts"]["keep"] < CUT_AFTER // 2:
        page.wait_for_timeout(50)
    asked = _deploy_and_cut(ctx, page, served, 3)
    _app_offline(page, served)
    bad = _walk_every_game(page)
    assert not bad, "offline after two deploys (%d keeping requests answered after the second), %d of %d games did not start: %r" % (asked, len(bad), len(GAME_PAGES), bad[:12])
    _almanac_and_its_3d_open(page)


DROPPIN_SAVE = "zimi.games.save.droppin"
MAP_ROUND = {"mode": "map", "zim": "osm-planet_en_streetzim_2026-12", "scale": 40, "at": 0, "total": 0, "ans": None,
             "qs": [{"name": "Lyon", "lat": 45.76, "lon": 4.84}, {"name": "Porto", "lat": 41.15, "lon": -8.61},
                    {"name": "Kraków", "lat": 50.06, "lon": 19.94}, {"name": "Cádiz", "lat": 36.53, "lon": -6.29}, {"name": "Turku", "lat": 60.45, "lon": 22.27}]}


def test_drop_pin_offline_plays_on_its_world_never_a_blank_map(phone, served):
    ctx, page = phone
    _wait_all_kept(page, served)
    # A round begun on a street map while online, kept by the game.
    page.evaluate("([k, v]) => localStorage.setItem(k, JSON.stringify({ v: 1, at: Date.now(), data: { g: v } }))", [DROPPIN_SAVE, MAP_ROUND])
    ctx.set_offline(True)
    _app_offline(page, served)
    page.evaluate("() => openArticle('zimi_games', 'droppin.html', 'Drop Pin')")
    frame = _game_frame(page, "droppin.html")
    frame.wait_for_function(
        "() => { const w = document.getElementById('dp-world'); return !!w && !w.hasAttribute('hidden') && !!w.querySelector('path.land') && w.getBoundingClientRect().height > 100; }",
        timeout=20_000)
    assert frame.evaluate("() => document.getElementById('dp-frame').hidden"), "the map frame stays hidden offline"
    assert frame.evaluate("() => __drop.g.mode") == "world"
    assert frame.evaluate("() => __drop.g.qs[0].name") == "Lyon", "the same round goes on, on the world"


def test_offline_a_game_not_kept_says_so_and_the_pill_says_where_things_stand(pw, served):
    from browser_slots import WEBGL_ARGS

    br = pw.chromium.launch(args=WEBGL_ARGS)
    try:
        # Data Saver: nothing kept ahead of time, so only what was opened is here.
        ctx = br.new_context(viewport=PHONE_VIEW)
        ctx.add_init_script("Object.defineProperty(navigator, 'connection', { value: { saveData: true, type: 'wifi' } });")
        page = ctx.new_page()
        page.goto(served["url"] + "/", wait_until="load", timeout=WAIT_MS)
        page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=WAIT_MS)
        page.evaluate("() => openArticle('zimi_games', 'index.html', 'Games')")
        page.wait_for_function("() => { const f = document.getElementById('reader-frame'); return !!f && !!f.contentDocument && !!f.contentDocument.querySelector('a.ar-game'); }", timeout=WAIT_MS)
        # The shelf opened online is kept (its page and what it names): the shelf offline is never blank.
        deadline = time.time() + 20
        while not (_kept_anywhere(page, "/w/zimi_games/index.html") and _kept_anywhere(page, "/w/zimi_games/shelf.js")) and time.time() < deadline:
            page.wait_for_timeout(250)
        assert _kept_anywhere(page, "/w/zimi_games/index.html"), "the shelf opened online was not kept: frame %r; caches %r" % (_frame_report(page), _cache_report(page))
        page.wait_for_timeout(1500)
        ctx.set_offline(True)
        _app_offline(page, served)
        page.evaluate("() => openArticle('zimi_games', 'index.html', 'Games')")
        try:
            page.wait_for_function("() => { const f = document.getElementById('reader-frame'); return !!f && !!f.contentDocument && !!f.contentDocument.querySelector('a.ar-game'); }", timeout=WAIT_MS)
        except Exception:
            raise AssertionError("offline, the shelf did not show: frame %r; caches %r" % (_frame_report(page), _cache_report(page)))
        shelf = next(f for f in page.frames if f.url.split("#")[0].endswith("/w/zimi_games/index.html"))
        shelf.wait_for_function("() => document.querySelectorAll('a.ar-game.sh-unkept').length > 100", timeout=30_000)
        note = shelf.evaluate("() => document.querySelector('a.ar-game.sh-unkept .sh-need').textContent")
        assert note == "Needs a connection"
        # A game's page without a script it names cannot start either; with it, it can.
        golf = """(files) => caches.open('zimi-own').then(async c => { for (const f in files) await c.put('/w/zimi_games/' + f, new Response(files[f], { headers: { 'Content-Type': 'text/html' } }));
          window.dispatchEvent(new Event('offline')); await new Promise(r => setTimeout(r, 6000));
          return document.querySelector('a.ar-game[href="golf.html"]').classList.contains('sh-unkept'); })"""
        # (a quick machine may have kept the script before the network went)
        shelf.evaluate("async () => { for (const k of await caches.keys()) await (await caches.open(k)).delete('/w/zimi_games/golf.js'); }")
        assert shelf.evaluate(golf, {"golf.html": '<script src="golf.js"></script>'}) is True, "its script is not here: caches %r" % (_cache_report(page),)
        assert shelf.evaluate(golf, {"golf.js": "1"}) is False
        before = shelf.evaluate("() => location.pathname")
        shelf.evaluate("() => document.querySelector('a.ar-game.sh-unkept').click()")
        page.wait_for_timeout(800)
        assert shelf.evaluate("() => location.pathname") == before, "a game not kept does not open onto nothing"
        # The pill by the logo: its menu has the one line.
        page.wait_for_function("() => { const p = document.getElementById('conn-pill'); return !!p && !p.hidden; }", timeout=30_000)
        page.evaluate("() => document.getElementById('conn-pill').click()")
        page.wait_for_function("() => !!document.querySelector('.own-offline-line')", timeout=10_000)
        assert page.evaluate("() => document.querySelector('.own-offline-line').textContent") == "Games and Almanac: need a connection"
    finally:
        br.close()


def _own_status(page):
    return page.evaluate("() => _swAsk({ type: 'own-status' }, 3000)")


def _wait_status(page, test, seconds):
    """Until the worker's status passes `test` (asked again every second: a page function that returns a promise is
    truthy at once for wait_for_function, so the asking is done here)."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        st = _own_status(page)
        if st and test(st):
            return st
        page.wait_for_timeout(1000)
    raise AssertionError("the worker's status never got there: %r" % _own_status(page))


def test_out_of_room_half_way_keeps_the_whole_version_and_says_so(phone, served, request):
    """A new version of the games that does not fit: the device keeps the version it had, whole, and the pill says so."""
    if "chromium" not in request.node.name:
        pytest.skip("the quota is set through Chromium's DevTools protocol")
    ctx, page = phone
    _wait_all_kept(page, served)
    _wait_status(page, lambda s: s["zimi_games"]["whole"], 60)
    from zimi import ownzims

    real = ownzims.offline_manifest

    def every_file_changed(name):   # a new version in which every file changed: ~41 MB that will not fit
        m = dict(real(name))
        if m["paths"]:
            m["hashes"] = [h[:-1] + ("1" if h[-1] == "0" else "0") for h in m["hashes"]]
            m["version"] = "f" * ownzims.OFFLINE_HASH_HEX
        return m

    cdp = ctx.new_cdp_session(page)
    ownzims.offline_manifest = every_file_changed
    try:
        usage = page.evaluate("() => navigator.storage.estimate().then(e => e.usage)")
        cdp.send("Storage.overrideQuotaForOrigin", {"origin": served["url"], "quotaSize": usage + 2_000_000})
        page.evaluate("() => _swSay({ type: 'own-check' })")
        st = _wait_status(page, lambda s: s["short"] and not s["zimi_games"]["keeping"], 120)
        assert st["zimi_games"]["whole"], "the version it had is still whole: %r" % st
    finally:
        ownzims.offline_manifest = real
        cdp.send("Storage.overrideQuotaForOrigin", {"origin": served["url"]})
    ctx.set_offline(True)
    _app_offline(page, served)
    page.wait_for_function("() => { const p = document.getElementById('conn-pill'); return !!p && !p.hidden; }", timeout=30_000)
    page.evaluate("() => document.getElementById('conn-pill').click()")
    page.wait_for_function("() => !!document.querySelector('.own-offline-line')", timeout=10_000)
    line = page.evaluate("() => document.querySelector('.own-offline-line').textContent")
    assert line == "Games and Almanac: ready offline, no room to update", "the pill's line %r; the worker says %r; the marks %r" % (
        line, _own_status(page), page.evaluate("async () => { const c = await caches.open('zimi-own'); const out = {}; for (const r of await c.keys()) if (r.url.includes('/_kept/')) out[new URL(r.url).pathname] = await (await c.match(r)).text(); return out; }"))
    bad = [(p, why) for p in ("solitaire.html", "chess.html", "droppin.html", "puzzles/net.html") for why in [_open_game(page, p, DRAWN_AGAIN_MS)] if why]
    assert not bad, "the version kept before does not open offline: %r" % bad


def test_kept_whole_the_pill_says_ready(phone, served):
    ctx, page = phone
    _wait_all_kept(page, served)
    page.wait_for_timeout(3000)   # the mark follows the last file
    ctx.set_offline(True)
    _app_offline(page, served)
    page.wait_for_function("() => { const p = document.getElementById('conn-pill'); return !!p && !p.hidden; }", timeout=30_000)
    page.evaluate("() => document.getElementById('conn-pill').click()")
    page.wait_for_function("() => !!document.querySelector('.own-offline-line')", timeout=10_000)
    assert page.evaluate("() => document.querySelector('.own-offline-line').textContent") == "Games and Almanac: ready offline"
