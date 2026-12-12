"""Four leftovers of the games' phone pass (390 x 844, touch, an iPhone's user agent).

- Golf, TriPeaks, Pyramid and Accordion put their tableau in the middle of the felt, not hugging the bar with the felt empty under it;
- Backgammon's point numbers can be read on the wood they are painted on, in both themes;
- Code Breaker's empty slots show where a peg goes (the row being filled reads as the active one), in both themes;
- a card table's count chip sits beside the opponent's cards, never on them.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_leftovers_phone_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import game_ready, settled, shell_ready  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401
from tests.phonekit import IPHONE_UA, phone_args  # noqa: E402

EVEN_PX = 40          # how far the felt over and under a centred tableau may differ
TEXT_CONTRAST = 4.5   # WCAG AA for text
EDGE_CONTRAST = 3.0   # WCAG for the edge of a control

# Contrast of two colours as the page paints them: a page function to inject once.
CONTRAST = """
const toRgb = s => { const c = document.createElement('canvas').getContext('2d'); c.fillStyle = '#000'; c.fillStyle = s; c.fillRect(0, 0, 1, 1);
  const d = c.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
const over = (top, under) => { const a = top[3]; return [0, 1, 2].map(i => top[i] * a + under[i] * (1 - a)).concat([1]); };
const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
// What is painted behind an element: its own and its ancestors' backgrounds, composited from the page's root down.
const behind = (el, skipSelf) => { const chain = []; for (let e = skipSelf ? el.parentElement : el; e; e = e.parentElement) chain.unshift(toRgb(getComputedStyle(e).backgroundColor));
  let base = [255, 255, 255, 1]; chain.forEach(c => { if (c[3] > 0) base = over(c, base); }); return base; };
"""


@pytest.fixture()
def phone(browser, served):
    ctxs = []

    def open_game(name, scheme="light", query=""):
        ctx = browser.new_context(**phone_args(user_agent=IPHONE_UA, device_scale_factor=2, color_scheme=scheme))
        ctxs.append(ctx)
        page = ctx.new_page()
        page.goto("%s/%s.html%s" % (served, name, query))
        shell_ready(page)
        settled(page, "JSON.stringify([...document.querySelectorAll('.zc-card,.zc-slot')].map(e => Math.round(e.getBoundingClientRect().top)))", quiet=20)
        return page

    yield open_game
    for c in ctxs:
        c.close()


# ── 1. The four solitaires sit in the middle of the felt ───────────────────────
# What is centred: every card and pile of the layout (stock and waste row included), as one block. The felt over it is the space
# between the top of the table and the block; the felt under it is the space between the block and the foot (the table's bottom).
BLOCK = """() => {
  const table = document.getElementById('zc-table'), t = table.getBoundingClientRect(), s = getComputedStyle(table);
  const rs = [...document.querySelectorAll('.zc-card:not(.zc-off)')].map(e => e.getBoundingClientRect()).filter(r => r.width > 1 && r.height > 1);
  const top = Math.min(...rs.map(r => r.top)), bottom = Math.max(...rs.map(r => r.bottom));
  return { over: Math.round(top - t.top - parseFloat(s.paddingTop)), under: Math.round(t.bottom - parseFloat(s.paddingBottom) - bottom), tall: Math.round(bottom - top) };
}"""


@pytest.mark.parametrize("name", ["golf", "tripeaks", "pyramid", "accordion"])
def test_a_short_solitaire_sits_in_the_middle_of_the_felt(phone, name):
    page = phone(name)
    game_ready(page)
    m = page.evaluate(BLOCK)
    assert m["tall"] > 100, "%s: nothing laid out %s" % (name, m)
    assert abs(m["over"] - m["under"]) <= EVEN_PX, "%s: the felt over and under the tableau is uneven %s" % (name, m)


# ── 2. Backgammon's point numbers ──────────────────────────────────────────────
POINT_NUMBERS = CONTRAST + """() => {
  const tris = [...document.querySelectorAll('.bk-tri')].map(e => ({ r: e.getBoundingClientRect(), fill: toRgb(getComputedStyle(e).fill) }));
  return [...document.querySelectorAll('.bk-pn')].map(e => { const r = e.getBoundingClientRect(), cx = (r.left + r.right) / 2, cy = (r.top + r.bottom) / 2;
    const tri = tris.find(t => cx >= t.r.left && cx <= t.r.right && cy >= t.r.top && cy <= t.r.bottom);
    return { text: e.textContent, ratio: tri ? ratio(toRgb(getComputedStyle(e).fill), tri.fill) : 0 }; });
}"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_backgammon_point_numbers_can_be_read(phone, scheme):
    page = phone("backgammon", scheme, "?theme=" + scheme)
    game_ready(page)
    rows = page.evaluate(POINT_NUMBERS)
    assert len(rows) == 24, "the point numbers are not found: %s" % rows
    worst = min(rows, key=lambda r: r["ratio"])
    assert worst["ratio"] >= TEXT_CONTRAST, "%s: point %s reads %.2f:1 on its wood" % (scheme, worst["text"], worst["ratio"])


# ── 3. Code Breaker's empty slots ──────────────────────────────────────────────
EMPTY_SLOTS = CONTRAST + """() => {
  const empty = [...document.querySelectorAll('.cb-row .pl-peg:not([data-c])')].filter(e => e.getBoundingClientRect().width > 1);
  return empty.map(e => { const s = getComputedStyle(e), row = behind(e, true), fill = over(toRgb(s.backgroundColor), row);
    const edge = parseFloat(s.borderTopWidth) > 0 && s.borderTopStyle !== 'none' ? ratio(over(toRgb(s.borderTopColor), fill), row) : 1;
    return { edge: Math.max(edge, ratio(fill, row)), now: e.closest('.cb-row').classList.contains('cb-now') }; });
}"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_code_breakers_empty_slots_show_where_a_peg_goes(phone, scheme):
    page = phone("codebreaker", scheme, "?theme=" + scheme)
    game_ready(page)
    slots = page.evaluate(EMPTY_SLOTS)
    assert slots and any(s["now"] for s in slots), "no empty slot found: %s" % slots
    worst = min(slots, key=lambda s: s["edge"])
    assert worst["edge"] >= EDGE_CONTRAST, "%s: an empty slot's edge is %.2f:1 against its row (%s)" % (scheme, worst["edge"], worst)


# ── 4. A count chip sits beside the cards, not on them ─────────────────────────
FANNED_HANDS = "crazyeights"   # deals five cards to each opponent, which stay fanned: a chip shows only once a hand grows to six
CHIPS = """() => {
  const t = document.getElementById('zc-table').getBoundingClientRect();
  const box = e => { const r = e.getBoundingClientRect(); return { l: r.left, r: r.right, t: r.top, b: r.bottom }; };
  const cards = [...document.querySelectorAll('.zc-card')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1 && getComputedStyle(e).visibility !== 'hidden' && !e.classList.contains('zc-off'); }).map(box);
  const chips = [...document.querySelectorAll('.ct-count')].map(box);
  const hit = (a, b) => a.l < b.r - 0.5 && b.l < a.r - 0.5 && a.t < b.b - 0.5 && b.t < a.b - 0.5;
  return { chips: chips.length, onCards: chips.filter(c => cards.some(k => hit(c, k))).length,
           outside: chips.filter(c => c.l < t.left - 0.5 || c.r > t.right + 0.5 || c.t < t.top - 0.5 || c.b > t.bottom + 0.5).length, table: [t.width, t.height] };
}"""


# A chip is on the table only while a hand is long enough to be shown as one back (Durak's opponent attacks within a second of the
# deal and its hand of six is five, fanned, with no chip). So the chips are judged in the page, the moment they and the cards have
# stood still for a few frames: waiting first and measuring in a second call raced that first play.
CHIPS_QUIET_FRAMES = 6
STILL_CHIPS = """([chips, quiet]) => {
  const m = (0, eval)('(' + chips + ')')(), w = window;
  const at = JSON.stringify([...document.querySelectorAll('.ct-count, .zc-card')].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top]; }));
  if (m.chips && at === w.__chipsAt) w.__chipsRun += 1; else { w.__chipsAt = at; w.__chipsRun = 0; }
  return w.__chipsRun >= quiet ? m : false;
}"""


@pytest.mark.parametrize("name", ["hearts", "cheat", "spades", "crazyeights", "durak", "gin"])
def test_a_count_chip_sits_beside_the_cards(phone, name):
    page = phone(name)
    game_ready(page)
    if name == FANNED_HANDS:
        settled(page, "JSON.stringify([...document.querySelectorAll('.ct-count, .zc-card')].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top]; }))", quiet=20)
        m = page.evaluate(CHIPS)
    else:
        m = page.wait_for_function(STILL_CHIPS, arg=[CHIPS, CHIPS_QUIET_FRAMES], polling="raf").json_value()
    assert m["chips"] >= (0 if name == FANNED_HANDS else 1), "%s: no count chip to judge %s" % (name, m)
    assert m["onCards"] == 0, "%s: %s count chip(s) sit on cards %s" % (name, m["onCards"], m)
    assert m["outside"] == 0, "%s: %s count chip(s) leave the table %s" % (name, m["outside"], m)
