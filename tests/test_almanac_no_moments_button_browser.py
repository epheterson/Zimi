"""The 2D Almanac page carries no Moments button: Moments are chosen in the 3D view's Go to sheet only.

Checked on the shipped files, served by Zimi, in headless Chromium at an iPhone's size: in the first frame the shell draws
before anything loads, once the page has settled, and with the page scrolled so the pinned strip is up. The Almanac's own
ZIM is built from the same source, so its staged shell and the scripts it ships are checked for the old button's markup.

Run: pytest tests/test_almanac_no_moments_button_browser.py -v
"""

import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tests.kit_almanac_phone_defects_browser import (
    PLACE,
    VIEW,
    browser,
    served,
)  # noqa: E402,F401

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "static")

# Every control on the page that is named, labelled or classed as a Moment.
MOMENT_CONTROLS = """() => [...document.querySelectorAll('button, [role=button], a[href], summary')]
  .filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; })
  .map(e => [e.className, e.getAttribute('aria-label') || '', e.title || '', (e.textContent || '').trim()].join(' | '))
  .filter(s => /moment|alm-ck-mom/i.test(s))"""


def _page(browser):
    ctx = browser.new_context(
        viewport=VIEW,
        has_touch=True,
        is_mobile=True,
        service_workers="block",
        locale="en-US",
        timezone_id="America/Los_Angeles",
    )
    ctx.add_init_script(
        "try { localStorage.setItem('zimi_almanac_place', %r); } catch (e) {}" % PLACE
    )
    return ctx, ctx.new_page()


def test_no_moments_button_on_the_2d_page(browser, served):
    ctx, pg = _page(browser)
    try:
        pg.goto(served + "/", wait_until="domcontentloaded")
        pg.wait_for_function("() => typeof openAlmanac === 'function'", timeout=60_000)
        pg.evaluate("openAlmanac()")
        pg.wait_for_function(
            "() => !!document.getElementById('almanac-head-date')", timeout=60_000
        )
        assert pg.evaluate(MOMENT_CONTROLS) == [], "the first frame has a Moments button"
        pg.wait_for_function(
            "() => typeof _almShownAt !== 'undefined' && _almShownAt > 0", timeout=60_000
        )
        pg.wait_for_timeout(2000)
        assert pg.evaluate(MOMENT_CONTROLS) == [], "the settled page has a Moments button"
        pg.mouse.wheel(0, 1500)
        pg.wait_for_timeout(1000)
        assert pg.evaluate(MOMENT_CONTROLS) == [], "the pinned strip has a Moments button"
    finally:
        ctx.close()


def test_no_script_or_stage_still_draws_a_moments_button_in_the_clock():
    """The first-frame clock and the live clock build no button for Moments, in the served files or the own ZIM's staging."""
    for name in ("app.js", "almanac.js"):
        with open(os.path.join(STATIC, name), encoding="utf-8") as f:
            src = f.read()
        assert not re.search(r"alm-ck-mom\b", src), name + " still draws a Moments button in the clock"
    from zimi import almanacstage

    with open(os.path.join(STATIC, "app.js"), encoding="utf-8") as f:
        app = f.read()
    with open(os.path.join(os.path.dirname(STATIC), "builtin", "almanac", "index.html"), encoding="utf-8") as f:
        host = f.read()
    shell = almanacstage.shell_source(app, host)
    assert not re.search(r"alm-ck-mom\b", shell), "the own ZIM's shell draws a Moments button"
