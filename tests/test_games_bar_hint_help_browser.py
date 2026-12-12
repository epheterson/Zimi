"""Hint and Help are the same two buttons in every game's bar, and a game's main action sits right under its board.

- The bar's buttons stand in one order in every game: Undo or Pause, Hint, Help, Menu. Hint is there only in a game that has a
  hint, Help only in a game that has rules; each is a 44 px square with a name a screen reader can say, in every language.
- The game's own Hint button is that bar button (its handler and its disabled state are the game's): none is left in the page.
- Help opens How to play. Hints off (Settings) takes Hint away.
- The row holding a game's main action (Roll, Shoot, Check) follows what it acts on, not the bottom edge of the screen.
- Inside Zimi the reader's header carries the same buttons in the same order, and they act on the game.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_bar_hint_help_browser.py -v
"""

import os
import sys
import urllib.parse

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import frames, shell_ready  # noqa: E402
from tests.kit_games_final_fixes import PHONE, chromium, playwright_driver, zimi  # noqa: E402,F401
from tests.kit_games_persist_browser import served  # noqa: E402,F401

TARGET_PX = 44
UNDER_PX = 24        # "right under": the column's own gap and a line of status at most
FREE_BELOW_PX = 60   # a row with this much room under it is not docked at the bottom edge
# page, has a hint
BARS = [
    ("ur", True), ("go", True), ("chesspuzzles", True), ("hnefatafl", True), ("sudoku", True), ("freecell", True),
    ("mahjong", True), ("kakuro", True), ("shutthebox", False), ("yacht", False), ("solitaire", False), ("puzzles/flip", False),
]
# page, its main action, what the action follows
ACTIONS = [
    ("ur", "#ur-roll", "#ur-dice"),
    ("pig", "#pg-roll", None),
    ("shutthebox", "#st-roll", None),
    ("tenthousand", "#tt-roll", None),
    ("carrom", "#cr-shoot", None),
    ("chesspuzzles", "#cp-next", "#cp-status"),
    ("polyominoes", "#po-place", None),
    ("walls", "#wl-place", None),
    ("whoisit", "#wi-guess", None),
    ("fourfold", "#ff-give", None),
    ("colortrail", "#ct-draw", None),
    ("courtier", "#cr-play", None),
]

BAR = """() => {
  const kind = b => b.classList.contains('gs-menu-btn') ? 'menu' : b.classList.contains('gs-bar-help') ? 'help' : b.classList.contains('gs-bar-hint') ? 'hint'
    : /undo$/.test(b.id) ? 'undo' : /redo$/.test(b.id) ? 'redo' : /pause$/.test(b.id) ? 'pause' : b.id || b.className;
  const seen = b => { const s = getComputedStyle(b); return s.display !== 'none' && b.getBoundingClientRect().width > 0; };
  const btns = [...document.querySelectorAll('.ar-bar > button')].filter(seen).sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left);
  const box = sel => { const b = document.querySelector('.ar-bar ' + sel); if (!b || !seen(b)) return null; const r = b.getBoundingClientRect();
    return { w: r.width, h: r.height, name: (b.getAttribute('aria-label') || b.textContent).trim(), ink: getComputedStyle(b, '::before').maskImage || getComputedStyle(b, '::before').webkitMaskImage }; };
  const main = document.querySelector('main');
  return { order: btns.map(kind), hint: box('.gs-bar-hint'), help: box('.gs-bar-help'),
           inPage: main ? [...main.querySelectorAll('button[id$="-hint"]')].length : 0,
           emptyRows: main ? [...main.children].filter(e => !e.children.length && !e.textContent.trim() && e.getBoundingClientRect().height > 0 && /controls|actionrow|pl-row/.test(e.className)).length : 0 };
}"""


def phone_page(browser, url):  # noqa: F811
    ctx = browser.new_context(viewport=PHONE, has_touch=True, is_mobile=True, reduced_motion="reduce")
    page = ctx.new_page()
    page.goto(url)
    return ctx, page


@pytest.mark.parametrize("name,has_hint", BARS)
def test_the_bar_has_hint_and_help_in_one_order(chromium, served, name, has_hint):  # noqa: F811
    ctx, page = phone_page(chromium, "%s/%s.html" % (served, name))
    shell_ready(page)
    frames(page, 4)
    bar = page.evaluate(BAR)
    ctx.close()
    want = [k for k in ("undo", "redo", "pause", "hint", "help", "menu") if k in bar["order"]]
    assert bar["order"] == want, "%s: the bar's buttons are out of order %s" % (name, bar["order"])
    assert ("hint" in bar["order"]) == has_hint, "%s: %s" % (name, bar["order"])
    assert "help" in bar["order"] and bar["order"][-1] == "menu", "%s: %s" % (name, bar["order"])
    for key in ("hint", "help") if has_hint else ("help",):
        b = bar[key]
        assert abs(b["w"] - TARGET_PX) <= 0.5 and abs(b["h"] - TARGET_PX) <= 0.5, "%s: %s is not a 44 px square %s" % (name, key, b)
        assert b["name"], "%s: %s has no name" % (name, key)
        assert "svg" in b["ink"], "%s: %s draws no icon %s" % (name, key, b)
    assert bar["inPage"] == 0, "%s: a Hint button is still in the page" % name
    assert bar["emptyRows"] == 0, "%s: the row Hint left stands empty" % name


def test_help_opens_how_to_play_and_hint_is_the_games_own(chromium, served):  # noqa: F811
    ctx, page = phone_page(chromium, "%s/sudoku.html" % served)
    shell_ready(page)
    page.click(".ar-bar .gs-bar-help")
    page.wait_for_selector(".ar-sheet:not([hidden])")
    assert "How to play" in page.inner_text(".ar-sheet:not([hidden])")
    page.evaluate("ZimiShell.closeMenu()")
    assert page.evaluate("document.querySelector('.ar-bar .gs-bar-hint').id") == "su-hint"
    page.evaluate(HEARD)
    page.click(".ar-bar .gs-bar-hint")
    assert page.evaluate("window.__hints") == 1, "the bar's Hint did not reach the game"
    ctx.close()


def test_hints_off_takes_the_hint_button_away(chromium, served):  # noqa: F811
    ctx, page = phone_page(chromium, "%s/go.html" % served)
    shell_ready(page)
    assert "hint" in page.evaluate(BAR)["order"]
    page.evaluate("ZimiShell.settings.set('hints', 'off')")
    frames(page, 2)
    assert "hint" not in page.evaluate(BAR)["order"]
    ctx.close()


@pytest.mark.parametrize("lang,word", [("es", "Cómo se juega"), ("de", "Spielanleitung"), ("ar", "طريقة اللعب")])
def test_help_says_its_name_in_the_games_language(chromium, served, lang, word):  # noqa: F811
    ctx, page = phone_page(chromium, "%s/ur.html#lang=%s" % (served, lang))
    shell_ready(page)
    page.wait_for_function("(w) => document.querySelector('.ar-bar .gs-bar-help').getAttribute('aria-label') === w", arg=word)
    ctx.close()


@pytest.mark.parametrize("name,action,after", ACTIONS)
def test_the_main_action_sits_under_its_board(chromium, served, name, action, after):  # noqa: F811
    ctx, page = phone_page(chromium, "%s/%s.html" % (served, name))
    shell_ready(page)
    page.wait_for_selector(action, state="attached")
    frames(page, 4)
    m = page.evaluate(
        """([action, after]) => {
          const main = document.querySelector('main'), btn = document.querySelector(action);
          let row = btn; while (row.parentElement !== main) row = row.parentElement;
          const seen = e => e.getBoundingClientRect().height > 0;
          const kids = [...main.children].filter(seen), at = kids.indexOf(row);
          const prev = after ? document.querySelector(after) : kids[at - 1];
          return { gap: row.getBoundingClientRect().top - prev.getBoundingClientRect().bottom, below: innerHeight - btn.getBoundingClientRect().bottom,
                   over: kids[0].getBoundingClientRect().top - document.querySelector('.ar-bar').getBoundingClientRect().bottom, fits: document.documentElement.scrollHeight <= innerHeight };
        }""",
        [action, after],
    )
    ctx.close()
    assert 0 <= m["gap"] <= UNDER_PX, "%s: the action is not right under what it acts on %s" % (name, m)
    if m["fits"] and m["over"] >= FREE_BELOW_PX:
        assert m["below"] >= FREE_BELOW_PX, "%s: the action is docked at the bottom edge, away from the board %s" % (name, m)


HEARD = "window.__hints = 0; document.getElementById('su-hint').addEventListener('click', () => { window.__hints += 1; })"   # the game's own button hears the tap
HEAD = """() => { const ids = ['game-act-btn', 'game-hint-btn', 'game-help-btn', 'game-menu-btn'];
  return ids.map(id => document.getElementById(id)).filter(b => b && !b.hidden && b.getBoundingClientRect().width > 0)
    .sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left)
    .map(b => ({ id: b.id, w: Math.round(b.getBoundingClientRect().width), h: Math.round(b.getBoundingClientRect().height), name: b.getAttribute('aria-label'), off: b.disabled })); }"""


def open_in_zimi(browser, zimi, game, locale="en-US"):  # noqa: F811
    ctx = browser.new_context(viewport=PHONE, has_touch=True, is_mobile=True, locale=locale)
    page = ctx.new_page()
    page.goto(zimi["url"] + "/?a=" + urllib.parse.quote("zimi_games/" + game, safe=""))
    page.locator("#reader.open").wait_for(timeout=60000)
    page.wait_for_function("() => document.body.classList.contains('game-page') && !document.getElementById('game-menu-btn').hidden", timeout=60000)
    return ctx, page


@pytest.mark.parametrize("game,want", [
    ("sudoku.html", ["game-act-btn", "game-hint-btn", "game-help-btn", "game-menu-btn"]),
    ("chesspuzzles.html", ["game-hint-btn", "game-help-btn", "game-menu-btn"]),
    ("shutthebox.html", ["game-help-btn", "game-menu-btn"]),
])
def test_zimis_header_carries_the_same_buttons(chromium, zimi, game, want):  # noqa: F811
    ctx, page = open_in_zimi(chromium, zimi, game)
    page.wait_for_function("() => !document.getElementById('game-help-btn').hidden", timeout=30000)
    head = page.evaluate(HEAD)
    assert [b["id"] for b in head] == want, head
    assert all(b["w"] >= 40 and b["h"] >= TARGET_PX and b["name"] for b in head), head
    title = page.evaluate("(() => { const e = document.getElementById('game-title'); return [e.textContent, e.getBoundingClientRect().width]; })()")
    assert title[0] and title[1] > 40, "the game's name has no room left %s" % title
    frame = page.frame_locator("#reader-frame")
    page.click("#game-help-btn")
    frame.locator(".ar-sheet:not([hidden])").wait_for(timeout=10000)
    assert "How to play" in frame.locator(".ar-sheet:not([hidden])").inner_text()
    ctx.close()


def test_zimis_hint_button_asks_the_game_for_a_hint(chromium, zimi):  # noqa: F811
    ctx, page = open_in_zimi(chromium, zimi, "sudoku.html")
    page.wait_for_function("() => !document.getElementById('game-hint-btn').hidden", timeout=30000)
    frame = page.query_selector("#reader-frame").content_frame()
    frame.evaluate(HEARD)
    page.click("#game-hint-btn")
    frame.wait_for_function("window.__hints === 1", timeout=10000)
    assert page.evaluate("document.getElementById('game-hint-btn').getAttribute('aria-label')") == "Hint"
    ctx.close()
