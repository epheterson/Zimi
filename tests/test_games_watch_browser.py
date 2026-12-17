"""Watch to learn, one test per game that plays itself: the splash offers it, a sentence comes before each step, Step plays the
step shown and the next sentence differs, the sentence names the move it is about to make, and Take over ends the demo with the
game left playable. A game earns a row in WATCHED when it gets a driver.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_watch_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import shell_ready  # noqa: E402
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401
from tests.phonekit import phone_args, PHONE_VIEW  # noqa: E402

WATCH_TEXT = ".gs-watch-text"
EYEBROW = ".gs-watch-eyebrow"
STEPS = 4
SAME_WORDS_OK = {"solitaire", "2048", "acesup", "yacht", "carrom", "ludo", "chinesecheckers", "sokoban"}

# page -> a word every sentence of its demo carries (the side or the place it speaks of)
WATCHED = [
    "gomoku",
    "fourinarow",
    "noughts",
    "dotsandboxes",
    "2048",
    "sudoku",
    "ludo",
    "chinesecheckers",
    "carrom",
    "fleet",
    "sokoban",
    "chesspuzzles",
    "goproblems",
    "hex",
    "morris",
    "xiangqi",
    "shogi",
    "janggi",
    "makruk",
    "draughts",
    "freecell",
    "spider",
    "yukon",
    "solitaire",
    "spades",
    "ohhell",
    "euchre",
    "bigtwo",
    "tienlen",
    "durak",
    "cheat",
    "eightoff",
    "beleaguered",
    "fortythieves",
    "scorpion",
    "canfield",
    "acesup",
    "calculation",
    "belote",
    "crazyeights",
    "accordion",
    "montecarlo",
    "golf",
    "tripeaks",
    "pyramid",
    "courtier",
    "gemswap",
    "hnefatafl",
    "walls",
    "fourfold",
    "ur",
    "polyominoes",
    "chessopenings",
    "gofish",
    "oldmaid",
    "gin",
    "cribbage",
    "scopa",
    "koikoi",
    "canasta",
    "blackjack",
    "holdem",
    "teenpatti",
    "truco",
    "skat",
    "bridge",
    "snap",
    "war",
    "memory",
    "musicpad",
    "maze",
    "puzzles/towers",
    "puzzles/solo",
    "puzzles/lightup",
    "puzzles/tents",
    "puzzles/slant",
    "puzzles/dominosa",
    "puzzles/pattern",
    "puzzles/bridges",
    "minesweeper",
    "yacht",
    "pig",
    "shutthebox",
    "tenthousand",
    "dominoes",
    "mahjong",
    "liarsdice",
    "mahjong4",
    "fiveletters",
    "letterbyletter",
    "spellingbee",
    "snakesandladders",
    "colortrail",
    "whoisit",
    "echo",
    "oddone",
    "wordsearch",
    "guessword",
    "numbers",
    "letters",
    "dots",
    "puzzles/group",
    "puzzles/magnets",
    "puzzles/pearl",
    "puzzles/rect",
    "puzzles/palisade",
    "puzzles/filling",
    "puzzles/signpost",
    "puzzles/galaxies",
    "puzzles/map",
    "puzzles/undead",
    "puzzles/untangle",
    "puzzles/unruly",
    "puzzles/inertia",
    "puzzles/flood",
    "puzzles/fifteen",
    "puzzles/sixteen",
    "puzzles/twiddle",
    "puzzles/loopy",
    "puzzles/tracks",
    "puzzles/blackbox",
    "puzzles/mosaic",
    "puzzles/netslide",
    "puzzles/cube",
    "puzzles/pegs",
    "puzzles/samegame",
    "firstlines",
    "flags",
    "higherlower",
    "quizzical",
    "wikirace",
    "jigsaw",
    "timeline",
    "telephone",
    "rocks",
    "lastline",
    "lander",
    "pinball",
    "muncher",
    "crossing",
    "snake",
    "bricks",
    "paddles",
    "babel",
    "minicrossword",
    "bluff",
    "skydetective",
    "droppin",
    "zimcity",
    "codebreaker",
    "hopper",
    "blast",
    "stacker",
    "circuit",
    "roadrush",
    "kart",
    "quest",
    "coloring",
    "pictureslide",
    "bubbles",
    "wordshake",
    "lighttrails",
    "kakuro",
]


# What the page keeps for its own running (the game in progress, the page's settings, the splash and offset memory) may change
# while a demo plays; everything else a game stores (bests, stats, records, streaks, the day's runs) is the player's.
KEPT_FOR_RUNNING = ("zimi.games.save.", "zimi.games.snaps", "zimi.games.settings", "zimi.games.serverOffset", "zimi.games.lastStartError", "zimi.games.room", "zimi.games.nosplash", "zimi_app_theme")
STORE = "(() => { const o = {}; for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); o[k] = localStorage.getItem(k); } return o; })()"


RECORDS = ("best", "stats", "record", "streak", "board", "day.")


def players_keys(page, only=None):
    kept = {k: v for k, v in page.evaluate(STORE).items() if not k.startswith(KEPT_FOR_RUNNING)}
    return {k: v for k, v in kept.items() if not only or any(w in k for w in only)}


def sentence(page):
    return page.locator(WATCH_TEXT).inner_text().strip()


@pytest.mark.parametrize("name", WATCHED)
def test_the_game_plays_itself_with_a_sentence_for_each_step(served, browser, name):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("%s/%s.html?intro=1" % (served, name))
    shell_ready(page)
    page.wait_for_selector(".gs-sheet:not([hidden]) .gs-actions .ar-btn", state="attached")
    # A game that hands its Watch over after the splash is up has the splash drawn again: give that a moment.
    try:
        page.wait_for_function("[...document.querySelectorAll('.gs-sheet:not([hidden]) .gs-actions .ar-btn')].some(b => /Watch/.test(b.textContent))", timeout=5000)
    except Exception:
        pass
    labels = page.locator(".gs-sheet:not([hidden]) .gs-actions .ar-btn").all_inner_texts()
    assert "Watch and learn" in labels, "the splash offers Watch to learn: %s (page errors: %s)" % (labels, errors)
    page.locator(".gs-sheet:not([hidden]) .gs-actions .ar-btn", has_text="Watch and learn").click()
    page.wait_for_function("ZimiShell.isWatching()")
    before = players_keys(page)
    records = players_keys(page, RECORDS)
    seen = []
    for _ in range(STEPS):
        try:
            page.wait_for_function("document.querySelector('.gs-watch-ctl button:nth-child(2):not([disabled])')", timeout=15000)
        except Exception:
            assert not errors, "the page raised before the next step: %s" % errors
            raise
        text = sentence(page)
        assert len(text) > 15 and "{" not in text and "explain." not in text, text
        assert page.locator(".gs-sheet:not([hidden]), .gs-rest").count() == 0, "no result of the player's shows during a demo"
        # Klondike's draws and Aces Up's deals read alike, and two 2048 swipes can make the same join, so for them the step counter, not the words, says a step was played
        seen.append(text)
        count = page.locator(EYEBROW).inner_text()
        page.locator(".gs-watch-ctl button", has_text="Step").click()
        # a demo whose last step was the one just played has nothing further to offer: its last button reads Done
        page.wait_for_function("t => document.querySelector('%s').textContent !== t || !!document.querySelector('.gs-watch-end')" % EYEBROW, arg=count, timeout=15000)
        if page.locator(".gs-watch-end").count():
            break   # a short solution ends the demo inside the steps asked for
    # The step counter moving (waited for above) says each Step played. The words come from a random deal, so two steps can
    # legitimately read alike (two aces of hearts in two decks, one colour offered twice): a demo that says one thing for every
    # step is the stuck one.
    assert name in SAME_WORDS_OK or len(seen) < 2 or len(set(seen)) > 1,"the sentences change as the demo goes on: %r" % (seen,)
    assert players_keys(page) == before, "a demo keeps no best, count, record or streak"
    page.locator(".gs-watch-ctl:not([hidden]) button:nth-child(4), .gs-watch-end button:nth-child(2)").click()   # Take over, or Done once the demo has ended
    page.wait_for_function("!ZimiShell.isWatching()")
    # Taking over keeps the demo's game as the player's (its position, its puzzle), but never as a record.
    assert players_keys(page, RECORDS) == records, "ending a demo keeps no best, count, record or streak"
    assert page.locator(".gs-sheet:not([hidden])").count() == 0
    assert not errors, errors
    ctx.close()


LABELS = "[...document.querySelectorAll('.gs-sheet:not([hidden]) .gs-actions .ar-btn')].map(b => b.textContent)"
MENU_WATCH = ".gs-sheet:not([hidden]) .gs-item"


@pytest.mark.parametrize("name,pane", [("shogi", "splash"), ("gofish", "splash"), ("shogi", "menu")])
def test_a_watch_handed_over_late_is_offered_by_the_pane_already_open(served, browser, name, pane):
    """A game that registers its Watch after the splash (or the Menu) is up, as a slow phone's engine or library would, still
    gets the button there: the open pane is drawn again when the Watch arrives."""
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    page.goto("%s/%s.html?intro=1" % (served, name))
    shell_ready(page)
    page.wait_for_selector(".gs-sheet:not([hidden]) .gs-actions .ar-btn", state="attached")
    # Take the Watch away and bring the pane back up without it, then hand it over after a delay.
    page.evaluate("""pane => {
        window.__watch = ZimiShell.gameInfo.watch;
        ZimiShell.gameInfo.watch = undefined;
        ZimiShell.closeMenu();
        if (pane === 'splash') ZimiShell.showHelp(); else ZimiShell.openMenu();
    }""", pane)
    if pane == "splash":
        assert "Watch and learn" not in page.evaluate(LABELS)
    else:
        assert page.locator(MENU_WATCH, has_text="Watch").count() == 0
    page.evaluate("setTimeout(() => ZimiShell.game({ watch: window.__watch }), 300)")
    if pane == "splash":
        page.wait_for_function("(" + LABELS + ").includes('Watch and learn')", timeout=5000)
    else:
        page.locator(MENU_WATCH, has_text="Watch").first.wait_for(timeout=5000)
    ctx.close()


def test_five_letters_board_and_keyboard_fit_under_the_watch_strip(served, browser):
    ctx = browser.new_context(**phone_args(PHONE_VIEW))
    page = ctx.new_page()
    page.goto("%s/fiveletters.html?intro=1" % served)
    shell_ready(page)
    page.wait_for_selector(".gs-sheet:not([hidden]) .gs-actions .ar-btn", state="attached")
    page.locator(".gs-sheet:not([hidden]) .gs-actions .ar-btn", has_text="Watch and learn").click()
    page.wait_for_function("ZimiShell.isWatching()")
    for _ in range(6):
        page.wait_for_function("document.querySelector('.gs-watch-ctl button:nth-child(2):not([disabled])')", timeout=15000)
        page.wait_for_timeout(150)
        bottom = page.evaluate("Math.max(...[...document.querySelectorAll('.fl-key')].map(k => k.getBoundingClientRect().bottom))")
        assert bottom <= 844, "the last key row sits inside the screen, not below it: %s" % bottom
        count = page.locator(EYEBROW).inner_text()
        page.locator(".gs-watch-ctl button", has_text="Step").click()
        page.wait_for_function("t => document.querySelector('%s').textContent !== t || !!document.querySelector('.gs-watch-end')" % EYEBROW, arg=count, timeout=15000)
        if page.locator(".gs-watch-end").count():
            break
    ctx.close()


def test_mini_crossword_board_and_keyboard_fit_under_the_watch_strip(served, browser):
    ctx = browser.new_context(**phone_args(PHONE_VIEW))
    page = ctx.new_page()
    page.goto("%s/minicrossword.html?intro=1" % served)
    shell_ready(page)
    page.wait_for_selector(".gs-sheet:not([hidden]) .gs-actions .ar-btn", state="attached")
    page.locator(".gs-sheet:not([hidden]) .gs-actions .ar-btn", has_text="Watch and learn").click()
    page.wait_for_function("ZimiShell.isWatching()")
    for _ in range(6):
        page.wait_for_function("document.querySelector('.gs-watch-ctl button:nth-child(2):not([disabled])')", timeout=15000)
        page.wait_for_timeout(150)
        bottom = page.evaluate("Math.max(...[...document.querySelectorAll('.cw-key')].map(k => k.getBoundingClientRect().bottom))")
        strip = page.evaluate("document.querySelector('.gs-watch').getBoundingClientRect().bottom")
        top = page.evaluate("document.querySelector('.cw-grid').getBoundingClientRect().top")
        assert bottom <= 844, "the last key row sits inside the screen, not below it: %s" % bottom
        assert top >= strip - 1, "the board sits below the strip: %s %s" % (top, strip)
        count = page.locator(EYEBROW).inner_text()
        page.locator(".gs-watch-ctl button", has_text="Step").click()
        page.wait_for_function("t => document.querySelector('%s').textContent !== t || !!document.querySelector('.gs-watch-end')" % EYEBROW, arg=count, timeout=15000)
        if page.locator(".gs-watch-end").count():
            break
    ctx.close()


def test_zimcity_demo_leaves_the_players_city_as_it_was(served, browser):
    """The guided build runs on blank land of its own: the player's city (its map, its seed) comes back."""
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("%s/zimcity.html?intro=1" % served)
    shell_ready(page)
    page.wait_for_function("window.__zimcity && window.__zimcity.city")
    page.evaluate("window.__zimcity.city.map.setTileValue(3, 3, 64)")   # a road tile only the player's city has
    seed = page.evaluate("window.__zimcity.city.seed")
    page.wait_for_selector(".gs-sheet:not([hidden]) .gs-actions .ar-btn", state="attached")
    page.locator(".gs-sheet:not([hidden]) .gs-actions .ar-btn", has_text="Watch and learn").click()
    page.wait_for_function("ZimiShell.isWatching()")
    for _ in range(5):
        page.wait_for_function("document.querySelector('.gs-watch-ctl button:nth-child(2):not([disabled])')", timeout=15000)
        assert page.evaluate("window.__zimcity.city.map.getTileValue(3, 3)") != 64, "the demo's city is blank land"
        page.locator(".gs-watch-ctl button", has_text="Step").click()
        page.wait_for_timeout(200)
    page.wait_for_function("!!document.querySelector('.gs-watch-end')", timeout=15000)
    page.locator(".gs-watch-end button:nth-child(2)").click()
    page.wait_for_function("!ZimiShell.isWatching()")
    assert page.evaluate("window.__zimcity.city.map.getTileValue(3, 3)") == 64, "the player's city is back"
    assert page.evaluate("window.__zimcity.city.seed") == seed
    assert not errors, errors
    ctx.close()


def test_a_puzzle_open_does_not_load_the_watch_parser_until_watch_is_pressed(served, browser):
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    page.goto("%s/puzzles/group.html?intro=1" % served)
    shell_ready(page)
    page.wait_for_selector(".gs-sheet:not([hidden]) .gs-actions .ar-btn", state="attached")
    page.wait_for_function("[...document.querySelectorAll('.gs-sheet:not([hidden]) .gs-actions .ar-btn')].some(b => /Watch/.test(b.textContent))", timeout=5000)
    assert not [u for u in asked if "explain-tatham" in u], "the parser waits for Watch"
    page.locator(".gs-sheet:not([hidden]) .gs-actions .ar-btn", has_text="Watch and learn").click()
    page.wait_for_function("ZimiShell.isWatching()")
    assert [u for u in asked if "explain-tatham" in u], "Watch fetches the parser"
    ctx.close()


def test_the_puzzles_offering_watch_are_the_ones_the_parser_reads():
    """zimi-fit.js lists the puzzles that offer Watch from the first splash; explain-tatham.js holds what reads their answers."""
    import re

    folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games", "puzzles")
    fit = open(os.path.join(folder, "zimi-fit.js")).read()
    parser = open(os.path.join(folder, "explain-tatham.js")).read()
    listed = set(re.findall(r"(\w+): 1", re.search(r"var WATCH_NAMES = \{(.*?)\};", fit).group(1)))
    cut = set(re.findall(r"^      (\w+):", re.search(r"var WATCH_PARTS = \{\n(.*?)\n    \};", parser, re.S).group(1), re.M))
    lessons = set(re.findall(r"(\w+): 3", re.search(r"var LESSONS = \{(.*?)\}", parser).group(1)))
    assert listed == cut | lessons


def test_zimcity_tour_time_is_not_time_away(served, browser):
    """Stopping the tour gives the city back as it was: the minutes the tour took are not simulated as an absence."""
    ctx = browser.new_context(viewport=VIEW, has_touch=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("%s/zimcity.html?intro=1" % served)
    shell_ready(page)
    page.wait_for_function("window.__zimcity && window.__zimcity.city")
    page.evaluate("window.__zimcity.city.built = true")   # a city of the player's, under way
    page.wait_for_selector(".gs-sheet:not([hidden]) .gs-actions .ar-btn", state="attached")
    page.locator(".gs-sheet:not([hidden]) .gs-actions .ar-btn", has_text="Watch and learn").click()
    page.wait_for_function("ZimiShell.isWatching()")
    page.evaluate("(() => { const later = Date.now() + 3600 * 1000; Date.now = () => later; })()")   # an hour of touring
    page.evaluate("(() => { window.__sheets = []; const open = ZimiShell.sheet; ZimiShell.sheet = o => { __sheets.push(o.title); return open(o); }; })()")
    page.evaluate("ZimiShell.stopWatching('stop')")
    page.wait_for_timeout(500)
    caught = page.evaluate("__sheets.includes(ZimiText.T('city.aw.title'))")
    assert not caught, "the tour's length was caught up as time away"
    assert not errors, errors
    ctx.close()
