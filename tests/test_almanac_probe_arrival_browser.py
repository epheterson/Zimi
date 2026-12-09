"""Arriving at a far craft is steady: its name keeps its side and its ring and dot fade rather than pop ("On Kepler there's some odd flashes getting there and the label flaps left and right of the dot").

On arrival the camera is centred on the craft, so its dot sits on the screen's middle and "hang toward the middle" picked a
side by which pixel it was on. The ring of the flight also popped on and off as the camera swung past the screen's edge, and
the dot and name popped in the frame the ring let go.

In headless Chromium at a phone's size.

Run: pytest tests/test_almanac_probe_arrival_browser.py -v
"""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_almanac_iss_browser import _browser, _open, served  # noqa: E402,F401

# Local gate: the arrival of a flight at a far craft.
pytestmark = pytest.mark.local_gate

POP = 0.5   # the most a ring's opacity may change from one fast frame to the next (more is a pop)
FADE_STEP = 0.15   # beside its ease, the ring's arrival fade (by the flight's own progress) moves a little in a slow frame
# Frames are recorded through the flight and on past its end until the dot and name have taken over from the ring (its
# handoff, and a few frames more): a slow machine's flight outlasts any fixed count of frames.
FRAMES ="""(k) => new Promise(res => { var out = [], n = 0, endAt = 0, after = 0;
  function f() { var el = document.getElementById('ae-bm-' + k), now = performance.now();
    out.push({ t: now, fly: !!_ae.fly, shown: !!el && !el.hidden, op: el ? parseFloat(el.style.opacity || '0') : 0,
      ringed: !!el && el.classList.contains('ae-bm-ringed'), left: !!el && el.classList.contains('ae-bm-l') });
    if (_ae.fly) { endAt = 0; after = 0; } else { if (!endAt) endAt = now; after++; }
    var settled = endAt && after >= 10 && now - endAt > AE_RING_HANDOFF_MS;
    if (++n < 1500 && (n < 120 || !settled)) requestAnimationFrame(f); else res(out); }
  requestAnimationFrame(f); })"""


def test_the_name_keeps_its_side_while_the_mark_sits_on_the_middle(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = _browser(pw)
        try:
            ctx, pg, errors = _open(br, served, "earth")
            pg.wait_for_function("() => !!_ae.scene", timeout=120_000, polling=300)
            seq = pg.evaluate(
                """() => { var el = document.createElement('div'), h = _ae.w / 2, out = [];
                  [h + 3, h - 3, h + 2, h - 30, h - 3, h + 3, h - 50, h - 3, h + 3, h + 50].forEach(x => out.push(_aeNameOutLeft(el, x)));
                  return out; }"""
            )
            # starts right of the middle, holds through the wobble, flips only once well left, and the same back
            assert seq == [True, True, True, True, True, True, False, False, False, True], seq
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


# A far craft. Every craft the view still shows has a model of its own (one with none is left out once the Sent list is read,
# which is what made a dot-only craft come and go with that list's timing), so the flight ends on the model or, while it is
# small on the screen, on the dot and name.
@pytest.mark.parametrize("target", ["kepler"])
def test_a_flight_to_a_far_craft_does_not_flash_or_flap(served, target):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = _browser(pw)
        try:
            ctx, pg, errors = _open(br, served, "earth")
            pg.wait_for_function("() => !!_ae.scene", timeout=120_000, polling=300)
            pg.wait_for_function(
                "() => { _aeTracksLoad(); return !!_aeTracks && !!_aeProbePos.%s; }" % target,
                timeout=60_000,
                polling=200,
            )
            pg.evaluate("() => _aePreset('%s')" % target)
            rows = pg.evaluate(FRAMES, target)
            # the name's side changes at most once after the flight (it used to toggle every few frames on the middle)
            tail = [r["left"] for r in rows if r["shown"] and not r["ringed"]]
            flips = sum(1 for a, b in zip(tail, tail[1:]) if a != b)
            assert flips <= 1, (target, flips)
            # a ring never pops: between two frames it changes no more than its ease could in the time between them. The ease runs
            # on the clock, so a frame a software renderer takes 125 ms over is a step of 0.75 of it, where a phone's 16 ms frame is 0.16.
            ease_ms = pg.evaluate("AE_RING_EASE_MS")
            for a, b in zip(rows, rows[1:]):
                most = max(POP, 1 - math.exp(-(b["t"] - a["t"]) / ease_ms) + FADE_STEP)
                if a["shown"] and not b["shown"] and a["ringed"]:
                    assert a["op"] < most, (target, a, b)
                if a["shown"] and b["shown"] and a["ringed"] and b["ringed"]:
                    assert abs(a["op"] - b["op"]) < most, (target, a, b)
            # the name and dot take over from the ring without a jump; a craft big enough on the screen is its model instead
            first = [r for r in rows if r["shown"] and not r["ringed"] and not r["fly"]]
            if first:
                assert first[0]["op"] < 0.6, (target, first[:2])
            else:
                pg.wait_for_function(
                    "(k) => { _ae.dirty = true; _aeKick(); var I = _ae.gl.crafts && _ae.gl.crafts[k]; return !_ae.fly && _ae.target === k && !!I && I.root.visible; }",
                    arg=target,
                    timeout=60_000,
                    polling=200,
                )
            assert not errors, errors
            ctx.close()
        finally:
            br.close()
