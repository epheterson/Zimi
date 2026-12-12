"""An external qBittorrent as the engine (#53), against a fake qBittorrent.

The fake speaks the part of Web API v2 Zimi uses, keeps its own view of the
disk under remote paths (as a container that mounts it elsewhere would), and
completes a download when the test says so.
"""

import http.server
import json
import os
import re
import sys
import threading
import time
import urllib.parse

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zimi import library, p2p  # noqa: E402
from zimi import btclient  # noqa: E402
from zimi import qbittorrent as qbt  # noqa: E402
from zimi.metalink import bencode  # noqa: E402
from tests.kit_qbittorrent import FakeQbt, REMOTE_DL, REMOTE_LIB, _backend, _torrent, world  # noqa: E402,F401











def _write_torrent(tmp_path, name):
    data, tid = _torrent(name)
    p = tmp_path / (name + ".torrent")
    p.write_bytes(data)
    return str(p), tid


# ── paths ────────────────────────────────────────────────────────────────


def test_path_mappings_go_both_ways_and_prefer_the_longest(tmp_path):
    pairs = btclient.parse_paths(
        f"/downloads={tmp_path}/dl; /downloads/zimi={tmp_path}/z\n junk \n"
    )
    assert len(pairs) == 2
    assert btclient.to_local("/downloads/zimi/a.zim", pairs) == os.path.join(str(tmp_path), "z", "a.zim")
    assert btclient.to_local("/downloads/other/a.zim", pairs) == os.path.join(str(tmp_path), "dl", "other", "a.zim")
    assert btclient.to_remote(f"{tmp_path}/z/a.zim", pairs) == "/downloads/zimi/a.zim"
    # Unmapped: the same path locally (the *arr default), unknown remotely.
    assert btclient.to_local("/elsewhere/a.zim", pairs) == "/elsewhere/a.zim"
    assert btclient.to_remote("/elsewhere/a.zim", pairs) is None


def test_a_windows_qbittorrent_maps_to_posix_paths(tmp_path):
    pairs = btclient.parse_paths(f"D:\\Torrents={tmp_path}/t")
    assert btclient.to_local("D:\\Torrents\\zimi\\a.zim", pairs) == os.path.join(
        str(tmp_path), "t", "zimi", "a.zim"
    )
    assert btclient.to_remote(f"{tmp_path}/t/zimi", pairs) == "D:\\Torrents\\zimi"


# ── the client ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("bare_login", [False, True], ids=["Ok. and Fails.", "empty and 401 (#122)"])
def test_logs_in_when_asked_and_says_so_when_the_password_is_wrong(tmp_path, bare_login):
    fake = FakeQbt({REMOTE_DL: str(tmp_path)}, password="s3cret", bare_login=bare_login)
    try:
        assert qbt.Client(fake.url, "admin", "s3cret").text("app/version") == "v5.2.3"
        assert fake.logins == 1
        with pytest.raises(btclient.ClientError, match="refused the username or password"):
            qbt.Client(fake.url, "admin", "wrong").text("app/version")
    finally:
        fake.close()


def test_probe_reports_what_zimi_can_see(world):
    fake, dl_local, lib_local, _ = world
    cfg = {"kind": "qbittorrent", "url": fake.url, "user": "", "password": "", "category": "zimi", "paths": []}
    got = btclient.probe(cfg, library_dir=str(lib_local))
    assert got["ok"] and got["version"] == "v5.2.3"
    assert not got["visible"] and not got["library_mapped"]
    cfg["paths"] = btclient.parse_paths(f"{REMOTE_DL}={dl_local};{REMOTE_LIB}={lib_local}")
    got = btclient.probe(cfg, library_dir=str(lib_local))
    assert got["visible"] and got["library_mapped"]
    bad = btclient.probe(dict(cfg, url="http://127.0.0.1:9"), library_dir=None)
    # A key the page words in its own language; the details stay in the log.
    assert not bad["ok"] and bad["error_key"] == "btc_err_unreachable" and "error" not in bad


# ── the engine ──────────────────────────────────────────────────────────


def test_a_download_lands_in_zimis_category_where_both_can_see_it(world, tmp_path):
    fake, dl_local, lib_local, staging = world
    b = _backend(fake, lib_local, staging, f"{REMOTE_DL}={dl_local}")
    src, tid = _write_torrent(tmp_path, "wiki.zim")
    assert b.add_torrent(src, dest_dir=str(staging)) == tid
    t = fake.torrents[tid]
    assert t["category"] == "zimi" and "zimi" in fake.categories
    # Staging is not mapped, so the category's own folder.
    assert t["save_path"] == f"{REMOTE_DL}/zimi"
    assert b.status(tid)["state"] == "downloading"
    # A restart adding it again finds it.
    assert b.add_torrent(src, dest_dir=str(staging)) == tid
    assert len(fake.torrents) == 1
    b.pause(tid)
    assert b.status(tid)["state"] == "paused"
    b.resume(tid)
    fake.finish(tid)
    assert b.status(tid)["state"] == "complete"
    assert b.payload_path(tid, "wiki.zim", str(staging)) == str(
        dl_local / "zimi" / "wiki.zim"
    )


def test_qbittorrent_4_pauses_and_resumes(tmp_path):
    fake = FakeQbt({REMOTE_DL: str(tmp_path)}, v5=False)
    try:
        b = _backend(fake, tmp_path / "lib", tmp_path, "")
        src, tid = _write_torrent(tmp_path, "w.zim")
        b.add_torrent(src, dest_dir=str(tmp_path))
        b.pause(tid)
        assert b.status(tid)["state"] == "paused"
        b.resume(tid)
        assert b.status(tid)["state"] == "downloading"
    finally:
        fake.close()


def test_with_the_library_mapped_qbittorrent_moves_it_in_and_keeps_seeding(
    world, tmp_path
):
    fake, dl_local, lib_local, staging = world
    b = _backend(
        fake, lib_local, staging, f"{REMOTE_DL}={dl_local};{REMOTE_LIB}={lib_local}"
    )
    src, tid = _write_torrent(tmp_path, "wiki.zim")
    b.add_torrent(src, dest_dir=str(staging))
    fake.finish(tid)
    payload = b.payload_path(tid, "wiki.zim", str(staging))
    dest = str(lib_local / "wiki.zim")
    assert b.install(tid, payload, dest) == tid
    assert open(dest, "rb").read() == b"hello world"
    assert not os.path.exists(payload)
    assert fake.torrents[tid]["save_path"] == REMOTE_LIB
    # Stopping the seed never deletes a library file.
    b.remove(tid, delete_files=True)
    assert tid not in fake.torrents and os.path.exists(dest)


def test_without_the_library_mapped_zimi_links_it_out_and_qbittorrent_keeps_its_own(
    world, tmp_path
):
    fake, dl_local, lib_local, staging = world
    b = _backend(fake, lib_local, staging, f"{REMOTE_DL}={dl_local}")
    src, tid = _write_torrent(tmp_path, "wiki.zim")
    b.add_torrent(src, dest_dir=str(staging))
    fake.finish(tid)
    payload = b.payload_path(tid, "wiki.zim", str(staging))
    dest = str(lib_local / "wiki.zim")
    b.install(tid, payload, dest)
    assert os.path.exists(dest) and os.path.exists(payload)
    # Its own copy goes with the torrent; the library's stays.
    b.remove(tid, delete_files=True)
    assert not os.path.exists(payload) and os.path.exists(dest)


def test_a_library_mapping_removed_later_never_lets_the_client_delete_the_zim(world, tmp_path):
    """Seeding a library ZIM in place, then the library folder's mapping is
    removed (or mistyped) in Settings: the client's path no longer translates,
    and a seed stop with files must not delete the ZIM through its mount."""
    fake, dl_local, lib_local, staging = world
    both = f"{REMOTE_DL}={dl_local};{REMOTE_LIB}={lib_local}"
    b = _backend(fake, lib_local, staging, both)
    removed, mistyped = f"{REMOTE_DL}={dl_local}", f"{REMOTE_DL}={dl_local};{REMOTE_LIB}x={lib_local}"
    for name, paths in (("wiki.zim", removed), ("other.zim", mistyped)):
        src, tid = _write_torrent(tmp_path, name)
        b.add_torrent(src, dest_dir=str(staging))
        fake.finish(tid)
        dest = str(lib_local / name)
        b.install(tid, b.payload_path(tid, name, str(staging)), dest)
        _backend(fake, lib_local, staging, paths).remove(tid, delete_files=True)
        assert tid not in fake.torrents and os.path.exists(dest), paths


def test_a_hand_over_with_the_library_unmapped_keeps_an_unfinished_library_seed(world, tmp_path):
    """A library seed that is not whole (a recheck found it differs) is
    in-flight to release(); with the library's mapping gone its path does not
    translate, and the hand-over must not have the client delete it."""
    fake, dl_local, lib_local, staging = world
    b = _backend(fake, lib_local, staging, f"{REMOTE_DL}={dl_local};{REMOTE_LIB}={lib_local}")
    src, tid = _write_torrent(tmp_path, "wiki.zim")
    b.add_torrent(src, dest_dir=str(staging))
    fake.finish(tid)
    dest = str(lib_local / "wiki.zim")
    b.install(tid, b.payload_path(tid, "wiki.zim", str(staging)), dest)
    fake.torrents[tid].update(state="downloading", progress=0.5, completed=5)
    _backend(fake, lib_local, staging, f"{REMOTE_DL}={dl_local}").release()
    assert tid not in fake.torrents and os.path.exists(dest)


def test_a_finished_copy_paused_in_the_client_is_still_a_seeder(world, tmp_path):
    """Complete is about the data, not the run state: a paused finished copy
    still counts against the ratio cap and is retired with its library file."""
    fake, dl_local, lib_local, staging = world
    b = _backend(fake, lib_local, staging, f"{REMOTE_DL}={dl_local}")
    src, tid = _write_torrent(tmp_path, "wiki.zim")
    b.add_torrent(src, dest_dir=str(staging))
    fake.finish(tid)
    b.pause(tid)
    (row,) = b.list_managed()
    assert (row["status"], row["seeder"]) == ("paused", "true")


def test_seeding_the_library_needs_qbittorrent_to_see_it(world, tmp_path):
    fake, dl_local, lib_local, staging = world
    b = _backend(fake, lib_local, staging, f"{REMOTE_DL}={dl_local}")
    src, _ = _write_torrent(tmp_path, "wiki.zim")
    with pytest.raises(btclient.ClientError, match="cannot see the library"):
        b.add_torrent(src, dest_dir=str(lib_local))
    b = _backend(
        fake, lib_local, staging, f"{REMOTE_DL}={dl_local};{REMOTE_LIB}={lib_local}"
    )
    tid = b.add_torrent(src, dest_dir=str(lib_local), options={"seed_mode": True})
    t = fake.torrents[tid]
    assert t["save_path"] == REMOTE_LIB and t["skip"] == "true"


def test_never_touches_a_torrent_outside_its_category(world, tmp_path):
    fake, dl_local, lib_local, staging = world
    b = _backend(fake, lib_local, staging, f"{REMOTE_DL}={dl_local}")
    fake.torrents["f" * 40] = {
        "hash": "f" * 40,
        "category": "tv",
        "content_path": f"{REMOTE_DL}/tv/x",
        "state": "uploading",
        "progress": 1.0,
        "size": 1,
    }
    b.remove("f" * 40, delete_files=True)
    assert "f" * 40 in fake.torrents
    assert b.list_managed() == []


def test_the_download_loop_installs_through_qbittorrent(world, tmp_path, monkeypatch):
    """library._try_bt_download end to end with the external engine: the
    file arrives in the library and qBittorrent keeps seeding it there."""
    fake, dl_local, lib_local, staging = world
    b = _backend(
        fake, lib_local, staging, f"{REMOTE_DL}={dl_local};{REMOTE_LIB}={lib_local}"
    )
    src, tid = _write_torrent(tmp_path, "wiki.zim")
    monkeypatch.setattr(library._srv, "open_archive", lambda path: object())
    monkeypatch.setattr(p2p, "is_seeding_enabled", lambda: True)
    monkeypatch.setattr(p2p, "get_seed_ratio_cap", lambda: 1.0)
    seeded = []
    monkeypatch.setattr(
        library, "record_seed", lambda f, origin="download": seeded.append(f)
    )
    monkeypatch.setattr(library, "_record_torrent_metadata", lambda *a, **k: None)
    dl = {
        "id": "1",
        "filename": "wiki.zim",
        "dest": str(lib_local / "wiki.zim"),
        "started": time.time(),
    }
    def finish_once_added():
        # The torrent is finished once the loop has handed it to the fake client: a fixed timer fired before the hand-over
        # on a slow runner (KeyError in the timer's thread, then the loop's fallback).
        deadline = time.time() + 30
        while tid not in fake.torrents and time.time() < deadline:
            time.sleep(0.02)
        fake.finish(tid)

    threading.Thread(target=finish_once_added, daemon=True).start()
    got = library._try_bt_download(
        b, dl, torrent_url=src, staging_dir=str(staging), poll_interval=0.05
    )
    assert got == "success"
    assert open(dl["dest"], "rb").read() == b"hello world"
    assert fake.torrents[tid]["save_path"] == REMOTE_LIB
    assert seeded == ["wiki.zim"] and dl["bt_gid"] == tid


def test_settings_pick_the_engine_and_never_hand_back_the_password(
    tmp_path, monkeypatch
):
    for k in btclient.ENV.values():
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(p2p, "_prefs_path", str(tmp_path / "prefs.json"))
    assert btclient.config() is None and p2p.engine_name() == "libtorrent"
    for k, v in (
        ("url", "http://qbt:8080/"),
        ("password", "pw"),
        ("paths", "/downloads=/data/dl"),
    ):
        p2p.set_pref(btclient.PREF[k], v)
    cfg = btclient.config()
    assert cfg["url"] == "http://qbt:8080" and cfg["category"] == "zimi"
    assert cfg["paths"] == [("/downloads", "/data/dl")]
    assert p2p.engine_name() == "qbittorrent"
    from zimi import manage

    view = manage._btc_view()
    assert view["password_set"] is True and "pw" not in json.dumps(view)
    # The environment owns it when set.
    monkeypatch.setenv("ZIMI_BT_CLIENT_URL", "http://other:8080")
    assert (
        btclient.config()["url"] == "http://other:8080"
        and manage._btc_locked() == "ZIMI_BT_CLIENT_URL"
    )


def test_while_anyone_can_change_settings_the_connection_comes_only_from_the_environment(monkeypatch):
    from zimi import manage

    for k in btclient.ENV.values():
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(manage, "manage_open", lambda: True)
    monkeypatch.setattr(manage, "manage_open_env", lambda: None)
    assert manage._btc_locked() == "open"
    monkeypatch.setattr(manage, "manage_open_env", lambda: True)
    assert manage._btc_locked() is None


def test_reads_both_answers_to_an_add():
    assert qbt._added(b"Ok.")
    assert qbt._added(b'{"added_torrent_ids":["ab"],"failure_count":0,"pending_count":0,"success_count":1}')
    assert qbt._added(b'{"failure_count":0,"pending_count":1,"success_count":0}')
    assert not qbt._added(b"Fails.")
    assert not qbt._added(b'{"failure_count":1,"pending_count":0,"success_count":0}')
