"""Tic-Tac-Toe: playing a friend on one device is a tap on the board's own page, not a setting in the Menu.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_noughts_friend_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402
from tests.kit_games_persist_browser import VIEW, browser, served, tap  # noqa: E402,F401


def _open(served, browser):
    ctx = browser.new_context(viewport=VIEW, has_touch=True, service_workers="block")
    page = ctx.new_page()
    page.goto("%s/noughts.html" % served)
    shell_ready(page)
    return ctx, page


def test_the_choice_of_a_friend_is_on_the_board_page_and_starts_a_two_person_game(served, browser):
    ctx, page = _open(served, browser)
    try:
        friend = page.locator("#nc-opp button", has_text="friend")
        assert friend.count() == 1, "the page itself offers a friend"
        box = friend.bounding_box()
        assert 0 <= box["x"] and box["x"] + box["width"] <= VIEW["width"], box
        assert 0 <= box["y"] and box["y"] + box["height"] <= VIEW["height"], box
        tap(page, friend)
        assert friend.get_attribute("aria-pressed") == "true"
        cells = page.locator(".nc-cell")
        tap(page, cells.nth(0))
        tap(page, cells.nth(4))
        marks = page.evaluate("() => __noughts.board")
        assert marks[0] == "X" and marks[4] == "O", "the second tap is the friend's, with no computer answer: %r" % (marks,)
        tap(page, page.locator("#nc-opp button", has_text="Zimi"))
        assert page.evaluate("() => __noughts.board.filter(Boolean).length") <= 1, "choosing Zimi starts a fresh game"
    finally:
        ctx.close()
