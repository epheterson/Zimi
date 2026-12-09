"""Settings > Voices at 390 px: a row per language that opens into its voices.

English opens, its accent segment switches the list, a voice that is not here shows its size, a tap on it
downloads (a ring fills; the voice saying it now keeps on until the new one is ready, and then it is the pick),
every button of the pane is a 44 px target, nothing scrolls sideways, and a second window repaints without a reload.

Run: pytest tests/test_voices_pane_browser.py -v
"""

import io
import os
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(__file__))

from tests.kit_voices import data, fake_piper, install  # noqa: E402,F401  (fixtures and helpers)
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
from tests.phonekit import phone_args  # noqa: E402
from zimi import voices  # noqa: E402

STATE_MS = 30_000
TARGET_PX = 44
ALBA = "en_GB-alba-medium"
NORTHERN = "en_GB-northern_english_male-medium"
ENGLISH = ".vp-item[data-lang='en']"
OPEN_ENGLISH = ENGLISH + ".vp-open"
VOICE = OPEN_ENGLISH + " .vp-voice[data-voice='%s']"
ALBA_ROW = VOICE % ("piper:" + ALBA)
NORTHERN_ROW = VOICE % ("piper:" + NORTHERN)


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
def served(data, monkeypatch):
    """A server with the fake Piper, Alba here, and a small Northern English voice to download."""
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    from zimi.http import ZimHandler

    monkeypatch.setenv(voices.PIPER_CMD_ENV, fake_piper(data))
    monkeypatch.setattr(voices, "kokoro_command", lambda: None)
    monkeypatch.setattr(voices, "_say_voices", lambda: {})
    monkeypatch.setattr(voices, "_espeak_voices", lambda: {})
    gb = voices.VOICES["en-GB"]
    small = voices._piper(NORTHERN, 10, 4, "CC BY-SA 4.0", "Google", name="Northern", accent="voices_accent_northern")
    monkeypatch.setitem(voices.VOICES, "en-GB", (gb[0], small) + gb[2:])
    install("en-GB")
    _Slow.gate = threading.Event()
    bodies = {".onnx": b"0123456789", ".onnx.json": b"{}{}"}
    opened = []

    def fake_open(req, timeout, context=None):
        opened.append(req.full_url)
        return _Slow(bodies[".onnx.json" if req.full_url.endswith(".json") else ".onnx"])

    monkeypatch.setattr(voices.urllib.request, "urlopen", fake_open)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1], opened
    _Slow.gate.set()
    httpd.shutdown()


def _shot(pg, name):
    folder = os.environ.get("ZIMI_SHOTS")
    if folder:
        os.makedirs(folder, exist_ok=True)
        pg.screenshot(path=os.path.join(folder, name + ".png"))


def _open_pane(ctx, base):
    pg = ctx.new_page()
    pg.goto(base + "/?manage=languages")
    pg.wait_for_function("() => window._voicesHere", timeout=20000)
    pg.wait_for_selector(ENGLISH, timeout=STATE_MS)
    pg.eval_on_selector("#ms-voices-wrap", "e => e.scrollIntoView({ block: 'start' })")
    return pg


def test_the_pane_opens_english_switches_accent_downloads_and_repaints_another_window(served):
    from playwright.sync_api import sync_playwright

    base, opened = served
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            ctx = br.new_context(**phone_args(VIEW), service_workers="block")
            errors = []
            pg = _open_pane(ctx, base)
            pg.on("pageerror", lambda e: errors.append(str(e)))
            # The engines' rows and the dot grid are gone; a row per language is there.
            assert not pg.query_selector(".voice-engine, .vg-dot, .voice-split")
            _shot(pg, "voices-pane-closed")
            assert not pg.query_selector(OPEN_ENGLISH), "closed until opened"

            pg.tap(ENGLISH + " .vp-lang")
            pg.wait_for_selector(OPEN_ENGLISH)
            # English has two accents: a segment, US (home) first.
            accents = pg.eval_on_selector_all(
                OPEN_ENGLISH + " .vp-accent .app-theme-btn", "bs => bs.map(b => [b.textContent, b.getAttribute('aria-checked')])"
            )
            assert accents == [["GB", "false"], ["US", "true"]] or accents == [["US", "true"], ["GB", "false"]], accents
            assert not pg.query_selector(ALBA_ROW), "US lists only US voices"

            pg.tap(OPEN_ENGLISH + " .vp-accent .app-theme-btn:has-text('GB')")
            pg.wait_for_selector(ALBA_ROW)
            # Clear is a header, and Alba (here, saying it) carries the check; Northern is not here and shows its size.
            heads = pg.eval_on_selector_all(OPEN_ENGLISH + " .vp-head-name", "hs => hs.map(h => h.textContent.trim().split(' ')[0])")
            assert heads[0] == "Clear", heads
            assert pg.query_selector(ALBA_ROW + ".vp-on .vp-check")
            assert "MB" in pg.inner_text(NORTHERN_ROW + " .vp-end")
            # Hearing a voice asks for its clip, which ships with Zimi.
            with pg.expect_request(lambda r: "/dictionary/voices/sample/" in r.url):
                pg.tap(ALBA_ROW + " .vp-hear")
            pg.tap(ALBA_ROW + " .vp-hear")  # stop it
            _shot(pg, "voices-pane-english-gb")

            # Every button of the pane is a target of 44 px (a compact one through its kit hit area), and nothing scrolls sideways.
            small = pg.evaluate(
                "() => { const h = b => Math.max(b.getBoundingClientRect().height,"
                " b.classList.contains('zk-hit') ? parseFloat(getComputedStyle(b, '::after').height) || 0 : 0);"
                " return [...document.querySelectorAll('#ms-voices-wrap .vp button')].filter(b => h(b) < %d)"
                ".map(b => b.className + ':' + Math.round(h(b))); }" % TARGET_PX
            )
            assert not small, small
            assert pg.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")

            # A second window, open on the same pane, hears the pick without a reload.
            other = _open_pane(ctx, base)
            other.tap(ENGLISH + " .vp-lang")
            other.tap(OPEN_ENGLISH + " .vp-accent .app-theme-btn:has-text('GB')")
            other.wait_for_selector(ALBA_ROW + ".vp-on")

            # Tapping a voice that is not here downloads it: a ring in its row, Alba keeps the check.
            pg.tap(NORTHERN_ROW + " .vp-pick")
            pg.wait_for_selector(NORTHERN_ROW + " .vp-ring", timeout=STATE_MS)
            pg.wait_for_function(
                "s => { const d = document.querySelector(s); return d && /^\\d+$/.test(d.dataset.pct) && +d.dataset.pct > 0 && +d.dataset.pct < 100; }",
                arg=NORTHERN_ROW + " .vp-ring",
                timeout=STATE_MS,
            )
            assert pg.query_selector(ALBA_ROW + ".vp-on"), "the voice saying it keeps on while the new one comes"
            _shot(pg, "voices-pane-downloading")
            _Slow.gate.set()

            # Ready: it becomes the pick, here and in the other window, and Say's audio address changed with it.
            pg.wait_for_timeout(4000)
            pg.wait_for_selector(NORTHERN_ROW + ".vp-on .vp-check", timeout=STATE_MS)
            other.wait_for_selector(NORTHERN_ROW + ".vp-on .vp-check", timeout=STATE_MS)
            assert NORTHERN in voices.installed()
            assert len([u for u in opened if "piper-voices" in u]) == 2, opened
            assert not errors, errors

            # And it stays: a reload still says it with Northern.
            pg.reload()
            pg.wait_for_function("() => window._voicesHere", timeout=20000)
            saying = pg.evaluate(
                "() => _voicesHere.tags.filter(r => r.tag === 'en-GB')[0].saying"
            )
            assert saying == "piper:" + NORTHERN, saying
        finally:
            _Slow.gate.set()
            br.close()


def test_a_natural_row_is_heard_through_the_server_once_natural_is_here_and_has_no_slot_before(served, monkeypatch):
    """Natural's speakers ship no clip: with Natural installed the hear button
    asks the server for the sample in that speaker, without it the row has no
    hear slot at all (no gap)."""
    from playwright.sync_api import sync_playwright

    base, _opened = served
    speaker = "kokoro:bm_george"
    row = OPEN_ENGLISH + " .vp-voice[data-voice='%s']" % speaker
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            ctx = br.new_context(**phone_args(VIEW), service_workers="block")

            def open_gb():
                pg = _open_pane(ctx, base)
                pg.tap(ENGLISH + " .vp-lang")
                pg.tap(OPEN_ENGLISH + " .vp-accent .app-theme-btn:has-text('GB')")
                pg.wait_for_selector(ALBA_ROW)
                return pg

            pg = open_gb()
            pg.wait_for_selector(row)
            assert not pg.query_selector(row + " .vp-hear, " + row + " .vp-hear-gap"), "not here: no slot"
            pg.close()

            monkeypatch.setattr(voices, "kokoro_command", lambda: ["kokoro-runner"])
            install("kokoro")
            pg = open_gb()
            pg.wait_for_selector(row + " .vp-hear")
            with pg.expect_request(lambda r: "/dictionary/speak" in r.url and "sample=1" in r.url) as asked:
                pg.tap(row + " .vp-hear")
            url = asked.value.url
            assert "engine=kokoro" in url and "voice=" + speaker.replace(":", "%3A") in url, url
        finally:
            br.close()


def test_the_language_row_and_accent_segment_match_their_settings_siblings_and_the_spinner_sits_in_the_button(served):
    """The pane's type is the rest of Settings' type, and a working hear button is its own spinner."""
    from playwright.sync_api import sync_playwright

    base, _opened = served
    size = "s => { const e = document.querySelector(s); const c = e && getComputedStyle(e); return c && [c.fontSize, c.fontWeight]; }"
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            ctx = br.new_context(**phone_args(VIEW), service_workers="block")
            pg = _open_pane(ctx, base)
            pg.tap(ENGLISH + " .vp-lang")
            pg.wait_for_selector(OPEN_ENGLISH)
            pg.tap(OPEN_ENGLISH + " .vp-accent .app-theme-btn:has-text('GB')")
            pg.wait_for_selector(ALBA_ROW)
            row_title = pg.evaluate(size, ".set-row .share-row-title")
            assert row_title, "a sibling Settings row title is on the page"
            assert pg.evaluate(size, ENGLISH + " .vp-lang .vp-name") == row_title
            seg = pg.evaluate(size, ".voice-foot-seg .app-theme-btn")
            assert seg and pg.evaluate(size, OPEN_ENGLISH + " .vp-accent .app-theme-btn")[0] == seg[0]
            # The engine header is small caps text, no bigger than the caption size the pane's notes use.
            assert float(pg.evaluate(size, OPEN_ENGLISH + " .vp-head")[0][:-2]) <= float(row_title[0][:-2])

            pg.evaluate("sel => _voiceHearState(document.querySelector(sel), 'working')", ALBA_ROW + " .vp-hear")
            box = pg.evaluate(
                "sel => { const b = document.querySelector(sel), s = b.querySelector('.vp-spin'); if (!s) return null;"
                " const r = b.getBoundingClientRect(), q = s.getBoundingClientRect();"
                " return [r.width, r.height, q.left + q.width / 2 - (r.left + r.width / 2), q.top + q.height / 2 - (r.top + r.height / 2)]; }",
                ALBA_ROW + " .vp-hear",
            )
            assert box, "the spinner is a child of the button"
            assert box[0] == box[1] == TARGET_PX, box
            assert abs(box[2]) <= 1 and abs(box[3]) <= 1, "centred in the button: %s" % box
            pg.evaluate("sel => _voiceHearState(document.querySelector(sel), '')", ALBA_ROW + " .vp-hear")
            assert not pg.query_selector(ALBA_ROW + " .vp-spin")
        finally:
            br.close()
