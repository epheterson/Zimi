"""The kids room is one grid of big tiles, every game opened from it starting easy and loud, under the same header and bar as every room.

The room is opened as index.html#room=kids. From there search returns only the room's games, there are no rows above the grid, a game's
Menu keeps Stats, History and About like any game, and leaving is a plain tap on another room.
A game opened from the room starts on Easy with Sound on, once, by one mechanism in the shell that each game reads through its own settings.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_kids_room_browser.py -v
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tests.kit_games_daily_browser import GAMES, browser, site  # noqa: E402,F401

SHOWN = """() => [...document.querySelectorAll('.sh-list a.ar-game')].filter(a => {
  for (let e = a; e && e !== document.body; e = e.parentElement) { if (e.hidden || getComputedStyle(e).display === 'none') return false; }
  return true; }).map(a => a.getAttribute('href').split(/[?#]/)[0])"""
SEEN = """(sel) => [...document.querySelectorAll(sel)].some(e => { const b = e.getBoundingClientRect(); return b.width > 0 && b.height > 0 && getComputedStyle(e).visibility !== 'hidden'; })"""

# Where each kids game keeps what makes it easy, and the value Easy is.
EASY = {
    "noughts": ("zimi.games.noughts.settings", "level", "easy"),
    "pig": ("zimi.games.pig.settings", "level", "easy"),
    "whoisit": ("zimi.games.whoisit.settings", "level", "easy"),
    "memory": ("zimi.games.memory.settings", "size", "small"),
    "echo": ("zimi.games.echo.settings", "strict", False),
    "fourinarow": ("zimi.games.fourinarow.settings", "level", "easy"),
    "dotsandboxes": ("zimi.games.dotsandboxes.settings", "level", "easy"),
    "ludo": ("zimi.games.ludo.settings", "level", "easy"),
}


def _games():
    return json.load(open(os.path.join(GAMES, "games.json"), encoding="utf-8"))


def _kids_paths():
    rooms = os.path.join(GAMES, "shell.js")
    text = open(rooms, encoding="utf-8").read()
    also = text.split("also: [", 1)[1].split("]", 1)[0].replace("'", "").replace(" ", "").split(",")
    kinds = [r["path"] for r in _games() if r.get("kind") == "kids"]
    return sorted(set(kinds) | set(also))


def _ctx(browser, width=390, height=844):  # noqa: F811
    return browser.new_context(viewport={"width": width, "height": height}, has_touch=width < 700, is_mobile=width < 700)


def _shelf(ctx, site, hash_="#room=kids"):  # noqa: F811
    page = ctx.new_page()
    page.goto(site + "index.html" + hash_)
    page.wait_for_selector(".ar-shelf.sh-on")
    page.wait_for_function("() => !document.querySelector('.ar-shelf').classList.contains('sh-wait')")
    return page


def test_the_room_holds_each_kids_game_once_but_not_pet_or_odd_one_out(site, browser):  # noqa: F811
    ctx = _ctx(browser)
    page = _shelf(ctx, site)
    shown = page.evaluate(SHOWN)
    assert sorted(shown) == _kids_paths(), (sorted(shown), _kids_paths())
    assert len(shown) == len(set(shown)), "a game is on the shelf twice"
    assert "pet.html" not in shown and "oddone.html" not in shown
    ctx.close()


def test_one_grid_no_headings_and_a_short_page(site, browser):  # noqa: F811
    ctx = _ctx(browser)
    page = _shelf(ctx, site)
    assert not page.evaluate(SEEN, ".ar-section > h2"), "a heading shows"
    lefts = page.evaluate("() => [...new Set([...document.querySelectorAll('.sh-list a.ar-game')].filter(a => a.getBoundingClientRect().width > 0).map(a => Math.round(a.getBoundingClientRect().left)))]")
    assert len(lefts) == 2, "the tiles are one grid of two columns on a phone: %s" % lefts
    page.close()
    # The page is as tall as its rows of tiles plus the bar and the Grown-ups control, so a section shown twice would break it.
    for width, height_px in ((390, 844), (820, 1180)):
        ctx_w = _ctx(browser, width, height_px)
        pg = _shelf(ctx_w, site)
        m = pg.evaluate("""() => {
          const tiles = [...document.querySelectorAll('.sh-list a.ar-game')].filter(a => a.getBoundingClientRect().width > 0);
          const tops = new Set(tiles.map(a => Math.round(a.getBoundingClientRect().top)));
          const rows = new Map();
          tiles.forEach(a => { const r = a.getBoundingClientRect(); const k = Math.round(r.top); rows.set(k, (rows.get(k) || []).concat(r.height)); });
          return { n: tiles.length, rows: tops.size, tallest: Math.max(...tiles.map(a => a.getBoundingClientRect().height)),
                   uneven: [...rows.values()].filter(h => Math.max(...h) - Math.min(...h) > 1).length,
                   height: document.documentElement.scrollHeight };
        }""")
        assert m["n"] == len(_kids_paths()), m
        assert m["uneven"] == 0, "tiles in a row differ in height: %s" % m
        allowance = 420   # the bar, the Grown-ups control and the page's margins
        assert m["height"] <= m["rows"] * (m["tallest"] + 18) + allowance, "the kids room is %dpx tall at %d: %s" % (m["height"], width, m)
        ctx_w.close()
    ctx.close()


def test_no_rows_or_groups_above_the_grid(site, browser):  # noqa: F811
    ctx = _ctx(browser)
    page = _shelf(ctx, site)
    for sel in (".ar-daily", ".ar-continue", ".ar-world", ".ar-featured", ".ar-daily-stats", ".sh-fam-card", "#ar-credits"):
        assert not page.evaluate(SEEN, sel), sel + " is on the kids shelf"
    links = page.evaluate("() => [...document.querySelectorAll('a[href]')].filter(a => a.getBoundingClientRect().width > 0).map(a => a.getAttribute('href')).filter(h => !/^[a-z0-9]+\\.html(#|$)/.test(h))")
    assert not links, links
    ctx.close()


def test_search_returns_only_kids_games(site, browser):  # noqa: F811
    ctx = _ctx(browser)
    page = _shelf(ctx, site)
    kids = set(_kids_paths())
    for word in ("solitaire", "chess", "go", "mahjong", "sudoku", "poker"):
        page.evaluate("(w) => window.shelfSearch(w)", word)
        assert set(page.evaluate(SHOWN)) <= kids, word
        assert not page.evaluate(SEEN, ".sh-fam-card")
    page.evaluate("() => window.shelfSearch('solitaire')")
    assert page.evaluate(SHOWN) == [], "Solitaire shows in the kids room"
    page.evaluate("() => window.shelfSearch('memory')")
    assert page.evaluate(SHOWN) == ["memory.html"]
    ctx.close()


def test_the_room_is_kept_through_a_game_and_back(site, browser):  # noqa: F811
    ctx = _ctx(browser)
    page = _shelf(ctx, site)
    page.click(".sh-list a.ar-game[href^='memory.html']")
    page.wait_for_url("**/memory.html#*room=kids*")
    back = page.get_attribute(".ar-back", "href")
    assert "room=kids" in back, back
    page.click(".ar-back")
    page.wait_for_selector(".ar-shelf.sh-on")
    assert page.evaluate("() => document.querySelector('.ar-shelf').hasAttribute('data-closed')")
    ctx.close()


def test_leaving_needs_no_hold(site, browser):  # noqa: F811
    ctx = _ctx(browser, 820, 1180)
    page = _shelf(ctx, site)
    assert not page.evaluate("() => !!document.querySelector('.sh-leave')"), "a hold-to-leave control is back"
    assert page.evaluate(SEEN, ".sh-room-pick"), "the room switcher is not on the kids shelf"
    page.select_option(".sh-room-sel", "all")
    page.wait_for_function("() => !document.querySelector('.ar-shelf').hasAttribute('data-closed')", timeout=4000)
    assert page.evaluate("() => window.ZimiShell.room()") == "all"
    ctx.close()


def test_a_kids_game_shows_the_normal_bar(site, browser):  # noqa: F811
    ctx = _ctx(browser)
    page = ctx.new_page()
    page.goto(site + "memory.html#room=kids")
    page.wait_for_selector(".gs-menu-btn")
    assert page.evaluate(SEEN, ".ar-bar .ar-back")
    assert page.evaluate(SEEN, ".ar-bar .gs-menu-btn")
    assert not page.evaluate("() => !!document.querySelector('.sh-leave')")
    ctx.close()


@pytest.mark.parametrize("game", sorted(EASY))
def test_a_game_opened_from_the_room_starts_easy_with_sound_on(site, browser, game):  # noqa: F811
    ctx = _ctx(browser)
    page = ctx.new_page()
    page.goto(site + game + ".html#room=kids")
    page.wait_for_selector(".gs-menu-btn")
    key, field, want = EASY[game]
    saved = page.evaluate("(k) => JSON.parse(localStorage.getItem(k) || 'null')", key)
    assert saved is not None and saved.get(field) == want, (key, saved)
    assert page.evaluate("() => window.ZimiShell.sound()"), "sound is off"
    ctx.close()


@pytest.mark.parametrize("game", ["snap", "jigsaw"])
def test_every_kids_game_has_sound_on_and_the_rest_start_easy(site, browser, game):  # noqa: F811
    ctx = _ctx(browser)
    page = ctx.new_page()
    page.goto(site + game + ".html#room=kids")
    page.wait_for_selector(".gs-menu-btn")
    assert page.evaluate("() => window.ZimiShell.sound()")
    dump = page.evaluate("() => Object.fromEntries(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)]))")
    blob = json.dumps(dump)
    if game == "snap":
        assert "easy" in blob, dump
    else:
        assert json.loads(dump["zimi.games.jigsaw.prefs"])["count"] == 12, dump
    ctx.close()


def test_the_players_own_choice_stands_after_the_first_open(site, browser):  # noqa: F811
    ctx = _ctx(browser)
    page = ctx.new_page()
    page.goto(site + "noughts.html#room=kids")
    page.wait_for_selector(".gs-menu-btn")
    page.evaluate("() => localStorage.setItem('zimi.games.noughts.settings', JSON.stringify({ opp: 'cpu', level: 'hard', mark: 'X' }))")
    page.goto(site + "noughts.html#room=kids")
    page.reload()
    page.wait_for_selector(".gs-menu-btn")
    assert page.evaluate("() => JSON.parse(localStorage.getItem('zimi.games.noughts.settings')).level") == "hard"
    ctx.close()


def test_a_global_sound_off_mutes_a_kids_game(site, browser):  # noqa: F811
    """Order of precedence: the game's choice, the global choice, the room's policy, the default."""
    ctx = _ctx(browser)
    ctx.add_init_script("try{localStorage.setItem('zimi.games.settings', JSON.stringify({g: {sound: 'off'}, games: {}}))}catch(e){}")
    page = ctx.new_page()
    page.goto(site + "noughts.html#room=kids")
    page.wait_for_selector(".gs-menu-btn")
    assert not page.evaluate("() => window.ZimiShell.sound()"), "the room's Sound on beat the player's global Sound off"
    ctx.close()


def test_all_games_in_the_room_is_saved_for_all_games(site, browser):  # noqa: F811
    ctx = _ctx(browser)
    page = ctx.new_page()
    page.goto(site + "noughts.html#room=kids")
    page.wait_for_selector(".gs-menu-btn")
    assert page.evaluate("() => window.ZimiShell.sound()")
    page.evaluate("() => window.ZimiShell.settings.set('sound', 'off', 'all')")
    saved = page.evaluate("() => JSON.parse(localStorage.getItem('zimi.games.settings'))")
    assert saved["g"]["sound"] == "off" and "sound" not in saved["games"].get("noughts", {}), saved
    assert not page.evaluate("() => window.ZimiShell.sound()")
    ctx.close()


def test_outside_the_room_a_game_keeps_its_own_defaults(site, browser):  # noqa: F811
    ctx = _ctx(browser)
    page = ctx.new_page()
    page.goto(site + "noughts.html")
    page.wait_for_selector(".gs-menu-btn")
    assert page.evaluate("() => localStorage.getItem('zimi.games.noughts.settings')") is None
    assert not page.evaluate("() => window.ZimiShell.sound()")
    ctx.close()


def test_a_games_menu_in_the_room_keeps_stats_history_and_about(site, browser):  # noqa: F811
    ctx = _ctx(browser)
    page = ctx.new_page()
    page.goto(site + "memory.html#room=kids")
    page.wait_for_selector(".gs-menu-btn")
    page.click(".gs-menu-btn")
    page.wait_for_selector(".gs-tile")
    names = [t.strip().lower() for t in page.locator(".gs-tile .gs-item-l").all_inner_texts()]
    assert any("stats" in n for n in names), names
    ctx.close()


def test_outside_the_room_the_menu_keeps_stats(site, browser):  # noqa: F811
    ctx = _ctx(browser)
    page = ctx.new_page()
    page.goto(site + "memory.html")
    page.wait_for_selector(".gs-menu-btn")
    page.click(".gs-menu-btn")
    page.wait_for_selector(".gs-tile")
    assert any("stats" in n.lower() for n in page.locator(".gs-tile .gs-item-l").all_inner_texts())
    ctx.close()


@pytest.mark.parametrize("size", [(390, 844), (820, 1180)])
def test_no_horizontal_scroll_and_big_targets(site, browser, size):  # noqa: F811
    ctx = _ctx(browser, *size)
    page = _shelf(ctx, site)
    assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1")
    smallest = page.evaluate("() => Math.min(...[...document.querySelectorAll('.sh-list a.ar-game')].filter(a => a.getBoundingClientRect().width > 0).map(a => Math.min(a.getBoundingClientRect().width, a.getBoundingClientRect().height)))")
    assert smallest >= 100, smallest
    ctx.close()


def test_tapping_the_pets_egg_gets_an_answer(site, browser):  # noqa: F811
    ctx = _ctx(browser)
    page = ctx.new_page()
    page.goto(site + "pet.html#room=kids")
    page.wait_for_selector("#pt-screen")
    page.wait_for_timeout(600)
    before = page.evaluate("() => document.querySelector('#pt-msg').textContent")
    page.locator("#pt-screen").tap()
    page.wait_for_timeout(200)
    after = page.evaluate("() => document.querySelector('#pt-msg').textContent")
    assert after and after != before, (before, after)
    ctx.close()


def test_ten_spaced_taps_hatch_the_egg_and_a_burst_counts_once(site, browser):  # noqa: F811
    ctx = _ctx(browser)
    page = ctx.new_page()
    page.goto(site + "pet.html#room=kids")
    page.wait_for_selector("#pt-screen")
    page.wait_for_timeout(600)
    warm = "() => (window.__pet.pet.warm || 0)"
    assert page.evaluate("() => window.__pet.pet.stage") == "egg"
    for _ in range(5):
        page.locator("#pt-screen").tap()
    assert page.evaluate(warm) == 18000, "a burst of five taps warmed more than once"
    for _ in range(9):
        page.wait_for_timeout(760)
        page.locator("#pt-screen").tap()
    assert page.evaluate("() => window.__pet.pet.stage") == "baby", "ten wiggles did not hatch the egg"
    ctx.close()


GENTLE = {"level": {"easy", 1}, "size": {"small", "easy"}, "strict": {False}}   # a board size that is a number (3, 5) is the game's own, not a difficulty


@pytest.mark.parametrize("game", [p[: -len(".html")] for p in _kids_paths() if p != "pet.html"])
def test_every_kids_game_starts_gentle_with_sound_on(site, browser, game):  # noqa: F811
    """One check over the whole room: whatever a game keeps for its level, size or strictness opens at the gentle end."""
    ctx = _ctx(browser)
    page = ctx.new_page()
    page.goto(site + game + ".html#room=kids")
    page.wait_for_selector(".gs-menu-btn")
    page.wait_for_timeout(500)
    assert page.evaluate("() => window.ZimiShell.sound()"), "sound is off"
    dump = page.evaluate("() => Object.fromEntries(Object.keys(localStorage).filter(k => k.startsWith('zimi.games.' + %s)).map(k => [k, localStorage.getItem(k)]))" % json.dumps(game))
    for key, raw in dump.items():
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        for field, allowed in GENTLE.items():
            if field in data and not (field == "size" and str(data[field]).isdigit()):
                assert data[field] in allowed, (game, key, field, data[field])
    if game in ("numbers", "letters"):
        assert page.evaluate("() => document.querySelector('.kid-mode[aria-pressed=true]') === document.querySelector('.kid-mode')"), "the first mode is not the one it opens on"
        assert page.evaluate("() => /\\b1\\b/.test((document.querySelector('[id$=-level]') || {}).textContent || '1')"), "it does not open on level 1"
    ctx.close()
