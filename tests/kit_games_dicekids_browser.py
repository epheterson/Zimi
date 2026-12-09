"""Shared by the modules that build on games dicekids browser: what they take from it lives here, so no test module imports another."""

import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import frames, game_ready, truthy  # noqa: E402
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401
TOUCH_MIN_PX = 44
END_SHEET = ".ar-sheet:not([hidden]) .ar-sheet-card"
END_WAIT_MS = 30000


def phone(browser, theme="light", settings=None):
    """A phone-sized page with touch; `settings` is {storage key: value} written before the page's own scripts run."""
    ctx = browser.new_context(
        viewport=VIEW, has_touch=True, is_mobile=True, color_scheme=theme
    )
    for key, value in (settings or {}).items():
        ctx.add_init_script(
            "try { localStorage.setItem(%s, %s); } catch (e) {}"
            % (json.dumps(key), json.dumps(json.dumps(value)))
        )
    return ctx, ctx.new_page()


def open_game(browser, served, name, theme="light", settings=None, ready=None):
    ctx, page = phone(browser, theme, settings)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("%s/%s.html" % (served, name))
    game_ready(page, ready)
    return ctx, page, errors


def tap(page, selector, nth=0):
    loc = page.locator(selector).nth(nth)
    loc.wait_for(state="visible")
    loc.tap()
    frames(page)


def fits_the_phone(page, selectors):
    """Nothing runs off the side, and each control is a finger's size."""
    assert (
        page.evaluate("document.documentElement.scrollWidth") <= VIEW["width"]
    ), "the page scrolls sideways"
    for sel in selectors:
        for box in page.eval_on_selector_all(
            sel,
            "els => els.map(e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height, e.textContent.trim()]; })",
        ):
            x, y, w, h, label = box
            assert (
                x >= 0 and x + w <= VIEW["width"] + 0.5
            ), "%s %s runs off the side" % (sel, label)
            assert min(w, h) >= TOUCH_MIN_PX, "%s %r is %dx%d, too small to press" % (
                sel,
                label,
                w,
                h,
            )


def sheet_text(page):
    page.wait_for_selector(END_SHEET, timeout=END_WAIT_MS)
    return page.inner_text(END_SHEET)
