"""The games' shared frame on a phone with a home indicator (390 x 844, touch, an iPhone's user agent).

Three promises, each kept in shared code so every game of a kit gets it:
- nothing a finger uses sits in the home indicator's strip (a hand of cards, a keyboard, the arcade keys);
- a page with room to spare sits in the middle of it: the margins over and under the content are even, never one empty half;
- a page that is meant to be one screen is one screen: it does not scroll.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_frame_phone_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import settled, shell_ready  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.phonekit import IPHONE_UA, phone_args  # noqa: E402

INDICATOR_PX = 34 + 8  # the strip the shell keeps clear on an iPhone without a home button, and the breath the frame leaves over it
EVEN_PX = 40           # how far the margins over and under a centred page may differ (the page's own top and foot padding)
ROOMY_PX = 60          # a margin this tall on both sides means the page had room to spare and shared it

# What a finger uses, per page: its lowest edge stays above the strip.
TOUCHED = [
    ("hearts", ".zc-slot, .zc-card:not(.zc-off)"),
    ("solitaire", ".zc-slot, .zc-card:not(.zc-off)"),
    ("koikoi", ".zc-slot, .zc-card:not(.zc-off)"),
    ("fiveletters", "main button"),
    ("lander", "main button"),
    ("sokoban", "main button"),
]
# Pages whose content is much shorter than the screen and has no docked row.
ROOMY = ["mancala", "reversi", "goproblems", "2048", "minesweeper", "puzzles/flip", "puzzles/range"]
ONE_SCREEN = ["codebreaker", "backgammon", "snake", "colortrail"]

LAYOUT = """() => {
  const seen = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 1 && r.height > 1 && s.position !== 'fixed'; };   // a line kept for a message to come holds its room
  const main = document.querySelector('main'), kids = [...main.children].filter(seen).map(e => e.getBoundingClientRect());
  const bar = document.querySelector('.ar-bar').getBoundingClientRect().bottom;
  return { over: Math.round(Math.min(...kids.map(r => r.top)) - bar), under: Math.round(innerHeight - Math.max(...kids.map(r => r.bottom))),
           tall: document.documentElement.scrollHeight, screen: innerHeight };
}"""
LOWEST = """sel => Math.max(0, ...[...document.querySelectorAll(sel)].map(e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
  return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && r.bottom <= innerHeight + 1 ? r.bottom : 0; }))"""


@pytest.fixture()
def phone(browser, served):
    ctx = browser.new_context(**phone_args(user_agent=IPHONE_UA, device_scale_factor=2))
    page = ctx.new_page()

    def open_game(name):
        page.goto("%s/%s.html" % (served, name))
        shell_ready(page)
        assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--safe-b')").strip(), "the shell set no safe edge"
        settled(page, "JSON.stringify([...document.querySelector('main').children].map(e => Math.round(e.getBoundingClientRect().top)))", quiet=20)
        return page

    yield open_game
    ctx.close()


@pytest.mark.parametrize("name,touched", TOUCHED)
def test_nothing_touched_sits_in_the_home_indicator_strip(phone, name, touched):
    page = phone(name)
    lowest = page.evaluate(LOWEST, touched)
    assert lowest, "%s: nothing matched %s" % (name, touched)
    assert lowest <= 844 - INDICATOR_PX + 1, "%s: a control ends at %s, inside the strip" % (name, lowest)


@pytest.mark.parametrize("name", ROOMY)
def test_a_page_with_room_to_spare_sits_in_the_middle(phone, name):
    m = phone(name).evaluate(LAYOUT)
    assert m["over"] >= ROOMY_PX and m["under"] >= ROOMY_PX, "%s: the content is pinned to an edge %s" % (name, m)
    assert abs(m["over"] - m["under"]) <= EVEN_PX, "%s: the margins are uneven %s" % (name, m)


# A line that appears mid-round (a result, a Next button) must not slide the board: once the page has been touched the column's
# top is held, and what appears grows into the margin under it. Only content that outgrows the room moves the column.
FIRST_TOP = "(() => { const m = document.querySelector('main'); return [...m.children].find(e => e.getBoundingClientRect().height > 1).getBoundingClientRect().top; })()"
GROW = "(px) => { const d = document.createElement('div'); d.style.cssText = 'flex: none; width: 10px; height: ' + px + 'px'; document.querySelector('main').appendChild(d); }"
LINE_PX = 60
FRAMES = "() => new Promise(done => { let n = 6; const tick = () => (n-- ? requestAnimationFrame(tick) : done()); tick(); })"   # past the frame in which a size observer answers


@pytest.mark.parametrize("name", ["mancala", "2048", "minesweeper"])
def test_a_line_appearing_mid_round_does_not_move_the_board(phone, name):
    page = phone(name)
    before = page.evaluate(LAYOUT)
    top = page.evaluate(FIRST_TOP)
    page.locator(".ar-bar h1").dispatch_event("pointerdown")   # the first touch, on something that changes nothing
    page.evaluate(GROW, LINE_PX)
    page.evaluate(FRAMES)
    assert abs(page.evaluate(FIRST_TOP) - top) <= 0.5, "%s: the board moved %s -> %s when a line appeared under it" % (name, top, page.evaluate(FIRST_TOP))
    page.evaluate(GROW, before["under"] + before["over"])   # more than the room there is: the column has to move, and starts at the top
    page.evaluate(FRAMES)
    assert page.evaluate(FIRST_TOP) < top - ROOMY_PX / 2, "%s: content taller than the room stayed pushed down %s" % (name, page.evaluate(FIRST_TOP))


# Hint used to sit in a row under the board; it is the bar's button in every game now, so the promise here is the other half:
# the row it left holds no room under the board.
def test_a_boards_hint_leaves_no_empty_row_under_the_board(phone):
    page = phone("hnefatafl")
    got = page.evaluate("""() => { const row = document.querySelector('main .bg-controls');
        return { inBar: !!document.getElementById('wk-hint').closest('.ar-bar'), buttons: row.children.length, rowHeight: row.getBoundingClientRect().height }; }""")
    assert got["inBar"] and got["buttons"] == 0 and got["rowHeight"] == 0, got


@pytest.mark.parametrize("name", ONE_SCREEN)
def test_a_one_screen_page_does_not_scroll(phone, name):
    m = phone(name).evaluate(LAYOUT)
    assert m["tall"] <= m["screen"], "%s scrolls: %s" % (name, m)


@pytest.mark.parametrize("name", ["muncher", "bubbles", "snake"])
def test_the_start_splash_hides_the_playfield(phone, name):
    page = phone(name)
    page.wait_for_selector(".gs-splash")
    alpha = page.evaluate("""() => { const c = document.createElement('canvas').getContext('2d'); c.fillStyle = getComputedStyle(document.querySelector('.gs-splash')).backgroundColor;
        c.fillRect(0, 0, 1, 1); return c.getImageData(0, 0, 1, 1).data[3]; }""")
    assert alpha == 255, "%s: the playfield shows through the splash (alpha %s of 255)" % (name, alpha)


@pytest.mark.parametrize("name", ["liarsdice", "courtier"])
def test_the_new_game_pane_says_players_once(phone, name):
    page = phone(name)
    page.evaluate("ZimiShell.openMenu()")
    page.locator(".gs-newgame").click()
    page.wait_for_selector(".gs-sheet:not([hidden]) .gs-options .gs-seats .gs-seat-row")
    said = page.evaluate("""() => [...document.querySelectorAll('.gs-sheet:not([hidden]) :is(h3, span, label)')]
        .filter(e => e.getClientRects().length && !e.children.length && e.textContent.trim() === 'Players').length""")
    assert said == 1, "%s: 'Players' is written %s times in the New game pane" % (name, said)
