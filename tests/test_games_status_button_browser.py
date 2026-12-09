"""A card table's status button answers a tap before it is ready: the instruction beside it shakes and is said again.

Hearts' Pass before three cards are chosen, and Cribbage's crib button before two: the button used to be disabled, so the
tap went nowhere and the table looked frozen. Now it stays greyed (aria-disabled) and a tap shakes the instruction.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_status_button_browser.py -v
"""

import functools
import http.server
import os
import threading

import pytest

from tests.phonekit import PHONE_VIEW as PHONE  # noqa: E402

GAMES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games")

# Watches the status pill for the shake (or the reduced-motion outline) and records what the table's live region said.
WATCH = """() => {
  const line = document.querySelector('.ct-status-text'), live = document.querySelector('.zc-live');
  window.__seen = { cls: [], said: [] };
  new MutationObserver(() => { if (/gs-(shake|flash)/.test(line.className)) window.__seen.cls.push(line.className); })
    .observe(line, { attributes: true, attributeFilter: ['class'] });
  new MutationObserver(() => window.__seen.said.push(live.textContent)).observe(live, { childList: true, characterData: true, subtree: true });
  return line.textContent;
}"""


@pytest.fixture(scope="module")
def site():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=GAMES)
    handler.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/" % srv.server_address[1]
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            pytest.skip("Chromium is not installed: %s" % e)
        yield b
        b.close()


@pytest.fixture
def phone(browser):
    ctx = browser.new_context(viewport=PHONE, device_scale_factor=2, is_mobile=True, has_touch=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.errors = errors
    yield page
    ctx.close()


@pytest.mark.browser
@pytest.mark.parametrize(
    "game,ready",
    [
        ("hearts", "window.ZimiHearts && ZimiHearts.session && ZimiHearts.session.state.phase === 'pass'"),
        ("cribbage", "window.ZimiCribbage && ZimiCribbage.session && ZimiCribbage.session.state.phase === 'discard'"),
    ],
)
def test_unready_status_button_answers(phone, site, game, ready):
    phone.goto(site + game + ".html")
    phone.wait_for_function(ready, timeout=8000)
    btn = phone.locator(".ct-status .ar-btn")
    btn.wait_for(state="visible", timeout=8000)
    phone.wait_for_timeout(2500)  # the deal's cards fly in
    assert btn.get_attribute("aria-disabled") == "true", "the button is greyed until the cards are chosen"
    # (Playwright counts aria-disabled as disabled: read the property, and tap past its actionability wait.)
    assert not btn.evaluate("b => b.disabled"), "a disabled button swallows the tap"
    instruction = phone.evaluate(WATCH)
    btn.tap(force=True)
    phone.wait_for_function("() => window.__seen.cls.length > 0", timeout=2000)
    seen = phone.evaluate("() => window.__seen")
    assert instruction in seen["said"], seen
    assert phone.evaluate(ready), "the refused tap left the game where it was"
    assert not phone.errors, phone.errors
