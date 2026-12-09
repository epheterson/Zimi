"""A tile's menu opens on a long press and a right click, and Delete is never its last row.

Deleting the ZimiGames ZIM also takes what the games kept (this browser's saves, the copy the worker kept, the signed-in
person's copy on the server); deleting any other ZIM leaves all of that alone.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_tile_menu_delete.py -v
"""

import os
import socket
import subprocess
import sys

import pytest
from tests.phonekit import phone_args, PHONE_VIEW  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

LAST_ROW = "() => { const m = document.getElementById('zim-ctx-menu'); const r = m.querySelectorAll('.ctx-item'); return r[r.length - 1].getAttribute('data-action'); }"


def _server_env(base, port):
    return dict(
        os.environ,
        ZIMI_TORRENT="0",
        ZIMI_OFFLINE="1",
        ZIMI_MANAGE_OPEN="1",
        ZIMI_RATE_LIMIT="1000000",
        ZIM_DIR=str(base / "zims"),
        ZIMI_DATA_DIR=str(base / "data"),
        ZIMI_PORT=str(port),
    )


@pytest.fixture(scope="module")
def zimi(tmp_path_factory):
    pytest.importorskip("playwright")
    from games_wait import wait_for_server
    from make_about_fixtures import page, write_zim

    base = tmp_path_factory.mktemp("tilemenu")
    (base / "zims").mkdir()
    (base / "data").mkdir()
    write_zim(
        str(base / "zims" / "water_2026-01.zim"),
        {"Title": "Water", "Name": "water", "Language": "eng"},
        [("index.html", "Water", page("Water", "wet"))],
    )
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = _server_env(base, port)
    env.pop("ZIMI_BUILTIN_ZIMS", None)
    proc = subprocess.Popen(
        [sys.executable, "-m", "zimi", "serve", "--port", str(port)],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        if not wait_for_server(port):
            pytest.skip("zimi did not start")
        yield "http://127.0.0.1:%d/" % port
    finally:
        proc.terminate()
        proc.wait(timeout=20)


def _home(pw_page, url):
    pw_page.goto(url)
    pw_page.wait_for_selector("#output .apps-grid .stat-card[data-app='games']", timeout=60000)


def _seed(pw_page):
    pw_page.evaluate("navigator.serviceWorker.ready.then(() => 1)")
    pw_page.evaluate(
        """async () => {
          localStorage.setItem('zimi.games.save.demo', '{"a":1}');
          localStorage.setItem('zimi.zimcity.city', '{"b":2}');
          localStorage.setItem('zimi.unrelated', 'keep');
          for (const k of await caches.keys()) {
            const c = await caches.open(k);
            await c.put('/w/zimi_games/seed.html', new Response('g'));
            await c.put('/w/zimi_almanac/seed.html', new Response('a'));
          }
        }"""
    )


def _kept(pw_page):
    return pw_page.evaluate(
        """async () => {
          const out = { ls: Object.keys(localStorage).filter(k => k.startsWith('zimi.')).sort(), games: 0, almanac: 0 };
          for (const k of await caches.keys()) {
            const c = await caches.open(k);
            if (await c.match('/w/zimi_games/seed.html')) out.games++;
            if (await c.match('/w/zimi_almanac/seed.html')) out.almanac++;
          }
          return out;
        }"""
    )


def _confirm_text(pw_page):
    pw_page.wait_for_selector(".pw-confirm.open #ac-ok", timeout=10000)
    return pw_page.inner_text(".pw-confirm .pw-box")


def test_right_click_opens_menu_and_delete_is_not_last(zimi):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        _home(pg, zimi)
        for sel in ("#output .stat-card[data-app='games']", "#output .stat-card[data-zim='water']"):
            card = pg.locator(sel).first
            card.click(button="right")
            pg.wait_for_selector(".ctx-item[data-action='delete']", timeout=10000)
            assert pg.evaluate(LAST_ROW) in ("about", "about-app"), sel  # About is last on apps and ZIMs alike
            pg.keyboard.press("Escape")
        b.close()


def test_long_press_opens_menu_and_delete_is_not_last(zimi):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(**phone_args(PHONE_VIEW))
        pg = ctx.new_page()
        _home(pg, zimi)
        box = pg.locator("#output .stat-card[data-app='games']").first.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        cdp = ctx.new_cdp_session(pg)
        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        pg.wait_for_timeout(700)
        pg.wait_for_selector(".ctx-item[data-action='delete']", timeout=10000)
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        assert pg.evaluate(LAST_ROW) != "delete"
        b.close()


def test_deleting_games_clears_its_saves_and_another_zim_does_not(zimi):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        _home(pg, zimi)
        _seed(pg)
        before = _kept(pg)
        assert before["games"] >= 1 and before["almanac"] >= 1

        # Another ZIM: the games' saves stay.
        pg.locator("#output .stat-card[data-zim='water']").first.click(button="right")
        pg.click(".ctx-item[data-action='delete']")
        assert "saved games" not in _confirm_text(pg)
        pg.click("#ac-ok")
        pg.wait_for_timeout(1500)
        assert _kept(pg) == before

        # The games ZIM: the confirm says so, then the saves and the kept copy go; the Almanac's stay.
        pg.locator("#output .stat-card[data-app='games']").first.click(button="right")
        pg.click(".ctx-item[data-action='delete']")
        assert "saved games" in _confirm_text(pg)
        pg.click("#ac-ok")
        pg.wait_for_function("() => !Object.keys(localStorage).some(k => k.startsWith('zimi.games.'))", timeout=15000)
        after = None
        for _ in range(30):
            after = _kept(pg)
            if after["games"] == 0:
                break
            pg.wait_for_timeout(300)
        assert after["games"] == 0
        assert after["almanac"] == before["almanac"]
        assert after["ls"] == ["zimi.unrelated"] or "zimi.unrelated" in after["ls"]
        assert not any(k.startswith(("zimi.games.", "zimi.zimcity.")) for k in after["ls"])
        b.close()


def test_server_forgets_the_deleters_games_only(tmp_path, monkeypatch):
    import zimi.server as srv
    from zimi import manage, users

    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path))
    users.GAMES.write("ann", {"rev": 1, "settings": {"zimi.games.x": {"v": "1", "r": 1}}})
    users.GAMES.write("bob", {"rev": 1, "settings": {"zimi.games.x": {"v": "2", "r": 1}}})
    monkeypatch.setattr(users, "games_data_owner", lambda h: "ann")
    manage._forget_games_saves(object(), "water")
    assert users.GAMES.load("ann")["settings"]
    manage._forget_games_saves(object(), "zimi_games")
    assert users.GAMES.load("ann")["settings"] == {}
    assert users.GAMES.load("bob")["settings"]
