"""The Coloring book and Picture slide pictures: every picture is a set of closed, tappable parts inside the box, with a name in
every language.

Run: pytest tests/test_games_colorpics_browser.py -v
"""

import json
import os

import pytest

GAMES = os.environ.get("ZIMI_TEST_GAMES_DIR") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games"
)
MIN_PARTS = 6          # a picture is more than a blob: enough parts to color
MIN_TAP = 6            # a part smaller than this (box units) is detail, not a part
SLACK = 3              # a part may bleed a little past the paper edge
LANGS = ("en", "ar", "de", "es", "fr", "he", "hi", "pt", "ru", "zh")

PROBE = """() => {
  const Z = window.ZimiColorPics, out = [];
  Z.PICS.forEach((pic) => {
    const host = document.createElement('div');
    host.innerHTML = Z.svg(pic);
    document.body.appendChild(host);
    const parts = [...host.querySelectorAll('[data-part]')].map((el) => {
      const b = el.getBBox(), d = el.getAttribute('d');
      return { w: b.width, h: b.height, x: b.x, y: b.y, tag: el.tagName, open: d !== null && !/z\\s*$/i.test(d) };
    });
    out.push({ id: pic.id, set: pic.set, parts });
    host.remove();
  });
  return out;
}"""


@pytest.fixture(scope="module")
def pictures():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            pytest.skip("Chromium is not installed: %s" % e)
        pg = b.new_page()
        pg.set_content("<body></body>")
        pg.add_script_tag(path=os.path.join(GAMES, "colorpics.js"))
        data = pg.evaluate(PROBE)
        b.close()
    return data


def test_every_picture_has_enough_parts(pictures):
    assert len(pictures) >= 24
    few = [p["id"] for p in pictures if len(p["parts"]) < MIN_PARTS]
    assert not few, few


def test_every_part_is_closed(pictures):
    bad = [(p["id"], i) for p in pictures for i, s in enumerate(p["parts"]) if s["open"]]
    assert not bad, bad


def test_every_part_sits_inside_the_box(pictures):
    bad = [
        (p["id"], i)
        for p in pictures
        for i, s in enumerate(p["parts"])
        if s["x"] < -SLACK or s["y"] < -SLACK or s["x"] + s["w"] > 100 + SLACK or s["y"] + s["h"] > 100 + SLACK
    ]
    assert not bad, bad


def test_every_part_is_big_enough_to_tap(pictures):
    bad = [(p["id"], i, round(s["w"], 1), round(s["h"], 1)) for p in pictures for i, s in enumerate(p["parts"]) if min(s["w"], s["h"]) < MIN_TAP]
    assert not bad, bad


def test_every_picture_is_named_in_every_language(pictures):
    missing = []
    for lang in LANGS:
        with open(os.path.join(GAMES, "text", lang + ".json"), encoding="utf-8") as f:
            text = json.load(f)
        for p in pictures:
            if "colorpics.pic.%s" % p["id"] not in text:
                missing.append((lang, p["id"]))
        for s in {p["set"] for p in pictures}:
            if "colorpics.set.%s" % s not in text:
                missing.append((lang, s))
    assert not missing, missing
