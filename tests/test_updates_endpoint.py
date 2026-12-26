"""Tests for /manage/updates listing endpoint.

Surfaces the per-ZIM update detail behind the "N remaining" count so the UI
can drill in.
"""

import os
import sys
import time
import urllib.request
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zimi.manage as manage  # noqa: E402
import zimi.server as server  # noqa: E402

_FAKE_UPDATES = [
    {
        "name": "wikipedia_en_top",
        "installed_file": "wikipedia_en_top_2024-01.zim",
        "installed_date": "2024-01",
        "latest_date": "2024-04",
        "download_url": "https://download.kiwix.org/zim/wikipedia_en_top_2024-04.zim.meta4",
        "title": "Wikipedia (en) — Top",
        "size_bytes": 1_500_000_000,
    },
    {
        "name": "ted_en_business",
        "installed_file": "ted_en_business_2023-06.zim",
        "installed_date": "2023-06",
        "latest_date": "2024-04",
        "download_url": "https://download.kiwix.org/zim/ted_en_business_2024-04.zim.meta4",
        "title": "TED Business",
        "size_bytes": 200_000_000,
    },
]


@pytest.fixture(autouse=True)
def _stub(monkeypatch):
    monkeypatch.setattr(server, "ZIMI_MANAGE", True)
    monkeypatch.setattr(manage, "_check_manage_auth", lambda h: None)
    monkeypatch.setattr(server, "_check_updates", lambda: list(_FAKE_UPDATES))
    yield


def _get(path):
    h = MagicMock()
    captured = {}

    def _json(status, payload):
        captured["status"] = status
        captured["payload"] = payload

    h._json = _json
    parsed = MagicMock()
    parsed.path = path
    manage.handle_manage_get(h, parsed, {})
    return captured["status"], captured["payload"]


_EMPTY_FEED = b'<feed xmlns="http://www.w3.org/2005/Atom"><totalResults>0</totalResults></feed>'


class _Feed:
    """What urlopen answers: a body and no headers of note."""

    headers = {}

    def __init__(self, body):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


def test_updates_endpoint_returns_count():
    status, body = _get("/manage/updates")
    assert status == 200
    assert body["count"] == 2


def test_updates_endpoint_returns_detail_list():
    status, body = _get("/manage/updates")
    assert status == 200
    items = body["updates"]
    assert len(items) == 2
    # Every item has the fields the UI needs
    for item in items:
        for required in (
            "name",
            "installed_date",
            "latest_date",
            "download_url",
            "title",
            "size_bytes",
        ):
            assert required in item


def test_updates_endpoint_no_updates_returns_empty(monkeypatch):
    monkeypatch.setattr(server, "_check_updates", lambda: [])
    status, body = _get("/manage/updates")
    assert status == 200
    assert body["count"] == 0
    assert body["updates"] == []


def test_no_updates_from_a_catalog_that_did_not_come_says_so(monkeypatch):
    """Kiwix's catalog answered 404 and the page still said everything was up to date."""
    import urllib.error

    from zimi import library, p2p

    def gone(req, *a, **k):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)

    monkeypatch.setattr(library, "_load_opds_disk_cache", lambda: None)
    monkeypatch.setattr(library, "_opds_cache", {})
    monkeypatch.setattr(library, "_opds_last_fail", 0.0)
    monkeypatch.setattr(library, "_opds_failed", set())
    monkeypatch.setattr(library, "_persist_opds_cache", lambda: None)
    monkeypatch.setattr(library, "_kick_magnet_resolution", lambda: None)
    monkeypatch.setattr(urllib.request, "urlopen", gone)
    monkeypatch.setattr(p2p, "is_offline", lambda: False)
    monkeypatch.setattr(server, "_check_updates", lambda: library._full_catalog())
    _status, body = _get("/manage/check-updates")
    assert body["count"] == 0 and body["catalog_failed"] is True
    # One that cannot be read is no better.
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: _Feed(b"<html>a login page"))
    assert _get("/manage/check-updates")[1]["catalog_failed"] is True
    # The next one comes: nothing found is then nothing new.
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: _Feed(_EMPTY_FEED))
    assert _get("/manage/check-updates")[1]["catalog_failed"] is False


def test_a_catalog_page_that_failed_and_then_came_is_no_longer_a_failure(monkeypatch):
    """The first page is kept from before; a later one fails, then comes."""
    from zimi import library

    size = library._FULL_CATALOG_PAGE_SIZE
    monkeypatch.setattr(library, "_opds_cache", {"||%d|0" % size: (time.time(), size + 1, [])})
    monkeypatch.setattr(library, "_opds_failed", {"||%d|%d" % (size, size)})
    assert library.catalog_check_failed() is True
    monkeypatch.setattr(library, "_opds_failed", {"cats||20|0"})
    assert library.catalog_check_failed() is False, "a search that failed is not the update check"


def test_a_check_on_an_old_catalog_waits_for_the_new_one(monkeypatch):
    """A day-old copy answers at once and is fetched again behind: the check says how that went, not how the copy looked."""
    from zimi import library, p2p

    def gone(*a, **k):
        time.sleep(0.3)
        raise OSError("no answer")

    key = "||%d|0" % library._FULL_CATALOG_PAGE_SIZE
    monkeypatch.setattr(library, "_load_opds_disk_cache", lambda: None)
    monkeypatch.setattr(library, "_opds_cache", {key: (time.time() - 10 * 86400, 0, [])})
    monkeypatch.setattr(library, "_opds_failed", set())
    monkeypatch.setattr(library, "_opds_last_fail", 0.0)
    monkeypatch.setattr(library, "_OPDS_BG_REFRESH", True)
    monkeypatch.setattr(urllib.request, "urlopen", gone)
    monkeypatch.setattr(p2p, "is_offline", lambda: False)
    monkeypatch.setattr(server, "_check_updates", lambda: library._full_catalog())
    assert _get("/manage/check-updates")[1]["catalog_failed"] is True


def test_check_updates_alias_returns_same_shape():
    status_a, body_a = _get("/manage/updates")
    status_b, body_b = _get("/manage/check-updates")
    assert status_a == status_b == 200
    assert body_a == body_b
