"""In the games, right and wrong (and good and bad) are never told apart by colour alone.

Static checks on the stylesheets: the shared --ok / --bad tokens differ in lightness in every theme (so they differ in greyscale and
in Red) and either stay apart under the worst colour-vision deficiency or carry a mark; the mark rules exist for each kit's right and
wrong classes; the other games that used a green/red pair carry their own non-colour cue.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import a11ycss  # noqa: E402
import a11ykit  # noqa: E402

GAMES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games")
# A stylesheet other than the shipped play.css, to prove the checks fail on an older one.
PLAY_CSS = os.environ.get("A11Y_PLAY_CSS") or os.path.join(GAMES, "play.css")
# --ok and --bad are the kit's tokens (static/tokens.css), shared with the site; the games' own Red, if any, sits in play.css.
TOKENS_CSS = os.environ.get("A11Y_TOKENS_CSS") or os.path.join(os.path.dirname(GAMES), "..", "static", "tokens.css")
CVD_OK = 20  # CIEDE2000 under the worst of protan, deutan and tritan
LIGHTNESS_RATIO = 1.5
KITS = {".rk-choice": ".rk-num", ".qz-choice": ".qz-num", ".tl-item": ".tl-pos"}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def theme_tokens(css):
    """{'light'|'dark'|'red': {token: colour}} for every theme the stylesheet sets --ok and --bad in (layers stacked as a page reads them)."""
    layers = {"base": {}, "light": {}, "dark": {}, "red": {}}
    for stack, sel, body in a11ycss.rules(css):
        theme = a11ycss.theme_of(stack, sel)
        if theme and any(a11ycss.ROOT_SEL.fullmatch(part.strip()) for part in sel.split(",")):
            layers[theme].update(a11ycss.decls(body))
    stacked = a11ycss.stack_layers(layers)
    return {th: {k: v for k, v in d.items() if re.fullmatch(r"#[0-9a-fA-F]{3,8}", v)} for th, d in stacked.items() if "--ok" in d}


def has_marks(css):
    """Every kit has a check rule on its right badge and a cross rule on its wrong one."""
    flat = re.sub(r"\s+", " ", css)
    for kit, badge in KITS.items():
        for state, glyph in (("right", r"\\2713"), ("wrong", r"\\2715")):
            # a ::after rule whose selector list names the kit, the state and the badge, and whose content is the glyph
            rule = re.search(r"([^{}]*)::after \{ content: \"" + glyph + r"\"; \}", flat)
            if not rule or not all(s in rule.group(1) for s in (kit, "." + state, badge)):
                return False
    return True


def test_themes_are_all_found():
    assert set(theme_tokens(read(TOKENS_CSS))) == {"light", "dark", "red"}


def test_ok_and_bad_differ_in_lightness_in_every_theme():
    for theme, t in theme_tokens(read(TOKENS_CSS)).items():
        ratio = a11ykit.contrast(a11ykit.parse(t["--ok"]), a11ykit.parse(t["--bad"]))
        assert ratio >= LIGHTNESS_RATIO, "%s: --ok and --bad are %.2f apart in lightness (need %s)" % (theme, ratio, LIGHTNESS_RATIO)


def test_ok_and_bad_survive_colour_blindness_or_carry_a_mark():
    marked = has_marks(read(PLAY_CSS))
    for theme, t in theme_tokens(read(TOKENS_CSS)).items():
        worst = a11ykit.cvd_report(a11ykit.parse(t["--ok"]), a11ykit.parse(t["--bad"]))["worst"]
        assert worst >= CVD_OK or marked, "%s: worst-case dE %.1f and no mark rule" % (theme, worst)


def test_the_marks_exist_for_every_kit():
    assert has_marks(read(PLAY_CSS)), "play.css needs a check on .right and a cross on .wrong for rk-, qz- and tl-"


def test_ink_on_the_filled_badges_reads():
    for theme, t in theme_tokens(read(TOKENS_CSS)).items():
        for fill, ink in (("--ok", "--on-ok"), ("--bad", "--on-bad")):
            assert ink in t, "%s: %s is not defined" % (theme, ink)
            ratio = a11ykit.contrast(a11ykit.parse(t[fill]), a11ykit.parse(t[ink]))
            assert ratio >= 3, "%s: %s on %s is %.2f" % (theme, ink, fill, ratio)


def test_each_kit_uses_the_ink_tokens():
    for fn in ("roundkit.css", "quizzical.css", "timeline.css"):
        css = read(os.path.join(GAMES, fn))
        assert "var(--on-ok)" in css and "var(--on-bad)" in css, fn


def test_other_games_carry_their_own_cue():
    def rule(fn, needle):
        return needle in re.sub(r"\s+", " ", read(os.path.join(GAMES, fn)))

    assert rule("chesspuzzles.css", ".cp-delta.up::before") and rule("chesspuzzles.css", ".cp-delta.down::before")
    assert rule("whereintheworld.css", ".wm-pin.target { fill: var(--surface2)")  # a ring, against the guess's disc
    assert re.search(r"\.su-c\.bad \{[^}]*text-decoration: underline", read(os.path.join(GAMES, "sudoku.css")))
    assert re.search(r"\.fl-c\.fl-bad \{ background: repeating-linear-gradient", read(os.path.join(GAMES, "fleet.css")))
    # Go problems already draws a right move as a disc with a ring and a wrong move as a cross
    js = read(os.path.join(GAMES, "goproblems.js"))
    assert "fill=\"var(--gp-good)\"" in js and "stroke=\"var(--gp-mark)\" stroke-width=\"5\"" in js and "M' + (e[0] - 10)" in js
