"""Shared by the modules that build on games pc ends browser: what they take from it lives here, so no test module imports another."""

import functools
import http.server
import os
import sys
import threading
import pytest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402
pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402
GAMES = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "zimi",
    "builtin",
    "games",
)
from tests.phonekit import PHONE_VIEW as PHONE  # noqa: E402
from tests.phonekit import phone_args  # noqa: E402
END = ".ar-sheet.gs-end"


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k):
        pass


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    """The Games as their ZIM is built: the folder plus Zimi's footer files and the build year (what ownzims adds)."""
    import shutil

    from zimi import almanacstage

    folder = str(tmp_path_factory.mktemp("games"))
    shutil.copytree(GAMES, folder, dirs_exist_ok=True)
    almanacstage.copy_shared(folder)
    with open(os.path.join(folder, "zimibuild.js"), "w") as f:
        f.write("window.ZIMI_BUILT_YEAR = 2031;\n")
    srv = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(_Quiet, directory=folder)
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % srv.server_address[1]
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            pytest.skip("Chromium is not installed: %s" % e)
        yield b
        b.close()


def _open(browser, base, page, query="debug", init=None):
    ctx = browser.new_context(**phone_args(PHONE))
    if init:
        ctx.add_init_script(init)
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("console", lambda m: pg.errors.append(m.text) if m.type == "error" else None)
    pg.goto("%s/%s.html?%s" % (base, page, query))
    shell_ready(pg)
    return pg
