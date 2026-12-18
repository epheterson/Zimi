"""StreetZim maps over BitTorrent: the Archive item's torrent with one file
selected, HTTP when BitTorrent cannot carry it, seeding of installed maps and
the mirror's hold on current builds.

No real engine: the library's calls go to fakes and the file selection is
exercised on a fake torrent. Run: pytest tests/test_streetzim_bt.py -v
"""

import os
import sys
import time

import pytest

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

import zimi.library as lib  # noqa: E402
import zimi.p2p as p2p  # noqa: E402
import zimi.server as srv  # noqa: E402
from tests.engine_fakes import engine_mock  # noqa: E402
from zimi import streetzim  # noqa: E402

ITEM = "streetzim-hawaii"
FILE = "osm-hawaii-2026-09-08.zim"
URL = f"https://archive.org/download/{ITEM}/{FILE}"
TORRENT = f"https://archive.org/download/{ITEM}/{ITEM}_archive.torrent"


@pytest.fixture
def env(tmp_path, monkeypatch):
    zim_dir = tmp_path / "zims"
    zim_dir.mkdir()
    monkeypatch.setattr(srv, "ZIM_DIR", str(zim_dir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(p2p, "is_offline", lambda: False)
    monkeypatch.setattr(p2p, "is_torrent_enabled", lambda: True)
    monkeypatch.setattr(
        streetzim, "get", lambda allow_refresh=True: ([], "none", "", False)
    )
    return zim_dir


class _Engine:
    """The surface the seeding code uses, recording what it is asked to add."""

    external = False
    retired = False

    def __init__(self, select=True, managed=None):
        self.supports_file_select = select
        self.added = []
        self._managed = managed or []

    def list_managed(self):
        return self._managed

    def add_torrent(self, source, *, dest_dir, options=None):
        self.added.append((source, dest_dir, options))
        return "gid-%d" % len(self.added)

    def remove(self, tid, *, delete_files=False):
        pass


# ── which torrent, which file ──────────────────────────────────────────────


def test_a_streetzim_download_resolves_to_the_items_torrent():
    assert lib._resolve_torrent_url(URL) == TORRENT


def test_a_kiwix_download_resolves_as_before_and_selects_nothing():
    url = "https://download.kiwix.org/zim/wikipedia/wikipedia_en_top_2026-02.zim"
    assert lib._resolve_torrent_url(url) == url + ".torrent"
    assert lib._select_options("wikipedia_en_top_2026-02.zim") == {}


def test_only_the_wanted_file_is_selected_for_a_map():
    assert lib._select_options(FILE) == {"only_file": FILE}


def test_other_archive_files_get_no_torrent():
    assert lib._resolve_torrent_url("https://archive.org/download/x/y.zim") is None


# ── downloading ────────────────────────────────────────────────────────────


def _dl(tmp_path):
    return {
        "id": "1",
        "url": URL,
        "filename": FILE,
        "dest": str(tmp_path / FILE),
        "started": time.time(),
        "done": False,
        "error": None,
        "is_update": False,
    }


_STATUS = [
    {"state": "downloading", "completed_bytes": 5, "total_bytes": 10, "peers": 2, "info_hash": "ab"},
    {"state": "complete", "completed_bytes": 10, "total_bytes": 10, "peers": 2, "info_hash": "ab"},
]


def test_the_engine_is_asked_for_one_file_of_the_items_torrent(tmp_path, monkeypatch):
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / FILE).write_bytes(b"zim")
    monkeypatch.setattr(srv, "open_archive", lambda path: object())
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    backend = engine_mock()
    backend.supports_file_select = True
    backend.add_torrent.return_value = "gid"
    seq = iter(_STATUS)
    backend.status.side_effect = lambda tid: next(seq)
    dl = _dl(tmp_path)
    out = lib._try_bt_download(
        backend, dl, torrent_url=TORRENT, staging_dir=str(staging), poll_interval=0.001
    )
    assert out == "success"
    first = backend.add_torrent.call_args_list[0]
    assert first.args[0] == TORRENT
    assert first.kwargs["options"] == {"only_file": FILE}
    assert os.path.exists(dl["dest"])


def _thread_env(monkeypatch, backend):
    monkeypatch.setattr(p2p, "get_backend", lambda **kw: backend)
    monkeypatch.setattr(lib, "_post_download_finalize", lambda dl: None)
    monkeypatch.setattr(lib, "_record_download_activity", lambda *a, **k: None)
    monkeypatch.setattr(srv, "_append_history", lambda *a, **k: None)
    monkeypatch.setattr(p2p, "get_staging_dir", lambda d: "/nowhere")
    http = []
    monkeypatch.setattr(
        lib, "_download_from_url", lambda dl, url, tmp: (http.append(url) or (False, "stop"))
    )
    return http


def test_a_map_goes_to_the_engine_with_the_items_torrent(env, tmp_path, monkeypatch):
    http = _thread_env(monkeypatch, _Engine(select=True))
    seen = []
    monkeypatch.setattr(
        lib, "_try_bt_download", lambda b, dl, **kw: seen.append(kw["torrent_url"]) or "success"
    )
    lib._download_thread(_dl(tmp_path))
    assert seen == [TORRENT] and http == []


def test_http_is_the_fallback_when_the_swarm_fails(env, tmp_path, monkeypatch):
    http = _thread_env(monkeypatch, _Engine(select=True))
    monkeypatch.setattr(lib, "_try_bt_download", lambda b, dl, **kw: "fallback")
    dl = _dl(tmp_path)
    lib._download_thread(dl)
    assert http == [URL]
    assert dl["_source"] == "http"


def test_http_when_there_is_no_engine(env, tmp_path, monkeypatch):
    http = _thread_env(monkeypatch, None)
    monkeypatch.setattr(
        lib, "_try_bt_download", lambda *a, **k: pytest.fail("no engine, no BT")
    )
    lib._download_thread(_dl(tmp_path))
    assert http == [URL]


def test_http_when_the_engine_cannot_select_one_file(env, tmp_path, monkeypatch):
    http = _thread_env(monkeypatch, _Engine(select=False))
    monkeypatch.setattr(
        lib, "_try_bt_download", lambda *a, **k: pytest.fail("an engine that would fetch the whole item")
    )
    lib._download_thread(_dl(tmp_path))
    assert http == [URL]


def test_offline_refuses_the_download_before_any_engine(env, monkeypatch):
    monkeypatch.setattr(p2p, "is_offline", lambda: True)
    dl_id, err = lib._start_import(URL)
    assert dl_id is None and err == lib.OFFLINE_DOWNLOAD_ERROR


# ── the engine's file selection ────────────────────────────────────────────


class _Files:
    def __init__(self, paths):
        self.paths = paths

    def num_files(self):
        return len(self.paths)

    def file_path(self, i):
        return self.paths[i]


class _Ti:
    def __init__(self, paths, rename_works=True):
        self._files = _Files(list(paths))
        self.rename_works = rename_works

    def files(self):
        return self._files

    def rename_file(self, i, name):
        if self.rename_works:
            self._files.paths[i] = name


class _Atp:
    def __init__(self, ti):
        self.ti = ti
        self.file_priorities = None


_ITEM_FILES = [
    f"{ITEM}/history/files/osm-hawaii-2026-09-06.zim.~1~",
    f"{ITEM}/osm-hawaii-2026-09-06.zim",
    f"{ITEM}/.____padding_file/1",
    f"{ITEM}/{FILE}",
    f"{ITEM}/{ITEM}_meta.xml",
]


def test_the_engine_wants_only_the_one_file_and_lays_it_at_the_top():
    atp = _Atp(_Ti(_ITEM_FILES))
    p2p.LibtorrentBackend._select_one_file(None, atp, FILE)
    assert atp.file_priorities == [0, 0, 0, 4, 0]
    assert atp.ti.files().file_path(3) == FILE


def test_a_file_the_torrent_does_not_hold_is_an_error():
    with pytest.raises(RuntimeError):
        p2p.LibtorrentBackend._select_one_file(None, _Atp(_Ti(_ITEM_FILES)), "osm-oahu-2026-01-01.zim")


def test_an_engine_that_cannot_rename_is_an_error_not_a_second_download():
    with pytest.raises(RuntimeError):
        p2p.LibtorrentBackend._select_one_file(None, _Atp(_Ti(_ITEM_FILES, rename_works=False)), FILE)


def test_only_the_built_in_engine_claims_file_selection():
    assert p2p.LibtorrentBackend.supports_file_select is True
    assert p2p.BTBackend.supports_file_select is False


# ── seeding installed maps ─────────────────────────────────────────────────


def test_an_installed_map_seeds_from_the_items_torrent_in_mirror_mode(env, monkeypatch):
    (env / FILE).write_bytes(b"x")
    engine = _Engine()
    monkeypatch.setattr(p2p, "get_backend", lambda **kw: engine)
    monkeypatch.setattr(p2p, "is_mirror_enabled", lambda: True)
    monkeypatch.setattr(p2p, "should_pause_for_disk_pressure", lambda d: False)
    monkeypatch.setattr(lib, "_fetch_kiwix_catalog", lambda *a, **k: (0, [], None))
    assert lib.mirror_sync() == 1
    assert engine.added == [(TORRENT, str(env), {"only_file": FILE})]


def test_a_mirror_prefers_the_torrent_it_archived(env, monkeypatch):
    (env / FILE).write_bytes(b"x")
    kept = lib._local_torrent_path(FILE)
    os.makedirs(os.path.dirname(kept))
    with open(kept, "wb") as f:
        f.write(b"d4:infoe")
    engine = _Engine()
    monkeypatch.setattr(p2p, "get_backend", lambda **kw: engine)
    monkeypatch.setattr(p2p, "is_mirror_enabled", lambda: True)
    monkeypatch.setattr(p2p, "should_pause_for_disk_pressure", lambda d: False)
    monkeypatch.setattr(lib, "_fetch_kiwix_catalog", lambda *a, **k: (0, [], None))
    assert lib.mirror_sync() == 1
    assert engine.added[0][0] == kept


def test_an_engine_that_cannot_select_does_not_seed_a_map(env, monkeypatch):
    (env / FILE).write_bytes(b"x")
    engine = _Engine(select=False)
    monkeypatch.setattr(p2p, "get_backend", lambda **kw: engine)
    monkeypatch.setattr(p2p, "is_mirror_enabled", lambda: True)
    monkeypatch.setattr(p2p, "should_pause_for_disk_pressure", lambda d: False)
    monkeypatch.setattr(lib, "_fetch_kiwix_catalog", lambda *a, **k: (0, [], None))
    assert lib.mirror_sync() == 0
    assert engine.added == []


def test_offline_a_map_with_no_kept_torrent_is_not_reached_for(env, monkeypatch):
    monkeypatch.setattr(p2p, "is_offline", lambda: True)
    assert lib._streetzim_seed_source(FILE) is None


def test_the_ledger_reseeds_a_map_with_one_file_selected(env, monkeypatch):
    (env / FILE).write_bytes(b"x")
    engine = _Engine()
    engine.is_alive = lambda: True
    monkeypatch.setattr(p2p, "peek_backend", lambda: engine)
    monkeypatch.setattr(p2p, "is_seeding_enabled", lambda: True)
    monkeypatch.setattr(p2p, "is_mirror_enabled", lambda: False)
    monkeypatch.setattr(p2p, "get_seed_ratio_cap", lambda: 2.0)
    monkeypatch.setattr(lib, "_seed_ledger", lambda: {FILE: {}})
    assert lib.reseed_from_ledger() == 1
    assert engine.added == [(TORRENT, str(env), {"only_file": FILE})]


def test_a_map_after_http_seeds_with_the_file_selected(env, monkeypatch):
    (env / FILE).write_bytes(b"x")
    engine = _Engine()
    monkeypatch.setattr(p2p, "get_backend", lambda **kw: engine)
    monkeypatch.setattr(p2p, "is_seeding_enabled", lambda: True)
    monkeypatch.setattr(p2p, "get_seed_ratio_cap", lambda: 2.0)
    monkeypatch.setattr(p2p, "is_mirror_enabled", lambda: False)
    monkeypatch.setattr(lib, "record_seed", lambda f, **k: None)
    lib._seed_after_http_download(_dl(env))
    assert engine.added == [(TORRENT, str(env), {"only_file": FILE})]


def test_a_map_is_not_a_missing_magnet(env):
    (env / FILE).write_bytes(b"x")
    lib._magnets_ensured = False
    assert lib.ensure_magnets_for_installed(network_ok=False) == 0
    assert lib._kick_magnet_resolution() is None


# ── the mirror holds current builds ────────────────────────────────────────


def test_mirror_archives_each_current_builds_item_torrent(env, monkeypatch):
    monkeypatch.setattr(
        streetzim,
        "get",
        lambda allow_refresh=True: (
            [
                {"download_url": URL},
                {"download_url": "https://archive.org/download/streetzim-malta/osm-malta-2026-11-13.zim"},
            ],
            "cache",
            "",
            False,
        ),
    )
    fetched = []
    monkeypatch.setattr(
        lib, "_archive_one_torrent", lambda url, dest, mx: fetched.append((url, dest)) or 9
    )
    tdir = os.path.join(srv.ZIMI_DATA_DIR, "bt", "torrents")
    os.makedirs(tdir)
    assert lib._archive_streetzim_torrents(tdir, 0, 1024) == 2
    assert fetched[0] == (TORRENT, os.path.join(tdir, FILE + ".torrent"))
    assert fetched[1][1].endswith("osm-malta-2026-11-13.zim.torrent")


def test_mirror_skips_what_it_already_holds_and_offline_holds_nothing(env, monkeypatch):
    monkeypatch.setattr(
        streetzim, "get", lambda allow_refresh=True: ([{"download_url": URL}], "cache", "", False)
    )
    monkeypatch.setattr(
        lib, "_archive_one_torrent", lambda *a: pytest.fail("already held or offline")
    )
    tdir = os.path.join(srv.ZIMI_DATA_DIR, "bt", "torrents")
    os.makedirs(tdir)
    with open(os.path.join(tdir, FILE + ".torrent"), "wb") as f:
        f.write(b"d")
    assert lib._archive_streetzim_torrents(tdir, 0, 1024) == 0
    os.unlink(os.path.join(tdir, FILE + ".torrent"))
    monkeypatch.setattr(p2p, "is_offline", lambda: True)
    assert lib._archive_streetzim_torrents(tdir, 0, 1024) == 0


def test_archive_catalog_torrents_includes_streetzim_when_the_catalog_is_empty(env, monkeypatch):
    monkeypatch.setattr(p2p, "is_mirror_enabled", lambda: True)
    monkeypatch.setattr(lib, "_full_catalog", lambda lang: [])
    monkeypatch.setattr(
        streetzim, "get", lambda allow_refresh=True: ([{"download_url": URL}], "cache", "", False)
    )
    monkeypatch.setattr(lib, "_archive_one_torrent", lambda *a: 5)
    lib._catalog_torrents_archived = False
    assert lib.archive_catalog_torrents(spacing=0) == 1
    lib._catalog_torrents_archived = False


PIECE = 16384


def _item_torrent(payload, before=7000):
    """The Archive item's torrent: another file first (so the map's first
    piece straddles it), then the map."""
    import hashlib

    from zimi.metalink import bencode

    stream = b"o" * before + payload
    pieces = b"".join(
        hashlib.sha1(stream[i : i + PIECE]).digest() for i in range(0, len(stream), PIECE)
    )
    info = {
        b"name": ITEM.encode(),
        b"piece length": PIECE,
        b"pieces": pieces,
        b"files": [
            {b"length": before, b"path": [b"other.zim"]},
            {b"length": len(payload), b"path": [FILE.encode()]},
        ],
    }
    return bencode({b"announce": b"http://t.invalid/a", b"info": info})


def _partial_world(tmp_path, monkeypatch, backend, good=True):
    payload = bytes(range(256)) * 400  # ~100 KB, six whole pieces
    http = _thread_env(monkeypatch, backend)
    monkeypatch.setattr(lib, "_torrent_bytes", lambda source: _item_torrent(payload))
    dl = _dl(tmp_path)
    part = payload[: len(payload) * 4 // 10]
    (tmp_path / (FILE + ".tmp")).write_bytes(part if good else b"x" * len(part))
    return dl, http


class _Builtin(_Engine):
    take_partial = p2p.LibtorrentBackend.take_partial


def test_an_http_partial_goes_to_bittorrent_with_its_bytes(env, tmp_path, monkeypatch):
    # A map that began over HTTP (an older Zimi, or no engine at the time)
    # goes to the swarm with the bytes it has: the engine checks them where
    # they lie and fetches only the rest, instead of HTTP finishing it.
    dl, http = _partial_world(tmp_path, monkeypatch, _Builtin(select=True))
    seen = []
    monkeypatch.setattr(
        lib, "_try_bt_download", lambda b, dl, **kw: seen.append(kw["home"]) or "success"
    )
    lib._download_thread(dl)
    held = str(tmp_path / (FILE + lib.BT_HELD_SUFFIX))
    assert http == [] and dl.get("fallback") is None
    assert seen[0]["dest_dir"] == str(tmp_path) and seen[0]["path"] == held
    assert seen[0]["options"] == {"save_as": FILE + lib.BT_HELD_SUFFIX}
    # Completed: neither the held bytes nor an HTTP partial is left behind.
    assert not os.path.exists(held) and not (tmp_path / (FILE + ".tmp")).exists()


class _CannotTake(_Engine):
    take_partial = p2p.BTBackend.take_partial


def test_an_engine_that_cannot_take_the_partial_finishes_it_over_http(
    env, tmp_path, monkeypatch
):
    dl, http = _partial_world(tmp_path, monkeypatch, _CannotTake(select=True))
    monkeypatch.setattr(
        lib, "_try_bt_download", lambda *a, **k: pytest.fail("finish it over HTTP")
    )
    lib._download_thread(dl)
    assert http == [URL]
    assert dl["fallback"] == "partial"
    assert (tmp_path / (FILE + ".tmp")).exists()


def test_bytes_that_are_not_the_torrents_stay_until_bittorrent_finishes(
    env, tmp_path, monkeypatch
):
    dl, http = _partial_world(tmp_path, monkeypatch, _Builtin(select=True), good=False)
    tmp = tmp_path / (FILE + ".tmp")
    seen = []

    def bt(b, dl, **kw):
        seen.append((kw["home"], tmp.exists()))
        return "success"

    monkeypatch.setattr(lib, "_try_bt_download", bt)
    lib._download_thread(dl)
    assert seen == [({}, True)]  # a clean start, the partial still there
    assert http == [] and not tmp.exists()  # gone once the torrent completed
