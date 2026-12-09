"""Every round switch in the Almanac's 3D view says its name and new state for a moment, in one place: the line under the time.

Each switch is pressed the way a finger presses it (its own button), twice: the line under the time (#ae-said) says
"<name> on" or "<name> off" in the reader's words, in the same box in every view, and clear of the time, Back, the card
and the satellites' switch. Then it fades by itself.

Run: pytest tests/test_almanac_switch_said_browser.py -v
"""

import pytest

from tests.kit_almanac_bodyinfo_browser import GL_ARGS, PHONE, PLACE, ROOT, open_view, page, served  # noqa: F401

# The switch's word, when it shows: its text and box, and the box it must hold to (under the time, centred).
SAID = """() => { const el = document.getElementById('ae-said'), cs = el && getComputedStyle(el);
  if (!el || !el.classList.contains('ae-show') || cs.display === 'none' || cs.visibility === 'hidden') return null;
  const r = el.getBoundingClientRect(), v = _ae.el.getBoundingClientRect(), pin = parseFloat(getComputedStyle(_ae.el).getPropertyValue('--ae-pin-h')) || 0;
  return { text: el.textContent, top: r.top - v.top, mid: (r.left + r.right) / 2 - v.left, width: v.width, want: pin + AE_SAID_GAP_PX,
    box: [r.left, r.top, r.right, r.bottom] }; }"""
# What the line may not cover, where each shows.
CLEAR_OF = """() => ['ae-clock', 'ae-back', 'ae-card', 'ae-sats-btn'].map((id) => { const e = document.getElementById(id);
  if (!e || e.hidden || !e.getClientRects().length || getComputedStyle(e).visibility === 'hidden') return null;
  const r = e.getBoundingClientRect(); return { id: id, box: [r.left, r.top, r.right, r.bottom] }; }).filter(Boolean)"""


def _meet(a, b):
    return min(a[2], b[2]) - max(a[0], b[0]) > 1 and min(a[3], b[3]) - max(a[1], b[1]) > 1


def _press(pg, selector, key, before=None):
    """Press a switch and read what the line under the time says: the switch's words for its new state, which its button shows too."""
    words = pg.evaluate("(k) => ({ on: _aeT(k + '_on'), off: _aeT(k + '_off') })", key)
    assert words["on"] != key + "_on" and words["off"] != key + "_off", "%s has no words" % key
    pg.evaluate("(s) => document.querySelector(s).click()", selector)
    pg.wait_for_function(
        "([w, was]) => { const s = (" + SAID + ")(); return !!s && (s.text === w.on || s.text === w.off) && s.text !== was; }",
        arg=[words, before], timeout=5_000, polling=50,
    )
    said = pg.evaluate(SAID)
    on = said["text"] == words["on"]
    pg.wait_for_function("([s, on]) => { _ae.dirty = true; _aeKick(); return document.querySelector(s).getAttribute('aria-pressed') === String(on); }", arg=[selector, on], timeout=5_000, polling=50)
    assert abs(said["top"] - said["want"]) <= 1, (selector, said)   # under the time, in every view
    assert abs(said["mid"] - said["width"] / 2) <= 1, (selector, said)   # centred
    for other in pg.evaluate(CLEAR_OF):
        assert not _meet(said["box"], other["box"]), (selector, other["id"], said["box"], other["box"])
    return said


def _press_twice(pg, selector, key):
    a = _press(pg, selector, key)
    b = _press(pg, selector, key, a["text"])
    assert a["text"] != b["text"], (selector, a["text"])   # on, then off (or off, then on)
    return b


def _fades(pg):
    pg.wait_for_function("() => !document.getElementById('ae-said').classList.contains('ae-show')", timeout=5_000, polling=100)


def test_the_worlds_switches_say_their_state_under_the_time(page):
    page.evaluate("() => { _aeCardClear(); _aePreset('earth'); }")
    page.wait_for_function("() => !_ae.fly && _ae.target === 'earth'", timeout=60_000, polling=200)
    boxes, texts = [], []
    for btn, key in (("#ae-lm-btn", "alm_lm_layer"), ("#ae-orbits-btn", "alm_orbits"), ("#ae-sats-btn", "alm_sats_all")):
        page.wait_for_function("(s) => { const b = document.querySelector(s); return !!b && !b.hidden && b.getClientRects().length > 0; }", arg=btn, timeout=10_000, polling=100)
        said = _press_twice(page, btn, key)
        boxes.append(said["top"])
        texts.append(said["text"])
        assert page.evaluate("() => _aeCapNow()") not in texts   # the caption slot over the row does not say it too
    assert max(boxes) - min(boxes) <= 1, boxes
    # the words are the reader's: English here, and the pattern each switch follows
    assert page.evaluate("() => [_aeT('alm_orbits_on'), _aeT('alm_orbits_off'), _aeT('alm_lm_layer_on')]") == ["Orbits on", "Orbits off", "Landmarks on"]
    _fades(page)


@pytest.mark.local_gate  # a flight to the planets and to Side by side
def test_the_planets_and_side_by_side_switches_say_their_state_in_the_same_place(page):
    page.evaluate("() => { _aeTracksLoad(); _aePreset('planets'); }")
    page.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !_ae.fly && _ae.preset === 'planets'; }", timeout=60_000, polling=200)
    page.wait_for_function("() => { const b = document.getElementById('ae-small'); return !!b && !b.hidden; }", timeout=30_000, polling=100)
    tops = []
    for k in ("neo", "trojans", "kuiper", "comets"):
        tops.append(_press_twice(page, '[data-small="%s"]' % k, "alm_small_" + k)["top"])
    assert page.evaluate("() => _aeT('alm_small_comets_on')") == "Comets on"
    page.evaluate("() => _aeGoPick(AE_SPIN_KEY)")
    page.wait_for_function("() => !!_ae.spin && !_ae.fly", timeout=60_000, polling=200)
    page.wait_for_function("() => { const b = document.getElementById('ae-spin-same'); return !!b && b.getClientRects().length > 0; }", timeout=10_000, polling=100)
    tops.append(_press_twice(page, "#ae-spin-same", "alm_spin_same")["top"])
    tops.append(_press_twice(page, "#ae-spinrow [data-ae-faces]", "alm_spin_faces")["top"])
    assert max(tops) - min(tops) <= 1, tops
    _fades(page)
    page.evaluate("() => { _aePreset('earth'); _almClockSetRate(1); _aeNow(); }")
