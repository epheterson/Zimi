"""Two rules of app.css that reach past their own view.

- Add user's allowlist checkboxes are checkboxes, not text fields: their own 18px box, amber when checked.
- The output keeps room for Home's side rail only while the rail is there: a view that replaces the output (Manage)
  leaves the has-rail class behind, and at 390px that room would leave the content a sliver.

Run: pytest tests/test_manage_rail_checkbox_css_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zimi.renderer as renderer  # noqa: E402

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "static")


def _measure(body, script, width=390):
    pytest.importorskip("playwright")
    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from playwright.sync_api import sync_playwright

    css = "".join(open(os.path.join(STATIC, n), encoding="utf-8").read() for n in ("tokens.css", "kit.css", "app.css"))
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_context(viewport={"width": width, "height": 844}).new_page()
        page.set_content("<!doctype html><meta name=viewport content='width=device-width'><style>%s</style><body>%s" % (css, body))
        out = page.evaluate(script)
        b.close()
    return out


def test_an_allowlist_checkbox_is_its_own_size_and_amber_when_checked():
    got = _measure(
        "<div class='ms-user-add'><label><input type='checkbox' id='cb' checked> Wikipedia</label>"
        "<input type='text' id='tx'></div>",
        """() => ({w: document.getElementById('cb').getBoundingClientRect().width,
                   tx: document.getElementById('tx').getBoundingClientRect().width,
                   bg: getComputedStyle(document.getElementById('cb')).backgroundColor})""",
    )
    assert got["w"] == 18, got
    assert got["tx"] > 100, "a text field still takes the row"
    assert got["bg"] not in ("rgba(0, 0, 0, 0)", "transparent"), got


def test_no_room_is_kept_for_a_rail_that_is_not_there():
    got = _measure(
        "<div class='container'><div id='output' class='has-rail'><div class='manage-wrap'>Manage</div></div></div>",
        "() => parseFloat(getComputedStyle(document.getElementById('output')).paddingInlineEnd)",
    )
    assert got < 50, got
    kept = _measure(
        "<div class='container'><div id='output' class='has-rail'><aside class='home-rail'></aside></div></div>",
        "() => parseFloat(getComputedStyle(document.getElementById('output')).paddingInlineEnd)",
        width=1700,
    )
    assert kept >= 300, kept
