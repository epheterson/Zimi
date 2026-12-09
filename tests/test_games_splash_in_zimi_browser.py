"""A game opened inside Zimi shows its launch screen.

Zimi opens every game with its language and text direction in the hash ("#lang=en&dir=ltr"), and the shelf adds the
room. Those say nothing about the game, so the splash (what it is, how to play, its history, New game, Watch) still
opens. A hash that names a place of the game's own (a shared position) still goes straight to it.
?intro=1 because an automated browser is not a first visit.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_splash_in_zimi_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401


def _splash_open(served, browser, tail):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    try:
        page.goto("%s/noughts.html?intro=1%s" % (served, tail))
        page.wait_for_selector("#nc-board")
        page.wait_for_timeout(600)
        return page.locator(".gs-sheet:not([hidden])").count() == 1
    finally:
        ctx.close()


@pytest.mark.parametrize("tail", ["", "#lang=en&dir=ltr", "#lang=fr&dir=ltr&room=kids"])
def test_the_splash_opens_with_zimis_own_hash(served, browser, tail):
    assert _splash_open(served, browser, tail)


def test_a_hash_of_the_games_own_goes_straight_to_the_game(served, browser):
    assert not _splash_open(served, browser, "#lang=en&pos=x")
