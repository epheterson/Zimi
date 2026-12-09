"""FreeCell's Hint in the bar is one bulb with a name, and the hint's glow is a ring that shows on pale cards.

A playtester saw two bulbs and no label on FreeCell's Hint (the page's own icon and the shell's, no text), and a glow too
thin to find on white cards in the dark theme.

Run: pytest tests/test_games_freecell_hint_browser.py -v
"""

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


def _page(browser, site, scheme="dark", lang="en"):
    ctx = browser.new_context(
        viewport={"width": 390, "height": 844},
        device_scale_factor=2,
        is_mobile=True,
        has_touch=True,
        color_scheme=scheme,
    )
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.goto(site + "freecell.html#lang=" + lang)
    pg.wait_for_selector(".zc-card", state="attached", timeout=15000)
    pg.wait_for_timeout(1500)
    return pg


# Hint is the bar's button in every game that has one, so FreeCell's is no longer a Menu tile: the same promise (one bulb,
# named, a full target) is now kept in the bar.
BAR_HINT = """() => {
  const b = document.getElementById('zc-hint'), r = b.getBoundingClientRect();
  const drawn = [...b.children].filter(c => getComputedStyle(c).display !== 'none').length;
  return { inBar: !!b.closest('.ar-bar'), inSheet: !!b.closest('.gs-sheet'), ownIcons: drawn, mask: getComputedStyle(b, '::before').maskImage !== 'none',
           name: b.getAttribute('aria-label'), w: r.width, h: r.height };
}"""


def test_the_bars_hint_is_one_icon_with_its_name(browser, site):
    pg = _page(browser, site)
    got = pg.evaluate(BAR_HINT)
    assert got["inBar"] and not got["inSheet"], got
    assert got["ownIcons"] == 0 and got["mask"] and got["name"] == "Hint", got  # the page's own bulb is not drawn beside the bar's
    assert got["w"] == 44 and got["h"] == 44, got
    pg.click(".gs-menu-btn")
    pg.wait_for_selector(".gs-sheet:not([hidden])")
    assert pg.locator(".gs-sheet #zc-hint").count() == 0
    if os.environ.get("SHOTS"):
        pg.screenshot(path=os.path.join(os.environ["SHOTS"], "freecell-menu-hint.png"))


def test_the_bars_hint_is_named_in_the_players_language(browser, site):
    pg = _page(browser, site, lang="es")
    assert pg.evaluate(BAR_HINT)["name"] == "Pista"


def test_the_hints_glow_is_a_ring_that_shows_on_a_pale_card(browser, site):
    pg = _page(browser, site)
    # The tile is in the page before the deal has settled and its handler may not answer yet (a slow runner): ask again until it does.
    for _ in range(8):
        pg.evaluate("() => document.getElementById('zc-hint').click()")
        try:
            pg.wait_for_selector(".zc-card.zc-glow", timeout=2500)
            break
        except Exception:
            continue
    pg.wait_for_selector(".zc-card.zc-glow", timeout=5000)
    shadow = pg.evaluate(
        "() => getComputedStyle(document.querySelector('.zc-card.zc-glow')).boxShadow"
    )
    # a solid ring of the accent at least three pixels out, then the blur
    assert "0px 0px 0px 4px" in shadow, shadow
    if os.environ.get("SHOTS"):
        pg.screenshot(path=os.path.join(os.environ["SHOTS"], "freecell-hint-glow.png"))
