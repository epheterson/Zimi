"""Shared by the modules that build on games library more: what they take from it lives here, so no test module imports another."""

import functools
import http.server
import os
import re
import socket
import subprocess
import sys
import threading
import urllib.request
import pytest
pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
from games_wait import wait_for_server, becomes, frames, game_ready, truthy, visible  # noqa: E402
GAMES = os.path.join(ROOT, "zimi", "builtin", "games")
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
MODES = ["builtin", "zimi", "kiwix"]
ZIMI_API = re.compile(r"^/(health|list|random|w/|dictionary/|wiki/|search|snippet)")
KIWIX_API = re.compile(r".*/(catalog|random|suggest|content/(?!games/))")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    import games_library_fixture as fx
    import kiwix_stub

    base = tmp_path_factory.mktemp("lib2")
    first = fx.build(str(base))   # the first six games' library (zims/) and, beside it, this file's (zims2/)
    zdir = os.path.join(str(base), "zims2")
    (base / "data").mkdir()
    port = free_port()
    env = dict(
        os.environ,
        ZIMI_TORRENT="0",
        ZIMI_OFFLINE="1",
        ZIMI_RATE_LIMIT="1000000",   # the pages ask for dozens of words a minute; the default 60 turns the rest into 429s
        ZIM_DIR=zdir,
        ZIMI_DATA_DIR=str(base / "data"),
    )
    proc = subprocess.Popen(
        [sys.executable, "-m", "zimi", "serve", "--port", str(port)],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    kiwix, kiwix_url = kiwix_stub.serve(zdir, GAMES)
    kiwix_first, kiwix_first_url = kiwix_stub.serve(first, GAMES)
    try:
        if not wait_for_server(port):
            pytest.skip("the fixture library did not start")
        api = "http://127.0.0.1:%d" % port

        class Handler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a, **k):
                pass

            def _proxy(self, method):
                try:
                    req = urllib.request.Request(api + self.path, method=method)
                    r = urllib.request.urlopen(req, timeout=90)
                    body = r.read() if method == "GET" else b""
                    self.send_response(200)
                    self.send_header(
                        "Content-Type",
                        r.headers.get("Content-Type", "application/octet-stream"),
                    )
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except urllib.error.HTTPError as e:
                    self.send_error(e.code)
                except Exception:
                    self.send_error(502)

            def do_GET(self):
                if ZIMI_API.match(self.path):
                    return self._proxy("GET")
                super().do_GET()

            def do_HEAD(self):
                if ZIMI_API.match(self.path):
                    return self._proxy("HEAD")
                super().do_HEAD()

        class Plain(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a, **k):
                pass

        servers = []
        for h in (Handler, Plain):
            srv = http.server.ThreadingHTTPServer(
                ("127.0.0.1", 0), functools.partial(h, directory=GAMES)
            )
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            servers.append(srv)
        yield {
            "zimi": "http://127.0.0.1:%d/" % servers[0].server_address[1],
            "builtin": "http://127.0.0.1:%d/" % servers[1].server_address[1],
            "kiwix": kiwix_url + "/content/games/",
            "kiwix_first": kiwix_first_url + "/content/games/",
        }
        for srv in servers:
            srv.shutdown()
    finally:
        kiwix.shutdown()
        kiwix_first.shutdown()
        proc.terminate()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        for kind in (p.chromium, p.webkit):
            try:
                b = kind.launch()
            except Exception:
                continue
            yield b
            b.close()
            return
        pytest.skip("no browser installed")


def tap(page, locator):
    locator.wait_for(state="visible")
    box = locator.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    frames(page)


def open_game(browser, world, mode, name, ready, init=None):
    ctx = browser.new_context(viewport=VIEW)
    if init:
        ctx.add_init_script(init)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.refused = []   # library calls that came back as an error, for a failing assert to show
    page.on("response", lambda r: page.refused.append("%s %s" % (r.status, r.url)) if r.status >= 400 else None)
    page.on("requestfailed", lambda r: page.refused.append("failed %s" % r.url))
    page.goto(world[mode] + name)
    game_ready(page, ready)
    return ctx, page, errors


def leave_and_return(ctx, page, world, mode, name, gone, position):
    """Leave the page (hidden, then blank), come back, and give the position before and after.

    The first read is in the same breath as the save. The second waits for the position to be back, so a slow page costs time, not a verdict."""
    before = page.evaluate("(() => { window.dispatchEvent(new Event('pagehide')); return " + position + "; })()")
    page.goto("about:blank")
    if gone:
        pattern = ZIMI_API if mode == "zimi" else KIWIX_API
        ctx.route(
            re.compile(r".*"),
            lambda route: (
                route.abort()
                if pattern.match(re.sub(r"^https?://[^/]+", "", route.request.url))
                or (mode == "kiwix" and KIWIX_API.match(route.request.url))
                else route.continue_()
            ),
        )
    page.goto(world[mode] + name)
    game_ready(page)
    becomes(page, position, before if isinstance(before, str) else str(before))
    return before, page.evaluate(position)
