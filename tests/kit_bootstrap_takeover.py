"""The takeover tests' server and helpers, without their tests: a harness other modules build on."""

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zimi.server as server  # noqa: E402
from zimi import http as zhttp  # noqa: E402
from zimi import manage  # noqa: E402

ADJACENT = "192.0.2.149"  # a LAN peer, private-tier but not the host
TAILNET = "100.100.7.42"  # a tailnet peer


class BootstrapHarness(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.mkdtemp(prefix="zimi-bootstrap-")
        server.ZIM_DIR = self._dir
        server.ZIMI_DATA_DIR = os.path.join(self._dir, ".zimi")
        os.makedirs(server.ZIMI_DATA_DIR, exist_ok=True)
        # A truly default instance: no password, no key yet.
        os.environ.pop("ZIMI_MANAGE_PASSWORD", None)
        manage._env_pw_hash_cache = None
        server.load_cache()
        self._srv = ThreadingHTTPServer(("127.0.0.1", 0), zhttp.ZimHandler)
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()
        self._base = f"http://127.0.0.1:{self._srv.server_address[1]}"
        self._real_client_ip = zhttp.ZimHandler._client_ip
        self._real_socket_peer_ip = zhttp.ZimHandler._socket_peer_ip

    def _as_peer(self, ip):
        """Make every request for the rest of this test appear to come from
        ``ip`` — a real non-loopback peer, which a forwarded header cannot
        fake past the anti-spoof rule.

        The SOCKET moves too, not just the resolved client IP. Stubbing
        _client_ip alone left the connection genuinely on loopback, so these
        tests were modelling a remote attacker who, to the code that decides
        who counts as the host, was sitting at the machine. That is the gap
        the same-host reverse proxy fell through."""
        zhttp.ZimHandler._client_ip = lambda _self, _ip=ip: _ip
        zhttp.ZimHandler._socket_peer_ip = lambda _self, _ip=ip: _ip

    def tearDown(self):
        zhttp.ZimHandler._client_ip = self._real_client_ip
        zhttp.ZimHandler._socket_peer_ip = self._real_socket_peer_ip
        self._srv.shutdown()
        manage._env_pw_hash_cache = None
        import shutil

        shutil.rmtree(self._dir, ignore_errors=True)

    def _post(self, path, body, headers=None):
        req = urllib.request.Request(
            f"{self._base}{path}",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", **(headers or {})},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read() or "{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or "{}")

    def _get(self, path, headers=None):
        req = urllib.request.Request(f"{self._base}{path}", headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read() or "{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or "{}")
