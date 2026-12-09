"""Shared by the modules that build on own zim remove: what they take from it lives here, so no test module imports another."""

import json
import os
import pathlib
import sys
import threading
import urllib.error
import urllib.request
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import zimi.server as srv  # noqa: E402


@pytest.fixture
def served(tmp_path, monkeypatch):
    from http.server import ThreadingHTTPServer

    from zimi.http import ZimHandler

    # Fixture ZIMs only, in a scratch library: two small encyclopedias (Chess, Cat, the Moon),
    # so Home is not a single ZIM's page and an article can offer a game or the Almanac.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import make_wiki_games_fixture

    zdir = pathlib.Path(make_wiki_games_fixture.build(str(tmp_path)))  # tmp_path/zims
    monkeypatch.setenv("ZIMI_BUILTIN_ZIMS", "1")
    monkeypatch.setenv("ZIMI_OFFLINE", "1")  # (a test server makes no outbound call: the catalog redraw after an Add serves its stored copy, not after a network try)
    monkeypatch.delenv("ZIMI_APPS", raising=False)
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data" / "qids"), exist_ok=True)  # where a viewed article's Q-ID is learned
    srv.load_cache(force=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()


def _call(base, path, body=None):
    req = urllib.request.Request(
        base + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="GET" if body is None else "POST",
    )
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())
