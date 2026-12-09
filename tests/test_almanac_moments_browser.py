"""Moments: a place and an instant that move the Almanac's place and clock together.

At a phone's size in headless Chromium:
- nothing is fetched for Moments until the button is pressed (no file, no launch table)
- a Moment sets the place and the clock together, shows the pill above the clock, and the pill's x returns to now and the person's own place
- a person's Moments are made from the place and time on show (and from a typed date and place), renamed and deleted, and kept as one account setting
- at a Moment a day after a sample Starlink launch, from a city under the track at night, the live sky's one registry holds objects named for the train

Run: pytest tests/test_almanac_moments_browser.py -v
"""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from test_almanac_places_browser import GL_ARGS, no_map  # noqa: E402,F401  (no_map is a fixture)

PHONE = {"width": 390, "height": 844}
HOME = {"lat": 34.05, "lon": -118.24, "name": "Los Angeles"}
# A day after the sample launch (Starlink L2, 2020-01-07 02:19 UTC), over Mexico City in the dark (found by the model's own search, tests/test_almanac_moments.cjs).
SHOT = os.environ.get("ZIMI_MOMENT_SHOTS", "")
CITY = {"name": "Mexico City", "lat": 19.43, "lon": -99.13}
NIGHT_MS = 1578484860000  # 2020-01-08T12:01:00Z
CLOCK_DRIFT_MS = 1000  # a Moment sets the focus clock; it may tick a few hundred ms before the test reads it back


@pytest.fixture()
def page(no_map):
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    br = pw.chromium.launch(args=GL_ARGS)   # (Moments is the 3D view's Go sheet's third tab)
    ctx = br.new_context(viewport=PHONE, device_scale_factor=2, has_touch=True, is_mobile=True, service_workers="block")
    ctx.add_init_script("try { localStorage.setItem('zimi_almanac_place', %r); localStorage.setItem('zimi_cap', 'full'); } catch (e) {}" % json.dumps(HOME))
    pg = ctx.new_page()
    pg.errors = []
    pg.asked = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("request", lambda r: pg.asked.append(r.url))
    pg.goto(no_map + "/#almanac", wait_until="load")
    pg.wait_for_function("() => typeof _almClockHtml === 'function' && !!document.querySelector('.alm-clock')", timeout=120_000)
    yield pg
    br.close()
    pw.stop()


def _open_moments(pg):
    pg.evaluate("() => { _almLoadEarth().then(function () { openAlmanacGo('moments'); }); }")
    pg.wait_for_function("() => typeof _momTabHtml === 'function' && !!document.querySelector('#ae-go-groups .alm-mom-make') && !document.getElementById('ae-go').hidden", timeout=120_000)


def test_nothing_is_fetched_until_the_button_is_pressed(page):
    pg = page
    assert not [u for u in pg.asked if "almanac-moments" in u or "launches-v1" in u], pg.asked
    assert pg.evaluate("() => typeof _momSet") == "undefined"
    assert pg.evaluate("() => !document.querySelector('.alm-ck-mom')"), "the Almanac's head carries no Moments button"
    _open_moments(pg)
    pg.wait_for_function("() => !!document.querySelector('.alm-mom-row[data-launch]')", timeout=30_000)
    assert any("almanac-moments.js" in u for u in pg.asked)
    assert any("launches-v1" in u for u in pg.asked)
    assert not pg.errors, pg.errors


def test_a_moment_sets_place_and_clock_and_the_pill_returns_to_now_and_home(page):
    pg = page
    _open_moments(pg)
    t = NIGHT_MS
    assert pg.evaluate("([c, t]) => _momSet({ name: 'Starlink night', place: c.name, lat: c.lat, lon: c.lon, t: t })", [CITY, t])
    got = pg.evaluate("() => ({ lat: _getLocation().lat, lon: _getLocation().lon, focus: _almFocus && _almFocus.getTime(), saved: JSON.parse(localStorage.getItem('zimi_almanac_place')) })")
    assert abs(got["lat"] - CITY["lat"]) < 1e-6 and abs(got["lon"] - CITY["lon"]) < 1e-6, got
    assert got["focus"] == t, got
    assert got["saved"]["name"] == "Los Angeles", "a Moment never overwrites the person's own place"
    pill = pg.evaluate("() => Array.from(document.querySelectorAll('.alm-ck-moment')).filter(function (e) { return !e.hidden; }).map(function (e) { return e.textContent; })")
    assert pill and pill[0].startswith("Moment · Starlink night · Mexico City") and pill[0].endswith("×"), pill
    # x on the visible pill: the clock is now and the place is the person's own again.
    pg.evaluate("() => { var x = Array.from(document.querySelectorAll('.alm-ck-moment-x')).filter(function (b) { return !b.closest('.alm-ck-moment').hidden; })[0]; x.click(); }")
    back = pg.evaluate("() => ({ lat: _getLocation().lat, name: _getLocation().name, focus: _almFocus, active: _momActive(), shown: Array.from(document.querySelectorAll('.alm-ck-moment')).filter(function (e) { return !e.hidden; }).length })")
    assert back["focus"] is None and back["active"] is False and back["shown"] == 0, back
    assert abs(back["lat"] - HOME["lat"]) < 1e-6 and back["name"] == "Los Angeles", back
    assert not pg.errors, pg.errors


def test_the_relive_place_boxes_are_named_above_them(page):
    """The latitude and longitude boxes carry their numbers, so a placeholder never shows: each has its name as a visible label above it."""
    pg = page
    _open_moments(pg)
    got = pg.evaluate(
        """() => ['.alm-mom-lat', '.alm-mom-lon'].map(function (s) { var i = document.querySelector('#ae-go-groups ' + s), l = i.closest('label'), n = l && l.querySelector('span');
          var nr = n && n.getBoundingClientRect(), ir = i.getBoundingClientRect();
          return { name: n ? n.textContent : null, above: !!nr && nr.height > 0 && nr.bottom <= ir.top + 1, h: ir.height }; })"""
    )
    assert [g["name"] for g in got] == pg.evaluate("() => [_aeT('alm_mom_lat'), _aeT('alm_mom_lon')]"), got
    assert all(g["above"] and 30 <= g["h"] <= 48 for g in got), got
    assert not pg.errors, pg.errors


def test_now_also_ends_a_moment(page):
    pg = page
    _open_moments(pg)
    pg.evaluate("([c, t]) => _momSet({ name: 'a', place: c.name, lat: c.lat, lon: c.lon, t: t })", [CITY, NIGHT_MS])
    pg.evaluate("() => _almBackToToday()")
    assert pg.evaluate("() => !_momActive() && Math.abs(_getLocation().lat - 34.05) < 1e-6")


def test_own_moments_are_made_renamed_deleted_and_kept_as_one_setting(page):
    pg = page
    _open_moments(pg)
    # A typed date and place, saved from the entry (the whole night of that date).
    for lat, lon, date in (("34.05", "-118.24", "2020-01-07"), ("51.5", "-0.12", "2020-01-08")):
        pg.fill(".alm-mom-lat", lat)
        pg.fill(".alm-mom-lon", lon)
        pg.fill(".alm-mom-date", date)
        pg.click("[data-act=pick-save]")
    pg.wait_for_function("() => document.querySelectorAll('.alm-mom-row[data-id]').length === 2")
    two = json.loads(pg.evaluate("() => localStorage.getItem('zimi_almanac_moments')"))
    typed = [m for m in two if m["lat"] == 51.5][0]
    # Sunset in London on 8 January is about 16:05 and sunrise about 08:05 the next morning: the night's middle is about 00:05 UTC on the 9th.
    assert abs(typed["t"] - 1578528300000) < 45 * 60000, typed
    assert pg.evaluate("() => _isPrefKey('zimi_almanac_moments')"), "it is an account-synced setting"
    # Rename the first, then delete it.
    pg.locator(".alm-mom-row[data-id] [data-act=rename]").first.click()
    pg.fill(".alm-mom-rn", "Birthday trip")
    pg.press(".alm-mom-rn", "Enter")
    names = json.loads(pg.evaluate("() => localStorage.getItem('zimi_almanac_moments')"))
    assert "Birthday trip" in [m["name"] for m in names], names
    pg.locator(".alm-mom-row[data-id] [data-act=delete]").last.click()
    left = json.loads(pg.evaluate("() => localStorage.getItem('zimi_almanac_moments')"))
    assert len(left) == 1, left
    # Going to a kept Moment moves the place and the clock.
    pg.locator(".alm-mom-row[data-id] [data-act=go]").first.click()
    got = pg.evaluate("() => ({ active: _momActive(), lat: _getLocation().lat, focus: _almFocus && _almFocus.getTime() })")
    assert got["active"] and abs(got["lat"] - left[0]["lat"]) < 1e-6 and abs(got["focus"] - left[0]["t"]) <= CLOCK_DRIFT_MS, got
    assert not pg.errors, pg.errors


def test_the_live_sky_holds_the_train_at_the_moment(page):
    pg = page
    _open_moments(pg)
    pg.wait_for_function("() => !!document.querySelector('.alm-mom-row[data-launch]')", timeout=30_000)
    pg.evaluate("([c, t]) => _momSet({ name: 'Starlink L2 train', place: c.name, lat: c.lat, lon: c.lon, t: t })", [CITY, NIGHT_MS])
    pg.wait_for_function("() => !!_mom.lib && !!_mom.skyOff", timeout=60_000)
    names = pg.evaluate("([c, t]) => _osObjects('earth', c.lat, c.lon, t).map(function (o) { return o.name; })", [CITY, NIGHT_MS])
    assert len(names) >= 3 and set(names) == {"Starlink L2 train"}, names
    before = pg.evaluate("([c, t]) => _osObjects('earth', c.lat, c.lon, t - 2 * 86400000).length", [CITY, NIGHT_MS])
    assert before == 0, "the train is not in the sky before its launch"
    # The pill leaves the sources with it.
    pg.evaluate("() => _momReset(true)")
    assert pg.evaluate("([c, t]) => _osObjects('earth', c.lat, c.lon, t).length", [CITY, NIGHT_MS]) == 0
    assert not pg.errors, pg.errors


def test_a_train_moment_turns_the_sky_to_the_train(page):
    pg = page
    _open_moments(pg)
    pg.wait_for_function("() => !!document.querySelector('.alm-mom-row[data-launch]')", timeout=30_000)
    assert pg.evaluate("(c) => _osDefaultHeading(c.lat)", CITY) == 180, "no Moment: the default heading"
    pg.evaluate("([c, t]) => _momSet({ name: 'Starlink L2 train', place: c.name, lat: c.lat, lon: c.lon, t: t })", [CITY, NIGHT_MS])
    pg.wait_for_function("() => _momFacing() !== null", timeout=60_000)
    got = pg.evaluate("([c, t]) => { var best = _osObjects('earth', c.lat, c.lon, t).reduce(function (b, o) { return !b || o.mag < b.mag ? o : b; }, null); return { face: _momFacing(), az: best.az, heading: _osDefaultHeading(c.lat) }; }", [CITY, NIGHT_MS])
    assert abs(((got["face"] - got["az"]) + 540) % 360 - 180) < 1 and got["heading"] == got["face"], got
    # A past Moment shows no GPS rings: none of today's elements describe 2020.
    assert pg.evaluate("([c, t]) => _asGpsNow(t, { lat: c.lat, lon: c.lon }).length", [CITY, NIGHT_MS]) == 0
    pg.evaluate("() => _momReset(true)")
    assert pg.evaluate("(c) => _osDefaultHeading(c.lat)", CITY) == 180, "the Moment's end gives the heading back"
    assert not pg.errors, pg.errors



@pytest.mark.skipif(not SHOT, reason="set ZIMI_MOMENT_SHOTS to a folder to save the phone screenshots")
def test_phone_screenshots(page):
    pg = page
    _open_moments(pg)
    pg.wait_for_function("() => !!document.querySelector('.alm-mom-row[data-launch]')", timeout=30_000)
    pg.screenshot(path=os.path.join(SHOT, "moments-sheet.png"))
    pg.evaluate("([c, t]) => { _momClose(); _momSet({ name: 'Starlink L2 train', place: c.name, lat: c.lat, lon: c.lon, t: t }); }", [CITY, NIGHT_MS])
    pg.wait_for_function("() => !!_mom.lib && !!_mom.skyOff", timeout=60_000)
    pg.evaluate("() => window.scrollTo(0, 0)")
    pg.wait_for_timeout(1500)
    pg.screenshot(path=os.path.join(SHOT, "moments-pill.png"))
    pg.evaluate("() => { var c = document.getElementById('almanac-sky-canvas'); if (c) c.scrollIntoView({ block: 'center' }); }")
    pg.wait_for_timeout(2500)
    pg.screenshot(path=os.path.join(SHOT, "moments-sky.png"))


def test_the_sheet_lists_eclipses_and_an_eclipse_moment_goes_to_its_greatest_point(page):
    pg = page
    _open_moments(pg)
    pg.wait_for_selector(".alm-mom-row[data-eclipse]", timeout=60_000)
    rows = pg.evaluate("() => Array.from(document.querySelectorAll('.alm-mom-row[data-eclipse] small')).map(function (e) { return e.textContent; })")
    assert len(rows) == pg.evaluate("() => _momR.eclipseCount") and all("UTC" in r for r in rows), rows
    want = pg.evaluate("() => { var e = _mom.eclipses[0]; return { lat: e.lat, lon: e.lon, t: e.t }; }")
    pg.click(".alm-mom-row[data-eclipse='0'] [data-act=eclipse]")
    got = pg.evaluate("() => ({ lat: _getLocation().lat, lon: _getLocation().lon, focus: _almFocus && _almFocus.getTime(), face: _momFacing(), eclipse: _mom.active.eclipse })")
    assert abs(got["lat"] - want["lat"]) < 1e-6 and abs(got["lon"] - want["lon"]) < 1e-6 and got["focus"] == want["t"], (got, want)
    assert got["eclipse"] in ("sun", "moon") and isinstance(got["face"], (int, float)), got
    assert not pg.errors, pg.errors


def test_the_launch_list_is_searched_first_then_the_latest_few_then_all(page):
    pg = page
    _open_moments(pg)
    pg.wait_for_selector(".alm-mom-row[data-launch]", timeout=30_000)
    n = pg.evaluate("() => _mom.launches.length")
    assert pg.evaluate("() => document.querySelectorAll('.alm-mom-row[data-launch]').length") == pg.evaluate("() => _momR.recentLaunches")
    # The sheet's own search finds a launch by name (its row says when and where); one lost at launch has no train to offer.
    pg.fill("#ae-go-q", "Starlink 9-3")
    pg.wait_for_selector("#ae-go-groups [data-ae-go='mom:sl-9-3']", timeout=30_000)
    assert pg.evaluate("() => { var h = _momLaunchRow(_momLaunchOf('sl-9-3')); return h.indexOf('data-act=\"over\"') < 0 && h.indexOf('no train') >= 0; }")
    pg.fill("#ae-go-q", "")
    pg.click("[data-ae-tab=moments]")
    pg.wait_for_selector(".alm-mom-row[data-launch]", timeout=30_000)
    pg.click("[data-act=more]")
    assert pg.evaluate("() => document.querySelectorAll('.alm-mom-row[data-launch]').length") == pg.evaluate("() => _momR.recentLaunches * 3")
    over = pg.evaluate("() => { var L = _mom.launches.filter(function (l) { return l.id.indexOf('sl-') === 0 && !_momLost(l); })[0]; document.querySelector('#ae-go-groups').insertAdjacentHTML('beforeend', _momLaunchRow(L)); var b = document.querySelector('.alm-mom-row[data-launch=\"' + L.id + '\"] [data-act=over]'), a = document.querySelector('[data-act=pick-save]'), x = getComputedStyle(b), y = getComputedStyle(a); return [x.color ==y.color, x.borderTopColor == y.borderTopColor]; }")
    assert over == [True, True], "Train over me is in the same amber as the other controls"
    assert not pg.errors, pg.errors


@pytest.mark.skipif(not SHOT, reason="set ZIMI_MOMENT_SHOTS to a folder to save the phone screenshots")
def test_phone_screenshots_of_the_sheet_and_an_eclipse(page):
    pg = page
    _open_moments(pg)
    pg.wait_for_selector(".alm-mom-row[data-eclipse]", timeout=60_000)
    pg.evaluate("() => document.querySelector('.alm-mom-eclipses').scrollIntoView({ block: 'start' })")
    pg.screenshot(path=os.path.join(SHOT, "sheet-eclipses.png"))
    pg.evaluate("() => document.querySelector('.alm-mom-lists').scrollIntoView({ block: 'start' })")
    pg.screenshot(path=os.path.join(SHOT, "sheet-launches.png"))
    pg.fill("#ae-go-q", "June 2021")
    pg.screenshot(path=os.path.join(SHOT, "sheet-june-2021.png"))
    pg.fill("#ae-go-q", "Starlink 9-3")
    pg.screenshot(path=os.path.join(SHOT, "sheet-lost.png"))
    pg.fill("#ae-go-q", "")
    pg.click("[data-ae-tab=moments]")
    pg.click("[data-act=more]")
    pg.screenshot(path=os.path.join(SHOT, "sheet-all.png"))
    pg.evaluate("() => document.querySelector('.alm-mom-eclipses').scrollIntoView({ block: 'start' })")
    pg.click(".alm-mom-row[data-eclipse] [data-act=eclipse]")
    pg.wait_for_timeout(3000)
    pg.evaluate("() => window.scrollTo(0, 0)")
    pg.screenshot(path=os.path.join(SHOT, "eclipse-pill.png"))
    pg.evaluate("() => { var c = document.getElementById('almanac-sky-canvas'); if (c) c.scrollIntoView({ block: 'center' }); }")
    pg.wait_for_timeout(2500)
    pg.screenshot(path=os.path.join(SHOT, "eclipse-sky.png"))


def _eclipse_moment(pg):
    _open_moments(pg)
    pg.wait_for_selector(".alm-mom-row[data-eclipse]", timeout=60_000)
    pg.click(".alm-mom-row[data-eclipse='0'] [data-act=eclipse]")
    pg.wait_for_function("() => _momFacing() !== null", timeout=30_000)


def test_a_moments_pitch_reaches_the_sky_views(page):
    pg = page
    _eclipse_moment(pg)
    want = pg.evaluate("() => _momPitch()")
    assert want is not None and 0 <= want <= 90, want
    # The look-around host starts at the Moment's heading and height; the live sky's lens does when the GPU sky is there.
    got = pg.evaluate("""() => {
      var host = document.createElement('div'); host.style.cssText = 'position:fixed;left:0;top:0;width:300px;height:300px'; document.body.appendChild(host);
      AlmanacSkyView.mount(host, { lat: _getLocation().lat, lon: _getLocation().lon, name: 'x' });
      var look = _skyHost && _skyHost.look, v = typeof ZimiSky !== 'undefined' ? ZimiSky.getView() : null;
      return { look: look && { az: look.az, alt: look.alt }, card: v && v.mode === 'lens' ? v.alt : null, face: _momFacing() };
    }""")
    assert abs(got["look"]["alt"] - want) < 3 and abs(((got["look"]["az"] - got["face"]) + 540) % 360 - 180) < 3, (got, want)
    if got["card"] is not None:
        assert abs(got["card"] - want) < 3, (got, want)
    # A launch Moment looks a little above the horizon, and the Moment's end gives the old height back.
    pg.evaluate("() => _momReset(true)")
    assert pg.evaluate("() => [_momPitch(), _osDefaultPitch(30)]") == [None, 30]


def test_the_slider_knob_stays_inside_the_pinned_strip_at_a_moment(page):
    pg = page
    _eclipse_moment(pg)
    geometry = """() => {
      var pin = document.querySelector('.alm-pin'), clock = pin.querySelector('.alm-clock'), bar = pin.querySelector('.alm-secbar'), r = pin.querySelector('.alm-spd-range');
      if (pin.hidden || !clock || !bar || !r || !r.getBoundingClientRect().height) return null;
      var box = function (e) { var b = e.getBoundingClientRect(); return { top: b.top, bottom: b.bottom }; };
      var th = parseFloat(getComputedStyle(r.closest('.alm-spd')).getPropertyValue('--spd-thumb')) || 20, c = box(r), mid = (c.top + c.bottom) / 2;
      return { pin: box(pin), clock: box(clock), bar: box(bar), knob: { top: mid - th / 2, bottom: mid + th / 2 }, range: c };
    }"""
    checked = 0
    for top in (600, 900, 300, 600):
        pg.evaluate("(s) => { document.querySelector('.almanac-content').scrollTop = s; }", top)
        pg.wait_for_timeout(500)
        g = pg.evaluate(geometry)
        if g is None:
            continue
        checked += 1
        assert g["knob"]["bottom"] <= g["bar"]["top"] + 0.5, ("the knob reaches into the tab strip", top, g)
        assert g["knob"]["top"] >= g["clock"]["top"] - 0.5 and g["pin"]["bottom"] >= g["bar"]["bottom"] - 0.5, ("the strip holds the clock and the bar", top, g)
    assert checked >= 1,"the pinned strip with its slider was measured"
    pg.evaluate("() => { document.querySelector('.almanac-content').scrollTop = 600; }")
    pg.wait_for_timeout(500)
    # The line a section counts from moves with the strip, and the Moment's end gives the height back.
    line = pg.evaluate("() => _almSecBarLine()")
    pg.evaluate("() => _momReset(true)")
    pg.evaluate("() => { document.querySelector('.almanac-content').scrollTop = 600; }")
    pg.wait_for_timeout(500)
    assert pg.evaluate("() => _almSecBarLine()") == line - pg.evaluate("() => ALM_PIN_MOMENT_H")
    assert not pg.errors, pg.errors


def test_relive_a_night_ranks_what_was_over_the_place_and_each_item_is_a_moment(page):
    pg = page
    _open_moments(pg)
    # The tab reads: the entry, then the lists (the latest launches are of every kind); no Find box of its own.
    order = pg.evaluate("() => Array.from(document.querySelector('#ae-go-groups').children).map(function (e) { return e.className || e.tagName; })")
    assert order[0].startswith("alm-mom-h") and not pg.evaluate("() => !!document.querySelector('.alm-mom-find')"), order
    assert pg.evaluate("() => !!document.querySelector('.alm-mom-lists')")
    pg.fill(".alm-mom-lat", str(CITY["lat"]))
    pg.fill(".alm-mom-lon", str(CITY["lon"]))
    pg.fill(".alm-mom-date", "2020-01-07")
    pg.click("[data-act=relive]")
    pg.wait_for_function("() => document.querySelectorAll('.alm-mom-relived .alm-mom-row').length >= 2", timeout=120_000)
    rows = pg.evaluate("() => Array.from(document.querySelectorAll('.alm-mom-relived .alm-mom-nm')).map(function (e) { return e.textContent; })")
    assert rows[0] == "The sky as it was" and "Starlink L2" in rows[1], rows
    pg.locator(".alm-mom-relived .alm-mom-row").nth(1).locator("[data-act=rl-go]").click()
    got = pg.evaluate("() => ({ active: _momActive(), lat: _getLocation().lat, name: _mom.active.name, faceNum: typeof _mom.face })")
    assert got["active"] and abs(got["lat"] - CITY["lat"]) < 1e-6 and "Starlink L2" in got["name"] and got["faceNum"] == "number", got
    assert not pg.errors, pg.errors


def test_a_relived_night_is_labelled_with_its_date(page):
    pg = page
    _open_moments(pg)
    pg.fill(".alm-mom-lat", str(CITY["lat"]))
    pg.fill(".alm-mom-lon", str(CITY["lon"]))
    pg.fill(".alm-mom-date", "2020-01-07")
    pg.click("[data-act=relive]")
    pg.wait_for_function("() => document.querySelectorAll('.alm-mom-relived .alm-mom-row').length >= 2", timeout=120_000)
    head = pg.evaluate("() => { var h = document.querySelector('.alm-mom-relived > :first-child'); return h.className + '|' + h.textContent; }")
    assert head.startswith("alm-mom-h|Night of ") and "2020" in head and "Jan" in head, head
    assert not pg.errors, pg.errors


def test_the_pill_close_button_is_a_44px_target_with_a_readable_glyph(page):
    pg = page
    _open_moments(pg)
    pg.evaluate("([c, t]) => _momSet({ name: 'a', place: c.name, lat: c.lat, lon: c.lon, t: t })", [CITY, NIGHT_MS])
    got = pg.evaluate("""() => { var b = Array.from(document.querySelectorAll('.alm-ck-moment-x')).filter(function (x) { return x.getBoundingClientRect().width > 0; })[0];
      var r = b.getBoundingClientRect(), g = b.querySelector('span'); return { w: r.width, h: r.height, px: parseFloat(getComputedStyle(g).fontSize) }; }""")
    assert got["w"] >= 44 and got["h"] >= 44 and got["px"] >= 16, got

