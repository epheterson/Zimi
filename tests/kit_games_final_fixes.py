"""Shared by the modules that build on games final fixes: what they take from it lives here, so no test module imports another."""

import json
import os
import socket
import subprocess
import sys
import urllib.parse
import urllib.request
import pytest
pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
from games_wait import wait_for_server, frames  # noqa: E402
from browser_slots import WEBGL_ARGS
from tests.phonekit import PHONE_VIEW as PHONE  # noqa: E402
WAIT = 60000


@pytest.fixture(scope="module")
def zimi(tmp_path_factory):
    import games_library_fixture as fx

    base = tmp_path_factory.mktemp("final")
    lib, data = base / "lib", base / "data"
    for d in (lib, data):
        d.mkdir()
    zim = fx.games_zim(lib)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, ZIMI_TORRENT="0", ZIMI_OFFLINE="1", ZIMI_BUILTIN_ZIMS="0", ZIMI_APPS="1",
               ZIMI_MANAGE_OPEN="1", ZIM_DIR=str(lib), ZIMI_DATA_DIR=str(data))
    proc = subprocess.Popen([sys.executable, "-m", "zimi", "serve", "--port", str(port)], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_for_server(port):
            pytest.skip("the games library did not start")
        yield {"url": "http://127.0.0.1:%d" % port, "zim": str(zim)}
    finally:
        proc.terminate()


@pytest.fixture(scope="module")
def playwright_driver():
    """One Playwright driver for the module: a second sync_playwright() started while the first is still open (the WebKit and the
    Chromium fixtures each held one) fails with "Sync API inside the asyncio loop"."""
    with sync_playwright() as p:
        yield p


@pytest.fixture(scope="module")
def browser(playwright_driver):
    try:
        b = playwright_driver.webkit.launch()
    except Exception as e:
        pytest.skip("WebKit is not installed: %s" % e)
    yield b
    b.close()


@pytest.fixture(scope="module")
def chromium(playwright_driver):
    """The Sky Detective checks need no WebKit quirk, so they run wherever Chromium does (CI has no WebKit)."""
    try:
        b = playwright_driver.chromium.launch(args=WEBGL_ARGS)
    except Exception as e:
        pytest.skip("Chromium is not installed: %s" % e)
    yield b
    b.close()


def _open(browser, zimi, path, viewport=PHONE, scheme="dark", touch=True):
    ctx = browser.new_context(viewport=viewport, has_touch=touch, is_mobile=touch, color_scheme=scheme)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(zimi["url"] + "/?a=" + urllib.parse.quote("zimi_games/" + path, safe=""))
    page.locator("#reader.open").wait_for(timeout=WAIT)
    return ctx, page, errors


def _frame(page):
    page.wait_for_function("() => { const f = document.getElementById('reader-frame'); return !!f && /\\/w\\/zimi_games\\//.test(f.contentWindow.location.pathname); }", timeout=WAIT)
    return next(f for f in page.frames if "/w/zimi_games/" in f.url)


def _shelf(browser, zimi, viewport=PHONE, view="lobby", touch=True):
    ctx = browser.new_context(viewport=viewport, has_touch=touch, is_mobile=touch, color_scheme="dark")
    ctx.add_init_script("try { localStorage.setItem('zimi.games.view', %s); } catch (e) {}" % json.dumps(view))
    page = ctx.new_page()
    page.goto(zimi["url"] + "/?a=" + urllib.parse.quote("zimi_games/index.html", safe=""))
    page.locator("#reader.open").wait_for(timeout=WAIT)
    f = _frame(page)
    f.wait_for_selector(".sh-nav .sh-chip", state="attached", timeout=WAIT)
    f.wait_for_function("() => document.querySelector('.sh-main') && !document.querySelector('.sh-wait')", timeout=WAIT)
    return ctx, page, f
