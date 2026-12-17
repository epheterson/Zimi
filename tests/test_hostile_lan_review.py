"""Review findings from the 1.16.2 integration pass that a test can hold: a
reissue letter in the feed's dates, the feed's cache key, the OCR model path,
StreetZim's current-or-not, the one capped fetch, the places pool and the
debug log's warning."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from zimi import debuglog, mapsearch, nearbycatalog, ocr, streetzim  # noqa: E402
from zimi import server as _srv  # noqa: E402


# ── nearby feed ────────────────────────────────────────────────────────────


def test_a_reissue_letter_is_not_part_of_the_feed_day():
    assert nearbycatalog._day("2026-07b") == "2026-07-01"
    assert nearbycatalog._day("2026-07-05") == "2026-07-05"
    entry = nearbycatalog._entry(
        {"file": "wikipedia_en_all_maxi_2026-07b.zim", "size_bytes": 1}, "http://h", set()
    )
    assert "<updated>2026-07-01T00:00:00Z</updated>" in entry
    assert "<dc:issued>2026-07-01</dc:issued>" in entry


def test_a_changed_description_rebuilds_the_cached_feed(monkeypatch, tmp_path):
    monkeypatch.setattr(_srv, "ZIMI_DATA_DIR", str(tmp_path))
    row = {"file": "a_2026-01.zim", "name": "a", "size_bytes": 5, "title": "A", "description": "one"}
    monkeypatch.setattr(_srv, "list_zims", lambda: [dict(row)])
    monkeypatch.setattr(nearbycatalog, "_shared", lambda listing: listing)
    monkeypatch.setitem(nearbycatalog._built, "key", None)
    first = nearbycatalog._entries("h:1")
    row["description"] = "two"
    second = nearbycatalog._entries("h:1")
    assert "two" in "".join(second) and "two" not in "".join(first)


# ── OCR ────────────────────────────────────────────────────────────────────


def test_no_model_folder_means_no_model_not_the_working_directory(monkeypatch, tmp_path):
    from zimi import addons

    script, (fname, *_rest) = next(iter(addons.OCR_MODELS.items()))
    monkeypatch.chdir(tmp_path)
    (tmp_path / fname).write_bytes(b"planted")
    monkeypatch.delenv("ZIMI_OCR_MODELS", raising=False)
    assert ocr._model_file(script) is None


# ── StreetZim ──────────────────────────────────────────────────────────────


def test_a_reissued_build_is_newer_than_the_installed_day():
    item = {"name": "osm-x", "date": "2026-10-24b"}
    assert not streetzim._installed_current(item, {"osm-x": "2026-10-24"})
    assert streetzim._installed_current(item, {"osm-x": "2026-10-24b"})
    assert streetzim._installed_current(item, {"osm-x": ""})


def test_the_site_groups_read_is_capped_not_truncated(monkeypatch):
    seen = {}

    def fake(url, limit, timeout):
        seen["limit"] = limit
        raise ValueError("response too large")

    monkeypatch.setattr(streetzim.snapcache, "fetch_bytes", fake)
    assert streetzim.fetch_site_groups() == {}
    assert seen["limit"] == streetzim.SITE_MAX_BYTES


# ── known places pool ──────────────────────────────────────────────────────


def test_a_removed_map_drops_its_places_pool():
    mapsearch._reset_for_tests()
    mapsearch._notable_pools["/maps/osm-x_2026-01.zim"] = [[]]
    mapsearch._notable_pools["/maps/osm-y_2026-01.zim"] = [[]]
    mapsearch.forget(["osm-x_2026-01"])
    assert list(mapsearch._notable_pools) == ["/maps/osm-y_2026-01.zim"]
    mapsearch._reset_for_tests()


# ── debug log ──────────────────────────────────────────────────────────────


def test_an_unwritable_folder_warns_once_per_end(monkeypatch, caplog):
    import logging

    monkeypatch.setattr(debuglog, "_save", lambda *a: False)
    monkeypatch.setattr(debuglog.changes, "announce", lambda *a: None)
    monkeypatch.setattr(debuglog, "_expired", None)
    prefs = {debuglog.PREF: True, debuglog.UNTIL_PREF: 100}
    with caplog.at_level(logging.WARNING, logger="zimi"):
        for _ in range(5):
            assert debuglog._expire_if_due(now=200, prefs=prefs)
    assert sum("could not save" in r.getMessage() for r in caplog.records) == 1


# ── paths kept under their folder ──────────────────────────────────────────


def test_a_torrent_name_cannot_leave_the_torrent_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(_srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    folder = os.path.realpath(_srv.torrents_dir())
    got = nearbycatalog.torrent_file_path("../../outside.zim")
    assert os.path.dirname(os.path.realpath(got)) == folder


def test_a_book_name_that_leads_out_of_its_folder_is_no_book(tmp_path):
    from zimi import zimparts

    (tmp_path / "lib").mkdir()
    (tmp_path / "secret.zim").write_bytes(b"x")
    assert zimparts.path_of(str(tmp_path / "lib"), "../secret.zim") is None


def test_a_voice_clip_path_is_under_the_samples_folder():
    from zimi import voices

    vid = next(iter(voices._CLIP_VOICE_IDS))
    got = voices.sample_file(vid)
    assert got is None or os.path.dirname(got) == os.path.normpath(voices.SAMPLES_DIR)
    assert voices.sample_file("../../etc/passwd") is None


# ── patterns that scanned to the end for every unclosed tag ────────────────


class _Slow(Exception):
    pass


def _within(seconds, fn, *args):
    import signal

    def fire(*_):
        raise _Slow()

    old = signal.signal(signal.SIGALRM, fire)
    signal.alarm(seconds)
    try:
        return fn(*args)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


@pytest.mark.skipif(sys.platform == "win32", reason="SIGALRM")
@pytest.mark.parametrize(
    "tag",
    ["<h1>", "<a ", "<div class='Headertext' ", "<span class='ws-noexport' "],
)
def test_a_run_of_unclosed_tags_does_not_cost_a_scan_each(tag):
    from zimi import bookpages

    page = tag * 3000
    _within(3, bookpages._lt_math, page, "t")
    _within(3, bookpages._HREF_RE.findall, page)
    _within(3, bookpages._H1_RE.sub, "", page, 1)
    _within(3, bookpages._NOEXPORT_RE.search, page)


def test_the_libretexts_preamble_is_still_hidden():
    from zimi import bookpages

    got = bookpages._lt_math('<div class="mt-x Headertext y"><p>\\newcommand</p></div><div class="b">k</div>', "t")
    assert '<div class="mt-x Headertext y" hidden>' in got
    assert '<div class="b">k</div>' in got
