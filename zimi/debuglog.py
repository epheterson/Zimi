"""The server's debug log: what every window does, in one rolling file.

"for debug logs, I want it to be an attribute of the server.
So everything I do is now debug log until we turn it off." While it is on, each
open window records what its person taps and what the app does (static/debuglog.js)
and posts it here; this appends it, as JSON lines, to ``debug/zimi-debug.jsonl`` in
the data folder. One file, read in one command, instead of a description and a
screenshot.

Off, 10 minutes, 1 hour, 1 day or always: ZIMI_DEBUG_LOG (1 is always, 0 off, wins over
the saved choice) or the admin choice in Manage (/manage/debuglog), which every open window
hears at once (changes.py topic "debuglog"). The server turns it off at the end of the time
it was given, and the windows hear that too. Off, nothing is kept and the client loads nothing.

The file rolls fast on purpose: at MAX_BYTES it becomes ``.1`` (older ones shift
to ``.2``...), KEEP files in all, so the disk holds at most KEEP * MAX_BYTES.
"""

import json
import logging
import os
import threading
import time

from zimi import changes

log = logging.getLogger("zimi")

ENV = "ZIMI_DEBUG_LOG"
PREF = "debug_log"  # whether it is on, in the app prefs file (manage._read_app_update_prefs)
UNTIL_PREF = "debug_log_until"  # when it ends (epoch seconds); 0 or absent is no end
CHOICE_PREF = "debug_log_choice"  # which duration the person picked, for the row
CHOICE_OFF = "off"
CHOICE_ALWAYS = "always"
DEFAULT_CHOICE = "1h"  # what turning it on picks
DURATIONS = {"10m": 600, "1h": 3600, "1d": 86400, CHOICE_ALWAYS: 0}  # seconds, in the order the row offers them
MAX_BYTES = 2 * 1024 * 1024  # a file rolls at this size
KEEP = 4  # files kept: the live one and KEEP - 1 older
MAX_EVENTS = 300  # per batch
MAX_LINE = 2048  # per event, once written
FILE = "zimi-debug.jsonl"

_lock = threading.Lock()


def _env():
    """True/False when the environment decides, else None."""
    v = os.environ.get(ENV, "").strip().lower()
    if not v:
        return None
    return v not in ("0", "false", "no", "off")


def env_locked():
    return _env() is not None


def _saved():
    from zimi import manage

    return manage._read_app_update_prefs()


_expired = None  # the saved end already announced as over


def _expire_if_due(now=None, prefs=None):
    """Turn the log off once its time is up (and tell every open window). True when it did.
    ``prefs``: the saved prefs when the caller has just read them."""
    prefs = _saved() if prefs is None else prefs
    until = prefs.get(UNTIL_PREF) or 0
    if prefs.get(PREF) is not True or not until:
        return False
    if (time.time() if now is None else now) < until:
        return False
    global _expired
    first = until != _expired
    _expired = until
    saved = _save(False, 0, CHOICE_OFF)
    if first:  # once per end: a save that failed must not warn or announce again on every read
        if not saved:
            log.warning("debug log: could not save that it ended; off until the file can be written")
        changes.announce("debuglog", None)
    return True


def enabled(now=None):
    """Whether the server keeps a debug log now: the environment, then the saved choice
    until its end (``now`` is for tests)."""
    env = _env()
    if env is not None:
        return env
    prefs = _saved()
    if prefs.get(PREF) is not True:
        return False
    if _expire_if_due(now, prefs):
        return False
    _arm(prefs)
    return True


def _save(on, until, choice):
    from zimi import manage

    return manage._write_app_update_prefs(
        **{PREF: bool(on), UNTIL_PREF: until, CHOICE_PREF: choice}
    )


_timer = None
_timer_for = None
_ARM_SLACK_S = 0.5  # the timer wakes this long after the end, so the end has passed when it checks


def _arm(prefs=None):
    """Wake at the saved end, so the log goes off (and the windows hear it) with nobody asking."""
    global _timer, _timer_for
    until = (_saved() if prefs is None else prefs).get(UNTIL_PREF) or 0
    if not until or until == _timer_for:
        return
    if _timer is not None:
        _timer.cancel()
    _timer_for = until
    _timer = threading.Timer(max(0.0, until - time.time()) + _ARM_SLACK_S, _expire_if_due)
    _timer.daemon = True
    _timer.start()


def choice():
    """The saved choice: "off", one of DURATIONS' keys, or "always" (a switch saved before durations existed is always)."""
    if not enabled():
        return CHOICE_OFF
    prefs = _saved()
    saved = prefs.get(CHOICE_PREF)
    if saved in DURATIONS:
        return saved
    return CHOICE_ALWAYS if not prefs.get(UNTIL_PREF) else CHOICE_OFF


def ends_at():
    """When the saved choice ends (epoch seconds), 0 for none."""
    return (_saved().get(UNTIL_PREF) or 0) if enabled() and not env_locked() else 0


def set_choice(key, now=None):
    """Save how long the log runs ("off", "10m", "1h", "1d", "always") and tell every open window.
    False when the environment owns it, or the key is not one."""
    if env_locked() or (key != CHOICE_OFF and key not in DURATIONS):
        return False
    global _timer_for, _expired
    _expired = None  # a new choice is a new end, to be announced when it comes, whatever its time
    if key == CHOICE_OFF:
        _save(False, 0, CHOICE_OFF)
    else:
        secs = DURATIONS[key]
        _save(True, (time.time() if now is None else now) + secs if secs else 0, key)
    _timer_for = None
    changes.announce("debuglog", None)
    _arm()
    return True


def set_enabled(on):
    """The old on/off switch: on is the default duration."""
    return set_choice(DEFAULT_CHOICE if on else CHOICE_OFF)


def log_dir():
    from zimi import server

    return os.path.join(server.ZIMI_DATA_DIR, "debug")


def log_path():
    return os.path.join(log_dir(), FILE)


def _roll(path):
    """``path`` becomes ``path.1``, each older one a number up, the oldest dropped."""
    for n in range(KEEP - 1, 0, -1):
        src = path if n == 1 else "%s.%d" % (path, n - 1)
        if os.path.exists(src):
            os.replace(src, "%s.%d" % (path, n))


def _clean(ev):
    """One event as a small dict of short values, or None for anything else."""
    if not isinstance(ev, dict):
        return None
    out = {}
    for k, v in list(ev.items())[:12]:
        if isinstance(k, str) and len(k) <= 24:
            out[k] = (
                v if isinstance(v, (int, float, bool)) or v is None else str(v)[:600]
            )
    return out or None


def append(user, build, client, events):
    """Write a window's events as lines stamped with who and which build.
    Returns how many were kept (0 when off)."""
    if not enabled():
        return 0
    now = time.time()
    lines = []
    for ev in (events if isinstance(events, list) else [])[:MAX_EVENTS]:
        ev = _clean(ev)
        if ev is None:
            continue
        rec = {
            "at": round(now, 3),
            "user": user,
            "build": str(build or "")[:32],
            "client": str(client or "")[:32],
        }
        rec.update((k, v) for k, v in ev.items() if k not in rec)   # the server's fields are the server's: an event cannot set them
        line = json.dumps(rec, separators=(",", ":"), ensure_ascii=False)
        if len(line) > MAX_LINE:
            rec = {k: rec[k] for k in ("at", "user", "build", "client")}
            rec["note"] = "event too long, dropped"
            line = json.dumps(rec, separators=(",", ":"))
        lines.append(line)
    if not lines:
        return 0
    # A lone surrogate (half an emoji cut by a client) cannot be UTF-8: replace it, never drop the batch.
    data = ("\n".join(lines) + "\n").encode("utf-8", "replace")
    path = log_path()
    try:
        with _lock:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            try:
                if os.path.getsize(path) + len(data) > MAX_BYTES:
                    _roll(path)
            except OSError:
                pass
            with open(path, "ab") as f:
                f.write(data)
    except OSError:
        log.warning("debug log: could not write %s", path)
        return 0
    return len(lines)
