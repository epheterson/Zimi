"""The Library list in Manage marks the ZIMs the community catalog lists, Zimi's own among them, at the row's right end, and a Community pill filters to them.

Run: pytest tests/test_manage_library_community_browser.py -v
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from tests.kit_almanac_corners_browser import base  # noqa: E402,F401

SHOT = os.environ.get("LIB_SHOTS", "")

_SETUP = """() => {
  const z = (name, title, cat) => ({ name: name, file: name + '_2026-01.zim', title: title, category: cat, language: 'en',
    size_gb: 0.1, article_count: 10, date: '2026-01-01', has_icon: false });
  zimsCache = [z('some_book', 'Some Book', 'wikipedia'), z('zimi_almanac', 'Almanac', 'zimi'), z('zimi_games', 'Games', 'zimi'),
               z('kiwix_only', 'Kiwix Only', 'stackexchange')];
  _libraryKnown = true; manageTab = 'installed'; manageEnabled = false;
  _catalogCache = [
    { name: 'some_book', title: 'Some Book', source: 'community', _installedName: 'some_book', installed: true },
    { name: 'zimi_mul_almanac', title: 'Almanac', source: 'community', own: true, _installedName: 'zimi_almanac', installed: true },
    { name: 'zimi_games', title: 'Games', source: 'community', own: true, _installedName: 'zimi_games', installed: true },
    { name: 'kiwix_only', title: 'Kiwix Only', source: 'kiwix', _installedName: 'kiwix_only', installed: true },
  ];
  const host = document.createElement('div');
  host.id = 'manage-installed'; host.className = 'manage-tab-content active';
  host.style.cssText = 'position:fixed;inset:0;overflow:auto;background:var(--bg);z-index:99999;padding:12px';
  document.body.appendChild(host);
  renderInstalled();
}"""

_ROWS = """() => Array.from(document.querySelectorAll('#manage-installed .catalog-item')).map(r => {
  const m = r.querySelector('.ci-community'), a = r.querySelector('.ci-actions'), rr = r.getBoundingClientRect();
  const mr = m && m.getBoundingClientRect(), ar = a.getBoundingClientRect();
  return { title: r.querySelector('.ci-title').textContent, mark: !!m, inTitle: !!m && !!m.closest('.ci-title'),
           leftOfActions: mr ? mr.right <= ar.left + 1 : null,
           inside: mr ? (mr.left >= rr.left && mr.right <= rr.right && mr.width > 0) : null };
})"""


def _open(pw, base, width):
    br = pw.chromium.launch()
    ctx = br.new_context(viewport={"width": width, "height": 800}, service_workers="block")
    # The live stream tells a window the library changed and the page then draws its own library again, under the rows this
    # test sets up: a slow runner hears it between the setup and the reading. The rows are the subject, not the stream.
    ctx.add_init_script("window.EventSource = undefined;")
    pg = ctx.new_page()
    pg.goto(base + "/")
    pg.wait_for_function("() => typeof communityIcon === 'function'", timeout=60000)
    pg.add_script_tag(url=base + "/static/manage.js")
    pg.wait_for_function("() => typeof renderInstalled === 'function'", timeout=60000)
    # The page's own library list must have landed first: arriving after the setup it replaces the rows below with the
    # server's (empty) library, and the next redraw (the tidy answer) draws that.
    pg.wait_for_function("() => zimsCache !== null", timeout=60000)
    pg.evaluate(_SETUP)
    return br, pg


def test_community_and_own_rows_carry_the_mark_and_a_pill_filters(base):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        for width in (390, 1280):
            br, pg = _open(pw, base, width)
            rows = {r["title"]: r for r in pg.evaluate(_ROWS)}
            if SHOT:
                pg.screenshot(path=os.path.join(SHOT, "library-%d.png" % width))
            for title in ("Some Book", "Almanac", "Games"):
                assert rows[title]["mark"] and rows[title]["inTitle"] and rows[title]["inside"], (width, rows[title])
                assert rows[title]["leftOfActions"], (width, rows[title])
            assert not rows["Kiwix Only"]["mark"], rows
            assert pg.locator("#manage-installed .community-pill").count() == 1, pg.evaluate(
                "() => ({catalog: (_catalogCache || []).length, host: (document.getElementById('manage-installed') || {}).innerHTML.length})")
            pg.click("#manage-installed .community-pill")
            if SHOT:
                pg.screenshot(path=os.path.join(SHOT, "library-%d-filtered.png" % width))
            shown = [r["title"] for r in pg.evaluate(_ROWS)]
            pressed = pg.get_attribute("#manage-installed .community-pill", "aria-pressed")
            pg.click("#manage-installed .community-pill")
            back = [r["title"] for r in pg.evaluate(_ROWS)]
            br.close()
            assert sorted(shown) == ["Almanac", "Games", "Some Book"] and pressed == "true", (width, shown, pressed)
            assert "Kiwix Only" in back and len(back) == 4, (width, back)


def test_no_pill_when_the_catalog_lists_nothing_installed(base):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _open(pw, base, 390)
        pg.evaluate("() => { _catalogCache.forEach(it => { it.source = 'kiwix'; }); renderInstalled(); }")
        n = pg.locator("#manage-installed .community-pill").count()
        marks = pg.locator("#manage-installed .ci-community").count()
        br.close()
        assert n == 0 and marks == 0
