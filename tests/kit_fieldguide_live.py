"""Shared by the modules that build on fieldguide live: what they take from it lives here, so no test module imports another."""

import os
import sys
import threading
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fieldguide_fixture as fx  # noqa: E402
import zimi.renderer as renderer  # noqa: E402
import zimi.server as srv  # noqa: E402
from zimi import fieldguide as fg  # noqa: E402
SHOTS = os.environ.get("ZIMI_SHOTS", "")


def _serve(tmp, monkeypatch, library):
    from http.server import ThreadingHTTPServer

    from zimi.http import ZimHandler

    zdir = tmp / "zims"
    zdir.mkdir()
    if library:
        fx.build_library(str(zdir))
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp / "data"))
    os.makedirs(str(tmp / "data"), exist_ok=True)
    monkeypatch.setenv("ZIMI_OFFLINE", "1")
    monkeypatch.setenv("ZIMI_TORRENT", "0")
    monkeypatch.setenv("ZIMI_MANAGE_PASSWORD", "x")
    srv.load_cache(force=True)
    fg._reset_for_tests()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d" % httpd.server_address[1]


@pytest.fixture(scope="module")
def pw():
    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        yield p


@pytest.fixture(scope="module")
def empty(pw, tmp_path_factory):
    mp = pytest.MonkeyPatch()
    httpd, base = _serve(tmp_path_factory.mktemp("fg-empty"), mp, library=False)
    yield base
    httpd.shutdown()
    mp.undo()


@pytest.fixture(scope="module")
def full(pw, tmp_path_factory):
    mp = pytest.MonkeyPatch()
    httpd, base = _serve(tmp_path_factory.mktemp("fg-full"), mp, library=True)
    yield base
    httpd.shutdown()
    mp.undo()


def _frame(pg):
    for _ in range(100):
        f = next((f for f in pg.frames if "fieldguide.html" in f.url), None)
        if f:
            return f
        pg.wait_for_timeout(100)
    raise AssertionError("the Field Guide page never opened")


def _shot(pg, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        pg.screenshot(path=os.path.join(SHOTS, name + ".png"))


def _open(pg, base, hash_=""):
    pg.goto("about:blank")
    pg.goto(base + "/" + hash_, wait_until="domcontentloaded")
    pg.wait_for_timeout(800)
    # The library list is what the first screen waits for; a search typed before
    # it arrives is drawn over by it.
    pg.wait_for_function(
        "!document.querySelector('#output .loading')", timeout=30000
    )


def _search(pg, text):
    pg.fill(".topbar input", text)
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(2500)
