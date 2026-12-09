"""The 3D view's search sheet is three plain tabs, each one outcome, and no name in it is ever cut.

Masses are bodies to fly to, Missions the craft sent to them, Moments the missions to ride, the launches and the eclipses. A tap does the one
thing its tab promises. A name wraps to as many lines as it needs, in the grid, the list, Missions and the search answers.

Run: pytest tests/test_almanac_sheet_regroup_browser.py -v
"""

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from tests.kit_almanac_places_browser import GL_ARGS, library  # noqa: E402,F401
from tests.kit_almanac_go_sheet_browser import LANDSCAPE, PORTRAIT, _open  # noqa: E402

DESKTOP = {"width": 1280, "height": 900}

# Every element in the sheet that carries a name, and whether the browser cuts it.
CUT_NAMES = """() => {
  var cut = [];
  var sheet = document.querySelector('#ae-go');
  Array.from(sheet.querySelectorAll('.ae-go-row, .ae-sent-pick')).forEach(function (row) {
    Array.from(row.querySelectorAll('span:not(.ae-go-thumb):not(.ae-go-mark), b, small')).forEach(function (n) {
      if (n.closest('.ae-go-thumb') || !n.textContent.trim()) return;
      var cs = getComputedStyle(n), r = [];
      if (n.scrollWidth > n.clientWidth + 1) r.push('wider');
      if (n.scrollHeight > n.clientHeight + 1) r.push('taller');
      if (cs.textOverflow === 'ellipsis') r.push('ellipsis');
      if (cs.webkitLineClamp && cs.webkitLineClamp !== 'none') r.push('clamp');
      if (r.length) cut.push(n.textContent.trim().slice(0, 40) + ' ' + r.join(','));
    });
  });
  return cut;
}"""

# The sheet's rows in document order: [kind of node, text or key].
SEQUENCE = """() => {
  var host = document.querySelector('#ae-go-groups'), out = [];
  Array.from(host.querySelectorAll('h4.ae-go-sec, h4[data-g], [data-ae-go]')).forEach(function (n) {
    if (n.tagName === 'H4') out.push(['h', n.textContent.trim(), n.className]);
    else out.push(['k', n.getAttribute('data-ae-go'), (n.querySelector('.ae-go-mark') || {}).dataset ? n.querySelector('.ae-go-mark').dataset.mark : '']);
  });
  return out;
}"""


def _sheet(pw, base, view, mode, scheme="light"):
    br = pw.chromium.launch(args=GL_ARGS)
    ctx, pg, errors = _open(br, base, view, scheme)
    pg.evaluate("v => localStorage.setItem('zimi_go_view', v)", mode)
    pg.click("#ae-find")
    pg.wait_for_selector("#ae-go", state="visible")
    pg.wait_for_function("() => !!_aeLm && !!_aeTracks", timeout=60_000)
    pg.wait_for_timeout(800)
    pg.evaluate("_aeGoRender()")
    return br, pg, errors


@pytest.mark.parametrize("mode", ["grid", "list"])
def test_each_tab_is_one_kind_of_thing(library, mode):
    """Masses are bodies to fly to, Missions are the craft sent to them (one tile or row each), Moments are the missions to ride, the launches and the eclipses."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, errors = _sheet(pw, library, PORTRAIT, mode)
        try:
            kinds = {}
            for tab in ("masses", "missions", "moments"):
                pg.click("[data-ae-tab=%s]" % tab)
                if tab == "moments":
                    pg.wait_for_selector("#ae-go-groups .alm-mom-row[data-launch]", timeout=60_000)
                if tab == "missions":
                    pg.wait_for_selector("#ae-go-groups .ae-sent-row, #ae-go-groups .ae-sent-tile", timeout=60_000)
                seq = pg.evaluate(SEQUENCE)
                kinds[tab] = {s[1].split(":")[0] if ":" in s[1] else "body" for s in seq if s[0] == "k"}
            assert kinds["masses"] == {"body"}, kinds
            assert kinds["missions"] == {"sent"}, kinds
            assert kinds["moments"] == {"ms", "pad"}, kinds   # (the launches and eclipses are rows of the Moments file's own, with their own buttons)
            assert not errors, errors
        finally:
            br.close()


# A tile or row that wraps its name stands on the one below it: no two rows of a list overlap, and no name breaks inside a word.
OVERLAPS = """() => {
  var bad = [];
  Array.from(document.querySelectorAll('#ae-go .ae-go-list, #ae-go .ae-sent-tiles')).forEach(function (l) {
    var rs = Array.from(l.children).filter(function (c) { return c.classList.contains('ae-go-row'); }).map(function (c) { return [c, c.getBoundingClientRect()]; });
    for (var i = 0; i < rs.length; i++) for (var j = i + 1; j < rs.length; j++) {
      var a = rs[i][1], b = rs[j][1];
      if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) bad.push(rs[i][0].textContent.trim() + ' / ' + rs[j][0].textContent.trim());
    }
  });
  Array.from(document.querySelectorAll('#ae-go .ae-go-row span:not(.ae-go-thumb):not(.ae-go-mark)')).forEach(function (n) {
    if (n.closest('.ae-go-thumb') || n.children.length) return;
    var words = n.textContent.trim().split(/\\s+|(?<=[\\/\\u2013-])/).filter(Boolean), probe = document.createElement('span');
    probe.style.cssText = 'position:absolute;visibility:hidden;white-space:nowrap;font:' + getComputedStyle(n).font;
    document.body.appendChild(probe);
    // (a piece wider than its box may only break where it hyphenates, never mid-letter; a slash or dash is where a name may wrap, so 67P/Churyumov-Gerasimenko is judged by its pieces)
    words.forEach(function (w) { probe.textContent = w; if (probe.getBoundingClientRect().width > n.clientWidth + 1 && getComputedStyle(n).hyphens !== 'auto') bad.push('broken word: ' + w); });
    probe.remove();
  });
  return bad;
}"""


@pytest.mark.parametrize("mode", ["grid", "list"])
def test_wrapped_names_overlap_nothing_and_break_no_word_on_the_phone(library, mode):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, errors = _sheet(pw, library, PORTRAIT, mode)
        try:
            bad = pg.evaluate(OVERLAPS)
            assert not bad, "\n".join(bad)
        finally:
            br.close()


@pytest.mark.parametrize("mode", ["grid", "list"])
@pytest.mark.parametrize("name,view", [("portrait", PORTRAIT), ("landscape", LANDSCAPE), ("desktop", DESKTOP)])
def test_no_name_in_the_sheet_is_cut(library, name, view, mode):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, errors = _sheet(pw, library, view, mode)
        try:
            assert pg.evaluate(CUT_NAMES) == []
            pg.click("[data-ae-tab=missions]")   # the craft, rows with their words under the name
            pg.wait_for_selector(".ae-sent-row, .ae-sent-tile", timeout=60_000)
            pg.wait_for_timeout(300)
            assert pg.evaluate(CUT_NAMES) == []
            pg.fill("#ae-go-q", "o")   # the search answers, one list of every tab
            pg.wait_for_timeout(500)
            assert pg.evaluate(CUT_NAMES) == []
            assert not errors, errors
        finally:
            br.close()


SPY = """() => {
  window.__called = [];
  ['_aePreset', '_aeGoVisit', '_aeMissionStart', '_aeGoPad', '_aeSentPick'].forEach(function (n) {
    window[n] = function () { window.__called.push([n, Array.prototype.slice.call(arguments).map(function (a) { return typeof a === 'string' ? a : (a && a.row ? a.body + ':' + a.row[0] : '?'); })]); };
  });
}"""


def test_a_tap_does_the_one_thing_its_part_promises(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg, errors = _sheet(pw, library, PORTRAIT, "list")
        try:
            pg.evaluate(SPY)
            taps = [
                ("", "mercury", ["_aePreset", ["mercury"]]),   # a thing to fly to: the camera goes there
                ("apollo 11", "lm:moon:", ["_aeGoVisit", ["moon:Apollo 11"]]),   # a place to stand (found by search): its site, its card
                ("", "ms:apollo11", ["_aeMissionStart", ["apollo11"]], "moments"),   # a mission to ride lives in the Moments tab (a search lists it as a pad row): that mission, from its start
            ]
            for typed, key, want, *tab in taps:
                pg.evaluate("() => { window.__called.length = 0; _aeShowGo(true); _aeGoRender(); }")
                pg.fill("#ae-go-q", typed)
                if tab:
                    pg.click("[data-ae-tab=%s]" % tab[0])
                sel = '#ae-go-groups [data-ae-go^="%s"]' % key
                pg.wait_for_selector(sel, timeout=30_000)
                pg.evaluate("s => document.querySelector(s).scrollIntoView()", sel)
                pg.click(sel)
                assert pg.evaluate("window.__called") == [want], (key, pg.evaluate("window.__called"))
        finally:
            br.close()
