"""StreetZim's regions as catalog entries, from the Internet Archive.

Run: pytest tests/test_streetzim.py -v
"""

import json
import os
import sys
import time

import pytest

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

from zimi import server as srv  # noqa: E402
from zimi import streetzim  # noqa: E402


def _meta(files, **md):
    return {"files": files, "metadata": md}


def _f(name, size):
    return {"name": name, "size": str(size)}


# ── one item ───────────────────────────────────────────────────────────────


def test_the_newest_dated_file_is_the_one_offered():
    item = streetzim.item_from_metadata(
        "streetzim-hawaii",
        _meta(
            [
                _f("osm-hawaii-2026-09-06.zim", 253900646),
                _f("osm-hawaii-2026-09-08.zim", 254984574),
                _f("streetzim-hawaii_archive.torrent", 35574),
                _f("osm-hawaii-2026-09-08.zim_meta.txt", 12),
            ]
        ),
    )
    assert item["file"] == "osm-hawaii-2026-09-08.zim"
    assert item["date"] == "2026-09-08"
    assert item["size_bytes"] == 254984574
    assert (
        item["download_url"]
        == "https://archive.org/download/streetzim-hawaii/osm-hawaii-2026-09-08.zim"
    )


def test_the_entry_is_shaped_like_a_catalog_item():
    item = streetzim.item_from_metadata(
        "streetzim-silicon-valley", _meta([_f("osm-silicon-valley-2026-09-01.zim", 10)])
    )
    assert item["name"] == "osm-silicon-valley"
    assert item["title"] == "Silicon Valley"
    assert item["category"] == "maps"
    assert item["language"] == "eng"
    assert item["source"] == "streetzim"


def test_features_come_from_the_items_metadata_flags():
    item = streetzim.item_from_metadata(
        "streetzim-x",
        _meta(
            [_f("osm-x-2026-01-01.zim", 1)],
            streetzim_satellite="true",
            streetzim_routing="yes",
            streetzim_terrain="false",
        ),
    )
    assert item["features"] == ["routing", "satellite imagery"]
    assert item["badges"] == ["routing", "satellite"]
    assert "routing, satellite imagery" in item["summary"]


def test_every_badge_on_their_page_has_a_metadata_key():
    # The keys the Archive items really carry (read from streetzim-africa).
    flags = {
        k: "yes"
        for k in (
            "streetzim_routing",
            "streetzim_overture",
            "streetzim_terrain",
            "streetzim_satellite",
            "streetzim_wikidata",
            "streetzim_photo_search",
        )
    }
    item = streetzim.item_from_metadata(
        "streetzim-africa", _meta([_f("osm-africa-2026-11-11.zim", 1)], **flags)
    )
    assert item["badges"] == [
        "routing", "overture", "terrain", "satellite", "wikidata", "photo_search",
    ]
    assert "place info" in item["features"] and "photo search" in item["features"]


def test_a_flag_that_says_no_is_not_a_badge():
    item = streetzim.item_from_metadata(
        "streetzim-africa-light",
        _meta(
            [_f("osm-africa-light-2026-10-28.zim", 1)],
            streetzim_satellite="no",
            streetzim_overture="yes",
        ),
    )
    assert item["badges"] == ["overture"]


def test_a_same_day_second_build_with_a_letter_is_a_build():
    item = streetzim.item_from_metadata(
        "streetzim-canada",
        _meta([_f("osm-canada-2026-10-24.zim", 1), _f("osm-canada-2026-10-24b.zim", 2)]),
    )
    assert item["file"] == "osm-canada-2026-10-24b.zim"
    assert item["date"] == "2026-10-24b"
    assert srv._extract_zim_date("osm-canada-2026-10-24b.zim") == ("osm-canada", "2026-10-24b")


_SITE = (
    '<h3 class="maps-tier-header">Continents</h3>'
    '<a data-fallback="https://archive.org/download/streetzim-africa/osm-africa-2026-11-11.zim">'
    '<h3 class="maps-tier-header">Multi-country regions</h3>'
    '<a href="https://archive.org/download/streetzim-west-asia/osm-west-asia-2026-11-11.zim">'
    '<h3 class="maps-tier-header">Individual countries</h3>'
    '<a data-fallback="https://archive.org/download/streetzim-malta/osm-malta-2026-11-13.zim">'
    '<a href="https://archive.org/download/streetzim-africa/osm-africa-2026-11-11.zim">'
)


def test_the_group_comes_from_the_section_of_their_page():
    assert streetzim.parse_site_groups(_SITE) == {
        "streetzim-africa": 0,
        "streetzim-west-asia": 1,
        "streetzim-malta": 2,
    }
    assert streetzim.parse_site_groups("<html>not their page</html>") == {}


def test_the_group_rides_into_the_entry_and_is_absent_when_unknown():
    meta = _meta([_f("osm-malta-2026-11-13.zim", 1)])
    assert streetzim.item_from_metadata("streetzim-malta", meta, group=2)["group"] == 2
    assert "group" not in streetzim.item_from_metadata("streetzim-malta", meta)


def test_the_live_listing_carries_the_group(data_dir, monkeypatch):
    def fake_get_json(url, timeout=0):
        if "advancedsearch" in url:
            return {"response": {"docs": [{"identifier": "streetzim-malta"}]}}
        return _meta([_f("osm-malta-2026-11-13.zim", 5)])

    monkeypatch.setattr(streetzim, "_get_json", fake_get_json)
    monkeypatch.setattr(streetzim, "fetch_site_groups", lambda: {"streetzim-malta": 2})
    assert streetzim.fetch_live()[0]["group"] == 2


def test_items_the_page_does_not_offer_are_left_out_when_the_page_was_read(data_dir, monkeypatch):
    def fake_get_json(url, timeout=0):
        if "advancedsearch" in url:
            return {"response": {"docs": [{"identifier": "streetzim-malta"}, {"identifier": "streetzim-kyiv-mirror"}]}}
        region = url.rsplit("streetzim-", 1)[1]
        return _meta([_f("osm-%s-2026-11-13.zim" % region, 5)])

    monkeypatch.setattr(streetzim, "_get_json", fake_get_json)
    monkeypatch.setattr(streetzim, "fetch_site_groups", lambda: {"streetzim-malta": 2})
    assert [i["identifier"] for i in streetzim.fetch_live()] == ["streetzim-malta"]
    monkeypatch.setattr(streetzim, "fetch_site_groups", lambda: {})   # page unreadable: keep everything
    assert len(streetzim.fetch_live()) == 2


def test_a_page_that_only_partly_parsed_filters_nothing(data_dir, monkeypatch):
    names = ["streetzim-r%d" % n for n in range(10)]

    def fake_get_json(url, timeout=0):
        if "advancedsearch" in url:
            return {"response": {"docs": [{"identifier": n} for n in names]}}
        region = url.rsplit("streetzim-", 1)[1]
        return _meta([_f("osm-%s-2026-11-13.zim" % region, 5)])

    monkeypatch.setattr(streetzim, "_get_json", fake_get_json)
    monkeypatch.setattr(streetzim, "fetch_site_groups", lambda: {"streetzim-r0": 2, "streetzim-r1": 2})
    assert len(streetzim.fetch_live()) == 10
    monkeypatch.setattr(streetzim, "fetch_site_groups", lambda: {n: 2 for n in names[:6]})
    assert len(streetzim.fetch_live()) == 6


def test_a_page_that_cannot_be_read_costs_the_groups_only(monkeypatch):
    def boom(*a, **k):
        raise OSError("down")

    monkeypatch.setattr(streetzim.urllib.request, "urlopen", boom)
    assert streetzim.fetch_site_groups() == {}


def test_both_fetches_pass_the_bundled_ca_context(monkeypatch):
    """A frozen build has no system certificates: every request carries Zimi's context."""
    seen = []

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, *a):
            return b"{}"

    def fake(req, timeout=None, context=None):
        seen.append(context)
        return _Resp()

    monkeypatch.setattr(streetzim.urllib.request, "urlopen", fake)
    streetzim._get_json("https://example.invalid/x")
    streetzim.fetch_site_groups()
    assert seen == [streetzim._srv.SSL_CTX, streetzim._srv.SSL_CTX]


def test_an_archive_answer_past_the_cap_is_refused(monkeypatch):
    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            body = b'{"x": "' + b"a" * 100 + b'"}'
            return body if n is None or n < 0 else body[:n]

    monkeypatch.setattr(streetzim.urllib.request, "urlopen", lambda *a, **k: _Resp())
    monkeypatch.setattr(streetzim, "JSON_MAX_BYTES", 32)
    with pytest.raises(ValueError):
        streetzim._get_json("https://example.invalid/x")


# ── the torrent that carries a map ─────────────────────────────────────────


def test_a_map_on_the_archive_has_one_torrent_and_one_file_in_it():
    assert streetzim.torrent_for_url(
        "https://archive.org/download/streetzim-africa/osm-africa-2026-11-11.zim"
    ) == (
        "https://archive.org/download/streetzim-africa/streetzim-africa_archive.torrent",
        "osm-africa-2026-11-11.zim",
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example/download/streetzim-africa/osm-africa-2026-11-11.zim",
        "http://archive.org/download/streetzim-africa/osm-africa-2026-11-11.zim",
        "https://archive.org/download/other-item/osm-africa-2026-11-11.zim",
        "https://archive.org/download/streetzim-africa/notes.zim",
        "https://download.kiwix.org/zim/x/y_2026-01.zim",
    ],
)
def test_only_a_streetzim_build_on_the_archive_gets_a_torrent(url):
    assert streetzim.torrent_for_url(url) is None


def test_an_installed_maps_torrent_is_found_by_its_name_then_by_rule(data_dir):
    streetzim._write_cache(
        [{"name": "osm-kyiv", "identifier": "streetzim-kyiv-item", "file": "x"}]
    )
    assert streetzim.torrent_url_for_file("osm-kyiv-2026-01-01.zim").endswith(
        "/streetzim-kyiv-item/streetzim-kyiv-item_archive.torrent"
    )
    assert streetzim.torrent_url_for_file("osm-hawaii-2026-01-01.zim").endswith(
        "/streetzim-hawaii/streetzim-hawaii_archive.torrent"
    )
    assert streetzim.torrent_url_for_file("wikipedia_en_2026-01.zim") is None


def test_a_short_item_description_is_used_as_the_summary():
    item = streetzim.item_from_metadata(
        "streetzim-x",
        _meta([_f("osm-x-2026-01-01.zim", 1)]),
        search_row={"description": "<p>Offline map of <b>X</b>.</p>"},
    )
    assert item["summary"].startswith("Offline map of X")


def test_an_item_without_a_map_file_is_nothing():
    assert (
        streetzim.item_from_metadata("streetzim-empty", _meta([_f("notes.txt", 1)]))
        is None
    )


@pytest.mark.parametrize(
    "region,title",
    [
        ("hawaii", "Hawaii"),
        ("silicon-valley", "Silicon Valley"),
        ("washington-dc", "Washington DC"),
        ("nyc-metro", "NYC Metro"),
        ("australia-nz", "Australia NZ"),
    ],
)
def test_region_names_read_as_titles(region, title):
    assert streetzim.humanize_region(region) == title


# ── the cache ──────────────────────────────────────────────────────────────


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(streetzim, "_offline", lambda: False)
    # No shipped listing either: these tests are about the cache alone.
    monkeypatch.setattr(streetzim, "SNAPSHOT_PATH", str(tmp_path / "no-snapshot.json.gz"))
    streetzim._reset_for_tests()
    yield tmp_path
    streetzim._reset_for_tests()


def test_never_fetched_is_an_honest_nothing_and_a_refresh(data_dir, monkeypatch):
    kicked = []
    monkeypatch.setattr(
        streetzim.threading,
        "Thread",
        lambda **kw: type("T", (), {"start": lambda self: kicked.append(kw["name"])})(),
    )
    items, source, as_of, _ = streetzim.get()
    assert (items, source, as_of) == ([], "none", "")
    assert kicked == ["streetzim-catalog"]


def test_a_fresh_cache_is_served_without_a_refresh(data_dir, monkeypatch):
    streetzim._write_cache([{"name": "osm-hawaii", "title": "Hawaii"}])
    kicked = []
    monkeypatch.setattr(
        streetzim.threading,
        "Thread",
        lambda **kw: type("T", (), {"start": lambda self: kicked.append(1)})(),
    )
    items, source, as_of, _ = streetzim.get()
    assert [i["name"] for i in items] == ["osm-hawaii"]
    assert source == "cache" and as_of == time.strftime("%Y-%m-%d", time.gmtime())
    assert kicked == []


def test_a_stale_cache_is_served_and_refreshed(data_dir, monkeypatch):
    with open(streetzim._cache_path(), "w", encoding="utf-8") as f:
        json.dump(
            {"format": streetzim.CACHE_FORMAT, "fetched_at": time.time() - 3 * 86400, "items": [{"name": "osm-old"}]}, f
        )
    kicked = []
    monkeypatch.setattr(
        streetzim.threading,
        "Thread",
        lambda **kw: type("T", (), {"start": lambda self: kicked.append(1)})(),
    )
    items, source, _, _ = streetzim.get()
    assert [i["name"] for i in items] == ["osm-old"] and source == "cache"
    assert kicked == [1]


def test_offline_never_reaches_for_the_network(data_dir, monkeypatch):
    monkeypatch.setattr(streetzim, "_offline", lambda: True)
    kicked = []
    monkeypatch.setattr(
        streetzim.threading,
        "Thread",
        lambda **kw: type("T", (), {"start": lambda self: kicked.append(1)})(),
    )
    assert streetzim.get()[1] == "none"
    assert kicked == []


def test_a_failed_refresh_keeps_the_cache(data_dir, monkeypatch):
    streetzim._write_cache([{"name": "osm-hawaii"}])

    def boom():
        raise OSError("no network")

    monkeypatch.setattr(streetzim, "fetch_live", boom)
    assert streetzim.refresh() is None
    assert [i["name"] for i in streetzim.get(allow_refresh=False)[0]] == ["osm-hawaii"]


def test_a_refresh_replaces_the_cache_wholesale(data_dir, monkeypatch):
    streetzim._write_cache([{"name": "osm-old"}])
    monkeypatch.setattr(streetzim, "fetch_live", lambda: [{"name": "osm-new"}])
    assert streetzim.refresh() == [{"name": "osm-new"}]
    assert [i["name"] for i in streetzim.get(allow_refresh=False)[0]] == ["osm-new"]


def test_the_live_listing_skips_an_item_that_fails(data_dir, monkeypatch):
    def fake_get_json(url, timeout=0):
        if "advancedsearch" in url:
            return {
                "response": {
                    "docs": [
                        {"identifier": "streetzim-a"},
                        {"identifier": "streetzim-b"},
                    ]
                }
            }
        if url.endswith("streetzim-a"):
            return _meta([_f("osm-a-2026-01-01.zim", 5)])
        raise OSError("item b is down")

    monkeypatch.setattr(streetzim, "_get_json", fake_get_json)
    monkeypatch.setattr(streetzim, "fetch_site_groups", lambda: {})
    assert [i["name"] for i in streetzim.fetch_live()] == ["osm-a"]


# ── the whole world in one action ──────────────────────────────────────────


def _tier(name, group=0, size=10, date="2026-11-01", title=None):
    return {
        "name": name,
        "title": title or streetzim.humanize_region(name[4:]),
        "group": group,
        "size_bytes": size,
        "date": date,
    }


def _world(items, installed=None):
    return streetzim.world_selection(items, installed)


def test_world_is_the_continent_tier_only():
    sel = _world([_tier("osm-europe"), _tier("osm-iceland", group=2), _tier("osm-x", group=None)])
    assert [i["name"] for i in sel["items"]] == ["osm-europe"]


def test_world_leaves_out_a_light_edition_when_the_full_map_is_there():
    sel = _world([_tier("osm-africa"), _tier("osm-africa-light"), _tier("osm-asia-light")])
    assert [i["name"] for i in sel["items"]] == ["osm-africa", "osm-asia-light"]


def test_world_leaves_out_the_south_pole_edition_beside_antarctica():
    sel = _world([_tier("osm-antarctica"), _tier("osm-antarctica-polar")])
    assert [i["name"] for i in sel["items"]] == ["osm-antarctica"]
    # with no full Antarctica map the polar one is the only cover of that ground
    assert [i["name"] for i in _world([_tier("osm-antarctica-polar")])["items"]] == ["osm-antarctica-polar"]


def test_world_totals_count_and_bytes():
    sel = _world([_tier("osm-a", size=5), _tier("osm-b", size=7), _tier("osm-b-light", size=3)])
    assert (sel["count"], sel["bytes"]) == (2, 12)


def test_world_skips_what_is_installed_and_current_but_not_what_is_old():
    items = [
        _tier("osm-europe", date="2026-11-07"),
        _tier("osm-africa", date="2026-11-11b"),
        _tier("osm-china", date="2026-11-12"),
    ]
    installed = {"osm-europe": "2026-11-07", "osm-africa": "2026-10-01", "osm-china": ""}
    sel = _world(items, installed)
    assert [i["name"] for i in sel["items"]] == ["osm-africa"]
    assert sel["skipped_installed"] == 2


def test_world_matches_installed_maps_by_name_not_title():
    items = [_tier("osm-europe", date="2026-11-07", title="Europe")]
    assert _world(items, {"europe": "2026-11-07"})["count"] == 1
    assert _world(items, {"osm-europe": "2026-11-07"})["count"] == 0


def test_world_on_the_shipped_snapshot_picks_the_full_continents():
    items, _ = streetzim._read_snapshot()
    sel = _world(items)
    names = {i["name"] for i in sel["items"]}
    assert "osm-europe" in names and "osm-antarctica" in names
    assert not {"osm-africa-light", "osm-antarctica-polar"} & names
    assert sel["bytes"] == sum(i["size_bytes"] for i in sel["items"]) > 0


# ---- from test_streetzim_world_free.py ----
# /manage/catalog-streetzim-world also reports the download folder's free space and the floor each download keeps, so the
# "Download the world" confirm can say whether the whole set fits.
#
# Run: pytest tests/test_streetzim_world_free.py -v
import os
import sys
from unittest import mock
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zimi  # noqa: F401,E402
from zimi import http as _http  # noqa: E402
from zimi import manage as _manage  # noqa: E402
from zimi import server as _srv  # noqa: E402
from zimi.p2p import DISK_FLOOR_BYTES  # noqa: E402


class _Handler:
    status = None
    body = None
    headers = {}

    def _is_private_client(self):
        return True

    def _json(self, status, body):
        self.status, self.body = status, body


def test_the_selection_carries_free_space_and_the_floor():
    h = _Handler()
    sel = {"items": [], "count": 0, "bytes": 0, "skipped_installed": 0, "installed_titles": []}
    with mock.patch("zimi.streetzim.get", return_value=([], "x", "", False)), mock.patch(
        "zimi.streetzim.world_selection", return_value=sel
    ), mock.patch.object(_http, "_get_disk_space", return_value={"disk_free_gb": 120.0}), mock.patch.object(
        _srv, "list_zims", return_value=[]
    ):
        _manage.handle_manage_get(h, urlparse("/manage/catalog-streetzim-world"), lambda k, d="": d)
    assert h.status == 200, h.body
    assert h.body["free_bytes"] == int(120.0 * _srv._BYTES_PER_GB), h.body
    assert h.body["floor_bytes"] == DISK_FLOOR_BYTES, h.body


def test_world_names_the_installed_country_inside_a_continent():
    items = [_tier("osm-europe"), _tier("osm-france", group=2), _tier("osm-japan", group=2)]
    sel = _world(items, {"osm-france": "2026-11-01", "osm-japan": "2026-11-01"})
    assert sel["items"][0]["overlaps"] == ["France"]


def test_world_lists_the_continents_it_skips_as_installed():
    sel = _world([_tier("osm-europe"), _tier("osm-africa")], {"osm-africa": "2026-11-01"})
    assert sel["installed_titles"] == ["Africa"]


def test_a_cache_from_before_groups_gives_way_to_the_shipped_listing(data_dir, monkeypatch):
    # 1.16.1 wrote the same file without groups: read as it is, "download the world" would find no maps until the
    # next day's refresh. It is read as no cache: the shipped listing answers and a refresh starts.
    with open(streetzim._cache_path(), "w", encoding="utf-8") as f:
        json.dump({"fetched_at": time.time(), "items": [{"name": "osm-old"}]}, f)
    shipped = data_dir / "snapshot.json.gz"
    streetzim.write_snapshot(str(shipped), [{"name": "osm-europe", "group": streetzim.CONTINENT_GROUP}], "2026-11-24")
    monkeypatch.setattr(streetzim, "SNAPSHOT_PATH", str(shipped))
    kicked = []
    monkeypatch.setattr(
        streetzim.threading,
        "Thread",
        lambda **kw: type("T", (), {"start": lambda self: kicked.append(1)})(),
    )
    items, source, _, _ = streetzim.get()
    assert source == "snapshot" and [i["name"] for i in items] == ["osm-europe"]
    assert kicked == [1]
