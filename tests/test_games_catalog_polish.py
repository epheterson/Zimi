"""Corners, slots, sheets and chips: the small geometry that has to be exact.

A card's index stands clear of its pips; a foundation's place is the card's size to the pixel; every game's sheet shares one
row of actions (the quiet one left, the primary wide); the shelf's chip row scrolls sideways only; Game of the day shows in both views.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_catalog_polish.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401

DESKTOP = {"width": 1100, "height": 800}
BODY_CLEAR_UNITS = 20   # of the face's 100-unit width: paper between the index row and the body's suit (a fanned strip is index and paper)


@pytest.fixture(params=[VIEW, DESKTOP], ids=["phone", "desktop"])
def page(browser, request):
    ctx = browser.new_context(viewport=request.param)
    yield ctx.new_page()
    ctx.close()


def open_solitaire(page, served):
    page.goto("%s/solitaire.html" % served)
    page.wait_for_selector(".zc-card:not(.zc-off)")
    page.wait_for_timeout(300)


def test_a_foundation_place_is_exactly_a_card(page, served):
    open_solitaire(page, served)
    box = page.evaluate("""() => {
      const card = document.querySelector('.zc-card:not(.zc-off)').getBoundingClientRect();
      return [...document.querySelectorAll('.zc-slot[data-goal]')].map(s => {
        const b = getComputedStyle(s, '::before');
        return { w: parseFloat(b.width), h: parseFloat(b.height), cw: card.width, ch: card.height, sizing: b.boxSizing };
      });
    }""")
    assert len(box) == 4
    for b in box:
        assert b["sizing"] == "border-box"
        assert abs(b["w"] - b["cw"]) < 0.01 and abs(b["h"] - b["ch"]) < 0.01, b


def test_the_stock_and_waste_have_air(page, served):
    open_solitaire(page, served)
    # A phone has the top row (foundations left, waste then stock right) over the columns; a wide table has stock over waste in a
    # column left of the columns. Either way the stock and waste stand apart, and the columns clear the piles beside or above them.
    r = page.evaluate("""() => {
      const q = p => document.querySelector('[data-pile=' + p + ']').getBoundingClientRect();
      const card = document.querySelector('.zc-card:not(.zc-off)').getBoundingClientRect();
      const t0 = q('t0'), stock = q('stock'), waste = q('waste'), wide = Math.abs(stock.left - waste.left) < 1;
      return wide ? { wide, below: t0.left - (stock.left + card.width), between: waste.top - (stock.top + card.height), cw: card.width }
                  : { wide, below: t0.top - (stock.top + card.height), between: stock.left - waste.right, cw: card.width };
    }""")
    assert r["below"] >= r["cw"] * (0.1 if r["wide"] else 0.25), r   # the columns start a quarter of a card under the top row (beside: a tenth)
    assert r["between"] >= r["cw"] * 0.1, r


def test_the_new_game_sheet_has_one_row_of_actions(page, served):
    open_solitaire(page, served)
    page.get_by_role("button", name="Menu").first.click()
    page.locator(".gs-newgame").click()
    cancel = page.locator(".gs-actions button", has_text="Cancel").bounding_box()
    start = page.locator(".gs-actions button", has_text="Start").bounding_box()
    assert abs(cancel["y"] - start["y"]) < 1 and abs(cancel["height"] - start["height"]) < 1   # one row
    assert cancel["x"] < start["x"] and start["width"] > cancel["width"]   # the quiet one first, the primary wide


def test_a_card_body_stands_clear_of_its_index(page, served):
    open_solitaire(page, served)
    worst = page.evaluate("""() => {
      const Z = window.ZimiCards, host = document.createElement('div');
      host.style.cssText = 'position:fixed;left:0;top:0;z-index:99;display:flex;flex-wrap:wrap;gap:8px;width:900px';
      document.body.appendChild(host);
      let worst = 1e9;
      for (let s = 0; s < 4; s++) for (let r = 1; r <= 10; r++) {
        const id = Z.make(r, s), d = document.createElement('div');
        d.className = 'zc-card'; d.style.cssText = 'position:relative;--cw:100px;width:100px;height:140px';
        d.innerHTML = '<div class="zc-face">' + Z.faceMarkup(id) + '</div>'; host.appendChild(d);
        const ix = d.querySelector('.zc-ix-row').getBoundingClientRect(), body = d.querySelector('.zc-body').getBoundingClientRect(), box = d.getBoundingClientRect();
        worst = Math.min(worst, (body.top - ix.bottom) / box.width * 100);
      }
      host.remove();
      return worst;
    }""")
    assert worst >= BODY_CLEAR_UNITS, worst


@pytest.mark.parametrize("view", ["lobby", "index"])
def test_the_chip_row_scrolls_sideways_only(browser, served, view):
    ctx = browser.new_context(viewport=VIEW)
    page = ctx.new_page()
    page.add_init_script("try{localStorage.setItem('zimi.games.view','%s')}catch(e){}" % view)
    page.goto("%s/index.html" % served)
    page.wait_for_selector(".sh-nav .sh-chip")
    nav = page.evaluate("""() => { const n = document.querySelector('.sh-nav'), c = getComputedStyle(n);
      return { y: c.overflowY, x: c.overflowX, touch: c.touchAction, sh: n.scrollHeight, ch: n.clientHeight }; }""")
    assert nav["y"] == "hidden" and nav["x"] in ("auto", "scroll") and nav["touch"] == "pan-x", nav
    assert nav["sh"] <= nav["ch"], nav   # nothing to scroll vertically
    chip = page.evaluate("""() => { const c = getComputedStyle(document.querySelector('.sh-chip')); return { h: c.height, r: c.borderRadius, fs: c.fontSize }; }""")
    assert chip["h"] == "28px" and chip["fs"] == "12px", chip   # the Library Manager's pill
    ctx.close()


@pytest.mark.parametrize("view", ["lobby", "index"])
def test_inside_zimi_on_a_phone_the_chips_keep_their_row(browser, served, view):
    """In Zimi the order and view controls share the chips' row; on a phone they
    must leave the chips most of it (the header's own rule once took it all)."""
    ctx = browser.new_context(viewport=VIEW)
    page = ctx.new_page()
    page.add_init_script("try{localStorage.setItem('zimi.games.view','%s')}catch(e){}" % view)
    page.set_content('<style>body{margin:0}iframe{border:0;width:100vw;height:100vh}</style><iframe src="%s/index.html"></iframe>' % served)
    frame = page.frame_locator("iframe")
    frame.locator(".sh-bar .sh-nav .sh-chip").first.wait_for()
    f = page.frames[1]
    w = f.evaluate("""() => { const bar = document.querySelector('.sh-bar'), nav = bar.querySelector('.sh-nav');
      return { bar: bar.getBoundingClientRect().width, nav: nav.getBoundingClientRect().width,
               inBar: !!bar.querySelector('.sh-tools') }; }""")
    assert w["inBar"], w
    assert w["nav"] >= w["bar"] * 0.6, w
    ctx.close()


def test_the_daily_row_with_the_day_s_game_shows_on_all_and_steps_aside_for_a_section(browser, served):
    """Eric 2026-11-05: the Daily row only leads the unfiltered shelf; a chosen section shows its own games first."""
    ctx = browser.new_context(viewport=VIEW)
    page = ctx.new_page()
    page.add_init_script("try{localStorage.setItem('zimi.games.view','index')}catch(e){}")
    page.goto("%s/index.html" % served)
    page.wait_for_selector(".ar-daily .ar-feature", state="attached")
    page.locator(".sh-nav .sh-chip:visible").nth(0).click()   # All types
    page.wait_for_timeout(150)
    assert page.locator(".ar-daily .ar-feature").is_visible()
    page.locator(".sh-nav .sh-chip:visible").nth(1).click()
    page.wait_for_timeout(150)
    assert page.locator(".ar-daily").is_hidden()
    ctx.close()


@pytest.mark.parametrize("width", [375, 390])
@pytest.mark.parametrize("view", ["lobby", "index"])
def test_the_shelf_title_is_never_covered(browser, served, width, view):
    ctx = browser.new_context(viewport={"width": width, "height": 800})
    page = ctx.new_page()
    page.add_init_script("try{localStorage.setItem('zimi.games.view','%s')}catch(e){}" % view)
    page.goto("%s/index.html" % served)
    page.wait_for_selector(".ar-brand span")
    r = page.evaluate("""() => { const t = document.querySelector('.ar-brand span'), b = t.getBoundingClientRect();
      return [...document.querySelectorAll('.sh-tools > *, .sh-search')].filter(e => e.offsetParent).map(e => e.getBoundingClientRect())
        .filter(q => q.width && q.left < b.right && q.right > b.left && q.top < b.bottom && q.bottom > b.top).length + (t.scrollWidth > t.clientWidth ? 1 : 0); }""")
    assert r == 0
    ctx.close()


def test_the_custom_choice_is_short(page, served):
    page.goto("%s/puzzles/loopy.html#lang=de" % served)
    page.wait_for_selector(".ar-bar .ar-btn")
    page.wait_for_function("() => document.querySelectorAll('#gametype input[name=preset]').length > 0")
    page.locator(".ar-bar .ar-btn").filter(has_text="Men").first.click()
    page.locator(".gs-newgame").click()
    clipped = page.evaluate("() => [...document.querySelectorAll('.gs-options .gs-seg button')].filter(b => b.scrollWidth > b.clientWidth + 1).map(b => b.textContent)")
    assert clipped == []
    assert "Eigene" in page.locator(".pz-types .gs-seg button").all_text_contents()


# ---- from test_games_thumbs.py ----
# The shelf art and the thumbnails Zimi's Discover card loads are well-formed SVG, and everything they point at exists.
#
# A thumbnail is a standalone file: if it `<use>`s a symbol it does not define, or leaves a tag open, it draws nothing (an empty
# box on Zimi's Home). The shelf's tiles are inline in index.html and share its hidden sprite.
#
# Run: python3 -m pytest tests/test_games_thumbs.py -q
import glob
import os
import re
import xml.etree.ElementTree as ET

GAMES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games")
_REF = re.compile(r"""(?:href="#|url\(#)([\w-]+)""")
_ID = re.compile(r"""\bid="([\w-]+)\"""")


def _problems(svg, shared=frozenset()):
    try:
        ET.fromstring(svg)
    except ET.ParseError as e:
        return ["not well-formed: " + str(e)]
    defined = set(_ID.findall(svg)) | set(shared)
    return ["points at #" + ref + " which nothing defines" for ref in sorted(set(_REF.findall(svg)) - defined)]


def test_every_thumbnail_is_a_complete_svg():
    bad = {}
    paths = sorted(glob.glob(os.path.join(GAMES, "thumbs", "**", "*.svg"), recursive=True))
    assert paths, "no thumbnails found"
    for path in paths:
        with open(path, encoding="utf-8") as f:
            problems = _problems(f.read())
        if problems:
            bad[os.path.basename(path)] = problems
    assert not bad, bad


def test_every_shelf_tile_is_balanced_and_points_at_the_sprite():
    with open(os.path.join(GAMES, "index.html"), encoding="utf-8") as f:
        html = f.read()
    sprite = re.search(r"<!-- zimi-shelf:sprite -->(.*?)<!-- /zimi-shelf:sprite -->", html, re.S)
    shared = set(_ID.findall(sprite.group(1))) if sprite else set()
    bad = {}
    tiles = list(re.finditer(r'<a class="ar-game" href="((?:puzzles/)?[a-z0-9]+)\.html">\s*(<svg class="ar-game-art".*?</svg>)\s*<span class="ar-game-text">', html, re.S))
    for m in tiles:
        art = m.group(2).replace("<svg class=", '<svg xmlns="http://www.w3.org/2000/svg" class=', 1)
        problems = _problems(art, shared)
        if problems:
            bad[m.group(1)] = problems
    assert not bad, bad
    # And the pattern above really found the tiles: a broken tile that the pattern skipped would pass unseen.
    assert len(tiles) == len(re.findall(r'<a class="ar-game" href="', html))
