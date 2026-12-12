"""Five Letters' clue states are told apart by more than hue: red/green colour blindness cannot confuse them.

Right spot is orange and wrong spot is blue, far apart in luminance; a letter that is not there is dark grey; each state
carries its own mark (a bar, a ring, nothing), so the tiles read in greyscale. The shelf's card art and the Help text agree.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_five_colours_browser.py -v
"""

import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401
from tests.phonekit import phone_args, PHONE_VIEW  # noqa: E402

GAMES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "zimi", "builtin", "games")
MIN_CONTRAST = 2.0  # right-spot against wrong-spot, WCAG ratio of the two fills

STATES = """() => {
  const out = {};
  for (const st of ['correct', 'present', 'absent']) {
    const t = document.querySelector('.fl-how .fl-tile.' + st);
    out[st] = { bg: getComputedStyle(t).backgroundColor, mark: getComputedStyle(t, '::before').content };
  }
  return out;
}"""


def lum(rgb):
    r, g, b = [int(x) for x in re.findall(r"\d+", rgb)[:3]]
    c = [(v / 255 / 12.92) if v / 255 <= 0.03928 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in (r, g, b)]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_states_differ_in_luminance_and_carry_a_mark(served, browser, scheme):
    ctx = browser.new_context(viewport=VIEW, color_scheme=scheme)
    page = ctx.new_page()
    page.goto("%s/fiveletters.html?intro=1" % served)
    page.wait_for_selector(".gs-sheet:not([hidden]) .fl-how .fl-tile.correct")
    s = page.evaluate(STATES)
    ctx.close()
    assert ratio(s["correct"]["bg"], s["present"]["bg"]) >= MIN_CONTRAST, s
    assert ratio(s["correct"]["bg"], s["absent"]["bg"]) >= MIN_CONTRAST, s
    # hue: orange has more red than blue, blue the reverse, so neither is the old green or amber
    r, g, b = [int(x) for x in re.findall(r"\d+", s["correct"]["bg"])[:3]]
    assert r > g > b, s
    r, g, b = [int(x) for x in re.findall(r"\d+", s["present"]["bg"])[:3]]
    assert b > g and b > r, s
    marks = {k: v["mark"] for k, v in s.items()}
    assert marks["correct"] != "none" and marks["present"] != "none" and marks["absent"] == "none", marks


def test_keyboard_keys_use_the_same_states(served, browser):
    ctx = browser.new_context(viewport=VIEW)
    page = ctx.new_page()
    page.goto("%s/fiveletters.html" % served)
    page.wait_for_selector(".fl-key")
    got = page.evaluate("""() => {
      const k = document.querySelector('.fl-key[data-k="a"]'), out = {};
      for (const st of ['correct', 'present']) {
        k.className = 'fl-key ' + st;
        out[st] = [getComputedStyle(k).backgroundColor, getComputedStyle(k, '::before').content];
      }
      return out;
    }""")
    ctx.close()
    assert ratio(got["correct"][0], got["present"][0]) >= MIN_CONTRAST, got
    assert got["correct"][1] != "none" and got["present"][1] != "none", got


def test_a_played_board_in_both_schemes(served, browser):
    """Two guesses on a phone: every state on the board and the keyboard. Screenshots only when FL_SHOTS names a folder."""
    shots = os.environ.get("FL_SHOTS")
    for scheme in ("light", "dark"):
        ctx = browser.new_context(viewport=VIEW, has_touch=True, color_scheme=scheme, reduced_motion="reduce")
        page = ctx.new_page()
        page.goto("%s/fiveletters.html" % served)
        page.wait_for_function("() => window.__five && window.__five.game")
        for w in ("crane", "slate"):
            page.keyboard.type(w)
            page.keyboard.press("Enter")
            page.wait_for_timeout(300)
        states = page.evaluate("() => [...document.querySelectorAll('.fl-board .fl-tile')].map(t => t.className)")
        assert any("correct" in s or "present" in s for s in states) and any("absent" in s for s in states)
        if shots:
            os.makedirs(shots, exist_ok=True)
            page.screenshot(path=os.path.join(shots, "played-%s.png" % scheme))
        ctx.close()


def test_shelf_art_and_help_use_the_same_colours():
    svg = open(os.path.join(GAMES, "thumbs", "fiveletters.svg"), encoding="utf-8").read().lower()
    assert "#f6a23c" in svg and "#5b94e6" in svg, "the card art shows orange and blue keys"
    assert "#6cc977" not in svg and "#f2cf4d" not in svg, "no green or yellow keys left"
    import json

    for lang in ("en", "de", "es", "fr", "pt", "ru", "zh", "ar", "he", "hi"):
        t = json.load(open(os.path.join(GAMES, "text", lang + ".json"), encoding="utf-8"))
        assert "orange" not in t["help.fiveletters.end"] and t["help.fiveletters.keysTouch"] != json.load(open(os.path.join(GAMES, "text", "en.json")))["help.fiveletters.keysTouch"] or lang == "en"
    en = json.load(open(os.path.join(GAMES, "text", "en.json")))
    assert "orange" not in en["fiveletters.how.correct"] and "blue" not in en["fiveletters.how.present"], "the examples show the colours, the words do not repeat them"
    assert "orange" not in en["help.fiveletters.end"] and "grey" not in en["help.fiveletters.end"], "the colours are said once, by the examples"


def test_the_shelf_card_draws_the_same_keys_as_the_thumbnail():
    """The shelf draws its art inline in index.html: it must carry the orange and blue keys, not the borrowed green and yellow."""
    html = open(os.path.join(GAMES, "index.html"), encoding="utf-8").read().lower()
    card = re.search(r'href="fiveletters\.html">\s*(<svg class="ar-game-art".*?</svg>)', html, re.S).group(1)
    assert "#f6a23c" in card and "#5b94e6" in card, "the shelf card shows orange and blue keys"
    for old in ("#389947", "#6cc977", "#f2cf4d", "#cf9b12"):
        assert old not in card, old



QUIET = """() => {
  const k = document.querySelector('.fl-key[data-k="a"]'), u = document.querySelector('.fl-key[data-k="b"]'), out = {};
  const cs = (e) => [getComputedStyle(e).color, getComputedStyle(e).backgroundColor];
  out.unplayed = cs(u);
  for (const st of ['absent', 'present', 'correct']) { k.className = 'fl-key ' + st; out[st] = cs(k); }
  return out;
}"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_a_letter_that_is_not_there_is_the_quietest_key(served, browser, scheme):
    """The letter on an absent key is dimmer than the letter on a key still in play, and dimmer than a clue's."""
    ctx = browser.new_context(viewport=VIEW, color_scheme=scheme)
    page = ctx.new_page()
    page.goto("%s/fiveletters.html" % served)
    page.wait_for_selector(".fl-key")
    got = page.evaluate(QUIET)
    ctx.close()
    c = {k: ratio(v[0], v[1]) for k, v in got.items()}
    assert c["absent"] < c["unplayed"], c
    assert c["absent"] < c["present"] and c["absent"] < c["correct"], c


def test_the_keyboard_rests_at_the_bottom_of_a_phone(served, browser):
    ctx = browser.new_context(**phone_args(PHONE_VIEW))
    page = ctx.new_page()
    page.goto("%s/fiveletters.html" % served)
    page.wait_for_selector(".fl-key")
    page.wait_for_timeout(400)
    gap = page.evaluate("() => innerHeight - document.querySelector('.fl-keys').getBoundingClientRect().bottom")
    ctx.close()
    assert gap < 40, gap


def test_how_to_play_shows_the_touch_wording_on_a_phone(served, browser):
    ctx = browser.new_context(**phone_args(PHONE_VIEW))
    page = ctx.new_page()
    page.goto("%s/fiveletters.html?intro=1" % served)
    page.wait_for_selector(".gs-sheet:not([hidden]) .fl-how")
    page.keyboard.press("Escape")
    page.click(".gs-menu-btn")
    page.locator(".gs-card button", has_text="How to play").first.click()
    page.wait_for_selector(".gs-sheet:not([hidden]) .fl-how")
    notes = " ".join(page.locator(".gs-sheet:not([hidden]) .gs-how-note").all_inner_texts())
    ctx.close()
    assert "Tap letters" in notes and "Backspace" not in notes, notes
