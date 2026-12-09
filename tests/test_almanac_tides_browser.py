"""The Almanac's tide section in a real browser, and the sections that arrive
after the first paint.

On the shipped files, served by Zimi, in headless Chromium at a phone's width,
San Francisco (Golden Gate) chosen as the place:

  1. Nothing moves under the reader. The tide section and the inscriptions
     are drawn after the page; scrolled to what lies below either before it
     arrives, that content stays within a few pixels of where it was.
  2. The tide section holds its own height: on a second visit the space it
     keeps before it draws is the height it draws at.
  3. One clock. A time-machine frame moves the figure's Moon and the day's
     amber line without drawing the section again; a day in the month is a
     day to go to.
  4. Springs and neaps come from the harbour's own ranges: the days after a
     full Moon at San Francisco are springs, the days after a quarter neaps;
     at Pensacola, where the tide is once a day, the month follows the Moon's
     declination instead.
  5. The section is calm: one answer first, the curve writes only the next
     turn large (with its height, the lead's own number), the other turns are
     a quiet time, the month's bars are small, the reason and its footnote sit
     behind one "Why?", and the source is one short line.

The predictions themselves are held to NOAA in tests/test_almanac_tides.cjs.

Run: pytest tests/test_almanac_tides_browser.py -v
"""

import json
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from browser_slots import WEBGL_ARGS
GL_ARGS = WEBGL_ARGS + ['--disable-accelerated-2d-canvas']
from tests.phonekit import PHONE_VIEW as VIEW  # noqa: E402
SF = {"lat": 37.8063, "lon": -122.4659, "name": "San Francisco"}
PENSACOLA = {"lat": 30.4044, "lon": -87.2112, "name": "Pensacola"}
POLL_MS = 100
STILL_PX = 3
# How far a first visit's guess may be from the drawn tide (fonts differ by platform).
FIRST_GUESS_PX = 40
DRAWN = "() => !!document.querySelector('#almanac-place .at-section')"


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    import zimi.server as srv
    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("tides")
    (tmp / "zims").mkdir()
    (tmp / "data").mkdir()
    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR)
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = str(tmp / "zims"), str(tmp / "data")
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old


@pytest.fixture(scope="module")
def browser(served):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br = pw.chromium.launch(args=GL_ARGS)
        yield br
        br.close()


def _context(browser, place=SF):
    ctx = browser.new_context(
        viewport=VIEW,
        device_scale_factor=2,
        has_touch=True,
        is_mobile=True,
        service_workers="block",
        locale="en-US",
    )
    if place:
        # The session key older builds wrote: read as a fallback and carried
        # over into the kept place (test_a_chosen_place_is_kept).
        ctx.add_init_script(
            "if (!localStorage.getItem('zimi_almanac_place'))"
            " sessionStorage.setItem('zimi_almanac_location', %s);"
            % json.dumps(json.dumps(place))
        )
    return ctx


def _open(ctx, served):
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(served + "/#almanac", wait_until="load")
    pg.wait_for_function(
        "() => document.getElementById('almanac-place') && document.querySelector('.alm-about')",
        polling=POLL_MS,
    )
    # The panels under the calendar draw after the first paint; their last step
    # sets up the section bar. A slow runner can be measuring before they land.
    pg.wait_for_function(
        "() => typeof _almSecBar !== 'undefined' && _almSecBar && _almSecBar.sections",
        polling=POLL_MS,
    )
    return pg, errors


def _top(pg, sel):
    # Within the Almanac's own scroller: the bar above it slides on its own.
    return pg.evaluate(
        "(s) => document.querySelector(s).getBoundingClientRect().top"
        " - document.getElementById('almanac-content').getBoundingClientRect().top",
        sel,
    )


@pytest.mark.parametrize(
    "below, arrived, held",
    [
        # The orrery, under the tide section, its module and stations.
        ("#almanac-orrery", DRAWN, "**/almanac-place?*"),
        # The long-haul sheets, under the inscriptions, at the page's end.
        (
            ".alm-about",
            "() => document.getElementById('almanac-rosetta').children.length > 0",
            "**/static/rosetta/manifest.json*",   # the URL carries a content hash query (4f16d22d7)
        ),
    ],
)
def test_a_late_section_does_not_move_what_is_below_it(
    browser, served, below, arrived, held
):
    ctx = _context(browser)
    waiting = []
    # The late part is held back until the reader is already looking below
    # it, the worst case (on a busy phone, or a slow disk).
    ctx.route(held, lambda route: waiting.append(route))
    try:
        pg, errors = _open(ctx, served)
        pg.wait_for_function(
            "() => typeof _skyState !== 'undefined' && _skyState && _skyState.eph",
            polling=POLL_MS,
        )
        pg.wait_for_timeout(500)
        assert not pg.evaluate(arrived)
        pg.evaluate(
            "(s) => document.querySelector(s).scrollIntoView({ block: 'center' })",
            below,
        )
        # The bar above the Almanac slides away on a scroll, which changes the
        # scroller's height and, near the page's end, its offset: read the
        # place once it has held still (a fixed pause read it mid-slide on a
        # loaded machine, and the "move" was the slide).
        pg.wait_for_function(
            """(s) => { const c = document.getElementById('almanac-content');
              const y = document.querySelector(s).getBoundingClientRect().top - c.getBoundingClientRect().top;
              const k = y + '|' + c.clientHeight + '|' + c.scrollTop;
              const w = window.__held || (window.__held = { k: null, n: 0 });
              w.n = k === w.k ? w.n + 1 : 0; w.k = k; return w.n >= 5; }""",
            arg=below,
            polling=150,
            timeout=30000,
        )
        before = _top(pg, below)
        tops = _section_tops(pg)
        # Every scroll and every size change of the late parts from here on, for a failure's message.
        pg.evaluate(
            """() => { const c = document.getElementById('almanac-content'), t0 = performance.now(), log = window.__trace = [];
              const ids = ['almanac-place', 'almanac-rosetta'];
              c.addEventListener('scroll', () => log.push(['s', Math.round(performance.now() - t0), Math.round(c.scrollTop)]), { passive: true });
              new ResizeObserver((es) => es.forEach((e) => log.push(['h', Math.round(performance.now() - t0), e.target.id,
                e.target.offsetHeight, Math.round(c.scrollTop)]))).observe(document.getElementById(ids[0]));
              new ResizeObserver((es) => es.forEach((e) => log.push(['h', Math.round(performance.now() - t0), e.target.id,
                e.target.offsetHeight, Math.round(c.scrollTop)]))).observe(document.getElementById(ids[1])); }"""
        )
        assert 0 <= before < VIEW["height"], "%s is in view" % below
        for i in range(600):
            if waiting:
                break
            pg.wait_for_timeout(POLL_MS)
        assert waiting, "the late part was asked for"
        while waiting:
            waiting.pop().continue_()
        pg.wait_for_function(arrived, polling=POLL_MS, timeout=60000)
        pg.wait_for_timeout(600)
        after = _top(pg, below)
        moved = [(a[0], a[1], b[1], a[2], b[2]) for a, b in zip(tops, _section_tops(pg)) if a[1:] != b[1:]]
        assert abs(after - before) <= STILL_PX, json.dumps([below, before, after, moved, pg.evaluate("window.__trace")])
        assert not errors, errors
    finally:
        ctx.close()


def _section_tops(pg):
    # Each section's place and height in the scroller: what moved, when something did.
    return pg.evaluate(
        """() => { const c = document.getElementById('almanac-content'), t = c.getBoundingClientRect().top;
          return [...c.querySelectorAll('.almanac-inner > *')].map((e, i) => [i + ':' + (e.id || String(e.className).slice(0, 30)),
            Math.round(e.getBoundingClientRect().top - t), e.offsetHeight]); }"""
    )


def test_the_tide_section_keeps_the_height_it_will_draw_at(browser, served):
    ctx = _context(browser)
    try:
        pg, _ = _open(ctx, served)
        pg.wait_for_function(DRAWN, polling=POLL_MS, timeout=60000)
        drawn = pg.evaluate("document.getElementById('almanac-place').offsetHeight")
        pg.close()
        # A second visit: the space kept before drawing is the drawn height. The stations are held
        # back so the tide is not drawn (and the space let go) before it is read, as a fast runner does.
        held = []
        ctx.route("**/almanac-place?*", lambda route: held.append(route))
        pg, errors = _open(ctx, served)
        kept = pg.evaluate(
            "parseFloat(document.getElementById('almanac-place').style.minHeight) || 0"
        )
        for _ in range(600):
            if held:
                break
            pg.wait_for_timeout(POLL_MS)
        while held:
            held.pop().continue_()
        assert abs(kept - drawn) <= STILL_PX, (kept, drawn)
        pg.wait_for_function(DRAWN, polling=POLL_MS, timeout=60000)
        assert (
            pg.evaluate("document.getElementById('almanac-place').style.minHeight")
            == ""
        )
        assert not errors, errors
    finally:
        ctx.close()


def test_a_first_visit_keeps_about_the_height_the_tide_draws_at(browser, served):
    # Nothing remembered yet: the space kept is the guess, and a guess far from
    # what is drawn moves everything below it once the tide lands.
    ctx = _context(browser)
    held = []
    ctx.route("**/almanac-place?*", lambda route: held.append(route))
    try:
        pg, errors = _open(ctx, served)
        pg.wait_for_function(
            "() => parseFloat(document.getElementById('almanac-place').style.minHeight) > 0",
            polling=POLL_MS,
        )
        kept = pg.evaluate(
            "parseFloat(document.getElementById('almanac-place').style.minHeight)"
        )
        for _ in range(600):
            if held:
                break
            pg.wait_for_timeout(POLL_MS)
        while held:
            held.pop().continue_()
        pg.wait_for_function(DRAWN, polling=POLL_MS, timeout=60000)
        drawn = pg.evaluate("document.getElementById('almanac-place').offsetHeight")
        assert abs(kept - drawn) <= FIRST_GUESS_PX, (kept, drawn)
        assert not errors, errors
    finally:
        ctx.close()


def test_the_tide_follows_the_one_clock(browser, served):
    ctx = _context(browser)
    try:
        pg, errors = _open(ctx, served)
        pg.wait_for_function(DRAWN, polling=POLL_MS, timeout=60000)
        pg.evaluate("_almClockSetRate(0); _almScrubSettle(new Date('2026-10-01T19:00:00Z'))")
        pg.wait_for_function(DRAWN, polling=POLL_MS)
        pg.evaluate("document.querySelector('#almanac-place .at-section')._mark = 1")
        moon0 = pg.evaluate(
            "document.getElementById('at-fig-moon').getAttribute('transform')"
        )
        x0 = float(
            pg.evaluate("document.getElementById('at-now-line').getAttribute('x1')")
        )
        # A frame two hours on, as the time machine sends it while it travels.
        pg.evaluate("_almTravelLive(new Date('2026-10-01T21:00:00Z'))")
        x1 = float(
            pg.evaluate("document.getElementById('at-now-line').getAttribute('x1')")
        )
        assert x1 > x0 + 10, (x0, x1)
        # The frame drew nothing new within the day: the same section element.
        assert pg.evaluate(
            "document.querySelector('#almanac-place .at-section')._mark === 1"
        )
        # Five days on, as the clock sends it (its moment is the page's): the Moon has gone round, and the day left behind
        # is drawn again as the new one while the clock still runs (tides could update before it stops).
        pg.evaluate("_almFocus = new Date('2026-10-06T21:00:00Z'); _almTravelLive(_almFocus)")
        assert (
            pg.evaluate(
                "document.getElementById('at-fig-moon').getAttribute('transform')"
            )
            != moon0
        )
        assert pg.evaluate("!document.querySelector('#almanac-place .at-section')._mark"), "the new day is drawn"
        assert pg.evaluate("_at.curve.start <= _almFocus.getTime() && _almFocus.getTime() <= _at.curve.end")
        assert pg.evaluate("document.getElementById('at-now').style.display") != "none"
        # At the low level the tide's day waits for the clock to stop: the line hides, nothing is drawn again.
        pg.evaluate("ZimiCap.set('light'); document.querySelector('#almanac-place .at-section')._mark = 2; _almTravelThrottleAt = {};"
                    " _almFocus = new Date('2026-10-12T21:00:00Z'); _almTravelLive(_almFocus)")
        assert pg.evaluate("document.querySelector('#almanac-place .at-section')._mark === 2")
        assert pg.evaluate("document.getElementById('at-now').style.display") == "none"
        pg.evaluate("ZimiCap.set('full')")
        # A bar is a day to go to: three days on, the same time of day.
        pg.evaluate("_almClockSetRate(0); _almScrubSettle(new Date('2026-10-01T19:00:00Z'))")
        pg.locator(".at-m-day").nth(14 + 3).click()
        assert (
            pg.evaluate("_almFocusInstant().toISOString()")
            == "2026-10-04T19:00:00.000Z"
        )
        assert pg.locator(".at-m-day.on").count() == 1
        assert not errors, errors
    finally:
        ctx.close()


def test_the_tide_is_calm(browser, served):
    ctx = _context(browser)
    try:
        pg, errors = _open(ctx, served)
        pg.wait_for_function(DRAWN, polling=POLL_MS, timeout=60000)
        # Noon in the harbour: the day's next turn is on the curve.
        pg.evaluate("_almClockSetRate(0); _almScrubSettle(new Date('2026-10-01T19:00:00Z'))")
        pg.wait_for_function(DRAWN, polling=POLL_MS)
        # The answer first, and the curve agrees with it: one turn is written
        # large, with the height the lead gives; the rest are a quiet time.
        lead_h = pg.inner_text(".at-lead-h")
        strong = pg.locator("#at-curve .at-turn-l:not(.quiet)")
        assert strong.count() == 1
        assert pg.locator("#at-curve .at-turn-h").count() == 1
        assert pg.text_content("#at-curve .at-turn-h").replace("\u200e", "") in lead_h.replace("\u200e", "")
        assert strong.text_content() in pg.inner_text(".at-lead-next")
        assert pg.locator("#at-curve .at-turn-l.quiet").count() >= 1
        # The month's bars and Moons are small.
        assert pg.evaluate("document.querySelector('.at-m-well').offsetHeight") <= 36
        assert pg.evaluate("document.querySelector('.at-m-moon svg').getBoundingClientRect().width") <= 10
        # The reason is one question away, with its footnote; closed, it takes no room.
        btn = pg.locator("#at-why-btn")
        assert btn.inner_text() == "Why?"
        assert btn.get_attribute("aria-expanded") == "false"
        assert pg.locator("#at-why-panel").is_hidden()
        assert pg.locator("#at-fig").is_hidden()
        btn.click()
        assert btn.get_attribute("aria-expanded") == "true"
        assert pg.locator("#at-why-panel").is_visible()
        assert pg.locator("#at-fig svg").is_visible()
        assert "Bulges exaggerated" in pg.inner_text("#at-why-panel")
        # Open, it stays open as the Almanac's clock moves (the section is drawn again).
        pg.evaluate("_almClockSetRate(0); _almScrubSettle(new Date('2026-10-03T19:00:00Z'))")
        pg.wait_for_function(DRAWN, polling=POLL_MS)
        assert pg.locator("#at-why-panel").is_visible()
        pg.locator("#at-why-btn").click()
        assert pg.locator("#at-why-panel").is_hidden()
        # No line under the section about where the prediction comes from (Eric, 2026-10-18: it reads weird).
        assert pg.locator("#almanac-place .at-note").count() == 0
        assert "Weather moves the real sea" not in pg.inner_text("#almanac-place")
        assert not errors, errors
    finally:
        ctx.close()


@pytest.mark.parametrize(
    "place, iso, kind",
    [
        # Full Moon 26 Sep 2026: San Francisco's biggest ranges follow it,
        # three to four days late.
        (SF, "2026-09-30T19:00:00Z", "spring"),
        # Last quarter 3 Oct: the smallest follow it, as late.
        (SF, "2026-10-08T19:00:00Z", "neap"),
        (SF, "2026-10-04T19:00:00Z", "easing"),
        (SF, "2026-09-28T19:00:00Z", "growing"),
    ],
)
def test_springs_and_neaps_are_the_harbours_own(browser, served, place, iso, kind):
    ctx = _context(browser, place)
    try:
        pg, errors = _open(ctx, served)
        pg.wait_for_function(DRAWN, polling=POLL_MS, timeout=60000)
        got = pg.evaluate(
            "(iso) => _atWhyState(_atTideStation(), new Date(iso).getTime()).kind", iso
        )
        assert got == kind, (iso, got)
        assert not errors, errors
    finally:
        ctx.close()


def test_a_once_a_day_tide_follows_the_moons_declination(browser, served):
    ctx = _context(browser, PENSACOLA)
    try:
        pg, errors = _open(ctx, served)
        pg.wait_for_function(DRAWN, polling=POLL_MS, timeout=60000)
        assert pg.evaluate("_atDiurnal(_atTideStation())")
        st = pg.evaluate("_atWhyState(_atTideStation(), Date.now())")
        assert st["desc"] == "alm_tide_why_diurnal_desc"
        assert st["kind"] in ("tropic", "equatorial", "growing", "easing")
        assert not errors, errors
    finally:
        ctx.close()


PARIS = {"lat": 48.8566, "lon": 2.3522, "name": "Paris"}


def test_a_chosen_place_is_kept_across_visits(browser, served):
    """The place lives on this device: a new visit (the session gone) still
    has it, and the old session copy is carried over once."""
    ctx = _context(browser)
    try:
        pg, errors = _open(ctx, served)
        kept = pg.evaluate("JSON.parse(localStorage.getItem('zimi_almanac_place'))")
        assert kept["name"] == "San Francisco", kept
        pg.evaluate("_saveLocation(30.4044, -87.2112, 'Pensacola')")
        assert pg.evaluate("sessionStorage.getItem('zimi_almanac_location')") is None
        pg.close()
        pg, errors2 = _open(ctx, served)
        pg.evaluate("sessionStorage.clear()")
        assert pg.evaluate("_getLocation().name") == "Pensacola"
        pg.wait_for_function(DRAWN, polling=POLL_MS, timeout=60000)
        assert "Pensacola" in pg.inner_text("#almanac-place .at-station-name")
        assert not errors and not errors2, errors + errors2
    finally:
        ctx.close()


# The middle of England, where #140's reporter lives: the nearest station in the snapshot is thousands of km away.
LEICESTER = {"lat": 52.6369, "lon": -1.1398, "name": "Leicester"}
ANSWERED = "() => typeof _at !== 'undefined' && !!_at.data && !_at.loading"


def _place(pg, place):
    # What the map and the city search do (almanac.js): save the place, then repaint what depends on it in place.
    pg.evaluate("(p) => { _saveLocation(p.lat, p.lon, p.name); _almRepaintFocus(); }", place)


def _bar_keys(pg):
    pg.wait_for_timeout(300)   # the section bar is rebuilt on a timer after the resize that changed its set
    return pg.evaluate("() => _almSecBar.sections.map((s) => s.key)")


def test_far_from_any_station_there_is_no_tide_section(browser, served):
    """#140: a station 4,881 km away is some other water. With no station near the place there is no tide section, no
    pill for it in the section bar, and nothing is kept for it on the next visit."""
    ctx = _context(browser, LEICESTER)
    try:
        pg, errors = _open(ctx, served)
        pg.wait_for_function(ANSWERED, polling=POLL_MS, timeout=60000)
        pg.wait_for_timeout(300)
        assert pg.evaluate("() => _at.data.tides.stations[0].km") > pg.evaluate("AT_TIDE_NEAR_KM")
        assert pg.evaluate("() => document.querySelector('#almanac-place .almanac-section')") is None
        assert pg.evaluate("() => document.getElementById('almanac-place').offsetHeight") == 0
        assert "tides" not in _bar_keys(pg)
        # Time travel keeps it absent: a tide is a prediction for any date, but not of water that is not here.
        pg.evaluate("() => { _almClockSetRate(0); _almScrubSettle(new Date('2031-06-21T12:00:00Z')); }")
        pg.wait_for_timeout(300)
        assert pg.evaluate("() => document.querySelector('#almanac-place .almanac-section')") is None
        # The next visit keeps no space for it.
        pg.close()
        pg, errors2 = _open(ctx, served)
        assert pg.evaluate("() => parseFloat(document.getElementById('almanac-place').style.minHeight || '0')") == 0
        assert not errors and not errors2, errors + errors2
    finally:
        ctx.close()


def _settled_top(pg, sel):
    # Read once the page has held still (late sections, the bar's slide, fonts): five equal samples in a row.
    pg.wait_for_function(
        """(s) => { const c = document.getElementById('almanac-content');
          const y = document.querySelector(s).getBoundingClientRect().top - c.getBoundingClientRect().top;
          const k = y + '|' + c.clientHeight + '|' + c.scrollTop;
          const w = window.__still || (window.__still = { k: null, n: 0 });
          w.n = k === w.k ? w.n + 1 : 0; w.k = k; return w.n >= 5; }""",
        arg=sel,
        polling=150,
        timeout=60000,
    )
    pg.evaluate("() => { window.__still = null; }")
    return _top(pg, sel)


def test_a_tide_section_comes_and_goes_with_the_place_without_moving_the_reader(browser, served):
    """Moving the place to a coast with a station brings the section (and its pill) back; moving it inland takes it
    away. Read from below it, the page under the reader's eye stays put either way."""
    ctx = _context(browser, LEICESTER)
    try:
        pg, errors = _open(ctx, served)
        pg.wait_for_function(ANSWERED, polling=POLL_MS, timeout=60000)
        # The page is whole and the place has arrived (fonts, a frame): from here a change above the view is made up.
        pg.wait_for_function("() => _almPanelsReady && !document.getElementById('almanac-place')._almArriving", polling=POLL_MS, timeout=60000)
        pg.evaluate("() => document.getElementById('almanac-orrery').scrollIntoView({ block: 'start' })")
        before = _settled_top(pg, "#almanac-orrery")
        pg.evaluate(
            """() => { const c = document.getElementById('almanac-content'), t0 = performance.now(), log = window.__trace = [];
              c.addEventListener('scroll', () => log.push(['s', Math.round(performance.now() - t0), Math.round(c.scrollTop)]), { passive: true });
              new ResizeObserver((es) => es.forEach((e) => log.push(['h', Math.round(performance.now() - t0), e.target.offsetHeight,
                Math.round(c.scrollTop), 'top=' + (c._almTop && Math.round(c._almTop.v)) + ' glide=' + !!c._almGlide + ' restore=' + c._almRestoreTo +
                ' arriving=' + !!e.target._almArriving + ' still=' + !!e.target._almStill].join(' ')))).observe(document.getElementById('almanac-place')); }"""
        )
        _place(pg, SF)
        pg.wait_for_function(DRAWN, polling=POLL_MS, timeout=60000)
        after = _settled_top(pg, "#almanac-orrery")
        assert pg.evaluate("() => document.getElementById('almanac-place').offsetHeight") > 200
        assert abs(after - before) <= STILL_PX, json.dumps([before, after, pg.evaluate("window.__trace")])
        assert "tides" in _bar_keys(pg)
        _place(pg, LEICESTER)
        pg.wait_for_function(ANSWERED, polling=POLL_MS, timeout=60000)
        after = _settled_top(pg, "#almanac-orrery")
        assert pg.evaluate("() => document.querySelector('#almanac-place .almanac-section')") is None
        assert abs(after - before) <= STILL_PX, (before, after)
        assert "tides" not in _bar_keys(pg)
        assert not errors, errors
    finally:
        ctx.close()


DOVER = {"lat": 51.1279, "lon": 1.3134, "name": "Dover"}


def test_a_world_gauge_gives_britain_its_tide_and_says_whose(browser, served):
    """Dover has a tide of its own from TICON-3's gauge, credited as such, with heights above its lowest tide."""
    ctx = _context(browser, DOVER)
    try:
        pg, errors = _open(ctx, served)
        pg.wait_for_function(DRAWN, polling=POLL_MS, timeout=60000)
        assert "Dover" in pg.inner_text("#almanac-place .at-station-name")
        note = pg.evaluate("() => [...document.querySelectorAll('#at-why-panel .at-why-n')].pop().textContent")
        assert "TICON-3" in note and "CC BY 4.0" in note, note
        assert "tides" in _bar_keys(pg)
        assert not errors, errors
    finally:
        ctx.close()


def test_without_a_place_one_line_invites_one(browser, served):
    ctx = _context(browser, None)
    try:
        pg, errors = _open(ctx, served)
        assert pg.evaluate("_getLocation().stored") is False
        invite = pg.locator("#almanac-sky-invite .alm-place-invite")
        assert invite.is_visible()
        assert "Choose yours" in invite.inner_text()   # the guess and the ask, one line (#almanac-sky-guess is gone)
        # The sky says nothing of a place it was not given.
        pg.wait_for_function("() => _skyState && _skyState.eph", polling=POLL_MS)
        cap = pg.inner_text("#almanac-sky-cap")
        assert "°N" not in cap and "°S" not in cap, cap
        pg.wait_for_function(
            "() => !!document.querySelector('#almanac-place .alm-place-invite')",
            polling=POLL_MS,
            timeout=60000,
        )
        # Searching from the invite shows the map's search.
        invite.locator("button").nth(1).click()
        assert pg.locator("#almanac-city-search").is_visible()
        assert not errors, errors
    finally:
        ctx.close()


def test_the_status_bar_tap_scrolls_the_almanac_to_the_top(browser, served):
    """iOS scrolls only the page when its status bar is tapped; the Almanac
    scrolls in its own box (Eric, 2026-10-06: "tapping to scroll up didn't
    work at least in PWA"). The page sits a pixel down while it is open, and
    its return to the top takes the Almanac there too. The page under it is
    dark, so iOS tints the status bar dark (it was paper on a light theme)."""
    ctx = _context(browser)
    ctx.add_init_script("localStorage.setItem('zimi_app_theme', 'light')")
    pg, errors = _open(ctx, served)
    pg.wait_for_function("() => window.scrollY === 1", polling=POLL_MS)
    pg.evaluate("() => document.querySelector('#almanac-view .almanac-content').scrollTo(0, 1500)")
    pg.wait_for_function("() => document.querySelector('#almanac-view .almanac-content').scrollTop > 0", polling=POLL_MS)
    pg.evaluate("() => window.scrollTo(0, 0)")  # what the status-bar tap does
    pg.wait_for_function("() => document.querySelector('#almanac-view .almanac-content').scrollTop === 0", polling=POLL_MS)
    pg.wait_for_function("() => window.scrollY === 1", polling=POLL_MS)
    assert pg.evaluate("() => document.documentElement.dataset.theme") == "light"
    assert pg.evaluate("() => getComputedStyle(document.documentElement).backgroundColor") == "rgb(10, 10, 11)"
    assert not errors, errors
    ctx.close()
