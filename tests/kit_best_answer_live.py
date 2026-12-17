"""Shared by the modules that build on best answer live: what they take from it lives here, so no test module imports another."""

import os
import sys
import threading
import pytest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    import zimi.server as srv
    from conftest_zim import build_answer_fixture_zim, build_wiki_fixture_zim
    from zimi.http import ZimHandler

    tmp = tmp_path_factory.mktemp("best")
    zdir = tmp / "zims"
    zdir.mkdir()
    build_answer_fixture_zim(str(zdir / "wiki_en_test.zim"))
    build_wiki_fixture_zim(str(zdir / "almanac_en_test.zim"))  # a second source
    old = (srv.ZIM_DIR, srv.ZIMI_DATA_DIR, os.environ.get("ZIMI_OFFLINE"))
    os.environ["ZIMI_OFFLINE"] = "1"
    srv.ZIM_DIR = str(zdir)
    srv.ZIMI_DATA_DIR = str(tmp / "data")
    os.makedirs(srv.ZIMI_DATA_DIR, exist_ok=True)
    srv.load_cache(force=True)
    httpd = srv.ZimiHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    srv._search_cache_clear()
    from zimi import bestanswer

    bestanswer.cache_clear()
    srv.ZIM_DIR, srv.ZIMI_DATA_DIR = old[0], old[1]
    if old[2] is None:
        os.environ.pop("ZIMI_OFFLINE", None)
    else:
        os.environ["ZIMI_OFFLINE"] = old[2]


@pytest.fixture(autouse=True)
def fresh():
    import zimi.server as srv
    from zimi import bestanswer

    srv._search_cache_clear()
    bestanswer.cache_clear()
