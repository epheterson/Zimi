"""Shared by the modules that build on games court fill browser: what they take from it lives here, so no test module imports another."""

import functools
import http.server
import os
import sys
import threading
import pytest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import GAMES, browser  # noqa: E402,F401
pytest.importorskip("playwright")


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def served():
    handler = functools.partial(
        _Quiet, directory=os.environ.get("ZIMI_GAMES_DIR", GAMES)
    )
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % srv.server_address[1]
    srv.shutdown()


LAYOUT = (
    "[...document.querySelectorAll('.zc-card:not(.zc-off)')].map(c => { const r = c.getBoundingClientRect(); "
    "const f = c.querySelector('.zc-ct-row .zc-rule'); return [c.dataset.id, r.x, r.y, r.width, f ? f.getBoundingClientRect().height : 0, document.fonts.status].join(); }).join('|')"
)
NOT_DEALING = "() => !document.querySelector('.zc-dealing')"
