"""Going down to a ground leaves no warning from three.js.

Two were on every descent. The ground keeps one copy of each of its materials so their programs outlive the ground; the
copy was made with three's clone(), which copies the uniforms too, textures and all, and warns for each render target
among them ("Textures of render targets cannot be cloned"). And a `side` read from a name the shipped build does not
export ("parameter 'side' has value of undefined": tests/test_almanac_three_names.cjs holds every name).

Run: pytest tests/test_almanac_three_warnings_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Ground scenes drawn in software GL: with the other Stand tests, in the local run of every bake.
pytestmark = pytest.mark.local_gate

from stand_support import SPOTS, _leave, _stand_anywhere, page, served  # noqa: E402,F401  (page and served are fixtures)


# The Earth's ground has the most kinds of material (water, grass, trees, air); the spot is open country in France.
PLACES = {"moon": SPOTS["moon"], "earth": (45.0, 5.0)}
# Programs a second descent to the same place compiles anew. The copies keep the rest; two of the Earth's are not among the
# kept (as before the copies lost their values), and no more may join them.
COMPILED_AGAIN = {"moon": 0, "earth": 2}


@pytest.mark.parametrize("body", sorted(PLACES))
def test_a_descent_warns_of_nothing(page, body):
    said = []
    page.on("console", lambda m: said.append(m.text[:200]) if m.type == "warning" and "THREE" in m.text else None)
    _stand_anywhere(page, body, *PLACES[body])
    page.wait_for_timeout(1500)   # the meshes that follow the ground (grass, trees) are warmed in after it
    kept = page.evaluate("() => { var K = _ae.gl.standKeep; return K ? K.plain.children.length + K.like.children.length : 0; }")
    hollow = page.evaluate(
        "() => { var K = _ae.gl.standKeep, n = 0; [K.plain, K.like].forEach(function (s) { s.children.forEach(function (m) { n += Object.keys(m.material.uniforms).length; }); }); return n; }"
    )
    programs = "() => _ae.gl.renderer.info.programs.map(function (p) { return p.id; })"
    first = page.evaluate(programs)
    _leave(page)
    _stand_anywhere(page, body, *PLACES[body])
    page.wait_for_timeout(1500)
    again = page.evaluate(programs)
    _leave(page)
    fresh = len(set(again) - set(first))
    assert fresh <= COMPILED_AGAIN[body], "the same ground again finds the programs the first compiled: %s new" % fresh
    assert kept > 0, "the ground's programs are kept by a copy of each material"
    assert not said, said
    assert hollow == 0, "and a copy carries no values of its own"
    assert not page.errors, page.errors
