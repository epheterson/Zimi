"""The 3D Go sheet's three tabs: Masses (the bodies), Missions (the craft with a model, by world) and Moments (a night to relive, missions to ride, launches, eclipses).

In the sheet's head, top to bottom: the search field (the Grid/List switch at its end), the three tabs right under it, then the tab's pills right
under the tabs. Each tab's pills are its own section heads, one each. The views under the switch (grid and list) show the same things once.

Run: pytest tests/test_almanac_go_tabs_browser.py -v
"""

from tests.kit_almanac_go_sheet_browser import LANDSCAPE, PORTRAIT, _open  # noqa: E402,F401

import pytest

from tests.kit_almanac_places_browser import GL_ARGS, library  # noqa: E402,F401  (library is a fixture)

TABS = ("masses", "missions", "moments")

SECTIONS = """() => Array.from(document.querySelectorAll('#ae-go-groups h4[data-pill]')).map(h => h.dataset.pill)"""
PILLS = """() => Array.from(document.querySelectorAll('#ae-go [data-ae-pill]')).map(b => b.dataset.aePill)"""
# every place a tap can go from the open tab, once each (a tile of several lists its missions under data-ae-choose)
KEYS = """() => { var out = [];
  document.querySelectorAll('#ae-go-top [data-ae-go], #ae-go-groups [data-ae-go]').forEach(b => { if (!b.closest('.ae-sent-choose')) out.push(b.dataset.aeGo); });
  document.querySelectorAll('#ae-go-groups [data-ae-choose]').forEach(b => b.dataset.aeChoose.split(',').forEach(id => out.push('sent:' + id)));
  return out; }"""


def _sheet(pg, tab, mode=None):
    if pg.evaluate("() => document.getElementById('ae-go').hidden"):
        pg.click("#ae-find")
        pg.wait_for_selector("#ae-go", state="visible")
    pg.wait_for_function("() => !!_aeLm && !!_aeTracks", timeout=60_000)
    pg.click("[data-ae-tab=%s]" % tab)
    if mode:
        pg.click("[data-ae-gomode=%s]" % mode)
    if tab == "missions":
        pg.wait_for_function("() => !!_aeSent && !!document.querySelector('#ae-go-groups [data-ae-go^=\"sent:\"], #ae-go-groups [data-ae-choose]')", timeout=60_000)
    if tab == "moments":
        pg.wait_for_function("() => !!document.querySelector('#ae-go-groups .alm-mom-row[data-launch]')", timeout=60_000)


def _box(pg, sel):
    return pg.evaluate("(s) => { var r = document.querySelector(s).getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height, top: r.top, bottom: r.bottom }; }", sel)


@pytest.mark.parametrize("view", [PORTRAIT, LANDSCAPE])
def test_the_head_reads_search_then_tabs_then_the_pills(library, view):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, view)
            for tab in TABS:
                _sheet(pg, tab)
                field, tabs, pills = _box(pg, ".ae-go-find"), _box(pg, ".ae-go-tabs"), _box(pg, "#ae-go [data-ae-pill]")   # (the first pill itself: the row pads its finger room)
                if view is PORTRAIT:   # one under the other: the search, the tabs right below it, the pills right below them
                    assert field["bottom"] <= tabs["top"] + 1 and tabs["bottom"] <= pills["top"] + 1, (tab, field, tabs, pills)
                    assert tabs["top"] - field["bottom"] < 12 and pills["top"] - tabs["bottom"] < 14, ("nested, not apart", tab, field, tabs, pills)
                else:   # short landscape: the search and the tabs on one line, the pills on the line under them
                    assert field["x"] + field["w"] <= tabs["x"] + 1 and tabs["bottom"] <= pills["top"] + 1, (tab, field, tabs, pills)
                assert pg.evaluate("() => document.querySelector('[data-ae-tab=%s]').getAttribute('aria-selected')" % tab) == "true"
            assert pg.evaluate("() => Array.from(document.querySelectorAll('[data-ae-tab]')).map(b => b.textContent)") == ["Masses", "Missions", "Moments"]
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_each_tabs_pills_are_its_section_heads_and_a_tap_brings_the_section(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            seen = {}
            for tab in TABS:
                _sheet(pg, tab)
                pills, secs = pg.evaluate(PILLS), pg.evaluate(SECTIONS)
                assert pills and len(set(pills)) == len(pills), (tab, pills)
                assert pills == list(dict.fromkeys(secs)), ("one pill per section head, in order, no more", tab, pills, secs)
                seen[tab] = pills
                for pill in pills:
                    pg.click("#ae-go [data-ae-pill=%s]" % pill)
                    got = pg.evaluate(
                        """(p) => { var body = document.querySelector('.ae-go-body'), under = document.querySelector('.ae-go-head').getBoundingClientRect().bottom,
                          h = document.querySelector('#ae-go-groups h4[data-pill="' + p + '"]'), top = h.getBoundingClientRect().top, atEnd = body.scrollTop + body.clientHeight >= body.scrollHeight - 1;
                          return { gap: Math.round(top - under), atEnd: atEnd, on: Array.from(document.querySelectorAll('[data-ae-pill].active')).map(x => x.dataset.aePill) }; }""",
                        pill,
                    )
                    assert got["on"] == [pill], (tab, pill, got)
                    assert got["atEnd"] or -2 <= got["gap"] <= 40, ("the section's head is brought up under the pills", tab, pill, got)
            assert seen["masses"][:4] == ["earth", "planets", "moons", "small"], seen
            assert "ride" in seen["moments"] and "launches" in seen["moments"] and "eclipses" in seen["moments"] and "relive" in seen["moments"], seen
            assert not set(seen["masses"]) & set(seen["moments"]) and "landings" not in sum(seen.values(), []) and "sent" not in sum(seen.values(), []), seen
            assert "ended" in seen["missions"] and "retired" not in seen["missions"], seen["missions"]
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


@pytest.mark.parametrize("mode", ["grid", "list"])
def test_scrolling_lights_the_pill_of_the_section_under_the_head_on_every_tab(library, mode):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            for tab in TABS:
                _sheet(pg, tab, mode if tab != "moments" else None)
                for pill in pg.evaluate(PILLS)[1:]:
                    on = pg.evaluate(
                        """(p) => { var body = document.querySelector('.ae-go-body'), h = document.querySelector('#ae-go-groups h4[data-pill="' + p + '"]'), under = document.querySelector('.ae-go-head').getBoundingClientRect().bottom;
                          body.scrollTop += h.getBoundingClientRect().top - under + 2; body.dispatchEvent(new Event('scroll'));
                          return { on: Array.from(document.querySelectorAll('[data-ae-pill].active')).map(x => x.dataset.aePill), atEnd: body.scrollTop >= body.scrollHeight - body.clientHeight - 1 }; }""",
                        pill,
                    )
                    last = pg.evaluate(PILLS)[-1]
                    # (at the very end of the list a short last section cannot reach the head: the last pill is the one lit)
                    assert on["on"] == [pill] or (on["atEnd"] and on["on"] == [last]), (tab, mode, pill, on)
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


@pytest.mark.parametrize("mode", ["grid", "list"])
def test_nothing_is_in_the_sheet_twice_and_the_overview_leads_masses_in_both_views(library, mode):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            for tab in TABS:
                _sheet(pg, tab, mode if tab != "moments" else None)
                keys = pg.evaluate(KEYS)
                assert keys and len(keys) == len(set(keys)), (tab, mode, sorted(k for k in keys if keys.count(k) > 1))
            _sheet(pg, "masses", mode)
            top = pg.evaluate("() => Array.from(document.querySelectorAll('#ae-go-top [data-ae-go]')).map(b => b.dataset.aeGo)")
            assert top == ["sun", "planets", "spin"], (mode, top)
            first_head = _box(pg, "#ae-go-groups h4")["top"]
            assert all(_box(pg, '#ae-go-top [data-ae-go="%s"]' % k)["bottom"] <= first_head + 1 for k in top), "the strip leads, above the first section"
            assert pg.evaluate("() => !document.querySelector('#ae-go-groups [data-ae-go=sun], #ae-go-groups [data-ae-go=spin]')"), "Sun and Side by side are the strip's, not a section's"
            pg.click('#ae-go-top [data-ae-go="planets"]')
            pg.wait_for_function("() => { _ae.dirty = true; _aeKick(); return !_ae.fly && _ae.preset === 'planets'; }", timeout=60_000, polling=200)
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_missions_grid_and_list_hold_the_same_craft_and_only_those_with_a_model(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            _sheet(pg, "missions", "grid")
            grid = sorted(pg.evaluate(KEYS))
            pg.click("[data-ae-gomode=list]")
            lst = sorted(pg.evaluate(KEYS))
            listed = sorted(pg.evaluate("() => _aeSentListedObjects().map(o => 'sent:' + o.id)"))
            assert grid == lst == listed and len(listed) > 40, (len(grid), len(lst), len(listed))
            assert pg.evaluate("() => !document.querySelector('#ae-go-groups [data-ae-go^=\"lm:\"], #ae-go-groups [data-ae-go^=\"ms:\"], #ae-go-groups [data-ae-go^=\"pad:\"]')"), "no plain landing-site, mission or pad rows"
            assert pg.evaluate("() => !!document.querySelector('#ae-go-groups [data-ae-go=\"sent:iss\"]')") or 'sent:iss' not in listed
            ended = pg.evaluate("() => Array.from(document.querySelectorAll('#ae-go-groups h4[data-pill]')).map(h => h.dataset.pill)")
            assert ended[-1] == "ended", ended
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_missions_draws_no_craft_until_the_list_is_whole(library):
    """On a slow machine the other worlds' orbiters arrive after the Sent list itself. Until they have joined (and the craft drawn
    only as their kind have left), the tab waits: it never shows a half list with the crashed craft in and the orbiters out."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            held = []
            ctx.route("**/almanac-worldorbits.js*", lambda r: held.append(r))
            pg.click("#ae-find")
            pg.wait_for_selector("#ae-go", state="visible")
            pg.wait_for_function("() => !!_aeLm && !!_aeTracks", timeout=60_000)
            pg.click("[data-ae-tab=missions]")
            pg.click("[data-ae-gomode=grid]")
            for _ in range(600):
                if held:
                    break
                pg.wait_for_timeout(100)
            assert held, "the orbiters' file was never asked for"
            pg.wait_for_timeout(1_000)   # the list itself and the kinds file are in; only the orbiters are held
            early = [k for k in pg.evaluate(KEYS) if k.startswith("sent:")]
            assert early == [], ("a half list was drawn", early[:8])
            held[0].continue_()
            pg.wait_for_function("() => !!_aeSent && !!document.querySelector('#ae-go-groups [data-ae-go^=\"sent:\"], #ae-go-groups [data-ae-choose]')", timeout=60_000)
            grid = sorted(pg.evaluate(KEYS))
            listed = sorted(pg.evaluate("() => _aeSentListedObjects().map(o => 'sent:' + o.id)"))
            assert grid == listed and "sent:mro" in listed, (len(grid), len(listed))
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_the_switch_matches_the_drawn_view_and_goes_quiet_on_moments_without_the_field_moving(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            _sheet(pg, "masses", "grid")
            field = _box(pg, ".ae-go-find")
            seg = _box(pg, ".ae-go-seg")
            for tab in ("masses", "missions"):
                for mode in ("grid", "list"):
                    _sheet(pg, tab, mode)
                    drawn = pg.evaluate("() => document.getElementById('ae-go-groups').classList.contains('ae-go-grid') ? 'grid' : 'list'")
                    pressed = pg.evaluate("() => Array.from(document.querySelectorAll('[data-ae-gomode]')).filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.aeGomode)")
                    assert drawn == mode and pressed == [mode], (tab, mode, drawn, pressed)
                    assert pg.evaluate("() => getComputedStyle(document.querySelector('.ae-go-seg')).visibility") == "visible"
            _sheet(pg, "moments")
            assert pg.evaluate("() => getComputedStyle(document.querySelector('.ae-go-seg')).visibility") == "hidden", "no pictures to grid: the switch is not shown"
            assert pg.evaluate("() => !document.getElementById('ae-go-groups').classList.contains('ae-go-grid')")
            now_field, now_seg = _box(pg, ".ae-go-find"), _box(pg, ".ae-go-seg")
            assert (now_field["x"], now_field["w"], now_field["top"]) == (field["x"], field["w"], field["top"]), (field, now_field)
            assert (now_seg["x"], now_seg["w"]) == (seg["x"], seg["w"]), "its place stays, empty"
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_a_search_from_masses_finds_a_craft_and_a_launch_each_tagged_with_its_tab(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            _sheet(pg, "masses", "grid")
            pg.fill("#ae-go-q", "voyager 1")
            pg.wait_for_function("() => !!document.querySelector('#ae-go-groups [data-ae-go^=\"sent:\"] .ae-go-tag')", timeout=60_000)
            tags = pg.evaluate("() => Array.from(document.querySelectorAll('#ae-go-groups [data-ae-go]')).map(b => [b.dataset.aeGo, b.querySelector('.ae-go-tag') && b.querySelector('.ae-go-tag').textContent])")
            assert ["sent:voyager1", "Missions"] in [[k, t] for k, t in tags if k == "sent:voyager1"] or any(k.startswith("sent:voyager") and t == "Missions" for k, t in tags), tags
            assert all(t for k, t in tags), ("every found row names its tab", tags)
            assert not pg.evaluate("() => document.getElementById('ae-go-groups').classList.contains('ae-go-grid')"), "answers are a list"
            pg.fill("#ae-go-q", "vostok 1")
            pg.wait_for_function("() => !!document.querySelector('#ae-go-groups [data-ae-go^=\"mom:\"]')", timeout=60_000)
            row = pg.evaluate("() => { var b = document.querySelector('#ae-go-groups [data-ae-go^=\"mom:\"]'); return [b.textContent, b.querySelector('.ae-go-tag').textContent]; }")
            assert "Vostok" in row[0] and row[1] == "Moments", row
            # While something is typed no tab is chosen and the switch is quiet; a tab taken ends the search on that tab.
            assert pg.evaluate("() => getComputedStyle(document.querySelector('.ae-go-seg')).visibility") == "hidden"
            pg.click("[data-ae-tab=missions]")
            assert pg.input_value("#ae-go-q") == "" and pg.evaluate("() => document.querySelector('[data-ae-tab=missions]').getAttribute('aria-selected')") == "true"
            # A launch found is picked: the Almanac's clock and place go to it.
            pg.fill("#ae-go-q", "vostok 1")
            pg.wait_for_function("() => !!document.querySelector('#ae-go-groups [data-ae-go^=\"mom:\"]')", timeout=60_000)
            pg.press("#ae-go-q", "Enter")
            pg.wait_for_function("() => typeof _momActive === 'function' && _momActive()", timeout=30_000)
            assert pg.evaluate("document.getElementById('ae-go').hidden")
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_moments_lists_relive_ride_along_launches_and_eclipses_with_the_pad_on_two_missions(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            _sheet(pg, "moments")
            assert pg.evaluate(SECTIONS) == ["relive", "ride", "launches", "eclipses"]
            assert pg.evaluate("() => Array.from(document.querySelectorAll('#ae-go-groups [data-ae-go^=\"ms:\"]')).map(b => b.dataset.aeGo)") == ["ms:apollo11", "ms:voyager1", "ms:voyager2"]   # Perseverance's ride is held back (MOM_RIDE_HIDDEN); its pad stays
            assert pg.evaluate("() => Array.from(document.querySelectorAll('#ae-go-groups [data-ae-go^=\"pad:\"]')).map(b => b.dataset.aeGo + '=' + b.textContent)") == ["pad:apollo11=At the pad", "pad:perseverance=At the pad"]
            assert pg.evaluate("() => document.querySelectorAll('#ae-go-groups .alm-mom-row[data-launch]').length") == 5
            assert pg.evaluate("() => !document.querySelector('.alm-mom-find, #ae-go-groups h4 b')"), "no Find box of its own and no count on Launches"
            # More adds launches; a person's own Moment adds its pill.
            pg.click("[data-act=more]")
            assert pg.evaluate("() => document.querySelectorAll('#ae-go-groups .alm-mom-row[data-launch]').length") > 5
            pg.evaluate("() => _momAdd({ name: 'Night', place: 'Here', lat: 10, lon: 20, t: Date.now() })")
            pg.click("[data-ae-tab=masses]"); pg.click("[data-ae-tab=moments]")
            pg.wait_for_function("() => !!document.querySelector('#ae-go-groups .alm-mom-row[data-launch]')", timeout=60_000)
            assert pg.evaluate(PILLS) == ["relive", "mine", "ride", "launches", "eclipses"]
            pg.evaluate("() => _momDelete(_momRead()[0].id)")
            # A pad button stands at the pad; a mission row rides it.
            pg.click('[data-ae-go="pad:apollo11"]')
            assert pg.evaluate("document.getElementById('ae-go').hidden")
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_the_moon_s_landings_chip_opens_missions_at_the_moon_and_pads_and_launches_light_no_landing_pill(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            pg.evaluate("() => _aeShowGo(true, 'alm_go_landings')")
            pg.wait_for_function("() => !!_aeSent && !!document.querySelector('[data-ae-pill=moon].active')", timeout=60_000)
            assert pg.evaluate("() => document.querySelector('[data-ae-tab=missions]').getAttribute('aria-selected')") == "true"
            moon = pg.evaluate("() => { var h = document.querySelector('#ae-go-groups h4[data-pill=moon]').getBoundingClientRect(), u = document.querySelector('.ae-go-head').getBoundingClientRect().bottom; return h.top - u; }")
            assert -2 <= moon < 40, moon
            # No Moments row lights a Missions pill: the pills of every tab are that tab's own sections.
            for tab in TABS:
                _sheet(pg, tab)
                assert not [p for p in pg.evaluate(PILLS) if p in ("landings", "sent", "all")], tab
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_the_2d_almanac_s_moments_button_opens_the_go_sheet_on_moments(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            pg.evaluate("() => { _almLoadEarth().then(function () { openAlmanacGo('moments'); }); }")
            pg.wait_for_selector("#ae-go", state="visible", timeout=30_000)
            pg.wait_for_function("() => !!document.querySelector('#ae-go-groups .alm-mom-row[data-launch]')", timeout=60_000)
            assert pg.evaluate("() => document.querySelector('[data-ae-tab=moments]').getAttribute('aria-selected')") == "true"
            assert pg.evaluate("() => !document.querySelector('.tk-sheet')"), "no sheet of its own"
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_the_head_stands_still_and_the_last_row_clears_the_close_button(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            _sheet(pg, "masses", "list")
            rest = _box(pg, ".ae-go-head")
            pg.click("[data-ae-pill=moons]")
            pg.wait_for_timeout(400)
            assert abs(_box(pg, ".ae-go-head")["top"] - rest["top"]) < 1, "the head sits where it did before the list scrolled"
            gap = pg.evaluate("() => { var h = document.querySelector('#ae-go-groups h4[data-pill=moons]').getBoundingClientRect().top, u = document.querySelector('.ae-go-head').getBoundingClientRect().bottom; return h - u; }")
            assert gap >= 6, "a jumped-to heading is not jammed against the head's divider: %s" % gap
            pg.evaluate("() => { var b = document.querySelector('.ae-go-body'); b.scrollTop = b.scrollHeight; }")
            pg.wait_for_timeout(300)
            clear = pg.evaluate("() => { var rows = document.querySelectorAll('#ae-go-groups .ae-go-row'); return document.getElementById('ae-find').getBoundingClientRect().top - rows[rows.length - 1].getBoundingClientRect().bottom; }")
            assert clear >= 8, "the last row scrolls clear of the close button: %s" % clear
            pg.evaluate("() => { document.querySelector('.ae-go-body').scrollTop = 0; }")
            pg.fill("#ae-go-q", "voyager")
            pg.wait_for_timeout(600)
            assert pg.evaluate("() => !document.querySelector('[data-ae-tab][aria-selected=true]')"), "a search's answers come from every tab: none is lit"
            assert not pg.is_visible(".ae-go-pills"), "and no tab's sections show"
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_on_a_phone_on_its_side_the_sheet_stands_under_the_band_and_the_pills_have_a_line(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, LANDSCAPE)
            for tab in TABS:
                _sheet(pg, tab)
                sheet, band, pills, tabs = _box(pg, "#ae-go"), _box(pg, "#ae-band"), _box(pg, ".ae-go-pills"), _box(pg, ".ae-go-tabs")
                assert sheet["top"] >= band["bottom"] - 1, ("the screen's title and buttons stay clear of the sheet", tab, sheet, band)
                assert pills["w"] > 400 and pills["top"] >= tabs["bottom"] - 8, ("the pills run along a line of their own", tab, pills, tabs)
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_on_a_phone_on_its_side_the_missions_list_the_grid_and_a_search_each_show_rows(library):
    from playwright.sync_api import sync_playwright

    seen = """() => { var b = document.querySelector('.ae-go-body').getBoundingClientRect(), under = document.querySelector('.ae-go-head').getBoundingClientRect().bottom;
      return Array.from(document.querySelectorAll('#ae-go-groups .ae-go-row, #ae-go-groups .ae-sent-tile')).filter(r => { var q = r.getBoundingClientRect(); return q.top >= under - 1 && q.bottom <= b.bottom + 1; }).length; }"""
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, LANDSCAPE)
            _sheet(pg, "missions", "list")
            assert pg.evaluate(seen) >= 4, ("the Missions list", pg.evaluate(seen))
            pg.fill("#ae-go-q", "a")
            pg.wait_for_timeout(800)
            assert pg.evaluate(seen) >= 4, ("a search", pg.evaluate(seen))
            pg.fill("#ae-go-q", "")
            _sheet(pg, "masses", "grid")
            n = pg.evaluate("""() => { var b = document.querySelector('.ae-go-body').getBoundingClientRect(), under = document.querySelector('.ae-go-head').getBoundingClientRect().bottom; var tops = new Set(Array.from(document.querySelectorAll('#ae-go-top .ae-go-row, #ae-go-groups .ae-go-row')).filter(r => { var q = r.getBoundingClientRect(); return q.top >= under - 1 && q.bottom <= b.bottom + 1; }).map(r => Math.round(r.getBoundingClientRect().top))); return tops.size; }""")
            assert n >= 3, ("rows of the Masses grid (the Sun, Solar system and Side by side, then two rows of cells)", n)
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


def test_a_craft_found_by_name_is_one_row(library):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, PORTRAIT)
            _sheet(pg, "missions", "list")
            pg.fill("#ae-go-q", "voyager")
            pg.wait_for_timeout(1200)
            names = pg.evaluate("() => Array.from(document.querySelectorAll('#ae-go-groups .ae-go-hits .ae-sent-text b')).map(b => b.textContent)")
            assert len(names) == len(set(names)) and names, names
            assert not errors, errors
            ctx.close()
        finally:
            br.close()


@pytest.mark.parametrize("view", [PORTRAIT, LANDSCAPE])
def test_every_group_heading_s_disc_is_a_small_single_world(library, view):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        try:
            ctx, pg, errors = _open(br, library, view)
            for mode in ("grid", "list"):
                _sheet(pg, "missions", mode)
                sizes = pg.evaluate("""() => Array.from(document.querySelectorAll('#ae-go-groups h4 .ae-go-thumb')).map(t => Math.max(t.getBoundingClientRect().width, t.getBoundingClientRect().height))""")
                assert sizes and max(sizes) <= 32, (mode, sizes)
            assert not errors, errors
            ctx.close()
        finally:
            br.close()
