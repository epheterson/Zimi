"""The refresh rules satellites.py and satcatalog.py share.

Both serve the newest of a shipped snapshot, a cache file and the last live
fetch, answer at once, and refresh behind a stale answer (one refresh at a
time, a cooldown after a failure). What differs is only the fetch, the files
and the payload's shape, so those are passed in and the rules are written once.
"""

import logging
import threading
import time
import urllib.request

from zimi import server as _srv

log = logging.getLogger("zimi")


def fetch_bytes(url, limit, timeout):
    """The body at ``url``, refused when it runs past ``limit`` bytes."""
    from zimi.library import USER_AGENT

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout, context=_srv.SSL_CTX) as resp:
        body = resp.read(limit + 1)
    if len(body) > limit:
        raise ValueError("response too large")
    return body


class RefreshState:
    """One source's refresh bookkeeping. ``memory`` is the last good live fetch:
    the disk cache is its durable copy, but this one outlives a data directory
    that cannot be written, which would otherwise lose every fetch and ask
    CelesTrak again each cooldown, forever."""

    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.refreshing = False
        self.last_fail = 0.0
        self.memory = None


def newest(*payloads):
    have = [p for p in payloads if p]
    return max(have, key=lambda p: p["fetched_at"]) if have else None


def pick(live, snap, ttl):
    """``(best, source, stale)``: the fresher of the live and shipped payloads,
    where ``source`` is "cache", "snapshot" or "none"."""
    best, source = None, "none"
    if live and (not snap or live["fetched_at"] >= snap["fetched_at"]):
        best, source = live, "cache"
    elif snap:
        best, source = snap, "snapshot"
    age = time.time() - best["fetched_at"] if best else float("inf")
    return best, source, age > ttl


def refresh(state, fetch, path, what, describe):
    """Fetch live and replace the cache file. The payload, or None when the
    fetch failed or another refresh is running (the cache stays)."""
    with state.lock:
        if state.refreshing:
            return None
        state.refreshing = True
    try:
        payload = fetch()
    except Exception as e:
        state.last_fail = time.time()
        log.info("%s not refreshed: %s", what, e)
        return None
    finally:
        with state.lock:
            state.refreshing = False
    state.memory = payload
    # A failed write logs itself and leaves the disk cache as it was.
    _srv._atomic_write_json(path, payload)
    log.info("%s refreshed: %s", what, describe(payload))
    return payload


def kick(state, offline, cooldown, run, name):
    """Start ``run`` in the background unless offline, cooling down after a
    failure, or one is already running. True when a refresh is under way."""
    if offline or time.time() - state.last_fail < cooldown:
        return False
    with state.lock:
        if state.refreshing:
            return True
    threading.Thread(target=run, name=name, daemon=True).start()
    return True


def refresh_now(state, mode, get, refresh_fn, never):
    """An admin's "Get fresh data": one fetch, waited for. ``(payload, error)``:
    the view's answer, and "never" when this server may not fetch or "failed"
    when the source could not be had. Data that is already fresh is answered as
    it is. A fetch already under way is answered with ``refreshing``, so the
    view asks again."""
    if mode == never:
        return None, "never"
    current = get(allow_refresh=False)
    if not current["stale"]:
        return current, None
    fetched = refresh_fn()
    after = get(allow_refresh=False)
    if fetched is not None or not after["stale"]:
        return after, None
    with state.lock:
        running = state.refreshing
    if running:
        after["refreshing"] = True
        return after, None
    return after, "failed"
