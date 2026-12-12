"""The at-rest joystick rings at a landing site and while driving never cross the info chip or the search button.

Run: pytest tests/test_almanac_stick_layout_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tests.kit_almanac_sites_browser as base  # noqa: E402

base.GL_ARGS.append("--disable-accelerated-2d-canvas")
served = base.served
page = base.page

# the dotted outer ring is the rest ring's :before, inset past its box: its reach is the box grown by this much on a side
RINGS = """() => {
  const rest = document.querySelector('.as-rest');
  if (!rest) return null;
  const cs = getComputedStyle(rest, '::before'), r = rest.getBoundingClientRect();
  const grow = Math.max(0, -parseFloat(cs.top) || 0);
  const ring = { l: r.left - grow, r: r.right + grow, t: r.top - grow, b: r.bottom + grow };
  const box = id => { const e = document.getElementById(id); if (!e || e.hidden) return null; const q = e.getBoundingClientRect(); return q.width ? { l: q.left, r: q.right, t: q.top, b: q.bottom } : null; };
  return { ring, rest: rest.className, shown: getComputedStyle(rest).display !== 'none' && getComputedStyle(rest).visibility !== 'hidden',
    others: { info: box('ah-info'), find: box('ae-find'), read: box('ah-read') } };
}"""


def _cross(a, b, slack=1):
    return min(a["r"], b["r"]) - max(a["l"], b["l"]) > slack and min(a["b"], b["b"]) - max(a["t"], b["t"]) > slack


@pytest.mark.parametrize("size", [(390, 844), (844, 390), (1280, 800), (1920, 1080)])
@pytest.mark.parametrize("drive", [False, True])
def test_the_rest_rings_cross_nothing(page, size, drive):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    base._visit(page, "moon", "Apollo 15", drive=drive)
    page.wait_for_timeout(1200)
    got = page.evaluate(RINGS)
    if not got or not got["shown"]:
        return  # not shown at all: nothing to cross
    bad = [n for n, b in got["others"].items() if b and _cross(got["ring"], b)]
    assert not bad, (size, drive, got["ring"], got["others"], bad)
