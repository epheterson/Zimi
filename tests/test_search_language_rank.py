"""Search favours the reader's language when the words show none.

"berlin" is a word in English and German alike: no script and no stop word
says which, so the query's language is not known. The source in the reader's
own language ranks first (two sources both titled "Wikipedia", one English,
one German, both with a "Berlin"). A language the words do show still wins,
and nothing in another language is left out.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fake_fts_library  # noqa: E402
from zimi import search as _search  # noqa: E402

# The English one is the larger, so with no language to go by it leads.
_PAGES = {
    "wikipedia_en_all": [("A/Berlin", "Berlin"), ("A/Berlin_Wall", "Berlin Wall")],
    "wikipedia_de_all": [("A/Berlin", "Berlin"), ("A/Berliner_Dom", "Berliner Dom")],
}


@pytest.fixture
def two_wikipedias(monkeypatch):
    def search_zim(archive, q, limit=10, snippets=True):
        return [{"path": p, "title": t} for p, t in _PAGES[archive.name]]

    fake_fts_library.install(
        monkeypatch,
        [("wikipedia_en_all", "en", 6_000_000), ("wikipedia_de_all", "de", 2_000)],
        search_zim,
    )


def _first(res, title):
    return next(r["zim"] for r in res["results"] if r["title"] == title)


def test_with_no_language_to_go_by_the_larger_source_leads(two_wikipedias):
    res = _search.search_all("berlin", limit=5)
    assert "detected_language" not in res
    assert _first(res, "Berlin") == "wikipedia_en_all"


@pytest.mark.parametrize("ui", ["de", "de-AT"])
def test_a_german_reader_gets_the_german_berlin(two_wikipedias, ui):
    res = _search.search_all("berlin", limit=5, ui_lang=ui)
    assert _first(res, "Berlin") == "wikipedia_de_all"
    assert res["results"][0]["zim"] == "wikipedia_de_all"


def test_an_english_reader_gets_the_english_berlin(two_wikipedias):
    res = _search.search_all("berlin", limit=5, ui_lang="en")
    assert _first(res, "Berlin") == "wikipedia_en_all"


def test_the_words_own_language_wins_over_the_readers(two_wikipedias):
    """"der berlin" is German by its stop word: an English reader asking it
    gets the German source first."""
    res = _search.search_all("der berlin", limit=5, ui_lang="en")
    assert res.get("detected_language") == "de"
    assert _first(res, "Berlin") == "wikipedia_de_all"


def test_the_other_language_is_ranked_lower_not_left_out(two_wikipedias):
    res = _search.search_all("berlin", limit=5, ui_lang="de")
    titles = {(r["zim"], r["title"]) for r in res["results"]}
    assert ("wikipedia_en_all", "Berlin Wall") in titles
    assert ("wikipedia_de_all", "Berliner Dom") in titles
    assert res["by_language"].get("en") and res["by_language"].get("de")


def test_the_readers_language_is_part_of_the_cached_answers_key():
    a = _search._search_cache_key("berlin", "", 5, False, "de")
    assert a != _search._search_cache_key("berlin", "", 5, False, "en")
    assert a == _search._search_cache_key("berlin", "", 5, False, "de-AT")
