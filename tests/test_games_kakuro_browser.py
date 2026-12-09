"""Kakuro in a browser, on a 390 x 844 phone (taps) and a 1280 x 800 desktop (keys): a puzzle filled from its solution square by
square, with a wrong digit on the way that marks its run and is taken back with Undo, to the win sheet and its best time; notes,
the two-press hint, and a reload that keeps the grid, the notes, the undo trail and the clock; a Large grid chosen in Menu > New
game that fits a phone with readable clues; the grid staying left to right in Arabic; and the labels a screen reader hears.

The solution is read from the page's own read-only window (window.__kakuro), as a person who knew the answer would type it.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_kakuro_browser.py -v
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import frames, game_ready  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401

SIZES = [(390, 844), (1280, 800)]
END = ".ar-sheet.gs-end .ar-sheet-card"
STATE = "window.__kakuro"
SETTINGS = "zimi.games.kakuro.settings"


def open_game(browser, served, w, h, size="small", diff="easy", hash_=""):
    phone = w < 500
    c = browser.new_context(viewport={"width": w, "height": h}, has_touch=phone, is_mobile=phone)
    c.add_init_script("if (!localStorage.getItem('%s')) localStorage.setItem('%s', JSON.stringify({ size: '%s', diff: '%s', sets: null }));" % (SETTINGS, SETTINGS, size, diff))
    page = c.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("%s/kakuro.html%s" % (served, hash_))
    game_ready(page, STATE + ".s && " + STATE + ".P")
    return c, page, errors


def whites(page):
    return page.evaluate("() => { const s = %s.s; return s.sol.map((v, i) => v ? i : -1).filter(i => i >= 0); }" % STATE)


def cell(page, i):
    return page.locator('.kk-c[data-i="%d"]' % i)


def tap(page, i):
    box = cell(page, i).bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


def sel(page):
    return page.evaluate(STATE + ".s.sel")


def go_to(page, i, keys):
    """Select square i: a tap, or on the desktop the arrow keys along a row and a click to start a new row."""
    cur, w = sel(page), page.evaluate(STATE + ".s.w")
    if keys and cur >= 0 and cur // w == i // w and cur < i:
        for _ in range(w):
            page.keyboard.press("ArrowRight")
            if sel(page) == i:
                return
    tap(page, i)
    assert sel(page) == i, "square %d is selected" % i


def put(page, d, keys):
    if keys:
        page.keyboard.press(str(d))
    else:
        page.locator('#kk-pad .su-num[data-d="%d"]' % d).click()


@pytest.mark.parametrize("w,h", SIZES)
def test_a_puzzle_is_filled_to_its_win_sheet_with_a_mistake_marked_and_undone(browser, served, w, h):
    c, page, errors = open_game(browser, served, w, h)
    keys = w >= 500
    sol = page.evaluate(STATE + ".s.sol")
    cells = whites(page)
    board = page.locator("#kk-board").bounding_box()
    assert board["x"] >= 0 and board["x"] + board["width"] <= w and board["y"] + board["height"] <= h, "the grid is on screen: %s" % board
    assert page.locator("[role=grid] [role=row]").count() == page.evaluate(STATE + ".s.h")
    erred = False
    for i in cells:
        go_to(page, i, keys)
        run = page.evaluate("i => %s.P.runs[%s.P.runOf[i][0]].cells" % (STATE, STATE), i)
        placed = [sol[x] for x in run if x != i and page.evaluate("x => %s.s.grid[x]" % STATE, x)]
        if placed and not erred:
            # a wrong digit, one already in this square's across run, marks the run's squares and its clue
            erred = True
            put(page, placed[0], keys)
            frames(page)
            assert "bad" in cell(page, i).get_attribute("class"), "the repeated digit marks its square"
            assert page.locator(".kk-k .bad").count() >= 1, "and the clue of its run, with a wavy underline"
            assert "Another" in page.locator("#kk-msg").inner_text()
            if keys:
                page.keyboard.press("z")
            else:
                page.locator("#kk-undo").click()
            frames(page)
            assert page.evaluate("i => %s.s.grid[i]" % STATE, i) == 0, "Undo takes the wrong digit back"
            assert page.locator(".kk-w.bad").count() == 0 and page.locator(".kk-k .bad").count() == 0
        put(page, sol[i], keys)
    assert erred, "a wrong digit was tried on the way"
    page.locator(END).wait_for(state="visible", timeout=20000)
    assert "won" in page.locator(END + " h2").inner_text()
    assert "Time" in page.locator(END).inner_text() and "Best" in page.locator(END).inner_text()
    best = json.loads(page.evaluate("localStorage.getItem('zimi.games.kakuro.best')"))
    assert best.get("small.easy", 0) > 0, "the time is kept as the best for Small, Easy: %s" % best
    assert page.evaluate(STATE + ".s.done")
    assert not errors, errors
    c.close()


def test_the_arrow_keys_pass_over_clue_squares(browser, served):
    c, page, errors = open_game(browser, served, 1280, 800, size="medium")
    found = page.evaluate("""() => { const s = %s.s, w = s.w;
        for (let i = 0; i < s.sol.length - w; i++) { if (!s.sol[i] || s.sol[i + w]) continue;
          for (let r = Math.floor(i / w) + 2; r < s.h; r++) if (s.sol[r * w + i %% w]) return [i, r * w + i %% w]; }
        return null; }""" % STATE)
    assert found, "a medium grid has a column with a clue square between two white ones"
    tap(page, found[0])
    page.keyboard.press("ArrowDown")
    assert sel(page) == found[1], "ArrowDown lands on the next white square below, past the clue"
    assert page.evaluate("document.activeElement.dataset.i") == str(found[1]), "and focus follows"
    stops = page.evaluate("[...document.querySelectorAll('.kk-k, .kk-x')].filter(e => e.tabIndex >= 0).length")
    assert stops == 0, "clue squares are never a tab stop"
    assert not errors, errors
    c.close()


def test_notes_hint_and_a_reload_keep_the_game(browser, served):
    c, page, errors = open_game(browser, served, 390, 844)
    cells = whites(page)
    a = cells[0]
    tap(page, a)
    page.locator("#kk-pencil").click()
    put(page, 3, False)
    put(page, 5, False)
    assert page.evaluate("i => %s.s.notes[i]" % STATE, a) == (1 << 3) | (1 << 5), "Pencil writes notes 3 and 5"
    assert page.locator('.kk-c[data-i="%d"] .su-notes i' % a).count() == 9
    page.locator("#kk-pencil").click()
    # the hint: a reason first, the square selected; the same press again fills it
    page.locator("#kk-hint").click()
    target = sel(page)
    said = page.locator("#kk-msg").inner_text()
    assert target >= 0 and said and page.evaluate("i => %s.s.grid[i]" % STATE, target) == 0, "the first press only explains: %r" % said
    page.locator("#kk-hint").click()
    assert page.evaluate("i => %s.s.grid[i] === %s.s.sol[i]" % (STATE, STATE), target), "the second press fills the square"
    # one more digit by hand, then a reload
    b = next(x for x in cells if x not in (a, target) and not page.evaluate("x => %s.s.grid[x]" % STATE, x))
    tap(page, b)
    put(page, page.evaluate("x => %s.s.sol[x]" % STATE, b), False)
    before = page.evaluate("[%s.s.grid.join(), %s.s.notes.join(), %s.s.hist.length, %s.s.sol.join()]" % (STATE, STATE, STATE, STATE))
    page.wait_for_timeout(1200)   # the clock has run a second
    page.reload()
    game_ready(page, STATE + ".s && " + STATE + ".P")
    after = page.evaluate("[%s.s.grid.join(), %s.s.notes.join(), %s.s.hist.length, %s.s.sol.join()]" % (STATE, STATE, STATE, STATE))
    assert after == before, "the grid, the notes and the undo trail come back"
    assert page.evaluate(STATE + ".s.elapsed") >= 1000, "and the clock goes on from where it was"
    page.locator("#kk-undo").click()
    assert page.evaluate("x => %s.s.grid[x]" % STATE, b) == 0, "Undo still works after the reload"
    assert not errors, errors
    c.close()


def test_a_large_grid_from_the_menu_fits_a_phone_with_readable_clues(browser, served):
    c, page, errors = open_game(browser, served, 390, 844)
    tap(page, whites(page)[0])
    assert " in " in page.locator("#kk-sets-a").inner_text() and " in " in page.locator("#kk-sets-d").inner_text(), "the digit sets show on Easy"
    page.locator(".ar-bar .gs-menu-btn").click()
    page.locator(".gs-sheet .gs-item", has_text="New game").first.click()
    page.locator(".gs-sheet .gs-seg button", has_text="Large").click()
    page.locator(".gs-sheet .gs-seg button", has_text="Hard").click()
    page.locator(".gs-sheet .gs-actions button", has_text="Start").last.click()
    page.wait_for_function(STATE + ".s.size === 'large' && " + STATE + ".s.diff === 'hard'", timeout=30000)
    frames(page)
    facts = page.evaluate("""() => { const c = document.querySelector('.kk-w').getBoundingClientRect(), b = document.getElementById('kk-board').getBoundingClientRect();
        const clues = [...document.querySelectorAll('.kk-a:not(:empty), .kk-d:not(:empty)')];
        return { cell: c.width, right: b.right, scroll: document.documentElement.scrollWidth, small: clues.filter(e => parseFloat(getComputedStyle(e).fontSize) < 13).length,
                 cols: +document.querySelector('[role=grid]').getAttribute('aria-colcount'), rows: +document.querySelector('[role=grid]').getAttribute('aria-rowcount') }; }""")
    assert facts["cols"] == 9 and facts["rows"] == 11, facts
    assert facts["cell"] >= 34 and facts["right"] <= 390 and facts["scroll"] <= 390, "a Large grid fits 390px with squares of 34px or more: %s" % facts
    assert facts["small"] == 0, "every clue is at least 13px"
    tap(page, whites(page)[0])
    assert page.locator("#kk-sets-a").inner_text() == "", "the digit sets are off by default above Easy"
    assert not errors, errors
    c.close()


def test_the_grid_stays_left_to_right_in_arabic_and_says_its_runs(browser, served):
    c, page, errors = open_game(browser, served, 390, 844, hash_="#lang=ar&dir=rtl")
    facts = page.evaluate("""() => { const b = document.getElementById('kk-board'), first = b.querySelector('.kk-c[data-i="0"]'), last = b.querySelector('.kk-c[data-i="1"]');
        return { dir: getComputedStyle(b).direction, page: document.documentElement.dir, order: first.getBoundingClientRect().x < last.getBoundingClientRect().x }; }""")
    assert facts == {"dir": "ltr", "page": "rtl", "order": True}, facts
    c.close()
    c, page, errors = open_game(browser, served, 390, 844)
    i = whites(page)[0]
    label = cell(page, i).get_attribute("aria-label")
    assert label.startswith("Row ") and "across run adds to" in label and "down run adds to" in label and "empty" in label, label
    clue = page.locator(".kk-k").first.get_attribute("aria-label")
    assert clue.startswith("Clue:"), clue
    assert not errors, errors
    c.close()
