"""Shared by the modules that build on games daily browser: what they take from it lives here, so no test module imports another."""

import functools
import http.server
import json
import os
import threading
import pytest
GAMES = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "zimi",
    "builtin",
    "games",
)
SERVER_DAY = "2026-11-04"


class _Handler(http.server.SimpleHTTPRequestHandler):
    """The games folder, as Zimi serves it, with the server's day at /games-day when the test asks for one."""

    day = SERVER_DAY

    def do_GET(self):
        if self.path.split("?")[0] == "/games-day":
            if not self.day:
                self.send_error(404)
                return
            body = json.dumps({"day": self.day}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def log_message(self, *a, **k):
        pass


@pytest.fixture(scope="module")
def site():
    handler = functools.partial(_Handler, directory=GAMES)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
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


def pick_room(page, room):
    """Go to a room by its address, as a bookmark does: the kids room is closed and has no room switcher to choose from."""
    page.evaluate("(r) => { location.hash = 'room=' + r; }", room)
    page.wait_for_function("(r) => document.querySelector('.ar-shelf').dataset.room === r", arg=room)
