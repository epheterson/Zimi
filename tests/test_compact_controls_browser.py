"""Controls in compact settings rows are as tall as the row's text needs, on a phone and on desktop.

Run: pytest tests/test_compact_controls_browser.py -v
"""

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from test_offline_panel_browser import DESKTOP, PHONE, Fake, _open, base  # noqa: E402,F401

COMPACT_MAX = 30  # px: the compact control height (28) plus rounding


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_update_frequency_select_and_accent_chooser_are_compact(base, viewport):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _open(pw, base, Fake(), viewport=viewport)
        pg.wait_for_selector("#auto-update-freq", timeout=30000)
        sel = pg.evaluate("() => document.getElementById('auto-update-freq').getBoundingClientRect().height")
        assert sel <= COMPACT_MAX, sel
        # The English voice accent chooser (GB / US) is drawn by app.js into Settings > Voices; the same
        # markup is placed in the pane here so its rules are measured without a voice engine installed.
        btn = pg.evaluate(
            """() => {
                 var pane = document.querySelector('.ms-pane');
                 pane.insertAdjacentHTML('beforeend', '<div class="app-theme-seg vp-accent" role="radiogroup">' +
                   '<button class="app-theme-btn active">US</button><button class="app-theme-btn">GB</button></div>');
                 return document.querySelector('.vp-accent .app-theme-btn').getBoundingClientRect().height;
               }"""
        )
        assert btn <= COMPACT_MAX, btn
        br.close()


def test_voices_row_links_to_settings_voices(base):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _open(pw, base, Fake(), viewport=PHONE)
        link = pg.locator('.offline-row[data-offline="voices"] .offline-customize a')
        assert link.count() == 1
        link.click()
        pg.wait_for_selector("#ms-voices", timeout=30000)
        assert pg.evaluate("() => !!document.getElementById('ms-voices')")
        br.close()
