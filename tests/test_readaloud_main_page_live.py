"""Read aloud on a wiki's main page: its boxes are laid out in a table of headings and
lists (no <p>), which was skipped as a data table, so only the banner was read and the
voice then had nothing more to say (1.15.6: "just the header").

Real server on a fixture ZIM, the reader at 390 px; the plan is what Read aloud sends.
"""

from tests.kit_readaloud_main_page_live import HERE, PHONE, zimi  # noqa: E402,F401

import os
import socket
import subprocess
import sys

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402

sys.path.insert(0, HERE)
from games_wait import wait_for_server  # noqa: E402
from conftest_zim import _Article  # noqa: E402
from libzim.writer import Creator  # noqa: E402






def test_a_main_pages_table_of_boxes_is_read_and_a_data_table_is_not(zimi):
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            pg = b.new_context(**PHONE).new_page()
            pg.goto(zimi + "/?a=wikipedia_pt_test%2FA%2FPrincipal", wait_until="load")
            pg.wait_for_function(
                "() => typeof readerOpen !== 'undefined' && readerOpen", timeout=30000
            )
            pg.wait_for_timeout(1500)
            assert pg.evaluate("() => _ttsLoad()"), "readaloud.js did not load"
            chunks = pg.evaluate(
                "() => _ttsMakePlan(_ttsFrameDoc()).chunks.map(c => c.text)"
            )
            text = " ".join(chunks)
            assert (
                "Artigo em destaque" in text and "Lisboa" in text and "Tejo" in text
            ), chunks
            assert "Dados de caixa" not in text, chunks
        finally:
            b.close()
