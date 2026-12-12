"""The Earth info card (name and place, bottom left) lies wholly on screen and clear of the levers, in the UFO and on the plain Earth, in both orientations, with a long place name and a phone's safe-area insets.

Run: pytest tests/test_almanac_info_card_fits_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_debug3d_browser import _open  # noqa: E402
from tests.kit_almanac_fly_browser import READY_MS, served  # noqa: E402,F401

SIZES = [(390, 844), (844, 390)]
# A notched phone's insets in landscape (the notch side and the home bar); a browser without a notch reports none, so the test writes them in.
INSET_LEFT, INSET_RIGHT, INSET_BOTTOM = 47, 47, 21
LONG_PLACE = "Democratic Republic of the Congo, a name that runs on and on across the whole screen \\u00b7 near somewhere"
INSETS = """([l, r, b]) => {
  for (const s of document.querySelectorAll('style')) {
    if (s.textContent.indexOf('env(safe-area-inset') < 0) continue;
    s.textContent = s.textContent.replace(/env\\(safe-area-inset-left\\)/g, l + 'px').replace(/env\\(safe-area-inset-right\\)/g, r + 'px').replace(/env\\(safe-area-inset-bottom\\)/g, b + 'px');
  }
  window._aePlaceUnder = () => %s;
}""" % ("'" + LONG_PLACE + "'")
CARD = """() => {
  const c = document.getElementById('ah-info'), r = c.getBoundingClientRect(), cs = getComputedStyle(c);
  const others = [...document.querySelectorAll('.af-lever, #ae-views, #ae-mini')].filter(e => e.offsetParent && getComputedStyle(e).visibility !== 'hidden').map(e => {
    const b = e.getBoundingClientRect();
    return { id: e.id || e.className, box: [b.left, b.top, b.right, b.bottom], hit: b.width > 0 && r.left < b.right && r.right > b.left && r.top < b.bottom && r.bottom > b.top };
  });
  return { box: [r.left, r.top, r.right, r.bottom], vw: innerWidth, vh: innerHeight, shown: cs.display !== 'none' && cs.visibility !== 'hidden' && r.width > 0,
           lines: [...c.children].filter(e => e.getClientRects().length).map(e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom, e.textContent]; }),
           clipped: [...c.children].filter(e => e.getClientRects().length && e.scrollHeight > e.clientHeight + 1).map(e => e.textContent), others };
}"""
SETTLED = "() => { const c = document.getElementById('ah-info'); return !!c && c.getBoundingClientRect().width > 0; }"


def _check(pg, size, label):
    pg.wait_for_function(SETTLED, timeout=READY_MS, polling=300)
    pg.wait_for_timeout(1200)
    m = pg.evaluate(CARD)
    left, top, right, bottom = m["box"]
    assert not m["clipped"], ("a line is cut off by its card", label, size, m)
    landscape = size[0] > size[1]
    safe_l, safe_r = (INSET_LEFT, INSET_RIGHT) if landscape else (0, 0)
    assert m["shown"], (label, size, m)
    assert left >= safe_l and right <= m["vw"] - safe_r and top >= 0 and bottom <= m["vh"] - INSET_BOTTOM, (label, size, m)
    assert not [o for o in m["others"] if o["hit"]], (label, size, m)
    for line in m["lines"]:
        assert line[0] >= left - 1 and line[2] <= right + 1 and line[1] >= top - 1 and line[3] <= bottom + 1, ("a line outside its card", label, size, m)


def _open_sized(pw, served, size):
    br, pg, _ = _open(pw, served, "")
    pg.set_viewport_size({"width": size[0], "height": size[1]})
    pg.evaluate(INSETS, [INSET_LEFT if size[0] > size[1] else 0, INSET_RIGHT if size[0] > size[1] else 0, INSET_BOTTOM])
    return br, pg


@pytest.mark.parametrize("size", SIZES)
def test_the_info_card_fits_the_screen_in_the_ufo(served, size):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _open_sized(pw, served, size)
        try:
            pg.evaluate("document.getElementById('ae-fly-btn').click()")
            pg.wait_for_function("() => !!_ae.ship", timeout=READY_MS, polling=500)
            pg.evaluate(INSETS, [INSET_LEFT if size[0] > size[1] else 0, INSET_RIGHT if size[0] > size[1] else 0, INSET_BOTTOM])   # (the flight's own styles arrive with it)
            _check(pg, size, "ufo")
        finally:
            br.close()


@pytest.mark.parametrize("size", SIZES)
def test_the_info_card_fits_the_screen_on_the_plain_earth(served, size):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _open_sized(pw, served, size)
        try:
            _check(pg, size, "earth")
        finally:
            br.close()


SHEET = """() => {
  const e = document.getElementById('ae-info'), b = e.querySelector('.ae-info-body');
  b.scrollTop = b.scrollHeight;
  const r = e.getBoundingClientRect(), last = b.lastElementChild.getBoundingClientRect();
  return { box: [r.left, r.top, r.right, r.bottom], lastBottom: last.bottom, vw: innerWidth, vh: innerHeight, scrolls: b.scrollHeight > b.clientHeight };
}"""


def test_the_earth_sheet_fits_a_phone_on_its_side(served):
    from playwright.sync_api import sync_playwright

    size = (852, 393)
    with sync_playwright() as pw:
        br, pg = _open_sized(pw, served, size)
        try:
            pg.wait_for_function(SETTLED, timeout=READY_MS, polling=300)
            pg.evaluate("_aeOpenInfo('earth')")
            pg.wait_for_function("() => document.getElementById('ae-info').classList.contains('in')", timeout=READY_MS)
            pg.wait_for_timeout(1200)
            m = pg.evaluate(SHEET)
            left, top, right, bottom = m["box"]
            assert left >= INSET_LEFT and right <= m["vw"] - INSET_RIGHT and top >= 0 and bottom <= m["vh"], m
            assert right - left <= m["vw"] * 0.6, ("the world stays in view beside the sheet", m)
            assert bottom - top >= m["vh"] * 0.7, ("the sheet uses the height", m)
            assert m["lastBottom"] <= bottom + 1, ("the last row scrolls into the sheet", m)
        finally:
            br.close()
