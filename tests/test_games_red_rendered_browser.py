"""Red (the night theme) as it renders: the two sides a game tells apart by colour still differ in lightness on the page.

test_a11y_red_pairs.py reads the tokens; this opens each game in Red, brings the two elements on screen and reads what the browser
paints for them. A blanket picture filter over a game's board or pieces (--red-picture) collapses its own two reds into one dark
maroon, whatever its tokens say, so an element under such a filter fails here whatever its colour property reads.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_red_rendered_browser.py -v
"""

import io
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from games_wait import shell_ready  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.phonekit import phone_args, PHONE_VIEW  # noqa: E402
import a11ykit as K  # noqa: E402

MIN_RATIO = 1.5

# What the page paints for an element: its colour property, and whether a picture filter (grayscale, sepia, hue-rotate) sits on it,
# on an ancestor or on anything drawn inside it.
PAINT = """([sel, prop]) => {
  const el = document.querySelector(sel);
  if (!el) return null;
  el.scrollIntoView({block: 'center'});
  const grey = e => /sepia|grayscale|hue-rotate/.test(getComputedStyle(e).filter);
  let filtered = [el, ...el.querySelectorAll('*')].some(grey);
  for (let a = el.parentElement; a; a = a.parentElement) if (grey(a)) filtered = true;
  return {colour: getComputedStyle(el)[prop], filtered};
}"""

# A mark a game draws only mid-play, put on the game's own board the way the game writes it, where the UI cannot get one cheaply.
PUT = """([host, markup]) => document.querySelector(host).insertAdjacentHTML('beforeend', markup)"""


def _open(browser, served, game):
    ctx = browser.new_context(**phone_args(PHONE_VIEW))
    ctx.add_init_script("localStorage.setItem('zimi_app_theme', 'red')")
    page = ctx.new_page()
    page.goto("%s/%s" % (served, game), wait_until="domcontentloaded")
    shell_ready(page)
    assert page.evaluate("() => document.documentElement.classList.contains('night-red')"), "the page did not take Red"
    return ctx, page


def _centre(locator):
    """The mean colour of the middle of an element's screenshot, as 'rgb(r, g, b)'."""
    Image = pytest.importorskip("PIL.Image")
    im = Image.open(io.BytesIO(locator.screenshot())).convert("RGB")
    w, h = im.size
    box = im.crop((int(w * 0.35), int(h * 0.35), int(w * 0.65), int(h * 0.65))).resize((1, 1), Image.BOX)
    return "rgb(%d, %d, %d)" % box.getpixel((0, 0))


def _hex(page):
    page.locator("#wk-board [role=gridcell], #wk-board button").nth(40).click()
    page.wait_for_selector(".hx-cell.s2", state="attached", timeout=15000)


def _fourinarow(page):
    page.locator("#wk-board .fr-col").nth(3).click()
    page.wait_for_selector("#fr-discs .fr-disc ~ .fr-disc", state="attached", timeout=15000)


def _reversi(page):
    page.wait_for_selector(".rv-disc.b ~ *, .rv-disc.w", state="attached", timeout=15000)


def _dotsandboxes(page):
    page.evaluate(PUT, ["#db-boxes", '<rect x="5" y="5" width="40" height="40" style="fill:var(--db-a)" class="db-box db-a"/>'
                                    '<rect x="55" y="5" width="40" height="40" style="fill:var(--db-b)" class="db-box db-b"/>'])


def _goproblems(page):
    page.wait_for_selector("#gp-board svg", state="attached", timeout=15000)
    page.evaluate(PUT, ["#gp-board svg", '<circle cx="9" cy="9" r="5" fill="var(--gp-good)" class="t-good"/>'
                                         '<circle cx="30" cy="9" r="5" fill="none" stroke="var(--gp-mark)" class="t-mark"/>'])


def _fiveletters(page):
    # against ABODE, CRANE scores A as present, E as correct and C, R, N as absent
    page.wait_for_function("() => window.__five && window.__five.game")
    page.evaluate("() => { __five.game.answer = 'abode'; }")
    page.keyboard.type("crane")
    page.keyboard.press("Enter")
    page.wait_for_selector(".fl-tile.correct", state="attached", timeout=15000)


def _wait(sel):
    return lambda page: page.wait_for_selector(sel, state="attached", timeout=15000)


# game page, drive, (element, property) of side A, (element, property) of side B
CASES = {
    "hex": ("hex.html", _hex, (".hx-cell.s1", "fill"), (".hx-cell.s2", "fill")),
    "hex score pips": ("hex.html", _hex, (".wk-pip", "backgroundColor"), (".wk-who:nth-child(2) .wk-pip", "backgroundColor")),
    "dotsandboxes": ("dotsandboxes.html", _dotsandboxes, (".db-box.db-a", "fill"), (".db-box.db-b", "fill")),
    "janggi": ("janggi.html", _wait(".jg-pc.han"), (".jg-pc:not(.han)", "color"), (".jg-pc.han", "color")),
    "xiangqi": ("xiangqi.html", _wait(".xq-pc.b"), (".xq-pc.r", "color"), (".xq-pc.b", "color")),
    "goproblems": ("goproblems.html", _goproblems, (".t-good", "fill"), (".t-mark", "stroke")),
    "fiveletters correct/absent": ("fiveletters.html", _fiveletters, (".fl-tile.correct", "backgroundColor"), (".fl-tile.absent", "backgroundColor")),
    "fiveletters present/absent": ("fiveletters.html", _fiveletters, (".fl-tile.present", "backgroundColor"), (".fl-tile.absent", "backgroundColor")),
    "fiveletters correct/present": ("fiveletters.html", _fiveletters, (".fl-tile.correct", "backgroundColor"), (".fl-tile.present", "backgroundColor")),
    "fourinarow": ("fourinarow.html", _fourinarow, ("#fr-discs .fr-disc:nth-child(1) circle", "fill"), ("#fr-discs .fr-disc:nth-child(2) circle", "fill")),
    "reversi discs": ("reversi.html", _reversi, (".rv-disc.b", "pixel"), (".rv-disc.w", "pixel")),
    "cards (suits)": ("hearts.html", _wait(".zc-card.zc-red .zc-face"), (".zc-card.zc-red:not(:has(.zc-ct)) .zc-face", "color"), (".zc-card:not(.zc-red, .zc-down):not(:has(.zc-ct)) .zc-face", "color")),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_two_sides_differ_in_what_red_paints(browser, served, name):  # noqa: F811
    game, drive, a, b = CASES[name]
    ctx, page = _open(browser, served, game)
    try:
        drive(page)
        pa, pb = page.evaluate(PAINT, list(a)), page.evaluate(PAINT, list(b))
        assert pa and pb, "%s: an element is not on the page (%s, %s)" % (name, pa, pb)
        assert not pa["filtered"] and not pb["filtered"], "%s: a picture filter sits on a side: %s %s" % (name, pa, pb)
        for p, side in ((pa, a), (pb, b)):
            if side[1] == "pixel":   # a gradient or a picture has no colour property: the centre of the element as rendered
                p["colour"] = _centre(page.locator(side[0]).first)
        ratio = K.contrast(K.parse(pa["colour"]), K.parse(pb["colour"]))
        print("%s: %s against %s = %.2f" % (name, pa["colour"], pb["colour"], ratio))
        assert ratio >= MIN_RATIO, "%s: %s against %s is %.2f" % (name, pa["colour"], pb["colour"], ratio)
    finally:
        ctx.close()


# Every drawn colour inside a game's board or pieces, with the picture filters off: a game that paints its own Red has none that is
# not red (green or blue above this, of 255, is a hue or a light grey, which Red has no place for).
NON_RED = """(sel) => {
  const bad = new Set();
  for (const host of document.querySelectorAll(sel)) for (const e of [host, ...host.querySelectorAll('*')]) {
    const c = getComputedStyle(e);
    for (const [k, v] of [['fill', c.fill], ['stroke', c.stroke], ['background', c.backgroundColor], ['color', c.color]]) {
      const m = v.match(/rgba?\\(([^)]*)\\)/);
      if (!m) continue;
      const [r, g, b, a = 1] = m[1].split(',').map(Number);
      if (a > 0.1 && Math.max(g, b) > 50 && (k !== 'color' || e.textContent.trim())) bad.add(k + ' ' + v + ' ' + e.tagName + '.' + (e.getAttribute('class') || ''));
    }
  }
  return [...bad].slice(0, 6);
}"""

OWN_RED = {   # the games that paint their own Red, and the host of their board or pieces
    "hex.html": "#wk-board", "dotsandboxes.html": "#wk-board", "fourinarow.html": "#wk-board", "go.html": "#wk-board",
    "gomoku.html": "#wk-board", "morris.html": "#wk-board", "backgammon.html": "#wk-board", "ur.html": "#ur-board",
    "janggi.html": ".jg-board", "xiangqi.html": ".xq-board", "goproblems.html": "#gp-board", "reversi.html": ".rv-board",
}


@pytest.mark.parametrize("game", sorted(OWN_RED))
def test_a_game_with_its_own_red_has_no_colour_but_red(browser, served, game):  # noqa: F811
    ctx, page = _open(browser, served, game)
    try:
        page.wait_for_selector(OWN_RED[game] + " *", state="attached", timeout=15000)
        assert not page.evaluate(NON_RED, OWN_RED[game])
    finally:
        ctx.close()


def test_coloring_crayons_take_the_red_picture(browser, served):  # noqa: F811
    """The twelve crayons are drawn colours on a page of Red: each one sits under the picture filter, like the paper."""
    ctx, page = _open(browser, served, "coloring.html")
    try:
        page.locator("#cb-book button").first.click()
        page.wait_for_selector(".cb-swatch", state="visible", timeout=15000)
        swatches = page.evaluate("() => [...document.querySelectorAll('.cb-swatch')].map(e => getComputedStyle(e).filter)")
        assert len(swatches) == 12 and all("sepia" in f for f in swatches), swatches
    finally:
        ctx.close()
