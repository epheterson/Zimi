"""Shared by the modules that build on settings sync: what they take from it lives here, so no test module imports another."""

import os
import sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import zimi.http as http  # noqa: E402
import zimi.server as server  # noqa: E402
from zimi import manage, users  # noqa: E402
ADMIN_PW = "adminpw-settings"


@pytest.fixture
def data(monkeypatch, tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    monkeypatch.setattr(server, "ZIMI_DATA_DIR", str(d))
    monkeypatch.setattr(server, "ZIMI_MANAGE", True)
    for var in (
        "ZIMI_MANAGE_PASSWORD",
        "ZIMI_MANAGE_USER",
        "ZIMI_API_TOKEN",
        "ZIMI_MANAGE_OPEN",
    ):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(manage, "_env_pw_hash_cache", None, raising=False)
    server.clear_request_allow()
    yield d
    server.clear_request_allow()


class _Handler(http.ZimHandler):
    """No socket: headers in, the JSON answer captured."""

    def __init__(self, headers=None, lan=True, path="/userdata"):
        self.headers = headers or {}
        self.status = None
        self.body = None
        self.client_address = ("127.0.0.1", 0)
        self.path = path
        self._lan = lan

    def _is_private_client(self):
        return self._lan

    def _is_direct_private_client(self):
        return self._lan

    def _json(self, status, body):
        self.status = status
        self.body = body
        return None

    def _json_cookie(self, status, body, cookie):
        return self._json(status, body)


def _cookie(token):
    return {"Cookie": "zimi_session=" + token}


def _whoami(headers=None, lan=True):
    h = _Handler(headers, lan=lan)
    h._handle_whoami()
    return h.body
