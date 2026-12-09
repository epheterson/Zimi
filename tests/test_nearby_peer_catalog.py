"""Files a nearby Zimi offers carry the catalog details of its feed; a peer
without a feed falls back to its bare /list.

Run: pytest tests/test_nearby_peer_catalog.py -v
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import zimi.p2p_discovery as disc  # noqa: E402

BODY = bytes(range(256)) * 32
TORRENT = b"d4:infod6:lengthi8192e4:name4:testee"


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _put_peer(name, port, host="127.0.0.1"):
    disc._peers[f"{name}._zimi._tcp.local."] = {
        "name": name,
        "host": host,
        "port": port,
        "bt_port": 6881,
        "version": "1.16",
        "zim_count": 1,
        "last_seen": time.time(),
    }


@pytest.fixture(autouse=True)
def _reset():
    disc._reset_for_tests()
    disc._peer_list_cache.clear()
    yield
    disc._reset_for_tests()
    disc._peer_list_cache.clear()


@pytest.fixture
def feed_server():
    """A second Zimi process that holds one ZIM and its torrent."""
    # Windows keeps the log open while a grandchild of the server lives on a moment; the folder going is not what is tested.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        zdir = os.path.join(tmp, "zims")
        ddir = os.path.join(tmp, "data")
        os.makedirs(zdir)
        os.makedirs(os.path.join(ddir, "bt", "torrents"))
        with open(os.path.join(zdir, "demo_en_all_nopic_2025-03.zim"), "wb") as f:
            f.write(BODY)
        with open(os.path.join(ddir, "bt", "torrents", "demo_en_all_nopic_2025-03.zim.torrent"), "wb") as f:
            f.write(TORRENT)
        port = _free_port()
        env = dict(
            os.environ,
            ZIM_DIR=zdir,
            ZIMI_DATA_DIR=ddir,
            ZIMI_OFFLINE="1",
            ZIMI_TORRENT="0",
            ZIMI_PEER_SHARE="1",
            ZIMI_BUILTIN_ZIMS="0",
        )
        log = open(os.path.join(tmp, "a.log"), "wb")
        proc = subprocess.Popen(
            [sys.executable, "-m", "zimi", "serve", "--port", str(port)],
            cwd=ROOT, env=env, stdout=log, stderr=log,
        )
        try:
            deadline = time.time() + 60
            while time.time() < deadline:
                assert proc.poll() is None, "server exited"
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/catalog/search", timeout=3).read()
                    break
                except OSError:
                    time.sleep(0.5)
            else:
                pytest.fail("server never answered")
            yield port
        finally:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
            log.close()


def test_peer_rows_carry_the_feeds_details(feed_server):
    _put_peer("zimi-other", feed_server)
    rows = disc.fetch_peer_list("zimi-other")
    assert rows, "the peer's library came back empty"
    r = next(x for x in rows if x["file"] == "demo_en_all_nopic_2025-03.zim")
    assert r["size_bytes"] == len(BODY)
    assert r["date"] == "2025-03-01"
    assert r["flavour"] == "nopic"
    assert r["name"] == "demo_en_all_nopic"
    assert r["torrent_url"].endswith("/torrent/demo_en_all_nopic_2025-03.zim.torrent")
    assert "title" in r and "language" in r and "article_count" in r


class _OldPeer(BaseHTTPRequestHandler):
    """An older Zimi: a /list and /dl/, no catalog feed."""

    def do_GET(self):
        if self.path == "/list":
            body = json.dumps([{"name": "old_en_all", "file": "old_en_all_2024-01.zim", "size_bytes": 5, "title": "Old"}]).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def log_message(self, *a):
        pass


def test_a_peer_without_a_feed_falls_back_to_list():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _OldPeer)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        _put_peer("zimi-old", srv.server_address[1])
        rows = disc.fetch_peer_list("zimi-old")
    finally:
        srv.shutdown()
        srv.server_close()
    assert rows == [{"name": "old_en_all", "file": "old_en_all_2024-01.zim", "size_bytes": 5, "title": "Old"}]


def test_a_peer_off_the_lan_is_never_fetched():
    _put_peer("zimi-far", 8899, host="8.8.8.8")
    assert disc.fetch_peer_list("zimi-far") is None


def test_an_unreachable_peer_is_asked_once_not_twice(monkeypatch):
    asked = []

    def refuse(host, port, path, timeout):
        asked.append(path)
        raise ConnectionRefusedError()

    monkeypatch.setattr(disc, "_peer_get", refuse)
    _put_peer("zimi-gone", 8899)
    assert disc.fetch_peer_list("zimi-gone") is None
    assert asked == ["/catalog/search"]


def test_the_feed_is_parsed_once(monkeypatch):
    from zimi import library

    parsed = []
    real = library.ET.fromstring
    monkeypatch.setattr(library.ET, "fromstring", lambda b: parsed.append(1) or real(b))
    feed = b'<feed xmlns="http://www.w3.org/2005/Atom"></feed>'
    library.peer_catalog_rows(feed)
    assert len(parsed) == 1
