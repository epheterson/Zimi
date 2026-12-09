"""Shared by the modules that build on almanac links: what they take from it lives here, so no test module imports another."""

import os
import sqlite3
import sys
import tempfile
import threading
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zimi import interlang as _interlang  # noqa: E402
from zimi import server as _srv  # noqa: E402


def _make_qid_index(dir_path, zim_name, path_to_qid):
    """Write a minimal Q-ID index matching interlang._build_qid_index's schema."""
    os.makedirs(dir_path, exist_ok=True)
    db_path = os.path.join(dir_path, f"{zim_name}.qid.db")
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE qids (path TEXT PRIMARY KEY, qid INTEGER)")
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    conn.executemany("INSERT INTO qids VALUES (?,?)", list(path_to_qid.items()))
    conn.execute("CREATE INDEX idx_qid ON qids(qid)")
    conn.commit()
    conn.close()
    return db_path


class _QidFixtureMixin:
    def _setup_qids(self):
        self.tmp = tempfile.mkdtemp(prefix="zimi-alm-")
        self._patch_dir = mock.patch.object(
            _interlang, "_qid_index_dir", lambda: self.tmp
        )
        self._patch_dir.start()
        # Isolate the pooled connections + on-demand cache for the temp dir.
        self._saved_pool = dict(_interlang._qid_db_pool)
        _interlang._qid_db_pool.clear()
        self._saved_cache_conn = _interlang._qid_cache_conn
        _interlang._qid_cache_conn = None
        self._saved_zim_list = _srv._zim_list_cache
        # An article opened in a reader frame starts a daemon worker that
        # writes to the on-demand cache; record each so teardown can wait for
        # them before the saved connection is put back.
        self._passive_workers = []
        real_extract = _srv._qid_passive_extract

        def tracked_extract(*args, **kwargs):
            self._passive_workers.append(threading.current_thread())
            return real_extract(*args, **kwargs)

        self._patch_passive = mock.patch.object(_srv, "_qid_passive_extract", tracked_extract)
        self._patch_passive.start()
        # Isolate the server-side resolved-batch memo so a prior test's answer
        # can't satisfy this one (the key encodes library generation, not the
        # zim-list contents these tests swap in place).
        self._saved_alm_cache = dict(_interlang._almanac_resolve_cache)
        _interlang._almanac_resolve_cache.clear()

    def _teardown_qids(self):
        self._patch_passive.stop()
        for worker in self._passive_workers:
            worker.join(timeout=10)
        _interlang._almanac_resolve_cache.clear()
        _interlang._almanac_resolve_cache.update(self._saved_alm_cache)
        # Through the server's own close, which waits for a query in flight (a background build may be reading one).
        with _interlang._qid_db_pool_lock:
            names = list(_interlang._qid_db_pool)
        for name in names:
            _interlang._close_qid_db(name)
        _interlang._qid_db_pool.update(self._saved_pool)
        with _interlang._qid_cache_op_lock:  # a background build may be mid-query on it
            if _interlang._qid_cache_conn is not None:
                try:
                    _interlang._qid_cache_conn.close()
                except Exception:
                    pass
            _interlang._qid_cache_conn = self._saved_cache_conn
        _srv._zim_list_cache = self._saved_zim_list
        self._patch_dir.stop()
