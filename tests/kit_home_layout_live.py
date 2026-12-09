"""Shared by the modules that build on home layout live: what they take from it lives here, so no test module imports another."""

import json
import os
import sys
import threading
import time
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zimi.renderer as renderer  # noqa: E402
import zimi.server as srv  # noqa: E402
from tests.kit_home_apps_live import HOME, LIBRARY  # noqa: E402
# More of one kind, so a category holds a full row at the widest width.
MORE = [
    ("devdocs_en_%s_2026-01.zim" % n, {"Name": "devdocs_en_%s" % n, "Title": n.title()})
    for n in ("python", "javascript", "rust", "go", "bash")
]
FAVORITES = ["devdocs_en_python", "devdocs_en_rust"]
WIDTHS = {
    390: (
        dict(
            viewport={"width": 390, "height": 844},
            is_mobile=True,
            has_touch=True,
            device_scale_factor=3,
        ),
        1,
    ),
    820: (
        dict(viewport={"width": 820, "height": 1180}, is_mobile=True, has_touch=True),
        2,
    ),
    1280: (dict(viewport={"width": 1280, "height": 800}), 3),
    1600: (dict(viewport={"width": 1600, "height": 1000}), 4),
    1920: (dict(viewport={"width": 1920, "height": 1080}), 4),
}


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    from conftest_zim import build_fixture_zim

    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("homelayout")
    zdir, data = tmp / "zims", tmp / "data"
    zdir.mkdir()
    data.mkdir()
    for filename, meta, _ in LIBRARY:
        build_fixture_zim(str(zdir / filename), meta)
    for filename, meta in MORE:
        build_fixture_zim(str(zdir / filename), meta)
    (data / "collections.json").write_text(
        json.dumps({"version": 1, "favorites": FAVORITES, "collections": {}}),
        encoding="utf-8",
    )
    mp = pytest.MonkeyPatch()
    mp.setenv("ZIMI_APPS", ",".join(srv.APP_NAMES))
    mp.setattr(srv, "ZIM_DIR", str(zdir))
    mp.setattr(srv, "ZIMI_DATA_DIR", str(data))
    srv.load_cache(force=True)
    # CrashCourse's new build landed an hour ago: ZimiTube wears the dot.
    for z in srv._zim_list_cache:
        z["first_seen"] = time.time() - 60 * 86400
        z["updated_at"] = time.time() - 3600 if z["name"] == "crashcourse" else None
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    mp.undo()
