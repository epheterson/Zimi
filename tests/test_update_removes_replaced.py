"""An update removes the file it replaced once the new one opens and holds entries,
and a Kiwix re-issue letter (_2026-07b) is part of the date.
Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_update_removes_replaced.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zimi.library as library  # noqa: E402
import zimi.server as server  # noqa: E402


@pytest.mark.parametrize(
    "name,expect",
    [
        ("wikipedia_zh_all_mini_2026-07b.zim", ("wikipedia_zh_all_mini", "2026-07b")),
        ("wikipedia_zh_all_mini_2026-05.zim", ("wikipedia_zh_all_mini", "2026-05")),
        ("zimi_almanac_maxi_2026-11c.zim", ("zimi_almanac_maxi", "2026-11c")),
    ],
)
def test_reissue_letter_is_part_of_the_date(name, expect):
    assert server._extract_zim_date(name) == expect


def test_reissue_orders_after_its_month():
    assert server._extract_zim_date("a_2026-07.zim")[1] < server._extract_zim_date("a_2026-07b.zim")[1]


def _env(monkeypatch, tmp_path, opens=True, entries=5):
    monkeypatch.setattr(server, "ZIM_DIR", str(tmp_path))
    for fn in ("_search_cache_clear", "_suggest_cache_clear", "_clean_stale_title_indexes", "_build_all_qid_indexes"):
        monkeypatch.setattr(server, fn, lambda: None)
    monkeypatch.setattr(server, "_append_history", lambda ev: None)
    monkeypatch.setattr(server, "register_zim_file", lambda path, removed_files=(): True)

    class Arch:
        all_entry_count = entries

    def open_archive(path):
        if not opens:
            raise RuntimeError("corrupt")
        return Arch()

    monkeypatch.setattr(server, "open_archive", open_archive)


def _dl(tmp_path, name):
    dest = tmp_path / name
    dest.write_bytes(b"new")
    return {"filename": name, "dest": str(dest), "url": "https://example.org/" + name, "total_bytes": 3}


def test_a_reissue_removes_the_month_it_replaced(tmp_path, monkeypatch):
    _env(monkeypatch, tmp_path)
    old = tmp_path / "wikipedia_zh_all_mini_2026-05.zim"
    old.write_bytes(b"old")
    library._post_download_finalize(_dl(tmp_path, "wikipedia_zh_all_mini_2026-07b.zim"))
    assert not old.exists()


def test_the_older_reissue_goes_when_the_next_month_lands(tmp_path, monkeypatch):
    _env(monkeypatch, tmp_path)
    old = tmp_path / "wikipedia_zh_all_mini_2026-07b.zim"
    old.write_bytes(b"old")
    library._post_download_finalize(_dl(tmp_path, "wikipedia_zh_all_mini_2026-08.zim"))
    assert not old.exists()


def test_an_almanac_hd_update_removes_the_older_month(tmp_path, monkeypatch):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("zimi.almanachd.on_installed", lambda kind: None)
    old = tmp_path / "zimi_almanac_maxi_2026-11b.zim"
    old.write_bytes(b"old")
    dl = _dl(tmp_path, "zimi_almanac_maxi_2026-11c.zim")
    dl["_source"] = "almanac_hd"
    library._post_download_finalize(dl)
    assert not old.exists()


@pytest.mark.parametrize("opens,entries", [(False, 5), (True, 0)])
def test_a_replacement_that_does_not_check_out_keeps_the_old_file(tmp_path, monkeypatch, opens, entries):
    _env(monkeypatch, tmp_path, opens=opens, entries=entries)
    old = tmp_path / "wikipedia_zh_all_mini_2026-05.zim"
    old.write_bytes(b"old")
    library._post_download_finalize(_dl(tmp_path, "wikipedia_zh_all_mini_2026-07b.zim"))
    assert old.exists()


def test_a_followed_flavour_removes_the_old_flavour_only_after_it_checks_out(tmp_path, monkeypatch):
    old = tmp_path / "wiktionary_en_all_maxi_2024-05.zim"
    old.write_bytes(b"old")
    for opens, gone in ((False, False), (True, True)):
        _env(monkeypatch, tmp_path, opens=opens)
        dl = _dl(tmp_path, "wiktionary_en_all_nopic_2026-11.zim")
        dl["replaces"] = str(old)
        library._post_download_finalize(dl)
        assert (not old.exists()) is gone


def _pick(*names):
    return server._zim_pick([(0, "/z/" + n) for n in names])


def test_a_richer_flavour_far_behind_a_newer_one_does_not_hold_the_name():
    assert _pick("wiktionary_en_all_maxi_2024-05.zim", "wiktionary_en_all_nopic_2026-02.zim").endswith("nopic_2026-02.zim")


def test_a_richer_flavour_within_a_year_still_holds_the_name():
    assert _pick("wikipedia_en_all_maxi_2026-02.zim", "wikipedia_en_all_mini_2026-07.zim").endswith("maxi_2026-02.zim")


def test_the_holder_rule_matches_the_scan_rule():
    assert not server._zim_holder_keeps("/z/wiktionary_en_all_maxi_2024-05.zim", "/z/wiktionary_en_all_nopic_2026-02.zim")
    assert server._zim_holder_keeps("/z/wikipedia_en_all_maxi_2026-02.zim", "/z/wikipedia_en_all_mini_2026-07.zim")


def test_storage_labels_a_second_flavour_apart_from_an_older_edition(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ZIM_DIR", str(tmp_path))
    files = {
        "wikipedia_en_all_mini_2026-01.zim": "wikipedia_en_all_maxi_2026-06.zim",
        "wikipedia_en_all_maxi_2025-12.zim": "wikipedia_en_all_maxi_2026-06.zim",
    }
    for old, new in files.items():
        (tmp_path / old).write_bytes(b"x")
        (tmp_path / new).write_bytes(b"x")
    monkeypatch.setattr(server, "_older_copies", {str(tmp_path / o): str(tmp_path / n) for o, n in files.items()})
    kinds = {o["file"]: o["kind"] for o in server.older_copies()}
    assert kinds == {"wikipedia_en_all_mini_2026-01.zim": "also", "wikipedia_en_all_maxi_2025-12.zim": "older"}
