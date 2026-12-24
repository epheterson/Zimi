"""What the phone keeps of Zimi's own ZIMs (GET /own-offline, ownzims.offline_manifest): each file with its content key,
in the order that matters, and one version for the whole.

- The version is the content: the same file written again (a deploy that copies the same ZIM, a new mtime) keeps it,
  so a phone fetches nothing; it was the file's size and mtime, and every deploy cost ~22 MB on every phone.
- Each file's key is the first hex digits of the sha256 of its bytes, the key the worker works out on the phone for a
  copy it holds without one (sw.js contentKey).
- The order: the shelf and what it names first, then what every game shares and each page after the scripts (a game
  whose page is kept has its scripts), then the other strings and the puzzles, the pictures last.
- A phone that says which version it holds gets the version alone.

Run: pytest tests/test_own_offline_manifest.py -v
"""

import hashlib
import json
import os
import shutil
import sys
import threading
import time
import urllib.request

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zimi.server as srv  # noqa: E402
from zimi import ownzims  # noqa: E402

GAMES = ownzims.OWN[0]
pytestmark = pytest.mark.skipif(not ownzims.zim_path(GAMES), reason="the own ZIMs are not built")


@pytest.fixture
def games_at(tmp_path, monkeypatch):
    """The games' ZIM served from a copy we can touch, as the library would list it."""
    dest = tmp_path / os.path.basename(ownzims.zim_path(GAMES))
    shutil.copyfile(ownzims.zim_path(GAMES), dest)
    monkeypatch.setattr(srv, "get_zim_files", lambda: {GAMES.name: str(dest)})
    monkeypatch.setattr(srv, "get_archive", lambda name: None)
    ownzims._offline_cache.clear()
    yield dest
    ownzims._offline_cache.clear()


def test_the_version_is_the_content_not_the_file_time(games_at):
    first = ownzims.offline_manifest(GAMES.name)
    assert first["version"] and len(first["version"]) == ownzims.OFFLINE_HASH_HEX
    later = time.time() + 3600
    os.utime(games_at, (later, later))   # the same bytes written again by a deploy
    ownzims._offline_cache.clear()
    again = ownzims.offline_manifest(GAMES.name)
    assert again["version"] == first["version"], "a deploy that rewrote the same file would make every phone fetch it all again"
    assert again["hashes"] == first["hashes"]


def test_each_key_is_the_sha256_of_the_bytes(games_at):
    from libzim.reader import Archive

    m = ownzims.offline_manifest(GAMES.name)
    assert len(m["paths"]) == len(m["hashes"]) == len(set(m["paths"])) > 500
    archive = Archive(str(games_at))
    for p, k in list(zip(m["paths"], m["hashes"]))[::97]:
        rel = p.split("/", 3)[3]
        body = bytes(archive.get_entry_by_path(rel).get_item().content)
        assert k == hashlib.sha256(body).hexdigest()[: ownzims.OFFLINE_HASH_HEX], p


def test_the_order_puts_what_a_game_needs_before_its_page(games_at):
    paths = [p.split("/", 3)[3] for p in ownzims.offline_paths(GAMES.name)]
    at = {p: i for i, p in enumerate(paths)}
    assert at["index.html"] < at["golf.html"], "the shelf first"
    assert at["shelf.js"] < at["index.html"], "the shelf's own script before the shelf"
    for page in ("golf.html", "droppin.html", "chess.html"):
        assert at["shell.js"] < at[page] and at["text/en.json"] < at[page], page
    assert at["droppin.js"] < at["droppin.html"] and at["world-land.js"] < at["droppin.html"]
    engines = [i for p, i in at.items() if p.startswith("engines/")]
    pages = [i for p, i in at.items() if "/" not in p and p.endswith(".html") and p != "index.html"]
    assert engines and max(engines) < min(pages), "the board engines come before the games that run them"
    puzzles = [i for p, i in at.items() if p.startswith("puzzles/")]
    thumbs = [i for p, i in at.items() if p.startswith("thumbs/")]
    assert min(puzzles) > max(pages) and min(thumbs) > max(puzzles), "puzzles after the games, pictures last"


def test_the_server_answers_same_to_a_phone_that_holds_this_version(games_at):
    from http.server import ThreadingHTTPServer

    from zimi.http import ZimHandler

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ZimHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d/own-offline?zim=%s" % (httpd.server_address[1], GAMES.name)
    try:
        whole = json.load(urllib.request.urlopen(base))
        assert whole["paths"] and len(whole["hashes"]) == len(whole["paths"])
        same = json.load(urllib.request.urlopen(base + "&have=" + whole["version"]))
        assert same == {"version": whole["version"], "same": True}
        other = json.load(urllib.request.urlopen(base + "&have=0123456789abcdef"))
        assert other["paths"] == whole["paths"]
    finally:
        httpd.shutdown()


def test_nothing_for_a_name_that_is_not_an_own_zim(games_at):
    assert ownzims.offline_manifest("wikipedia_en_all") == {"version": "", "paths": [], "hashes": [], "gone": False}
    assert ownzims.offline_version("../etc") == ""


def test_gone_only_when_the_server_has_it_for_no_one(games_at, monkeypatch):
    """A phone drops what it kept only on "gone": a request that may not see the ZIM (signed out, another account) is not
    the ZIM removed, and a phone that asked then kept its games."""
    monkeypatch.setattr(srv, "all_zim_files", lambda: {GAMES.name: str(games_at)})
    monkeypatch.setattr(srv, "get_zim_files", lambda: {})   # this request's library: without it
    hidden = ownzims.offline_manifest(GAMES.name)
    assert hidden["paths"] == [] and hidden["gone"] is False
    monkeypatch.setattr(srv, "all_zim_files", lambda: {})   # the server's: without it too
    assert ownzims.offline_manifest(GAMES.name)["gone"] is True
