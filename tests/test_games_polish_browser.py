"""Games polish: games are found by the names people know them by, the footer's link mark stays on its line, Echo leaves nothing
selected and shares a short line, and Jigsaw's win does not cover the picture's credit.

The pages are served straight from the source folder (the committed games ZIM is rebuilt on its own schedule).

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_polish_browser.py -p no:randomly -v
"""

import functools
import json
import re
import os
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
GAMES = os.path.join(ROOT, "zimi", "builtin", "games")
STATIC = os.path.join(ROOT, "zimi", "static")
DAY = "2026-11-25"


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def site():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=GAMES))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/" % httpd.server_address[1]
    httpd.shutdown()


@pytest.fixture(scope="module")
def browser():
    pytest.importorskip("playwright")
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        b = pw.chromium.launch()
        yield b
        b.close()


def _page(browser, width=390, height=844, **kw):
    ctx = browser.new_context(viewport={"width": width, "height": height}, **kw)
    return ctx.new_page()


# ── the names people know a game by ──


def test_each_aka_is_in_every_language_and_the_zimi_search_finds_by_it(monkeypatch):
    from zimi import gamelinks

    for lang in ("ar", "de", "en", "es", "fr", "he", "hi", "pt", "ru", "zh"):
        with open(os.path.join(GAMES, "text", lang + ".json"), encoding="utf-8") as f:
            t = json.load(f)
        assert t["game.echo.aka"], lang
        assert "{names}" in t["shell.about.like"], lang

    def read(rel):
        p = os.path.join(GAMES, rel)
        return open(p, encoding="utf-8").read() if os.path.isfile(p) else None

    monkeypatch.setattr(gamelinks, "_games_file", read)
    monkeypatch.setattr(gamelinks, "games_here", lambda: True)
    monkeypatch.setattr(gamelinks, "_shelf", None)
    monkeypatch.setattr(gamelinks, "_shelf_text", {})
    by = {g["p"]: g["h"].lower() for g in gamelinks.search_index("en")}
    assert "simon" in by["echo.html"] and "wordle" in by["fiveletters.html"]
    assert "simon" not in by["fiveletters.html"]


# ── "Like Simon": the names, on the card and in About, linked when the library has the article ──

LANGS = ("ar", "de", "en", "es", "fr", "he", "hi", "pt", "ru", "zh")


def _texts():
    out = {}
    for lang in LANGS:
        with open(os.path.join(GAMES, "text", lang + ".json"), encoding="utf-8") as f:
            out[lang] = json.load(f)
    return out


def test_every_game_with_other_names_has_them_in_all_ten_languages_and_search_keeps_every_name():
    from zimi import gamelinks

    texts = _texts()
    keys = {lang: {k for k in t if k.endswith(".aka")} for lang, t in texts.items()}
    assert len(keys["en"]) >= 80, len(keys["en"])
    for lang in LANGS:
        assert keys[lang] == keys["en"], (lang, keys[lang] ^ keys["en"])
    # a name that links says which article; only the English file names the Q-IDs the server resolves
    qids = {q for k in keys["en"] for q in re.findall(r"\|(Q\d+)", texts["en"][k])}
    assert len(qids) >= 60, len(qids)
    for lang in LANGS[:]:
        for k in keys[lang]:
            for q in re.findall(r"\|(Q\d+)", texts[lang][k]):
                assert q in texts["en"][k], (lang, k, q)
    assert gamelinks.known_names("Simon|Q813197, Genius") == "Simon, Genius"


def test_the_card_says_like_and_about_links_each_name_the_library_has(browser, site):
    pg = _page(browser)
    held = {"Q575620": [{"zim": "wikipedia_en", "lang": "en", "path": "Oware"}]}   # Oware's article is in this library, Kalah's is not
    pg.route("**/games-links", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"games": {}, "articles": held})))
    pg.goto(site + "index.html#lang=en")
    pg.wait_for_selector("a.ar-game[href='mancala.html'] .gs-like", state="attached", timeout=15000)
    card = pg.evaluate("() => document.querySelector('a.ar-game[href=\"mancala.html\"] .gs-like').textContent")
    assert card == "Like Oware, Kalah", card   # two on a card, the third in About
    # a tile is one link: the names on it are text
    assert pg.evaluate("() => document.querySelectorAll('a.ar-game .gs-like a').length") == 0
    pg.evaluate("""() => { var b = document.createElement('div'); b.id = 'probe'; document.body.appendChild(b);
      ZimiShell.aboutInto(b, { path: 'mancala.html', title: 'Mancala', blurb: 'x' }, ''); }""")
    pg.wait_for_selector("#probe .gs-aka a.gs-like-name", timeout=5000)
    line = pg.evaluate("""() => { var p = document.querySelector('#probe .gs-aka');
      return { text: p.textContent, linked: [...p.querySelectorAll('a')].map(a => [a.textContent, a.getAttribute('href')]),
               plain: [...p.querySelectorAll('span.gs-like-name')].map(s => s.textContent) }; }""")
    assert line["text"] == "Like Oware, Kalah, Bao", line
    assert [x[0] for x in line["linked"]] == ["Oware"] and line["linked"][0][1].endswith("about.html#qid=Q575620"), line
    assert line["plain"] == ["Kalah", "Bao"], line
    pg.close()


def test_about_names_stay_plain_text_with_no_library_and_follow_the_language(browser, site):
    pg = _page(browser)
    pg.route("**/games-links", lambda r: r.fulfill(status=404, body="{}"))
    pg.goto(site + "index.html#lang=es")
    pg.wait_for_selector("a.ar-game[href='echo.html'] .gs-like", state="attached", timeout=15000)
    assert pg.evaluate("() => document.querySelector('a.ar-game[href=\"echo.html\"] .gs-like').textContent") == "Como Simón dice"
    pg.evaluate("""() => { var b = document.createElement('div'); b.id = 'probe'; document.body.appendChild(b);
      ZimiShell.aboutInto(b, { path: 'echo.html', title: 'Eco', blurb: 'x' }, ''); }""")
    pg.wait_for_selector("#probe .gs-aka", timeout=5000)
    pg.wait_for_timeout(300)
    assert pg.evaluate("() => document.querySelectorAll('#probe .gs-aka a').length") == 0
    assert pg.evaluate("() => document.querySelector('#probe .gs-aka').textContent") == "Como Simón dice"
    pg.close()


def test_a_games_own_name_is_not_shown_as_something_it_is_like(browser, site):
    pg = _page(browser)
    pg.goto(site + "index.html#lang=es")
    pg.wait_for_selector("a.ar-game[href='checkers.html']", state="attached", timeout=15000)
    pg.wait_for_timeout(500)
    # In Spanish the table says "Damas" for draughts, which is that game's own name there (Damas internacionales is not it, but
    # the Spanish title of Checkers is): a name equal to the card's own title is dropped, the rest stay
    got = pg.evaluate("""() => ['checkers', 'draughts'].map(s => { var a = document.querySelector('a.ar-game[href="' + s + '.html"]'), l = a.querySelector('.gs-like');
      return [a.querySelector('strong').textContent, l ? l.textContent : '']; })""")
    for title, like in got:
        assert title.lower() not in [n.strip().lower() for n in like.replace("Como", "", 1).split(",")], got
    pg.close()


def test_the_shelf_search_finds_echo_by_simon(browser, site):
    pg = _page(browser)
    pg.goto(site + "index.html")
    pg.wait_for_selector("a.ar-game", state="attached")
    pg.wait_for_function("() => document.querySelector('a.ar-game[href=\"echo.html\"][data-aka]')", timeout=15000)
    box = pg.locator(".sh-search input")
    box.fill("simon")
    pg.wait_for_timeout(300)
    shown = pg.evaluate("() => [...document.querySelectorAll('a.ar-game')].filter(a => !a.hidden && a.offsetParent).map(a => a.getAttribute('href'))")
    assert "echo.html" in shown, shown
    assert len(shown) <= 3, shown
    pg.close()


# ── the footer's link mark ──


def test_the_footers_link_mark_follows_the_word_and_its_touch_area_is_not_the_mark(browser):
    """Zimi's reader draws a link's arrow in ::after; the footer's 44px touch area is ::before, so the arrow stays after the word."""
    css = open(os.path.join(STATIC, "zimifooter.css"), encoding="utf-8").read()
    arrow = 'a.zimi-ext:not(.zimi-ext-bare)::after{content:"";display:inline-block;width:.68em;height:.68em;margin-inline-start:.22em;background:currentColor}'
    pg = _page(browser, height=600)
    pg.set_content("<style>%s%s</style><footer class=footer>Zimi 1 &middot; Powered by <a class=zimi-ext href='#'>Kiwix</a></footer>" % (css, arrow))
    got = pg.evaluate("""() => { const a = document.querySelector('.footer a'), s = getComputedStyle(a, '::after'), b = getComputedStyle(a, '::before');
      return { after: s.position, before: b.position }; }""")
    pg.close()
    assert got["after"] != "absolute", got
    assert got["before"] == "absolute", got


# ── Echo ──


def _lose_echo_after_one_round(pg):
    pg.wait_for_function("() => window.__echo")
    pg.wait_for_timeout(400)
    pg.mouse.click(200, 300)   # any tap starts it
    pg.wait_for_function("() => window.__echo.status === 'input'", timeout=15000)
    first = pg.evaluate("window.__echo.g.seq[0]")
    pg.click(".ec-pad[data-c='%d']" % first)   # round one right: the sequence grows to two
    pg.wait_for_function("() => window.__echo.status === 'input' && window.__echo.g.seq.length === 2", timeout=15000)
    wrong = (pg.evaluate("window.__echo.g.seq[0]") + 1) % 4
    pg.click(".ec-pad[data-c='%d']" % wrong)
    pg.wait_for_function("() => window.__echo.status === 'over'", timeout=15000)


def test_echo_leaves_no_pad_selected_after_a_round_and_shares_a_short_line(browser, site):
    pg = _page(browser, width=1000, height=800)
    pg.add_init_script("window.__copied = null; try { Object.defineProperty(navigator, 'clipboard', { value: { writeText: t => { window.__copied = t; return Promise.resolve(); } }, configurable: true }); } catch (e) {}")
    pg.goto(site + "echo.html?daily=" + DAY)
    _lose_echo_after_one_round(pg)
    pg.wait_for_selector(".gs-share", timeout=10000)
    state = pg.evaluate("() => [document.activeElement && document.activeElement.classList.contains('ec-pad'), [...document.querySelectorAll('.ec-pad')].map(p => p.className)]")
    assert state[0] is False and all(c == "ec-pad" for c in state[1]), state
    pg.click(".gs-share")
    pg.wait_for_function("() => window.__copied", timeout=5000)
    lines = pg.evaluate("window.__copied").split("\n")
    assert lines[0] == "ZimiGames daily · Echo · " + DAY, lines
    assert lines[-1] == "Length 1" and "Best" not in "\n".join(lines), lines
    assert all(ch in "\U0001F7E5\U0001F7E6\U0001F7E9\U0001F7E8" for ch in "".join(lines[1:-1])), lines
    pg.close()


def test_a_tap_on_a_pad_does_not_leave_it_focused(browser, site):
    pg = _page(browser, width=1000, height=800)
    pg.goto(site + "echo.html")
    pg.wait_for_function("() => window.__echo")
    pg.wait_for_timeout(400)
    pg.mouse.click(200, 300)
    pg.wait_for_function("() => window.__echo.status === 'input'", timeout=15000)
    pg.click(".ec-pad[data-c='%d']" % pg.evaluate("window.__echo.g.seq[0]"))
    assert pg.evaluate("() => document.activeElement && document.activeElement.classList.contains('ec-pad')") is False
    pg.close()


# ── Jigsaw ──


def test_jigsaw_win_leaves_the_credit_readable(browser, site):
    pg = _page(browser, width=390, height=640, has_touch=True, is_mobile=True)
    pg.goto(site + "jigsaw.html")
    pg.wait_for_function("() => window.__jig && window.__jig.puzzle", timeout=20000)
    pg.evaluate("() => { const j = window.__jig; j.puzzle.pieces.forEach(p => { if (!p.locked) j.lock(p); }); }")
    pg.wait_for_selector(".ar-sheet-card", timeout=15000)
    pg.wait_for_timeout(500)
    got = pg.evaluate("""() => {
      const card = document.querySelector('.ar-sheet-card').getBoundingClientRect();
      const seen = [...document.querySelectorAll('.jg-credit')].filter(e => getComputedStyle(e).visibility !== 'hidden').map(e => ({ end: e.classList.contains('jg-credit-end'), r: e.getBoundingClientRect(), text: e.textContent }));
      return { card: [card.top, card.bottom], seen: seen.map(s => ({ end: s.end, top: s.r.top, bottom: s.r.bottom, text: s.text })) };
    }""")
    assert got["seen"], got
    for s in got["seen"]:
        assert s["bottom"] <= got["card"][0] or s["top"] >= got["card"][1] or s["end"], ("the credit sits under the sheet", got)
        assert s["text"].startswith("Picture:"), got
    assert any(s["end"] for s in got["seen"]), "the credit is in the sheet"
    # Closing the sheet brings the page's own credit back.
    pg.click(".ar-sheet-card >> text=Close")
    pg.wait_for_timeout(400)
    assert pg.evaluate("() => getComputedStyle(document.querySelector('.jg-credit:not(.jg-credit-end)')).visibility") == "visible"
    pg.close()
