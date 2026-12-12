"""Nothing the 3D view's layer draws stands on anything else, in any state, on any screen.

Five browsers, one per screen (three phones upright, a phone on its side, a tablet; each with its hardware's unsafe
edges), walk every state the view can reach at the same time (tests/kit_almanac_hud_boxes_browser.py) and read every
box that is not the picture itself: buttons, cards, bars, strips, chips, words, sheets. One case per state and screen
then fails by name on two things sharing pixels, something crossing a sheet, two taps a finger cannot tell apart,
anything read or tapped in an unsafe edge, or the same words said twice.

A state that is known to collide today is listed in KNOWN with the reason; the list only ever gets shorter.
The readings and a picture of each state are written to test-results/hud-boxes/.

Run: pytest tests/test_almanac_hud_overlap_browser.py -v
"""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from tests.kit_almanac_hud_boxes_browser import SCREENS as ALL_SCREENS, STATES, VARIANT_STATES, collisions, walk_all  # noqa: E402
from tests.kit_almanac_places_browser import GL_ARGS, library  # noqa: E402,F401

# Local gate: the overlap walk moves through every state of the 3D view on each screen.
pytestmark = [pytest.mark.timeout(2400), pytest.mark.screen_walk, pytest.mark.local_gate]  # one long read: the first case pays for all of them

#: ZIMI_HUD_SCREENS=phone,tablet walks only those screens; unset (scripts/local_gate.py), all of them.
ONLY = [s for s in os.environ.get("ZIMI_HUD_SCREENS", "").split(",") if s]
assert set(ONLY) <= set(ALL_SCREENS), "ZIMI_HUD_SCREENS names a screen the kit does not have: %s" % ONLY
SCREENS = [s for s in ALL_SCREENS if not ONLY or s in ONLY]
#: The pictures are for a person reading test-results/; CI keeps none, so it takes none (each costs seconds there).
SHOTS = not os.environ.get("CI")

OUT = os.path.join(ROOT, "test-results", "hud-boxes" + os.environ.get("PYTEST_XDIST_WORKER", ""))
FAILING = ("over", "sheet", "tight", "edge", "twice")  # (a name in the picture under a control is listed, not failed: the picture moves)
# What is known to collide today: {(screen, state): why}. Each fix takes its line out.
KNOWN = {}


def _one(base, screen):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            return walk_all(br, base, screen, shots=os.path.join(OUT, "shots") if SHOTS else None)
        finally:
            br.close()


@pytest.fixture(scope="module")
def readings(library):  # noqa: F811
    os.makedirs(OUT, exist_ok=True)
    with ThreadPoolExecutor(len(SCREENS)) as ex:
        got = dict(zip(SCREENS, ex.map(lambda s: _one(library, s), SCREENS)))
    with open(os.path.join(OUT, "readings.json"), "w") as fh:
        json.dump(got, fh, indent=1)
    return got


def test_every_screen_emulates_its_unsafe_edges(readings):
    assert all(r["_safe"] for r in readings.values()), "this browser cannot set the safe-area insets: the edge rule checked nothing"


@pytest.mark.parametrize("screen", SCREENS)
def test_the_walk_runs_without_a_page_error(readings, screen):
    assert not readings[screen]["_errors"], readings[screen]["_errors"]


CASES = [
    pytest.param(screen, state, marks=pytest.mark.xfail(strict=True, reason=KNOWN[(screen, state)])) if (screen, state) in KNOWN else (screen, state)
    for screen in SCREENS
    for state in STATES + VARIANT_STATES
]


@pytest.mark.parametrize("screen,state", CASES)
def test_nothing_stands_on_anything_else(readings, screen, state):
    got = readings[screen]
    snap = got[state]
    assert "error" not in snap, "never reached: %s" % snap.get("error")
    assert snap["boxes"], "nothing was read"
    hits = [h for h in collisions(snap, got["_insets"], got["_safe"]) if h[0] in FAILING]
    assert not hits, hits
