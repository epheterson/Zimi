"""Every text and control-outline colour the site and ZimiGames declare clears WCAG AA in light, dark and Red: text 4.5:1 on the
grounds it sits on, outlines that are a control's only affordance 3:1. Static, from the stylesheets' custom properties.

A pair that cannot pass on its own is listed in ALLOWED with the reason; nothing else may fail.

Run: pytest tests/test_a11y_tokens.py -v
Against other sources: ZIMI_A11Y_SRC=<checkout holding zimi/> pytest tests/test_a11y_tokens.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import a11ycss as A  # noqa: E402
import a11ykit as K  # noqa: E402

TEXT, UI = 4.5, 3.0

SITE_FILES = ["tokens.css", "app.css", "apps.css"]
GAME_FILES = ["tokens.css", "games.css", "play.css"]  # the kit's tokens first: games.css imports them

SITE_PAIRS = [
    ("--text", "--bg", TEXT), ("--text", "--surface", TEXT), ("--text", "--surface2", TEXT),
    ("--text2", "--bg", TEXT), ("--text2", "--surface", TEXT), ("--text2", "--surface2", TEXT),
    ("--text3", "--bg", TEXT), ("--text3", "--surface", TEXT), ("--text3", "--surface2", TEXT),
    ("--text-dim", "--bg", TEXT), ("--text-dim", "--surface", TEXT), ("--text-dim", "--surface2", TEXT),
    ("--amber", "--bg", TEXT), ("--amber", "--surface", TEXT), ("--on-amber", "--amber", TEXT),
    ("--error", "--bg", TEXT), ("--error", "--surface", TEXT),
    ("--success", "--bg", TEXT), ("--success", "--surface", TEXT),
    ("--green", "--bg", TEXT),
    ("--border-strong", "--bg", UI), ("--border-strong", "--surface", UI),
]
GAME_PAIRS = [
    ("--ink", "--ground", TEXT), ("--ink", "--surface", TEXT), ("--ink", "--surface2", TEXT),
    ("--ink2", "--ground", TEXT), ("--ink2", "--surface", TEXT), ("--ink2", "--surface2", TEXT),
    ("--ink3", "--ground", TEXT), ("--ink3", "--surface", TEXT), ("--ink3", "--surface2", TEXT),
    ("--accent", "--ground", TEXT), ("--accent", "--surface", TEXT), ("--accent-ink", "--accent", TEXT),
    ("--paper-text", "--paper", TEXT), ("--paper-ink", "--paper", TEXT),
    ("--on-felt", "--felt", TEXT), ("--on-felt", "--felt-deep", TEXT),
    ("--line-strong", "--surface", UI), ("--select-ring", "--surface", UI),
]

# (set, theme, foreground, background): why it may fall short.
ALLOWED = {
    ("games", "light", "--select-ring", "--surface"): "the ring is drawn with a 1px near-black inner line (games.css --select-ring), so the pair passes as a whole",
}


def _table(files, pairs, ground_key):
    tok = A.tokens([os.path.join(A.STATIC if f in SITE_FILES else A.GAMES, f) for f in files])
    rows = []
    for th in A.THEMES:
        t = tok[th]
        base = A.colour(t, ground_key) or K.parse("#000000")
        for fg, bg, need in pairs:
            b = A.colour(t, bg, base)
            f = A.colour(t, fg, b) if b else None
            if f is None or b is None:
                continue
            rows.append((th, fg, bg, A.hexof(f), A.hexof(b), K.contrast(f, b), need))
    return rows


def _fails(kind, files, pairs, ground_key):
    out = []
    for th, fg, bg, fh, bh, r, need in _table(files, pairs, ground_key):
        if r + 1e-9 < need and (kind, th, fg, bg) not in ALLOWED:
            out.append("%s %s: %s %s on %s %s = %.2f, needs %.1f" % (kind, th, fg, fh, bg, bh, r, need))
    return out


def test_site_text_and_outlines_clear_aa_in_every_theme():
    fails = _fails("site", SITE_FILES, SITE_PAIRS, "--bg")
    assert not fails, "\n" + "\n".join(fails)


def test_games_text_and_outlines_clear_aa_in_every_theme():
    fails = _fails("games", GAME_FILES, GAME_PAIRS, "--ground")
    assert not fails, "\n" + "\n".join(fails)


def test_the_table_reads_every_pair_in_every_theme():
    """A pair silently skipped (a renamed token) would let a regression through."""
    for kind, files, pairs, key in (("site", SITE_FILES, SITE_PAIRS, "--bg"), ("games", GAME_FILES, GAME_PAIRS, "--ground")):
        seen = {(th, fg, bg) for th, fg, bg, *_ in _table(files, pairs, key)}
        core = [("--text", "--bg"), ("--text3", "--surface")] if kind == "site" else [("--ink", "--ground"), ("--ink3", "--surface")]
        for th in A.THEMES:
            for fg, bg in core:
                assert (th, fg, bg) in seen, (kind, th, fg, bg)


def test_allowed_pairs_still_need_the_allowance():
    """An allow-list entry that now passes on its own is stale."""
    for (kind, th, fg, bg), why in ALLOWED.items():
        files, pairs, key = (SITE_FILES, SITE_PAIRS, "--bg") if kind == "site" else (GAME_FILES, GAME_PAIRS, "--ground")
        rows = [r for r in _table(files, pairs, key) if r[:3] == (th, fg, bg)]
        assert rows and rows[0][5] < rows[0][6], "stale allowance: %s %s %s %s (%s)" % (kind, th, fg, bg, why)
