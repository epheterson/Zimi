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
         (("slow_c", 1), ("slow_d", 2), ("fast_a", 3), ("fast_b", 4))],
    )
    # The slow two take both slots before the fast two can.
    real = _search.fts_search_zim
    gate = threading.Barrier(2, timeout=5)

    def ordered(archive, q, limit, cancelled):
        if archive.name.startswith("slow"):
            gate.wait()
        else:
            time.sleep(0.05)
        return real(archive, q, limit, cancelled)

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
