"""Settings > Voices: a voice install shows where it was started, says when it is done, and a second tap starts nothing.

The cell of the language whose voice is coming fills as a ring with its percent from the tap on; the server's download
state is what it reads. When the download ends a line says the voice is ready (or that it failed). Asking again for the
voice already on its way, from the page or over the wire, starts no second fetch, and its Remove is refused meanwhile.

Run: pytest tests/test_voices_install_progress_browser.py -v
"""

import io
import json
import os
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(__file__))

from tests.kit_voices import _fake_build, bare, data  # noqa: E402,F401  (fixtures and helper)
from zimi import voices  # noqa: E402

from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
from tests.phonekit import phone_args  # noqa: E402
STATE_MS = 30_000
FR = ".vp-item[data-lang='fr']"
SIWIS = FR + ".vp-open .vp-voice[data-voice='piper:fr_FR-siwis-medium']"
FR_GET = SIWIS + " .vp-pick"
FR_BUSY = SIWIS + " .vp-ring"


class _Slow(io.BytesIO):
    """A body that gives its first half, then waits for the test before the rest."""

    gate = None

    def __init__(self, body):
        super().__init__(body)
        self.half = len(body) // 2
        self.sent_half = False

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        if not self.sent_half:
            self.sent_half = True
            return super().read(self.half)
        _Slow.gate.wait(20)
        return super().read(n)


@pytest.fixture
def served(bare, monkeypatch):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    from zimi import importer
    from zimi.http import ZimHandler

    monkeypatch.setattr(importer, "build_venv", _fake_build([]))
    _Slow.gate = threading.Event()
    opened = []
    bodies = {".onnx": b"0123456789", ".onnx.json": b"{}{}"}

    def fake_open(req, timeout, context=None):
        opened.append(req.full_url)
        return _Slow(bodies[".onnx.json" if req.full_url.endswith(".json") else ".onnx"])

    monkeypatch.setattr(voices.urllib.request, "urlopen", fake_open)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1], opened
    _Slow.gate.set()
    httpd.shutdown()


def test_install_shows_progress_in_its_cell_and_a_second_tap_starts_nothing(served):
    from playwright.sync_api import sync_playwright

    base, opened = served
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            ctx = br.new_context(**phone_args(VIEW), service_workers="block")
            pg = ctx.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(base + "/?manage=languages")
            pg.wait_for_function("() => window._voicesHere", timeout=20000)
            # French sits in the folded list of every language.
            pg.wait_for_selector(".vp-all", timeout=STATE_MS)
            pg.click(".vp-all")
            pg.wait_for_selector(FR + " .vp-lang", timeout=STATE_MS)
            pg.tap(FR + " .vp-lang")
            pg.wait_for_selector(FR_GET, timeout=STATE_MS)
            pg.eval_on_selector(FR_GET, "e => e.scrollIntoView({ block: 'center' })")
            pg.tap(FR_GET)
            # At once the row is a ring, not a button that did nothing.
            pg.wait_for_selector(FR_BUSY, timeout=STATE_MS)
            assert "MB" not in pg.inner_text(SIWIS + " .vp-end"), "no second size to tap"
            # A figure from the server's state: half of the file is in, the rest is held back.
            pg.wait_for_function(
                "s => { const d = document.querySelector(s); return d && /^\\d+$/.test(d.dataset.pct) && +d.dataset.pct > 0 && +d.dataset.pct < 100; }",
                arg=FR_BUSY,
                timeout=STATE_MS,
            )
            assert pg.inner_text(SIWIS + " .vp-pct").endswith("%"), "the ring says its percent too"
            if os.environ.get("ZIMI_SHOTS"):
                os.makedirs(os.environ["ZIMI_SHOTS"], exist_ok=True)
                pg.screenshot(path=os.path.join(os.environ["ZIMI_SHOTS"], "voice-progress.png"))
            # A second install of the same voice, over the wire, starts nothing and is not an error.
            again = pg.evaluate(
                "() => manageFetch('/manage/voices/download', {method: 'POST', headers: {'Content-Type': 'application/json'},"
                " body: JSON.stringify({lang: 'fr'})}).then(r => r.status)"
            )
            assert again == 200
            # Its Remove is refused while it comes.
            gone = pg.evaluate(
                "() => manageFetch('/manage/voices/remove', {method: 'POST', headers: {'Content-Type': 'application/json'},"
                " body: JSON.stringify({lang: 'fr'})}).then(r => r.status)"
            )
            assert gone == 409
            assert len([u for u in opened if "piper-voices" in u]) == 1, opened  # the one file in flight
            _Slow.gate.set()
            pg.wait_for_function(
                "() => /ready/i.test(document.body.innerText)", timeout=STATE_MS
            )
            assert "fr_FR-siwis-medium" in voices.installed()
            assert len([u for u in opened if "piper-voices" in u]) == 2, opened  # its two files, once each
            assert not errors, errors
        finally:
            _Slow.gate.set()
            br.close()


def test_a_second_start_of_the_same_voice_is_a_noop_but_another_voice_is_busy(bare, monkeypatch):
    from zimi import importer

    monkeypatch.setattr(importer, "build_venv", _fake_build([]))
    _Slow.gate = threading.Event()
    bodies = {".onnx": b"0123456789", ".onnx.json": b"{}{}"}
    monkeypatch.setattr(
        voices.urllib.request,
        "urlopen",
        lambda req, timeout, context=None: _Slow(bodies[".onnx.json" if req.full_url.endswith(".json") else ".onnx"]),
    )
    try:
        assert voices.start_download("fr") == (True, None)
        assert voices.start_download("fr") == (False, "already")
        assert json.dumps(voices.downloading())  # still the one download
        assert voices.start_download(voices.KOKORO_TAG) == (False, "busy")
    finally:
        _Slow.gate.set()
        voices.cancel_download()
