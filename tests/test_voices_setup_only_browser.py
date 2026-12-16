"""Settings > Voices, on a phone, for a voice whose files are here and whose engine is not.

The 1.16 Docker image no longer carries Piper and Kokoro. A data folder from the image before keeps the voices.
Natural then read as not downloaded and Get did nothing. Now its voices show the engines' size (no model file
is fetched again), one tap sets the engines up and the voice is simply there, and the pick.

At 390x844. Run: pytest tests/test_voices_setup_only_browser.py -v
"""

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

SHOTS = os.environ.get("ZIMI_SHOTS", "")  # a folder: keep the screenshots there
ENGLISH = ".vp-item[data-lang='en']"
HEART = ENGLISH + ".vp-open .vp-voice[data-voice='kokoro:af_heart']"
STATE_MS = 30_000


def _natural_on_disk():
    """Natural as the old image left it: each pinned file at its size (sparse, so no disk), and the record."""
    pin = voices.VOICES[voices.KOKORO_TAG][0]
    folder = voices._engine_dir(pin.engine)
    os.makedirs(folder, exist_ok=True)
    for name, _url, size in pin.files:
        with open(os.path.join(folder, name), "wb") as f:
            f.truncate(size)
    voices._set_installed(
        pin.engine,
        pin.id,
        {
            "id": pin.id,
            "tag": voices.KOKORO_TAG,
            "revision": pin.revision,
            "bytes": voices._bytes(pin),
            "files": [n for n, _u, _s in pin.files],
            "voice": pin.voice,
        },
    )


@pytest.fixture
def served(bare, monkeypatch):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    from zimi.http import ZimHandler

    def refuse(*a, **k):
        raise AssertionError("a file that is already here was fetched again")

    monkeypatch.setattr(voices.urllib.request, "urlopen", refuse)
    _natural_on_disk()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()


def _shot(pg, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        pg.screenshot(path=os.path.join(SHOTS, name + ".png"))


def _open_english(ctx, base):
    pg = ctx.new_page()
    pg.goto(base + "/?manage=languages")
    pg.wait_for_function("() => window._voicesHere", timeout=20000)
    pg.wait_for_selector(ENGLISH + " .vp-lang", timeout=STATE_MS)
    pg.eval_on_selector("#ms-voices-wrap", "e => e.scrollIntoView({ block: 'start' })")
    pg.tap(ENGLISH + " .vp-lang")
    pg.wait_for_selector(HEART, timeout=STATE_MS)
    return pg


def test_natural_shows_the_setup_size_and_one_tap_brings_it_back(served, monkeypatch):
    from playwright.sync_api import sync_playwright

    from zimi import importer

    calls = []
    build = _fake_build(calls)
    release = threading.Event()

    def slow_build(*a, **k):
        release.wait(20)  # the page sees the setup while it runs
        return build(*a, **k)

    monkeypatch.setattr(importer, "build_venv", slow_build)
    setup_mb = "%d" % round(voices.setup_bytes(voices.KOKORO) / 1_000_000)

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            ctx = br.new_context(**phone_args(VIEW, device_scale_factor=2), service_workers="block")
            errors = []
            pg = _open_english(ctx, served)
            pg.on("pageerror", lambda e: errors.append(str(e)))
            # Not the whole model: the engines' size, since the model's files are here.
            size = pg.inner_text(HEART + " .vp-end")
            assert setup_mb in size and "MB" in size, size
            _shot(pg, "1-needs-setup")

            pg.tap(HEART + " .vp-pick")
            pg.wait_for_selector(HEART + " .vp-ring", timeout=STATE_MS)
            assert pg.inner_text(HEART + " .vp-pct"), "the setup shows on the page"
            _shot(pg, "2-setting-up")
            release.set()
            # Set up, it is there, and it is the pick: no size, the check.
            pg.wait_for_selector(HEART + ".vp-on .vp-check", timeout=STATE_MS)
            assert calls == [list(voices.ENGINE_REQUIREMENTS)]
            _shot(pg, "3-there-again")
            assert not errors, errors
        finally:
            release.set()
            br.close()


def test_a_failed_setup_shows_its_reason_and_the_size_again(served, monkeypatch):
    from playwright.sync_api import sync_playwright

    from zimi import importer

    monkeypatch.setattr(importer, "build_venv", _fake_build([], ok=False))
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            ctx = br.new_context(**phone_args(VIEW, device_scale_factor=2), service_workers="block")
            pg = _open_english(ctx, served)
            pg.tap(HEART + " .vp-pick")
            pg.wait_for_selector(".voice-problem", timeout=STATE_MS)
            assert "failed" in pg.inner_text(".voice-problem").lower()
            pg.wait_for_selector(HEART + " .vp-ring", state="detached", timeout=STATE_MS)
            assert "MB" in pg.inner_text(HEART + " .vp-end"), "a tap tries again"
            _shot(pg, "4-failed")
        finally:
            br.close()
