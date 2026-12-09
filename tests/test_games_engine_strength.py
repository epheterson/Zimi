"""The computer levels of Chess, Shogi, Xiangqi and Go really differ: each level beats the one below it over a short match.

The matches are scripts/games_engine_strength.js (colours alternate, a seeded generator for the weak levels' noise, a fixed
referee for games that reach the ply cap). Slow, so the quick tier leaves it out: pytest -m "not slow".
"""

import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "games_engine_strength.js")
NEEDED_SHARE = 0.6   # of the points, for the stronger level; measured runs sit at or near 1.0

THINK_MS = 300       # per move; the script's own default (120) is for a quiet machine

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(not shutil.which("node"), reason="node is not installed"),
]


@pytest.mark.parametrize("game", ["chess", "shogi", "xiangqi", "go"])
def test_each_level_beats_the_one_below(game):
    # Moves are time-limited, so a loaded runner cuts the search shallow; a generous budget keeps the match about strength.
    env = dict(os.environ, MS=os.environ.get("MS", str(THINK_MS)))
    done = subprocess.run(["node", SCRIPT, game], capture_output=True, text=True, timeout=900, env=env)
    out = json.loads(done.stdout)
    assert out["rows"], done.stderr
    for row in out["rows"]:
        assert row["strongShare"] >= NEEDED_SHARE, row
