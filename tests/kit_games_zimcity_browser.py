"""Shared by the modules that build on games zimcity browser: what they take from it lives here, so no test module imports another."""

import functools
import http.server
import os
import threading
import pytest
GAMES = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "zimi",
    "builtin",
    "games",
)


@pytest.fixture(scope="module")
def site():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=GAMES)
    handler.log_message = lambda *a, **k: None
    handler.extensions_map = dict(
        http.server.SimpleHTTPRequestHandler.extensions_map,
        **{".js": "text/javascript"},
    )
    class Server(http.server.ThreadingHTTPServer):
        # The page asks for ~60 scripts at once; the default backlog of 5 resets some of them on a busy machine.
        request_queue_size = 128

    srv = Server(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/" % srv.server_address[1]
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            pytest.skip("Chromium is not installed: %s" % e)
        yield b
        b.close()


def phone(browser, site, width=390):
    ctx = browser.new_context(
        viewport={"width": width, "height": 844},
        device_scale_factor=1,
        is_mobile=True,
        has_touch=True,
    )
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.goto(site + "zimcity.html")
    pg.wait_for_function(
        "() => window.__zimcity && window.__zimcity.city && document.getElementById('cy-funds').textContent"
    )
    pg.evaluate(
        "() => document.getElementById('cy-pause').click()"
    )  # a still city: only the finger changes it
    pg.cdp = ctx.new_cdp_session(pg)
    return pg


def touch(pg, kind, pts):
    pg.cdp.send(
        "Input.dispatchTouchEvent",
        {
            "type": kind,
            "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(pts)],
        },
    )


def stroke(pg, pts):
    touch(pg, "touchStart", [pts[0]])
    for p in pts[1:]:
        touch(pg, "touchMove", [p])
        pg.wait_for_timeout(16)
    touch(pg, "touchEnd", [])
    pg.wait_for_timeout(120)


def funds(pg):
    return pg.evaluate("() => window.__zimcity.city.sim.budget.totalFunds")


# Clear ground under the screen's middle rows, so a stroke there is never blocked by trees or water.
CLEAR = """() => {
  const z = window.__zimcity, v = z.view, map = z.city.map;
  const a = v.tileAt(0, v.h * 0.35), b = v.tileAt(v.w, v.h * 0.75);
  for (let y = Math.max(0, a.y); y <= Math.min(map.height - 1, b.y); y++)
    for (let x = Math.max(0, a.x); x <= Math.min(map.width - 1, b.x); x++) map.setTile(x, y, 0, 0);
  return { top: v.canvas.getBoundingClientRect().top, h: v.h, w: v.w };
}"""
OURS = ".ar-sheet:not(.gs-sheet)"   # the Menu's own sheet stays in the page, hidden, once it has opened
TOWN = """async () => {
  const T = await import('./zimcity-tools.js'), z = window.__zimcity, c = z.city, map = c.map, v = z.view;
  v.centreOn(60, 50);   // the middle of the map, so the town is wholly on it
  const x0 = 50, y0 = 38;
  for (let y = y0; y < y0 + 26; y++) for (let x = x0; x < x0 + 22; x++) map.setTile(x, y, 0, 0);
  c.sim.budget.totalFunds = 100000;
  const line = (a, b) => [a].concat(T.steps(a, b));
  T.build(c, 'road', line([x0, y0 + 6], [x0 + 21, y0 + 6])); T.build(c, 'road', line([x0 + 10, y0], [x0 + 10, y0 + 25]));
  T.build(c, 'coal', [[x0 + 2, y0 + 2]]);
  for (let i = 0; i < 3; i++) T.build(c, 'residential', [[x0 + 12 + i * 3, y0 + 8]]);
}"""


def hold_more(pg, label):
    pg.click('.cy-tool[data-tool="more"]')
    pg.click(OURS + ' .cy-more-tool >> text="%s"' % label)


# A town where people live and work: homes north of a long road, shops and industry south, powered, grown for years.
COMMUTERS = """async () => {
  const T = await import('./zimcity-tools.js'), z = window.__zimcity, c = z.city, map = c.map, v = z.view;
  v.centreOn(60, 50);
  const x0 = 46, y0 = 44;
  for (let y = y0; y < y0 + 16; y++) for (let x = x0; x < x0 + 26; x++) map.setTile(x, y, 0, 0);
  c.sim.budget.totalFunds = 100000;
  T.build(c, 'road', [[x0, y0 + 4]].concat(T.steps([x0, y0 + 4], [x0 + 25, y0 + 4])));
  T.build(c, 'coal', [[x0 + 2, y0 + 1]]);
  for (let i = 0; i < 6; i++) T.build(c, 'residential', [[x0 + 6 + i * 3, y0 + 2]]);
  T.build(c, 'commercial', [[x0 + 6, y0 + 6]]); T.build(c, 'industrial', [[x0 + 18, y0 + 6]]);
  T.build(c, 'wire', [[x0 + 4, y0 + 4], [x0 + 4, y0 + 5], [x0 + 4, y0 + 6]].concat(T.steps([x0 + 4, y0 + 6], [x0 + 16, y0 + 6]).filter((p) => p[0] < x0 + 5 || p[0] > x0 + 7)));
  z.step(6000);
}"""
