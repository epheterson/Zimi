"""Shared by the modules that build on keep flow live: what they take from it lives here, so no test module imports another."""

import os
import shutil
import sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tests.kit_keep_phone_live as kp  # noqa: E402
import tests.kit_keep_resume_live as rs  # noqa: E402
from tests.kit_keep_phone_live import (
    _device,
    poll,
    pw,
    shot,
    wait_shell_kept,
)  # noqa: E402,F401
from tests.kit_offline_truth_live import Server, _free_port  # noqa: E402


@pytest.fixture
def world(tmp_path):
    zims, data = tmp_path / "zims", tmp_path / "data"
    zims.mkdir()
    data.mkdir()
    kp.wf.build_library(str(zims))
    if os.path.exists(rs.REAL):
        shutil.copy(rs.REAL, zims)
    srv = Server(str(zims), str(data), _free_port())
    srv.start()
    proxy = rs.SlowProxy(srv.port, _free_port())
    yield srv, proxy
    proxy.stop()
    srv.stop()


def phone(pw):
    dev = _device(pw)
    dev["viewport"] = {"width": 390, "height": 844}
    br = pw.chromium.launch()
    return br, br.new_context(**dev)


def open_menu(pg, zim):
    pg.evaluate(
        "(z) => document.querySelector(`.stat-card[data-zim='${z}']`).scrollIntoView({block: 'center'})",
        zim,
    )
    pg.wait_for_timeout(300)
    x, y = pg.evaluate(
        "(z) => { const r = document.querySelector(`.stat-card[data-zim='${z}']`).getBoundingClientRect(); return [r.left + 80, r.top + r.height / 2]; }",
        zim,
    )
    pg.mouse.click(x, y, button="right")
    pg.wait_for_selector("#zim-ctx-menu.visible", timeout=5000)


def library(pw, world):
    srv, proxy = world
    br, ctx = phone(pw)
    pg = ctx.new_page()
    pg.goto(proxy.base + "/", wait_until="load")
    pg.wait_for_selector(".stat-card", timeout=30000)
    wait_shell_kept(pg)
    pg.wait_for_function("() => typeof _keepStart === 'function'")
    pg.evaluate("() => _keepLoad()")
    return br, ctx, pg


def menu_labels(pg):
    return pg.evaluate(
        "() => [...document.querySelectorAll('#zim-ctx-menu .ctx-item')].map(e => e.innerText.trim())"
    )
