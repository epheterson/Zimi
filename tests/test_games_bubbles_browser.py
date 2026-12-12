"""Bubble Pop, played as a person plays it, at phone and desktop size: a tap starts, a drag aims and its release shoots, a tap
shoots at the point, the next bubble swaps; a stage is cleared and the next one dealt; the bubbles reach the line and the end sheet
shows the stage and the score; the best is kept; a game in progress comes back paused after a reload.

The rules are proved in tests/test_games_bubbles.cjs; here the field is laid out by hand (__bubbles.lay) so a few real shots
reach each end, and the same rules play them out.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_bubbles_browser.py -v
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import frames, game_ready  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401

VIEWS = [("phone", {"width": 390, "height": 844}, True), ("desktop", {"width": 1280, "height": 800}, False)]
END = ".ar-sheet.gs-end"


def rows_of(lines):
    """A field in the grid's own shape from rows of digits ('.' empty), padded with empty rows."""
    n_rows = 12
    out = []
    for r in range(n_rows):
        width = 7 if r % 2 else 8
        line = lines[r] if r < len(lines) else ""
        out.append([None if i >= len(line) or line[i] == "." else int(line[i]) for i in range(width)])
    return out


def open_game(browser, served, view, touch):
    ctx = browser.new_context(viewport=view, has_touch=touch, device_scale_factor=1)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("%s/bubbles.html" % served)
    game_ready(page, "window.__bubbles && window.__bubbles.g")
    return ctx, page, errors


def press(page, touch, x, y):
    if touch:
        page.touchscreen.tap(x, y)
    else:
        page.mouse.click(x, y)
    frames(page)


def start(page, touch):
    box = page.locator("#bb-board").bounding_box()
    press(page, touch, box["x"] + box["width"] / 2, box["y"] + box["height"] / 3)
    page.wait_for_function("__bubbles.mode === 'play'")
    frames(page)


def lay(page, **o):
    page.evaluate("o => __bubbles.lay(o)", o)
    frames(page)


def settle(page):
    page.wait_for_function("!__bubbles.busy && __bubbles.phase !== 'flying'", timeout=15000)


@pytest.mark.parametrize("label,view,touch", VIEWS, ids=[v[0] for v in VIEWS])
def test_play_to_a_stage_clear_and_to_the_end_sheet(served, browser, label, view, touch):
    ctx, page, errors = open_game(browser, served, view, touch)
    box = page.locator("#bb-board").bounding_box()
    assert box["width"] >= 300, "the field fills the width of a phone: %s" % box
    assert box["y"] + box["height"] <= view["height"], "the field fits under the HUD: %s" % box
    start(page, touch)

    # Two 0s over the launcher, a 1 hanging from one: a drag aims (the aim follows the finger), its release shoots.
    lay(page, cells=rows_of(["...00...", "..1"]), cur=2, next=0, misses=0, missMax=6, drop=0, swapped=False, chain=0, status="aim", aim=0)
    l = page.evaluate("__bubbles.launcher()")
    # first a swap: a tap on the next bubble puts the 0 in the launcher
    press(page, touch, l["nx"], l["ny"])
    assert page.evaluate("[__bubbles.g.cur, __bubbles.g.next, __bubbles.g.swapped]") == [0, 2, True]
    press(page, touch, l["nx"], l["ny"])
    assert page.evaluate("__bubbles.g.cur") == 0, "only one swap per shot"
    top = page.evaluate("__bubbles.screen(0, 3)")
    page.mouse.move(l["x"] - 120, top["y"] + 40)
    page.mouse.down()
    page.mouse.move(l["x"] - 60, top["y"] + 20, steps=4)
    aimed = page.evaluate("__bubbles.g.aim")
    assert aimed < -0.08, "dragging left of the launcher aims left: %s" % aimed
    page.mouse.move(l["x"], top["y"], steps=4)
    assert abs(page.evaluate("__bubbles.g.aim")) < 0.02, "the aim follows the finger"
    page.mouse.up()
    page.wait_for_function("__bubbles.g.shots === 1")
    page.wait_for_function("__bubbles.phase === 'between' || __bubbles.g.stage === 2", timeout=15000)
    g = page.evaluate("__bubbles.g")
    assert g["score"] > 0, g["score"]
    page.wait_for_function("__bubbles.g.stage === 2 && __bubbles.phase === 'aim'", timeout=15000)
    assert page.evaluate("__bubbles.g.missMax") <= 6
    assert page.locator("#bb-stage").inner_text().strip() == "2"

    # A miss counts down the misses left in the HUD; a tap shoots at the tapped point.
    lay(page, cells=rows_of(["11111111", "1111111"]), cur=2, next=2, misses=0, missMax=3, drop=0, status="aim", aim=0)
    assert page.locator("#bb-misses").inner_text().strip() == "3"
    a = page.evaluate("__bubbles.screen(1, 5)")
    press(page, touch, a["x"], a["y"] + 30)
    settle(page)
    assert page.evaluate("__bubbles.g.misses") == 1
    assert page.locator("#bb-misses").inner_text().strip() == "2"

    # Bubbles down to the line, one miss left: the shot sticks over the line and the end sheet shows the stage and the score.
    lines = [("12121212" if r % 2 == 0 else "2121212") for r in range(11)]
    lay(page, cells=rows_of(lines), cur=0, next=0, misses=0, missMax=1, drop=0, status="aim", aim=0)
    l = page.evaluate("__bubbles.launcher()")
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowRight")
    if touch:
        press(page, touch, l["x"], l["y"] - 120)
    else:
        page.keyboard.press("Space")
    sheet = page.wait_for_selector(END, timeout=15000)
    text = sheet.inner_text()
    score = page.evaluate("__bubbles.g.score")
    assert "Stage" in text and "2" in text, text
    assert "Score" in text and ("{:,}".format(score) in text or str(score) in text), text
    assert page.evaluate("__bubbles.mode") == "over"
    best = json.loads(page.evaluate("localStorage.getItem('zimi.games.bubbles.best')"))
    assert best["score"] == score and best["stage"] == 2
    assert not errors, errors
    ctx.close()


@pytest.mark.parametrize("label,view,touch", VIEWS, ids=[v[0] for v in VIEWS])
def test_keys_aim_and_shoot(served, browser, label, view, touch):
    ctx, page, errors = open_game(browser, served, view, touch)
    page.keyboard.press("Enter")   # any key starts
    page.wait_for_function("__bubbles.mode === 'play'")
    a0 = page.evaluate("__bubbles.g.aim")
    page.keyboard.press("ArrowRight")
    a1 = page.evaluate("__bubbles.g.aim")
    page.keyboard.press("Shift+ArrowRight")
    a2 = page.evaluate("__bubbles.g.aim")
    assert a1 > a0 and 0 < a2 - a1 < a1 - a0, "Right turns the aim, Shift turns it finer: %s %s %s" % (a0, a1, a2)
    before = page.evaluate("[__bubbles.g.cur, __bubbles.g.next]")
    page.keyboard.press("s")
    assert page.evaluate("[__bubbles.g.cur, __bubbles.g.next]") == before[::-1]
    page.keyboard.press("ArrowUp")
    page.wait_for_function("__bubbles.g.shots === 1")
    settle(page)
    assert not errors, errors
    ctx.close()


def test_a_game_in_progress_comes_back_paused(served, browser):
    ctx, page, errors = open_game(browser, served, VIEWS[0][1], True)
    start(page, True)
    l = page.evaluate("__bubbles.launcher()")
    press(page, True, l["x"] + 40, l["y"] - 200)
    page.wait_for_function("__bubbles.g.shots === 1")
    settle(page)
    before = page.evaluate("JSON.stringify([__bubbles.g.cells, __bubbles.g.score, __bubbles.g.cur, __bubbles.g.next, __bubbles.g.misses, __bubbles.g.stage])")
    page.evaluate("window.dispatchEvent(new Event('pagehide'))")
    page.goto("about:blank")
    page.goto("%s/bubbles.html" % served)
    game_ready(page, "window.__bubbles && window.__bubbles.mode === 'paused'")
    after = page.evaluate("JSON.stringify([__bubbles.g.cells, __bubbles.g.score, __bubbles.g.cur, __bubbles.g.next, __bubbles.g.misses, __bubbles.g.stage])")
    assert after == before
    assert page.locator("#bb-pause").inner_text().strip() == "Resume"
    page.locator("#bb-pause").click()
    page.wait_for_function("__bubbles.mode === 'play'")
    assert not errors, errors
    ctx.close()
