"""Word Shake, played as a person plays it, at phone and desktop size: a tap starts the clock and turns the tiles up; dragging a
finger through real words the solver found scores them (the path lit, the points floated, the word in the list); a repeat, a word
too short and a non-word each say why; tapping tiles one by one and tapping the last again submits; typed letters trace a path and
Enter submits; the clock runs out (through the page's one test hook) to the shared end sheet, and the missed words are listed,
longest first, a tap tracing one on the grid. The best is kept per size; a game in progress comes back paused after a reload, its
clock kept and its letters face down.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_wordshake_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import frames, game_ready  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401

VIEWS = [("phone", {"width": 390, "height": 844}, True), ("desktop", {"width": 1280, "height": 800}, False)]
END = ".ar-sheet.gs-end"


def open_game(browser, served, view, touch, ctx=None):
    ctx = ctx or browser.new_context(viewport=view, has_touch=touch, device_scale_factor=1)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("%s/wordshake.html" % served)
    game_ready(page, "window.__wordshake && window.__wordshake.g")
    return ctx, page, errors


def centre(page, i):
    box = page.locator(".ws-tile").nth(i).bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def drag(page, tiles):
    """A finger (the mouse, which is a pointer like any other) pressed on the first tile, moved through the middles of the rest
    in small steps, lifted on the last."""
    x, y = centre(page, tiles[0])
    page.mouse.move(x, y)
    page.mouse.down()
    for t in tiles[1:]:
        nx, ny = centre(page, t)
        page.mouse.move(nx, ny, steps=6)
    page.mouse.up()
    frames(page)


def tap(page, touch, i):
    x, y = centre(page, i)
    if touch:
        page.touchscreen.tap(x, y)
    else:
        page.mouse.click(x, y)
    frames(page)


def state(page):
    return page.evaluate("({ score: __wordshake.g.score, found: __wordshake.g.found.slice(), status: __wordshake.g.status, left: __wordshake.g.left })")


def start(page, touch):
    """The splash is up on a first visit: Play starts; otherwise a tap on the face-down grid does."""
    play = page.locator(".gs-splash .ar-btn, .gs-sheet:not([hidden]) .gs-actions .ar-btn", has_text="Play")
    if play.count():
        play.first.click()
    else:
        tap(page, touch, 5)
    page.wait_for_function("__wordshake.g.status === 'playing'")
    page.wait_for_function("!document.querySelector('.ws-tile.tumble')")
    frames(page)


@pytest.mark.parametrize("label,view,touch", VIEWS, ids=[v[0] for v in VIEWS])
def test_drag_real_words_run_the_clock_out_and_see_the_missed_words(served, browser, label, view, touch):
    ctx, page, errors = open_game(browser, served, view, touch)
    assert page.evaluate("[...document.querySelectorAll('.ws-tile')].every(t => t.textContent === '')"), "the tiles are face down before the clock starts"
    box = page.locator("#ws-wrap").bounding_box()
    assert box["width"] >= (300 if touch else 400), "the grid is big: %s" % box
    assert box["y"] + box["height"] <= view["height"], "the grid fits on the screen: %s" % box
    start(page, touch)
    assert page.evaluate("[...document.querySelectorAll('.ws-tile')].every(t => t.textContent.length)"), "the tiles turn up"

    words = page.evaluate("Object.entries(__wordshake.words()).sort((a, b) => b[0].length - a[0].length)")
    assert len(words) >= 80, "a dealt grid holds plenty of words: %d" % len(words)
    long_word, long_path = words[0]
    short_word, short_path = next(w for w in reversed(words) if len(w[0]) == 3)

    # A long word, dragged: scored on the classic scale, in the list, its points floated.
    drag(page, long_path)
    s = state(page)
    pts = {3: 1, 4: 1, 5: 2, 6: 3, 7: 5}.get(len(long_word), 11)
    assert s["found"] == [long_word] and s["score"] == pts, (long_word, s)
    assert page.locator("#ws-found .ws-chip").first.get_attribute("data-w") == long_word
    assert page.locator(".pl-float").count() >= 1, "the points float off the grid"
    assert long_word.upper() in page.locator("#ws-msg").inner_text()

    # The same word again: a repeat, said so, nothing added.
    drag(page, long_path)
    assert state(page)["score"] == pts and "Already found" in page.locator("#ws-msg").inner_text()
    assert "repeat" in page.locator("#ws-word").get_attribute("class")

    # Two tiles: too short. A path the list does not hold: not a word.
    drag(page, long_path[:2])
    assert "Too short" in page.locator("#ws-msg").inner_text() and "short" in page.locator("#ws-word").get_attribute("class")
    bad = page.evaluate("""() => {
        const W = WordShakeEngine, g = __wordshake.g, all = __wordshake.words();
        for (let a = 0; a < g.grid.length; a++) for (const b of W.neighbours(a, g.size)) for (const c of W.neighbours(b, g.size)) {
            if (c === a) continue;
            const w = W.pathWord(g.grid, [a, b, c]);
            if (!all[w]) return [a, b, c];
        }
        return null;
    }""")
    drag(page, bad)
    assert "not in the word list" in page.locator("#ws-msg").inner_text() and "notWord" in page.locator("#ws-word").get_attribute("class")
    assert state(page)["score"] == pts

    # Taps, one tile after another, then the last tile again: submitted.
    for t in short_path:
        tap(page, touch, t)
    assert page.evaluate("__wordshake.path") == short_path
    tap(page, touch, short_path[-1])
    s = state(page)
    assert s["found"][0] == short_word and s["score"] == pts + 1, s

    if not touch:
        # Typing: letters trace a path, Enter submits; a letter that has no path is refused.
        third = next(w for w, p in words if w not in s["found"] and len(w) == 4)
        page.keyboard.type(third.replace("qu", "q"))
        assert page.evaluate("__wordshake.path.length") >= 3
        page.keyboard.press("Enter")
        frames(page)
        assert state(page)["found"][0] == third

    # The clock runs out: the shared end sheet, then the missed words, longest first, a tap traces one.
    page.evaluate("__wordshake.clock(9500)")
    assert page.locator("#ws-time-stat").get_attribute("class").find("ws-low") >= 0, "the last ten seconds are marked"
    page.evaluate("__wordshake.clock(0)")
    page.wait_for_selector(END, state="visible", timeout=8000)
    sheet = page.locator(END).inner_text()
    assert "Game over" in sheet and "% of the" in sheet, sheet
    assert state(page)["status"] == "over"
    page.locator(END + " .ar-btn", has_text="Close").click()
    page.wait_for_selector(END, state="hidden")
    missed = page.evaluate("[...document.querySelectorAll('#ws-missed-list .ws-miss')].map(b => b.dataset.w)")
    found = state(page)["found"]
    assert missed and not set(missed) & set(found), "the missed list holds only words not found"
    assert all(len(missed[i]) >= len(missed[i + 1]) for i in range(len(missed) - 1)), "longest first"
    assert len(missed) + len(found) == len(words)
    page.locator("#ws-missed-list .ws-miss").first.click()
    frames(page)
    on = page.evaluate("[...document.querySelectorAll('.ws-tile.on')].length")
    assert on == len(missed[0].replace("qu", "q")), "the tapped missed word is traced on the grid"
    assert page.evaluate("document.getElementById('ws-trail').getAttribute('points').split(' ').length") == on
    best = page.evaluate("JSON.parse(localStorage.getItem('zimi.games.wordshake.best'))")
    assert best and best["4"] == state(page)["score"], best
    assert not errors, errors
    ctx.close()


def test_a_game_in_progress_comes_back_paused_with_its_clock(served, browser):
    ctx, page, errors = open_game(browser, served, {"width": 390, "height": 844}, True)
    start(page, True)
    words = page.evaluate("Object.entries(__wordshake.words())")
    drag(page, words[0][1])
    page.evaluate("__wordshake.clock(100000)")
    page.evaluate("ZimiShell.saveNow()")
    grid = page.evaluate("__wordshake.g.grid.join(',')")
    page.reload()
    game_ready(page, "window.__wordshake && window.__wordshake.g")
    s = state(page)
    assert s["status"] == "paused" and s["found"] == [words[0][0]], s
    assert 95000 <= s["left"] <= 100000, "the clock is kept: %s" % s["left"]
    assert page.evaluate("__wordshake.g.grid.join(',')") == grid
    assert page.evaluate("[...document.querySelectorAll('.ws-tile')].every(t => t.textContent === '')"), "paused, the letters are face down"
    page.locator("#ws-cover").click()
    page.wait_for_function("__wordshake.g.status === 'playing'")
    assert not errors, errors
    ctx.close()


def test_the_daily_grid_is_the_same_for_everyone_that_day(served, browser):
    grids = []
    for _ in range(2):
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
        page = ctx.new_page()
        page.goto("%s/wordshake.html?daily=2031-03-14" % served)
        game_ready(page, "window.__wordshake && window.__wordshake.g")
        assert page.evaluate("__wordshake.g.mode") == "daily"
        grids.append(page.evaluate("__wordshake.g.grid.join('')"))
        ctx.close()
    assert grids[0] == grids[1]
