"""Shared by the modules that build on games trick fixtures: what they take from it lives here, so no test module imports another."""

import functools
import http.server
import os
import sys
import threading
import pytest
pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
GAMES = os.environ.get("ZIMI_GAMES_DIR") or os.path.join(os.path.dirname(HERE), "zimi", "builtin", "games")  # (a copy with a deliberate change proves the fixtures notice)
FIXTURES = os.path.join(HERE, "fixtures", "games_tricks")
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
STEP_MS = 100  # the fake clock moves this far between two looks at the table
INIT = """
(() => {
  let rng = null;
  const seed = %(seed)d;
  Math.random = function () {
    if (!rng) { if (!window.ZimiUtil) throw new Error('util.js is not loaded'); rng = window.ZimiUtil.mulberry32(seed); }
    return rng();
  };
})();
"""


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    """The Games as their ZIM is built: the folder plus Zimi's footer files from static/ (the Menu's credit line)."""
    import shutil

    from zimi import almanacstage

    folder = str(tmp_path_factory.mktemp("games"))
    shutil.copytree(GAMES, folder, dirs_exist_ok=True)
    almanacstage.copy_shared(folder)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=folder)
    handler.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % srv.server_address[1]
    srv.shutdown()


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
