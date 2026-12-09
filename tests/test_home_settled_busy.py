"""Home on a weak machine settles to near-idle CPU, and a card nobody can see costs nothing.

An old dual-core laptop sat at 60% CPU on Home doing nothing, and fell when the Almanac card slid out of sight. Under a
4x CPU throttle this measures the main thread's busy share over a window after the page has settled: the card in view
at each capability setting and at both screen sizes, scrolled away, with the tab hidden, and with reduced motion.

Run: pytest tests/test_home_settled_busy.py -v -s
"""

import os
import sys
import threading
import time

import pytest

# CPU budgets under a throttle are a GPU-machine measurement: CI's shared software-GL runners skip them, every local bake runs them.
pytestmark = pytest.mark.local_gate

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

THROTTLE = 4
SETTLE_S = 3  # the page paints and its first timers fire well inside this
WINDOW_S = 2
WINDOWS = 3  # the share is the quietest of these, so parallel workers' bursts do not count against the page
SIZES = {"phone": (390, 844), "laptop": (1366, 768)}
# Busy share of wall time, in percent, over the window. The card in view may twinkle on the compositor; away or with
# the tab hidden it must be near zero.
IN_VIEW_BUDGET_PCT = 8
HIDDEN_BUDGET_PCT = 2
# The Almanac's sky on a machine Auto calls low (or at Light) is a still picture; at Full its breeze draws about
# twelve frames a second, measured ~6% here.
ALMANAC_STILL_BUDGET_PCT = 3
ALMANAC_FULL_VIEW_BUDGET_PCT = 12
LOAD_FIRST_SECOND_PCT = 80

COUNT_FRAMES = """
window.__raf = {};
const _raf = window.requestAnimationFrame.bind(window);
window.requestAnimationFrame = function (fn) { const k = (fn && fn.name) || 'anon'; window.__raf[k] = (window.__raf[k] || 0) + 1; return _raf(fn); };
"""


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    import wiki_fixture
    import zimi.server as srv
    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("settled")
    (tmp / "data").mkdir()
    wiki_fixture.build_library(str(tmp / "zims"))
    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(tmp / "zims"), str(tmp / "data")
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old


@pytest.fixture(scope="module")
def browser(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        yield br
        br.close()


def _task_s(cdp):
    return next(m["value"] for m in cdp.send("Performance.getMetrics")["metrics"] if m["name"] == "TaskDuration")


def _open(browser, served, cap, size, reduced=False, cores=None):
    w, h = SIZES[size]
    ctx = browser.new_context(
        viewport={"width": w, "height": h},
        device_scale_factor=3 if size == "phone" else 1,
        has_touch=size == "phone",
        is_mobile=size == "phone",
        service_workers="block",
        reduced_motion="reduce" if reduced else "no-preference",
    )
    init = COUNT_FRAMES
    if cap:
        init += "try { localStorage.setItem('zimi_cap', %r); } catch (e) {}" % cap
    if cores:
        init += "Object.defineProperty(navigator, 'hardwareConcurrency', {get: () => %d});" % cores
    ctx.add_init_script(init)
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    cdp = ctx.new_cdp_session(pg)
    cdp.send("Performance.enable")
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": THROTTLE})
    pg.goto(served + "/", wait_until="load")
    pg.wait_for_function("() => document.querySelector('.dc-today')", timeout=60_000)
    return pg, cdp


def _busy(pg, cdp, secs=WINDOW_S, windows=WINDOWS):
    """The page's busy share (percent) over `windows` windows of `secs` seconds, and the frames it asked for in that same window.

    The share is the least of the windows. TaskDuration is wall time inside tasks, so a loaded machine (parallel test workers)
    stretches it in bursts; a page that really does work while idle does it in every window, so the quietest window is the page's
    own cost and a neighbour's burst is not counted against it."""
    runs = []
    for _ in range(windows):
        pg.evaluate("() => { window.__raf = {}; }")
        t0, w0 = _task_s(cdp), time.time()
        time.sleep(secs)
        runs.append(((_task_s(cdp) - t0) / (time.time() - w0) * 100, pg.evaluate("() => window.__raf")))
    return min(runs, key=lambda r: r[0])


def _hide_tab(pg):
    pg.evaluate(
        "() => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => true});"
        " Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => 'hidden'});"
        " document.dispatchEvent(new Event('visibilitychange')); }"
    )


def _load_busy(browser, served, cap, size):
    """Busy share, per second, over the first ten seconds counted from navigation."""
    w, h = SIZES[size]
    ctx = browser.new_context(viewport={"width": w, "height": h}, service_workers="block")
    ctx.add_init_script("try { localStorage.setItem('zimi_cap', %r); } catch (e) {}" % cap)
    pg = ctx.new_page()
    cdp = ctx.new_cdp_session(pg)
    cdp.send("Performance.enable")
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": THROTTLE})
    pg.goto(served + "/", wait_until="load")
    per_s = []
    for _ in range(10):
        a, b = _task_s(cdp), time.time()
        time.sleep(1)
        per_s.append((_task_s(cdp) - a) / (time.time() - b) * 100)
    ctx.close()
    return per_s


@pytest.mark.parametrize("size", ["phone", "laptop"])
def test_first_ten_seconds(browser, served, size):
    per_s = _load_busy(browser, served, "full", size)
    print("\nLOAD %s per-second busy %s" % (size, " ".join("%.0f" % x for x in per_s)))
    assert per_s[0] < LOAD_FIRST_SECOND_PCT, per_s
    assert sum(per_s[4:]) / len(per_s[4:]) < IN_VIEW_BUDGET_PCT, per_s


@pytest.mark.parametrize("cap,cores", [("auto", 2), ("full", None), ("light", None)], ids=["auto2", "full", "light"])
@pytest.mark.parametrize("where", ["view", "away", "hidden"])
def test_settled_almanac_busy_share(browser, served, cap, cores, where):
    pg, cdp = _open(browser, served, cap, "phone", False, cores)
    try:
        pg.goto(served + "/#almanac", wait_until="load")
        pg.wait_for_function(
            "() => typeof _almanacLoaded !== 'undefined' && _almanacLoaded && typeof _skyState !== 'undefined' && _skyState && _skyState.eph",
            timeout=120_000,
        )
        if where == "view":
            pg.evaluate("() => _skyState.canvas.scrollIntoView({ block: 'center' })")
        else:
            # The page goes on growing below as its later sections are built (on a slow device for seconds), so it is scrolled to the bottom
            # until a second's polls find it the same height and still at its end: one scroll could land mid-page, with a picture on screen.
            pg.wait_for_function(
                "() => { const r = document.getElementById('almanac-content'), h = r.scrollHeight; r.scrollTop = h;"
                " const w = window.__end || (window.__end = { h: -1, n: 0 }); w.n = h === w.h && r.scrollTop + r.clientHeight >= h - 1 ? w.n + 1 : 0; w.h = h; return w.n >= 4; }",
                timeout=60_000, polling=250,
            )
        pg.wait_for_timeout(SETTLE_S * 1000)
        if where == "hidden":
            _hide_tab(pg)
            pg.wait_for_timeout(1000)
        busy, frames = _busy(pg, cdp)
        print("\nALMANAC %-6s %-6s busy=%5.1f%% frames=%s" % (cap, where, busy, frames))
        budget = ALMANAC_FULL_VIEW_BUDGET_PCT if (cap, where) == ("full", "view") else (
            ALMANAC_STILL_BUDGET_PCT if where == "view" else HIDDEN_BUDGET_PCT)
        assert busy < budget, (busy, frames)
        if where != "view":
            assert sum(frames.values()) == 0, frames
        elif cap != "full":
            assert sum(frames.values()) <= 2, frames   # a still picture asks for no breeze frames
        assert pg.errors == [], pg.errors
    finally:
        pg.context.close()


SCENARIOS = [
    # (id, cap, size, where, reduced, cores)
    ("auto-2core-phone-view", "auto", "phone", "view", False, 2),
    ("auto-2core-laptop-view", "auto", "laptop", "view", False, 2),
    ("full-phone-view", "full", "phone", "view", False, None),
    ("full-laptop-view", "full", "laptop", "view", False, None),
    ("light-phone-view", "light", "phone", "view", False, None),
    ("full-phone-away", "full", "phone", "away", False, None),
    ("full-laptop-away", "full", "laptop", "away", False, None),
    ("full-phone-hidden", "full", "phone", "hidden", False, None),
    ("full-phone-reduced", "full", "phone", "view", True, None),
]


@pytest.mark.parametrize("sid,cap,size,where,reduced,cores", SCENARIOS, ids=[s[0] for s in SCENARIOS])
def test_settled_home_busy_share(browser, served, sid, cap, size, where, reduced, cores):
    pg, cdp = _open(browser, served, cap, size, reduced, cores)
    try:
        if where == "view":
            pg.evaluate("() => document.querySelector('.dc-today').scrollIntoView({ block: 'center' })")
        elif where == "away":
            pg.evaluate("() => { const r = document.querySelector('.dc-today').getBoundingClientRect(); window.scrollBy(0, r.bottom + 50); }")
        pg.wait_for_timeout(SETTLE_S * 1000)
        if where == "hidden":
            _hide_tab(pg)
            pg.wait_for_timeout(1000)
        busy, frames = _busy(pg, cdp)
        print("\nSETTLED %-26s busy=%5.1f%% frames=%s" % (sid, busy, frames))
        budget = HIDDEN_BUDGET_PCT if where in ("away", "hidden") else IN_VIEW_BUDGET_PCT
        assert busy < budget, (busy, frames)
        assert pg.errors == [], pg.errors
    finally:
        pg.context.close()
