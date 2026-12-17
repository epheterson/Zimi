"""The win cascade's trails fade: deep into a 52-card cascade the table is still mostly table, not a smear of card edges.

Solitaire one move from a win (?debug=win), the King of Spades tapped home on a phone, the cascade's canvas read at 2 s, 6 s
and 12 s: the share of the screen it covers stays small once the trails would have piled up. Without the fade every frame's
card stays on the canvas and by 6 s most of the screen is covered.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_cascade_trail_browser.py -v
Frames for a look: ZIMI_CASCADE_SHOTS=<dir> saves the phone screen at each mark.
"""

import functools
import http.server
import os
import threading

import pytest

from tests.phonekit import PHONE_VIEW as PHONE  # noqa: E402

GAMES = os.environ.get("ZIMI_GAMES_DIR") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games"
)
MARKS_S = (2, 6, 12)
# Most a canvas may cover once trails have had time to pile up (6 s on): the flying cards and their last second or so of trail.
# (Faded: about a third. Unfaded: about four fifths by 6 s.)
MAX_COVER_LATE = 0.5

COVER = """() => {
  const c = document.querySelector('.zc-cascade');
  if (!c) return null;
  const px = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
  let on = 0;
  for (let i = 3; i < px.length; i += 16) if (px[i] > 64) on++;   // every fourth pixel's alpha
  return on / (px.length / 16);
}"""


@pytest.fixture(scope="module")
def site():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=GAMES)
    handler.log_message = lambda *a, **k: None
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


@pytest.mark.browser
@pytest.mark.slow
def test_cascade_trails_fade(browser, site):
    ctx = browser.new_context(viewport=PHONE, device_scale_factor=2, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(site + "solitaire.html?debug=win")
    king = pg.evaluate("() => ZimiCards.make(13, 3)")
    card = pg.locator('.zc-card[data-id="%d"]' % king)
    card.wait_for(state="visible", timeout=10000)
    pg.wait_for_timeout(800)
    box = card.bounding_box()
    pg.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    pg.wait_for_selector(".zc-cascade", timeout=15000)
    start = pg.evaluate("() => performance.now()")
    shots = os.environ.get("ZIMI_CASCADE_SHOTS")
    cover = {}
    for s in MARKS_S:
        pg.wait_for_function("(t) => performance.now() >= t", arg=start + s * 1000, timeout=(s + 10) * 1000, polling=50)
        cover[s] = pg.evaluate(COVER)
        if shots:
            pg.screenshot(path=os.path.join(shots, "cascade_%02ds.png" % s))
    assert cover[MARKS_S[0]], "the cascade drew nothing in its first seconds: %r" % cover
    for s in MARKS_S[1:]:
        assert cover[s] is not None and cover[s] <= MAX_COVER_LATE, "the trails bury the table at %d s: %r" % (s, cover)
    assert not errors, errors
    ctx.close()
