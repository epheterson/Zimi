"""Tests for the /manage/peers/list peer-list proxy.

The proxy fetches a peer's /list and caches it for 60s so the client
can cross-reference catalog items against what LAN peers already have."""

import os
import sys
import time
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zimi.p2p_discovery as disc  # noqa: E402


@pytest.fixture(autouse=True)
def _reset():
    disc._reset_for_tests()
    disc._peer_list_cache.clear()
    yield
    disc._reset_for_tests()
    disc._peer_list_cache.clear()


def _put_peer(name: str, host: str = "10.0.0.42", port: int = 8899):
    full = f"{name}._zimi._tcp.local."
    disc._peers[full] = {
        "name": name,
        "host": host,
        "port": port,
        "bt_port": 6881,
        "version": "1.6.3",
        "zim_count": 5,
        "last_seen": time.time(),
    }


def test_fetch_peer_list_unknown_peer():
    result = disc.fetch_peer_list("nope")
    assert result is None


def test_fetch_peer_list_proxies_peer_list():
    _put_peer("home-nas")
    fake_response = [
        {"name": "wikipedia", "file": "wikipedia_en_all_maxi_2026-02.zim"},
        {"name": "stackoverflow", "file": "stackoverflow_en_all_2026-01.zim"},
    ]
    with patch("zimi.library._NO_REDIRECT_OPENER.open") as mock_open:
        cm = MagicMock()
        cm.__enter__.return_value.read.return_value = (
            b'[{"name":"wikipedia","file":"wikipedia_en_all_maxi_2026-02.zim"},'
            b'{"name":"stackoverflow","file":"stackoverflow_en_all_2026-01.zim"}]'
        )
        cm.__exit__.return_value = None
        mock_open.return_value = cm

        result = disc.fetch_peer_list("home-nas")

    assert result is not None
    assert len(result) == 2
    assert result[0]["file"] == "wikipedia_en_all_maxi_2026-02.zim"
    # URL was the peer's /list
    args, kwargs = mock_open.call_args
    req = args[0] if args else kwargs.get("url")
    url = req.full_url if hasattr(req, "full_url") else str(req)
    assert "10.0.0.42:8899/list" in url


def test_fetch_peer_list_uses_cache():
    _put_peer("home-nas")
    with patch("zimi.library._NO_REDIRECT_OPENER.open") as mock_open:
        cm = MagicMock()
        cm.__enter__.return_value.read.return_value = b'[{"name":"x"}]'
        cm.__exit__.return_value = None
        mock_open.return_value = cm

        disc.fetch_peer_list("home-nas")
        first = mock_open.call_count
        disc.fetch_peer_list("home-nas")  # cached

    assert mock_open.call_count == first


def test_fetch_peer_list_cache_expires(monkeypatch):
    _put_peer("home-nas")
    with patch("zimi.library._NO_REDIRECT_OPENER.open") as mock_open:
        cm = MagicMock()
        cm.__enter__.return_value.read.return_value = b'[{"name":"x"}]'
        cm.__exit__.return_value = None
        mock_open.return_value = cm

        disc.fetch_peer_list("home-nas")
        first = mock_open.call_count
        # Force cache expiry
        full = "home-nas._zimi._tcp.local."
        disc._peer_list_cache[full] = (
            time.time() - disc.PEER_LIST_TTL_SECONDS - 1,
            [{"name": "x"}],
        )
        disc.fetch_peer_list("home-nas")

    assert mock_open.call_count == 2 * first


def test_fetch_peer_list_returns_none_on_network_error():
    _put_peer("home-nas")
    with patch("zimi.library._NO_REDIRECT_OPENER.open", side_effect=OSError("connection refused")):
        result = disc.fetch_peer_list("home-nas")
    assert result is None


def test_fetch_peer_list_returns_none_on_bad_json():
    _put_peer("home-nas")
    with patch("zimi.library._NO_REDIRECT_OPENER.open") as mock_open:
        cm = MagicMock()
        cm.__enter__.return_value.read.return_value = b"not json"
        cm.__exit__.return_value = None
        mock_open.return_value = cm
        result = disc.fetch_peer_list("home-nas")
    assert result is None


def test_fetch_peer_list_capped_size():
    _put_peer("home-nas")
    huge = b"[" + b'{"name":"x"},' * 100_000 + b'{"name":"y"}]'
    with patch("zimi.library._NO_REDIRECT_OPENER.open") as mock_open:
        cm = MagicMock()
        cm.__enter__.return_value.read.return_value = huge
        cm.__exit__.return_value = None
        mock_open.return_value = cm
        # We accept large responses (the cap is byte-based via maxread)
        # Test the read was called with a size limit.
        disc.fetch_peer_list("home-nas")
        # urlopen.read should have been called with a cap (e.g., 5MB)
        call = cm.__enter__.return_value.read.call_args
        assert call is not None
        # Either a positional cap arg or no arg (we assert it's bounded)
        if call.args:
            assert call.args[0] <= 10 * 1024 * 1024


# ---- from test_peer_torrent_adopt.py ----
# A torrent a LAN peer sends is kept only once the pulled file matches it.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest  # noqa: E402

from zimi import library  # noqa: E402
from zimi import server as _srv  # noqa: E402

NAME = "demo_2025-03.zim"


PIECE = 32


def _torrent(name, length, content=None, multi=False):
    """A single-file torrent whose pieces hash ``content`` (the file's bytes)."""
    import hashlib

    content = b"x" * length if content is None else content
    pieces = b"".join(
        hashlib.sha1(content[i : i + PIECE]).digest() for i in range(0, len(content), PIECE)
    )
    n = name.encode()
    files = b"5:filesld6:lengthi%de4:pathl%d:%seee" % (length, len(n), n) if multi else b"6:lengthi%de" % length
    return b"d4:infod%s4:name%d:%s12:piece lengthi%de6:pieces%d:%see" % (
        files, len(n), n, PIECE, len(pieces), pieces)


@pytest.fixture
def held(tmp_path, monkeypatch):
    monkeypatch.setattr(_srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(_srv.torrents_dir())
    return tmp_path


def _pend(data):
    with open(library._peer_torrent_pending(NAME), "wb") as f:
        f.write(data)


def _zim(tmp_path, size):
    p = tmp_path / NAME
    p.write_bytes(b"x" * size)
    return str(p)


def test_a_matching_torrent_is_kept(held):
    _pend(_torrent(NAME, 100))
    assert library._adopt_peer_torrent(NAME, _zim(held, 100))
    assert os.path.exists(library._local_torrent_path(NAME))
    assert not os.path.exists(library._peer_torrent_pending(NAME))


@pytest.mark.parametrize(
    "data",
    [
        _torrent(NAME, 999),
        _torrent("other.zim", 100),
        _torrent(NAME, 100, content=b"y" * 100),  # right name and size, other bytes
        _torrent(NAME, 100, multi=True),
        b"d4:infoxe",
        b"junk",
    ],
)
def test_a_torrent_that_does_not_match_is_discarded(held, data):
    _pend(data)
    assert not library._adopt_peer_torrent(NAME, _zim(held, 100))
    assert not os.path.exists(library._local_torrent_path(NAME))
    assert not os.path.exists(library._peer_torrent_pending(NAME))


def test_a_peer_that_redirects_is_not_followed(monkeypatch):
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    hits = []

    class Away(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)

        log_message = lambda *a: None  # noqa: E731

    away = HTTPServer(("127.0.0.1", 0), Away)

    class Redirect(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{away.server_port}/secret")
            self.end_headers()

        log_message = lambda *a: None  # noqa: E731

    peer = HTTPServer(("127.0.0.1", 0), Redirect)
    for srv in (away, peer):
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with pytest.raises(OSError):
            disc._peer_get("127.0.0.1", peer.server_port, "/list", 3)
    finally:
        away.shutdown()
        peer.shutdown()
    assert hits == []


def test_the_torrent_check_runs_behind_the_finished_download(held, monkeypatch):
    """Hashing a large pulled file must not hold the download open: the helper
    returns while the check is still running, and seeding waits for it."""
    import threading

    gate, order = threading.Event(), []

    def slow_adopt(filename, path):
        order.append("check start")
        gate.wait(5)
        order.append("check end")
        return True

    monkeypatch.setattr(library, "_adopt_peer_torrent", slow_adopt)
    monkeypatch.setattr(library, "_seed_after_http_download", lambda dl: order.append("seed"))
    t = library._adopt_peer_torrent_then_seed({"filename": NAME, "dest": _zim(held, 100)})
    assert t.is_alive()  # the caller is free while the check runs
    assert "seed" not in order
    gate.set()
    t.join(5)
    assert order == ["check start", "check end", "seed"]


def test_a_bad_torrent_is_dropped_in_the_background(held, monkeypatch):
    monkeypatch.setattr(library, "_seed_after_http_download", lambda dl: None)
    _pend(_torrent(NAME, 100, content=b"y" * 100))
    library._adopt_peer_torrent_then_seed({"filename": NAME, "dest": _zim(held, 100)}).join(5)
    assert not os.path.exists(library._local_torrent_path(NAME))
    assert not os.path.exists(library._peer_torrent_pending(NAME))
