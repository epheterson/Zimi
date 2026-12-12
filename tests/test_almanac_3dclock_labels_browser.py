"""The 3D view's time slider names its units as the page's own slider does, and on a wide screen the chip says the whole date.

Run: pytest tests/test_almanac_3dclock_labels_browser.py -v -p no:randomly
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.test_almanac_clock_browser import FRAME_BOUND_MS, GL_ARGS, POLL_MS, _page, browser, served  # noqa: E402,F401


def _open3d(pg):
    pg.wait_for_function("() => typeof openAlmanacEarth === 'function' && typeof _aeLoadThree === 'function'", timeout=120_000)
    pg.evaluate("() => openAlmanacEarth({ target: 'earth' })")
    pg.wait_for_function("() => typeof _aeReady === 'function' && _aeReady() && _aeIsOpen && !_ae.fly", timeout=120_000, polling=200)


def test_the_view_slider_has_the_pages_labels_and_the_pages_own_strip_keeps_its_ticks(browser, served):
    ctx, pg, errors = _page(browser, served)
    try:
        _open3d(pg)
        got = pg.evaluate(
            """() => {
              const names = (sel) => Array.from(document.querySelectorAll(sel + ' .alm-spd-mark')).map(b => b.textContent.trim());
              return { view: names('#ae-pin'), head: names('#almanac-head'), strip: document.querySelectorAll('#alm-pin .alm-spd-mark').length,
                ticks: document.querySelectorAll('#alm-pin .alm-spd-ticks i').length, viewTicks: document.querySelectorAll('#ae-pin .alm-spd-ticks i').length };
            }"""
        )
        assert got["view"] and got["view"] == got["head"], ("the same units, in the same words", got)
        assert got["viewTicks"] == 0 and got["strip"] == 0 and got["ticks"] > 0, got
        assert not errors, errors
    finally:
        ctx.close()


def test_a_wide_screen_chip_says_the_whole_date(browser, served):
    ctx, pg, errors = _page(browser, served, width=1280)
    try:
        _open3d(pg)
        pg.evaluate("() => { _almClockSetRate(0); _almClockGoTo(new Date('2031-03-05T12:00:00Z')); }")
        pg.wait_for_function("() => /Wednesday/.test(document.querySelector('#ae-clock .alm-ck-d').textContent)", timeout=FRAME_BOUND_MS, polling=POLL_MS)
        text = pg.evaluate("() => document.querySelector('#ae-clock .alm-ck-d').textContent")
        assert "March" in text and "2031" in text, text
        pg.evaluate("() => _almClockSetRate(86400 * 2)")
        pg.wait_for_function("() => document.querySelector('#ae-clock .alm-ck-r').textContent.trim() !== ''", timeout=FRAME_BOUND_MS, polling=POLL_MS)
        assert pg.evaluate("() => getComputedStyle(document.querySelector('#ae-clock .alm-ck-t')).display") != "none", "the time stays at any rate"
        assert not errors, errors
    finally:
        ctx.close()


def test_the_keys_line_stands_in_the_open_capsule_not_over_the_world(browser, served):
    """On a desktop the first opening of the time capsule says its keys once: in the capsule's own note line, under the clock, and the
    view's caption slot (which floats over the world) does not say them."""
    ctx, pg, errors = _page(browser, served, width=1456)
    try:
        _open3d(pg)
        pg.evaluate("() => { try { localStorage.removeItem(AE_TIME_KEYS_SEEN); } catch (e) {} _aePinSet(true); }")
        got = pg.evaluate(
            """() => { const note = document.querySelector('#ae-pin .alm-ck-note'), hint = document.getElementById('ae-hint'), pin = document.getElementById('ae-pin').getBoundingClientRect();
              const r = note.getBoundingClientRect();
              return { note: note.textContent, inPin: r.height > 0 && r.top >= pin.top && r.bottom <= pin.bottom + 1,
                       hint: hint && hint.classList.contains('ae-show') ? hint.textContent : '' }; }"""
        )
        assert got["note"] == pg.evaluate("() => _aeT('alm_time_keys')") and got["inPin"], got
        assert "[" not in got["hint"], got   # (another line may stand there, an offer; never the keys)
        assert not errors, errors
    finally:
        ctx.close()
