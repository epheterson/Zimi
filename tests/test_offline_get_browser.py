"""Offline Readiness, the way a Get behaves: it answers the tap at once, a failure shows on its row, one cross per row,
one verb while fetching, and the satellite row's keep-up-to-date switch.

The endpoints are answered by the test (nothing is fetched); a Get's own request is held until the test lets it go.
Run: pytest tests/test_offline_get_browser.py -v
"""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from tests.phonekit import PHONE_VIEW as PHONE  # noqa: E402
from tests.test_offline_panel_browser import DESKTOP, MB, Fake, _addon, _item, base, _open  # noqa: E402,F401

GET_PATHS = {
    "addon:ocr": "**/manage/addons",
    "voices": "**/manage/voices/download",
    "almanac_hd": "**/manage/almanac-hd",
    "satellites": "**/manage/satellites/refresh",
}


def _toast_shown(pg):
    return pg.evaluate("() => [...document.body.children].some(e => e.style && e.style.zIndex === '300')")


def _hold(pg, fake, held):
    """Every Get's POST waits in ``held``; the status reads still answer."""

    def hold(route):
        if route.request.method == "POST":
            held.append(route)
        else:
            fake.handle_addons(route)

    pg.route("**/manage/addons", hold)
    for pat in set(GET_PATHS.values()) - {GET_PATHS["addon:ocr"]}:
        pg.route(pat, lambda route: held.append(route))


@pytest.mark.parametrize("rid", sorted(GET_PATHS))
@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_a_get_is_a_spinner_in_the_frame_of_the_tap_before_the_request_returns(base, rid, viewport):
    from playwright.sync_api import sync_playwright

    fake = Fake()
    fake.row_by_id(rid)["get"]["path"] = GET_PATHS[rid][2:]
    held = []
    with sync_playwright() as pw:
        br, pg = _open(pw, base, fake, viewport=viewport)
        _hold(pg, fake, held)
        seen = pg.evaluate(
            """(id) => new Promise(res => {
                 var row = () => document.querySelector('[data-offline="' + id + '"]');
                 row().querySelector('button').click();
                 var now = row();
                 var sync = { state: now.dataset.state, spinner: !!now.querySelector('.addon-x-working .spinner-inline'),
                              gets: [...now.querySelectorAll('button')].filter(b => b.textContent.trim() === 'Get').length };
                 requestAnimationFrame(() => res({ sync: sync, frame: row().dataset.state, text: row().querySelector('.addon-state').textContent }));
               })""",
            rid,
        )
        assert seen["sync"] == {"state": "starting", "spinner": True, "gets": 0}, seen
        assert seen["frame"] == "starting" and seen["text"].startswith("Downloading"), seen
        # and the request was still out: the answer did not wait for it
        for _ in range(60):
            if held:
                break
            pg.wait_for_timeout(50)
        assert held, "the Get's request never went out"
        assert pg.get_attribute('[data-offline="%s"]' % rid, "data-state") == "starting"
        br.close()


def test_get_everything_answers_the_tap_at_once_too(base):
    from playwright.sync_api import sync_playwright

    fake = Fake()
    held = []
    with sync_playwright() as pw:
        br, pg = _open(pw, base, fake)
        _hold(pg, fake, held)
        seen = pg.evaluate(
            """() => { document.querySelector('#offline-get-all').click(); var b = document.querySelector('#offline-get-all');
                 return { disabled: b.disabled, spinner: !!b.querySelector('.spinner-inline'), text: b.textContent.trim(),
                          first: document.querySelector('[data-state=starting]') && document.querySelector('[data-state=starting]').dataset.offline }; }"""
        )
        assert seen["disabled"] and seen["spinner"] and seen["text"].startswith("Downloading"), seen
        assert seen["first"], seen
        assert "Getting" not in pg.inner_text("#ms-offline-ready")
        br.close()


def test_a_failed_get_says_why_on_its_row_and_raises_no_toast(base):
    from playwright.sync_api import sync_playwright

    fake = Fake([_addon("singlefile", "create", error="browser", requires=["browser"]), _addon("browser", "create")])
    with sync_playwright() as pw:
        br, pg = _open(pw, base, fake)
        row = '[data-addon=singlefile]'
        assert pg.get_attribute(row, "data-state") == "failed"
        assert pg.inner_text(row + " .addon-state") == "The browser it needs wouldn't start here"
        assert pg.inner_text(row + " button") == "Retry"
        assert "Couldn't add it" not in pg.inner_text("#ms-offline-ready")
        # a refusal on the tap is worded on the row as well
        pg.route("**/manage/addons", lambda r: r.fulfill(status=409, content_type="application/json", body="{}") if r.request.method == "POST" else fake.handle_addons(r))
        pg.evaluate("() => _offlineGetRow('addon:browser')")
        pg.wait_for_function("() => document.querySelector('[data-addon=browser]').dataset.state === 'failed'")
        assert pg.inner_text("[data-addon=browser] .addon-state") == "Downloads are turned off"
        assert not _toast_shown(pg)
        br.close()


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_get_and_retry_share_a_width_the_column_stays_by_the_text_and_the_switch_lines_up(base, viewport):
    from playwright.sync_api import sync_playwright

    items = [
        _addon("singlefile", "create", error="browser", requires=["browser"]),
        _addon("browser", "create", size=300 * MB),
        _item("satellites", "sky", size_kind="small", keep={"path": "/manage/satellites", "mode": "ask", "locked": None}, get={"path": "/manage/satellites/refresh", "body": {}}),
    ]
    with sync_playwright() as pw:
        br, pg = _open(pw, base, Fake(items), viewport=viewport)
        m = pg.evaluate(
            """() => {
                 var q = s => document.querySelector(s).getBoundingClientRect();
                 var retry = q('[data-addon=singlefile] .addon-act button'), get = q('[data-addon=browser] .addon-act button');
                 var sw = q('[data-offline=satellites] .offline-keep .switch'), sat = q('[data-offline=satellites] .addon-act button');
                 var row = q('[data-addon=browser]');
                 return { retry: retry.width, get: get.width, swRight: sw.right, satRight: sat.right, rowW: row.width };
               }"""
        )
        assert abs(m["retry"] - m["get"]) < 0.5, m
        assert abs(m["swRight"] - m["satRight"]) < 0.5, m
        if viewport is DESKTOP:
            assert m["rowW"] <= 40 * 16 + 1, m
        br.close()


def test_the_held_scanned_pdfs_row_says_where_to_turn_reading_on(base):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        br, pg = _open(pw, base, Fake([_addon("ocr", "read", size=120 * MB)]))
        pg.evaluate("() => { _ocrLast = { mode: 'never' }; _offlinePaint(); }")
        text = pg.inner_text('[data-offline="addon:ocr"] .addon-state')
        assert "Turn it on in the setting below" in text, text
        br.close()


def test_a_piece_that_needs_another_names_it_with_its_size(base):
    from playwright.sync_api import sync_playwright

    fake = Fake([_addon("browser", "create", size=300 * MB), _addon("singlefile", "create", size=50 * MB, requires=["browser"])])
    with sync_playwright() as pw:
        br, pg = _open(pw, base, fake)
        text = pg.inner_text("[data-addon=singlefile] .addon-state")
        assert "Needs Browser (%s)" % pg.evaluate("(n) => fmtBytes(n)", 300 * MB) in text, text
        br.close()


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_one_remove_control_in_one_place_on_exactly_the_rows_that_can_be_removed(base, viewport):
    from playwright.sync_api import sync_playwright

    items = [
        _addon("ocr", "read", here=True),
        _item("voices", "listen", here=True, lang="en", engine="piper", have_langs=["en"]),
        _item("maps", "maps", here=True, choose=True, size_kind="varies", zim="alps"),
        _item("almanac_hd", "sky", here=True, size=800 * MB, remove={"path": "/manage/almanac-hd", "body": {"remove": True}}),
        _item("satellites", "sky", here=True, size_kind="small", keep={"path": "/manage/satellites", "mode": "ask", "locked": None}),
        _addon("video", "create", here=True),
    ]
    with sync_playwright() as pw:
        br, pg = _open(pw, base, Fake(items), viewport=viewport)
        rows = pg.evaluate(
            """() => [...document.querySelectorAll('#ms-offline-ready .offline-row')].map(r => {
                 var x = r.querySelector('.addon-x'), box = r.getBoundingClientRect(), xb = x && x.getBoundingClientRect();
                 return { id: r.dataset.offline, x: !!x, gap: xb ? Math.round(box.right - xb.right) : null, label: x && x.getAttribute('aria-label') };
               })"""
        )
        has = {r["id"]: r["x"] for r in rows}
        assert has == {"addon:ocr": True, "voices": False, "maps": False, "almanac_hd": True, "satellites": False, "addon:video": True}, rows
        gaps = {r["gap"] for r in rows if r["x"]}
        assert len(gaps) == 1, rows  # the same distance from the row's edge on every row
        assert {r["label"] for r in rows if r["x"]} == {"Remove"}
        br.close()


def test_a_cross_cancels_while_coming_and_the_same_place_removes_once_here(base):
    from playwright.sync_api import sync_playwright

    live = {"busy": True, "done": 30, "total": 100}
    items = [_addon("ocr", "read", **live), _item("almanac_hd", "sky", size=800 * MB, cancel={"path": "/manage/almanac-hd", "body": {"cancel": True}}, **live)]
    with sync_playwright() as pw:
        br, pg = _open(pw, base, Fake(items))
        for rid in ("addon:ocr", "almanac_hd"):
            assert pg.get_attribute('[data-offline="%s"]' % rid, "data-state") == "downloading"
            assert pg.get_attribute('[data-offline="%s"] .addon-x' % rid, "aria-label") == "Cancel"
            assert "Downloading" in pg.inner_text('[data-offline="%s"] .addon-state' % rid)
        assert "Getting" not in pg.inner_text("#ms-offline-ready")
        br.close()


def test_the_satellite_row_offers_keeping_up_to_date_as_a_switch_on_the_row(base):
    from playwright.sync_api import sync_playwright

    fake = Fake()
    fake.row_by_id("satellites")["get"] = {"path": "/manage/satellites/refresh", "body": {}}
    posts = []

    def sat(route):
        if route.request.method == "POST":
            posts.append(json.loads(route.request.post_data or "{}"))
            fake.row_by_id("satellites")["keep"]["mode"] = posts[-1]["mode"]
        route.fulfill(status=200, content_type="application/json", body="{}")

    with sync_playwright() as pw:
        br, pg = _open(pw, base, fake)
        pg.route("**/manage/satellites", sat)
        pg.route("**/manage/satellites/refresh", lambda r: r.fulfill(status=200, content_type="application/json", body="{}"))
        row = '[data-offline="satellites"]'
        assert "Keep up to date" in pg.inner_text(row)
        box = pg.locator(row + " input[role=switch]")
        assert not box.is_checked()
        box.evaluate("el => el.click()")
        pg.wait_for_function("() => document.querySelector('[data-offline=satellites] input[role=switch]').checked")
        assert posts == [{"mode": "auto"}]
        # no other row has the switch
        assert pg.locator("#ms-offline-ready input[role=switch]").count() == 1
        br.close()


def test_the_switch_is_hidden_offline_and_disabled_when_the_environment_sets_it(base):
    from playwright.sync_api import sync_playwright

    for locked, hidden in (("offline", True), ("env", False)):
        fake = Fake()
        fake.row_by_id("satellites")["keep"]["locked"] = locked
        with sync_playwright() as pw:
            br, pg = _open(pw, base, fake)
            sw = pg.locator('[data-offline="satellites"] input[role=switch]')
            assert (sw.count() == 0) is hidden
            if not hidden:
                assert sw.is_disabled()
            br.close()
