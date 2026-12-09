"""Shared by the modules that build on games persist browser: what they take from it lives here, so no test module imports another."""

import functools
import http.server
import os
import threading
import sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import becomes, frames, game_ready, savable, truthy, visible  # noqa: E402
pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402
GAMES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games")
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
COMPUTER_TURN_MS = 120000   # a ceiling for the computer to answer on a loaded machine
# The card the person may play now (a card to play, or to put down after picking up the turned card), or null when it is not their turn.
EUCHRE_MY_CARD = ("(() => { const s = ZimiEuchre.session.state; "
                  "if (s.phase === 'discard' && s.dealer === 0) return s.hands[0][0]; "
                  "return s.phase === 'play' && s.turn === 0 && s.trick.length < 4 ? (ZimiEuchre.legalPlays(s, 0)[0] ?? null) : null; })()")


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    """The Games as their ZIM is built: the folder plus Zimi's footer files and the build year (what ownzims adds)."""
    import shutil

    from zimi import almanacstage

    folder = str(tmp_path_factory.mktemp("games"))
    shutil.copytree(GAMES, folder, dirs_exist_ok=True)
    almanacstage.copy_shared(folder)
    with open(os.path.join(folder, "zimibuild.js"), "w") as f:
        f.write("window.ZIMI_BUILT_YEAR = 2031;\n")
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


def tap(page, locator):
    """A tap at the middle of the element, as a finger would (the cards and slots are not buttons to the DOM).

    Waits for the element to be on screen first, and lets the page turn two frames after, so what the tap painted has landed."""
    locator.wait_for(state="visible")
    box = locator.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    frames(page)


def leave(page, position):
    """Hide the page and read the position in the same breath: the save and the read see one table, and a running game is paused."""
    return page.evaluate("(() => { window.dispatchEvent(new Event('pagehide')); return " + position + "; })()")
