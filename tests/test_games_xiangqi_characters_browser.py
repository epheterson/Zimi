"""Xiangqi and Janggi pieces are written in their characters by default, in any language (the pictures stay a setting).

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_xiangqi_characters_browser.py -v
"""

import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import game_ready  # noqa: E402
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401

CJK = re.compile(r"[一-鿿]")


@pytest.mark.parametrize("game,piece", [("xiangqi", ".xq-pc"), ("janggi", ".jg-pc")])
def test_pieces_default_to_characters(served, browser, game, piece):  # noqa: F811
    ctx = browser.new_context(viewport=VIEW)
    page = ctx.new_page()
    page.goto("%s/%s.html" % (served, game))
    page.wait_for_function("document.querySelectorAll('%s').length >= 16" % piece)
    game_ready(page)
    texts = page.evaluate("[...document.querySelectorAll('%s')].map(e => ({icon: e.classList.contains('icon'), text: e.textContent}))" % piece)
    assert texts and not any(t["icon"] for t in texts)
    assert all(CJK.fullmatch(t["text"].strip()) for t in texts), texts[:4]
    ctx.close()
