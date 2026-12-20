"""BitTorrent takes over a download that began over HTTP (#194) and keeps the
bytes it already has: the engine checks them where they lie and fetches only
the missing pieces. HTTP finishes the file only when no engine can carry it,
and anything heading back to HTTP is first cut to what verifies.

The last test drives a real libtorrent between two loopback-only sessions
(no DHT, LSD, UPnP or NAT-PMP); it is skipped where libtorrent is missing.
Run: pytest tests/test_bt_partial_takeover.py -v
"""

import hashlib
import os
import random
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zimi.library as lib  # noqa: E402
import zimi.p2p as p2p  # noqa: E402
import zimi.server as srv  # noqa: E402
from zimi.metalink import bencode  # noqa: E402
from tests.kit_qbittorrent import REMOTE_DL, FakeQbt, _backend, world  # noqa: E402,F401

ITEM = "streetzim-hawaii"
FILE = "osm-hawaii-2026-09-08.zim"
PIECE = 16384
BEFORE = 7000  # the item's other file, so the map's first piece straddles it


def _payload(pieces=40):
    return random.Random(7).randbytes(PIECE * pieces + 1234)


def _torrent(payload, multi=True):
    stream = (b"o" * BEFORE if multi else b"") + payload
    hashes = b"".join(
        hashlib.sha1(stream[i : i + PIECE]).digest() for i in range(0, len(stream), PIECE)
    )
    info = {b"piece length": PIECE, b"pieces": hashes}
    if multi:
        info[b"name"] = ITEM.encode()
        info[b"files"] = [
            {b"length": BEFORE, b"path": [b"other.zim"]},
            {b"length": len(payload), b"path": [FILE.encode()]},
        ]
    else:
        info.update({b"name": FILE.encode(), b"length": len(payload)})
    return bencode({b"info": info})


def _dl(zim_dir):
    return {"id": "1", "url": "https://example.invalid/" + FILE, "filename": FILE,
            "dest": str(zim_dir / FILE), "started": time.time(), "done": False,
            "error": None, "is_update": False}


# ── where the file sits, and how much of it is good ─────────────────────────


def test_the_span_of_a_file_in_an_items_torrent():
    payload = _payload(3)
    span = lib._torrent_span(_torrent(payload), FILE)
    assert (span["offset"], span["length"], span["name"]) == (BEFORE, len(payload), None)
    single = lib._torrent_span(_torrent(payload, multi=False), FILE)
    assert (single["offset"], single["name"]) == (0, FILE)
    assert lib._torrent_span(_torrent(payload), "other-2026-01-01.zim") is None
    assert lib._torrent_span(b"not a torrent", FILE) is None


def test_the_verified_prefix_stops_at_the_first_bad_piece(tmp_path):
    payload = _payload()
    span = lib._torrent_span(_torrent(payload), FILE)
    head = PIECE - BEFORE
    f = tmp_path / "p"
    f.write_bytes(payload[: head + 10 * PIECE + 500])
    assert lib._verified_prefix(str(f), span) == head + 10 * PIECE
    assert lib._verified_prefix(str(f), span, max_pieces=1) == head + PIECE
    # Full size with holes after the good bytes, as an engine leaves it.
    f.write_bytes(payload[: head + 4 * PIECE] + bytes(len(payload) - head - 4 * PIECE))
    assert lib._verified_prefix(str(f), span) == head + 4 * PIECE
    f.write_bytes(b"x" * len(payload))
    assert lib._verified_prefix(str(f), span) == 0
    f.write_bytes(payload[: head + PIECE - 1])  # under one whole piece
    assert lib._verified_prefix(str(f), span) == 0


def test_bytes_heading_back_to_http_are_cut_to_what_verifies(tmp_path):
    payload = _payload()
    span = lib._torrent_span(_torrent(payload), FILE)
    dl = _dl(tmp_path)
    held = tmp_path / (FILE + lib.BT_HELD_SUFFIX)
    head = PIECE - BEFORE
    held.write_bytes(payload[: head + 6 * PIECE] + bytes(len(payload) - head - 6 * PIECE))
    lib._reclaim_held_partial(dl, dl["dest"] + ".tmp", span)
    assert not held.exists()
    assert (tmp_path / (FILE + ".tmp")).read_bytes() == payload[: head + 6 * PIECE]


def test_an_http_partial_already_there_wins_over_held_bytes(tmp_path):
    dl = _dl(tmp_path)
    (tmp_path / (FILE + lib.BT_HELD_SUFFIX)).write_bytes(b"held")
    (tmp_path / (FILE + ".tmp")).write_bytes(b"http")
    lib._reclaim_held_partial(dl, dl["dest"] + ".tmp", None)
    assert not (tmp_path / (FILE + lib.BT_HELD_SUFFIX)).exists()
    assert (tmp_path / (FILE + ".tmp")).read_bytes() == b"http"


def test_held_bytes_count_as_a_wanted_partial(tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "ZIM_DIR", str(tmp_path))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / (FILE + lib.BT_HELD_SUFFIX)).write_bytes(b"x")
    protected, orphaned = lib.classify_partials()
    assert [o["filename"] for o in orphaned] == [FILE + lib.BT_HELD_SUFFIX]
    monkeypatch.setattr(lib, "_pending_download_filenames", lambda: {FILE})
    protected, orphaned = lib.classify_partials()
    assert [p["filename"] for p in protected] == [FILE + lib.BT_HELD_SUFFIX]


# ── an engine the operator runs ─────────────────────────────────────────────


def test_an_external_client_is_handed_the_partial_then_checks_it_before_starting(
    world, tmp_path, monkeypatch  # noqa: F811
):
    fake, dl_local, lib_local, _ = world
    staging = dl_local  # the client's /downloads, which Zimi sees here
    backend = _backend(fake, lib_local, staging, f"{REMOTE_DL}={staging}")
    payload = _payload()
    data = _torrent(payload, multi=False)
    tfile = tmp_path / "map.torrent"
    tfile.write_bytes(data)
    dl = _dl(lib_local)
    tmp = lib_local / (FILE + ".tmp")
    tmp.write_bytes(payload[: len(payload) * 4 // 10])
    home = lib._bt_home_for_partial(backend, dl, str(tmp), str(tfile), str(staging))
    assert home["options"] == {"recheck": True} and home["dest_dir"] == str(staging)
    assert not tmp.exists() and (staging / FILE).read_bytes() == payload[: len(payload) * 4 // 10]
    tid = backend.add_torrent(str(tfile), dest_dir=home["dest_dir"], options=home["options"])
    # Added stopped, checked with the file already in place, then started.
    assert fake.calls == [("add", "stoppedDL"), ("recheck", True), ("start", tid)]


def test_an_external_client_that_cannot_see_staging_leaves_it_to_http(
    world, tmp_path  # noqa: F811
):
    fake, dl_local, lib_local, staging = world
    backend = _backend(fake, lib_local, staging, f"{REMOTE_DL}={dl_local}")
    payload = _payload()
    tfile = tmp_path / "map.torrent"
    tfile.write_bytes(_torrent(payload, multi=False))
    dl = _dl(lib_local)
    tmp = lib_local / (FILE + ".tmp")
    tmp.write_bytes(payload[: PIECE * 3])
    assert lib._bt_home_for_partial(backend, dl, str(tmp), str(tfile), str(staging)) is None
    assert tmp.exists()


def _transmission_backend(fake, lib_local, staging, paths):
    from zimi import btclient
    from zimi import transmission as tr

    cfg = {"kind": "transmission", "url": fake.url, "user": "", "password": "",
           "category": "zimi", "paths": btclient.parse_paths(paths)}
    b = tr.TransmissionBackend(cfg, library_dir=str(lib_local), staging_dir=str(staging))
    assert b.available()
    return b


def _give_up_after_takeover(backend, tfile, dl, lib_local, staging):
    payload = _payload()
    kept = len(payload) * 4 // 10
    tmp = lib_local / (FILE + ".tmp")
    tmp.write_bytes(payload[:kept])
    home = lib._bt_home_for_partial(backend, dl, str(tmp), str(tfile), str(staging))
    tid = backend.add_torrent(str(tfile), dest_dir=home["dest_dir"], options=home["options"])
    # the client has grown the file to full size with holes, as clients do
    with open(staging / FILE, "r+b") as f:
        f.truncate(len(payload))
    lib._bt_give_up(backend, tid, dl, home)
    return payload, kept, home, tid


@pytest.mark.parametrize("client", ["qbittorrent", "transmission"])
def test_an_external_client_gives_the_bytes_back_when_bittorrent_gives_up(
    client, tmp_path
):
    from tests.kit_transmission import FakeTransmission

    dl_local, lib_local, staging = (tmp_path / n for n in ("dl", "library", "staging"))
    for d in (dl_local, lib_local, staging):
        d.mkdir()
    disk = {REMOTE_DL: str(dl_local), "/zims": str(lib_local)}
    fake = FakeTransmission(disk) if client == "transmission" else FakeQbt(disk)
    try:
        make = _transmission_backend if client == "transmission" else _backend
        backend = make(fake, lib_local, dl_local, f"{REMOTE_DL}={dl_local}")
        payload = _payload()
        tfile = tmp_path / "map.torrent"
        tfile.write_bytes(_torrent(payload, multi=False))
        dl = _dl(lib_local)
        payload, kept, home, tid = _give_up_after_takeover(
            backend, tfile, dl, lib_local, dl_local
        )
        # the torrent left the client, its file did not go with it
        assert not fake.torrents
        held = lib_local / (FILE + lib.BT_HELD_SUFFIX)
        assert held.exists() and not (dl_local / FILE).exists()
        # HTTP then resumes from the verified whole pieces only
        lib._reclaim_held_partial(dl, str(lib_local / (FILE + ".tmp")), home["span"])
        tmp = lib_local / (FILE + ".tmp")
        good = (kept // PIECE) * PIECE
        assert tmp.stat().st_size == good and tmp.read_bytes() == payload[:good]
        assert not held.exists()
    finally:
        fake.close()


# ── the real engine ─────────────────────────────────────────────────────────

LOOPBACK = {
    "listen_interfaces": "127.0.0.1:0",
    "enable_dht": False,
    "enable_lsd": False,
    "enable_upnp": False,
    "enable_natpmp": False,
    "allow_multiple_connections_per_ip": True,
}


def _until(cond, what, limit=60.0):
    deadline = time.monotonic() + limit
    while not cond():
        if time.monotonic() > deadline:
            raise AssertionError("timed out waiting for " + what)
        time.sleep(0.05)


def test_libtorrent_keeps_the_http_bytes_and_fetches_only_the_rest(tmp_path, monkeypatch):
    lt = pytest.importorskip("libtorrent")

    class LoopbackLt:
        """libtorrent whose sessions listen on 127.0.0.1 only and never reach out."""

        def __getattr__(self, name):
            return getattr(lt, name)

        def session(self, settings=None):
            return lt.session({**(settings or {}), **LOOPBACK})

    payload = _payload()
    seed_dir = tmp_path / "seed"
    (seed_dir / ITEM).mkdir(parents=True)
    # The other file goes first, so the map's first piece straddles it, as in
    # an Archive item. Added one by one: add_files takes the folder in the
    # filesystem's own listing order, which differs between OSes.
    (seed_dir / ITEM / "a-other.zim").write_bytes(b"o" * BEFORE)
    (seed_dir / ITEM / FILE).write_bytes(payload)
    fs = lt.file_storage()
    fs.add_file(ITEM + "/a-other.zim", BEFORE)
    fs.add_file(ITEM + "/" + FILE, len(payload))
    ct = lt.create_torrent(fs, PIECE, flags=lt.create_torrent.v1_only)
    lt.set_piece_hashes(ct, str(seed_dir))
    tfile = tmp_path / "item.torrent"
    tfile.write_bytes(lt.bencode(ct.generate()))

    seeder = LoopbackLt().session()
    seed = seeder.add_torrent({"ti": lt.torrent_info(str(tfile)), "save_path": str(seed_dir)})
    _until(lambda: seed.status().is_seeding, "the seeder")

    zim_dir = tmp_path / "zims"
    zim_dir.mkdir()
    monkeypatch.setattr(srv, "ZIM_DIR", str(zim_dir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(srv, "open_archive", lambda path: None)
    monkeypatch.setattr(p2p, "_lt_module", LoopbackLt())
    monkeypatch.setattr(p2p, "_lt_import_failed", False)
    monkeypatch.setattr(p2p, "is_seeding_enabled", lambda: False)
    staging = tmp_path / "data" / "staging"
    backend = p2p.LibtorrentBackend(
        bt_port=0, data_dir=str(tmp_path / "data"), staging_dir=str(staging)
    )
    dl = _dl(zim_dir)
    partial = len(payload) * 4 // 10
    (zim_dir / (FILE + ".tmp")).write_bytes(payload[:partial])
    try:
        home = lib._bt_home_for_partial(
            backend, dl, dl["dest"] + ".tmp", str(tfile), str(staging)
        )
        assert home and home["path"] == dl["dest"] + lib.BT_HELD_SUFFIX
        out = []
        t = threading.Thread(
            target=lambda: out.append(
                lib._try_bt_download(
                    backend, dl, torrent_url=str(tfile), staging_dir=str(staging),
                    poll_interval=0.05, home=home,
                )
            ),
            daemon=True,
        )
        t.start()
        # The check is over before any peer is known: what it kept came off
        # the disk, not the wire.
        _until(lambda: "kept_bytes" in dl, "the check")
        handle = backend._handles[dl["bt_info_hash"]]
        assert handle.status().total_payload_download == 0
        whole = (BEFORE + partial) // PIECE - 1  # whole pieces inside the partial
        assert dl["kept_bytes"] == whole * PIECE
        have = handle.status().pieces
        assert all(have[1 : 1 + whole]) and not any(have[1 + whole :])

        handle.connect_peer(("127.0.0.1", seeder.listen_port()))
        t.join(120)
        assert out == ["success"]
        with open(dl["dest"], "rb") as f:
            got = f.read()
        if got != payload:
            first = next((i for i, (a, b) in enumerate(zip(got, payload)) if a != b), min(len(got), len(payload)))
            pytest.fail("the file differs from offset %d (piece %d of the stream): %d bytes, %d wanted" % (
                first, (BEFORE + first) // PIECE, len(got), len(payload)))
        assert not os.path.exists(dl["dest"] + lib.BT_HELD_SUFFIX)
        # Only the rest crossed the wire (the straddling first piece included).
        sent = seed.status().total_payload_upload
        assert sent <= len(payload) - whole * PIECE + 2 * PIECE
    finally:
        backend.stop()
        del seeder
