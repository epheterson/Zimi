"""A signed-in account is rate limited as itself, not as the address it came from.

Behind a reverse proxy every request from one home arrives from the same
public address. A person signed in on a phone and a desktop shared the
anonymous budget there, and a search on the second device answered "Too many
searches in a row". The account comes from a credential the request carries;
a forwarded header never earns it.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zimi.http as http  # noqa: E402
from zimi import manage, users  # noqa: E402
from tests.kit_settings_sync import ADMIN_PW, _Handler, _cookie, data  # noqa: E402,F401

PROXY = "172.18.0.1"  # a docker bridge gateway: the reverse proxy's hop
HOME = "8.8.8.8"  # the one public address a household shares


@pytest.fixture
def buckets(data, monkeypatch):
    monkeypatch.setattr(http, "_rate_buckets", {})
    monkeypatch.setattr(http, "_authed_cache", {})
    manage._set_manage_password(ADMIN_PW)
    yield


def _proxied(headers=None, client=HOME):
    """A request that came through the proxy from ``client``."""
    h = dict(headers or {})
    h["CF-Connecting-IP"] = client
    handler = _Handler(h, lan=False)
    handler.client_address = (PROXY, 0)
    return handler


def _searches(make, n):
    """How many of n requests were refused."""
    return sum(1 for _ in range(n) if make()._api_retry_after() > 0)


def test_a_signed_in_person_on_two_devices_is_not_limited_as_anonymous(buckets):
    users.create_user("Reader", "pw123")
    phone, desktop = users.create_session("Reader"), users.create_session("Reader")
    n = http.RATE_LIMIT + 5
    assert _searches(lambda: _proxied(_cookie(phone)), n) == 0
    assert _searches(lambda: _proxied(_cookie(desktop)), n) == 0


def test_the_admin_session_is_an_account_too(buckets):
    tok = users.create_admin_session()
    assert _searches(lambda: _proxied(_cookie(tok)), http.RATE_LIMIT + 5) == 0


def test_an_account_has_one_bucket_across_its_devices(buckets):
    users.create_user("Reader", "pw123")
    phone, desktop = users.create_session("Reader"), users.create_session("Reader")
    key_phone, limit = _proxied(_cookie(phone))._rate_subject()
    key_desk, _ = _proxied(_cookie(desktop), client="8.8.4.4")._rate_subject()
    assert key_phone == key_desk == http._ACCOUNT_RATE_KEY + "Reader"
    assert limit == http.RATE_LIMIT_TRUSTED


def test_anonymous_behind_the_proxy_keeps_its_limit(buckets):
    n = http.RATE_LIMIT + 5
    assert _searches(lambda: _proxied(), n) == 5


def test_a_forged_session_or_forwarded_header_earns_nothing(buckets):
    n = http.RATE_LIMIT + 5
    bogus = _cookie("not-a-session")
    bogus["X-Forwarded-For"] = "127.0.0.1"
    assert _searches(lambda: _proxied(bogus), n) == 5
    # A forwarded claim of a private address is not a direct LAN client.
    assert _proxied(client="10.9.8.7")._rate_subject()[1] == http.RATE_LIMIT


def test_signed_in_buckets_do_not_spend_the_households_anonymous_budget(buckets):
    users.create_user("Reader", "pw123")
    tok = users.create_session("Reader")
    _searches(lambda: _proxied(_cookie(tok)), http.RATE_LIMIT)
    assert _proxied()._api_retry_after() == 0


def _serve(monkeypatch):
    """A real server on loopback; the limit applies there because the operator set one."""
    import threading
    from http.server import ThreadingHTTPServer

    monkeypatch.setattr(http, "RATE_LIMIT_EXPLICIT", True)
    monkeypatch.setattr(http, "RATE_LIMIT", 3)
    monkeypatch.setattr(http, "RATE_LIMIT_TRUSTED", 30)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), http.ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def _get(httpd, path, headers=None):
    import urllib.error
    import urllib.request

    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (httpd.server_address[1], path), headers=headers or {}
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def test_the_real_search_route_limits_by_account_not_address(buckets, monkeypatch):
    users.create_user("Reader", "pw123")
    users.create_user("Other", "pw456")
    reader = users.create_session("Reader")
    other = users.create_session("Other")
    httpd = _serve(monkeypatch)
    try:
        q = "/search?q=water&limit=1"
        # Many requests from one address: each account spends its own bucket.
        for tok in (reader, other):
            assert {_get(httpd, q, _cookie(tok)) for _ in range(10)} == {200}
        # Anonymous keeps the small budget, and a forged forwarded header or
        # session cookie neither earns an account nor a fresh bucket.
        forged = dict(_cookie("not-a-session"), **{"X-Forwarded-For": "10.9.8.7"})
        codes = [_get(httpd, q, forged) for _ in range(8)]
        assert codes.count(429) >= 4
        assert _get(httpd, q) == 429
        # The accounts' budgets are untouched by the anonymous burst.
        assert _get(httpd, q, _cookie(reader)) == 200
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_the_almanac_links_post_is_keyed_like_the_get(buckets, monkeypatch):
    users.create_user("Reader", "pw123")
    tok = users.create_session("Reader")
    handler = _proxied(_cookie(tok))
    other_address = _proxied(_cookie(tok), client="8.8.4.4")
    assert handler._rate_subject()[0] == other_address._rate_subject()[0]
    import inspect

    src = inspect.getsource(http.ZimHandler.do_POST)
    start = src.index('parsed.path == "/almanac-links"')
    assert "_rate_subject()[0]" in src[start : start + 400]
