"""Shared by the modules that build on new zim: what they take from it lives here, so no test module imports another."""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from conftest_zim import build_fixture_zim  # noqa: E402
import zimi.server as server  # noqa: E402


def _setup(tmp_path, monkeypatch):
    zdir = tmp_path / "zims"
    zdir.mkdir()
    build_fixture_zim(str(zdir / "survival_en_2026-06.zim"))
    monkeypatch.setattr(server, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(server, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    return zdir


def _own_rebuild(tmp_path, monkeypatch, version_then, src_then, version_now, src_now):
    """Zimi's games ZIM served by Zimi `version_then` built from `src_then`, then rebuilt (a new dated file)
    and served by `version_now` from `src_now`. Returns the games entry after the second scan."""
    from zimi import ownzims

    zdir = _setup(tmp_path, monkeypatch)
    old = zdir / "zimi_games_2026-10.zim"
    build_fixture_zim(str(old))
    (zdir / "zimi_games_2026-10.zim.source").write_text(src_then, encoding="ascii")
    monkeypatch.setattr(ownzims, "is_own_path", lambda p: os.path.basename(p).startswith("zimi_games_"))
    monkeypatch.setattr(server, "ZIMI_VERSION", version_then)
    server.load_cache(force=True)
    # A deploy writes a new file while nothing holds the old one; here the first scan pooled the old file's handle
    # (_archive_pool), and Windows refuses to rename a file that is still open, so it goes first.
    with server._archive_lock:
        server._archive_pool.clear()
    import gc

    gc.collect()
    os.rename(str(old), str(zdir / "zimi_games_2026-11a.zim"))
    os.rename(str(zdir / "zimi_games_2026-10.zim.source"), str(zdir / "zimi_games_2026-11a.zim.source"))
    (zdir / "zimi_games_2026-11a.zim.source").write_text(src_now, encoding="ascii")
    monkeypatch.setattr(server, "ZIMI_VERSION", version_now)
    server.load_cache(force=False)
    return next(z for z in server._zim_list_cache if z["name"] == "zimi_games")
