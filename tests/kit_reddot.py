"""Shared by the modules that build on reddot: what they take from it lives here, so no test module imports another."""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zimi.server as srv  # noqa: E402
from arcticzim_fixture import LISTING, POST, SUBS  # noqa: E402
from zimi import reddot  # noqa: E402
FILES = {
    "subreddits/": SUBS.encode(),
    "r/kiwix/top_page_1/": LISTING.encode(),
    "r/kiwix/top_page_2": LISTING.replace("abc12", "zzz99").encode(),
    "r/kiwix/new_page_1/": LISTING.replace("42", "1").encode(),
    "r/kiwix/abc12/": POST.encode(),
}


def _library(tmp_path, monkeypatch, zims):
    from conftest_zim import build_fixture_zim

    zdir = tmp_path / "zims"
    zdir.mkdir()
    for filename, metadata, files in zims:
        build_fixture_zim(str(zdir / filename), metadata, files=files)
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    reddot._reset_for_tests()
    srv.load_cache(force=True)
