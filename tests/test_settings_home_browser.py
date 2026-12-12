"""Settings > Home (Preferences): the apps count reads "N of N", the first three settings sit together with the
sidebar named for what it is, and Customize categories is one list: the viewer's own rows (Favorites, Saved, Downloaded) stand among the categories in Home's order, with the ones that are off below.

Run: pytest tests/test_settings_home_browser.py -v
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tests.test_settings_polish_live import phone, served  # noqa: E402,F401  (fixtures)

PICKS_KEY = "zimi_home_rail_picks"
ANCHORS_KEY = "zimi_home_row_anchors"
RAIL_IDS = ["continue", "favorites", "saved", "keep"]


def _open(pg, served):
    pg.goto(served + "/?manage=preferences")
    pg.wait_for_selector("#ms-home-rail", state="attached", timeout=15000)
    pg.wait_for_selector("#ms-reorder .reorder-row", state="attached", timeout=15000)


def _click_switch(pg, switch_id):
    pg.evaluate("id => document.getElementById(id).click()", switch_id)


def _picks(pg):
    return json.loads(pg.evaluate("k => localStorage.getItem(k)", PICKS_KEY) or "null")


def test_the_apps_count_reads_n_of_n_and_the_first_three_settings_sit_together(served, phone):
    pg = phone
    _open(pg, served)
    count = pg.inner_text(".apps-sum-count").strip()
    assert re.fullmatch(r"\d+ of \d+", count), count
    together = pg.evaluate(
        """() => ['ms-open-in-apps', 'ms-show-discover', 'ms-home-rail']
      .map(id => document.getElementById(id).closest('.set-rows')).every((r, i, a) => r === a[0])"""
    )
    assert together, "the first three settings share one card"
    rows = pg.evaluate(
        "() => document.getElementById('ms-home-rail').closest('.set-rows').querySelectorAll('.set-row').length"
    )
    assert rows == 3, rows
    rail = pg.evaluate(
        """() => { var r = document.getElementById('ms-home-rail').closest('.set-row');
      return [r.querySelector('.share-row-title').textContent, r.querySelector('.share-row-desc').textContent]; }"""
    )
    assert rail[0] == "Sidebar" and "beside" in rail[1], rail


def test_continue_favorites_and_the_categories_are_one_list_with_the_rest_off_below(served, phone):
    pg = phone
    pg.add_init_script("try { localStorage.removeItem('%s'); localStorage.removeItem('%s'); } catch (e) {}" % (PICKS_KEY, ANCHORS_KEY))
    _open(pg, served)
    pg.evaluate("() => document.getElementById('ms-reorder').classList.add('ms-open')")
    # one list: the viewer's rows are rows of it, not a second list or a column of switches
    assert pg.locator("#ms-reorder .reorder-list").count() == 1
    assert pg.locator("[id^='ms-rail-']").count() == 0
    keys = pg.eval_on_selector_all("#ms-reorder .reorder-row", "rs => rs.map(r => r.dataset.key)")
    rows = [k for k in keys if k.startswith("rail:")]
    assert rows == ["rail:favorites", "rail:keep"], keys
    # Favorites leads, Downloaded is last; Continue reading is the side column's and is not a row here
    assert keys.index("rail:favorites") < len(keys) - 1 and keys[-1] == "rail:keep", keys
    assert "rail:continue" not in keys, keys
    # what is off sits below, with a + each
    assert pg.locator("#ms-reorder .reorder-off-row").count() == 0
    pg.click("#ms-reorder [data-off='favorites']")
    assert pg.evaluate("() => _homeRailPicks()") == ["continue", "saved", "keep"]
    assert pg.eval_on_selector_all("#ms-reorder .reorder-off-row .reorder-label", "rs => rs.map(r => r.textContent)") == ["Favorites"]
    pg.click("#ms-reorder [data-on='favorites']")
    assert pg.evaluate("() => _homeRailPicks()") == ["continue", "saved", "keep", "favorites"]
    keys = pg.eval_on_selector_all("#ms-reorder .reorder-row", "rs => rs.map(r => r.dataset.key)")
    assert keys[-1] == "rail:favorites", keys  # a row switched on joins the end
    assert "rail:saved" not in keys, keys  # Saved is a sidebar list, not a row


def test_a_row_moved_among_the_categories_keeps_its_place_and_sends_no_library_order(served, phone):
    pg = phone
    pg.add_init_script("try { localStorage.removeItem('%s'); localStorage.removeItem('%s'); } catch (e) {}" % (PICKS_KEY, ANCHORS_KEY))
    _open(pg, served)
    pg.evaluate("() => document.getElementById('ms-reorder').classList.add('ms-open')")
    posts = []
    pg.on("request", lambda r: posts.append(r.url) if r.method == "POST" and "layout" in r.url else None)
    keys = lambda: pg.eval_on_selector_all("#ms-reorder .reorder-row", "rs => rs.map(r => r.dataset.key)")  # noqa: E731
    before = keys()
    # Downloaded up one: it now stands before the last section, and the key is the list as shown
    pg.click("#ms-reorder .reorder-row[data-key='rail:keep'] [data-dir='up']")
    after = keys()
    assert after.index("rail:keep") == len(before) - 2, (before, after)
    anchors = json.loads(pg.evaluate("k => localStorage.getItem(k)", ANCHORS_KEY))
    assert anchors["keep"] == before[-2], anchors
    pg.wait_for_timeout(300)
    assert not posts, posts  # only the viewer's own rows moved: nothing is sent for the library
    # reopening the panel draws the same order
    pg.evaluate("() => _rerenderReorderPanel()")
    assert keys() == after


def test_the_merge_puts_each_row_before_its_section_and_a_gone_section_falls_to_the_end(served, phone):
    pg = phone
    _open(pg, served)
    got = pg.evaluate(
        """() => ({
          top: _mergeHomeRows(['cat:A', 'cat:B'], ['favorites', 'keep'], {}),
          mid: _mergeHomeRows(['cat:A', 'cat:B'], ['favorites'], { favorites: 'cat:B' }),
          gone: _mergeHomeRows(['cat:A'], ['favorites'], { favorites: 'cat:Z' }),
          back: _homeRowAnchorsOf(['rail:favorites', 'cat:A', 'rail:keep', 'rail:saved']),
        })"""
    )
    assert got["top"] == ["rail:favorites", "cat:A", "cat:B", "rail:keep"], got
    assert got["mid"] == ["cat:A", "rail:favorites", "cat:B"], got
    assert got["gone"] == ["cat:A", "rail:favorites"], got
    assert got["back"] == {"favorites": "cat:A", "keep": "$", "saved": "$"}, got


def test_home_draws_the_rows_in_the_settings_order(served, phone):
    pg = phone
    pg.add_init_script(
        "try { localStorage.setItem('%s', JSON.stringify(['continue','saved','keep'])); localStorage.setItem('%s', JSON.stringify({keep: '$'})); } catch (e) {}"
        % (PICKS_KEY, ANCHORS_KEY)
    )
    pg.goto(served + "/")
    pg.wait_for_selector("#output .cat-heading", timeout=15000)
    order = pg.evaluate(
        """() => [...document.querySelectorAll('#output [data-inline], #output .cat-heading')].map(e => e.dataset.inline || 'cat')"""
    )
    # the sidebar's lists are never main-column rows, whatever the stored list names
    assert [o for o in order if o != "cat"] == [], order
    assert pg.evaluate("() => _homeInlinePicks()") == ["keep"]
    assert pg.evaluate("() => document.querySelectorAll('#output .rail-sec, #output .home-inline').length") == 0


def test_a_stored_pick_list_in_the_old_shape_still_reads(served, phone):
    pg = phone
    pg.add_init_script("try { localStorage.setItem('%s', '[\"continue\",\"keep\"]'); } catch (e) {}" % PICKS_KEY)
    _open(pg, served)
    assert pg.evaluate("() => _homeRailPicks()") == ["continue", "keep"]
    assert pg.eval_on_selector_all("#ms-reorder .reorder-row", "rs => rs.map(r => r.dataset.key).filter(k => k.startsWith('rail:'))") == [
        "rail:keep",
    ]


def test_the_side_columns_lists_are_chosen_right_under_its_switch(served, phone):
    pg = phone
    pg.add_init_script("try { localStorage.removeItem('%s'); localStorage.setItem('zimi_home_rail', '1'); } catch (e) {}" % PICKS_KEY)
    _open(pg, served)
    assert pg.evaluate("() => document.getElementById('ms-home-rail').closest('.set-rows').nextElementSibling.id") == "ms-side-picks"
    titles = pg.eval_on_selector_all("#ms-side-picks .share-row-title", "rs => rs.map(r => r.textContent)")
    assert titles == ["Continue reading", "Saved"], titles
    assert pg.eval_on_selector_all("#ms-side-picks input", "is => is.map(i => i.checked)") == [True, True]  # both by default
    _click_switch(pg, "ms-pick-saved")
    assert pg.evaluate("() => _homeRailSidePicks()") == ["continue"]
    assert pg.evaluate("() => _homeRailPicks()") == ["continue", "favorites", "keep"]  # the main column's rows are untouched
    _click_switch(pg, "ms-pick-continue")
    assert pg.evaluate("() => _homeRailSidePicks()") == []
    # off: the choice goes with the switch
    _click_switch(pg, "ms-home-rail")
    assert pg.locator("#ms-side-picks .set-row").count() == 0


def test_continue_reading_is_the_side_columns_alone(served, phone):
    pg = phone
    pg.add_init_script("try { localStorage.removeItem('%s'); localStorage.removeItem('%s'); } catch (e) {}" % (PICKS_KEY, ANCHORS_KEY))
    # a saved position, so the list has something to draw
    pg.goto(served + "/")
    pg.wait_for_selector("#output .cat-heading", timeout=15000)
    # the switch lives in Settings, so its code arrives with manage.js
    pg.evaluate("() => _manageLoad().then(() => { _setHomeRailPick('continue', true); })")
    drawn = "() => ({ inline: document.querySelectorAll('#output [data-inline=\"continue\"]').length, rail: document.querySelectorAll('#home-rail [data-rail=\"continue\"], #home-rail').length > 0, sec: !!document.querySelector('#output > [data-inline=\"continue\"], #output .rail-sec[data-rail=\"continue\"]') })"
    # narrow window: the main column never carries it
    assert pg.evaluate(drawn)["inline"] == 0
    assert pg.evaluate("() => _homeInlinePicks().indexOf('continue')") == -1
    # wide window, side column off: still not in the main column
    pg.set_viewport_size({"width": 1700, "height": 900})
    pg.evaluate("() => _setHomeRail(false)")
    pg.wait_for_timeout(300)
    assert pg.evaluate("() => document.querySelectorAll('#output [data-inline=\"continue\"], #output .rail-sec[data-rail=\"continue\"]').length") == 0
    # wide, side column on: it is a rail list (its section appears once there is a position to continue)
    pg.evaluate("() => _setHomeRail(true)")
    pg.wait_for_selector("#home-rail", state="attached", timeout=5000)
    assert pg.evaluate("() => _homeRailShown() && _homeRailPicks().indexOf('continue') >= 0")
    assert pg.evaluate("() => document.querySelectorAll('#output > :not(#home-rail) [data-inline=\"continue\"]').length") == 0


def test_main_column_rows_are_category_rows_with_no_bordered_card(served, phone):
    pg = phone
    pg.add_init_script("try { localStorage.removeItem('%s'); localStorage.removeItem('%s'); } catch (e) {}" % (PICKS_KEY, ANCHORS_KEY))
    pg.goto(served + "/")
    pg.wait_for_selector("#output .cat-heading", timeout=15000)
    pg.wait_for_function("() => typeof collectionsCache !== 'undefined' && collectionsCache", timeout=15000)
    pg.evaluate("() => { collectionsCache.favorites = zimsCache.slice(0, 2).map(z => z.name); renderHome(); }")
    pg.wait_for_selector("#output .cat-heading", timeout=5000)
    got = pg.evaluate(
        """() => {
          var fav = [...document.querySelectorAll('#output .cat-heading')].find(h => h.textContent.indexOf('\u2605') === 0);
          var cs = e => { var c = getComputedStyle(e); return { border: c.borderTopWidth, shadow: c.boxShadow, bg: c.backgroundColor }; };
          var cat = document.querySelector('#output .cat-heading:not(:first-child)') || document.querySelector('#output .cat-heading');
          return { fav: !!fav, favStyle: fav && cs(fav), catStyle: cs(cat), cards: document.querySelectorAll('#output .rail-sec, #output .home-inline').length,
                   favColor: fav && getComputedStyle(fav).backgroundImage, catColor: getComputedStyle(cat).backgroundImage };
        }"""
    )
    assert got["fav"], got
    assert got["cards"] == 0, got  # no bordered card among the rows
    assert got["favStyle"] == got["catStyle"], got  # the head matches the category rows'
    assert got["favColor"] == got["catColor"], got
