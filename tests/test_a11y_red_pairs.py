"""Red (the night theme) keeps what a game tells apart by colour. Red is red on black, so hue is gone; two sides, a right and a wrong
answer, a good and a bad mark must differ in Red by lightness: WCAG ratio >= 1.5.

Static: reads the custom properties each pair names, as the stylesheet and the shared games.css / play.css set them for Red. A new
game's pair is added to TOLD_APART; a palette of many (courtier's eight players, the tetromino colours, minesweeper's digits) is in
NOT_BY_COLOUR with the mark that tells them apart.

Run: pytest tests/test_a11y_red_pairs.py -v
Against other sources: ZIMI_A11Y_SRC=<checkout holding zimi/> pytest tests/test_a11y_red_pairs.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import a11ycss as A  # noqa: E402
import a11ykit as K  # noqa: E402

MIN_RATIO = 1.5

# stylesheet: pairs of its own (or the shared) custom properties that a player tells apart by colour.
TOLD_APART = {
    "hex.css": [("--hx-red", "--hx-blue")],
    "dotsandboxes.css": [("--db-a", "--db-b")],
    "janggi.css": [("--jg-cho", "--jg-han")],
    "goproblems.css": [("--gp-good", "--gp-mark")],
    "play.css": [("--ok", "--bad")],
    "fiveletters.css": [("--fl-correct", "--fl-present"), ("--fl-correct", "--fl-absent"), ("--fl-present", "--fl-absent")],
    "board.css": [("--disc-b", "--disc-w"), ("--sq-dark", "--sq-light")],
    "fourinarow.css": [("--fr-amber", "--fr-crimson")],
    "xiangqi.css": [("--xq-red", "--xq-black")],
    "games.css": [("--suit-red", "--suit-black")],
}

# Many-way palettes: the entry names the mark that carries the difference, so lightness is not asked of them.
NOT_BY_COLOUR = {
    "courtier.css": "eight players, each with a number on the piece",
    "minesweeper.css": "the digit is the value",
    "2048.css": "the number is on the tile",
    "app.css --success, --error": "text on black cannot be both 4.5:1 and 1.5:1 apart in one hue; the words and icons say which",
    "play.css --g-*, --p-*": "the gems and tetrominoes differ by shape and position; their palette is checked by tests/test_games_palettes.py",
}


def _red(fn):
    return A.tokens([os.path.join(A.STATIC, "tokens.css")] + [os.path.join(A.GAMES, f) for f in ("games.css", "play.css", fn)])["red"]


def _ratio(fn, a, b):
    t = _red(fn)
    ca, cb = A.colour(t, a), A.colour(t, b)
    assert ca and cb, "%s: %s or %s is not set in Red" % (fn, a, b)
    return K.contrast(ca, cb), A.hexof(ca), A.hexof(cb)


def test_red_keeps_every_pair_a_game_tells_apart():
    bad = []
    for fn, pairs in sorted(TOLD_APART.items()):
        for a, b in pairs:
            r, ha, hb = _ratio(fn, a, b)
            if r < MIN_RATIO:
                bad.append("%s %s %s / %s %s = %.2f" % (fn, a, ha, b, hb, r))
    assert not bad, "\nRed pairs under %.1f:\n%s" % (MIN_RATIO, "\n".join(bad))


def test_every_game_stylesheet_named_here_exists():
    for fn in list(TOLD_APART) + [k for k in NOT_BY_COLOUR if k.endswith(".css")]:
        assert os.path.exists(os.path.join(A.GAMES, fn)), fn
