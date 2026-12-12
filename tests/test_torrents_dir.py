"""One place says where held torrents live and how big one may be."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from zimi import library, nearbycatalog  # noqa: E402
from zimi import server as _srv  # noqa: E402


def test_every_user_of_the_torrent_folder_follows_the_one_function(tmp_path, monkeypatch):
    monkeypatch.setattr(_srv, "ZIMI_DATA_DIR", str(tmp_path))
    here = os.path.join(str(tmp_path), "bt", "torrents")
    assert _srv.torrents_dir() == here
    assert os.path.dirname(library._local_torrent_path("a.zim")) == here


def test_one_cap_for_a_held_torrent():
    assert not hasattr(nearbycatalog, "TORRENT_MAX_BYTES")
    assert library.archive_catalog_torrents.__defaults__[1] == _srv.TORRENT_MAX_BYTES


def test_one_reader_caps_a_held_torrent_and_refuses_a_bad_name(tmp_path, monkeypatch):
    monkeypatch.setattr(_srv, "ZIMI_DATA_DIR", str(tmp_path))
    os.makedirs(_srv.torrents_dir())
    held = os.path.join(_srv.torrents_dir(), "a.zim.torrent")
    with open(held, "wb") as f:
        f.write(b"d4:infod4:name5:a.zimee")
    assert nearbycatalog.read_torrent("a.zim") == b"d4:infod4:name5:a.zimee"
    assert nearbycatalog.read_torrent("missing.zim") == b""
    for bad in ("../a.zim", "a/a.zim", "a.zim.torrent", "", None, "a b.zim"):
        assert nearbycatalog.read_torrent(bad) == b""
    monkeypatch.setattr(_srv, "TORRENT_MAX_BYTES", 8)
    assert nearbycatalog.read_torrent("a.zim") == b""
    with open(held, "wb") as f:
        f.write(b"x" * 8)
    assert nearbycatalog.read_torrent("a.zim") == b"x" * 8


def test_library_and_nearby_share_one_validator_and_one_path_builder():
    assert library._validate_zim_filename is nearbycatalog.validate_zim_filename
    assert library._local_torrent_path is nearbycatalog.torrent_file_path
