"""Shared by the modules that build on books: what they take from it lives here, so no test module imports another."""

import json
import os
import sys
sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zimi.server as srv  # noqa: E402
from zimi import books  # noqa: E402
G2Z = "gutenberg2zim-3.0.1"


def _js(var, rows):
    return ("var %s = %s;" % (var, json.dumps(rows))).encode()


def _book_page(title, creators, subjects, created, lang="la"):
    """A book page as gutenberg2zim writes one: no doctype, Gutenberg's
    record in the head, the book in the body."""
    meta = "".join('<meta content="%s" name="dc.creator"/>\n' % c for c in creators)
    meta += "".join('<meta content="%s" name="dc.subject"/>\n' % s for s in subjects)
    return (
        '<html lang="%s"><head><meta content="text/html; charset=utf-8" http-equiv="Content-Type"/>\n'
        '<link href="http://purl.org/dc/terms/" rel="schema.dcterms"/>\n'
        '<meta content="%s" name="dc.title"/>\n%s'
        '<meta content="%s" name="dcterms.created"/>\n'
        '<link href="http://www.gutenberg.org/ebooks/1" rel="dcterms.isFormatOf"/>\n'
        "<title>%s</title></head><body><h2>LIBER I</h2><p>Arma virumque cano.</p>"
        "<h2>LIBER II</h2><p>Conticuere omnes.</p></body></html>"
        % (lang, title, meta, created, title)
    ).encode()


LONG = (
    "Mr. Ray's travels, Vol. 2 : $b A collection of curious travels "
    + "and voyages " * 30
)
LATIN = {
    "full_by_popularity.js": _js(
        "json_data",
        [
            ["Aeneidos", "Virgil", "110", 227, "PA"],
            ["Catulli Carmina", "Gaius Valerius Catullus", "110", 23294, "PA"],
            ["Biblia Sacra Vulgata - Psalmi XXII", "Anonymous", "010", 19635, "BS"],
            [LONG, "John Ray", "110", 76193, "G"],
            ["Georgicon", "Virgil", "110", 232, "PA"],
            ["Tales / Fables", "Carl Ewald", "110", 5139, "PT"],
        ],
    ),
    "languages.js": _js(
        "languages_json_data", [["Latina", "la", 5], ["עברית", "he", 1]]
    ),
    "lang_la_by_title.js": _js(
        "json_data",
        [
            ["Aeneidos", "Virgil", "110", 227, "PA"],
            ["Catulli Carmina", "", "110", 23294, "PA"],
            ["Biblia", "", "010", 19635, "BS"],
            [LONG, "", "110", 76193, "G"],
            ["Georgicon", "", "110", 232, "PA"],
        ],
    ),
    "lang_he_by_title.js": _js(
        "json_data", [["Tales / Fables", "Carl Ewald", "110", 5139, "PT"]]
    ),
    "Aeneidos.227": _book_page(
        "Aeneidos",
        ["Virgil, 71 BCE-20 BCE"],
        ["Epic poetry, Latin", "Legends -- Rome -- Poetry"],
        "1995-03-01",
    ),
    "Catulli Carmina.23294": _book_page(
        "Catulli Carmina",
        ["Catullus, Gaius Valerius, 84? BCE-54 BCE", "Ellis, Robinson, 1834-1913"],
        ["Poetry"],
        "2007-11-02",
    ),
    "Georgicon.232": _book_page(
        "Georgicon", ["Virgil, 71 BCE-20 BCE"], [], "1995-03-01"
    ),
    books.book_path(LONG, 76193): _book_page(
        "Mr. Ray", ["Ray, John, 1627-1705"], [], "2025-05-30"
    ),
    "Tales - Fables.5139": _book_page(
        "Tales", ["Ewald, Carl, 1856-1908"], [], "2004-02-01", lang="he"
    ),
    "Biblia Sacra Vulgata - Psalmi XXII_cover.19635": b"<html><body>cover</body></html>",
    "covers/227_cover_image.jpg": b"\xff\xd8\xff",
}
# An LCC subset built later that carries one of the same books.
SUBSET = {
    "full_by_popularity.js": _js(
        "json_data",
        [
            ["Aeneidos", "Virgil", "110", 227, "PA"],
            ["Cicero's Orations", "Cicero", "110", 226, "PA"],
        ],
    ),
    "languages.js": _js("languages_json_data", [["English", "en", 2]]),
    "covers/227_cover_image.jpg": b"\xff\xd8\xff",
    "Aeneidos.227": _book_page(
        "Aeneidos", ["Virgil, 71 BCE-20 BCE"], [], "1995-03-01", lang="en"
    ),
    "Cicero's Orations.226": _book_page(
        "Cicero",
        ["Cicero, Marcus Tullius, 106 BCE-43 BCE"],
        [],
        "1995-02-01",
        lang="en",
    ),
}
LIBRARY = [
    (
        "gutenberg_la_all_2026-01.zim",
        {
            "Scraper": G2Z,
            "Name": "gutenberg_la_all",
            "Language": "lat",
            "Title": "Bibliotheca",
            "Date": "2026-01-04",
        },
        LATIN,
    ),
    (
        "gutenberg_en_lcc-pa_2026-03.zim",
        {
            "Scraper": G2Z,
            "Name": "gutenberg_en_lcc-pa",
            "Language": "eng",
            "Title": "Project Gutenberg Library",
            "Date": "2026-03-06",
        },
        SUBSET,
    ),
    (
        "wikipedia_en_all_2026-08.zim",
        {"Scraper": "mwoffliner 1.14.0", "Name": "wikipedia_en_all"},
        {},
    ),
]


def _library(tmp_path, monkeypatch, zims=LIBRARY, details=True):
    from conftest_zim import build_fixture_zim

    zdir = tmp_path / "zims"
    zdir.mkdir()
    for filename, metadata, files in zims:
        build_fixture_zim(str(zdir / filename), metadata, files=files)
    monkeypatch.setattr(srv, "ZIM_DIR", str(zdir))
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"), exist_ok=True)
    if not details:
        monkeypatch.setattr(books, "request_details", lambda name: None)
    books._reset_for_tests()
    srv.load_cache(force=True)
    if details:
        # The startup worker may have claimed a ZIM already: wait for it.
        books.build_all_details()
        books._builder.wait()
