"""A name box is plain text to every browser and password manager: never taken for a login.

Run: pytest tests/test_name_fields_browser.py -v
"""

import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from tests.kit_almanac_corners_browser import base  # noqa: E402,F401

GAMES = os.path.join(ROOT, "zimi", "builtin", "games")
SHOT = os.environ.get("NAME_SHOTS", "")

_CHECK = """(sel) => {
  const i = document.querySelector(sel), f = i.closest('form');
  const scope = f || document.body;
  return { type: i.type, name: i.getAttribute('name'), auto: i.getAttribute('autocomplete'),
           formAuto: f && f.getAttribute('autocomplete'), ignore: i.hasAttribute('data-1p-ignore'),
           inForm: !!f, passwords: scope.querySelectorAll('input[type=password], input[autocomplete*=password], input[autocomplete=username]').length,
           inputsInForm: f ? f.querySelectorAll('input').length : 1 };
}"""


def test_the_display_name_sheet_is_not_a_login(base):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        for width in (390, 1280):
            br = pw.chromium.launch()
            pg = br.new_context(viewport={"width": width, "height": 700}, service_workers="block").new_page()
            pg.goto(base + "/")
            pg.wait_for_function("() => typeof _displayNameSheet === 'function'", timeout=60000)
            pg.evaluate("() => _displayNameSheet({ current: 'Sam', save: () => Promise.resolve({ status: 200, j: {} }) })")
            got = pg.evaluate(_CHECK, "#name-sheet-input")
            if SHOT:
                pg.screenshot(path=os.path.join(SHOT, "name-sheet-%d.png" % width))
            br.close()
            assert got["type"] == "text" and got["auto"] == "off" and got["formAuto"] == "off", got
            assert got["name"] and "pass" not in got["name"] and got["ignore"], got
            assert got["passwords"] == 0 and got["inputsInForm"] == 1, got


def test_the_games_name_box_helper_makes_plain_text():
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright

    util = open(os.path.join(GAMES, "util.js"), encoding="utf-8").read()
    with sync_playwright() as pw:
        for width in (390, 1280):
            br = pw.chromium.launch()
            pg = br.new_context(viewport={"width": width, "height": 700}).new_page()
            pg.set_content("<body><div id=host></div></body>")
            pg.add_script_tag(content=util)
            pg.evaluate("() => { const i = document.createElement('input'); i.className = 'gs-seat-name'; "
                        "ZimiUtil.plainName(i, 'seat-1'); document.getElementById('host').appendChild(i); }")
            got = pg.evaluate(_CHECK, ".gs-seat-name")
            if SHOT:
                pg.screenshot(path=os.path.join(SHOT, "seat-name-%d.png" % width))
            br.close()
            assert got["type"] == "text" and got["auto"] == "off" and got["name"] == "seat-1" and got["ignore"], got
            assert not got["inForm"] and got["passwords"] == 0, got


def test_every_games_name_box_goes_through_the_helper():
    for f in ("handoff.js", "oddone.js", "memory.js", "pet.js", "zimcity-sheets.js"):
        src = open(os.path.join(GAMES, f), encoding="utf-8").read()
        assert "ZimiUtil.plainName(" in src, f
    for f in os.listdir(GAMES):
        if f.endswith(".js"):
            src = open(os.path.join(GAMES, f), encoding="utf-8").read()
            assert not re.search(r"\.type\s*=\s*'password'|type:\s*'password'", src), f
