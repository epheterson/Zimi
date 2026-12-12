"""Reader View survives a reload and a copied link.

The article's address carries it (&rv=1) while it is on and drops it when it is off, so reloading the page, or opening
the same address elsewhere, reads the article the way it was left.

Run: pytest tests/test_reader_view_address.py -v
"""

import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import zimi.renderer as renderer  # noqa: E402
import zimi.server as srv  # noqa: E402
from tests.kit_reader_view_address import served  # noqa: E402,F401

ON = "() => { var d = document.getElementById('reader-frame').contentDocument; return !!(d && d.querySelector('.zimi-reader')); }"
LOADED = "() => { var d = document.getElementById('reader-frame').contentDocument; return !!(d && d.body && d.body.children.length) && document.getElementById('reader-loading').classList.contains('hidden'); }"




def test_reader_view_comes_back_on_reload_and_on_the_same_link(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            ctx = br.new_context(**pw.devices["iPhone 13"])
            pg = ctx.new_page()
            pg.goto(served + "/?a=plainread%2FA%2Findex")
            pg.wait_for_function(LOADED, timeout=30000)
            assert not pg.evaluate(ON), "off until asked"
            assert "rv=1" not in pg.url
            pg.evaluate("() => _readerViewToggle()")
            pg.wait_for_function(ON, timeout=10000)
            assert pg.url.endswith("&rv=1"), pg.url
            pg.reload()
            pg.wait_for_function(ON, timeout=30000)
            assert pg.url.endswith("&rv=1"), pg.url
            # The same address in a fresh page, with nothing remembered.
            other = br.new_context(**pw.devices["iPhone 13"]).new_page()
            other.goto(pg.url)
            other.wait_for_function(ON, timeout=30000)
            # Off again: the address says so, and a reload reads the page as written.
            pg.evaluate("() => _readerViewToggle()")
            pg.wait_for_function("() => location.search.indexOf('rv=1') < 0")
            pg.reload()
            pg.wait_for_function(LOADED, timeout=30000)
            assert not pg.evaluate(ON)
        finally:
            br.close()
