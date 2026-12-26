"""A full-text pass has one deadline, not one per source waited for in turn.

The full-text slots run two sources at a time, so a limit per source, joined
one after another, added up to no limit on a large library: the pass took the
sum of every source's time over two. One deadline for the pass, the sources
still running then left out and named, the sources still queued never started.

The sources here are fakes that block on an Event, so nothing sleeps for real
except the short deadline itself.
"""

import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fake_fts_library  # noqa: E402
import zimi.server as server  # noqa: E402
from zimi import search as _search  # noqa: E402

DEADLINE_S = 0.5


@pytest.fixture
def library(monkeypatch):
    """Four sources: two answer at once, two never answer until released.

    Returns (release, started): set ``release`` to let the slow ones finish;
    ``started`` lists the sources libzim was asked."""
    release = threading.Event()
    started = []

    def search_zim(archive, q, limit=10, snippets=True):
        started.append(archive.name)
        if archive.name.startswith("slow"):
            release.wait(10)
        return [{"path": "A/" + archive.name, "title": "Water " + archive.name}]

    # The fast ones are the smallest, so they are joined first.
    fake_fts_library.install(
        monkeypatch,
        [(n, "en", i + 1) for i, n in enumerate(["fast_a", "fast_b", "slow_c", "slow_d"])],
        search_zim,
    )
    monkeypatch.setattr(_search, "_FTS_SLOT_POLL_S", 0.01)
    monkeypatch.setattr(_search, "FTS_PASS_DEADLINE_S", DEADLINE_S)
    yield release, started
    release.set()


def test_the_pass_ends_at_its_deadline_with_what_answered(library):
    release, _ = library
    t0 = time.monotonic()
    res = _search.search_all("water", limit=5, fast=False)
    took = time.monotonic() - t0
    # Two slow sources at a per-source limit would have waited two limits in turn.
    assert took < DEADLINE_S + 1.0, took
    zims = {r["zim"] for r in res["results"]}
    assert zims == {"fast_a", "fast_b"}
    assert res["unfinished"] == ["slow_c", "slow_d"]
    assert "cancelled" not in res


def test_a_source_still_queued_at_the_deadline_never_starts(library, monkeypatch):
    """With both slots held by slow sources, a fast one queued behind them is
    left out and never reaches libzim, even once the slow ones let go."""
    release, started = library
    monkeypatch.setattr(
        server,
        "_zim_list_cache",
        [{"name": n, "entries": e, "language": "en"} for n, e in
         (("slow_c", 1), ("fast_a", 2), ("fast_b", 3), ("slow_d", 4))],
    )
    # The slow two, the smallest and the largest, are what the two workers take first.
    real = _search.fts_search_zim
    gate = threading.Barrier(2, timeout=5)

    def ordered(archive, q, limit, cancelled, until):
        if archive.name.startswith("slow"):
            gate.wait()
        else:
            time.sleep(0.05)
        return real(archive, q, limit, cancelled, until)

    monkeypatch.setattr(_search, "fts_search_zim", ordered)
    res = _search.search_all("water", limit=5, fast=False)
    release.set()
    time.sleep(0.2)
    assert sorted(res["unfinished"]) == ["fast_a", "fast_b", "slow_c", "slow_d"]
    assert res["results"] == []
    assert sorted(started) == ["slow_c", "slow_d"]


def test_a_pass_cut_off_is_handed_back_but_not_kept(library):
    key = ("deadline-test", "water")
    res, hit = _search.search_cached(key, lambda: _search.search_all("water", limit=5, fast=False))
    assert not hit and res["unfinished"]
    assert _search._search_cache_get(key) is None, "asked again, the slow sources may answer"


def test_a_pass_that_finishes_names_nothing_unfinished(library):
    release, _ = library
    release.set()
    res = _search.search_all("water", limit=5, fast=False)
    assert "unfinished" not in res
    assert {r["zim"] for r in res["results"]} == {"fast_a", "fast_b", "slow_c", "slow_d"}


def test_a_big_library_is_worked_through_a_few_sources_at_a_time(monkeypatch):
    """Sources past the deadline are neither opened nor searched: with a thread for each, every archive of a large
    library was opened at once, and libzim, which holds the GIL, kept the clock's own thread from running."""
    opened, searched = [], []

    def search_zim(archive, q, limit=10, snippets=True):
        searched.append(time.monotonic())
        time.sleep(0.05)
        return [{"path": "A/x", "title": "Water"}]

    names = ["s%02d" % i for i in range(80)]
    fake_fts_library.install(monkeypatch, [(n, "en", i + 1) for i, n in enumerate(names)], search_zim)
    get = _search._get_fts_archive
    monkeypatch.setattr(_search, "_get_fts_archive", lambda n: opened.append(n) or get(n))
    monkeypatch.setattr(_search, "_FTS_SLOT_POLL_S", 0.01)
    monkeypatch.setattr(_search, "FTS_PASS_DEADLINE_S", DEADLINE_S)
    t0 = time.monotonic()
    res = _search.search_all("water", limit=5, fast=False)
    assert time.monotonic() - t0 < DEADLINE_S + 0.5
    assert max(searched) < t0 + DEADLINE_S + 0.1, "none starts after the deadline"
    assert len(opened) <= len(searched) + _search.FTS_MAX_CONCURRENT, "nothing is opened ahead of its turn"
    assert names[0] in opened and names[-1] in opened, "from both ends: the largest is never the one always cut off"
    assert names[40] not in opened
    assert len(res["unfinished"]) >= 80 - len(opened)


def test_a_search_whose_turn_comes_after_the_deadline_does_not_start(library):
    _release, started = library
    archive = fake_fts_library.FakeArchive("fast_a")
    assert _search.fts_search_zim(archive, "water", 5, threading.Event(), time.monotonic() - 1) is None
    assert started == []


def test_sources_in_the_readers_language_are_not_the_ones_cut_off(monkeypatch):
    """Sixty sources, a third in the reader's language: at the deadline those have been asked, whatever their size.

    The other sources never answer, so each worker stops at the first one it takes: any taken too early leaves
    some of the reader's own unasked, on a machine of any speed."""
    release = threading.Event()

    def search_zim(archive, q, limit=10, snippets=True):
        if archive.name.startswith("fr"):
            release.wait(10)
        return []

    sources = [("%s%02d" % ("de" if i % 3 == 0 else "fr", i), "de" if i % 3 == 0 else "fr", i + 1) for i in range(60)]
    fake_fts_library.install(monkeypatch, sources, search_zim)
    monkeypatch.setattr(_search, "_FTS_SLOT_POLL_S", 0.01)
    monkeypatch.setattr(_search, "FTS_PASS_DEADLINE_S", DEADLINE_S)
    try:
        res = _search.search_all("berlin", limit=5, fast=False, ui_lang="de")
    finally:
        release.set()
    assert res["unfinished"], "too many to finish, as meant"
    assert not [n for n in res["unfinished"] if n.startswith("de")], res["unfinished"]


def test_a_source_with_an_alternative_not_asked_is_unfinished():
    """"cats OR dogs", its time up between the two: half an answer is not given (and kept) as the whole one."""
    from zimi import query

    parsed = query.parse_query("cats OR dogs")
    said = iter([[{"path": "A/Cat", "title": "Cat"}], None])
    assert _search._operator_hits(parsed, query.alternatives(parsed), lambda *_a: next(said), "a", 5) is None
