"""A movement key tapped twice and held on the second goes to the mover's top speed for as long as it is held (the rover, the walk, the UFO).

Run: pytest tests/test_almanac_max_key_browser.py -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tests.kit_almanac_sites_browser as base  # noqa: E402
import pytest

# Local gate: movement keys held at top speed.
pytestmark = pytest.mark.local_gate

base.GL_ARGS.append("--disable-accelerated-2d-canvas")
served = base.served
page = base.page

# one key event as the browser sends it, to the document the way a keyboard does
SEND = """([type, key, repeat]) => document.dispatchEvent(new KeyboardEvent(type, { key: key, bubbles: true, cancelable: true, repeat: !!repeat }))"""


def _key(pg, type_, key, repeat=False):
    pg.evaluate(SEND, [type_, key, repeat])


def test_double_tap_and_hold_w_drives_at_the_push_further_pace_and_lets_go(page):
    base._visit(page, "moon", "Apollo 15", drive=True)
    fast = "() => _ae.site.input.fast"
    _key(page, "keydown", "w")
    assert not page.evaluate(fast), "one press is the ordinary pace"
    _key(page, "keyup", "w")
    _key(page, "keydown", "w")
    assert page.evaluate(fast), "pressed again at once: the top pace"
    _key(page, "keydown", "w", True)
    assert page.evaluate(fast), "held (auto-repeat) it stays"
    _key(page, "keyup", "w")
    assert not page.evaluate(fast), "let go: the ordinary pace is back"
    page.wait_for_timeout(600)
    _key(page, "keydown", "w")
    assert not page.evaluate(fast), "a single press after a let-go that is long past is ordinary"
    _key(page, "keyup", "w")


def test_a_slow_second_press_is_not_a_double_tap(page):
    base._visit(page, "moon", "Apollo 15", drive=True)
    _key(page, "keydown", "d")
    _key(page, "keyup", "d")
    page.wait_for_timeout(600)
    _key(page, "keydown", "d")
    assert not page.evaluate("() => _ae.site.input.fast")
    _key(page, "keyup", "d")


def test_the_walk_runs_while_a_movement_key_is_double_tapped_and_held(page):
    base._visit(page, "moon", "Apollo 15", drive=True)
    page.evaluate("() => _aeMaxClear()")
    assert not page.evaluate("() => _aeMaxOn()")
    _key(page, "keydown", "a")
    _key(page, "keyup", "a")
    _key(page, "keydown", "a")
    assert page.evaluate("() => _aeMaxOn()")
    _key(page, "keyup", "a")
    assert not page.evaluate("() => _aeMaxOn()")
