"""Read aloud on a Wiktionary entry: the menu row and the top bar speaker are
offered, and the plan reads the entry's own prose.

Real server on Kiwix's own Wiktionary page (tests/dictionary_fixture.py), the
reader at 390 px; the plan is what Read aloud sends.
"""

import os
import socket
import subprocess
import sys

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from games_wait import wait_for_server  # noqa: E402
import dictionary_fixture as fx  # noqa: E402

PHONE = dict(
    viewport={"width": 390, "height": 844},
    device_scale_factor=2,
    is_mobile=True,
    has_touch=True,
    service_workers="block",
)


@pytest.fixture(scope="module")
def zimi(tmp_path_factory):
    base = tmp_path_factory.mktemp("wiktread")
    zims, data = base / "zims", base / "data"
    zims.mkdir()
    data.mkdir()
    fx.build_library(str(zims))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(
        os.environ,
        ZIMI_TORRENT="0",
        ZIMI_OFFLINE="1",
        ZIMI_RATE_LIMIT="1000000",
        ZIM_DIR=str(zims),
        ZIMI_DATA_DIR=str(data),
        ZIMI_MANAGE="1",
        ZIMI_MANAGE_OPEN="1",
    )
    env.pop("ZIMI_BUILTIN_ZIMS", None)
    proc = subprocess.Popen(
        [sys.executable, "-m", "zimi", "serve", "--port", str(port)],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        if not wait_for_server(port):
            pytest.skip("zimi did not start")
        yield "http://127.0.0.1:%d" % port
    finally:
        proc.terminate()
        proc.wait(timeout=20)


def test_a_wiktionary_entry_is_offered_read_aloud_and_read(zimi):
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            pg = b.new_context(**PHONE).new_page()
            # the entry a search result for a Wiktionary page opens
            pg.goto(zimi + "/?dictionary=water", wait_until="load")
            pg.wait_for_function(
                "() => typeof _appTop !== 'undefined' && _dictOpen && !_appTop",
                timeout=30000,
            )
            pg.wait_for_timeout(2000)
            # a device that can speak, as a browser with a voice does
            pg.evaluate("() => { _TTS_AVAILABLE = true; }")
            assert pg.evaluate("() => _ttsOffered()")
            html = pg.evaluate("() => _buildTopbarMenuHtml()")
            assert 'id="tbm-tts"' in html, html[:2000]
            assert pg.evaluate("() => _ttsLoad()"), "readaloud.js did not load"
            chunks = pg.evaluate(
                "() => { const p = _ttsMakePlan(_ttsFrameDoc()); return p && p.chunks.map(c => c.text); }"
            )
            assert chunks, "nothing would be read"
            text = " ".join(chunks)
            print("PLAN", len(text), text[:700], "...", text[-500:])
            assert "liquid" in text.lower(), text[:600]
            # the pronunciation lines are a key to a sound, not words to say
            assert "ə" not in text and "Hyphenation" not in text, text[:600]
        finally:
            b.close()


def test_the_menu_row_is_on_an_entry_and_not_on_the_front(zimi):
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            pg = b.new_context(
                viewport={"width": 1280, "height": 800}, service_workers="block"
            ).new_page()
            pg.goto(zimi + "/?dictionary=water", wait_until="load")
            pg.wait_for_function(
                "() => typeof _appTop !== 'undefined' && _dictOpen && !_appTop",
                timeout=30000,
            )
            pg.evaluate("() => { _TTS_AVAILABLE = true; }")
            assert 'id="tbm-tts"' in pg.evaluate("() => _buildTopbarMenuHtml()")
            pg.goto(zimi + "/#dictionary", wait_until="load")
            pg.wait_for_function("() => _dictOpen && _appTop", timeout=30000)
            pg.evaluate("() => { _TTS_AVAILABLE = true; }")
            assert 'id="tbm-tts"' not in pg.evaluate("() => _buildTopbarMenuHtml()")
        finally:
            b.close()
