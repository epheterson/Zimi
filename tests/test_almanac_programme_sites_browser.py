"""A landing's card lists the other sites of its programme (Apollo 11 to 17) as small numbers; a tap goes to that site.

Run: pytest tests/test_almanac_programme_sites_browser.py -v
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from tests.kit_almanac_go_sheet_browser import PORTRAIT, _open  # noqa: E402
from tests.kit_almanac_places_browser import GL_ARGS, library  # noqa: E402,F401

OPEN_SITE = """(name) => {
  var row = _aeLm.moon.filter(r => r[0] === name)[0];
  _aeLmOpen('moon', row);
  return !!row;
}"""
CHIPS = """() => Array.from(document.querySelectorAll('#ae-card .ae-lm-sib')).map(b => ({
  n: b.textContent, label: b.getAttribute('aria-label'), now: b.getAttribute('aria-current'), h: b.getBoundingClientRect().height, w: b.getBoundingClientRect().width }))"""


def _open_site(pg, name):
    pg.evaluate("() => _aeLmLoad()")
    pg.wait_for_function("() => !!_aeLm", timeout=60_000)
    return pg.evaluate(OPEN_SITE, name)


def _run(library, body):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            body(pg)
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_an_apollo_site_card_lists_the_six_sites_and_a_tap_goes_to_one(library):
    def body(pg):
        assert _open_site(pg, "Apollo 15")
        pg.wait_for_selector("#ae-card .ae-lm-sib", timeout=30_000)
        chips = pg.evaluate(CHIPS)
        assert [c["n"] for c in chips] == ["11", "12", "14", "15", "16", "17"], chips
        assert [c["label"] for c in chips][0] == "Apollo 11"
        assert [c["n"] for c in chips if c["now"] == "true"] == ["15"], chips
        assert all(c["h"] >= 34 and c["w"] >= 34 for c in chips), chips   # a thumb's size
        pg.click("#ae-card .ae-lm-sib[aria-label='Apollo 17']")
        pg.wait_for_function("() => _ae.lm && _ae.lm.row[0] === 'Apollo 17'", timeout=10_000)
        pg.wait_for_selector("#ae-card .ae-lm-sib[aria-label='Apollo 17'][aria-current=true]", timeout=10_000)
        card = pg.evaluate("() => { var r = document.getElementById('ae-card').getBoundingClientRect(); return [r.left, r.right, innerWidth]; }")
        assert card[0] >= 0 and card[1] <= card[2], card   # the row stays inside the screen
        last = pg.evaluate("() => { var b = document.querySelector('#ae-card .ae-lm-sib:last-child').getBoundingClientRect(); return [b.right, innerWidth]; }")
        assert last[0] <= last[1], last   # all six are on screen, none scrolled out of the card

    _run(library, body)


def test_a_lone_site_has_no_row(library):
    def body(pg):
        assert _open_site(pg, "Chandrayaan-3")
        pg.wait_for_selector("#ae-card:not([hidden])", timeout=30_000)
        assert pg.evaluate(CHIPS) == []

    _run(library, body)
