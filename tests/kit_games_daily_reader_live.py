"""Shared by the modules that build on games daily reader live: what they take from it lives here, so no test module imports another."""

import json
import os
import socket
import sys
import urllib.request
import pytest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_offline_truth_live import Server  # noqa: E402
from tests.phonekit import PHONE_VIEW as PHONE  # noqa: E402
def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="module")
def zimi(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("daily-reader")
    (tmp / "zims").mkdir()
    (tmp / "data").mkdir()
    srv = Server(str(tmp / "zims"), str(tmp / "data"), _free_port())
    was = os.environ.get("ZIMI_BUILTIN_ZIMS")
    os.environ["ZIMI_BUILTIN_ZIMS"] = "1"   # the suite turns Zimi's own ZIMs off; this server needs ZimiGames
    try:
        srv.start()
    finally:
        if was is None:
            os.environ.pop("ZIMI_BUILTIN_ZIMS")
        else:
            os.environ["ZIMI_BUILTIN_ZIMS"] = was
    # A fresh install asks who may manage it: this one is open, as a test machine's is.
    req = urllib.request.Request(
        srv.base + "/manage/access",
        data=json.dumps(
            {"require_password": False, "remember": True, "open_confirm": True}
        ).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    urllib.request.urlopen(req).read()
    yield srv
    srv.stop()


def _game_frame(page, part):
    for _ in range(80):
        fr = next(
            (f for f in page.frames if f != page.main_frame and part in f.url), None
        )
        if fr:
            return fr
        page.wait_for_timeout(250)
    raise AssertionError(
        "no frame at " + part + ": " + str([f.url for f in page.frames])
    )
