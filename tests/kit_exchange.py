"""Shared by the modules that build on exchange: what they take from it lives here, so no test module imports another."""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zimi.server as srv  # noqa: E402
from sotoki_fixture import LISTING, QUESTION, TAGS  # noqa: E402
from zimi import exchange  # noqa: E402
FILES = {
    "questions": LISTING.encode(),
    "questions_page=2": LISTING.replace("567", "999").encode(),
    "questions/tagged/onions": LISTING.encode(),
    "tags": TAGS.encode(),
    "questions/567/how-can-i-chop-onions-without-crying": QUESTION.encode(),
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
    exchange._reset_for_tests()
    srv.load_cache(force=True)
