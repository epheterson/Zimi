"""Shared by the modules that build on phone polish live: what they take from it lives here, so no test module imports another."""

import os
import socket
import subprocess
import sys
import pytest
pytest.importorskip("playwright")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from games_wait import wait_for_server  # noqa: E402
PHONE = dict(
    viewport={"width": 390, "height": 844},
    device_scale_factor=2,
    is_mobile=True,
    has_touch=True,
    service_workers="block",
)
LONG = "a_file_with_a_rather_long_name_that_cannot_fit_beside_its_size.zim"


@pytest.fixture(scope="module")
def zimi(tmp_path_factory):
    from conftest_zim import build_fixture_zim, build_wiki_fixture_zim

    base = tmp_path_factory.mktemp("polish")
    zims, data, root = base / "zims", base / "data", base / "root"
    for d in (zims, data, root):
        d.mkdir()
    build_wiki_fixture_zim(str(zims / "wikipedia_en_test.zim"))
    build_fixture_zim(str(zims / "survival_en_test.zim"))
    for name in ("a.zim", LONG):
        (root / name).write_bytes(b"ZIM\x04" + b"\0" * 2048)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(
        os.environ,
        ZIMI_TORRENT="0",
        ZIMI_OFFLINE="1",
        ZIMI_RATE_LIMIT="1000000",
        ZIM_DIR=str(zims),
        ZIMI_DATA_DIR=str(data),
        ZIMI_CREATE_ROOT=str(root),
        ZIMI_MANAGE="1",
        ZIMI_MANAGE_OPEN="1",
    )
    env.pop("ZIMI_BUILTIN_ZIMS", None)  # the apps' tiles include Zimi's own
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
        yield "http://127.0.0.1:%d" % port
    finally:
        proc.terminate()
        proc.wait(timeout=20)
