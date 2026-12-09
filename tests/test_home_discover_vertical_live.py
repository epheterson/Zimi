"""Scrolling Home up and down never moves Discover sideways; a sideways swipe on it still does.

A mouse wheel or a trackpad's mostly-vertical swipe that happened to pass over the Discover row was turned into a
sideways step of the row (app.js's wheel handler), so the row drifted a card while the page scrolled. At 390px with a
finger the page scrolls and the row stays; a horizontal swipe moves the row. Real input events, real server.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_home_discover_vertical_live.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.kit_home_layout_live import HOME, served  # noqa: E402,F401

ROW = "#discover-row .discover-scroll"
DESK = dict(viewport={"width": 1367, "height": 700})
PHONE = dict(viewport={"width": 390, "height": 600}, is_mobile=True, has_touch=True, device_scale_factor=2)


def _home(pg, served):
    pg.goto(served + "/")
    pg.wait_for_function(HOME, timeout=30000)
    pg.wait_for_selector(ROW + " .discover-card", timeout=15000)
    pg.wait_for_timeout(600)
    # Enough cards that the row scrolls, and enough page below it that the page does too.
    pg.evaluate(
        "(s) => { const r = document.querySelector(s), c = r.querySelector('.discover-card');"
        " for (let i = 0; i < 6; i++) r.appendChild(c.cloneNode(true));"
        " const pad = document.createElement('div'); pad.style.height = '3000px'; document.body.appendChild(pad);"
        " r.scrollIntoView({ block: 'center' }); }", ROW)
    pg.wait_for_timeout(200)


def _state(pg):
    return pg.evaluate("(s) => ({ x: document.querySelector(s).scrollLeft, y: window.scrollY, max: document.querySelector(s).scrollWidth - document.querySelector(s).clientWidth })", ROW)


def _settle(pg, quiet=3, gap_ms=150, limit_ms=15000):
    """Where the page and the row are once a gesture's scroll (and its fling) has stopped: the same reading `quiet` times in
    a row. A fixed wait read the page mid-scroll on a runner drawing in software."""
    last, same, waited = None, 0, 0
    while waited < limit_ms:
        pg.wait_for_timeout(gap_ms)
        waited += gap_ms
        now = _state(pg)
        same = same + 1 if now == last else 0
        last = now
        if same >= quiet:
            break
    return last


def _centre(pg):
    b = pg.locator(ROW).bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


@pytest.mark.parametrize("dx", [0, 3])
def test_a_mouse_wheel_over_discover_scrolls_the_page_only(served, dx):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            pg = br.new_context(**DESK).new_page()
            _home(pg, served)
            before = _state(pg)
            assert before["max"] > 0
            x, y = _centre(pg)
            pg.mouse.move(x, y)
            for _ in range(6):
                pg.mouse.wheel(dx, 40)
                pg.wait_for_timeout(300)
            after = _state(pg)
            assert after["y"] > before["y"], "the page scrolled"
            assert after["x"] == before["x"], "Discover stayed put: %s -> %s" % (before, after)
            # A sideways gesture on it still moves it.
            pg.evaluate("(s) => document.querySelector(s).scrollIntoView({ block: 'center' })", ROW)
            pg.wait_for_timeout(200)
            pg.mouse.move(*_centre(pg))
            pg.mouse.wheel(300, 0)
            pg.wait_for_timeout(600)
            assert _state(pg)["x"] > before["x"], "a sideways swipe still scrolls Discover"
        finally:
            br.close()


def test_a_finger_scrolling_the_page_leaves_discover_and_a_sideways_swipe_moves_it(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            pg = br.new_context(**PHONE).new_page()
            _home(pg, served)
            before = _state(pg)
            cdp = pg.context.new_cdp_session(pg)
            x, y = _centre(pg)

            def swipe(dx, dy, steps=12):
                """A finger moving up and left by (dx, dy): real touch events, so the browser's own gesture detection scrolls.
                The synthesized scroll gesture is a separate path that CI's Linux headless browser left standing still."""
                touch = lambda kind, px, py: cdp.send("Input.dispatchTouchEvent", {
                    "type": kind, "touchPoints": [] if kind == "touchEnd" else [{"x": px, "y": py}]})
                touch("touchStart", x, y)
                for i in range(1, steps + 1):
                    touch("touchMove", x - dx * i / steps, y - dy * i / steps)
                    pg.wait_for_timeout(16)
                touch("touchEnd", x, y)
                _settle(pg)

            # Mostly vertical, with a little sideways drift as a thumb has.
            swipe(8, 200)
            mid = _state(pg)
            assert mid["y"] > before["y"], "the page scrolled"
            assert mid["x"] == before["x"], "Discover stayed put: %s -> %s" % (before, mid)
            pg.evaluate("() => window.scrollTo(0, 0)")
            pg.evaluate("(s) => document.querySelector(s).scrollIntoView({ block: 'center' })", ROW)
            pg.wait_for_timeout(200)
            x, y = _centre(pg)
            swipe(260, 0)
            assert _state(pg)["x"] > before["x"], "a sideways swipe still scrolls Discover"
        finally:
            br.close()
