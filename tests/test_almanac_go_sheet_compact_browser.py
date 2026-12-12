"""The 3D Go sheet keeps its head tight: the search field, the tab strip and the pills take little height, so the list starts high and more bodies show without scrolling, and every tab stays a finger's height.

Run: pytest tests/test_almanac_go_sheet_compact_browser.py -v
"""

from tests.kit_almanac_go_sheet_browser import PORTRAIT, _open  # noqa: E402,F401

import os

import pytest

from tests.kit_almanac_places_browser import GL_ARGS, library  # noqa: E402,F401  (library is a fixture)

SHOT = os.path.join(os.environ.get("TMPDIR", "/tmp"), "go-sheet-phone.png")
DESKTOP = {"width": 1280, "height": 800}
TOUCH_PX = 44
# (the first list row's top, in CSS px from the window's top; measured on the phone, with room for a font's rounding)
PHONE_FIRST_ROW_MAX_Y = 435
HEAD_MAX_H = 155
MEASURE = """() => {
  var r = function (s) { var e = document.querySelector(s); return e ? e.getBoundingClientRect() : null; };
  var tabs = Array.from(document.querySelectorAll('[data-ae-tab]')).map(function (b) { return b.getBoundingClientRect().height; });
  var row = r('#ae-go-groups [data-ae-go]'), strip = r('.ae-go-tabs'), head = r('.ae-go-head'), nav = r('.ae-go-nav');
  return { rowY: row && row.top, strip: strip && strip.height, head: head && head.height, nav: nav && nav.height, tabs: tabs };
}"""


def _measure(library, view):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, view)
            pg.click("#ae-find")
            pg.wait_for_selector("#ae-go", state="visible")
            pg.wait_for_function("() => !!_aeLm && !!_aeTracks", timeout=60_000)
            pg.wait_for_function("() => !!document.querySelector('#ae-go-groups [data-ae-go]')", timeout=60_000)
            pg.wait_for_timeout(800)
            out = pg.evaluate(MEASURE)
            print("MEASURE", view, out)
            assert not errors, errors
            ctx.close()
            return out
        finally:
            br.close()


def test_the_phone_sheet_list_starts_high_and_every_tab_is_a_finger_tall(library):
    out = _measure(library, PORTRAIT)
    assert out["rowY"] <= PHONE_FIRST_ROW_MAX_Y and out["head"] <= HEAD_MAX_H, out
    assert len(out["tabs"]) == 3 and all(h >= TOUCH_PX for h in out["tabs"]), out


def test_the_desktop_sheet_keeps_its_tabs_and_list(library):
    out = _measure(library, DESKTOP)
    assert out["rowY"] is not None and len(out["tabs"]) == 3, out


CLEAR_OF_THE_X = """() => {
  var x = document.getElementById('ae-find').getBoundingClientRect();
  var body = document.querySelector('.ae-go-body'), b = body.getBoundingClientRect();
  var hits = [];
  var scrolls = [0, 0.5, 1];
  scrolls.forEach(function (f) {
    body.scrollTop = f * (body.scrollHeight - body.clientHeight);
    document.querySelectorAll('#ae-go-groups [data-ae-go]').forEach(function (row) {
      var r = row.getBoundingClientRect();
      var l = Math.max(r.left, b.left), t = Math.max(r.top, b.top), rr = Math.min(r.right, b.right), bb = Math.min(r.bottom, b.bottom);
      if (rr <= l || bb <= t) return;   // scrolled out of the list's window
      if (l < x.right && rr > x.left && t < x.bottom && bb > x.top) hits.push([f, row.textContent.trim().slice(0, 20)]);
    });
  });
  return { hits: hits, bodyBottom: b.bottom, xTop: x.top };
}"""


def test_no_row_sits_under_the_close_circle_on_the_phone(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            pg.click("#ae-find")
            pg.wait_for_selector("#ae-go", state="visible")
            pg.wait_for_function("() => !!document.querySelector('#ae-go-groups [data-ae-go]')", timeout=60_000)
            pg.wait_for_timeout(800)
            out = pg.evaluate(CLEAR_OF_THE_X)
            print("CLEAR", out)
            assert not out["hits"] and out["bodyBottom"] <= out["xTop"] + 1, out
            pg.screenshot(path=SHOT)
            assert not errors, errors
            ctx.close()
        finally:
            br.close()
