"""Shared by the modules that build on books sources: what they take from it lives here, so no test module imports another."""

import json
import os
import sys
import pytest
sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import books_sources_fixture as fx  # noqa: E402
import zimi.server as srv  # noqa: E402
NAUTILUS = "nautiluszim 1.1.1"
MWOFFLINER = "mwoffliner 1.17.5"


def _water_entries():
    entries = {
        "home": ("text/html", "<html><body>Water</body></html>", "Home"),
        "database.js": ("text/javascript", fx.WATER_DATABASE, "database.js"),
    }
    for i in range(1, 8):
        entries[f"files/Water ({i}).pdf"] = ("application/pdf", fx.PDF, "")
    return entries


def _library(tmp_path, monkeypatch, zims):
    """``zims``: [(filename, metadata, entries, main_path)], loaded as the
    library."""
    zdir = tmp_path / "zims"
    zdir.mkdir(exist_ok=True)
    for filename, metadata, entries, main in zims:
        fx.build_zim(str(zdir / filename), metadata, entries, main)
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    srv.load_cache(force=True)
    return zdir


def _fetch(url):
    import urllib.error
    import urllib.request

    req = urllib.request.Request(url, headers={"Sec-Fetch-Dest": "iframe"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read(), e.headers


def _mime(path):
    if path.endswith(".js"):
        return "text/javascript"
    if path.endswith(".jpg"):
        return "image/jpeg"
    return "text/html"


def _gutenberg():
    from tests import kit_books

    entries = {p: (_mime(p), data, "") for p, data in kit_books.LATIN.items()}
    entries["Home.html"] = ("text/html", "<html><body>Home</body></html>", "Home")
    return (
        "gutenberg_la_all_2026-01.zim",
        {
            "Scraper": "gutenberg2zim-3.0.1",
            "Name": "gutenberg_la_all",
            "Language": "lat",
        },
        entries,
        "Home.html",
    )


def _water():
    return (
        "zimgit-water_en_2024-08.zim",
        {
            "Scraper": NAUTILUS,
            "Name": "zimgit-water_en",
            "Title": "Water Treatment Library",
        },
        _water_entries(),
        "home",
    )


def _wikisource():
    entries = {
        p: ("text/html", html, title)
        for p, (html, title) in fx.WIKISOURCE_PAGES.items()
    }
    for p in fx.WIKISOURCE_SCANS:
        entries[p] = ("text/html", "<html><body>scan</body></html>", p)
    return (
        "wikisource_eo_all_nopic_2026-07.zim",
        {"Scraper": MWOFFLINER, "Name": "wikisource_eo_all", "Language": "epo"},
        entries,
        "Vikifontaro:Ĉefpaĝo",
    )


def _libretexts(extra_pages=()):
    shared = json.loads(fx.LIBRETEXTS_SHARED)
    shared["pages"] += list(extra_pages)
    raw = json.dumps(shared) if extra_pages else fx.LIBRETEXTS_SHARED
    entries = {
        "index.html": (
            "text/html",
            "<html><body><div id=app></div></body></html>",
            "Statistics",
        ),
        "content/shared.json": ("application/json", raw, ""),
    }
    for p in shared["pages"]:
        # Every page has its address, a redirect into the ZIM's own app.
        entries[f"index/page_{p['id']}"] = (
            "text/html",
            fx.LIBRETEXTS_REDIRECT.replace(
                "Bookshelves/Probability_Theory/Probability_Mathematical_Statistics_and_Stochastic_Processes_(Siegrist)",
                p["path"],
            ),
            p["title"],
        )
    return (
        "libretexts.org_en_stats_2026-01.zim",
        {
            "Scraper": "mindtouch2zim v0.1.1",
            "Name": "libretexts.org_en_stats",
            "Title": "Statistics LibreTexts",
        },
        entries,
        "index.html",
    )


def _htdp():
    return (
        "htdp.org_en_all_2026-08.zim",
        {
            "Scraper": "warc2zim 2.3.1,Browsertrix-Crawler 1.14.1 (with warcio.js 2.4.11),zimit 3.1.3",
            "Name": "htdp.org_en_all",
            "Title": "How to Design Programs",
            "Description": "Introductory book focused on the program design process",
            "Creator": "-",
        },
        {
            "htdp.org/2020-8-1/Book/index.html": (
                "text/html",
                "<html><body><h1>How to Design Programs</h1></body></html>",
                "HtDP",
            )
        },
        "htdp.org/2020-8-1/Book/index.html",
    )


@pytest.fixture
def shelf_lib(tmp_path, monkeypatch):
    """A library of every family, read as the startup worker reads it."""
    from zimi import books, epub

    books._reset_for_tests()
    epub._reset_for_tests()

    def build(zims, details=True):
        _library(tmp_path, monkeypatch, zims)
        books._reset_for_tests()
        if details:
            books.build_all_details()
            books._builder.wait()
            books._sources.wait()
        return {z["file"][:-4]: z["name"] for z in srv.list_zims()}

    yield build
    books._reset_for_tests()
    srv.release_zim_handles(list(srv.get_zim_files()))


# What Python 3.10 to 3.13's own table lacks (Docker and CI run 3.11, the
# desktop app 3.12); 3.14 has them all.
PY311_LACKS = (".epub", ".ogg", ".m4a", ".mkv", ".flac", ".ogv", ".m4v", ".webp")


def python311_mime_db(monkeypatch):
    """zimwriter's table as a Python without ``PY311_LACKS`` builds it,
    whatever Python runs the test; put in place for the ZIMs it writes."""
    import mimetypes

    from zimi import zimwriter

    stripped = {
        k: v for k, v in mimetypes._types_map_default.items() if k not in PY311_LACKS
    }
    monkeypatch.setattr(mimetypes, "_types_map_default", stripped)
    assert mimetypes.MimeTypes().guess_type("a.epub")[0] is None
    db = zimwriter._mime_db()
    monkeypatch.setattr(zimwriter, "_MIME_DB", db)
    return db
