"""Shared by the modules that build on almanac hd sizes: what they take from it lives here, so no test module imports another."""

import os
import sys
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from zimi import almanachd, library, outbound  # noqa: E402
HD_FILE = "zimi_almanac_hd_2026-11c.zim"
MAX_FILE = "zimi_almanac_hd_maxi_2026-11c.zim"


def _rel(max_entry=None):
    rel = {
        "file": HD_FILE,
        "size": 1_990_000_000,
        "sha256": "ab" * 32,
        "tag": "v1.16.0",
    }
    if max_entry:
        rel["max"] = max_entry
    return rel


MAX = {
    "file": MAX_FILE,
    "size": 4_000_000_000,
    "sha256": "cd" * 32,
    "chunks": [
        {"file": MAX_FILE + "aa", "size": 2_000_000_000, "sha256": "01" * 32},
        {"file": MAX_FILE + "ab", "size": 2_000_000_000, "sha256": "02" * 32},
    ],
}


@pytest.fixture
def prefs(monkeypatch):
    from zimi import manage

    saved = {}
    monkeypatch.setattr(manage, "_read_app_update_prefs", lambda: dict(saved))
    monkeypatch.setattr(
        manage, "_write_app_update_prefs", lambda **kw: saved.update(kw)
    )
    monkeypatch.setattr(almanachd.POLICY, "_offline", lambda: False)
    monkeypatch.delenv(almanachd.ENV, raising=False)
    return saved


@pytest.fixture
def lib(tmp_path, monkeypatch, prefs):
    """A real library folder the server scans; the release names HD and Maximum."""
    from zimi import server as srv

    zdir = tmp_path / "zims"
    zdir.mkdir()
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(tmp_path / "data", exist_ok=True)
    monkeypatch.setenv("ZIMI_BUILTIN_ZIMS", "0")
    box = {"rel": _rel(MAX), "queued": []}
    monkeypatch.setattr(almanachd, "release", lambda read=False: box["rel"])

    def enqueue(url, mirrors, filename, size_bytes=None, extra=None):
        box["queued"].append(
            {"url": url, "filename": filename, "size_bytes": size_bytes, "extra": extra}
        )
        return str(len(box["queued"])), None

    monkeypatch.setattr(library, "_enqueue_zim_download", enqueue)
    monkeypatch.setattr(library, "_active_downloads", {})
    monkeypatch.setattr(library, "_download_queue", [])
    almanachd._just_queued.clear()
    box["dir"] = str(zdir)

    def scan():
        with srv._zim_lock:
            srv.load_cache(force=True)

    box["scan"] = scan
    scan()
    yield box
    with srv._zim_lock:
        srv._zim_files_cache = None
