"""The Offline Readiness panel: a checklist grouped by need, one row shape for every piece, one Get everything.

/manage/offline-ready and /manage/addons are answered by the test (nothing is fetched). Run: pytest tests/test_offline_panel_browser.py -v
"""

import json
import os
import sys
import threading

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import zimi.server as srv  # noqa: E402
from conftest_zim import build_fixture_zim  # noqa: E402
from zimi import http  # noqa: E402

from tests.phonekit import PHONE_VIEW as PHONE  # noqa: E402

DESKTOP = {"width": 1280, "height": 900}
MB = 1_000_000


@pytest.fixture
def base(tmp_path, monkeypatch):
    from http.server import ThreadingHTTPServer

    import zimi.renderer as renderer

    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    monkeypatch.setenv("ZIMI_OFFLINE", "1")
    monkeypatch.setenv("ZIMI_TORRENT", "0")
    zdir = tmp_path / "zims"
    zdir.mkdir()
    build_fixture_zim(str(zdir / "wikipedia_en_all_2026-10.zim"))
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), http.ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()


def _item(rid, need, here=False, size=0, **kw):
    r = {"id": rid, "group": "x", "need": need, "here": here, "bytes": size}
    if not here:
        r["get"] = {"path": "/manage/addons", "body": {"install": rid.split(":")[-1]}}
    r.update(kw)
    return r


def _addon(key, need, here=False, size=50 * MB, **kw):
    kw.setdefault("own", here)
    kw.setdefault("cancel", {"path": "/manage/addons", "body": {"cancel": True}})
    if here:
        kw.setdefault("remove", {"path": "/manage/addons", "body": {"remove": key}})
    kw.setdefault("requires", [])
    return _item("addon:" + key, need, here, size, key=key, **kw)


class Fake:
    """The two endpoints; ``items`` is what offline.py would answer, in its order."""

    def __init__(self, items=None):
        self.items = items if items is not None else [
            _addon("ocr", "read", size=120 * MB),
            _item("voices", "listen", size=63 * MB, lang="en", engine=None, have_langs=[]),
            _item("maps", "maps", choose=True, size_kind="varies", get=None),
            _item("almanac_hd", "sky", size=800 * MB),
            _item("satellites", "sky", size_kind="small", keep={"path": "/manage/satellites", "mode": "ask", "locked": None}),
            _addon("browser", "create", size=300 * MB),
            _addon("video", "create", here=True, size=70 * MB),
        ]
        self.posts = []

    def row(self, key):
        return [r for r in self.items if r.get("key") == key][0]

    def row_by_id(self, rid):
        return [r for r in self.items if r["id"] == rid][0]

    def addons(self):
        return {
            "supported": True,
            "mode": "ask",
            "locked": False,
            "env": "ZIMI_ADDONS",
            "choices": ["ask", "auto", "never"],
            "addons": [
                {"key": r["key"], "size": r["bytes"], "ready": r["here"], "own": r["here"], "requires": []}
                for r in self.items
                if r.get("key")
            ],
            "delegated": [],
        }

    def handle_offline(self, route):
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"offline": False, "items": self.items, "config_kept": None}),
        )

    def handle_addons(self, route):
        req = route.request
        if req.method == "POST":
            body = json.loads(req.post_data or "{}")
            self.posts.append(body)
            if body.get("install"):
                row = self.row(body["install"])
                row.update(busy=True, done=10, total=100, step="")
        route.fulfill(status=200, content_type="application/json", body=json.dumps(self.addons()))


def _open(pw, base, fake, scheme="dark", viewport=PHONE):
    br = pw.chromium.launch()
    pg = br.new_context(viewport=viewport, color_scheme=scheme, service_workers="block").new_page()
    pg.route("**/manage/offline-ready*", fake.handle_offline)
    pg.route("**/manage/addons", fake.handle_addons)
    pg.goto(base + "/")
    pg.wait_for_selector("#q")
    pg.evaluate("() => { var o = document.getElementById('setup-overlay'); if (o) o.remove(); }")
    pg.evaluate("() => enterManage(null, 'library')")
    pg.wait_for_selector(".offline-fold", state="attached", timeout=30000)
    pg.evaluate("() => { document.querySelector('.offline-fold').open = true; }")
    pg.wait_for_selector("#ms-offline-ready .offline-row", timeout=30000)
    return br, pg


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_groups_in_order_and_every_row_has_the_same_parts(base, viewport):
    from playwright.sync_api import sync_playwright

    fake = Fake()
    with sync_playwright() as pw:
        br, pg = _open(pw, base, fake, viewport=viewport)
        needs = pg.evaluate("() => [...document.querySelectorAll('#ms-offline-ready .offline-group')].map(g => g.dataset.need)")
        assert needs == ["read", "listen", "maps", "sky", "create"]
        heads = pg.evaluate("() => [...document.querySelectorAll('.offline-head-title')].map(h => h.textContent)")
        assert heads == ["Read", "Listen", "Maps", "Sky", "Create"]
        rows = pg.evaluate(
            """() => [...document.querySelectorAll('#ms-offline-ready .offline-row')].map(r => ({
                 id: r.dataset.offline,
                 title: r.querySelector('.share-row-title').textContent.trim(),
                 descs: [...r.querySelectorAll('.share-row-desc')].map(d => d.textContent.trim()),
                 btns: [...r.querySelectorAll('button')].map(b => b.textContent.trim()),
                 btnClass: [...r.querySelectorAll('button')].map(b => b.className),
               }))"""
        )
        assert len(rows) == 7
        for r in rows:
            # name, what it is for, then the state line with its size: three non-empty lines, never a stray value
            assert r["title"] and len(r["descs"]) == 2 and all(r["descs"]), r
        state = {r["id"]: r["descs"][1] for r in rows}
        assert state["voices"] == "Not here · " + pg.evaluate("(n) => fmtBytes(n)", 63 * MB)
        assert state["maps"] == "None here · Varies"
        assert state["satellites"] == "Out of date · Small"
        assert state["addon:video"].startswith("Ready")
        # one verb: every fetch is "Get", the map's is "Choose", and they are all the same button
        labels = {r["id"]: r["btns"] for r in rows}
        assert labels["voices"] == labels["addon:ocr"] == labels["almanac_hd"] == labels["addon:browser"] == ["Get"]
        assert labels["maps"] == ["Choose"] and labels["satellites"] == ["Get"]
        assert {c for r in rows for c in r["btnClass"] if "addon-x" not in c} == {"lang-banner-btn"}
        # the voice names its kind and its language
        voice = [r for r in rows if r["id"] == "voices"][0]["descs"][0]
        assert "English" in voice and "Clear" in voice
        assert pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        assert "offline_" not in pg.inner_text("#ms-offline-ready") and "addon_" not in pg.inner_text("#ms-offline-ready")
        br.close()


def test_get_everything_covers_every_row_with_a_get_and_its_total_is_their_sum(base):
    from playwright.sync_api import sync_playwright

    fake = Fake()
    with sync_playwright() as pw:
        br, pg = _open(pw, base, fake)
        # Every missing row with a Get, Create's tools included: ocr 120 + voices 63 + almanac_hd 800 + browser 300
        # (maps is the person's to choose, satellites is small, video is here)
        covered = (120 + 63 + 800 + 300) * MB
        assert pg.inner_text("#offline-get-all") == "Get everything (%s)" % pg.evaluate("(n) => fmtBytes(n)", covered)
        # the total is the sizes of the rows that have a Get, read off the page, not a second tally
        shown = pg.evaluate(
            """() => [...document.querySelectorAll('#ms-offline-ready .offline-row')].filter(r => r.querySelector('button:not(.addon-x)')
                 && r.dataset.offline !== 'maps' && r.dataset.offline !== 'satellites').map(r => r.dataset.offline)"""
        )
        assert sorted(shown) == ["addon:browser", "addon:ocr", "almanac_hd", "voices"]
        assert pg.evaluate("() => _offlineSizeSum(_offlineGettable(_offlineRows(_offlineData, _offlineOpts)))") == covered
        # one button, no second one under Create, no sub-line naming what it includes
        assert pg.locator("#ms-offline-ready .set-btn").count() == 1
        assert pg.locator(".offline-all-incl, #offline-get-create").count() == 0
        assert "Includes" not in pg.inner_text("#ms-offline-ready")
        assert "Only needed to make your own ZIMs" in pg.inner_text(".offline-group[data-need=create]")
        br.close()


def test_a_second_press_does_not_start_a_second_install(base):
    from playwright.sync_api import sync_playwright

    fake = Fake()
    with sync_playwright() as pw:
        br, pg = _open(pw, base, fake)
        pg.evaluate(
            "() => { var b = document.querySelector('[data-addon=browser] button'); b.click(); b.click(); _offlineGetRow('addon:browser'); }"
        )
        pg.wait_for_selector("[data-addon=browser][data-state=downloading]")
        assert [p for p in fake.posts if p.get("install")] == [{"install": "browser"}]
        br.close()


@pytest.mark.parametrize("scheme", ["dark", "light"])
def test_every_state_is_the_same_row_height(base, scheme):
    from playwright.sync_api import sync_playwright

    live = {"busy": True, "done": 40, "total": 100, "step": ""}
    cases = {
        "idle": {},
        "downloading": dict(live),
        "installing": dict(live, step="build"),
        "cancelling": dict(live, cancelling=True),
        "ready": {"here": True, "own": True},
        "failed": {"error": "OSError: x"},
    }
    heights = {}
    with sync_playwright() as pw:
        for state, extra in cases.items():
            fake = Fake([_addon("browser", "create", **extra)])
            if extra.get("here"):
                fake.items[0].pop("get", None)
            br, pg = _open(pw, base, fake, scheme)
            pg.wait_for_selector("[data-addon=browser]")
            assert pg.get_attribute("[data-addon=browser]", "data-state") == state
            heights[state] = pg.evaluate("() => document.querySelector('[data-addon=browser]').getBoundingClientRect().height")
            assert pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
            br.close()
    assert max(heights.values()) - min(heights.values()) <= 1, heights


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_ready_checks_form_one_right_column_with_the_cross_under_each(base, viewport):
    from playwright.sync_api import sync_playwright

    fake = Fake([
        _addon("ocr", "read", here=True, size=120 * MB),
        _addon("video", "create", here=True, size=70 * MB),
        _addon("browser", "create", here=True, size=300 * MB),
    ])
    with sync_playwright() as pw:
        br, pg = _open(pw, base, fake, viewport=viewport)
        boxes = pg.evaluate(
            """() => [...document.querySelectorAll('#ms-offline-ready .offline-row')].map(r => {
                 const t = r.querySelector('.addon-tick').getBoundingClientRect();
                 const x = r.querySelector('.addon-x').getBoundingClientRect();
                 const row = r.getBoundingClientRect();
                 return {tickCx: t.x + t.width / 2, xCx: x.x + x.width / 2, tickBottom: t.bottom, xTop: x.top,
                         right: row.right, h: row.height, pad: parseFloat(getComputedStyle(r).paddingTop)};
               })"""
        )
        assert len(boxes) == 3
        # the checks are one column, and each cross sits directly under its check
        assert max(b["tickCx"] for b in boxes) - min(b["tickCx"] for b in boxes) <= 1, boxes
        for b in boxes:
            assert abs(b["tickCx"] - b["xCx"]) <= 1 and b["xTop"] >= b["tickBottom"] - 1, b
            assert b["pad"] <= 6, b
        br.close()
