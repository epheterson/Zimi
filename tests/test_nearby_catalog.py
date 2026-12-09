"""Nearby catalog: this library as a Kiwix-shaped OPDS feed, plus the held
.torrent of each file, both behind the same gate as /dl/."""

import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from urllib.parse import urlparse

import zimi.server as _srv
from zimi import library, nearbycatalog
from zimi.http import ZimHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BODY = bytes(range(256)) * 32
TORRENT = b"d4:infod6:lengthi8192e4:name4:testee"


def _listing(file, name, size, **extra):
    return {
        "name": name,
        "file": file,
        "size_bytes": size,
        "title": "Test " + name,
        "description": "About & <more>",
        "language": "eng",
        "article_count": 7,
        **extra,
    }


class FeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._saved = (_srv._zim_list_cache, _srv._zim_files_cache, _srv.ZIMI_DATA_DIR)
        _srv.ZIMI_DATA_DIR = cls._tmp.name
        tdir = _srv.torrents_dir()
        os.makedirs(tdir)
        with open(os.path.join(tdir, "wikipedia_en_all_maxi_2024-01.zim.torrent"), "wb") as f:
            f.write(TORRENT)
        cls.zim = os.path.join(cls._tmp.name, "wikipedia_en_all_maxi_2024-01.zim")
        with open(cls.zim, "wb") as f:
            f.write(BODY)
        cls.listing = [
            _listing("wikipedia_en_all_maxi_2024-01.zim", "wikipedia_en_all_maxi", 12345),
            _listing("other_2023-05.zim", "other", 99),
            _listing("big_2024-02.zim", "big", 5, parts=3),
            _listing("zimi_almanac_hd_2025-01.zim", "zimi_almanac_hd", 1),
        ]
        _srv._zim_list_cache = cls.listing
        _srv._zim_files_cache = {"wikipedia_en_all_maxi": cls.zim}
        os.environ["ZIMI_PEER_SHARE"] = "1"
        cls._srv = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
        cls.port = cls._srv.server_address[1]
        threading.Thread(target=cls._srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls._srv.shutdown()
        cls._srv.server_close()
        _srv._zim_list_cache, _srv._zim_files_cache, _srv.ZIMI_DATA_DIR = cls._saved
        os.environ.pop("ZIMI_PEER_SHARE", None)
        cls._tmp.cleanup()

    def _get(self, path):
        return urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}")

    def test_feed_parses_with_the_kiwix_parser(self):
        with self._get("/catalog/search") as r:
            self.assertEqual(r.status, 200)
            self.assertIn("atom+xml", r.headers["Content-Type"])
            items = library.parse_peer_catalog(r.read())
        by = {i["name"]: i for i in items}
        self.assertEqual(set(by), {"wikipedia_en_all", "other"})
        w = by["wikipedia_en_all"]
        self.assertEqual(w["size_bytes"], 12345)
        self.assertEqual(w["language"], "en")
        self.assertEqual(w["date"], "2024-01-01")
        self.assertEqual(w["article_count"], 7)
        self.assertEqual(w["summary"], "About & <more>")
        base = f"http://127.0.0.1:{self.port}"
        self.assertEqual(w["download_url"], base + "/dl/wikipedia_en_all_maxi_2024-01.zim")
        self.assertEqual(w["torrent_url"], base + "/torrent/wikipedia_en_all_maxi_2024-01.zim.torrent")
        self.assertNotIn("torrent_url", by["other"])

    def test_flavour_element_and_v2_path(self):
        with self._get("/catalog/v2/entries") as r:
            body = r.read().decode()
        self.assertIn("<flavour>maxi</flavour>", body)
        self.assertIn("<name>wikipedia_en_all</name>", body)

    def test_feed_is_cached_per_library_change(self):
        a = nearbycatalog._entries("127.0.0.1:1")
        self.assertIs(a, nearbycatalog._entries("127.0.0.1:1"))
        self.assertIsNot(a, nearbycatalog._entries("127.0.0.1:2"))

    def _page(self, query):
        with self._get("/catalog/search" + query) as r:
            body = r.read().decode()
        names = re.findall(r"<name>([^<]*)</name>", body)
        total = int(re.search(r"<totalResults>(\d+)<", body).group(1))
        start = int(re.search(r"<startIndex>(\d+)<", body).group(1))
        per = int(re.search(r"<itemsPerPage>(\d+)<", body).group(1))
        return names, total, start, per

    def test_count_and_start_page_the_feed_like_kiwix(self):
        every, total, start, per = self._page("")
        self.assertEqual((total, start, per), (len(every), 0, len(every)))
        self.assertGreater(len(every), 1)
        first, total, start, per = self._page("?count=1")
        self.assertEqual((first, total, start, per), (every[:1], len(every), 0, 1))
        second, total, start, per = self._page("?start=1&count=1")
        self.assertEqual((second, total, start, per), (every[1:2], len(every), 1, 1))
        rest, _, start, per = self._page("?start=1")
        self.assertEqual((rest, start, per), (every[1:], 1, len(every) - 1))
        past, total, _, per = self._page("?start=99&count=5")
        self.assertEqual((past, total, per), ([], len(every), 0))
        zero, _, _, per = self._page("?count=0")
        self.assertEqual((zero, per), ([], 0))

    def test_a_bad_count_or_start_is_ignored(self):
        every, *_ = self._page("")
        self.assertEqual(self._page("?count=x&start=-3")[0], every)

    def test_bad_host_header_gives_relative_links(self):
        self.assertEqual(nearbycatalog.base_url("evil.example/<x>"), "")
        self.assertEqual(nearbycatalog.base_url("[::1]:8899"), "http://[::1]:8899")

    def test_cached_torrent_served(self):
        with self._get("/torrent/wikipedia_en_all_maxi_2024-01.zim.torrent") as r:
            self.assertEqual(r.status, 200)
            self.assertEqual(r.read(), TORRENT)

    def test_uncached_torrent_and_bad_names_are_404(self):
        for p in (
            "/torrent/other_2023-05.zim.torrent",
            "/torrent/..%2Fcache.json.torrent",
            "/torrent/nothing",
            "/torrent/",
        ):
            with self.assertRaises(urllib.error.HTTPError, msg=p) as ctx:
                self._get(p)
            self.assertEqual(ctx.exception.code, 404, p)

    def test_gate_refuses_with_403(self):
        """A client the share gate refuses (public address, sharing off) gets
        the same 403 /dl/ gives, on the feed and on the torrent."""
        sent = []
        fake = types.SimpleNamespace(
            _peer_share_allowed=lambda: False,
            _json=lambda code, data, **kw: sent.append(code),
            headers={"Host": "x"},
        )
        ZimHandler._serve_nearby_catalog(fake)
        ZimHandler._serve_nearby_torrent(fake, "a.zim.torrent")
        self.assertEqual(sent, [403, 403])

    def test_sharing_off_through_the_real_gate(self):
        os.environ["ZIMI_PEER_SHARE"] = "0"
        try:
            sent = []
            fake = types.SimpleNamespace(
                _client_ip=lambda: "8.8.8.8",
                _json=lambda code, data, **kw: sent.append(code),
                headers={},
            )
            fake._is_private_client = lambda: ZimHandler._is_private_client(fake)
            fake._peer_share_allowed = lambda: ZimHandler._peer_share_allowed(fake)
            ZimHandler._serve_nearby_catalog(fake)
            self.assertEqual(sent, [403])
        finally:
            os.environ["ZIMI_PEER_SHARE"] = "1"


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TwoServersTests(unittest.TestCase):
    """A real second server process shares a ZIM and its torrent; this process
    reads its catalog, follows the links, and keeps the torrent."""

    def test_one_reads_the_others_catalog(self):
        # Windows keeps the log open while a grandchild of the server lives on a moment; the folder going is not what is tested.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            zdir = os.path.join(tmp, "zims")
            ddir = os.path.join(tmp, "data")
            os.makedirs(zdir)
            os.makedirs(os.path.join(ddir, "bt", "torrents"))
            with open(os.path.join(zdir, "demo_2025-03.zim"), "wb") as f:
                f.write(BODY)
            with open(os.path.join(ddir, "bt", "torrents", "demo_2025-03.zim.torrent"), "wb") as f:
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
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=log,
            )
            try:
                base = f"http://127.0.0.1:{port}"
                body = None
                deadline = time.time() + 60
                while time.time() < deadline and body is None:
                    if proc.poll() is not None:
                        self.fail("server exited: " + open(log.name).read()[-500:])
                    try:
                        with urllib.request.urlopen(base + "/catalog/search", timeout=3) as r:
                            body = r.read()
                    except OSError:
                        time.sleep(0.5)
                self.assertIsNotNone(body, "server never answered")
                items = library.parse_peer_catalog(body)
                self.assertEqual([i["name"] for i in items], ["demo"])
                item = items[0]
                self.assertEqual(item["size_bytes"], len(BODY))
                self.assertEqual(urlparse(item["download_url"]).netloc, f"127.0.0.1:{port}")
                with urllib.request.urlopen(item["download_url"], timeout=10) as r:
                    self.assertEqual(r.read(), BODY)
                # This side keeps the peer's torrent, as a peer pull does.
                mine = tempfile.mkdtemp()
                saved = _srv.ZIMI_DATA_DIR
                _srv.ZIMI_DATA_DIR = mine
                try:
                    got = library._fetch_peer_torrent(base, "demo_2025-03.zim")
                    self.assertEqual(got, len(TORRENT))
                    with open(os.path.join(mine, "bt", "torrents", "demo_2025-03.zim.torrent.peer"), "rb") as f:
                        self.assertEqual(f.read(), TORRENT)
                    self.assertEqual(library._fetch_peer_torrent(base, "missing_2025-03.zim"), 0)
                finally:
                    _srv.ZIMI_DATA_DIR = saved
            finally:
                proc.terminate()
                try:
                    proc.wait(10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                log.close()


class PeerTorrentRedirectTest(unittest.TestCase):
    def test_a_peer_cannot_redirect_its_torrent_elsewhere(self):
        """A peer that passed the LAN-host check answers its torrent with a redirect: it is not followed."""
        from http.server import BaseHTTPRequestHandler

        hits = []

        class Peer(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                hits.append(self.path)
                if self.path.startswith("/torrent/"):
                    self.send_response(302)
                    self.send_header("Location", "/elsewhere")
                    self.end_headers()
                    return
                body = b"d4:infod4:name4:demoee"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Peer)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        saved = _srv.ZIMI_DATA_DIR
        try:
            with tempfile.TemporaryDirectory() as mine:
                _srv.ZIMI_DATA_DIR = mine
                base = "http://127.0.0.1:%d" % httpd.server_address[1]
                self.assertEqual(library._fetch_peer_torrent(base, "demo_2025-03.zim"), 0)
                self.assertNotIn("/elsewhere", hits)
        finally:
            _srv.ZIMI_DATA_DIR = saved
            httpd.shutdown()


if __name__ == "__main__":
    unittest.main()
