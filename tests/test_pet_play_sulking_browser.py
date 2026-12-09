"""A sulking pet is still offered Play, and playing with it raises its joy and ends the sulk.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_pet_play_sulking_browser.py -p no:randomly -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401

PHONE = {"width": 390, "height": 844}
URL = "pet.html#lang=en&dir=ltr"


def _sulking_pet_page(browser, served):
    ctx = browser.new_context(viewport=PHONE)
    page = ctx.new_page()
    # Midday: at night the pet puts itself to bed and the only care button is Wake.
    page.clock.set_system_time("2026-06-15T12:00:00")
    page.goto("%s/%s" % (served, URL))
    page.wait_for_selector(".gs-ready .gs-menu-btn")
    page.evaluate("""() => {
        const p = __pet.pet, t = __pet.now();
        p.stage = 'baby'; p.hatched = t; p.t = t; p.sulking = true;
        p.food = p.clean = p.energy = 80; p.joy = 0;
        __pet.save();
    }""")
    page.reload()
    page.wait_for_selector(".gs-ready .gs-menu-btn")
    page.keyboard.press("Escape")
    return ctx, page


def test_play_is_offered_while_sulking_and_lifts_the_sulk(browser, served):
    ctx, page = _sulking_pet_page(browser, served)
    assert page.evaluate("__pet.pet.sulking") is True
    page.wait_for_selector("#pt-play")
    for _ in range(2):
        page.click("#pt-play")
        page.wait_for_selector(".ar-sheet:not(.gs-sheet):not([hidden])")
        for _ in range(5):
            page.locator(".ar-sheet:not(.gs-sheet) button", has_text="Left").first.click()
        page.locator(".ar-sheet:not(.gs-sheet) .ar-sheet-actions button", has_text="Close").first.click()
        page.wait_for_timeout(300)
    page.evaluate("__pet.pet.t -= 60000; __pet.catchUp()")
    got = page.evaluate("({ joy: __pet.pet.joy, sulking: __pet.pet.sulking })")
    assert got["joy"] > 10 and got["sulking"] is False, got
    ctx.close()
