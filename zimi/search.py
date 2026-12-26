"""Search, suggest, and content reading for ZIM files.

Handles search caching, SQLite title indexes, full-text search via Xapian,
suggestion search, and article content reading.
"""

import collections
import hashlib as _hashlib
import html as _html
import itertools
import json
import logging
import math
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import unicodedata

from libzim.search import Query, Searcher
from libzim.suggestion import SuggestionSearcher

from zimi.libzimcompat import entry_by_id, estimated_matches, result_paths
from zimi import datepages as _datepages
from zimi import query as _query
from zimi import wikilang as _wikilang
from zimi.previews import strip_html
from zimi.safety import join_inside, loggable

log = logging.getLogger("zimi")


# ---------------------------------------------------------------------------
# Imports from server.py (core state)
# ---------------------------------------------------------------------------
# These are imported at module scope. Because server.py is always imported
# first (via __init__.py proxy), these names are available by the time any
# search function is called.  We import the *module* for mutable globals
# that we need to read (like _zim_list_cache) so we always see current values.

import zimi.server as _srv


def entry_title(entry):
    """An entry's title as text: a ZIM that stored it HTML-escaped ("&quot;yield&quot;") shows the characters."""
    title = entry.title or ""
    return _html.unescape(title) if "&" in title else title


# Functions/objects we call frequently — bind once for readability.
_zim_lock = None  # bound lazily (see _ensure_server_refs)
_archive_lock = None
_archive_pool = None
_suggest_pool = None
_suggest_pool_lock = None
_suggest_zim_locks = None
_fts_pool = None
_fts_pool_lock = None
_fts_zim_locks = None
_refs_bound = False


def _ensure_server_refs():
    """Lazily bind references to server.py's mutable globals.

    We can't do this at import time because server.py may still be executing
    when search.py is first imported (re-exports at the bottom of server.py).
    """
    global _zim_lock, _archive_lock, _archive_pool, _refs_bound
    global _suggest_pool, _suggest_pool_lock, _suggest_zim_locks
    global _fts_pool, _fts_pool_lock, _fts_zim_locks
    if _refs_bound:
        return
    _zim_lock = _srv._zim_lock
    _archive_lock = _srv._archive_lock
    _archive_pool = _srv._archive_pool
    _suggest_pool = _srv._suggest_pool
    _suggest_pool_lock = _srv._suggest_pool_lock
    _suggest_zim_locks = _srv._suggest_zim_locks
    _fts_pool = _srv._fts_pool
    _fts_pool_lock = _srv._fts_pool_lock
    _fts_zim_locks = _srv._fts_zim_locks
    _refs_bound = True


# ---------------------------------------------------------------------------
# Search & Suggest Caches (was section 5)
# ---------------------------------------------------------------------------

# What a search found is kept by what it asks, not how it was typed (see
# _query_key), for whoever asks it next. Bounded by count, the least recently
# used out first. Kept an hour, two once asked again: the library changing
# clears it all (_search_cache_clear, and the library's generation is in
# every key besides), so the time only bounds how long a search nobody
# repeats takes up room.
_search_cache = collections.OrderedDict()  # {key: {"result", "created", "accesses"}}
_search_cache_lock = threading.Lock()
SEARCH_CACHE_MAX = 256
SEARCH_CACHE_TTL = 3600
SEARCH_CACHE_TTL_ACTIVE = 7200
# Bumped by every clear: a search that began before the library changed
# does not put its answer in the cache after it.
_search_cache_epoch = 0
# The same search asked again while it is still running waits for that one
# (two tabs, two people, a Back as it lands) rather than run twice. Past
# this wait it runs its own.
_search_inflight = {}
SEARCH_COALESCE_WAIT = 30.0
_QUOTE_CHARS = str.maketrans({"“": '"', "”": '"', "„": '"'})


def _query_key(q):
    """The query as the cache knows it: what the grammar reads the same is one
    entry. Case and spacing do not matter, nor which quotes a keyboard typed;
    OR keeps its capitals, since "cats or dogs" is three words and "cats OR
    dogs" is a choice."""
    return " ".join(
        w if w == "OR" else w.lower() for w in q.translate(_QUOTE_CHARS).split()
    )


def _ui_primary(ui_lang):
    """'pt-BR' -> 'pt': the reader's language as the library's metadata writes it ("" for none)."""
    return (ui_lang or "").split("-")[0].strip().lower()


def _speaks(zim_lang, lang):
    """Whether a ZIM's language ("en", or "en,fr" for a multilingual one) includes ``lang``."""
    return bool(lang) and lang in (zim_lang or "").split(",")


def _search_cache_key(q, zim_scope_str, limit, fast, ui_lang=""):
    """Build the search-result cache key for the CURRENT request.

    The key folds in the request's allowlist identity so a restricted user can
    never HIT results computed for an all-access (admin/anonymous) session, or
    for a user with a different allowlist — the core multi-user invariant. Keyed
    caching (not a bypass) is deliberate: restricted users still get cache hits,
    they just get them from their OWN partition. ``allow`` is None for
    admin/anonymous/all-access (allow_key None); a restricted allowlist becomes a
    sorted tuple, so two users with identical allowlists correctly share entries.
    The library's generation is in it too: a library loaded again never answers
    from the one before. So is the reader's language, which ranks a query whose
    own words name none (see search_all).
    """
    allow = _srv.current_allow()
    allow_key = None if allow is None else tuple(sorted(allow))
    return (
        _query_key(q),
        zim_scope_str,
        limit,
        fast,
        getattr(_srv, "_cache_generation", 0),
        _ui_primary(ui_lang),
        allow_key,
    )


def _search_cache_get(key):
    """Get cached search result if still valid. Re-accessed entries get extended TTL."""
    with _search_cache_lock:
        entry = _search_cache.get(key)
        if not entry:
            return None
        ttl = SEARCH_CACHE_TTL_ACTIVE if entry["accesses"] > 0 else SEARCH_CACHE_TTL
        if time.time() - entry["created"] < ttl:
            entry["accesses"] += 1
            _search_cache.move_to_end(key)
            return entry["result"]
        del _search_cache[key]
    return None


def _search_cache_put(key, result, epoch=None):
    """Store a search result, the least recently used going when full.
    ``epoch``: the cache's epoch when the search began; cleared since, the
    answer is the old library's and is not kept."""
    now = time.time()
    with _search_cache_lock:
        if epoch is not None and epoch != _search_cache_epoch:
            return
        _search_cache.pop(key, None)
        while len(_search_cache) >= SEARCH_CACHE_MAX:
            _search_cache.popitem(last=False)
        _search_cache[key] = {"result": result, "created": now, "accesses": 0}


def _search_cache_clear():
    """Clear every kept search result and snippet (e.g. after library changes)."""
    global _search_cache_epoch
    with _search_cache_lock:
        _search_cache.clear()
        _search_cache_epoch += 1
    with _snippet_cache_lock:
        _snippet_cache.clear()


def search_cached(key, compute):
    """(result, from_cache): the kept answer for ``key``, the one a search
    already running for it brings back, or ``compute()``'s, then kept."""
    hit = _search_cache_get(key)
    if hit is not None:
        return hit, True
    with _search_cache_lock:
        epoch = _search_cache_epoch
        slot = _search_inflight.get(key)
        owner = slot is None
        if owner:
            slot = _search_inflight[key] = {"done": threading.Event(), "result": None}
    if not owner:
        slot["done"].wait(SEARCH_COALESCE_WAIT)
        if slot["result"] is not None:
            return slot["result"], True
        return compute(), False
    try:
        result = compute()
        if result.get("cancelled"):
            return result, False  # the client left part way: neither kept nor handed to a search waiting on it
        slot["result"] = result
        if not result.get("unfinished"):  # a pass cut off at its deadline may finish next time: not kept
            _search_cache_put(key, result, epoch)
        return result, False
    finally:
        with _search_cache_lock:
            if _search_inflight.get(key) is slot:
                del _search_inflight[key]
        slot["done"].set()


# A result card's snippet and picture, by ZIM and path: the same pages come
# back search after search. Cleared with the search cache.
_snippet_cache = collections.OrderedDict()
_snippet_cache_lock = threading.Lock()
SNIPPET_CACHE_MAX = 4000
_SNIPPET_IMG_META = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r'<meta\s+property=["\']og:image["\']\s+content=["\']([^"\']+)["\']',
        r'<meta\s+content=["\']([^"\']+)["\']\s+property=["\']og:image["\']',
        r'<meta\s+name=["\']twitter:image["\']\s+content=["\']([^"\']+)["\']',
        r'<meta\s+content=["\']([^"\']+)["\']\s+name=["\']twitter:image["\']',
    )
]
_SNIPPET_IMG_SKIP = re.compile(
    r"icon|badge|logo|arrow|button|sprite|spacer|1x1|pixel|emoji|flag.*\.svg",
    re.IGNORECASE,
)


def _snippet_thumbnail(archive, zim, path, text):
    """The page's picture for its result card: og:image / twitter:image from
    <head>, else the best-sized <img> near the top that is not an icon."""
    for pat in _SNIPPET_IMG_META:
        m = pat.search(text[:8000])
        if m:
            src = m.group(1)
            if not src.startswith(("http", "//", "data:")) and not src.lower().endswith(
                ".svg"
            ):
                resolved = _srv._resolve_img_path(archive, path, src)
                if resolved:
                    return f"/w/{zim}/{resolved}"
    best_img, best_area = None, 0
    for m in re.finditer(r"<img\b([^>]*)>", text[:15000], re.IGNORECASE):
        attrs = m.group(1)
        src_m = re.search(r'src=["\']([^"\']+)["\']', attrs)
        if not src_m:
            continue
        src = src_m.group(1)
        if src.startswith(("data:", "http", "//")) or src.lower().endswith(".svg"):
            continue
        if _SNIPPET_IMG_SKIP.search(src) or _SNIPPET_IMG_SKIP.search(attrs):
            continue
        w_m = re.search(r'width=["\']?(\d+)', attrs)
        h_m = re.search(r'height=["\']?(\d+)', attrs)
        w = int(w_m.group(1)) if w_m else 0
        h = int(h_m.group(1)) if h_m else 0
        if (w > 0 and w < 60) or (h > 0 and h < 40):
            continue  # explicitly tiny
        area = (w or 200) * (h or 150)
        if area > best_area:
            resolved = _srv._resolve_img_path(archive, path, src)
            if resolved:
                best_img, best_area = f"/w/{zim}/{resolved}", area
                if area >= 200 * 150:
                    break  # good enough
    return best_img


def result_snippet(zim, path):
    """{"snippet", "thumbnail"?} for a result card, or None when the ZIM is not
    there (or not this user's). Read once, then kept."""
    from zimi import docindex
    from zimi.previews import article_position, lead_text

    _ensure_server_refs()
    key = (zim, path)
    with _zim_lock:
        archive = _srv.get_archive(zim)
        if archive is None:
            return None
        with _snippet_cache_lock:
            kept = _snippet_cache.get(key)
            if kept is not None:
                _snippet_cache.move_to_end(key)
                return kept
        out = {"snippet": ""}
        try:
            item = archive.get_entry_by_path(path).get_item()
            if (item.mimetype or "").lower() == docindex.PDF_MIME:
                # A PDF has no markup to read a summary from: its listing's
                # words, never the file's own bytes.
                out["snippet"] = docindex.listed_note(archive, path)
            elif item.size <= _srv.MAX_CONTENT_BYTES:
                text = lead_text(item)
                # The page's own summary, then its meta description, then body
                # prose, past boilerplate some ZIMs put on every page.
                out["snippet"] = _srv.extract_snippet(text, zim)
                thumb = _snippet_thumbnail(archive, zim, path, text)
                if thumb:
                    out["thumbnail"] = thumb
                at = article_position(text)
                if at:
                    out["position"] = {"lat": at[0], "lng": at[1]}
        except Exception:
            pass
    with _snippet_cache_lock:
        _snippet_cache[key] = out
        while len(_snippet_cache) > SNIPPET_CACHE_MAX:
            _snippet_cache.popitem(last=False)
    return out


# The cards a first screen of results draws, for their snippets to come with
# the results: each source's first few (the grouped view) and the first page
# (the ranked one). The client's RESULTS_PER_PAGE and SEARCH_GROUP_SIZE.
FIRST_SCREEN_RESULTS = 20
FIRST_SCREEN_PER_SOURCE = 3


def first_screen(results):
    """(zim, path) of the results a first screen shows, ranked or grouped by
    source (sources in the order of their best result), once each."""
    keys = [(r["zim"], r["path"]) for r in results]
    by_source = {}
    for k in keys:
        by_source.setdefault(k[0], []).append(k)
    grouped = []
    for group in by_source.values():
        if len(grouped) >= FIRST_SCREEN_RESULTS:
            break
        grouped += group[:FIRST_SCREEN_PER_SOURCE]
    return list(dict.fromkeys(keys[:FIRST_SCREEN_RESULTS] + grouped))


_suggest_cache = {}  # {(query_lower, zim_name): {"results": [...], "ts": float}}
_suggest_cache_lock = threading.Lock()
_SUGGEST_CACHE_TTL = 900  # 15 minutes
_SUGGEST_CACHE_MAX = 500


def _suggest_cache_get(query_lower, zim_name):
    key = (query_lower, zim_name)
    with _suggest_cache_lock:
        entry = _suggest_cache.get(key)
        if not entry:
            return None
        if time.time() - entry["ts"] < _SUGGEST_CACHE_TTL:
            return entry["results"]
        del _suggest_cache[key]
    return None


_suggest_cache_puts = 0  # count puts since last persist


def _suggest_cache_put(query_lower, zim_name, results):
    global _suggest_cache_puts
    with _suggest_cache_lock:
        if len(_suggest_cache) >= _SUGGEST_CACHE_MAX:
            oldest = min(_suggest_cache, key=lambda k: _suggest_cache[k]["ts"])
            del _suggest_cache[oldest]
        _suggest_cache[(query_lower, zim_name)] = {
            "results": results,
            "ts": time.time(),
        }
        _suggest_cache_puts += 1
        should_persist = _suggest_cache_puts % 50 == 0
    if should_persist:
        threading.Thread(target=_suggest_cache_persist, daemon=True).start()


def _suggest_cache_clear():
    global _factbook_countries_cache, _xkcd_date_cache_built
    _ensure_server_refs()
    with _suggest_cache_lock:
        _suggest_cache.clear()
    _suggest_cache_persist()
    with _suggest_pool_lock:
        _suggest_pool.clear()
        _suggest_zim_locks.clear()
    with _fts_pool_lock:
        _fts_pool.clear()
        _fts_zim_locks.clear()
    with _archive_lock:
        _archive_pool.clear()
    # Invalidate content-specific caches that depend on ZIM file contents
    _factbook_countries_cache = None
    _xkcd_date_cache_built = False
    # Clear OPDS catalog cache (forces re-fetch from Kiwix)
    # Import here to avoid circular import at module load time.
    # Guard with try/except: library.py may not exist yet during extraction.
    try:
        from zimi.library import _opds_cache, _clear_thumb_cache

        _opds_cache.clear()
        _clear_thumb_cache()
    except ImportError:
        pass


def _suggest_cache_persist():
    """Save suggest cache to disk so it survives restarts."""
    _SUGGEST_CACHE_PATH = os.path.join(_srv.ZIMI_DATA_DIR, "suggest_cache.json")
    try:
        with _suggest_cache_lock:
            data = {}
            for (q, zim), entry in _suggest_cache.items():
                data[f"{q}\t{zim}"] = entry
        if not data:
            # Nothing to save — remove stale file if it exists
            if os.path.exists(_SUGGEST_CACHE_PATH):
                os.remove(_SUGGEST_CACHE_PATH)
            return
        _srv._atomic_write_json(_SUGGEST_CACHE_PATH, data)
        log.debug("Suggest cache persisted: %d entries", len(data))
    except Exception as e:
        log.debug("Suggest cache persist failed: %s", e)


def _suggest_cache_restore():
    """Load suggest cache from disk on startup."""
    _SUGGEST_CACHE_PATH = os.path.join(_srv.ZIMI_DATA_DIR, "suggest_cache.json")
    try:
        if not os.path.exists(_SUGGEST_CACHE_PATH):
            return 0
        with open(_SUGGEST_CACHE_PATH, encoding="utf-8") as f:
            data = json.load(f)
        now = time.time()
        loaded = 0
        with _suggest_cache_lock:
            for key_str, entry in data.items():
                # Skip expired entries
                if now - entry.get("ts", 0) > _SUGGEST_CACHE_TTL:
                    continue
                parts = key_str.split("\t", 1)
                if len(parts) == 2:
                    _suggest_cache[(parts[0], parts[1])] = entry
                    loaded += 1
        return loaded
    except Exception as e:
        log.debug("Failed to restore suggest cache: %s", e)
        return 0


# ---------------------------------------------------------------------------
# Title Index (was section 7)
# ---------------------------------------------------------------------------

_TITLE_INDEX_VERSION = "6"  # bump to force rebuild (v6: a redirect's target; v5: redirect titles; v4: FTS5)
_FTS5_ENTRY_THRESHOLD = (
    2_000_000  # skip FTS5 build for ZIMs above this (can be triggered manually)
)
_FTS5_AUTO_BUILD_MAX_MB = (
    2500  # Max title-index size (MB) for auto FTS build at startup
)

# Connection pool: keep SQLite connections open to avoid per-query disk seeks.
_title_db_pool = {}  # {zim_name: sqlite3.Connection}
_title_db_pool_lock = threading.Lock()


_use_locks = {}  # (id(pool), zim_name) -> Lock: a query on a pooled connection, and the close that would pull it out from under it
_use_locks_guard = threading.Lock()


def pooled_db_use(pool, zim_name):
    """The lock to hold while a query runs on ``zim_name``'s pooled connection: closing it waits for the query to end (closing
    a SQLite connection mid-query in another thread crashes the process)."""
    with _use_locks_guard:
        return _use_locks.setdefault((id(pool), zim_name), threading.Lock())


def _get_pooled_db(zim_name, pool, pool_lock, path_fn):
    """Get a pooled SQLite connection, or None if no DB at path_fn(zim_name)."""
    with pool_lock:
        conn = pool.get(zim_name)
        if conn is not None:
            return conn
    db_path = path_fn(zim_name)
    if not os.path.exists(db_path):
        return None
    try:
        conn = sqlite3.connect(db_path, timeout=5, check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA mmap_size=67108864")  # 64MB mmap for read perf
        with pool_lock:
            # Another thread may have raced us — use theirs, close ours
            if zim_name in pool:
                conn.close()
                return pool[zim_name]
            pool[zim_name] = conn
        return conn
    except Exception as e:
        log.debug("Failed to open pooled DB for %s: %s", loggable(zim_name), loggable(e))
        return None


def _close_pooled_db(zim_name, pool, pool_lock):
    """Close and remove a pooled connection (e.g. when index is rebuilt or ZIM deleted)."""
    with pool_lock:
        conn = pool.pop(zim_name, None)
    if conn:
        try:
            with pooled_db_use(pool, zim_name):
                conn.close()
        except Exception as e:
            log.debug("Failed to close pooled DB for %s: %s", loggable(zim_name), loggable(e))
            pass


def _get_title_db(zim_name):
    """Get a pooled SQLite connection for a title index, or None if no index."""
    # Look up path_fn through _srv so test monkey-patches on server.py propagate
    path_fn = getattr(_srv, "_title_index_path", _title_index_path)
    return _get_pooled_db(zim_name, _title_db_pool, _title_db_pool_lock, path_fn)


# Per ZIM: the columns its title index has (see _title_select), and the ZIMs
# whose title query has failed (warned about once).
_title_cols = {}
_title_query_failed = set()
_title_cols_lock = threading.Lock()


def _close_title_db(zim_name):
    """Close and remove a pooled title index connection."""
    _close_pooled_db(zim_name, _title_db_pool, _title_db_pool_lock)
    with _title_cols_lock:
        _title_cols.pop(zim_name, None)


def _title_index_replaced(zim_name):
    """A new title index for ``zim_name`` is in place: close the old one and
    forget the answers it gave, and the no-index fallback's before it. A
    search in the seconds before startup built the index was otherwise
    answered "nothing" for the caches' 15 minutes after it was ready. Called
    after the file is replaced, so a search in between cannot re-cache the
    old answer; not on a query error, which replaces nothing."""
    _close_title_db(zim_name)
    with _suggest_cache_lock:
        for key in [k for k in _suggest_cache if k[1] == zim_name]:
            del _suggest_cache[key]
    # Whole responses span every ZIM, so they all go; an index is replaced
    # rarely (startup, a download, an update).
    _search_cache_clear()


def _title_index_dir():
    """Where title indexes live. A function, not a constant: ZIMI_DATA_DIR can
    be repointed after import (CLI flag, desktop settings), and a value frozen
    at import time would leave this index in the old directory while the rest
    of the state moved."""
    return os.path.join(_srv.ZIMI_DATA_DIR, "titles")


def _title_index_path(zim_name):
    path = join_inside(_title_index_dir(), f"{zim_name}.db")
    if path is None:
        raise ValueError("not a library name")
    return path


def _read_zim_uuid(zim_path):
    """Return the ZIM UUID as a stable content-address. Same content = same UUID,
    so a redownload of the same release won't trigger spurious rebuilds.
    Returns None if libzim can't open the file (caller falls back to mtime)."""
    try:
        archive = _srv.open_archive(zim_path)
        try:
            return str(archive.uuid)
        finally:
            del archive
    except Exception as e:
        log.debug("UUID read failed for %s: %s", zim_path, e)
        return None


def _index_is_current(db_path, zim_path, schema_version):
    """Check if a SQLite index is current.

    Fast path: if the stored mtime matches the file's mtime, the file hasn't
    been touched since the index was built — no need to open libzim. UUID
    is the tiebreaker for the case mtime *did* change (redownload of the
    same release): same content yields the same UUID, so we can avoid a
    spurious rebuild even though the file looks "newer."

    For legacy indexes that lack `zim_uuid` in meta, the mtime fast path
    still covers the common case; we backfill the UUID lazily only when
    mtime mismatches (so the next check skips libzim again).
    """
    if not os.path.exists(db_path):
        return False
    try:
        conn = sqlite3.connect(db_path, timeout=5)
        try:
            ver = conn.execute(
                "SELECT value FROM meta WHERE key='schema_version'"
            ).fetchone()
            if ver is None or ver[0] != schema_version:
                return False
            mtime_row = conn.execute(
                "SELECT value FROM meta WHERE key='zim_mtime'"
            ).fetchone()
            uuid_row = conn.execute(
                "SELECT value FROM meta WHERE key='zim_uuid'"
            ).fetchone()
            try:
                zim_mtime = str(os.path.getmtime(zim_path))
            except OSError:
                return False
            # Fast path: mtime match — no libzim open needed.
            if mtime_row is not None and mtime_row[0] == zim_mtime:
                return True
            # mtime mismatch: file was touched. UUID is the content-address
            # tiebreaker. If UUIDs match, the content is unchanged
            # (redownload of the same release) — refresh stored mtime so
            # the next check hits the fast path.
            if uuid_row is None:
                return False
            current_uuid = _read_zim_uuid(zim_path)
            if current_uuid is None or uuid_row[0] != current_uuid:
                return False
            try:
                conn.execute(
                    "INSERT OR REPLACE INTO meta VALUES ('zim_mtime', ?)",
                    (zim_mtime,),
                )
                conn.commit()
            except Exception as e:
                log.debug("mtime refresh failed for %s: %s", loggable(db_path), loggable(e))
            return True
        finally:
            conn.close()
    except Exception as e:
        log.debug("Index currency check failed for %s: %s", loggable(db_path), loggable(e))
        return False


def _write_index_meta(conn, archive, zim_path, schema_version, count):
    """The rows _index_is_current reads back, into an index's meta table:
    its schema, the ZIM's mtime and uuid (the uuid when libzim gives one),
    when it was built and how many rows it holds."""
    zim_uuid = ""
    try:
        zim_uuid = str(archive.uuid)
    except Exception as e:
        log.debug("UUID read during build failed for %s: %s", zim_path, e)
    rows = [
        ("schema_version", schema_version),
        ("zim_mtime", str(os.path.getmtime(zim_path))),
        ("built_at", str(time.time())),
        ("entry_count", str(count)),
    ]
    if zim_uuid:
        rows.append(("zim_uuid", zim_uuid))
    conn.executemany("INSERT INTO meta VALUES (?, ?)", rows)


def _title_index_is_current(zim_name, zim_path):
    """Check if title index exists, matches ZIM mtime, and is current schema version."""
    path_fn = getattr(_srv, "_title_index_path", _title_index_path)
    return _index_is_current(path_fn(zim_name), zim_path, _TITLE_INDEX_VERSION)


def _capture_page_paths(archive):
    """The set of entry paths a capture recorded as its pages, or None.

    None means "this ZIM does not say", which is every ZIM Zimi did not make
    and every capture written before the record existed."""
    try:
        from zimi import zimpatch

        record = zimpatch.read_record(archive)
    except Exception:
        return None
    if not record:
        return None
    paths = {
        p.get("path")
        for p in record.get("pages") or []
        if isinstance(p, dict) and p.get("path")
    }
    return paths or None


def _looks_like_a_page(entry):
    """Whether an entry is a document rather than something a document loads."""
    try:
        mimetype = (entry.get_item().mimetype or "").lower()
    except Exception:
        return False
    return mimetype.startswith("text/html") or mimetype == "application/pdf"


def _build_title_index(zim_name, zim_path):
    """Build SQLite title index for a ZIM file.

    Opens a dedicated Archive handle (not from _archive_pool) so this is safe
    to run without _zim_lock. Commits in batches to keep memory low.
    """
    os.makedirs(_title_index_dir(), exist_ok=True)
    path_fn = getattr(_srv, "_title_index_path", _title_index_path)
    db_path = path_fn(zim_name)
    tmp_path = db_path + ".tmp"
    t0 = time.time()
    count = 0

    # A build killed mid-run (SIGKILL on a container restart) leaves its tmp
    # behind, and the orphan sweep runs only after the build loop. Builds are
    # serialized by _build_all_title_lock, so any tmp here is an orphan.
    for leftover in (tmp_path, tmp_path + "-wal", tmp_path + "-shm"):
        if os.path.exists(leftover):
            os.remove(leftover)

    # Open dedicated archive handle — never touches shared pool
    archive = _srv.open_archive(zim_path)
    conn = sqlite3.connect(tmp_path)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=OFF")  # safe: tmp file, rebuilt on failure
        # target: the article a redirect leads to, NULL for the article
        # itself. Search shows one result per article, not one per alias.
        conn.execute(
            "CREATE TABLE titles (path TEXT PRIMARY KEY, title TEXT, title_lower TEXT, target TEXT)"
        )
        conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")

        batch = []
        total_entries = archive.all_entry_count
        # A capture ZIM says which of its entries are pages. Without that, the
        # index takes all of them: one two-page site put 816 rows in, almost
        # all asset URLs, and because the vocabulary behind "did you mean" is
        # built from these indexes, the WHOLE LIBRARY started offering `com`
        # and `githubusercontent` as corrections for ordinary English words.
        pages = _capture_page_paths(archive)
        for i in range(total_entries):
            try:
                entry = entry_by_id(archive, i)
                path = entry.path
                target = None
                if entry.is_redirect:
                    # A redirect is an article's other name, and people
                    # search by it: "العائلة اللغوية" for "أسرة لغات" (#86),
                    # which Kiwix's suggestions find. Indexed with the page it
                    # leads to. A capture lists its pages, and a redirect is
                    # not one; nor is a web archive's HTTP redirect, whose
                    # "title" is only its own address.
                    if pages is not None or not entry.title or entry.title == path:
                        continue
                    dest = entry.get_redirect_entry()
                    if not _looks_like_a_page(dest):
                        continue
                    target = dest.path
                elif pages is not None:
                    if path not in pages:
                        continue
                else:
                    # Skip asset paths by extension
                    dot = path.rfind(".")
                    if dot != -1 and path[dot:].lower() in _srv._ASSET_EXTS:
                        continue
                    # An asset URL carrying a query string (`app.js?v=2`) has
                    # no recognisable extension, so the test above misses it
                    # and every image, script and font arrives as a "title".
                    if not _looks_like_a_page(entry):
                        continue
                title = entry_title(entry)
                if not title:
                    continue
                batch.append((path, title, title.lower(), target))
                if len(batch) >= 10000:
                    conn.executemany(
                        "INSERT OR IGNORE INTO titles VALUES (?,?,?,?)", batch
                    )
                    # How far through, for index_status in any process.
                    conn.execute(
                        "INSERT OR REPLACE INTO meta VALUES ('progress', ?)",
                        (str(i * 100 // total_entries),),
                    )
                    conn.commit()
                    count += len(batch)
                    batch.clear()
            except Exception as e:
                log.debug("Skipping entry %d in %s: %s", i, zim_name, e)
                continue

        if batch:
            conn.executemany("INSERT OR IGNORE INTO titles VALUES (?,?,?,?)", batch)
            count += len(batch)

        if count == 0:
            conn.close()
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            log.warning("Title index: %s has 0 indexable entries, skipping", zim_name)
            return

        conn.execute("CREATE INDEX idx_prefix ON titles(title_lower)")
        # FTS5 inverted index for multi-word search (finds words anywhere in title)
        # Skip for very large ZIMs — user can trigger manually from UI
        has_fts = "0"
        if count <= _FTS5_ENTRY_THRESHOLD:
            conn.execute(
                "CREATE VIRTUAL TABLE titles_fts USING fts5(path UNINDEXED, title, tokenize='unicode61')"
            )
            conn.execute(
                "INSERT INTO titles_fts(path, title) SELECT path, title FROM titles"
            )
            has_fts = "1"
        else:
            log.info(
                "Title index: %s has %d entries, skipping FTS5 (above %d threshold)",
                zim_name,
                count,
                _FTS5_ENTRY_THRESHOLD,
            )
        conn.execute("DELETE FROM meta WHERE key='progress'")
        _write_index_meta(conn, archive, zim_path, _TITLE_INDEX_VERSION, count)
        conn.execute("INSERT INTO meta VALUES ('has_fts', ?)", (has_fts,))
        conn.commit()
    except Exception:
        conn.close()
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
    else:
        conn.close()
        # Evict stale pooled connection before atomic replace
        _close_title_db(zim_name)
        # Atomic replace (os.replace is atomic on POSIX, avoids remove+rename race)
        os.replace(tmp_path, db_path)
        _title_index_replaced(zim_name)
        dt = time.time() - t0
        log.info(
            "Title index: built %s (%d entries%s, %.1fs)",
            zim_name,
            count,
            "" if has_fts == "1" else ", no FTS5",
            dt,
        )


def _build_fts_for_index(zim_name):
    """Add FTS5 table to an existing title index that was built without one.
    This avoids re-scanning the ZIM file — just reads from the titles table."""
    close_fn = getattr(_srv, "_close_title_db", _close_title_db)
    path_fn = getattr(_srv, "_title_index_path", _title_index_path)
    close_fn(zim_name)
    db_path = path_fn(zim_name)
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"No title index for {zim_name}")
    t0 = time.time()
    conn = sqlite3.connect(db_path, timeout=30)
    try:
        # Check if FTS5 already exists
        existing = conn.execute(
            "SELECT name FROM sqlite_master WHERE name='titles_fts'"
        ).fetchone()
        if existing:
            conn.close()
            return {"status": "already_exists"}
        count = conn.execute("SELECT COUNT(*) FROM titles").fetchone()[0]
        conn.execute(
            "CREATE VIRTUAL TABLE titles_fts USING fts5(path UNINDEXED, title, tokenize='unicode61')"
        )
        conn.execute(
            "INSERT INTO titles_fts(path, title) SELECT path, title FROM titles"
        )
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('has_fts', '1')")
        conn.commit()
        conn.close()
        close_fn(zim_name)  # evict stale pooled connection
        dt = time.time() - t0
        log.info(
            "Title index: built FTS5 for %s (%d entries, %.1fs)", loggable(zim_name), count, dt
        )
        return {"status": "built", "entries": count, "elapsed": round(dt, 1)}
    except Exception:
        conn.close()
        raise


# Titles starting with a multi-word query's first word that the quick search
# looks through for the other words. They are read from the prefix index
# only, so ten times the old 200 costs less than the old read did.
_QUICK_CANDIDATES = 2000


def _title_select(zim_name, conn):
    """The columns to read from ``conn``'s titles: an index from before v6 has
    no ``target``, and reads NULL there until its rebuild lands, rather than
    failing into libzim's slow suggestions for the hours a library's rebuild
    takes."""
    with _title_cols_lock:
        cols = _title_cols.get(zim_name)
    if cols is None:
        names = {r[1] for r in conn.execute("PRAGMA table_info(titles)")}
        cols = "path, title, target" if "target" in names else "path, title, NULL"
        with _title_cols_lock:
            _title_cols[zim_name] = cols
    return cols


def _collapse_titles(rows, limit, results, seen):
    """(path, title, target) rows into ``results``, one per article: an alias
    (a redirect) stands for the page it leads to, and the article's own title
    replaces an alias's when both are there. Without it Wikipedia's aliases
    (about 1.5 per article) came back as separate hits for one page and
    pushed other articles out of the ZIM's slots."""
    for path, title, target in rows:
        key = target or path
        hit = seen.get(key)
        if hit is not None:
            if not target:
                hit["title"] = title
            continue
        if len(results) >= limit:
            continue
        hit = {"path": key, "title": title, "snippet": ""}
        seen[key] = hit
        results.append(hit)
    return results


def _prefix_upper(text):
    """The smallest string above every string that starts with ``text``."""
    return text[:-1] + chr(min(ord(text[-1]) + 1, 0x10FFFF))


def _title_index_search(zim_name, query, limit=10):
    """Search title index. Returns list or None if no index.

    Titles starting with the query (a B-tree prefix range scan), and for
    several words, titles starting with the first that contain the others.
    One result per article: an alias leads to its article's path.

    Uses pooled connections to avoid per-query sqlite3.connect() overhead.
    """
    conn = _get_title_db(zim_name)
    if conn is None:
        return None  # no index or DB error → fallback to SuggestionSearcher
    q = query.lower().strip()
    if not q:
        return []
    words = q.split()
    try:
        cols = _title_select(zim_name, conn)
        # Room for aliases collapsing into their article.
        fetch = limit * 3
        # Titles starting with the whole phrase first, the exact title first
        # among them: a first-word scan is alphabetical and runs out of rows
        # among thousands of "Albert ..." before "Albert Einstein".
        leading = conn.execute(
            "SELECT " + cols + " FROM titles WHERE title_lower >= ? AND title_lower < ? LIMIT ?",
            (q, _prefix_upper(q), fetch),
        ).fetchall()
        results = _collapse_titles(leading, limit, [], {})
        if len(words) == 1:
            return results
        seen = {r["path"]: r for r in results}
        # Then titles starting with the first word that contain the others.
        # The filter runs on the prefix index alone (it holds title_lower),
        # and the table is read only for the matches: the old shape read 200
        # candidate rows per ZIM from the table, 15,600 random reads over the
        # NAS's 78 ZIMs for a first word not yet in the page cache (4 to 5 s
        # cold; this shape, 0.07 to 0.22 s).
        first_word, other_words = words[0], words[1:]
        contains = " AND ".join(["instr(s.tl, ?) > 0"] * len(other_words))
        rows = conn.execute(
            "SELECT " + ", ".join("t." + c if c != "NULL" else c for c in cols.split(", ")) +
            " FROM (SELECT rowid AS r, title_lower AS tl FROM titles"
            " WHERE title_lower >= ? AND title_lower < ? LIMIT ?) s"
            " JOIN titles t ON t.rowid = s.r WHERE " + contains + " LIMIT ?",
            (first_word, _prefix_upper(first_word), _QUICK_CANDIDATES, *other_words, fetch),
        ).fetchall()
        # An index that has no such title is an answer, not a miss. None
        # sent 72 of the NAS's 78 ZIMs to libzim's SuggestionSearcher for
        # every multi-word query whose first word starts no title, and the
        # quick pass took 5 to 12 s; the full pass behind it searches the
        # article text anyway. Only a ZIM with no index falls back.
        return _collapse_titles(rows, limit, results, seen)
    except Exception as e:
        # A stale connection (the file was rebuilt) or a query this index
        # cannot answer: the slow fallback answers instead, so say so once.
        with _title_cols_lock:
            first = zim_name not in _title_query_failed
            _title_query_failed.add(zim_name)
        (log.warning if first else log.debug)(
            "Title index search failed for %s (falling back to libzim): %s", loggable(zim_name), loggable(e)
        )
        getattr(_srv, "_close_title_db", _close_title_db)(zim_name)
        return None


def _title_index_exact(zim_name, query):
    """The entries whose title is `query`, ignoring case: one B-tree lookup.
    [] when there are none or the ZIM has no title index."""
    q = query.lower().strip()
    conn = _get_title_db(zim_name) if q else None
    if conn is None:
        return []
    try:
        rows = conn.execute(
            "SELECT " + _title_select(zim_name, conn) + " FROM titles WHERE title_lower = ? LIMIT 3", (q,)
        ).fetchall()
        rows = [(h["path"], h["title"]) for h in _collapse_titles(rows, 3, [], {})]
    except Exception as e:
        log.debug("Exact title lookup failed for %s %s: %s", loggable(zim_name), loggable(repr(query)), loggable(e))
        return []
    return [{"path": r[0], "title": r[1], "snippet": ""} for r in rows]


_title_index_status = {
    "state": "idle",  # idle | building | ready
    "building_now": None,  # zim name currently being built
    "built": 0,  # count built this session
    "total": 0,  # total ZIMs to index
    "ready": 0,  # indexes currently available
    "started_at": None,
    "finished_at": None,
    "errors": [],  # [(name, error_str)]
}
_title_index_status_lock = threading.Lock()


def _get_title_index_status_brief():
    """Cheap snapshot of the in-memory status dict — no disk walking, no
    SQLite reads. Safe to call on a hot polling path (e.g., the activity
    bar that hits /manage/activity every 5s). Returns the same keys as
    `_title_index_status` but with the `errors` list copied so callers
    can serialize safely."""
    with _title_index_status_lock:
        status = dict(_title_index_status)
        status["errors"] = list(status["errors"])
    return status


# Background work the server does on its own besides the title indexes (which
# keep _title_index_status): the Q-ID scan, the did-you-mean vocabulary and
# ZimiTube's video details. Each marks what it is on, so Manage can say what is
# still building and the activity poll can carry it; nothing here touches disk.
_background = {}  # kind -> {"current": str|None, "done": int, "total": int, "started": float}
_background_lock = threading.Lock()


def _background_start(kind, total=0):
    with _background_lock:
        _background[kind] = {"current": None, "done": 0, "total": total, "started": time.time()}


def _background_step(kind, current, done=None):
    with _background_lock:
        job = _background.get(kind)
        if job is not None:
            job["current"] = current
            if done is not None:
                job["done"] = done


def _background_end(kind):
    with _background_lock:
        _background.pop(kind, None)


# What failed since the server started, so Manage does not call a library
# "up to date" when a rebuild failed and a ZIM kept its old index: kind ->
# set of ZIM names (None for a job with no single ZIM, like did-you-mean). A
# later success for the same ZIM takes it off.
_background_failed = {}


def _background_fail(kind, name=None):
    with _background_lock:
        _background_failed.setdefault(kind, set()).add(name)


def _background_ok(kind, name=None):
    with _background_lock:
        _background_failed.get(kind, set()).discard(name)


def background_failures():
    """[{kind, name}] for what failed and has not since succeeded."""
    with _background_lock:
        return sorted(
            ({"kind": k, "name": n} for k, names in _background_failed.items() for n in names),
            key=lambda f: (f["kind"], f["name"] or ""),
        )


def background_work():
    """What is being built right now, oldest first: [{kind, current, done,
    total, seconds}]. Cheap, for the 5-second activity poll."""
    now = time.time()
    with _background_lock:
        jobs = [dict(v, kind=k) for k, v in _background.items()]
    jobs.sort(key=lambda j: j["started"])
    return [
        {"kind": j["kind"], "current": j["current"], "done": j["done"], "total": j["total"],
         "seconds": int(now - j["started"])}
        for j in jobs
    ]


# A title index's .tmp untouched this long is not a build in progress but an
# orphan of a killed one (it is swept at the next build). Another process's
# build (the server's, or the child it isolates a big ZIM in) is seen only
# through its tmp, which a build commits to every 10,000 titles.
_BUILD_FRESH_S = 900
# Whether a ZIM ships a Xapian full-text index, by ZIM path: fixed per file.
_fulltext_known = {}


def _tmp_build_progress(db_path):
    """(building, percent or None) from a build's tmp beside ``db_path``."""
    tmp = db_path + ".tmp"
    try:
        touched = max(
            os.path.getmtime(p) for p in (tmp, tmp + "-wal") if os.path.exists(p)
        )
    except ValueError:
        return False, None
    if time.time() - touched > _BUILD_FRESH_S:
        return False, None
    try:
        conn = sqlite3.connect(f"file:{tmp}?mode=ro", uri=True, timeout=0.2)
        try:
            row = conn.execute("SELECT value FROM meta WHERE key='progress'").fetchone()
        finally:
            conn.close()
        return True, int(row[0]) if row else None
    except Exception:
        return True, None


def _has_fulltext(name, path):
    """True or False when this ZIM does or does not ship a full-text index,
    None when its archive cannot be read right now."""
    if path in _fulltext_known:
        return _fulltext_known[path]
    archive, lock = _get_fts_archive(name)
    if archive is None or not lock.acquire(timeout=1):
        return None
    try:
        known = bool(getattr(archive, "has_fulltext_index", True))
    except Exception:
        return None
    finally:
        lock.release()
    _fulltext_known[path] = known
    return known


def index_status(names=None, check_current=False):
    """Per installed ZIM (all, or ``names``) the state of what search reads:
    [{"zim", "title": ready|stale|building|missing, "progress": percent or
    None, "fulltext": bool or None}]. Reads no index unless one is building;
    ``check_current`` also tells a stale index from a ready one (opens each)."""
    zims = _srv.get_zim_files()
    path_fn = getattr(_srv, "_title_index_path", _title_index_path)
    with _title_index_status_lock:
        here = _title_index_status["building_now"]
    out = []
    for name in sorted(zims) if names is None else names:
        if name not in zims:
            continue
        db = path_fn(name)
        building, progress = _tmp_build_progress(db)
        if building or name == here:
            title = "building"
        elif not os.path.exists(db):
            title = "missing"
        elif check_current and not _title_index_is_current(name, zims[name]):
            title = "stale"
        else:
            title = "ready"
        out.append(
            {
                "zim": name,
                "title": title,
                "progress": progress,
                "fulltext": _has_fulltext(name, zims[name]),
            }
        )
    return out


def index_gaps(names=None, hit_zims=()):
    """What may leave a full search over ``names`` (None: all) partial:
    [{"zim", "state": "building"|"titles_only", "progress"?}]. A title index
    building is listed wherever it is; a source with no full-text index (it
    only ever matches titles) when the search named it or it answered."""
    named = set(names or ()) | set(hit_zims)
    gaps = []
    for s in index_status(names):
        if s["title"] == "building":
            gap = {"zim": s["zim"], "state": "building"}
            if s["progress"] is not None:
                gap["progress"] = s["progress"]
            gaps.append(gap)
        elif s["fulltext"] is False and s["zim"] in named:
            gaps.append({"zim": s["zim"], "state": "titles_only"})
    return gaps


def _get_title_index_stats():
    """Return title index status + per-ZIM details for the stats API.
    Walks the title index dir and opens each index — DO NOT call on a hot
    polling path. Use _get_title_index_status_brief() for that."""
    status = _get_title_index_status_brief()

    # Gather per-index file sizes and entry counts
    total_size = 0
    indexes = []
    index_dir = _title_index_dir()
    if os.path.exists(index_dir):
        for f in sorted(os.listdir(index_dir)):
            if not f.endswith(".db"):
                continue
            db_path = os.path.join(index_dir, f)
            size = os.path.getsize(db_path)
            total_size += size
            name = f[:-3]
            # Read entry count and FTS5 status from meta (uses pool if available)
            entry_count = 0
            has_fts = False
            try:
                c = _get_title_db(name)
                if c:
                    row = c.execute(
                        "SELECT value FROM meta WHERE key='entry_count'"
                    ).fetchone()
                    if row:
                        entry_count = int(row[0])
                    fts_row = c.execute(
                        "SELECT value FROM meta WHERE key='has_fts'"
                    ).fetchone()
                    if fts_row:
                        has_fts = fts_row[0] == "1"
                    else:
                        # Legacy v4 indexes don't have has_fts key — check for table
                        tbl = c.execute(
                            "SELECT name FROM sqlite_master WHERE name='titles_fts'"
                        ).fetchone()
                        has_fts = tbl is not None
            except Exception as e:
                log.debug("Failed to read title index stats for %s: %s", name, e)
                pass
            indexes.append(
                {
                    "name": name,
                    "size_mb": round(size / _srv._BYTES_PER_MB, 1),
                    "entries": entry_count,
                    "has_fts": has_fts,
                }
            )

    status["total_size_gb"] = round(total_size / _srv._BYTES_PER_GB, 6)
    status["index_count"] = len(indexes)
    # Use live counts: ready = indexes on disk, total = ZIM files
    status["ready"] = len(indexes)
    status["total"] = len(_srv.get_zim_files())
    status["indexes"] = sorted(indexes, key=lambda x: -x["size_mb"])
    return status


def _loadavg_throttle(threshold_ratio=0.8, max_sleep=2.0):
    """Sleep briefly when the host is loaded so index builds yield to the system.

    Reads 5-min loadavg via os.getloadavg() (POSIX). If load / nproc exceeds
    threshold_ratio, sleeps proportional to the overload, capped at max_sleep.
    No-op on platforms without getloadavg or when load is low. Disabled
    entirely when ZIMI_INDEX_THROTTLE=0.
    """
    if os.environ.get("ZIMI_INDEX_THROTTLE", "1") == "0":
        return
    from zimi import subproc

    subproc.wait_for_memory()
    try:
        load_5min = os.getloadavg()[1]
    except (AttributeError, OSError):
        return
    nproc = max(os.cpu_count() or 1, 1)
    ratio = load_5min / nproc
    if ratio <= threshold_ratio:
        return
    sleep_for = min((ratio - threshold_ratio) * max_sleep, max_sleep)
    time.sleep(sleep_for)


# A build over a ZIM this big runs in a process of its own. libzim holds the
# GIL while it reads, so a build on a server thread stalls every search thread
# behind it: beside a scan thread a title lookup's p95 went from 0.14 ms to
# 7.6 ms, and the NAS's quick search from 0.07 s to 2 to 7 s. Below this a
# build finishes in about the time a child process takes to start (~2 s).
_ISOLATE_BUILD_MIN_ENTRIES = 100_000


# How this module starts a copy of itself for a build. `python -m zimi.search`
# imports the zimi package first, which imports zimi.search, so runpy warns
# that the module is already loaded; harmless, and it printed on every build.
_CHILD_PYTHON = (
    sys.executable,
    "-W",
    "ignore:'zimi.search' found in sys.modules:RuntimeWarning",
    "-m",
    "zimi.search",
)


_header_counts = {}


def zim_entry_count(zim_name, zim_path=None):
    """How many entries a ZIM holds: the library list's count, or, while that still reads "?" (a cold start, before the
    background measure has opened the file), the count in the ZIM's own header, which costs one open and no scan. 0 only
    when neither can be read. The builders choose their process and the Q-ID pass its size cap by this number, and a
    "?" taken as 0 made the biggest ZIM of a cold start the one built on a server thread."""
    for z in _srv._zim_list_cache or []:
        if z.get("name") == zim_name:
            entries = z.get("entries", 0)
            if isinstance(entries, int):
                return entries
    zim_path = zim_path or _srv.get_zim_files().get(zim_name)
    if not zim_path:
        return 0
    try:
        key = (zim_path, os.path.getsize(zim_path), os.path.getmtime(zim_path))
        if key not in _header_counts:
            from libzim.reader import Archive

            _header_counts[key] = Archive(zim_path).entry_count
        return _header_counts[key]
    except Exception:
        return 0





def _build_index_isolated(
    kind, zim_name, zim_path, build_fn, close_fn, min_entries=None
):
    """build_fn(zim_name, zim_path), in a child process when the ZIM is big.

    `kind` names the build for the child ("titles", "qids", "tube", "books"
    or "shelf");
    close_fn evicts this process's pooled connection to the index the child
    replaced. `min_entries` is where "big" starts, _ISOLATE_BUILD_MIN_ENTRIES
    unless the build says otherwise: a build that reads every entry pays per
    entry, one that reads a file per video pays per video. A frozen desktop
    build has no `python -m` to start, and builds in this process."""
    from zimi import subproc

    if min_entries is None:
        min_entries = _ISOLATE_BUILD_MIN_ENTRIES
    with _build_gate:
        # Free memory first: a build over a tight host is the one that gets the container killed.
        subproc.wait_for_memory()
        if subproc.stopping.is_set():
            raise RuntimeError(f"{kind} index build skipped: the server is stopping")
        if getattr(sys, "frozen", False) or zim_entry_count(zim_name, zim_path) < min_entries:
            return build_fn(zim_name, zim_path)
        return _run_build_child(kind, zim_name, zim_path, close_fn)


# One disk-heavy builder at a time, whatever it builds: titles, Q-IDs, details, places and documents used to queue
# only behind their own kind, so after a reboot five kinds read the same disk at once.
_build_gate = threading.RLock()


def _run_build_child(kind, zim_name, zim_path, close_fn):
    from zimi import subproc

    cmd = [
        *_CHILD_PYTHON,
        "--build-index",
        kind,
        _srv.ZIMI_DATA_DIR,
        zim_name,
        zim_path,
    ]
    proc = subproc.popen(cmd, stdin=subprocess.DEVNULL)
    try:
        code = proc.wait()
    except BaseException:
        subproc.stop(proc)
        raise
    if code != 0:
        raise RuntimeError(f"{kind} index build process exited {code}")
    close_fn(zim_name)


_build_all_title_lock = threading.Lock()


def _build_all_title_indexes():
    """Build missing/stale title indexes for all ZIM files (background task).

    Serialized via _build_all_title_lock so concurrent invocations (startup
    worker + post-download trigger) can't open Archive handles for the same
    ZIM in parallel. Late callers wait, then run with a fresh zim list so
    new ZIMs that arrived during the wait are picked up.
    """
    with _build_all_title_lock:
        _build_all_title_indexes_inner()


def _build_all_title_indexes_inner():
    os.makedirs(_title_index_dir(), exist_ok=True)
    zims = _srv.content_zims()

    # Count how many are already current
    need_build = []
    current = 0
    for name, path in zims.items():
        if _title_index_is_current(name, path):
            current += 1
        else:
            need_build.append((name, path))

    with _title_index_status_lock:
        _title_index_status["total"] = len(zims)
        _title_index_status["ready"] = current
        if not need_build:
            _title_index_status["state"] = "ready"
            return
        _title_index_status["state"] = "building"
        _title_index_status["started_at"] = time.time()

    built = 0
    for name, path in need_build:
        with _title_index_status_lock:
            _title_index_status["building_now"] = name
        try:
            _build_index_isolated(
                "titles", name, path, _build_title_index, _title_index_replaced
            )
            built += 1
            with _title_index_status_lock:
                _title_index_status["ready"] += 1
                _title_index_status["built"] += 1
        except Exception as e:
            log.warning("Title index build failed for %s: %s", name, e)
            with _title_index_status_lock:
                _title_index_status["errors"].append((name, str(e)))
        # Yield to the host between ZIMs if loadavg is high (e.g., RAID rebuild).
        _loadavg_throttle()

    with _title_index_status_lock:
        _title_index_status["state"] = "ready"
        _title_index_status["building_now"] = None
        _title_index_status["finished_at"] = time.time()

    if built:
        log.info("Title index: built %d new indexes", built)
    # Clean up indexes for ZIMs that no longer exist
    _clean_stale_title_indexes()
    # Pre-warm connection pool: open all DBs and touch B-tree root pages
    # so first search doesn't pay ~20s of cold disk seeks across 54 ZIMs
    t0 = time.time()
    warmed = 0
    for name in zims:
        conn = _get_title_db(name)
        if conn:
            try:
                conn.execute("SELECT 1 FROM titles LIMIT 1").fetchone()
                warmed += 1
            except Exception as e:
                log.debug("Failed to warm title index for %s: %s", name, e)
                pass
    log.info(
        "Title index pool warmed: %d connections (%.1fs)", warmed, time.time() - t0
    )

    # Auto-build FTS5 for ZIMs where estimated build time < 5 minutes.
    # Index DB size < 2.5 GB correlates with ~5 min on spinning disk.
    auto_fts = 0
    for name in zims:
        conn = _get_title_db(name)
        if not conn:
            continue
        try:
            fts_row = conn.execute(
                "SELECT value FROM meta WHERE key='has_fts'"
            ).fetchone()
        except Exception as e:
            log.debug("Failed to read FTS status for %s: %s", name, e)
            continue
        if fts_row and fts_row[0] == "1":
            continue
        db_path = _title_index_path(name)
        try:
            size_mb = os.path.getsize(db_path) / _srv._BYTES_PER_MB
        except OSError:
            continue
        if size_mb < _FTS5_AUTO_BUILD_MAX_MB:
            try:
                with _title_index_status_lock:
                    _title_index_status["building_now"] = name
                    _title_index_status["state"] = "building"
                _build_fts_for_index(name)
                auto_fts += 1
            except Exception as e:
                log.warning("Auto FTS5 build failed for %s: %s", name, e)
            # Yield to host between FTS builds (CREATE VIRTUAL TABLE +
            # INSERT INTO ... SELECT is disk-heavy on a fragile system).
            _loadavg_throttle()
    if auto_fts:
        log.info("Auto-built FTS5 for %d indexes", auto_fts)
    with _title_index_status_lock:
        _title_index_status["state"] = "ready"
        _title_index_status["building_now"] = None
        _title_index_status["finished_at"] = time.time()


def _clean_stale_title_indexes():
    """Remove title index DBs for ZIM files that no longer exist, plus any
    .tmp orphans from interrupted builds (SIGKILL during build leaves
    `<name>.db.tmp` files that aren't tracked by SQLite anymore)."""
    index_dir = _title_index_dir()
    if not os.path.exists(index_dir):
        return
    zims = _srv.get_zim_files()
    for f in os.listdir(index_dir):
        full = os.path.join(index_dir, f)
        if (
            f.endswith(".db.tmp")
            or f.endswith(".db.tmp-shm")
            or f.endswith(".db.tmp-wal")
        ):
            try:
                os.remove(full)
                log.info("Removed orphan title index tmp: %s", f)
            except OSError:
                pass
            continue
        if f.endswith(".db"):
            name = f[:-3]  # strip .db
            if name not in zims:
                _close_title_db(name)
                try:
                    os.remove(full)
                    log.info("Removed stale title index: %s", f)
                except OSError:
                    pass


# ---------------------------------------------------------------------------
# Content Reading & Search (was section 12)
# ---------------------------------------------------------------------------


def extract_pdf_text(pdf_bytes, max_length=None):
    """Extract text from a PDF byte stream using PyMuPDF."""
    from zimi import docindex

    if max_length is None:
        max_length = _srv.MAX_CONTENT_LENGTH
    if not _srv.HAS_PYMUPDF:
        return "[PDF content — install PyMuPDF to extract text]"
    try:
        return docindex.pdf_scan(pdf_bytes, max_chars=max_length)[0]
    except Exception as e:
        log.warning("PDF extraction failed: %s", e)
        return "[PDF content could not be extracted]"


def list_entries(*args, **kwargs):
    """A ZIM's entries by MIME type or path prefix, paged (zimi.docindex)."""
    from zimi import docindex

    return docindex.list_entries(*args, **kwargs)


def parse_catalog(archive):
    """The document listing of a nautilus library (zimgit-* and the rest),
    or None when it has none. One parser for every reader: zimi.nautilus."""
    from zimi import nautilus

    return nautilus.items(archive) or None


def _get_pooled_archive(name, pool, pool_lock, zim_locks, pool_label):
    """Get a dedicated Archive handle and per-ZIM lock from a named pool.

    Each ZIM gets its own Archive + Lock, allowing parallel operations
    across different ZIMs while keeping each ZIM's C++ object single-threaded.
    """
    if name in pool:
        return pool[name], zim_locks[name]
    zims = _srv.get_zim_files()
    if name in zims:
        with pool_lock:
            if name in pool:
                return pool[name], zim_locks[name]
            try:
                archive = _srv.open_archive(zims[name])
            except (RuntimeError, Exception) as e:
                log.warning("%s pool: skipping corrupt ZIM '%s': %s", pool_label, loggable(name), loggable(e))
                return None, None
            # Publish the lock BEFORE the archive: the fast-path reader above
            # tests `name in pool` unlocked, so if it sees the archive it must
            # already find the lock — otherwise a concurrent reader hits
            # KeyError on zim_locks[name], which the caller swallows and the
            # ZIM silently drops out of search results under load.
            lock = threading.Lock()
            zim_locks[name] = lock
            pool[name] = archive
            return archive, lock
    return None, None


def _get_suggest_archive(name):
    """Get a suggestion-dedicated Archive handle and per-ZIM lock."""
    _ensure_server_refs()
    return _get_pooled_archive(
        name, _suggest_pool, _suggest_pool_lock, _suggest_zim_locks, "Suggest"
    )


def _get_fts_archive(name):
    """Get an FTS-dedicated Archive handle and per-ZIM lock."""
    _ensure_server_refs()
    return _get_pooled_archive(name, _fts_pool, _fts_pool_lock, _fts_zim_locks, "FTS")


def suggest_search_zim(archive, query_str, limit=5):
    """Fast title search via SuggestionSearcher (B-tree, ~10-50ms any ZIM size)."""
    results = []
    try:
        ss = SuggestionSearcher(archive)
        suggestion = ss.suggest(query_str)
        count = min(estimated_matches(suggestion), limit)
        for path in result_paths(suggestion, 0, count):
            try:
                entry = archive.get_entry_by_path(path)
                results.append({"path": path, "title": entry_title(entry), "snippet": ""})
            except Exception as e:
                # Same rule as search_zim: a row nobody can open is not a row.
                log.debug("Dropping unreadable suggestion %s: %s", path, e)
                continue
    except Exception as e:
        log.debug("SuggestionSearcher failed for query %s: %s", loggable(repr(query_str)), loggable(e))
        pass
    return results


# Archives whose full-text index has already been reported as unreadable.
_warned_unreadable_index = set()

# python-libzim holds the GIL while it opens an Archive and while it searches, for seconds on a slow
# disk. One thread per ZIM per search, several searches at once (a client that gives up and asks
# again leaves its threads running), starved the server's own threads: /health, accept and logging
# stopped answering. At most this many full-text searches run in libzim at a time, process-wide; the
# rest wait without holding the GIL.
FTS_MAX_CONCURRENT = 2
_FTS_SLOTS = threading.BoundedSemaphore(FTS_MAX_CONCURRENT)
_FTS_SLOT_POLL_S = 0.25  # how often a waiting search looks to see whether it was given up on
# How long one full-text pass waits for all its sources together. What has not answered by then is left out and
# named in the answer's "unfinished"; the sources still queued for a slot never start.
FTS_PASS_DEADLINE_S = 30.0


_search_ctx = threading.local()


def set_search_cancel(event):
    """The Event that ends this thread's search when set (its client left), or None."""
    _search_ctx.cancel = event


def fts_search_zim(archive, query_str, limit, cancelled, until=float("inf")):
    """``search_zim`` once a full-text slot is free; None when ``cancelled`` (an Event) is set first, or ``until``
    (a time.monotonic()) has passed.

    The caller holds the ZIM's own lock (lock, then slot: a slot's holder never waits on a lock)."""
    while not _FTS_SLOTS.acquire(timeout=_FTS_SLOT_POLL_S):
        if cancelled.is_set():
            return None
    try:
        if cancelled.is_set() or time.monotonic() >= until:
            return None
        return search_zim(archive, query_str, limit=limit, snippets=False)
    finally:
        _FTS_SLOTS.release()


def search_zim(archive, query_str, limit=10, snippets=True):
    """Full-text search within a ZIM file. Returns list of {path, title, snippet}.

    With snippets=False, skips reading article content — much faster on spinning disks
    since it avoids random seeks for each result's body.
    """
    results = []
    dropped = 0
    try:
        searcher = Searcher(archive)
        query = Query().set_query(query_str)
        search = searcher.search(query)
        count = min(estimated_matches(search), limit)
        for path in result_paths(search, 0, count):
            try:
                entry = archive.get_entry_by_path(path)
                if not snippets:
                    results.append({"path": path, "title": entry_title(entry), "snippet": ""})
                    continue
                item = entry.get_item()
                content_size = item.size
                if content_size > _srv.MAX_CONTENT_BYTES:
                    results.append(
                        {
                            "path": path,
                            "title": entry_title(entry),
                            "snippet": f"[Large entry: {content_size // 1024}KB]",
                        }
                    )
                    continue
                content = bytes(item.content).decode("UTF-8", errors="replace")
                plain = strip_html(content)
                snippet = plain[:300] + "..." if len(plain) > 300 else plain
                results.append(
                    {
                        "path": path,
                        "title": entry_title(entry),
                        "snippet": snippet,
                    }
                )
            except Exception as e:
                # An entry the index promises and the archive does not have.
                # It used to be kept, titled with its own path, which put rows
                # like "s/4394" in front of people and opened to nothing when
                # clicked.
                #
                # Seen in the wild: StreetZim's offline OpenStreetMap ZIMs
                # carry a full-text index over their place shards, and every
                # path in it fails to resolve. One map in a library was enough
                # to fill a search with unopenable results.
                #
                # A result nobody can open is worse than one fewer result, so
                # it is dropped. Reading it failing for a transient reason
                # would drop it too, which is the right trade at one row.
                log.debug("Dropping unreadable search result %s: %s", path, e)
                dropped += 1
                continue
    except Exception as e:
        log.warning("search_zim failed for %r: %s", query_str, e)
        results.append({"error": "Search failed"})
    if dropped and not results:
        # Every hit unreadable: the whole index points at nothing this archive
        # holds (StreetZim's place shards do this). Once per archive, at a
        # level an operator sees, or the ZIM silently contributes nothing to
        # any search for ever.
        key = getattr(archive, "filename", None) or id(archive)
        if key not in _warned_unreadable_index:
            _warned_unreadable_index.add(key)
            log.warning(
                "Search index of %s matched %d entries the archive cannot read; "
                "its results are dropped",
                key,
                dropped,
            )
    return results


_meta_title_re = re.compile(
    r"^(Portal:|Category:|Wikipedia:|Template:|Help:|File:|Special:|List of |Index of |Outline of )",
    re.IGNORECASE,
)
_junk_re = re.compile(r"questions/tagged/|/tags$|/tags/page")  # SE tag index pages

# Import _STOPWORDS directly from interlang (not through _srv) to avoid
# circular import: server.py → search.py (module-level) → _srv._STOPWORDS
# would fail because interlang re-export hasn't run yet.
from zimi.interlang import _STOPWORDS as _interlang_stopwords

STOP_WORDS = _interlang_stopwords.get("en", set()) | {
    "an",
    "are",
    "as",
    "be",
    "by",
    "from",
    "has",
    "have",
    "how",
    "i",
    "it",
    "its",
    "my",
    "not",
    "on",
    "or",
    "so",
    "that",
    "this",
    "was",
    "we",
    "what",
    "when",
    "where",
    "which",
    "who",
    "will",
    "with",
    "you",
}
# The auxiliaries of a question: "when did the Berlin Wall fall" asked the
# index for a page holding "did" and found none. Left out only when the query
# is a question (_clean_query): "May Day" and "Can-can" keep their words.
QUESTION_AUX = {
    "am",
    "been",
    "being",
    "can",
    "could",
    "did",
    "do",
    "does",
    "had",
    "may",
    "might",
    "must",
    "shall",
    "should",
    "were",
    "whom",
    "whose",
    "why",
    "would",
}


# Fewer words than these, with no question mark, are a name, not a question:
# "Wat Arun" and "Que Sera" open with a question word, "May Day parade" with
# an auxiliary ("can dogs eat grapes" is four).
_QUESTION_MIN_WORDS = 3
_AUX_QUESTION_MIN_WORDS = 4


def _is_question(parts):
    """Whether these words ask: opened by a question word in any language
    ("how", "wann") or an auxiliary ("did", "can"), with enough words after it
    to be a question, or ending in a question mark."""
    if not parts:
        return False
    if parts[-1].endswith("?"):
        return True
    first = parts[0].lower()
    if _query.fold(first) in _query.QUESTION_WORDS:
        return len(parts) >= _QUESTION_MIN_WORDS
    return first in QUESTION_AUX and len(parts) >= _AUX_QUESTION_MIN_WORDS


def _clean_query(q):
    """Strip stop words for better Xapian matching, and a question's own words
    (question words, auxiliaries) when it is one; the query as it was when
    every word is one. Quotes never reach here: a query with a phrase is an
    operator query, and the index is given its words (query.term_words)."""
    parts = q.split()
    asking = _is_question(parts)

    def own(i, w):
        """A question's own word; a capital after the first word is a name
        ("What happened in May 2026?")."""
        if not asking or (i and w[:1].isupper()):
            return False
        bare = w.rstrip("?")
        return bare.lower() in QUESTION_AUX or _query.fold(bare) in _query.QUESTION_WORDS

    words = [w for i, w in enumerate(parts) if w.lower() not in STOP_WORDS and not own(i, w)]
    return " ".join(w.rstrip("?") for w in words) or q


def _index_query(q, cleaned):
    """What the full-text index is asked for ``q``: its cleaned words, and for
    a question each word's family. A question is written in whatever form of
    a word the sentence needs ("how to purify water"), and the index keeps
    "purify" and "purification" apart, so the one article about it did not
    match at all."""
    if not _is_question(q.split()):
        return cleaned
    return " ".join(_word_family(w) for w in cleaned.split())


# Endings a question's words carry that the article's title may not. Longest
# first; a root shorter than _FAMILY_MIN_ROOT, or a word ending in "ss", stays
# whole ("cats", "glass").
_FAMILY_ENDINGS = ("ying", "ies", "ied", "ing", "ed", "es", "s", "y")
_FAMILY_MIN_ROOT = 4


def _word_family(word):
    """``word`` as the index's wildcard for its family ("purify" is
    "purif*", "boiling" is "boil*"), or as it is when no ending comes off."""
    low = word.lower()
    if not low.isalpha() or low.endswith("ss"):
        return word
    for end in _FAMILY_ENDINGS:
        if low.endswith(end) and len(low) - len(end) >= _FAMILY_MIN_ROOT:
            return word[: len(word) - len(end)] + "*"
    return word


# ZIM-name → SearXNG category. Heuristic prefix match, lowercase.
# First match wins; falls through to "general" if nothing matches.
_CATEGORY_RULES = (
    ("ted_", "video"),
    ("wikimedia_commons", "images"),
    ("apod.nasa.gov", "images"),
)


def _zim_category(name):
    """Map a ZIM source name to a SearXNG category.

    Returns one of: "general", "images", "video".
    Used by /search to hint downstream consumers (SearXNG engines, AI
    routers) where a result belongs. Default is "general".
    """
    if not name:
        return "general"
    n = name.lower()
    for prefix, cat in _CATEGORY_RULES:
        if n.startswith(prefix):
            return cat
    return "general"


# Above the 100 a contained phrase gets by more than the rank term (20 at the
# top of a source) can make up, so the exact title wins from any position.
_EXACT_TITLE_SCORE = 125


def _score_result(title, query_words, rank, entry_count, lang_match=False):
    """Score a search result for cross-ZIM ranking."""
    tl = title.lower()
    # A word counts where its family's root stands: "purify" asked, "Water
    # purification" titled.
    hits = sum(1 for w in query_words if w in tl or _word_family(w).rstrip("*") in tl)
    if hits == len(query_words):
        title_score = 80
    elif hits > 0:
        title_score = 50 * (hits / len(query_words))
    else:
        title_score = 0
    # Exact phrase match bonus
    if " ".join(query_words) in tl:
        title_score = 100
    # The title IS the query (stop words aside): the article asked for, above
    # every title that merely contains it ("List of things named after ...").
    if [w for w in tl.split() if w not in STOP_WORDS] == list(query_words):
        title_score = _EXACT_TITLE_SCORE
    # Position within source (rank 0 = 20, rank 5 = 3.3, capped at 5 if no title match)
    rank_score = 20 / (rank + 1)
    if title_score == 0:
        rank_score = min(rank_score, 5)
    # Source authority: slight boost for larger ZIMs (log scale)
    auth_score = min(5, math.log10(max(entry_count, 1)) / 2)
    # Language match: boost results from ZIMs matching detected query language
    lang_score = 10 if lang_match else 0
    return title_score + rank_score + auth_score + lang_score


def _shelf_games_only(name, results):
    """``results`` from ``name``, where the games ZIM answers with its games only: a page on the shelf, under the
    game's own name and its blurb ("Chess", not "Chess - ZimiGames" over its button labels "Hint Flip"), never the
    ZIM's other files (a data README, an engine's notes, a stylesheet). zimi-mcp has no games and no gamelinks."""
    if not _srv.bundled("gamelinks"):
        return results
    from zimi import gamelinks

    if name != gamelinks._GAMES_ZIM:
        return results
    shelf = {g["path"]: g for g in gamelinks.rows() if g.get("path")}
    return [
        dict(r, title=shelf[r["path"]].get("title") or r.get("title", ""), snippet=shelf[r["path"]].get("blurb") or "")
        for r in results
        if r.get("path") in shelf
    ]


def _dedup_results_by_title(results):
    """Collapse same-titled results across ZIMs, keeping the first — the
    list arrives sorted by score, so the strongest source wins. Without
    this, bundle+subset libraries (wikipedia_en_all + wikipedia_en_100)
    show the same article once per ZIM."""
    seen_titles = set()
    deduped = []
    for r in results:
        key = r["title"].lower().strip()
        if key not in seen_titles:
            seen_titles.add(key)
            deduped.append(r)
    return deduped


# ---------------------------------------------------------------------------
# "Did you mean" spelling correction (offline)
# ---------------------------------------------------------------------------
# When a search comes back nearly empty, offer a correction built entirely
# from the words that already appear in ZIM titles — no dictionary ships with
# Zimi, the vocabulary IS the library. Norvig-style edit-distance candidate
# generation (deletes/transposes/replaces/inserts) keeps matching O(word),
# not O(vocab), so it stays fast even against a 200k-word vocabulary. The
# whole feature is fail-soft: any error, empty vocab, or a blown time budget
# yields no suggestion, never an exception and never a slow search.

_DYM_MIN_RESULTS = 30  # suggest alongside weak result sets too (additive; results
# still show). A typo on a 100M-article library routinely still matches junk
# in the teens-to-twenties (typo'd titles elsewhere, partial-word hits) —
# "einstien" pulled 13 real results, "volcanoe eruption" pulls ~26 — so a
# lower bar suppressed the correction even with a perfect candidate in hand.
# Safe to raise: the freq-ratio guard (_DYM_FREQ_RATIO) already prevents a
# well-spelled query from getting "corrected" just because it also has few
# results.
_DYM_BUDGET_S = 0.05  # ~50ms ceiling on per-query correction work
_DYM_FREQ_RATIO = 10  # an in-vocab word is only "corrected" when a candidate
# is at least this many times more common — Norvig-style confidence that lets
# us fix a typo that itself snuck into the vocab (e.g. a misspelled title)
# without ever touching a genuinely common word.
_DYM_TYPO_MAX_COUNT = 5  # ...and only a word this rare: a title typo is seen a handful of
# times, while "did" or "sight" is seen thousands, however much commoner "mid" or "right" is.
# Peak in-memory ceiling on distinct words held DURING the build (not the
# size of what's persisted — see _VOCAB_MAX_PERSIST_WORDS). The whole library
# holds ~6M distinct sampled tokens (measured), the vast majority count==1
# junk from huge Q&A/dictionary indexes. This cap is a memory guard, not an
# early-stop: hitting it triggers a non-terminating tiered eviction (see
# _evict_to_free) that frees room and lets the scan CONTINUE through every
# remaining index, instead of the old 200k cap that saturated after ~3 of 68
# files and froze the scan — which is exactly why spread-thin words like
# "mitochondria" and "photosynthesis" never made it in. 4M keeps peak build
# RSS around ~600MB, comfortable inside the 4GB container alongside the live
# server.
_VOCAB_MAX_WORDS = 4_000_000
# Safety ceiling on the PERSISTED vocab (and the in-memory dict the corrector
# uses). After the scan, singletons are pruned; only if MORE than this many
# count>=2 words remain are the top-K by frequency kept. Sized so it does NOT
# bite for a normal library — the measured 53-file/16.8GB NAS keeps ~1.26M
# count>=2 words (a ~19MB cache), all retained — so every word appearing even
# twice survives, honoring the "coverage grows with your title indexes"
# promise with room to spare (the old cache was 181k words / 2.4MB). The cap
# only guards against an unbounded dict on a pathologically large library;
# because it's frequency-ranked, high-count words are never the ones dropped.
_VOCAB_MAX_PERSIST_WORDS = 1_500_000
# Highest count-tier _evict_to_free will sweep before giving up and freezing
# new admissions (it keeps counting/scanning either way). Singletons (tier 1)
# dominate the junk, so tier 1 almost always frees plenty; tiers 2-3 are a
# safety valve for pathological libraries.
_VOCAB_EVICT_MAX_TIER = 3
_VOCAB_MIN_WORD_LEN = 3  # ignore 1-2 char fragments (noise, not misspellings)
# One-time ceiling on the lazy vocab scan when there's no usable cache on
# disk (see _vocab_cache_load / _vocab_cache_save below). Generous on
# purpose: this runs on a background daemon thread (see _ensure_vocab), off
# the request path, and only ever pays this cost once per library state —
# every later restart with an unchanged library hits the persisted cache
# instead. Measured NAS throughput is ~50k+ rows/sec, so scanning every
# index up to the per-file row cap below is a few minutes worst case; 300s
# gives that room to actually finish instead of bailing mid-library.
_VOCAB_BUILD_BUDGET_S = 300.0
# A build cut short (by the budget, usually because startup was busy) is tried
# again this much later, up to _VOCAB_BUILD_ATTEMPTS scans in all.
_VOCAB_RETRY_DELAY_S = 600
_VOCAB_BUILD_ATTEMPTS = 2
_vocab_retry_timer = None
# Per-file cap on rows sampled, independent of the overall time budget. A
# single giant index (English Wikipedia's ~27M titles) can otherwise eat the
# entire budget before any other index — including much smaller, equally
# relevant ones — ever gets opened. This cap now bounds a STRIDE SAMPLE
# spread across the whole file (see _vocab_stride), not a contiguous
# prefix: a 3M-row prefix of a 27M-row Wikipedia table sees only the
# alphabetically- or insertion-order-first titles, and misses common words
# like "mitochondria" or "photosynthesis" entirely — they simply aren't in
# that prefix, however far it reads. Sampling every k-th row
# instead gives a word occurring even a few dozen times across the whole
# file a real chance to be sampled and survive lossy-counting eviction.
_VOCAB_MAX_ROWS_PER_FILE = 3_000_000
_VOCAB_FETCH_BATCH_SIZE = 5000  # sqlite fetchmany() page size during the scan
# When the peak word cap is hit, tiered eviction (see _evict_to_free) must
# free at least this fraction of the cap so the sweep is worth its O(N) scan
# and the vocab doesn't thrash — evicting a few thousand entries only to
# refill them a batch later. count==1 junk almost always clears far more than
# this; the fraction only decides how deep the tier escalation goes.
_VOCAB_EVICT_MIN_FRACTION = 0.10
_VOCAB_CACHE_FILENAME = "dym_vocab.json"
# Bump whenever the vocab-building algorithm changes in a way that makes an
# on-disk cache from an older version invalid even though the underlying
# title indexes haven't changed — lossy-counting admission, stride sampling,
# and (v4) non-terminating tiered eviction + top-K persist each changed which
# words a scan of the same files produces. Folded into _vocab_signature so a
# stale-algorithm cache is rebuilt transparently rather than loaded forever.
# v4 is the release-note "coverage grows with your title indexes" rebuild:
# every production instance re-scans once on upgrade and picks up the
# previously-missing spread-thin words.
_VOCAB_BUILDER_VERSION = 4
# Words this length or shorter get EXHAUSTIVE edit-distance-2 via _edits2 (the
# candidate set stays small enough to enumerate within budget). Longer words
# would blow the 50ms budget that way — a 13-char word generates ~450k
# distance-2 strings (~700ms) — so they go through the trigram index instead
# (see _trigram_dist2_candidates), which is how "fotosynthesis" reaches
# "photosynthesis" (distance 2, 14 chars) without enumerating its neighborhood.
_DIST2_MAX_LEN = 7
# Long-word distance-2 correction. A character-trigram inverted index over the
# vocab turns "which vocab words are within edit distance 2 of this long typo?"
# into a bounded posting-list intersection instead of an unbounded edit-2
# enumeration. Only words longer than the exhaustive path handles are indexed
# and corrected this way, so the two paths partition cleanly by length.
_TRIGRAM_MIN_LEN = _DIST2_MAX_LEN + 1  # 8
# Trigrams appearing in more vocab words than this are dropped from a query's
# candidate gather — they're uninformative (every long word shares "ing",
# "tion", …) and their posting lists dominate the cost. Measured worst-case
# query stays ~15ms with this set.
_TRIGRAM_SKIP_POSTING = 15_000
_TRIGRAM_MAX_SCAN = 40_000  # hard ceiling on postings walked per query (budget guard)
_TRIGRAM_MAX_VERIFY = 40  # edit-distance-verify only the N best trigram-overlap words
# Ceiling on how many long words go INTO the trigram index, decoupling
# long-word distance-2 latency from the size of the persisted vocab. The vocab
# can grow to _VOCAB_MAX_PERSIST_WORDS (cheap O(1) dist-1 coverage), but only
# the highest-count long words are indexed for dist-2 — a rare count==2 long
# word is almost never the right correction, yet each one lengthens the
# posting lists every query walks. Measured: ~284k long words on the real NAS
# library gives a ~31ms worst-case long-word query; leaving the index
# uncapped, a synthetic 1.3M-word vocab (~984k long words) pushed that to
# ~44ms. Capping here keeps the worst case flat as the library grows.
_TRIGRAM_MAX_INDEX_WORDS = 400_000
_DYM_ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"
_word_split_re = re.compile(r"[^a-z0-9]+")
# Split a query into alternating [gap, word, gap, word, ...]; odd indices are
# words (the capturing group), so separators/case survive reconstruction. The
# class is Unicode-aware (\w) on purpose: an accented run like "café" must stay
# one token, not fragment into "caf" + "é" (folding the fragment would glue a
# stray accent back on, e.g. "café" -> "cafeé"). Non-ASCII tokens are then
# skipped for correction in _did_you_mean.
_query_token_re = re.compile(r"(\w+)")

_vocab = None  # {word: count}; None until built, a dict once built (empty on failure)
_vocab_lock = threading.Lock()
_vocab_builder_thread = None  # daemon thread building the vocab; test hook for .join()
# {trigram: [word, ...]} inverted index over the long (>= _TRIGRAM_MIN_LEN)
# words of _vocab, built by the same background worker right after the vocab is
# ready. None until then; long-word distance-2 correction is simply skipped
# while it's absent (fail-soft, like the vocab itself). Not persisted — it's
# cheap to rebuild (~2-3s) from the loaded vocab, so the cache format is
# unchanged.
_trigram_index = None


def _ascii_fold(s):
    """Lowercased, accent-stripped ASCII form. 'Café' -> 'cafe'."""
    return (
        unicodedata.normalize("NFKD", s.lower())
        .encode("ascii", "ignore")
        .decode("ascii")
    )


def _evict_singleton_words(vocab):
    """Sweep-delete every count==1 entry from `vocab`, in place.

    Returns the number removed. Used for the final prune — singletons are
    noise for correction and just bloat the persisted cache."""
    singles = [w for w, c in vocab.items() if c == 1]
    for w in singles:
        del vocab[w]
    return len(singles)


def _evict_to_free(vocab, min_free):
    """Free at least `min_free` entries from a full vocab WITHOUT stopping the
    scan, in place. Returns (removed, top_tier).

    Drops the lowest-count tier first (count==1 singletons — the one-off
    proper nouns, IDs and typos that dominate huge Q&A/dictionary indexes),
    escalating to count==2, ==3, … only when a tier doesn't free enough,
    bounded by _VOCAB_EVICT_MAX_TIER. Unlike the old saturation-stop this is
    NOT a signal to end the scan: the caller keeps reading every remaining
    index afterward, so a word evicted here is simply re-admitted when it
    recurs, and — critically — spread-thin words that only appear in
    later-scanned indexes still get their chance. Singletons almost always
    clear far more than min_free in one tier; escalation is a safety valve.
    If even the top tier can't free enough, the caller freezes NEW admissions
    but still finishes counting existing words and scanning the library."""
    removed = 0
    tier = 0
    while removed < min_free and tier < _VOCAB_EVICT_MAX_TIER:
        tier += 1
        victims = [w for w, c in vocab.items() if c == tier]
        for w in victims:
            del vocab[w]
        removed += len(victims)
    return removed, tier


def _cap_vocab_to_top_k(vocab, k):
    """Keep only the `k` highest-count words in `vocab`, in place. No-op when
    the vocab already fits. Returns the number dropped.

    Bounds the persisted cache and load time without touching the words a user
    is likely to type: correction candidates are generated by edit distance,
    not looked up by rank, so dropping the long low-count tail costs coverage
    only for words seen a mere handful of times library-wide. Ties at the
    cutoff count are broken by the word text so the result is deterministic
    (same indexes → same cache → stable signature)."""
    if len(vocab) <= k:
        return 0
    # Sort by (count desc, word asc); keep the first k.
    keep = sorted(vocab.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
    dropped = len(vocab) - len(keep)
    kept = dict(keep)
    vocab.clear()
    vocab.update(kept)
    return dropped


def _vocab_stride(conn, cap):
    """Row stride for near-uniform sampling of one title index.

    Returns k such that reading every k-th row (by rowid) stays within
    `cap` rows total, spread across the WHOLE file rather than a contiguous
    prefix. A word occurring even a few dozen times across a 27M-row
    Wikipedia table has a real chance of landing in that spread; a
    contiguous prefix scan only ever sees whatever happened to be inserted
    first. k=1 (every row, unfiltered — identical to a plain scan) when the
    file is already at or under the cap, or when the row count can't be
    estimated (MAX(rowid) failed or the table is empty); the per-file row
    cap in _build_vocab still bounds how much gets read either way, so k=1
    is always a safe fallback, never a correctness issue."""
    try:
        row = conn.execute("SELECT MAX(rowid) FROM titles").fetchone()
    except Exception:
        return 1
    est_rows = row[0] if row else None
    if not est_rows:
        return 1
    return max(1, math.ceil(est_rows / cap))


def _build_vocab():
    """The vocabulary a scan of the title indexes yields (see _scan_vocab)."""
    return _scan_vocab()[0]


def _scan_vocab(index_dir=None):
    """Scan the SQLite title indexes into a {word: count} vocabulary, and say
    whether the scan was whole: (vocab, complete). A scan that ran out of its
    budget, or read fewer index files than there are, is not complete.

    Opens a FRESH connection per index (sqlite objects aren't shareable across
    threads). Files are scanned largest-first (by byte size) so the richest
    indexes contribute first if the wall-clock budget is ever hit; each file's
    rows are STRIDE-SAMPLED (see _vocab_stride) rather than read as a
    contiguous prefix, so the per-file row cap buys breadth across the WHOLE
    file — a word occurring only occasionally across a huge index still has a
    real chance to be sampled.

    The build is bounded by memory, not by a first-come word cap that stops
    the scan. Hitting the peak word cap triggers NON-TERMINATING tiered
    eviction (see _evict_to_free): the lowest count-tiers are swept to free
    room and the scan keeps going through every remaining index. This is the
    v4 fix for the coverage promise — the old design saturated a 200k cap
    after ~3 of 68 files and froze, so spread-thin words ("mitochondria",
    "photosynthesis") that only accumulate once the dictionary/encyclopedia
    indexes are reached never made it in. Only if eviction genuinely can't
    free room (a library of almost all high-count words) are NEW admissions
    frozen — existing words keep counting and every file is still read.

    After the scan: singletons are pruned (noise for correction, dead weight
    in the cache), then if more than _VOCAB_MAX_PERSIST_WORDS remain, only the
    top-K by frequency are kept so the persisted cache and load time stay
    bounded. Returns whatever was gathered (possibly empty). Never raises; a
    broken index is skipped. Always logs the outcome at info level, including
    the empty case, so a starved scan is visible in production."""
    deadline = time.monotonic() + _VOCAB_BUILD_BUDGET_S
    vocab = {}
    index_dir = index_dir or _title_index_dir()
    if not os.path.isdir(index_dir):
        log.info("Did-you-mean vocab: no title index dir at %s", index_dir)
        return vocab, False
    try:
        fnames = [f for f in os.listdir(index_dir) if f.endswith(".db")]
    except Exception as e:
        log.info("Did-you-mean vocab: cannot list %s: %s", index_dir, e)
        return vocab, False
    fnames.sort(key=lambda f: os.path.getsize(os.path.join(index_dir, f)), reverse=True)
    total_files = len(fnames)
    files_scanned = 0
    rows_scanned = 0
    evictions = 0
    admissions_frozen = (
        False  # set only if eviction can't free room; never stops the scan
    )
    # At least 1 so a tiny cap (tests, degenerate libraries) still frees room
    # rather than looping on a no-op sweep.
    min_free = max(1, int(_VOCAB_MAX_WORDS * _VOCAB_EVICT_MIN_FRACTION))
    for fname in fnames:
        if time.monotonic() > deadline:
            break
        db_path = os.path.join(index_dir, fname)
        try:
            conn = sqlite3.connect(db_path, timeout=2)
        except Exception as e:
            log.debug("Vocab: cannot open %s: %s", fname, e)
            continue
        files_scanned += 1
        rows_this_file = 0
        try:
            k = _vocab_stride(conn, _VOCAB_MAX_ROWS_PER_FILE)
            if k > 1:
                # SQLite filters the modulo C-side — Python still only ever
                # sees up to the row cap, but spread across the whole file.
                cur = conn.execute(
                    "SELECT title_lower FROM titles WHERE (rowid % ?) = 0", (k,)
                )
            else:
                cur = conn.execute("SELECT title_lower FROM titles")
            while (
                rows_this_file < _VOCAB_MAX_ROWS_PER_FILE
                and time.monotonic() <= deadline
            ):
                rows = cur.fetchmany(_VOCAB_FETCH_BATCH_SIZE)
                if not rows:
                    break
                rows_this_file += len(rows)
                for (title_lower,) in rows:
                    if not title_lower:
                        continue
                    for w in _word_split_re.split(_ascii_fold(title_lower)):
                        # Skip short fragments and bare numbers (years, page
                        # ids) — not spelling-correctable, just cap pressure.
                        if len(w) < _VOCAB_MIN_WORD_LEN or w.isdigit():
                            continue
                        if w in vocab:
                            vocab[w] += 1
                        elif not admissions_frozen:
                            vocab[w] = 1
                            if len(vocab) >= _VOCAB_MAX_WORDS:
                                freed, _tier = _evict_to_free(vocab, min_free)
                                evictions += 1
                                # Couldn't free enough even at the top tier:
                                # stop admitting NEW words, but keep counting
                                # existing ones and scanning every file.
                                if freed < min_free:
                                    admissions_frozen = True
        except Exception as e:
            log.debug("Vocab: scan failed for %s: %s", fname, e)
        finally:
            rows_scanned += rows_this_file
            try:
                conn.close()
            except Exception:
                pass
    budget_hit = time.monotonic() > deadline
    pruned = _evict_singleton_words(
        vocab
    )  # final prune: singletons are noise, drop them
    capped = _cap_vocab_to_top_k(vocab, _VOCAB_MAX_PERSIST_WORDS)
    log.info(
        "Did-you-mean vocab: %d words (%d singletons pruned, %d capped by top-K) "
        "from %d/%d index files, %d rows (budget_hit=%s, evictions=%d, "
        "admissions_frozen=%s)",
        len(vocab),
        pruned,
        capped,
        files_scanned,
        total_files,
        rows_scanned,
        budget_hit,
        evictions,
        admissions_frozen,
    )
    return vocab, (not budget_hit and files_scanned == total_files)


def _vocab_signature(index_dir):
    """Fingerprint of the title indexes a vocab would be built from.

    Sorted (filename, size, mtime) triples plus _VOCAB_BUILDER_VERSION,
    hashed. Any index added, removed, resized, or rewritten changes this —
    it's how a persisted vocab cache (see _vocab_cache_load) knows it's
    stale. So does a builder-version bump, which invalidates every existing
    cache even though the indexes on disk haven't moved — that's what lets an
    algorithm change replace a cache built by the old one instead of loading
    it forever. Returns
    None if the directory can't be listed, which callers treat as "cache
    unusable"."""
    try:
        fnames = sorted(f for f in os.listdir(index_dir) if f.endswith(".db"))
    except OSError:
        return None
    parts = [f"builder:{_VOCAB_BUILDER_VERSION}"]
    for f in fnames:
        try:
            st = os.stat(os.path.join(index_dir, f))
        except OSError:
            continue
        # Full float precision on mtime, not truncated to whole seconds — a
        # quick reindex can rewrite a file within the same second and still
        # need to invalidate the cache.
        parts.append(f"{f}:{st.st_size}:{st.st_mtime!r}")
    return _hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _vocab_cache_path():
    """Where the did-you-mean vocab is cached. A function, not a constant, for
    the same reason as _title_index_dir(): ZIMI_DATA_DIR is not final at import
    time, and a frozen path would strand this cache in the old data dir."""
    return os.path.join(_srv.ZIMI_DATA_DIR, _VOCAB_CACHE_FILENAME)


def _vocab_cache_save(vocab, sig):
    """Persist a built vocab to disk so future starts can skip the scan.

    Fail-soft: a write error is logged and otherwise ignored — the vocab
    still works in memory for this process, it just won't survive restart."""
    try:
        path = _vocab_cache_path()
        _srv._atomic_write_json(path, {"sig": sig, "words": vocab})
        log.info(
            "Did-you-mean vocab: persisted %d words to %s",
            len(vocab),
            path,
        )
    except Exception as e:
        log.info("Did-you-mean vocab: persist failed: %s", e)


def _vocab_cache_load():
    """Load a persisted vocab if its signature matches the current indexes.

    Returns the {word: count} dict on a hit, or None (caller should rebuild)
    on a missing file, signature mismatch, or any error — a corrupted or
    stale cache is just treated as absent, never raised."""
    try:
        path = _vocab_cache_path()
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        sig = _vocab_signature(_title_index_dir())
        if sig is None or data.get("sig") != sig:
            return None
        words = data.get("words")
        if not isinstance(words, dict):
            return None
        return words
    except Exception as e:
        log.info("Did-you-mean vocab: cache load failed: %s", e)
        return None


def _scan_vocab_in_child():
    """(vocab, complete) from a scan run in a process of its own, or None when
    one cannot be run here, and the caller then scans in this process.

    A process of its own because the scan is pure Python over millions of
    rows: inside a server that is answering requests it got a slice of one
    interpreter, and on the NAS managed 1 of 60 indexes in its 300s budget
    where the same scan as its own process read all 66 in 139s. The child
    writes its result to a file beside the cache and exits; nothing is shared
    but that file. A frozen desktop build has no `python -m` to start, and a
    desktop library is small enough to scan in a thread.
    """
    if getattr(sys, "frozen", False):
        return None
    out = _vocab_cache_path() + ".scan.json"
    cmd = [*_CHILD_PYTHON, "--scan-vocab", _title_index_dir(), out]
    try:
        from zimi import subproc

        proc = subproc.popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        try:
            proc.wait(timeout=_VOCAB_BUILD_BUDGET_S * 2)
        except subprocess.TimeoutExpired:
            subproc.stop(proc)
            log.info("Did-you-mean vocab: the scan process did not finish; stopped it")
            return None
        if proc.returncode != 0:
            log.info("Did-you-mean vocab: the scan process exited %s", proc.returncode)
            return None
        with open(out, encoding="utf-8") as f:
            data = json.load(f)
        return data["words"], bool(data["complete"])
    except Exception as e:
        log.info("Did-you-mean vocab: scanning in a process of its own failed: %s", e)
        return None
    finally:
        try:
            os.remove(out)
        except OSError:
            pass


def _vocab_build_worker(attempt=1):
    """Load the vocab from disk if valid, else build it and persist. Never raises.

    A build error (or a broken index) caches an empty vocab so we don't retry
    on every query and never surface an exception to callers. A successful
    fresh build is persisted to disk (see _vocab_cache_save) so the next
    process start hits _vocab_cache_load instead of re-scanning every index."""
    global _vocab
    _background_start("vocab")
    try:
        _vocab_build_worker_inner(attempt)
    finally:
        _background_end("vocab")


def _vocab_build_worker_inner(attempt):
    global _vocab
    cached = _vocab_cache_load()
    if cached is not None:
        with _vocab_lock:
            _vocab = cached
        log.info(
            "Did-you-mean vocab: loaded %d words from cache (%s)",
            len(cached),
            _vocab_cache_path(),
        )
        _rebuild_trigram_index(cached)
        return
    try:
        scanned = _scan_vocab_in_child()
        built, complete = scanned if scanned is not None else _scan_vocab()
    except Exception as e:
        log.info("Did-you-mean vocab: build raised %s", e)
        built, complete = {}, False
    if built:
        _background_ok("vocab")
    else:
        _background_fail("vocab")
    with _vocab_lock:
        # A retry that did worse than what is already here keeps what is here.
        if attempt == 1 or len(built or {}) >= len(_vocab or {}):
            _vocab = built if built is not None else {}
    if built and complete:
        sig = _vocab_signature(_title_index_dir())
        if sig is not None:
            _vocab_cache_save(built, sig)
    elif built:
        # Never saved: a partial vocabulary matches the indexes' signature, so
        # every later start would load it as whole. Used for now; tried again
        # once the machine has had time to settle.
        if attempt < _VOCAB_BUILD_ATTEMPTS:
            log.info(
                "Did-you-mean vocab: partial build kept in memory, not saved; "
                "trying again in %ds",
                _VOCAB_RETRY_DELAY_S,
            )
            global _vocab_retry_timer
            _vocab_retry_timer = threading.Timer(
                _VOCAB_RETRY_DELAY_S,
                _vocab_build_worker,
                kwargs={"attempt": attempt + 1},
            )
            _vocab_retry_timer.daemon = True
            _vocab_retry_timer.start()
        else:
            log.info("Did-you-mean vocab: partial build kept in memory, not saved")
    _rebuild_trigram_index(_vocab)


def _ensure_vocab():
    """Return the cached vocabulary, or None while it is still being built.

    Non-blocking by design: an uncached build can take up to
    _VOCAB_BUILD_BUDGET_S (a cache hit is near-instant, see
    _vocab_cache_load), and the sparse-search trigger runs inside
    search_all — on the MCP path that happens while holding the global
    libzim lock, so a synchronous build would stall every libzim op. The
    first call kicks off a single daemon builder thread (guarded by
    _vocab_lock so only one ever starts) and returns None immediately; later
    sparse searches see the completed vocab. The 50ms per-query budget therefore
    holds for every search, including the first."""
    global _vocab, _vocab_builder_thread
    with _vocab_lock:
        if _vocab is not None:
            return _vocab
        if _vocab_builder_thread is None or not _vocab_builder_thread.is_alive():
            _vocab_builder_thread = threading.Thread(
                target=_vocab_build_worker, name="zimi-dym-vocab", daemon=True
            )
            _vocab_builder_thread.start()
        return None


def _build_vocab_here():
    """Load or build the vocabulary on the calling thread: the startup
    worker's last phase, which runs its phases on one thread by design
    (test_startup_serial). The thread is recorded as the builder, so a search
    arriving meanwhile waits for it rather than starting a second build."""
    global _vocab_builder_thread
    with _vocab_lock:
        if _vocab is not None:
            return
        if _vocab_builder_thread is not None and _vocab_builder_thread.is_alive():
            return
        _vocab_builder_thread = threading.current_thread()
    _vocab_build_worker()


def _join_vocab_retry(timeout=5.0):
    """Block until a scheduled retry build has run. Tests only."""
    t = _vocab_retry_timer
    if t is not None:
        t.join(timeout)


def _join_vocab_build(timeout=5.0):
    """Block until the background vocab builder finishes, if one is running.

    Tests only — lets a test wait out the async build it kicked off."""
    t = _vocab_builder_thread
    if t is not None:
        t.join(timeout)


def _reset_vocab():
    """Drop the cached vocabulary so the next call rebuilds. Tests only."""
    global _vocab, _vocab_builder_thread, _trigram_index
    _join_vocab_build()  # let any in-flight builder finish before we clear state
    with _vocab_lock:
        _vocab = None
        _vocab_builder_thread = None
        _trigram_index = None


def _edits1(word):
    """All strings one edit away from `word` (Norvig). Bounded by |word|."""
    splits = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    deletes = [L + R[1:] for L, R in splits if R]
    transposes = [L + R[1] + R[0] + R[2:] for L, R in splits if len(R) > 1]
    replaces = [L + c + R[1:] for L, R in splits if R for c in _DYM_ALPHABET]
    inserts = [L + c + R for L, R in splits for c in _DYM_ALPHABET]
    return set(deletes + transposes + replaces + inserts)


def _trigrams(word):
    """Set of character 3-grams in `word` (the whole word, itself for len<3)."""
    if len(word) < 3:
        return {word}
    return {word[i : i + 3] for i in range(len(word) - 2)}


def _edit_distance_le2(a, b):
    """Levenshtein distance between `a` and `b`, capped: returns the true
    distance when it is <= 2, otherwise 3. Rows are computed with early-exit
    once every cell exceeds 2, so this stays cheap for the long words the
    trigram path verifies."""
    la, lb = len(a), len(b)
    if abs(la - lb) > 2:
        return 3
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        row_best = i
        ai = a[i - 1]
        for j in range(1, lb + 1):
            cost = 0 if ai == b[j - 1] else 1
            v = prev[j] + 1
            if cur[j - 1] + 1 < v:
                v = cur[j - 1] + 1
            if prev[j - 1] + cost < v:
                v = prev[j - 1] + cost
            cur[j] = v
            if v < row_best:
                row_best = v
        if row_best > 2:
            return 3
        prev = cur
    return prev[lb] if prev[lb] <= 2 else 3


def _build_trigram_index(vocab):
    """Inverted trigram index over the long words of `vocab`: {trigram:[word]}.

    Only words >= _TRIGRAM_MIN_LEN are indexed — shorter words are corrected by
    exhaustive edit-distance-2 and never need this — and at most
    _TRIGRAM_MAX_INDEX_WORDS of them, the highest-count ones, so query latency
    stays flat as the vocab grows (see that constant). Posting lists hold the
    same string objects that key `vocab` (references, not copies), so the index
    adds only ~pointer-per-posting overhead. Returns the dict (possibly empty)."""
    longs = [w for w in vocab if len(w) >= _TRIGRAM_MIN_LEN]
    if len(longs) > _TRIGRAM_MAX_INDEX_WORDS:
        # Keep the most frequent long words (count desc, word asc for a
        # deterministic cutoff).
        longs = sorted(longs, key=lambda w: (-vocab[w], w))[:_TRIGRAM_MAX_INDEX_WORDS]
    idx = {}
    for w in longs:
        for g in _trigrams(w):
            idx.setdefault(g, []).append(w)
    return idx


def _rebuild_trigram_index(vocab):
    """Build the trigram index from `vocab` and publish it. Fail-soft: any
    error just leaves long-word distance-2 correction disabled (index None),
    never raising into the background worker."""
    global _trigram_index
    try:
        idx = _build_trigram_index(vocab) if vocab else None
    except Exception as e:
        log.info("Did-you-mean trigram index: build failed: %s", e)
        idx = None
    with _vocab_lock:
        _trigram_index = idx
    if idx is not None:
        log.info("Did-you-mean trigram index: %d trigrams over long words", len(idx))


def _trigram_dist2_candidates(word, deadline=None):
    """Vocab words within edit distance 2 of a long `word`, via the trigram
    index. Returns only the CLOSEST such words (all at the minimum distance
    found, which is <= 2), or [] if none / no index / word too short.

    Bounded for the 50ms budget: only selective trigrams are consulted (the
    ultra-common ones are skipped), their posting lists are walked
    shortest-first up to a hard scan ceiling, and edit distance is verified on
    only the best-overlapping candidates."""
    idx = _trigram_index
    if idx is None or len(word) < _TRIGRAM_MIN_LEN:
        return []
    grams = [
        g for g in _trigrams(word) if 0 < len(idx.get(g, ())) <= _TRIGRAM_SKIP_POSTING
    ]
    grams.sort(key=lambda g: len(idx[g]))  # most selective first
    counts = {}
    scanned = 0
    for g in grams:
        posting = idx[g]
        if scanned + len(posting) > _TRIGRAM_MAX_SCAN:
            break
        scanned += len(posting)
        for w in posting:
            counts[w] = counts.get(w, 0) + 1
        if deadline is not None and time.monotonic() > deadline:
            break
    if not counts or (deadline is not None and time.monotonic() > deadline):
        return []
    ranked = sorted(counts, key=lambda w: counts[w], reverse=True)[:_TRIGRAM_MAX_VERIFY]
    best_d = 3
    best = []
    for w in ranked:
        if w == word:
            continue
        d = _edit_distance_le2(word, w)
        if d < best_d:
            best_d = d
            best = [w]
        elif d == best_d and d <= 2:
            best.append(w)
    return best if best_d <= 2 else []


def _best_correction(word, vocab, deadline=None, freq_ratio=None):
    """Best in-vocab correction for `word`, or None. Frequency breaks ties.

    Distance-1 first, then distance-2 if the time budget allows: short words
    (<= _DIST2_MAX_LEN) enumerate their full edit-2 neighborhood; longer words
    use the trigram index instead (see _trigram_dist2_candidates), which keeps
    long-word correction like "fotosynthesis" -> "photosynthesis" inside the
    budget an exhaustive enumeration would blow.

    If `word` is itself in `vocab`, it's left alone UNLESS `freq_ratio` is
    given: then a same-or-lower-distance candidate must be at least
    `freq_ratio` times more common than `word` before it "corrects" an
    already-valid word. This is what lets a typo that snuck into the vocab
    (e.g. a misspelled ZIM title, seen a handful of times) get corrected to
    the far more common correct spelling, while a genuinely common word
    (whose count dwarfs any near-miss) is never touched."""
    if not word:
        return None
    own_count = vocab.get(word)
    if own_count is not None and (freq_ratio is None or own_count > _DYM_TYPO_MAX_COUNT):
        return None

    def _pick(cands):
        if not cands:
            return None
        # A letter put back before a letter taken away: a dropped letter is the
        # usual slip, so "watr" is "water" even where "war" is commoner.
        best = max(cands, key=lambda w: (len(w) >= len(word), vocab[w]))
        if own_count is None or vocab[best] >= freq_ratio * own_count:
            return best
        return None

    cands = [w for w in _edits1(word) if w in vocab and w != word]
    picked = _pick(cands)
    if picked:
        return picked
    # A word the library knows is mended by one slip at most (a swapped or
    # wrong letter, "einstien"), never two: two edits from a real word is
    # another real word ("water" and "war"), not a typo of it.
    if own_count is not None:
        return None
    if deadline is None or time.monotonic() <= deadline:
        if len(word) <= _DIST2_MAX_LEN:
            cands2 = set()
            for e1 in _edits1(word):
                for e2 in _edits1(e1):
                    if e2 in vocab and e2 != word:
                        cands2.add(e2)
            return _pick(cands2)
        # Long word: trigram index returns only the closest (<=2) vocab words,
        # so _pick's frequency tie-break chooses among equally-near candidates.
        return _pick(_trigram_dist2_candidates(word, deadline))
    return None


def _did_you_mean(query_str, vocab, deadline, found=frozenset()):
    """Correct misspelled words in `query_str` against `vocab`.

    Returns the whole query with corrections swapped in, or None if nothing
    was corrected (or the differences are only case). Bails silently if the
    time budget is exceeded mid-correction.

    Only the words searched for are corrected: OR, an exclusion (-word) and
    a filter (lang:fr) stay as typed, and so do the quotes of a phrase, so
    the suggestion is the same search with its spelling mended. A word in
    ``found`` (a word of a title the search returned) matched something, so
    it is not a misspelling and stays as typed."""
    if not vocab or not query_str:
        return None
    searched = set()
    for start, end in _query.word_spans(query_str):
        searched.update(range(start, end))
    parts = _query_token_re.split(query_str)
    corrected_any = False
    out = []
    at = 0
    for i, part in enumerate(parts):
        here, at = at, at + len(part)
        if i % 2 == 0 or here not in searched:  # a gap, or an operator's word
            out.append(part)
            continue
        if not part.isascii():
            # Token carries non-ASCII word chars (accents, Cyrillic, CJK).
            # Folding it and correcting risks inventing a hybrid, so keep it
            # verbatim — never mangle. (Tokenization already keeps such runs
            # whole, e.g. "café" is one token, not "caf" + "é".)
            out.append(part)
            continue
        folded = _ascii_fold(part)
        if len(folded) >= _VOCAB_MIN_WORD_LEN and folded not in STOP_WORDS and folded not in found:
            if time.monotonic() > deadline:
                return None
            # freq_ratio lets an in-vocab word still be corrected when a much
            # more common candidate exists (see _best_correction docstring).
            corr = _best_correction(folded, vocab, deadline, freq_ratio=_DYM_FREQ_RATIO)
            if corr and corr != folded:
                out.append(corr)
                corrected_any = True
                continue
        out.append(part)
    if not corrected_any:
        return None
    suggestion = "".join(out)
    if suggestion.strip().lower() == query_str.strip().lower():
        return None
    return suggestion


def _titles_answer_query(results, query_str):
    """Whether a result's title holds every word searched for: the query is already answered, so no spelling is in doubt."""
    words = {
        _ascii_fold(query_str[a:b]).lower() for a, b in _query.word_spans(query_str)
    } - STOP_WORDS
    if not words:
        return False
    return any(
        all(w in _ascii_fold(r["title"]).lower() for w in words) for r in results
    )


def _maybe_did_you_mean(query_str, results=()):
    """Compute a spelling suggestion for a sparse query, or None. Fail-soft."""
    if not query_str or not query_str.strip():
        return None
    try:
        vocab = _ensure_vocab()
        if not vocab:  # None (still building) or empty (fail-soft) → no suggestion
            return None
        deadline = time.monotonic() + _DYM_BUDGET_S
        found = {w for r in results for w in _word_split_re.split(_ascii_fold(r["title"])) if w}
        return _did_you_mean(query_str, vocab, deadline, found)
    except Exception as e:
        log.debug("did_you_mean failed for %s: %s", loggable(repr(query_str)), loggable(e))
        return None


_PLACES_PER_MAP = 8


# Kiwix's maps2zim writes one page per place under search/<Name>, a meta
# refresh onto the map at the place. The dice read the place out of it.
_MAPS2ZIM_POS_RE = re.compile(
    r"#lat=(-?\d+(?:\.\d+)?)&lon=(-?\d+(?:\.\d+)?)(?:&zoom=(\d+))?"
)
_RANDOM_MAP_TRIES = 60


def _map_home_view(name):
    """Where the map ``name`` opens when no position is remembered:
    ``{lat, lng, zoom}`` over its settlements (StreetZim's place index), or
    None for a map without one, which then opens where it opens itself."""
    from zimi import mapsearch

    entry = _srv.zim_record(name)
    if not entry or entry.get("kind") != "map" or not _srv.zim_allowed(name):
        return None
    try:
        archive, lock = _get_fts_archive(name)
    except Exception:
        return None
    if archive is None or lock is None:
        return None
    with lock:
        if not mapsearch.has_place_index(archive):
            return None
        return mapsearch.home_view(archive)


def _random_map_place(name, notable=False):
    """Somewhere on the map ``name``, for the dice: ``{zim, path, title, pos}``
    with the map's own page and a ``map=z/lat/lng`` hash, or None when the
    map has no place Zimi can find. StreetZim maps carry a place index;
    Kiwix's carry a page per place, 97 of every 100 entries on Samoa, so a
    few random draws find one."""
    from zimi import mapsearch

    entry = _srv.zim_record(name)
    # A map this request may not read is one it cannot roll on either: the
    # pooled archive behind this has no gate of its own (the route's does not
    # reach get_archive on the map branch).
    if (
        not entry
        or entry.get("kind") != "map"
        or not entry.get("main_path")
        or not _srv.zim_allowed(name)
    ):
        return None
    try:
        archive, lock = _get_fts_archive(name)
    except Exception as e:
        log.debug("random place: no archive for %s: %s", loggable(name), loggable(e))
        return None
    if archive is None or lock is None:
        return None
    with lock:
        place = None
        if mapsearch.has_place_index(archive):
            mapsearch.warm_notable(archive, lock)
            found = mapsearch.random_place(archive, notable=notable, build_notable=False)
            if found:
                place = (found["name"], found["zoom"], found["lat"], found["lng"])
        else:
            for _ in range(_RANDOM_MAP_TRIES):
                try:
                    e = archive.get_random_entry()
                    if not e.path.startswith("search/") or e.is_redirect:
                        continue
                    html = bytes(e.get_item().content).decode("utf-8", "replace")
                except Exception:
                    continue
                m = _MAPS2ZIM_POS_RE.search(html)
                if m:
                    place = (
                        e.title or e.path[7:],
                        int(m.group(3) or 10),
                        float(m.group(1)),
                        float(m.group(2)),
                    )
                    break
    if not place:
        return None
    title, zoom, lat, lng = place
    return {
        "zim": name,
        "path": entry["main_path"],
        "title": title,
        "pos": f"map={zoom}/{lat}/{lng}",
    }


def _kiwix_places(archive, query_str, limit):
    """Places on a maps2zim map: its search/<Place> pages are titled entries,
    so the title index finds them and the page says where they are."""
    found = []
    for hit in suggest_search_zim(archive, query_str, limit=limit * 3):
        path = hit.get("path") or ""
        if not path.startswith("search/"):
            continue
        try:
            html = bytes(archive.get_entry_by_path(path).get_item().content).decode(
                "utf-8", "replace"
            )
        except Exception:
            continue
        m = _MAPS2ZIM_POS_RE.search(html)
        if not m:
            continue
        found.append(
            {
                "name": hit.get("title") or path[7:],
                "type": "place",
                "sub": "",
                "lat": float(m.group(1)),
                "lng": float(m.group(2)),
                "locality": "",
                "zoom": int(m.group(3) or 10),
            }
        )
        if len(found) >= limit:
            break
    return found


def find_places(query_str, limit=_PLACES_PER_MAP, near_at=None):
    """Places matching ``query_str`` on every installed map: the one box of
    Zimi Maps. One group per map that answered, StreetZim's from their place
    index, Kiwix's from their place pages. Same shape as ``search_all``'s
    ``places``."""
    from zimi import mapplaces as _mapplaces
    from zimi import mapsearch

    q = (query_str or "").strip()
    if not q:
        return []
    parsed = _query.parse_query(q)
    if not parsed["plain"]:
        near = near_places(parsed, near_at)
        if near is not None:
            return near["places"]
    groups = []
    for z in _srv._zim_list_cache or []:
        name = z.get("name")
        if z.get("kind") != "map" or not name or not _srv.zim_allowed(name):
            continue
        try:
            archive, lock = _get_fts_archive(name)
            if archive is None or lock is None:
                continue
            with lock:
                if z.get("map_search") and mapsearch.has_place_index(archive):
                    found = mapsearch.search_places(archive, q, limit=limit)
                else:
                    found = _kiwix_places(archive, q, limit)
            if not z.get("map_search"):
                found = _with_towns(found, _mapplaces.search(name, q, limit), limit)
        except Exception as e:
            log.debug("place search failed on %s: %s", name, e)
            continue
        if found:
            groups.append(
                {
                    "zim": name,
                    "title": z.get("title") or name,
                    "main_path": z.get("main_path") or "",
                    "places": found,
                }
            )
    return groups


def suggest_places(query_str, limit=8):
    """Autocomplete for a place being typed ("Spri", "Springfield, IL"): the
    towns of the installed Kiwix maps, each as the ``label`` it is offered by
    ("Springfield, Illinois, United States") and the ``token`` picking it puts
    after near: ('"Springfield, Illinois"'), the largest first. The same town
    on two maps is one. [] until a map's towns are read."""
    from zimi import mapplaces as _mapplaces

    q = (query_str or "").strip()
    if not q:
        return []
    found = []
    for z in _srv._zim_list_cache or []:
        name = z.get("name")
        if not (_mapplaces.is_kiwix_map(z) and name and _srv.zim_allowed(name)):
            continue
        for p in _mapplaces.suggest(name, q, limit):
            if not any(p["label"] == f["label"] and _same_place(p, f) for f in found):
                found.append(p)
    found.sort(key=lambda p: -p["score"])
    return [
        {
            k: p[k]
            for k in ("label", "token", "name", "region", "country", "local", "lat", "lng", "zoom")
            if p.get(k) not in (None, "")
        }
        for p in found[:limit]
    ]


def _with_towns(pages, towns, limit):
    """A Kiwix map's place pages, then the towns read from its tiles that are
    not one of those pages: a page and a town of one name within about ten
    kilometres are the same place."""
    out = list(pages)
    for t in towns:
        if any(p["name"].lower() == t["name"].lower() and _same_place(p, t) for p in out):
            continue
        out.append(t)
    return out[:limit]


def _same_place(a, b):
    """Two places close enough to be one (``_SAME_PLACE_DEGREES`` apart or less, each way)."""
    return abs(a["lat"] - b["lat"]) < _SAME_PLACE_DEGREES and abs(a["lng"] - b["lng"]) < _SAME_PLACE_DEGREES


# How close a place page and a town of the same name must be to be one place.
_SAME_PLACE_DEGREES = 0.1


def _search_places(queries, target_names, parsed=None):
    """One group per searched map with places to ask, best places first:
    a StreetZim's place index, or the towns read from a Kiwix map's tiles
    (zimi.mapplaces). Each of ``queries`` (an operator query's alternatives,
    or the one query) asked, their places merged, each once, and none an
    exclusion in ``parsed`` names."""
    from zimi import mapplaces as _mapplaces
    from zimi import mapsearch

    groups = []
    for z in _srv._zim_list_cache or []:
        name = z.get("name")
        # map_search is only ever set on a map.
        if not (z.get("map_search") or z.get("kind") == "map") or name not in target_names:
            continue
        try:
            if z.get("map_search"):
                archive, lock = _get_fts_archive(name)
                if archive is None or lock is None:
                    continue
            elif not _mapplaces.ready(name):
                continue
            found, seen = [], set()
            for q in queries:
                if z.get("map_search"):
                    with lock:
                        got = mapsearch.search_places(
                            archive, q, limit=_PLACES_PER_MAP
                        )
                else:
                    got = _mapplaces.search(name, q, limit=_PLACES_PER_MAP)
                for p in got:
                    key = (p.get("name"), p.get("lat"), p.get("lng"))
                    if key in seen or (parsed and _query.excluded(parsed, p.get("name"))):
                        continue
                    seen.add(key)
                    found.append(p)
            found.sort(key=lambda p: -(p.get("score") or 0))
            found = found[:_PLACES_PER_MAP]
        except Exception as e:
            log.debug("place search failed on %s: %s", name, e)
            continue
        if found:
            groups.append(
                {
                    "zim": name,
                    "title": z.get("title") or name,
                    "main_path": z.get("main_path") or "",
                    "places": found,
                }
            )
    return groups


# An operator query asks each source for this many times the results, so the
# ones its exclusions and phrases remove leave enough behind.
_OPERATOR_OVERFETCH = 2


def _lang_code(code):
    """A language code as the table writes it: two letters where it has them."""
    code = code.strip().lower()
    return _srv._ISO639_3_TO_1.get(code, code)


def _filter_sources(parsed, names):
    """``names`` narrowed by the query's filters: source:/in: keeps the ZIMs
    whose name or title contains the value, lang: those in that language
    (two- or three-letter code; a ZIM in several, "en,fr", is in each);
    either one negated drops them instead. The catalog's lang: is the same
    (_CATALOG_FILTER_TESTS in app.js), over the same table."""
    if not parsed["filters"]:
        return names
    meta = {z["name"]: z for z in (_srv._zim_list_cache or [])}

    def holds(name, f):
        z = meta.get(name, {})
        if f["key"] == "lang":
            want = _lang_code(f["value"])
            return any(
                _lang_code(c) == want for c in (z.get("language") or "").split(",") if c.strip()
            )
        return (
            f["value"] in name.lower() or f["value"] in (z.get("title") or "").lower()
        )

    return [
        n for n in names if all(holds(n, f) != f["negate"] for f in parsed["filters"])
    ]


def _operator_hits(parsed, alts, run, name, limit):
    """One source's results for an operator query: ``run(name, words, n)``
    once per alternative, what the exclusions and phrases rule out removed,
    and the alternatives taken in turn so an OR shows both sides.

    libzim's own query parser treats "-", quotes and OR as plain words
    (every query is all of its words), so they are applied here, to the
    title: the one thing a result shows that both phases can check without
    reading the article."""
    filtering = parsed["exclude"] or any(t["phrase"] for a in alts for t in a)
    fetch = limit * _OPERATOR_OVERFETCH if filtering else limit
    per_alt = []
    for alt in alts:
        got = run(name, _query.term_words(alt), fetch)
        if got is None:  # not asked (its time was up): the source as a whole has not answered
            return None
        per_alt.append(
            [
                r
                for r in got
                if "error" not in r
                and not _query.excluded(parsed, r.get("title", ""))
                and _query.phrases_in(alt, r.get("title", ""))
            ]
        )
    merged, seen = [], set()
    for row in itertools.zip_longest(*per_alt):
        for r in row:
            if r is not None and r["path"] not in seen:
                seen.add(r["path"])
                merged.append(r)
    return merged[:limit]


def _best_score(title, word_sets, rank, entry_count, lang_match):
    """The score by whichever alternative of the query the title fits best."""
    return max(
        _score_result(title, words, rank, entry_count, lang_match=lang_match)
        for words in word_sets
    )


# near:<lat>,<lng>: a position typed, or the browser's (near:here, sent so).
_LATLNG_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


def parse_latlng(text):
    """``(lat, lng)`` from "lat,lng", or None when it is not a position."""
    m = _LATLNG_RE.match(text or "")
    if not m:
        return None
    lat, lng = float(m.group(1)), float(m.group(2))
    return (lat, lng) if -90 <= lat <= 90 and -180 <= lng <= 180 else None


def _named_on(maps, text, qualified_only=False):
    """The places called ``text`` on any of ``maps`` (zimi.mapplaces.named),
    each once: the same place on two maps is one."""
    from zimi import mapplaces as _mapplaces

    seen = []
    for z in maps:
        for p in _mapplaces.named(z["name"], text, qualified_only):
            if not any(_same_place(p, q) for q in seen):
                seen.append(p)
    return seen


def near_places(parsed, at=None):
    """A near: search (Eric, 2026-11-03: "should we also include like radius
    near a location?"): None when the query has no near:, else

        {"places": [groups as _search_places gives them, each place with km],
         "near": {"place", "sub", "lat", "lng", "others", "radius_km", "unit"}
                 or {"place": <as typed>, "found": False}}

    The place is a position (near:37.8,-122), or a name read from the Kiwix
    maps' towns (zimi.mapplaces). Several places of the name: the nearest to
    ``at`` (the person's own place) when given, else the largest, and
    ``others`` says how many were passed over. The other words of the query
    must all be in a place's name. A query without near: never comes here."""
    from zimi import mapplaces as _mapplaces
    from zimi import mapsearch

    f = _query.near_filter(parsed)
    if not f:
        return None
    maps = [
        z
        for z in _srv._zim_list_cache or []
        if _mapplaces.is_kiwix_map(z)
        and z.get("name")
        and _srv.zim_allowed(z["name"])
    ]
    here = parse_latlng(f["value"])
    others = 0
    words = [
        mapsearch.normalize_text(t["text"]) for g in parsed["groups"] for t in g[:1]
    ]
    if here:
        anchor = {"name": f["value"], "sub": "", "lat": here[0], "lng": here[1]}
    else:
        # The words after the place may say where it is ("near:Paris Texas"):
        # read so first, and only a place there takes them; else they are words
        # a name must hold, as they always were.
        seen = []
        if words:
            seen = _named_on(maps, f["value"] + " " + " ".join(words), qualified_only=True)
            if seen:
                words = []
        seen = seen or _named_on(maps, f["value"])
        anchor = _mapplaces.pick(seen, at)
        others = max(len(seen) - 1, 0)
    if not anchor:
        return {"places": [], "near": {"place": f["value"], "found": False}}
    groups = []
    for z in maps:
        found = _mapplaces.near(
            z["name"], anchor["lat"], anchor["lng"], f["radius_km"], words
        )
        if found:
            groups.append(
                {
                    "zim": z["name"],
                    "title": z.get("title") or z["name"],
                    "main_path": z.get("main_path") or "",
                    "places": found,
                    "unit": f["unit"],
                }
            )
    return {
        "places": groups,
        "near": {
            "place": anchor["name"],
            "where": _mapplaces.locality(anchor),
            "sub": anchor["sub"],
            "lat": round(anchor["lat"], 4),
            "lng": round(anchor["lng"], 4),
            "others": others,
            # How one of several was picked: nearest the person, or largest.
            "by": "nearest" if at else "largest",
            "radius_km": f["radius_km"],
            "unit": f["unit"],
            "found": True,
        },
    }


def _with_documents(name, text, limit, results, body):
    """``results`` with the documents of ``name`` that match ``text`` first
    (docindex.search), when it is a collection with its document index read:
    for any other ZIM the answer is ``results`` after a dict lookup."""
    from zimi import docindex

    docs = docindex.search(name, text, limit=limit, body=body)
    if not docs:
        return results
    have = {d["path"] for d in docs}
    return docs + [r for r in (results or []) if r.get("path") not in have][:limit]


def search_all(query_str, limit=5, filter_zim=None, fast=False, near_at=None, ui_lang=None):
    """Search across all ZIM files, a specific one, or a list.

    filter_zim can be None (all), a string (single ZIM), or a list of strings.
    fast=True: title-only search via SuggestionSearcher (~10-50ms), returns partial=True.
    ui_lang: the reader's language ("pt-BR"). Sources in the query's own
    language rank higher; when its words show none ("berlin"), sources in the
    reader's language do. Nothing is left out for its language.

    Returns unified ranked format:
    {
      "results": [{"zim": ..., "path": ..., "title": ..., "snippet": ..., "score": ...}],
      "by_source": {"zim_name": count, ...},
      "total": N,
      "elapsed": seconds,
      "partial": bool  (True when fast=True, False otherwise)
    }

    Searches the smallest and the largest ZIMs first, a few at a time. The full pass has one deadline
    (FTS_PASS_DEADLINE_S); the sources that had not answered by then are
    named in "unfinished" and the rest is the answer. Use fast=True for
    instant title matches, then full FTS for complete results (progressive
    two-phase pattern).
    """
    zims = _srv.content_zims()
    cache_meta = {
        z["name"]: (z.get("entries") if isinstance(z.get("entries"), int) else 0)
        for z in (_srv._zim_list_cache or [])
    }
    cache_lang = {
        z["name"]: z.get("language", "") for z in (_srv._zim_list_cache or [])
    }
    cache_qids = {
        z["name"]: z.get("has_qids", False) for z in (_srv._zim_list_cache or [])
    }

    # The grammar (#94). A plain query takes the path it always took.
    parsed = _query.parse_query(query_str)
    # near: asks for places, not articles: answered from the towns' index.
    if not parsed["plain"]:
        near = near_places(parsed, near_at)
        if near is not None:
            out = {
                "results": [],
                "by_source": {},
                "by_language": {},
                "total": 0,
                "elapsed": 0,
                "partial": fast,
                "near": near["near"],
            }
            if near["places"]:
                out["places"] = near["places"]
            return out
    plan = None if parsed["plain"] else _query.alternatives(parsed)
    # Detect query language for scoring boost
    detected_lang = _srv._detect_query_language(
        _query.term_words(plan[0]) if plan else query_str
    )
    # The language a source is favoured for: the query's own when its words
    # show one, else the reader's.
    boost_lang = detected_lang or _ui_primary(ui_lang)

    # Normalize filter_zim to None or list
    if isinstance(filter_zim, str):
        filter_zim = [filter_zim]
    scoped = bool(filter_zim)
    single_zim = scoped and len(filter_zim) == 1  # single-ZIM: no time limits

    if filter_zim:
        missing = [z for z in filter_zim if z not in zims]
        if missing:
            return {
                "results": [],
                "by_source": {},
                "total": 0,
                "elapsed": 0,
                "partial": fast,
                "error": f"ZIM(s) not found: {', '.join(missing)}",
            }
        # Sort multi-ZIM scopes smallest-first (like global) for speed
        if single_zim:
            target_names = filter_zim
        else:
            target_names = sorted(filter_zim, key=lambda n: cache_meta.get(n, 0))
    else:
        target_names = sorted(zims.keys(), key=lambda n: cache_meta.get(n, 0))

    if plan is not None:
        target_names = _filter_sources(parsed, target_names)
        if not plan or not target_names:
            # Only exclusions or filters: nothing asked for, nothing found.
            return {
                "results": [],
                "by_source": {},
                "by_language": {},
                "total": 0,
                "elapsed": 0,
                "partial": fast,
            }

    def _words(q, cleaned_q):
        return [
            w.lower() for w in cleaned_q.split() if w.lower() not in STOP_WORDS
        ] or [w.lower() for w in q.split()]

    # Clean query for Xapian: "how to purify water" asks for "purify water".
    # (A search scoped to one ZIM used to send the raw words, so a question
    # found nothing there while the same question across the library did.)
    cleaned = _clean_query(query_str)
    index_query = _index_query(query_str, cleaned)
    if plan:
        word_sets = [_words(w, _clean_query(w)) for w in map(_query.term_words, plan)]
    else:
        word_sets = [_words(query_str, cleaned)]

    client_left = False  # the full pass's client went before it finished
    unfinished = []  # sources the full pass stopped waiting for at its deadline
    raw_results = []
    by_source = {}
    timings = []
    search_start = time.time()

    if fast:
        # ── Fast path: title-only via SuggestionSearcher ──
        q_lower = query_str.lower().strip()
        thread_results = {}  # {name: [results]}

        def _quick(name, text, lim):
            # Try SQLite title index first (instant, <10ms)
            idx_results = _title_index_search(name, text, limit=lim)
            if idx_results is None:
                # Fallback: SuggestionSearcher (slow for large ZIMs on spinning disk)
                archive, lock = _get_suggest_archive(name)
                if archive is None or lock is None:
                    return None
                with lock:
                    idx_results = suggest_search_zim(archive, text, limit=lim)
            # A document collection's titles live in its listing (#142).
            return _with_documents(name, text, lim, idx_results, body=False)

        def _search_one_zim(name):
            try:
                if plan:
                    thread_results[name] = _operator_hits(
                        parsed, plan, lambda *a: _quick(*a) or [], name, limit
                    )
                    return
                cached_suggest = _suggest_cache_get(q_lower, name)
                if cached_suggest is not None:
                    thread_results[name] = cached_suggest
                    return
                results = _quick(name, query_str, limit)
                if results is None:
                    return
                from zimi import docindex

                if docindex.settled(name):  # not an answer short of its documents
                    _suggest_cache_put(q_lower, name, results)
                thread_results[name] = results
            except Exception as e:
                log.debug(
                    "Suggest search failed for %s query %s: %s", loggable(name), loggable(repr(query_str)), loggable(e)
                )

        if len(target_names) == 1:
            _search_one_zim(target_names[0])
        else:
            threads = [
                threading.Thread(target=_search_one_zim, args=(n,), daemon=True)
                for n in target_names
            ]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

        for name, results in thread_results.items():
            valid = _shelf_games_only(name, [r for r in results if not _junk_re.search(r.get("path", ""))])
            if valid:
                entry_count = cache_meta.get(name, 1)
                for rank, r in enumerate(valid):
                    lm = _speaks(cache_lang.get(name), boost_lang)
                    score = _best_score(r["title"], word_sets, rank, entry_count, lm)
                    raw_results.append(
                        {
                            "zim": name,
                            "path": r["path"],
                            "title": r["title"],
                            "snippet": "",
                            "score": round(score, 1),
                            "language": cache_lang.get(name, ""),
                            "has_qids": cache_qids.get(name, False),
                            "category": _zim_category(name),
                        }
                    )
                by_source[name] = len(valid)
    else:
        # ── Full path: Xapian FTS — search every ZIM in parallel ──
        fts_results = {}  # {name: (results_list, dt)}
        # Set when the client left or this search stops waiting: the ZIMs still queued then never start.
        gave_up = getattr(_search_ctx, "cancel", None) or threading.Event()
        # One deadline for the whole pass: a limit per source adds up to no limit at all on a large library.
        deadline = time.monotonic() + FTS_PASS_DEADLINE_S

        def _full(name, text, lim, exact_title):
            archive, lock = _get_fts_archive(name)
            if archive is None or lock is None:
                return None
            # An archive that cannot say (older libzim, a test double) is
            # asked the old way: the full-text search, which fails soft.
            if getattr(archive, "has_fulltext_index", True):
                with lock:
                    results = fts_search_zim(archive, text, lim, gave_up, deadline)
                if results is None:
                    return None
            else:
                # No Xapian index to ask (Kiwix's map ZIMs ship _ftindex:no,
                # so do some small captures). Titles are still there, and
                # the title index is how suggest already finds them; the
                # search bar was returning nothing for the same words.
                results = _title_index_search(name, text, limit=lim)
                if results is None:
                    with lock:
                        results = suggest_search_zim(archive, text, limit=lim)
            # Xapian ranks by term weight, and can put "List of things
            # named after X" above X or past the limit altogether. The
            # entry titled exactly as asked leads its source.
            exact = _title_index_exact(name, exact_title)
            if exact:
                have = {r.get("path") for r in exact}
                results = exact + [
                    r for r in (results or []) if r.get("path") not in have
                ]
            # A document collection's PDFs, by their titles and their text.
            return _with_documents(name, text, lim, results, body=True)

        def _fts_one_zim(name):
            try:
                t0 = time.time()
                if plan:
                    results = _operator_hits(
                        parsed,
                        plan,
                        lambda n, text, lim: _full(
                            n, _clean_query(text), lim, text
                        ),
                        name,
                        limit,
                    )
                    if results is None:
                        return
                else:
                    results = _full(name, index_query, limit, query_str)
                    if results is None:
                        return
                    # One source asked for by name, and the cleaned words found
                    # nothing: the words as typed may be a title of function
                    # words ("The Who"). Only here, so a library-wide search
                    # that finds nothing costs what it always did.
                    if not results and single_zim and cleaned != query_str:
                        results = _full(name, query_str, limit, query_str) or results
                dt = time.time() - t0
                fts_results[name] = (results, dt)
            except Exception as e:
                log.debug("FTS search failed for %s query %r: %s", name, cleaned, e)
                pass

        # One worker a slot, reading the clock before each source: libzim holds the GIL, so with a thread per source the one
        # that should have called time did not get to run until every source had finished. One takes the smallest sources,
        # the other the largest (the encyclopedia is worth the most and takes the longest: last in line, a deadline would
        # always cut it). Sources in another language wait in the middle.
        ours = [n for n in target_names if not boost_lang or _speaks(cache_lang.get(n), boost_lang)]
        half = len(ours) // 2
        others = sorted(set(target_names) - set(ours), key=target_names.index)
        waiting = collections.deque(ours[:half] + others + ours[half:])
        answered = set()  # with results or without: a source that has none to give is not unfinished

        def _work(take):
            while time.monotonic() < deadline and not gave_up.is_set():
                try:
                    name = take()
                except IndexError:
                    return
                _fts_one_zim(name)
                if name in fts_results or (time.monotonic() < deadline and not gave_up.is_set()):
                    answered.add(name)

        workers = [
            threading.Thread(target=_work, args=(waiting.pop if k % 2 else waiting.popleft,), daemon=True)
            for k in range(min(FTS_MAX_CONCURRENT, len(target_names)))
        ]
        for t in workers:
            t.start()
        for t in workers:
            t.join(timeout=max(0.0, deadline - time.monotonic()))
        client_left = gave_up.is_set()
        gave_up.set()  # the sources still queued never start
        # A source still in libzim writes its answer later; this pass has
        # stopped listening, so it reads what had come back by now.
        # (Who has answered is read first: one that answers between the two reads is then in the results or named.)
        had_answered = set(answered)
        finished = dict(fts_results)
        unfinished = sorted(set(target_names) - had_answered - set(finished))

        for name, (results, dt) in finished.items():
            if dt > 0.3:
                timings.append(f"{name}={dt:.1f}s")
            valid = _shelf_games_only(
                name,
                [r for r in results if "error" not in r and not _junk_re.search(r.get("path", ""))],
            )
            if valid:
                entry_count = cache_meta.get(name, 1)
                for rank, r in enumerate(valid):
                    lm = _speaks(cache_lang.get(name), boost_lang)
                    score = _best_score(r["title"], word_sets, rank, entry_count, lm)
                    raw_results.append(
                        {
                            "zim": name,
                            "path": r["path"],
                            "title": r["title"],
                            "snippet": r.get("snippet", ""),
                            "score": round(score, 1),
                            "language": cache_lang.get(name, ""),
                            "has_qids": cache_qids.get(name, False),
                            "category": _zim_category(name),
                        }
                    )
                by_source[name] = len(valid)

    if timings:
        log.info("  slow zims: %s", ", ".join(timings))

    # Sort by score descending
    raw_results.sort(key=lambda r: r["score"], reverse=True)

    # Deduplicate by title (keep highest-scored)
    deduped = _dedup_results_by_title(raw_results)

    # Build by_language counts from result ZIM names
    cache_lang = {
        z["name"]: z.get("language", "") for z in (_srv._zim_list_cache or [])
    }
    by_language = {}
    for r in deduped:
        lang = cache_lang.get(r["zim"], "")
        if lang:
            by_language[lang] = by_language.get(lang, 0) + 1

    elapsed = round(time.time() - search_start, 2)
    result = {
        "results": deduped,
        "by_source": by_source,
        "by_language": by_language,
        "total": len(deduped),
        "elapsed": elapsed,
        "partial": fast,
    }
    if client_left:
        result["cancelled"] = True  # some ZIMs never ran: not an answer to keep
    if unfinished:
        result["unfinished"] = unfinished  # the answer is partial: these had not answered by the deadline
    if detected_lang:
        result["detected_language"] = detected_lang
    # Places on the installed maps that carry a place index (StreetZim). Not
    # mixed into the article ranking: a place is a different kind of answer,
    # shown as its own group with the map to open and where to fly. Full path
    # only; the fast path is the keystroke path and reads no shards.
    if not fast:
        queries = [_query.term_words(a) for a in plan] if plan else [query_str]
        places = _search_places(queries, target_names, parsed if plan else None)
        if places:
            result["places"] = places
    # An OR too long for the searches' budget: the alternatives left out, for
    # the query's chip to say so rather than list them as searched.
    skipped = _query.unsearched(parsed, plan) if plan else []
    if skipped:
        result["unsearched"] = [t["text"] for t in skipped]
    # "Did you mean" — only on the full path (the fast path is a partial,
    # progressive pass), and only when results are sparse. Additive field.
    # Suppressed for restricted (allowlisted) sessions: the vocab is built
    # globally from every ZIM's title index, so a correction could surface a
    # title-word that only appears in a ZIM outside the user's allowlist — a
    # small but real cross-allowlist leak. Admin/anonymous/all-access
    # (current_allow() is None) keep the feature.
    if (
        not fast
        and len(deduped) < _DYM_MIN_RESULTS
        and _srv.current_allow() is None
        and not _titles_answer_query(deduped, query_str)
    ):
        suggestion = _maybe_did_you_mean(query_str, deduped)
        if suggestion:
            result["did_you_mean"] = suggestion
    return result


def read_unglued(zim_name, path, read):
    """``read(path)``, and when that finds nothing and the path begins with
    "<zim>/", ``read`` of the path without it: unglue_zim_path's rule (the
    ZIM's own entry wins) for readers that go through a page cache rather
    than an archive, such as the apps' question and post readers."""
    got = read(path)
    prefix = f"{zim_name}/"
    if got is None and path.startswith(prefix):
        got = read(path[len(prefix) :])
    return got


def unglue_zim_path(archive, zim_name, path):
    """``path``, with a redundant "<zim>/" prefix removed only if it is one.

    MCP prints a result as "zim" and "path" separately now, but an agent that
    saw the older glued form, or that builds the string itself, still sends
    "wikipedia/A/Whale" as the path. Without this, read() answers "not found"
    for an article that plainly exists (openzim/Zimi#54, reported with the fix
    by TwoRobotsinaTrenchcoat).

    The archive is asked FIRST. A ZIM is free to contain an entry whose own
    path begins with the ZIM's name, and stripping unconditionally would make
    that entry permanently unreachable to answer a question nobody asked. The
    cost of asking is one lookup, and only on paths that carry the prefix.

    Any exception from that lookup means "not there", deliberately: libzim
    raises KeyError for a missing entry, but this runs on a string that came
    from outside the process and deciding what to do with it must not be the
    thing that fails.
    """
    prefix = f"{zim_name}/"
    if not path.startswith(prefix):
        return path
    try:
        archive.get_entry_by_path(path)
    except Exception:
        return path[len(prefix) :]
    return path


def _article_entry(zim_name, article_path):
    """(archive, path, entry, item) for an article of an installed ZIM.

    The path an agent sends is forgiven twice: a "<zim>/" glued in front
    (openzim/Zimi#54), and a single-page doc's "index#anchor" (devdocs),
    which is the entry "index". Raises KeyError when there is no such
    entry. The caller holds the lock and has checked the ZIM is installed."""
    archive = _srv.get_archive(zim_name) or _srv.open_archive(
        _srv.get_zim_files()[zim_name]
    )
    article_path = unglue_zim_path(archive, zim_name, article_path)
    try:
        entry = archive.get_entry_by_path(article_path)
    except KeyError:
        base_path, fragment = _srv.split_entry_fragment(article_path)
        if not fragment:
            raise
        entry = archive.get_entry_by_path(base_path)
    return archive, article_path, entry, entry.get_item()


def read_article(zim_name, article_path, max_length=None):
    """Read a specific article from a ZIM file. Returns plain text. Handles HTML and PDF."""
    if max_length is None:
        max_length = _srv.MAX_CONTENT_LENGTH
    zims = _srv.get_zim_files()
    if zim_name not in zims:
        return {"error": f"ZIM '{zim_name}' not found. Available: {list(zims.keys())}"}

    try:
        archive, article_path, entry, item = _article_entry(zim_name, article_path)
        raw = bytes(item.content)

        title = entry.title
        if item.mimetype == "application/pdf":
            # Extract text from embedded PDF
            plain = extract_pdf_text(raw, max_length=max_length)
            # Try to find a better title from the catalog
            catalog = parse_catalog(archive)
            if catalog:
                for doc in catalog:
                    fps = doc.get("fp", [])
                    if any(article_path.endswith(fp) for fp in fps):
                        title = doc.get("ti", title)
                        break
        else:
            content = raw.decode("UTF-8", errors="replace")
            plain = strip_html(content)

        truncated = len(plain) > max_length
        return {
            "zim": zim_name,
            "path": article_path,
            "title": title,
            "content": plain[:max_length],
            "truncated": truncated,
            "full_length": len(plain),
            "mimetype": item.mimetype,
        }
    except KeyError:
        return {"error": f"Article '{article_path}' not found in {zim_name}"}


# ---------------------------------------------------------------------------
# An article as Markdown, in sections (the MCP read and read_section tools)
# ---------------------------------------------------------------------------
# A read is usually followed by a read_section of the same page, so the last
# few pages stay parsed: a long article is parsed once, not once per call.
_MD_CACHE = {}
_MD_CACHE_MAX = 8
_md_cache_lock = threading.Lock()


def _question_doc(q):
    """A Stack Exchange question as a Document: the question is the intro,
    each answer a section, the accepted one first (exchange's order)."""
    from zimi import htmlmd

    facts = [f"{q['votes']} votes"]
    if q.get("author"):
        facts.append(f"asked by {q['author']}")
    if q.get("tags"):
        facts.append("tags: " + ", ".join(q["tags"]))
    parts = [(1, "", " · ".join(facts)), (1, "", htmlmd.to_markdown(q["body"]).text())]
    for i, a in enumerate(q.get("answers") or [], 1):
        head = f"Answer {i}: {a['score']} points"
        if a.get("accepted"):
            head += ", accepted"
        if a.get("author"):
            head += f", by {a['author']}"
        parts.append((2, head, htmlmd.to_markdown(a["body"]).text()))
    return htmlmd.from_blocks(q["title"], parts)


# mwoffliner writes a redirect that lands inside another page ("Giant ant" is
# Ant's "In culture") as a tiny page with a meta refresh, not a ZIM redirect.
_REFRESH_RE = re.compile(
    r"""<meta\s[^>]*http-equiv=["']?refresh["']?[^>]*content=["']?\d*\s*;\s*url=['"]?([^'">]+)""",
    re.I,
)
_REFRESH_PAGE_MAX = 2048
_REFRESH_HOPS = 3


def refresh_target(html, path):
    """(path, fragment) a meta-refresh stub sends its reader to, or None.
    Only a small page counts: a real page with a refresh tag is a page."""
    if len(html) > _REFRESH_PAGE_MAX:
        return None
    m = _REFRESH_RE.search(html)
    if not m:
        return None
    url = m.group(1).strip()
    if url.startswith(("http:", "https:", "//", "#")):
        return None
    import posixpath
    from urllib.parse import unquote

    target, _, fragment = url.partition("#")
    target = posixpath.normpath(posixpath.join(posixpath.dirname(path), unquote(target)))
    return target.lstrip("/"), unquote(fragment)


def article_markdown(zim_name, path, references=False):
    """An article as an htmlmd.Document, in its sections.

    Returns {"zim", "path", "title", "doc", "section"}, or {"error":
    "unknown_zim" | "not_found" | "not_text"}. ``path`` comes back as the
    entry the page really is (a redirect followed, or a refresh stub's
    target), so a read_section after a read finds the same page; ``section``
    is the anchor a stub pointed into, else "". The caller holds _zim_lock."""
    from zimi import exchange, htmlmd

    zims = _srv.get_zim_files()
    if zim_name not in zims:
        return {"error": "unknown_zim"}
    try:
        archive, path, entry, item = _article_entry(zim_name, path)
    except KeyError:
        return {"error": "not_found"}
    section = ""
    for _hop in range(_REFRESH_HOPS):
        if entry.is_redirect:
            path = item.path
            entry = archive.get_entry_by_path(path)
        if item.size > _REFRESH_PAGE_MAX or "html" not in (item.mimetype or ""):
            break
        hop = refresh_target(bytes(item.content).decode("UTF-8", "replace"), path)
        if hop is None:
            break
        try:
            entry = archive.get_entry_by_path(hop[0])
        except KeyError:
            break
        path, section, item = hop[0], hop[1], entry.get_item()
    key = (zims[zim_name], path, bool(references))
    with _md_cache_lock:
        got = _MD_CACHE.get(key)
    if got is not None:
        return dict(got, section=section)
    mime = item.mimetype or ""
    raw = bytes(item.content)
    title = entry.title or path
    if mime == "application/pdf":
        text = extract_pdf_text(raw, max_length=CHUNK_MAX_TEXT)
        paras = (b.strip() for b in text.split("\n\n"))
        doc = htmlmd.from_blocks(title, [(1, "", p) for p in paras if p])
    elif mime.startswith(("text/html", "application/xhtml")):
        html = raw.decode("UTF-8", errors="replace")
        q = (
            exchange.question_from_page(html, path, zim_name)
            if path.startswith("questions/")
            else None
        )
        doc = _question_doc(q) if q else htmlmd.to_markdown(html, title, references)
    elif mime.startswith("text/"):
        text = raw.decode("UTF-8", errors="replace")
        doc = htmlmd.from_blocks(title, [(1, "", text)])
    else:
        return {"error": "not_text", "mimetype": mime}
    got = {"zim": zim_name, "path": path, "title": doc.title or title, "doc": doc}
    with _md_cache_lock:
        if len(_MD_CACHE) >= _MD_CACHE_MAX:
            _MD_CACHE.pop(next(iter(_MD_CACHE)))
        _MD_CACHE[key] = got
    return dict(got, section=section)


# ---------------------------------------------------------------------------
# RAG chunking (GET /chunks + MCP get_chunks)
# ---------------------------------------------------------------------------
# Deterministic, embedding-free chunking so RAG clients can build their own
# vector stores against a stable ID space. No embeddings live in this repo
# (audit rule); we only slice text and hash it. Same ZIM + same params → byte
# identical IDs on every server, and a ZIM update flips content_rev so every
# derived chunk ID changes — cache invalidation for free.

CHUNK_SIZE_MIN = 200
CHUNK_SIZE_MAX = 4000
CHUNK_SIZE_DEFAULT = 1200
CHUNK_OVERLAP_DEFAULT = 120
# Ceiling on the stripped text a single /chunks request will process. This
# bounds per-request amplification the same way READ_MAX_LENGTH does for /read:
# without it a multi-MB zimgit PDF would drive a full-text allocation plus a
# giant chunk-array JSON on one call. 500k chars is ~100 chunks at defaults —
# far larger than virtually any real encyclopedia article, so genuine content
# is never truncated; only pathological inputs get capped.
CHUNK_MAX_TEXT = 500_000
_CONTENT_REV_LEN = 12  # sha256(stripped_text) prefix
_CHUNK_ID_LEN = 16  # sha256(id components) prefix
_CHUNK_SEP = "\n\n"  # paragraph joiner in the canonical stripped text

# Block-level boundaries whose *closing* tag (or <br>) ends a paragraph. Split
# the raw HTML on these first, then strip each piece, so paragraph structure
# survives strip_html's whitespace collapse.
_BLOCK_BOUNDARY_RE = re.compile(
    r"(?i)</(?:p|div|li|h[1-6]|section|article|blockquote|tr|pre|figcaption|dd|dt)>"
    r"|<br\s*/?>"
)


def _paragraphs_from_html(html_text, max_chars=None):
    """Split HTML into stripped, non-empty paragraph strings on block boundaries.

    `max_chars`: stop once the paragraphs hold that much, so a caller that
    wants an article's opening does not strip all of a very long one."""
    out, held = [], 0
    for part in _BLOCK_BOUNDARY_RE.split(html_text):
        t = strip_html(part)
        if t:
            out.append(t)
            held += len(t)
            if max_chars is not None and held > max_chars:
                break
    return out


def _split_span(text, start, end, size):
    """Split [start, end) into spans each <= size chars, breaking at spaces.

    Used to hard-split a single oversize paragraph. Falls back to a mid-word cut
    only when a window contains no space at all.
    """
    spans = []
    s = start
    while end - s > size:
        brk = text.rfind(" ", s, s + size + 1)
        if brk <= s:
            brk = s + size  # no space in window — hard cut
        spans.append((s, brk))
        s = brk
        while s < end and text[s] == " ":
            s += 1
    if s < end:
        spans.append((s, end))
    return spans


def chunk_article(
    zim_name, path, size=CHUNK_SIZE_DEFAULT, overlap=CHUNK_OVERLAP_DEFAULT
):
    """Chunk an article's stripped text into deterministic, RAG-ready segments.

    Paragraph-aware: pack block paragraphs up to `size` chars, hard-splitting any
    oversize paragraph at word boundaries; each chunk after the first is prefixed
    with the previous chunk's last `overlap` chars. `start`/`end` are char offsets
    into the canonical stripped text. Clamps params (size 200–4000, overlap
    0–size/2) rather than erroring. Returns {"error": "not_found"} for an unknown
    zim or path so the route can map it to 404.
    """
    if zim_name not in _srv.get_zim_files():
        return {"error": "not_found"}
    try:
        title, mimetype, raw, path = _read_article_raw(zim_name, path)
    except KeyError:
        return {"error": "not_found"}
    return _chunk_raw(zim_name, path, title, mimetype, raw, size, overlap)


def _read_article_raw(zim_name, path):
    """(title, mimetype, bytes, path) of an article. The caller holds the lock
    and has checked the ZIM is installed; KeyError when there is no such entry.
    What follows (_chunk_raw) is bytes and strings: it needs no lock."""
    archive, path, entry, item = _article_entry(zim_name, path)
    return entry.title, item.mimetype, bytes(item.content), path


def _chunk_raw(
    zim_name,
    path,
    title,
    mimetype,
    raw,
    size=CHUNK_SIZE_DEFAULT,
    overlap=CHUNK_OVERLAP_DEFAULT,
    max_text=CHUNK_MAX_TEXT,
):
    """chunk_article's work on an article already read: no libzim, no lock.
    `max_text` caps the stripped text (never above CHUNK_MAX_TEXT): a caller
    after an article's opening passes less, and the rest is never stripped."""
    size = max(CHUNK_SIZE_MIN, min(int(size), CHUNK_SIZE_MAX))
    overlap = max(0, min(int(overlap), size // 2))
    max_text = min(max_text, CHUNK_MAX_TEXT)
    if mimetype == "application/pdf":
        plain = extract_pdf_text(raw, max_length=max_text)
        paragraphs = [p for p in (b.strip() for b in plain.splitlines()) if p]
    else:
        paragraphs = _paragraphs_from_html(
            raw.decode("UTF-8", errors="replace"), max_chars=max_text
        )

    stripped_text = _CHUNK_SEP.join(paragraphs)
    # Cap the canonical text BEFORE hashing so content_rev (and thus chunk IDs)
    # stay deterministic for capped content. If the cut lands mid-paragraph,
    # drop the partial trailing paragraph so chunk offsets align to real breaks.
    truncated = len(stripped_text) > max_text
    if truncated:
        stripped_text = stripped_text[:max_text]
        cut = stripped_text.rfind(_CHUNK_SEP)
        if cut > 0:
            stripped_text = stripped_text[:cut]
        paragraphs = stripped_text.split(_CHUNK_SEP)
    content_rev = _hashlib.sha256(stripped_text.encode("utf-8")).hexdigest()[
        :_CONTENT_REV_LEN
    ]

    # Word-bounded units: each paragraph's span into stripped_text, hard-split if
    # it alone exceeds `size`. Units tile the text (separators fall between them).
    units = []
    pos = 0
    for i, para in enumerate(paragraphs):
        if i > 0:
            pos += len(_CHUNK_SEP)
        units.extend(_split_span(stripped_text, pos, pos + len(para), size))
        pos += len(para)

    # Greedily pack units into chunks bounded by `size` (offsets into stripped_text).
    spans = []
    cur_start = cur_end = None
    for s, e in units:
        if cur_start is None:
            cur_start, cur_end = s, e
        elif e - cur_start <= size:
            cur_end = e
        else:
            spans.append((cur_start, cur_end))
            cur_start, cur_end = s, e
    if cur_start is not None:
        spans.append((cur_start, cur_end))

    chunks = []
    for seq, (start, end) in enumerate(spans):
        core = stripped_text[start:end]
        if seq > 0 and overlap:
            prev_start, prev_end = spans[seq - 1]
            prefix = stripped_text[max(prev_start, prev_end - overlap) : prev_end]
            text = prefix + core
        else:
            text = core
        cid = _hashlib.sha256(
            f"{zim_name}|{path}|{content_rev}|{seq}|{size}|{overlap}".encode("utf-8")
        ).hexdigest()[:_CHUNK_ID_LEN]
        chunks.append({"id": cid, "seq": seq, "start": start, "end": end, "text": text})

    return {
        "zim": zim_name,
        "path": path,
        "title": title,
        "size": size,
        "overlap": overlap,
        "content_rev": content_rev,
        "truncated": truncated,
        "total_chunks": len(chunks),
        "chunks": chunks,
    }


def best_answer_for(q, zim_scope_str, filter_zim, limit, ui_lang=""):
    """The best-answer card for a query: the search's own top hits (the same
    cache a search just filled, so a card asked after its search reads them
    for nothing), their passages, the quote that answers or none.

    Each article is read under _zim_lock on its own, so a search or a page
    open never waits for more than one article; the budget in bestanswer
    bounds how many are read.
    """
    from zimi import bestanswer

    if not bestanswer.worth_asking(q):
        return {"answer": None}  # a keyword search: no reading, no cache entry

    def hits_for(query, fast=False):
        key = _search_cache_key(query, zim_scope_str, limit, fast, ui_lang)
        found, _ = search_cached(
            key,
            lambda: search_all(
                query, limit=limit, filter_zim=filter_zim, fast=fast, ui_lang=ui_lang
            ),
        )
        return found.get("results", [])

    def compute():
        started = time.time()  # the budget covers everything the card does
        hits = list(hits_for(q))  # a copy: the search's cached list is not ours
        # A question the search finds little for ("wer hat die Mona Lisa
        # gemalt", "how tall is mount everest": the index wants every word, the
        # verb and the adjective too). Its content words are looked up in the
        # title index (milliseconds, no full-text search, no per-ZIM search lock
        # held for a person who may have gone): runs of consecutive words,
        # longest first, each also as its stems ("purify water" finds "Water
        # purification"). Never once the budget is spent.
        if len(hits) < bestanswer.SPARSE_HITS:
            seen = {(h["zim"], h["path"]) for h in hits}
            for sub in bestanswer.title_queries(q):
                if time.time() - started > bestanswer.BUDGET_SECONDS:
                    break
                for h in hits_for(sub, fast=True):
                    if (h["zim"], h["path"]) not in seen:
                        seen.add((h["zim"], h["path"]))
                        hits.append(h)
                if len(hits) >= bestanswer.MAX_CANDIDATES:
                    break
        kinds = {z["name"]: z.get("kind", "") for z in (_srv._zim_list_cache or [])}

        def read_chunks(zim, path):
            with _srv._zim_lock:  # the read only: stripping is not libzim
                title, mimetype, raw, path = _read_article_raw(zim, path)
            qa = False
            if mimetype == "text/html" and _srv.bundled("exchange"):
                # A Q&A page: the answer is quoted, never the question.
                from zimi import exchange

                answer = exchange.answer_html(raw)
                if answer is not None:
                    raw = answer
                    qa = True
            chunks = _chunk_raw(
                zim,
                path,
                title,
                mimetype,
                raw,
                size=bestanswer.PASSAGE_SIZE,
                overlap=0,
                max_text=bestanswer.PASSAGE_SIZE * bestanswer.MAX_CHUNKS_PER_ARTICLE,
            )["chunks"]
            for c in chunks:
                c["qa"] = qa
            return chunks

        return bestanswer.best_answer(
            q, hits, read_chunks, kinds, started=started
        )

    key = ("best",) + _search_cache_key(q, zim_scope_str, limit, False, ui_lang)
    return bestanswer.cached_best_answer(key, compute)


def get_catalog(zim_name):
    """Get the document catalog for zimgit-style ZIMs (PDF collections with metadata)."""
    zims = _srv.get_zim_files()
    if zim_name not in zims:
        return {"error": f"ZIM '{zim_name}' not found. Available: {list(zims.keys())}"}

    archive = _srv.get_archive(zim_name) or _srv.open_archive(zims[zim_name])
    catalog = parse_catalog(archive)
    if not catalog:
        return {
            "error": f"No catalog (database.js) found in {zim_name} — not a zimgit-style PDF collection"
        }

    docs = []
    for doc in catalog:
        fps = doc.get("fp", [])
        path = f"files/{fps[0]}" if fps else None
        # Cheap size hint: the PDF entry's item.size is metadata (no decompress).
        # Runs under _zim_lock (caller holds it) so touching libzim here is safe.
        size = None
        if path:
            try:
                size = archive.get_entry_by_path(path).get_item().size
            except Exception:
                size = None
        docs.append(
            {
                "title": doc.get("ti", "?"),
                "description": doc.get("dsc", ""),
                "author": doc.get("aut", ""),
                "path": path,
                "size": size,
            }
        )
    return {"zim": zim_name, "documents": docs, "count": len(docs)}


def suggest(query_str, zim_name=None, limit=10):
    """Title-based autocomplete suggestions."""
    zims = _srv.get_zim_files()
    target_names = [zim_name] if zim_name and zim_name in zims else list(zims.keys())
    all_suggestions = {}

    for name in target_names:
        try:
            archive = _srv.get_archive(name) or _srv.open_archive(zims[name])
            ss = SuggestionSearcher(archive)
            suggestion = ss.suggest(query_str)
            count = min(estimated_matches(suggestion), limit)
            results = []
            for s_path in result_paths(suggestion, 0, count):
                try:
                    entry = archive.get_entry_by_path(s_path)
                    results.append({"path": s_path, "title": entry_title(entry)})
                except Exception as e:
                    log.debug("Failed to read suggest entry %s: %s", s_path, e)
                    results.append({"path": s_path, "title": s_path})
            if results:
                all_suggestions[name] = results
        except Exception as e:
            log.warning("Suggest failed for %s: %s", name, e)
            all_suggestions[name] = []

    return all_suggestions


# Content serving helpers also used by handler.py
import random as _random

_factbook_countries_cache = None  # list of (path, title) sorted alphabetically


def _get_factbook_countries(archive):
    """Build sorted list of country pages from World Factbook ZIM. Cached."""
    global _factbook_countries_cache
    if _factbook_countries_cache is not None:
        return _factbook_countries_cache
    countries = []
    # Try common path patterns: "countries/XX.html" or "geos/XX.html"
    for pattern_prefix in ("countries", "geos"):
        for i in range(archive.entry_count):
            try:
                entry = entry_by_id(archive, i)
                p = entry.path
                if (
                    p.startswith(pattern_prefix + "/")
                    and p.endswith(".html")
                    and len(p) == len(pattern_prefix) + 8
                ):  # e.g. "geos/xx.html"
                    countries.append((p, entry.title))
            except Exception as e:
                log.debug("Factbook entry scan error at index %d: %s", i, e)
                continue
        if countries:
            break
    if not countries:
        # Fallback: collect any HTML pages that look like country pages
        for i in range(archive.entry_count):
            try:
                entry = entry_by_id(archive, i)
                p = entry.path
                if (
                    p.endswith(".html")
                    and "/" in p
                    and len(p.split("/")) == 2
                    and not p.startswith("fields/")
                    and p != "index.html"
                    and not p.startswith("print_")
                ):
                    countries.append((p, entry.title))
            except Exception as e:
                log.debug("Factbook fallback entry scan error at index %d: %s", i, e)
                continue
    countries.sort(key=lambda x: x[1])
    _factbook_countries_cache = countries
    log.info("factbook countries: %d entries", len(countries))
    return countries


def random_entry(archive, max_attempts=8, rng=None):
    """Pick a random article using random entry index (fast, no seed lists).

    Primary: pick random indices from the archive's entry range.
    Fallback: SuggestionSearcher with random 2-char prefixes.
    If rng is provided, use it for deterministic picks (daily persistence).
    """
    if rng is None:
        rng = _random
    # Phase 1: Random entry by index (O(1) per attempt, works on all ZIMs)
    total = archive.entry_count
    if total > 0:
        # A capture knows its own pages, so there is nothing to sample for.
        # Without this, a site whose 876 entries hold 2 pages is sampled eight
        # times at random and answers "no articles found" almost always, which
        # took out the Discover card and the agent API's random tool.
        pages = _capture_page_paths(archive)
        if pages:
            for path in rng.sample(sorted(pages), min(len(pages), max_attempts)):
                try:
                    entry = archive.get_entry_by_path(path)
                    title = entry_title(entry)
                    if _meta_title_re.search(title):
                        continue
                    return {"path": entry.path, "title": title}
                except Exception as e:
                    log.debug("Recorded page %s could not be read: %s", path, e)

        for _ in range(max_attempts):
            idx = rng.randint(0, total - 1)
            try:
                entry = entry_by_id(archive, idx)
                if entry.is_redirect:
                    entry = entry.get_redirect_entry()
                item = entry.get_item()
                mt = item.mimetype or ""
                if not mt.startswith("text/html") and mt != "application/pdf":
                    continue
                # Skip non-article entries (metadata, assets, etc.)
                if entry.path.startswith("_") or entry.path.startswith("-/"):
                    continue
                # Skip meta/portal pages — not interesting for "random article"
                title = entry_title(entry)
                if _meta_title_re.search(title):
                    continue
                return {"path": entry.path, "title": title}
            except Exception as e:
                log.debug("Random entry pick failed at index %d: %s", idx, e)
                continue

    # Phase 1b: libzim's own pick among the ZIM's front articles, the pages
    # meant to be read. A capture of 446 entries with ONE page (the CNN front
    # page) is almost never found by eight random indices, and the dice there
    # answered "no articles found" and left the site. Seeded picks skip it:
    # libzim's choice cannot be made deterministic.
    if rng is _random and getattr(archive, "article_count", 0):
        for _ in range(min(3, max_attempts)):
            try:
                entry = archive.get_random_entry()
                if entry.is_redirect:
                    entry = entry.get_redirect_entry()
                mt = entry.get_item().mimetype or ""
                if mt.startswith("text/html") or mt == "application/pdf":
                    return {"path": entry.path, "title": entry_title(entry)}
            except Exception as e:
                log.debug("Random front article failed: %s", e)
                break

    # Phase 2: SuggestionSearcher fallback
    chars = "abcdefghijklmnopqrstuvwxyz"
    for _ in range(max_attempts):
        prefix = rng.choice(chars) + rng.choice(chars)
        try:
            ss = SuggestionSearcher(archive)
            suggestion = ss.suggest(prefix)
            count = estimated_matches(suggestion)
            if count == 0:
                continue
            paths = result_paths(suggestion, 0, min(count, 30))
            result = _pick_html_entry(archive, paths, rng)
            if result:
                return result
        except Exception as e:
            log.debug(
                "SuggestionSearcher random fallback failed for prefix %r: %s", prefix, e
            )
            continue
    return None


def _pick_html_entry(archive, paths, rng=_random):
    """From a list of entry paths, a valid HTML/PDF article in `rng`'s order,
    so a seeded pick (Book of the Day) is the same pick on every call."""
    rng.shuffle(paths)
    for path in paths:
        try:
            entry = archive.get_entry_by_path(path)
            if entry.is_redirect:
                entry = entry.get_redirect_entry()
            item = entry.get_item()
            mt = item.mimetype or ""
            if mt and not mt.startswith("text/html") and mt != "application/pdf":
                continue
            return {"path": entry.path, "title": entry_title(entry)}
        except Exception as e:
            log.debug("Failed to read entry at path %s: %s", path, e)
            continue
    return None


# On this day: a Wikipedia's page for the day, named and read in the wiki's
# own language by zimi/datepages.py. Following a random link off such a page
# frequently lands on the generic background topic of an event (e.g.
# American Revolution) rather than a date-anchored article, so the card felt
# broken; the pick is the article an event line names, with its year and
# sentence carried along.


def _date_page(archive, mmdd):
    """(the day's page as text, its language) for a Wikipedia ZIM, or
    (None, lang). The language is the one the ZIM says it is in; one that
    does not say is read as English. Must be called with _zim_lock held."""
    lang = _wikilang.archive_language(archive) or "en"
    return _datepages.read_page(archive, mmdd, lang), lang


def _title_too_short(title):
    """Whether an article title is too short to be a real pick ("A", "12").
    Two characters is a whole name in Chinese, Japanese or Korean (明朝,
    東京), and one is a whole word (水)."""
    title = title.strip()
    if any(ord(c) >= _CJK_FIRST for c in title):
        return not title
    return len(title) < 3


_CJK_FIRST = 0x2E80  # the first CJK radical; everything above is ideographic or kana


def _otd_event_entry(archive, ev):
    """The article one On-this-day line names, carrying the line's year and
    sentence, or None when this ZIM does not hold it (a subset). Must be
    called with _zim_lock held."""
    for prefix in ["A/", ""]:
        try:
            entry = archive.get_entry_by_path(prefix + ev["link"])
            if entry.is_redirect:
                entry = entry.get_redirect_entry()
            item = entry.get_item()
            if not (item.mimetype or "").startswith("text/html"):
                continue
            title = entry_title(entry)
            if _meta_title_re.search(title) or _title_too_short(title):
                continue
            return {
                "path": entry.path,
                "title": title,
                "event_year": ev["year"],
                "event_text": ev["text"],
            }
        except KeyError:
            # Subset ZIMs may not hold the target — try next line.
            continue
    return None


# The day's events listed: enough for a day, and the lines of a date page
# tried for an article the ZIM holds (a subset holds few; each try is a lookup).
OTD_LIMIT = 8
OTD_TRIES = 40


def otd_events(archive, mmdd, lang="", limit=OTD_LIMIT, max_tries=OTD_TRIES):
    """Up to ``limit`` of the day's dated events whose article this ZIM holds,
    in the page's own order, each with its year, sentence, path and title. One
    page read and a bounded number of entry lookups (``max_tries`` lines), so
    a subset ZIM that holds few of the named articles costs the same. ``lang``
    is the wiki's language, else the one the ZIM says it is in. Takes
    _zim_lock for each read, never across the whole walk, so a search waits
    for one lookup at most: call it without the lock held. A read that fails
    raises (an error, not a day without events)."""
    lock = _srv._zim_lock
    with lock:
        lang = lang or _wikilang.archive_language(archive) or "en"
        page = _datepages.read_page(archive, mmdd, lang)
    if not page:
        return []
    out, seen = [], set()
    for ev in _datepages.extract_events(page, lang)[:max_tries]:
        with lock:
            hit = _otd_event_entry(archive, ev)
        if hit and hit["path"] not in seen:
            seen.add(hit["path"])
            out.append(hit)
            if len(out) >= limit:
                break
    return out


def _get_dated_entry(archive, zim_name, mmdd, rng=None):
    """Try to find an article for today's date in date-based or content ZIMs.

    Strategies:
    1. APOD: construct path directly (apYYMMDD)
    2. Wikipedia: look for "On this day" style pages (month+day events)
    3. Any ZIM with FTS: search for "month day" to find date-relevant content

    Must be called with _zim_lock held.
    """
    from urllib.parse import unquote

    mm, dd = mmdd[:2], mmdd[2:]

    # APOD: try paths like apod.nasa.gov/apod/ap{YY}{MM}{DD}.html for recent years
    if "apod" in zim_name.lower():
        now = time.localtime()
        for year_offset in range(0, 30):
            yr = now.tm_year - year_offset
            yy = str(yr)[-2:]
            path = f"apod.nasa.gov/apod/ap{yy}{mm}{dd}.html"
            try:
                entry = archive.get_entry_by_path(path)
                return {"path": path, "title": entry_title(entry)}
            except KeyError:
                continue

    # Wikipedia: load the "Month_Day" article and follow a random internal link
    if "wikipedia" in zim_name.lower():
        date_page_html, lang = _date_page(archive, mmdd)
        if date_page_html:
            # Preferred: pick an article a dated event actually names, and carry
            # the event context (year + sentence) back so the card can show the
            # date even when the target article never restates it.
            events = _datepages.extract_events(date_page_html, lang)
            _rng = rng or _random
            _rng.shuffle(events)
            for ev in events:
                try:
                    hit = _otd_event_entry(archive, ev)
                except Exception as e:
                    # A damaged entry is one line passed over, not a card lost.
                    log.debug("On this day: could not read %s: %s", ev.get("link"), e)
                    continue
                if hit:
                    return hit
            # Fallback: no event line resolved — follow a random internal link.
            # Extract article links from the date page
            links = re.findall(
                r'href=["\'](?:\./|A/)?([^"\'#/][^"\'#]*)["\']', date_page_html
            )
            # Filter out year pages, meta pages, resources, and duplicates
            seen = set()
            candidates = []
            for link in links:
                clean = unquote(link).replace("_", " ")
                if clean in seen or re.match(r"^\d+$", clean):
                    continue
                if any(
                    clean.startswith(ns)
                    for ns in [
                        "Category:",
                        "Wikipedia:",
                        "Template:",
                        "Help:",
                        "Portal:",
                        "File:",
                        "Special:",
                        "_",
                    ]
                ):
                    continue
                if re.search(
                    r"\.(css|js|png|jpg|gif|svg|ico)$", link, re.IGNORECASE
                ) or link.startswith(("http", "//")):
                    continue
                if clean in (
                    "January",
                    "February",
                    "March",
                    "April",
                    "May",
                    "June",
                    "July",
                    "August",
                    "September",
                    "October",
                    "November",
                    "December",
                    "Gregorian calendar",
                    "Leap year",
                ):
                    continue
                if re.match(
                    r"^(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}$",
                    clean,
                ):
                    continue
                seen.add(clean)
                candidates.append(link)
            _rng = rng or _random
            _rng.shuffle(candidates)
            # First pass: find an article with substance
            best_with_thumb = None
            best_fallback = None
            for link in candidates[:30]:
                for prefix in ["A/", ""]:
                    try:
                        entry = archive.get_entry_by_path(prefix + link)
                        if entry.is_redirect:
                            entry = entry.get_redirect_entry()
                        item = entry.get_item()
                        if not (item.mimetype or "").startswith("text/html"):
                            continue
                        title = entry_title(entry)
                        if _meta_title_re.search(title) or _title_too_short(title):
                            continue
                        result = {"path": entry.path, "title": title}
                        if best_fallback is None:
                            best_fallback = result
                        content_len = item.size
                        if content_len > 5000 and not best_with_thumb:
                            best_with_thumb = result
                            break
                    except (KeyError, Exception):
                        continue
                if best_with_thumb:
                    break
            return best_with_thumb or best_fallback

    # World Factbook: pick a country page by day-of-year index
    if "theworldfactbook" in zim_name.lower():
        countries = _get_factbook_countries(archive)
        if countries:
            now = time.localtime()
            doy = now.tm_yday
            path, title = countries[doy % len(countries)]
            # Clean factbook titles
            title = re.sub(
                r"\s*[\u2014\u2013\u2014]\s*The World Factbook.*$", "", title
            )
            title = re.sub(r"^[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\s*::\s*", "", title)
            return {"path": path, "title": title.strip()}

    # FTS search: look for the day, in the words of the ZIM's language
    # ("September 25", "25. September", "9月25日")
    lang = _wikilang.archive_language(archive) or "en"
    words = _datepages.date_page_titles(lang, mmdd) or _datepages.date_page_titles(
        "en", mmdd
    )
    if not words:
        return None
    day_words = words[0].replace("_", " ")
    try:
        searcher = Searcher(archive)
        query = Query().set_query(day_words)
        search = searcher.search(query)
        count = estimated_matches(search)
        if count > 0:
            paths = result_paths(search, 0, min(count, 10))
            result = _pick_html_entry(archive, paths, rng or _random)
            if result:
                return result
    except Exception as e:
        log.debug("Dated entry FTS search failed for '%s': %s", day_words, e)

    return None


# XKCD comic date lookup — parsed from the archive page (cached per ZIM)
_xkcd_date_cache = {}  # comic_number → "YYYY-MM-DD"
_xkcd_date_cache_built = False


def _xkcd_date_lookup(archive, path):
    """Look up publication date for an XKCD comic from the archive page.

    Parses xkcd.com/archive/ once and caches the number→date mapping.
    Must be called with _zim_lock held.
    """
    global _xkcd_date_cache_built
    if not _xkcd_date_cache_built:
        _xkcd_date_cache_built = True
        try:
            entry = archive.get_entry_by_path("xkcd.com/archive/")
            raw = bytes(entry.get_item().content)
            html_str = raw.decode("utf-8", errors="replace")
            for m in re.finditer(
                r'href="[^"]*?/(\d+)/?"[^>]*?title="(\d{4}-\d{1,2}-\d{1,2})"', html_str
            ):
                num, date_str = m.group(1), m.group(2)
                # Normalize to YYYY-MM-DD with zero-padding
                parts = date_str.split("-")
                normalized = f"{parts[0]}-{int(parts[1]):02d}-{int(parts[2]):02d}"
                _xkcd_date_cache[num] = normalized
            log.info("xkcd date cache: %d comics", len(_xkcd_date_cache))
        except Exception as e:
            log.warning("xkcd date cache failed: %s", e)
    # Extract comic number from path like "xkcd.com/2607/"
    m = re.search(r"/(\d+)/?$", path)
    if m:
        return _xkcd_date_cache.get(m.group(1))
    return None


def _scan_vocab_child_main(index_dir, out):
    """`python -m zimi.search --scan-vocab <index dir> <out>`: the scan
    _scan_vocab_in_child starts, writing (words, complete) to `out`."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S"
    )
    vocab, complete = _scan_vocab(index_dir)
    _srv._atomic_write_json(out, {"complete": complete, "words": vocab})


# A background index build is never what anyone is waiting on: its child runs at the lowest CPU
# priority, so a big map or Wikipedia being read never slows a page someone opened.
_CHILD_NICE = 19


def _yield_to_the_server():
    from zimi import subproc

    try:
        os.nice(_CHILD_NICE)
    except (AttributeError, OSError):
        pass  # Windows has no nice; the build still runs, at normal priority
    subproc.idle_io()   # nice orders the CPU only; this puts its reads behind everyone else's


def _build_index_child_main(kind, data_dir, zim_name, zim_path):
    """`python -m zimi.search --build-index <kind> <data dir> <name> <path>`:
    the build _build_index_isolated starts. It writes the index into the data
    dir as a build in the server would, and exits nonzero if the build fails."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S"
    )
    _srv.ZIMI_DATA_DIR = data_dir
    _yield_to_the_server()
    if kind == "titles":
        _build_title_index(zim_name, zim_path)
    elif kind == "qids":
        from zimi import interlang

        interlang._build_qid_index(zim_name, zim_path)
    elif kind == "tube":
        from zimi import tube

        tube.build_details(zim_name, zim_path)
    elif kind == "books":
        from zimi import books

        books.build_details(zim_name, zim_path)
    elif kind == "shelf":
        from zimi import books

        books.build_sources(zim_name, zim_path)
    elif kind == "docs":
        from zimi import docindex

        docindex.build_docs(zim_name, zim_path)
    elif kind == "mapplaces":
        from zimi import mapplaces

        mapplaces.build_places(zim_name, zim_path)
    elif kind == "ocr":
        from zimi import ocr

        ocr.run_zim(zim_name, zim_path)
    else:
        raise SystemExit(f"unknown index kind {kind!r}")


if __name__ == "__main__" and sys.argv[1:2] == ["--scan-vocab"]:
    _scan_vocab_child_main(sys.argv[2], sys.argv[3])
elif __name__ == "__main__" and sys.argv[1:2] == ["--build-index"]:
    _build_index_child_main(*sys.argv[2:6])
