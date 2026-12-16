"""Shared by the modules that build on reader view address: what they take from it lives here, so no test module imports another."""

import os
import sys
import threading
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zimi.renderer as renderer  # noqa: E402
import zimi.server as srv  # noqa: E402
PROSE = (
    "A paragraph long enough for Reader View to take the page, which wants a few "
    "hundred characters of real text before it calls something an article. "
) * 3
PAGE = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Plain</title></head>'
    "<body><main><h1>Plain</h1><p>%s</p><p>%s</p></main></body></html>" % (PROSE, PROSE)
)


@pytest.fixture
def served(tmp_path, monkeypatch):
    if not renderer.browser_available():
        pytest.skip("playwright + chromium are not usable here")
    from http.server import ThreadingHTTPServer

    from conftest_zim import _MediaItem
    from libzim.writer import Creator

    from zimi.http import ZimHandler

    zdir = tmp_path / "zims"
    zdir.mkdir()
    with Creator(str(zdir / "plainread_en_2026-01.zim")).config_indexing(False, "eng") as cr:
        cr.set_mainpath("A/index")
        cr.add_item(_MediaItem("A/index", "text/html", PAGE.encode()))
        for key, value in {
            "Name": "plainread_en",
            "Title": "Plain",
            "Language": "eng",
            "Description": "plain",
            "Date": "2026-01-01",
        }.items():
            cr.add_metadata(key, value)
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
