"""Full-text searches in libzim are limited process-wide, and a search that gave up leaves nothing queued.

libzim holds the GIL for seconds on a slow disk; a burst of searches, one thread per ZIM each, kept the server's own
threads (/health, accept, logging) from running.
"""

import os
import sys
import threading
import time
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zimi import search as _search  # noqa: E402


def test_no_more_than_the_limit_run_in_libzim_at_once():
    running, peak, lock = [0], [0], threading.Lock()

    def slow(archive, q, limit=10, snippets=True):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.05)
        with lock:
            running[0] -= 1
        return []

    gave_up = threading.Event()
    with mock.patch.object(_search, "search_zim", slow):
        threads = [
            threading.Thread(target=_search.fts_search_zim, args=(None, "q", 5, gave_up)) for _ in range(12)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
    assert peak[0] == _search.FTS_MAX_CONCURRENT


def test_a_search_that_gave_up_does_not_start_its_queued_zims():
    started = []
    release = threading.Event()

    def blocked(archive, q, limit=10, snippets=True):
        started.append(q)
        release.wait(5)
        return []

    gave_up = threading.Event()
    out = []
    with mock.patch.object(_search, "search_zim", blocked), mock.patch.object(_search, "_FTS_SLOT_POLL_S", 0.01):
        threads = [
            threading.Thread(target=lambda i=i: out.append(_search.fts_search_zim(None, "q%d" % i, 5, gave_up)))
            for i in range(6)
        ]
        for t in threads:
            t.start()
        time.sleep(0.2)
        gave_up.set()
        release.set()
        for t in threads:
            t.join(timeout=5)
    assert len(started) == _search.FTS_MAX_CONCURRENT
    assert out.count(None) == 6 - _search.FTS_MAX_CONCURRENT
