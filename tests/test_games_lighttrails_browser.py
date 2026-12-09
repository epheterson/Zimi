"""Light Trails, played as people play it, at phone and desktop size: a tap or a key starts, the arrows and a tap on a side of the
field turn your rider, a swipe turns it the way of the swipe, Boost spends a charge; left alone the rider crashes, Zimi takes three
rounds and the end sheet names Zimi; the record is kept. Two people on one keyboard each steer their own rider, and on a touch screen
each person gets their own zone at their own edge (the far one turned to face them) that steers only their rider. A match in progress
comes back paused after a reload.

The rules are proved in tests/test_games_lighttrails.cjs. Here the clock is run faster with the page's one test dial
(__lighttrails.speed); every turn and boost is a real key, tap or drag.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_lighttrails_browser.py -v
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
SETTINGS = "zimi.games.lighttrails.settings"
HEADING = "(i => { const r = __lighttrails.st.riders[i]; return r.queue.length ? r.queue[r.queue.length - 1] : r.dir; })"


def open_game(browser, served, view, touch, settings=None):
    ctx = browser.new_context(viewport=view, has_touch=touch, device_scale_factor=1)
    if settings:
        ctx.add_init_script("localStorage.setItem(%s, %s)" % (json.dumps(SETTINGS), json.dumps(json.dumps(settings))))
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("%s/lighttrails.html" % served)
    game_ready(page, "window.__lighttrails && window.__lighttrails.st")
    return ctx, page, errors


def start(page, touch):
    if touch:
        box = page.locator("#lt-board").bounding_box()
        page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    else:
        page.keyboard.press("x")
    page.wait_for_function("__lighttrails.mode === 'playing'")
    frames(page)


def heading(page, i):
    return page.evaluate(HEADING + "(%d)" % i)


@pytest.mark.parametrize("label,view,touch", VIEWS, ids=[v[0] for v in VIEWS])
def test_a_match_against_zimi_to_the_end_sheet(served, browser, label, view, touch):
    ctx, page, errors = open_game(browser, served, view, touch)
    box = page.locator("#lt-board").bounding_box()
    assert box["width"] >= 300 and box["y"] + box["height"] <= view["height"], "the field fits the screen: %s" % box
    st = page.evaluate("[__lighttrails.st.cols, __lighttrails.st.rows, __lighttrails.st.kinds]")
    assert st[2] == ["person", "cpu"], "one tap starts you against one computer: %s" % st
    assert (st[0] < st[1]) == (view["height"] > view["width"]), "the grid is tall on a tall screen, wide on a wide one: %s" % st
    start(page, touch)
    assert heading(page, 0) == "up"
    if touch:
        # a tap on the left half turns left of the rider's heading; a drag up turns it up again
        page.touchscreen.tap(box["x"] + box["width"] * 0.2, box["y"] + box["height"] * 0.5)
        frames(page)
        assert heading(page, 0) == "left", "a tap on the left half turns left"
        x, y = box["x"] + box["width"] * 0.6, box["y"] + box["height"] * 0.6
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x, y - 60, steps=5)
        page.mouse.up()
        assert heading(page, 0) == "up", "a swipe up turns up"
        assert page.locator("#lt-bottom .lt-boost").count() == 1 and page.locator("#lt-bottom .lt-left").count() == 0, "one person: a Boost key, no turn keys"
    else:
        page.keyboard.press("ArrowLeft")
        assert heading(page, 0) == "left"
        page.keyboard.press("ArrowRight")
        assert heading(page, 0) == "left", "no turning back"
        page.keyboard.press("ArrowUp")
        assert heading(page, 0) == "up"
        assert not page.locator("#lt-bottom").is_visible(), "a desktop with a mouse draws no touch keys"
    page.wait_for_function("__lighttrails.st.status === 'running'", timeout=15000)
    if touch:
        page.locator("#lt-bottom .lt-boost").tap()
    else:
        page.keyboard.press("ShiftRight")
    assert page.evaluate("__lighttrails.st.riders[0].charges") == 2, "Boost spends one of three charges"
    assert page.locator("#lt-hud .lt-stat").count() == 2
    page.wait_for_function("document.querySelectorAll('#lt-hud .lt-stat:first-child .lt-pips i.off').length === 1")
    # Left alone, your rider rides into a wall: Zimi takes three rounds.
    page.evaluate("__lighttrails.speed = 10")
    sheet = page.wait_for_selector(END, timeout=90000)
    text = sheet.inner_text()
    assert "Zimi" in text and "won" in text, text
    assert page.evaluate("__lighttrails.st.wins[1]") == 3
    rec = json.loads(page.evaluate("localStorage.getItem('zimi.games.lighttrails.stats')"))
    assert rec["medium"] == {"won": 0, "played": 1}, rec
    assert not errors, errors
    ctx.close()


def test_two_people_on_one_keyboard_each_steer_their_own(served, browser):
    ctx, page, errors = open_game(browser, served, VIEWS[1][1], False, {"riders": 2, "kinds": ["person", "person"], "level": "medium", "target": 3})
    start(page, False)
    page.evaluate("__lighttrails.speed = 0.1")   # the count down lasts while the keys are pressed: turns queue for the first move
    assert heading(page, 0) == "up" and heading(page, 1) == "down"
    page.keyboard.press("a")
    assert heading(page, 1) == "left" and heading(page, 0) == "up", "A turns rider 2 only"
    page.keyboard.press("ArrowRight")
    assert heading(page, 0) == "right" and heading(page, 1) == "left", "the arrows turn rider 1 only"
    page.keyboard.press("w")
    assert heading(page, 1) == "up"
    names = page.locator("#lt-hud .lt-stat small").all_inner_texts()
    assert [n.strip() for n in names] == ["Player 1", "Player 2"], names
    assert not errors, errors
    ctx.close()


@pytest.mark.parametrize("people", [2, 4])
def test_each_person_gets_a_zone_at_their_edge(served, browser, people):
    ctx, page, errors = open_game(browser, served, VIEWS[0][1], True, {"riders": people, "kinds": ["person"] * people, "level": "medium", "target": 3})
    zones = page.locator(".lt-zone")
    assert zones.count() == people
    assert page.locator("#lt-top .lt-zone").count() == people // 2 and page.locator("#lt-bottom .lt-zone").count() == people - people // 2
    assert "matrix(-1" in page.evaluate("getComputedStyle(document.querySelector('#lt-top .lt-zone')).transform"), "the far zone faces its player"
    board = page.locator("#lt-board").bounding_box()
    for k in page.locator(".lt-zone .pl-key").all():
        b = k.bounding_box()
        assert b["height"] >= 56 and b["width"] >= 44, b
        assert b["y"] >= 0 and b["y"] + b["height"] <= 844 and (b["y"] + b["height"] <= board["y"] or b["y"] >= board["y"] + board["height"]), "keys on screen, off the field: %s" % b
    start(page, True)
    page.evaluate("__lighttrails.speed = 0.1")
    before = [heading(page, i) for i in range(people)]
    page.locator('#lt-top .lt-zone [data-seat="1"][data-act="left"]').tap()
    after = [heading(page, i) for i in range(people)]
    assert after[1] == "right" and after[0] == before[0], "the top player's own left (the board's right, riding down) turns their rider only: %s" % after
    page.locator('#lt-bottom .lt-zone [data-seat="0"][data-act="right"]').tap()
    assert heading(page, 0) == "right" and heading(page, 1) == "right"
    if people == 4:
        page.locator('[data-seat="3"][data-act="left"]').tap()
        assert heading(page, 3) == "down" and heading(page, 2) == "right", "rider 4 rides left; its left is down"
    assert not errors, errors
    ctx.close()


def test_a_match_in_progress_comes_back_paused(served, browser):
    ctx, page, errors = open_game(browser, served, VIEWS[0][1], True)
    start(page, True)
    page.wait_for_function("__lighttrails.st.status === 'running' && __lighttrails.st.tick > 10", timeout=15000)
    page.locator("#lt-pause").click()
    before = page.evaluate("__lighttrails.pos")
    page.evaluate("window.dispatchEvent(new Event('pagehide'))")
    page.goto("about:blank")
    page.goto("%s/lighttrails.html" % served)
    game_ready(page, "window.__lighttrails && window.__lighttrails.mode === 'paused'")
    assert page.evaluate("__lighttrails.pos") == before
    assert page.locator("#lt-pause").inner_text().strip() == "Resume"
    page.locator("#lt-pause").click()
    page.wait_for_function("__lighttrails.mode === 'playing'")
    assert not errors, errors
    ctx.close()
