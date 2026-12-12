"""The game bar on a phone: a stat that would cut the title ("2048" as "2." beside "148 · Bestwert 148" at 390 px in
German) goes on a second line under the title; where it fits beside the title the bar is as it was. With Help in every
game's bar the English stat no longer fits beside the name at 390 px either, so "fits beside" is shown at 480 px.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_bar_stack_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.phonekit import phone_args, PHONE_VIEW  # noqa: E402

BAR = """() => { const bar = document.querySelector('.ar-bar'), h1 = bar.querySelector('h1');
  return { stack: bar.classList.contains('gs-bar-stack'), cut: h1.scrollWidth > h1.clientWidth + 0.5,
    h: Math.round(bar.getBoundingClientRect().height), right: Math.round(bar.lastElementChild.getBoundingClientRect().right) }; }"""


@pytest.mark.parametrize(
    "lang,stat,width,stacked",
    [("de", "148 · Bestwert 148", 390, True), ("en", "148 · Best 148", 390, True), ("en", "148 · Best 148", 480, False)],
)
def test_2048_keeps_its_name_whole(browser, served, lang, stat, width, stacked):
    ctx = browser.new_context(viewport={"width": width, "height": 700})
    page = ctx.new_page()
    page.goto("%s/2048.html#lang=%s&dir=ltr" % (served, lang))
    page.wait_for_selector(".gs-ready .ar-bar")
    page.evaluate("s => { document.getElementById('tf-stat').textContent = s; }", stat)
    page.wait_for_timeout(300)
    got = page.evaluate(BAR)
    assert not got["cut"], got
    assert got["stack"] is stacked, got
    assert got["h"] == 56, got  # the bar keeps its height
    assert got["right"] <= width - 16 + 1, got  # Menu stays inside the gutter
    ctx.close()


def test_snake_keeps_its_name_whole_when_pause_turns_to_resume(browser, served):
    """A bar is laid out again when a button's words change, not only the stat's: Pause becoming Resume (wider) cut
    "Snake" beside "Apples 0 · Best 0" at 390 px."""
    ctx = browser.new_context(viewport={"width": 390, "height": 844})
    page = ctx.new_page()
    page.goto("%s/snake.html#lang=en&dir=ltr" % served)
    page.wait_for_selector(".gs-sp-play")
    page.click(".gs-sp-play")
    page.wait_for_timeout(300)
    page.click("#sn-pause")
    page.wait_for_function(
        "document.getElementById('sn-pause').textContent.trim() === 'Resume'"
    )
    page.wait_for_timeout(200)
    got = page.evaluate(BAR)
    assert not got["cut"], got
    assert got["h"] == 56 and got["right"] <= 390 - 16 + 1, got
    ctx.close()


def test_snake_title_keeps_its_size_while_playing(browser, served):
    """"Snake" beside "Apples 12 · Best 34" at 390 px was stepped down to 14px to squeeze in, which read as a cut title: the stat
    goes under the title first, and the title stays at the size every other game's has."""
    ctx = browser.new_context(**phone_args(PHONE_VIEW))
    page = ctx.new_page()
    page.goto("%s/snake.html#lang=en&dir=ltr" % served)
    page.wait_for_selector(".gs-sp-play")
    page.click(".gs-sp-play")
    for stat in ("Apples 0 · Best 0", "Apples 12 · Best 34", "Apples 100 · Best 100"):
        page.evaluate("s => { document.getElementById('sn-stat').textContent = s; }", stat)
        page.wait_for_timeout(250)
        got = page.evaluate(
            "() => { const h = document.querySelector('.ar-bar h1'); return { px: h.style.fontSize, "
            "natural: parseFloat(getComputedStyle(h).fontSize), cut: h.scrollWidth > h.clientWidth + 0.5, "
            "stack: document.querySelector('.ar-bar').classList.contains('gs-bar-stack') }; }"
        )
        assert got["px"] == "" and not got["cut"] and got["stack"], (stat, got)
    ctx.close()
