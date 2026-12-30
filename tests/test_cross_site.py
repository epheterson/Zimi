"""A change asked for by another website's page is refused, with a password or without; Zimi's own pages, programs and a proxy
that hands on another Host are let through."""

import http.client
import os
import pathlib
import re
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import zimi.http as web  # noqa: E402
import zimi.manage as manage  # noqa: E402
import zimi.server as srv  # noqa: E402

JSON = {"Content-Type": "application/json"}
TEXT = {"Content-Type": "text/plain"}


@pytest.fixture
def post(tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "ZIM_DIR", str(tmp_path / "zims"))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(manage, "setup_pending", lambda: False)
    asked = []
    monkeypatch.setattr(web, "handle_manage_post", lambda h, parsed, data: (asked.append(parsed.path), h._json(200, {"ok": True})))
    httpd = srv.ZimiHTTPServer(("127.0.0.1", 0), srv.ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    here = "127.0.0.1:%d" % httpd.server_address[1]

    def send(headers, body='{"filename": "a.zim"}', method="POST", path="/manage/delete"):
        c = http.client.HTTPConnection(here, timeout=10)
        c.request(method, path, body=body, headers={k: v.replace("HERE", here) for k, v in headers.items()})
        r = c.getresponse()
        r.read()
        c.close()
        return r.status, len(asked)

    yield send
    httpd.shutdown()


@pytest.mark.parametrize(
    "headers",
    [
        {**TEXT, "Origin": "http://evil.example"},
        {**TEXT, "Origin": "null"},
        {"Content-Type": "application/x-www-form-urlencoded", "Origin": "http://evil.example"},
        {**TEXT, "Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"},
        {**TEXT, "Origin": "http://127.0.0.1:1", "Sec-Fetch-Site": "same-site"},
        {**JSON, "Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"},
        {"Origin": "http://evil.example"},
    ],
)
def test_another_sites_page_changes_nothing(post, headers):
    assert post(headers) == (403, 0)


@pytest.mark.parametrize(
    "headers",
    [
        {**JSON, "Origin": "http://HERE"},
        {**TEXT, "Origin": "http://HERE"},
        {**JSON, "Origin": "https://zimi.example", "Sec-Fetch-Site": "same-origin"},
        {**JSON, "Origin": "http://zimi.example"},  # a proxy that hands on its own Host
        JSON,
        {},  # a program
    ],
)
def test_our_own_pages_programs_and_proxies_are_let_through(post, headers):
    assert post(headers) == (200, 1)


def test_a_page_that_asks_first_is_not_answered():
    """What lets JSON from an unmatched Origin through: a browser asks before another site's page may send it."""
    assert not hasattr(srv.ZimHandler, "do_OPTIONS")


SENDER = re.compile(r"""method['"]?\s*:\s*['"](?:POST|PUT|PATCH)['"]""")


def _changes_sent(text):
    """(line, the call before it, its options) of every change a page sends."""
    for m in SENDER.finditer(text):
        start, depth = text.rfind("{", 0, m.start()), 0
        for end in range(start, len(text)):
            depth += {"{": 1, "}": -1}.get(text[end], 0)
            if not depth:
                break
        yield text.count("\n", 0, start) + 1, text[max(0, start - 90) : start], text[start : end + 1]


def test_every_change_the_app_sends_says_it_is_json():
    """manageFetch says it for its callers; every other sender says it itself."""
    package = pathlib.Path(srv.__file__).resolve().parent
    app = (package / "static" / "app.js").read_text(encoding="utf-8")
    assert "application/json" in app.split("function manageFetch(")[1].split("return fetch")[0]
    pages = [p for p in package.rglob("*") if p.suffix in (".js", ".html") and "pdfjs" not in p.parts]
    sent, bare = 0, []
    for page in pages:
        text = page.read_text(encoding="utf-8")
        for line, before, options in _changes_sent(text):
            sent += 1
            said = "application/json" in options or re.search(r"\bmanageFetch\([^;]*$", before)
            if not said and "headers: headers" in options:  # built a few lines above the call
                said = "application/json" in "\n".join(text.splitlines()[line - 8 : line])
            if not said:
                bare.append("%s:%d %s" % (page.name, line, options[:120]))
    assert sent > 80, sent
    assert not bare, bare


def test_the_refusal_is_answered_however_much_was_sent(post):
    assert post({**TEXT, "Origin": "http://evil.example"}, body="x" * 60_000) == (403, 0)


def test_a_deletion_is_judged_the_same(post):
    gone = {"method": "DELETE", "path": "/collections?name=mine", "body": None}
    assert post({"Origin": "http://evil.example"}, **gone) == (403, 0)
    assert post({}, **gone)[0] != 403
