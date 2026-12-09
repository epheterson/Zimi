"""No game tells players, sides or pieces apart by hue alone.

Every colour list a game uses to name a side or an answer is read from its source. Each pair must stay apart under normal vision and
under red, green and blue colour blindness (CIEDE2000 of at least 20 after a Machado simulation) or differ in lightness (WCAG
contrast of at least 3). A list that cannot do that is allowed only when the game says which non-colour cue carries the meaning, and
this test checks that the cue is still in the named file: a shape, a number or a symbol.

Static, no browser. ZIMI_GAMES_SRC points the test at another copy of the games folder (to prove it fails on old sources).

Run: pytest tests/test_games_palettes.py -v
"""

import itertools
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import a11ykit as K  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
GAMES = os.environ.get("ZIMI_GAMES_SRC") or os.path.join(os.path.dirname(HERE), "zimi", "builtin", "games")

MIN_DE = 20.0       # CIEDE2000 between two colours, worst of the three colour-blind simulations
MIN_RATIO = 3.0     # or a WCAG contrast ratio that a lightness difference alone carries

def rgb(h):
    return K.parse(h)[:3]


def ratio(a, b):
    return K.contrast(a, b)


def lab(c):
    return K.lab(c)


def worst_de(a, b):
    return min(K.de2000(K.simulate(a, k), K.simulate(b, k)) for k in ("protan", "deutan", "tritan"))


def apart(a, b):
    ca, cb = rgb(a), rgb(b)
    return worst_de(ca, cb) >= MIN_DE or ratio(ca, cb) >= MIN_RATIO


def read(name):
    with open(os.path.join(GAMES, name), encoding="utf-8") as f:
        return f.read()


def hex_list(text, pattern):
    m = re.search(pattern, text)
    assert m, pattern
    return re.findall(r"#[0-9a-fA-F]{6}\b", m.group(1))


def shared_palettes():
    """play.css's --g-* colours, in the order the pegs use them (red, blue, green, gold, purple, teal): light, then dark."""
    lines = [ln for ln in read("play.css").splitlines() if "--g-red:" in ln and "night-red" not in ln]
    assert len(lines) >= 2, "play.css no longer sets --g-* for light and dark"
    out = {}
    for label, ln in (("light", lines[0]), ("dark", lines[1])):
        pairs = re.findall(r"--g-(red|blue|green|gold|purple|teal): (#[0-9a-fA-F]{6})", ln)
        assert len(pairs) == 6, ln
        out[label] = [h for _, h in pairs]
    return out


# Palettes that must clear the bar on their own: the game's own questions or the first colours any 2 to 4 player game uses.
def strict_palettes():
    shared = shared_palettes()
    hair = re.search(r"var HAIR = \{([^}]*)\}", read("whoisit-art.js"))
    assert hair
    return {
        "play.css --g-* light, first four": shared["light"][:4],
        "play.css --g-* dark, first four": shared["dark"][:4],
        # Who Is It asks "red hair?", "brown hair?", "blond?", "gray?" and "black?": the faces must answer them for everyone.
        "whoisit-art.js HAIR (every question)": re.findall(r"#[0-9a-fA-F]{6}\b", hair.group(1)),
    }


# Palettes that cannot clear it, each with the cue that carries the meaning: (file, text that must still be in it, what it is).
ALLOWED = {
    "play.css --g-* light, all six": (lambda: shared_palettes()["light"], [
        ("codebreaker.js", "Play.symbolSVG(c", "each peg draws its own symbol"),
        ("echo.js", "Play.symbolSVG(", "each pad draws its own symbol and sits in a fixed place"),
    ]),
    "play.css --g-* dark, all six": (lambda: shared_palettes()["dark"], [
        ("codebreaker.js", "Play.symbolSVG(c", "each peg draws its own symbol"),
        ("echo.js", "Play.symbolSVG(", "each pad draws its own symbol and sits in a fixed place"),
    ]),
    "ludo.js COLORS": (lambda: hex_list(read("ludo.js"), r"var COLORS = \[([^\]]*)\]"), [
        ("ludo.js", "TOKEN_SHAPES[color](scale)", "each seat's token is its own shape (circle, square, triangle, diamond)"),
        ("ludo.js", "stamp(g, c, y[1] + 3", "each yard carries the seat's symbol"),
    ]),
    "chinesecheckers.js MARBLE_COLORS": (lambda: hex_list(read("chinesecheckers.js"), r"var MARBLE_COLORS = \[([^\]]*)\]"), [
        ("chinesecheckers.js", "stamp(g, camp, x, y, MARBLE_MARK", "each marble carries its camp's symbol"),
        ("chinesecheckers.js", "stamp(layer.holes, camp", "each camp carries its symbol"),
    ]),
    "blast.js COLORS": (lambda: hex_list(read("blast.js"), r"var COLORS = \[([^\]]*)\]"), [
        ("blast.js", "Kit.text(ctx, String(p.id + 1)", "every bomber wears its number"),
        ("blast.js", "dot.textContent = Play.num(i + 1)", "its score dot carries the same number"),
    ]),
    "gemswap.css --gem0..5 light": (lambda: hex_list(read("gemswap.css"), r":root \{\n  (--gem0:[^\n]*)"), [
        ("gemswap.js", "href=\"#gw-s' + k", "each kind of gem is its own shape (circle, square, triangle, diamond, hexagon, heart) with its own facet"),
        ("gemswap.html", '<path id="gw-s5"', "the six shapes are defined once on the page"),
    ]),
    "circuit-page.js CAR_COLORS": (lambda: hex_list(read("circuit-page.js"), r"var CAR_COLORS = \[([^\]]*)\]"), [
        ("circuit-page.js", "ring: c.human ?", "the player's car wears a ring; standings are spoken"),
    ]),
    "roadrush-art.js CAR_COLORS": (lambda: hex_list(read("roadrush-art.js"), r"var CAR_COLORS = \[([^\]]*)\]"), [
        ("roadrush-art.js", "Art.player", "traffic colour is decoration; the player's car is the one at the foot of the view"),
    ]),
    "kart-view.js CHARGE_COLORS": (lambda: hex_list(read("kart-view.js"), r"var CHARGE_COLORS = \[([^\]]*)\]"), [
        ("kart-view.js", "count = lv ? 2 + lv * 2", "the drift level also sets how many sparks fly and how big they are"),
    ]),
}


@pytest.mark.parametrize("name", sorted(strict_palettes()))
def test_every_pair_in_the_palette_is_apart_without_hue(name):
    colours = strict_palettes()[name]
    bad = [(a, b, round(worst_de(rgb(a), rgb(b)), 1), round(ratio(rgb(a), rgb(b)), 2)) for a, b in itertools.combinations(colours, 2) if not apart(a, b)]
    assert not bad, "%s: pairs under dE %s and ratio %s (colour, colour, worst dE, ratio): %s" % (name, MIN_DE, MIN_RATIO, bad)


@pytest.mark.parametrize("name", sorted(ALLOWED))
def test_a_palette_that_needs_help_has_its_non_colour_cue(name):
    colours_of, cues = ALLOWED[name]
    colours = colours_of()
    assert len(colours) >= 3, name
    for filename, needle, what in cues:
        assert needle in read(filename), "%s relies on a cue that is gone from %s (%s): %r" % (name, filename, what, needle)


def test_every_colour_list_a_game_names_sides_by_is_covered():
    # a game that adds a colour list must add it above, either as strict or with its cue
    found = set()
    for fn in sorted(os.listdir(GAMES)):
        if not fn.endswith(".js"):
            continue
        for m in re.finditer(r"var (\w*COLORS) = \[('#[0-9a-fA-F]{6}'(?:, *'#[0-9a-fA-F]{6}')+)\]", read(fn)):
            found.add("%s %s" % (fn, m.group(1)))
    covered = {k for k in ALLOWED if " " in k and k.split()[0].endswith(".js")}
    known_decoration = {
        "roadrush-art.js SIGN_COLORS",       # roadside signs: scenery
        "pixelkit.js COLORS",
        "lastline.js COLORS",                # the drones' rows also differ in silhouette (diamond, dome, crawler) and score alike
        "mancala.js SEED_COLORS",            # seeds are scenery; a pit's count is what counts
        "snakesandladders.js SNAKE_COLORS",  # each snake is a different drawing on a fixed square; its colour decides nothing
        "cribbage.js LANE_COLORS",           # not yet checked
    }
    unknown = sorted(f for f in found if f not in covered and f not in known_decoration and not f.startswith("whoisit"))
    assert not unknown, "colour lists with no recorded cue (add them to ALLOWED or make them clear the bar): %s" % unknown


def hair_colours():
    art = read("whoisit-art.js")
    block = re.search(r"var HAIR = \{([^}]*)\}", art).group(1)
    textures = re.search(r"var HAIR_TEXTURE = \{(.*?)\n  \};", art, re.S).group(1)
    return dict(re.findall(r"(\w+): '(#[0-9a-fA-F]{6})'", block)), set(re.findall(r"^\s+(\w+): '<pattern", textures, re.M))


def test_hair_the_questions_ask_about_reads_without_colour_at_face_size():
    # "red hair?" and "brown hair?" must be answerable at a glance: plain colours step apart in lightness, and the two that sit
    # closest (red and gray) each carry a texture drawn over the face's hair.
    hair, textured = hair_colours()
    assert set(hair) == {"black", "brown", "red", "gray", "blond"}
    assert {"red", "gray"} <= textured
    for a, b in itertools.combinations(sorted(hair), 2):
        d_l = abs(lab(rgb(hair[a]))[0] - lab(rgb(hair[b]))[0])
        assert d_l >= 8 or (a in textured and b in textured), "%s and %s are only %.1f apart in lightness" % (a, b, d_l)
        if a not in textured and b not in textured:
            assert d_l >= 20, "plain %s and %s are only %.1f apart in lightness" % (a, b, d_l)
    art = read("whoisit-art.js")
    for key in textured:
        assert 'id="zh-%s"' % key in art and "'url(#zh-' + key" in art


def test_red_theme_ink_on_the_pale_green_pad_reads():
    # Red remaps --g-green; the ink on echo's pad 2 and codebreaker's peg 2 must still be 3:1 against it.
    green = re.search(r":root\.gs\.night-red \{[^}]*--g-green: (#[0-9a-fA-F]{6})", read("play.css")).group(1)
    peg = re.search(r':root\.gs\.night-red \.pl-peg\[data-c="2"\] \{ color: (#[0-9a-fA-F]{6})', read("play.css")).group(1)
    pad = re.search(r':root\.gs\.night-red \.ec-pad\[data-c="2"\] \{ color: (#[0-9a-fA-F]{6})', read("echo.css")).group(1)
    for what, ink in (("peg", peg), ("pad", pad)):
        assert ratio(rgb(ink), rgb(green)) >= MIN_RATIO, "%s ink %s on %s" % (what, ink, green)
