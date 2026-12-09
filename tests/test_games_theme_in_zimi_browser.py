"""A game opened inside Zimi wears Zimi's theme, whole: never one face for its ground and the other for its tiles.

Zimi asks a framed page for a face by rewriting the page's prefers-color-scheme queries. A game's neutrals sit in an imported
sheet that the rewrite did not reach, so on a device whose scheme differed from the face asked for, the ink followed the device
and the tiles followed Zimi: letters at about 1.2:1 on the keyboards of the word games, and 2048's tiles inverted. Three
promises here, on a real server with the games ZIM built from the working tree:
- under every pairing of Zimi's theme and the device's scheme, the game's root says Zimi's theme and its keys can be read;
- a game follows Zimi's theme, not the theme articles were pinned to;
- changing Zimi's theme while a game is open changes the game.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_theme_in_zimi_browser.py -v
"""

import os
import sys
import urllib.parse

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.phonekit import set_app_theme  # noqa: E402
from tests.kit_games_final_fixes import PHONE, WAIT, chromium, playwright_driver, zimi  # noqa: E402,F401

AA_TEXT = 4.5   # WCAG AA for text of ordinary size
# What a player has to read in each game: the keyboard's letters, 2048's numbered tiles.
READ = [("fiveletters.html", ".fl-key"), ("letterbyletter.html", ".lb-key"), ("minicrossword.html", ".cw-key"), ("2048.html", ".tf-board [class*='t']:not(.tf-slot)")]
FACE = """(sel) => {
  const lum = c => { const m = c.match(/[\\d.]+/g).map(Number), f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(m[0]) + 0.7152 * f(m[1]) + 0.0722 * f(m[2]); };
  const painted = el => { for (; el; el = el.parentElement) { const b = getComputedStyle(el).backgroundColor; if (!/rgba\\(0, 0, 0, 0\\)|transparent/.test(b)) return b; } return 'rgb(255, 255, 255)'; };
  const root = document.documentElement, worst = { ratio: 99 };
  for (const e of document.querySelectorAll(sel)) {
    if (!e.getClientRects().length || !e.textContent.trim()) continue;
    const fg = getComputedStyle(e).color, bg = painted(e), a = lum(fg), b = lum(bg), ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    if (ratio < worst.ratio) { worst.ratio = ratio; worst.fg = fg; worst.bg = bg; worst.text = e.textContent.trim(); }
  }
  return { theme: root.getAttribute('data-theme'), groundIsDark: lum(getComputedStyle(document.body).backgroundColor) < 0.2,
           scheme: getComputedStyle(root).colorScheme, worst: worst };
}"""


def _game_frame(page, game):
    """The reader's frame once the game in it is up."""
    page.locator("#reader.open").wait_for(timeout=WAIT)
    page.wait_for_function(
        "g => { try { const w = document.getElementById('reader-frame').contentWindow; return w.location.pathname.endsWith('/' + g) && w.document.documentElement.classList.contains('gs-ready'); } catch (e) { return false; } }",
        arg=game, timeout=WAIT)
    return next(f for f in page.frames if f is not page.main_frame and f.url.split("?")[0].split("#")[0].endswith("/" + game))


def _open(chromium, zimi, game, app, device, articles=None):
    ctx = chromium.new_context(viewport=PHONE, has_touch=True, is_mobile=True, color_scheme=device)
    page = ctx.new_page()
    page.goto(zimi["url"] + "/")
    set_app_theme(page, app, articles, timeout=WAIT)
    page.goto(zimi["url"] + "/?a=" + urllib.parse.quote("zimi_games/" + game, safe=""))
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == app, "Zimi itself did not take the theme"
    return ctx, page, _game_frame(page, game)


@pytest.mark.parametrize("game,sel", READ)
@pytest.mark.parametrize("app,device", [("light", "light"), ("light", "dark"), ("dark", "light"), ("dark", "dark")])
def test_a_game_inside_zimi_wears_zimis_theme_whole(chromium, zimi, game, sel, app, device):
    ctx, page, frame = _open(chromium, zimi, game, app, device)
    frame.wait_for_selector(sel, state="attached")
    got = frame.evaluate(FACE, sel)
    assert got["theme"] == app, "%s: Zimi is %s on a %s device, the game says %s" % (game, app, device, got["theme"])
    assert got["groundIsDark"] == (app == "dark"), "%s: the game's ground is not Zimi's (%s)" % (game, got)
    assert got["worst"]["ratio"] >= AA_TEXT, "%s, Zimi %s on a %s device: %s" % (game, app, device, got["worst"])
    ctx.close()


@pytest.mark.parametrize("app,articles", [("light", "dark"), ("dark", "light")])
def test_a_game_follows_zimi_not_the_theme_articles_were_pinned_to(chromium, zimi, app, articles):
    ctx, page, frame = _open(chromium, zimi, "fiveletters.html", app, "light", articles)
    got = frame.evaluate(FACE, ".fl-key")
    assert got["theme"] == app and got["groundIsDark"] == (app == "dark"), got
    assert got["scheme"] == app, "the frame's controls are drawn for %s under a %s game" % (got["scheme"], app)
    assert got["worst"]["ratio"] >= AA_TEXT, got["worst"]
    ctx.close()


def test_changing_zimis_theme_changes_the_open_game(chromium, zimi):
    ctx, page, frame = _open(chromium, zimi, "2048.html", "light", "dark")
    assert frame.evaluate("document.documentElement.getAttribute('data-theme')") == "light"
    set_app_theme(page, "dark", timeout=WAIT)
    frame.wait_for_function("() => document.documentElement.getAttribute('data-theme') === 'dark'")
    got = frame.evaluate(FACE, ".tf-board [class*='t']:not(.tf-slot)")
    assert got["groundIsDark"] and got["worst"]["ratio"] >= AA_TEXT, got
    ctx.close()
