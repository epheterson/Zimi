"""Library management for Zimi — auto-update, downloads, catalog, and thumb proxy.

Extracted from server.py to keep the main module focused on core ZIM operations.
All server state (ZIM_DIR, locks, caches) is accessed via ``zimi.server`` to
maintain a single source of truth.
"""

import datetime
import errno
import glob
import gzip
import ipaddress
import json
import logging
import os
import random as _random
import re
import shutil
import threading
import time
import xml.etree.ElementTree as ET
import http.client
import urllib.error
import urllib.request
from urllib.parse import urlparse, urlencode, quote

import zimi.server as _srv
from zimi import nearbycatalog
from zimi import renames as _renames
from zimi import zimparts
from zimi.safety import join_inside, loggable

log = logging.getLogger("zimi")

# Identify ourselves to Kiwix (and mirror) operators: real version plus a
# contact URL, so fleet traffic is attributable and they can reach us if a
# release ever misbehaves. Every outbound request Zimi makes uses this.
USER_AGENT = "Zimi/%s (+https://github.com/epheterson/Zimi)" % getattr(
    _srv, "ZIMI_VERSION", "unknown"
)
TORRENT_FETCH_TIMEOUT_S = 20  # one catalog .torrent, fetched to seed or to keep


# Hosts we trust to serve ZIM and .torrent companion URLs. Kiwix runs
# multiple origins (`download.kiwix.org` for direct, `lbo.download.kiwix.org`
# load-balanced, plus the Wikimedia dumps mirror for Wikimedia ZIMs). We
# accept ANY subdomain of `kiwix.org`, plus the Wikimedia kiwix path on
# `dumps.wikimedia.org`. Everything else is rejected so an attacker can't
# inject metadata via a third-party URL.
_TRUSTED_KIWIX_HOST_SUFFIXES = (".kiwix.org",)
_TRUSTED_KIWIX_EXACT_HOSTS = ("kiwix.org",)
_TRUSTED_MIRROR_PREFIXES = ("https://dumps.wikimedia.org/kiwix/",)


def _is_lan_host(host):
    """True if `host` is an IP literal safe to pull a peer ZIM from.

    Peers advertise IP literals via mDNS (unauthenticated multicast), so a
    malicious responder could name any address. We allow only private
    (RFC1918) and loopback IPs and explicitly reject link-local — that blocks
    the cloud-metadata endpoint (169.254.169.254) and any public host, so a
    pill click can't be turned into an SSRF against off-LAN targets. A
    hostname (non-literal) is rejected outright so nothing re-resolves later.

    We also accept the 100.64.0.0/10 CGNAT/overlay range (Tailscale, ZeroTier)
    under the same trust knob as the inbound gate (_is_trusted_net in http.py,
    ZIMI_TRUST_CGNAT): a tailnet peer that Zimi already trusts for
    management must be pullable too, or LAN peer-sharing silently breaks over
    the tailnet. Reusing http's CGNAT_NET + flag (read through the module so
    ZIMI_TRUST_CGNAT / test monkeypatching is honored live, and lazily to avoid
    an import cycle) keeps the outbound pull gate and inbound trust tier
    symmetric. Note this stays stricter than _is_trusted_net, which accepts
    link-local — the SSRF metadata block above must hold on the pull side.
    """
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    if ip.is_link_local:
        return False
    if ip.is_private or ip.is_loopback:
        return True
    from zimi import http as _http

    return _http._TRUST_CGNAT and ip in _http.CGNAT_NET


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse HTTP redirects. Used wherever following one would be an SSRF
    risk: Kiwix thumbnail fetches and LAN peer pulls. A peer that passed the
    LAN-host check can't 302 us to an off-LAN target after the fact — the
    redirect surfaces as a normal HTTPError the caller treats as a failure."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(
            req.full_url, code, "Redirect blocked", headers, fp
        )


_NO_REDIRECT_OPENER = urllib.request.build_opener(_NoRedirectHandler)


class _KiwixRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Follow redirects only to trusted Kiwix hosts. Used for thumbnail
    fetches: Kiwix redirects library.kiwix.org → opds.library.kiwix.org, so a
    blanket no-redirect policy breaks every catalog thumbnail. We follow the
    redirect when it stays on *.kiwix.org and block it otherwise, so a
    redirect to an arbitrary/internal host still can't be used for SSRF."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        host = (urlparse(newurl).hostname or "").lower()
        if host == "kiwix.org" or host.endswith(".kiwix.org"):
            return super().redirect_request(req, fp, code, msg, headers, newurl)
        raise urllib.error.HTTPError(
            req.full_url, code, "Redirect blocked (non-Kiwix host)", headers, fp
        )


_KIWIX_REDIRECT_OPENER = urllib.request.build_opener(_KiwixRedirectHandler)


class _PublicOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to a public address. An import from a URL while
    anyone can manage Zimi: the URL's own host is checked before the request,
    and this keeps a public URL from bouncing the fetch into the operator's
    own network."""

    def __init__(self, guard):
        super().__init__()
        self.guard = guard

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if self.guard.refuses(urlparse(newurl).hostname or ""):
            raise urllib.error.HTTPError(
                req.full_url, code, "Redirect blocked (private address)", headers, fp
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _refuse_private_peer(conn):
    """After connecting: the address actually reached, not the one a name
    resolved to at the check (a name can answer public, then private). A
    tunnel's peer is the proxy, which resolves the name itself."""
    if getattr(conn, "_tunnel_host", None):
        return
    peer = ipaddress.ip_address(conn.sock.getpeername()[0].split("%")[0])
    from zimi import netguard as _ng

    if _ng.is_private_address(peer):
        conn.sock.close()
        raise OSError("connection to a private address refused")


class _PublicHTTPConnection(http.client.HTTPConnection):
    def connect(self):
        super().connect()
        _refuse_private_peer(self)


class _PublicHTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        super().connect()
        _refuse_private_peer(self)


class _PublicOnlyHTTPHandler(urllib.request.HTTPHandler):
    """urllib's HTTP handler that connects only to public addresses."""

    def http_open(self, req):
        return self.do_open(_PublicHTTPConnection, req)


class _PublicOnlyHTTPSHandler(urllib.request.HTTPSHandler):
    """urllib's HTTPS handler that connects only to public addresses, for
    the first request and every redirect."""

    def https_open(self, req):
        return self.do_open(_PublicHTTPSConnection, req, context=self._context)


def _imports_public_only():
    """Whether an import may reach only public addresses: the web captures'
    rule (manage._create_allows_private), so private ones only when an admin
    allowed them, and never while the password to manage is off."""
    from zimi import manage as _mng

    return not _mng._create_allows_private()


def _is_trusted_kiwix_url(url):
    """Return True if `url` points to a known-good Kiwix-controlled host.

    Requires https — http URLs are rejected even on trusted hosts so a
    network-level attacker can't downgrade and inject metadata.
    """
    if not url:
        return False
    for prefix in _TRUSTED_MIRROR_PREFIXES:
        if url.startswith(prefix):
            return True
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    host = parsed.hostname
    if not host:
        return False
    host = host.lower()
    if host in _TRUSTED_KIWIX_EXACT_HOSTS:
        return True
    return any(host.endswith(suffix) for suffix in _TRUSTED_KIWIX_HOST_SUFFIXES)


# ============================================================================
# Auto-Update
# ============================================================================

# If ZIMI_AUTO_UPDATE env var is set, it's an admin override (UI locked).
# If not set, the UI controls it and settings persist to disk.
_auto_update_env_locked = "ZIMI_AUTO_UPDATE" in os.environ


def _auto_update_config_path():
    """Where auto-update settings persist. A function, not a constant: the data
    dir isn't final at import time (CLI flag, desktop settings), and freezing
    this path is how a repointed data dir used to end up split in two."""
    return os.path.join(_srv.ZIMI_DATA_DIR, "auto_update.json")


def _load_auto_update_config():
    """Load auto-update settings. Env var overrides; otherwise use persisted config."""
    # Look up through _srv so test monkey-patches on server.py propagate
    locked = getattr(_srv, "_auto_update_env_locked", _auto_update_env_locked)
    config_path = _auto_update_config_path()
    if locked:
        enabled = os.environ.get("ZIMI_AUTO_UPDATE", "0") == "1"
        freq = os.environ.get("ZIMI_UPDATE_FREQ", "weekly")
        return enabled, freq
    try:
        with open(config_path, encoding="utf-8") as f:
            cfg = json.loads(f.read())
            return cfg.get("enabled", False), cfg.get("frequency", "weekly")
    except (OSError, json.JSONDecodeError, KeyError):
        return False, "weekly"


def _read_auto_update_file():
    """The persisted auto-update file as a dict ({} when absent or unreadable)."""
    try:
        with open(_auto_update_config_path(), encoding="utf-8") as f:
            cfg = json.loads(f.read())
        return cfg if isinstance(cfg, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


# One writer at a time for the auto-update file: the settings and the skips are
# each a read, merge and write of the same file.
_auto_update_file_lock = threading.Lock()


def _save_auto_update_config(enabled, freq):
    """Persist auto-update settings to disk, keeping the ZIMs it skips."""
    with _auto_update_file_lock:
        cfg = _read_auto_update_file()
        cfg.update(enabled=enabled, frequency=freq)
        _srv._atomic_write_json(_auto_update_config_path(), cfg)


def _load_auto_update_skips():
    """Short names of the ZIMs the auto-updater leaves alone (#34)."""
    names = _read_auto_update_file().get("skip")
    return (
        frozenset(n for n in names if isinstance(n, str))
        if isinstance(names, list)
        else frozenset()
    )


def set_auto_update_skip(name, skip):
    """Leave one ZIM out of (or back in) the auto-updater. A person's Update
    still works on it; only the unattended pass passes it over."""
    with _auto_update_file_lock:
        skips = set(_srv._auto_update_skips)
        skips.add(name) if skip else skips.discard(name)
        cfg = _read_auto_update_file()
        cfg["skip"] = sorted(skips)
        _srv._atomic_write_json(_auto_update_config_path(), cfg)
        _srv._auto_update_skips = frozenset(skips)


_auto_update_enabled, _auto_update_freq = False, "weekly"  # defaults; loaded by _init()
_auto_update_last_check = None
_auto_update_thread = None

_FREQ_SECONDS = {"daily": 86400, "weekly": 604800, "monthly": 2592000}


def _auto_update_loop(initial_delay=0):
    """Background thread that checks for and applies ZIM updates.

    Reads _auto_update_enabled / _auto_update_freq via _srv so that
    manage.py's runtime toggles (which write to server.py's namespace)
    are visible immediately. Without this, the loop would read stale
    values from library.py's own module namespace.
    """
    if initial_delay > 0:
        log.info("Auto-update: first check in %ds", initial_delay)
        for _ in range(initial_delay):
            if not getattr(_srv, "_auto_update_enabled", _auto_update_enabled):
                return
            time.sleep(1)
    log.info(
        "Auto-update enabled: checking every %s",
        getattr(_srv, "_auto_update_freq", _auto_update_freq),
    )
    while getattr(_srv, "_auto_update_enabled", _auto_update_enabled):
        try:
            _srv._auto_update_last_check = time.time()
            updates = _check_updates()
            if updates:
                log.info("Auto-update: %d updates available", len(updates))
                for upd in updates:
                    url = upd.get("download_url")
                    if not url:
                        continue
                    if upd.get("name") in _srv._auto_update_skips:
                        log.info(
                            "Auto-update: skipping %s (opted out)", upd.get("name")
                        )
                        continue
                    # Strip .meta4 suffix to get the actual filename
                    raw_name = url.rsplit("/", 1)[-1] if "/" in url else url
                    if raw_name.endswith(".meta4"):
                        raw_name = raw_name[: -len(".meta4")]
                    filename = raw_name
                    # Skip if already downloading this file
                    with _download_lock:
                        already = any(
                            d["filename"] == filename and not d.get("done")
                            for d in _active_downloads.values()
                        )
                    if already:
                        log.info(
                            "Auto-update: skipping %s (already downloading)", filename
                        )
                        continue
                    # Skip if file already exists on disk (prevents infinite re-download loop)
                    if os.path.exists(os.path.join(_srv.ZIM_DIR, filename)):
                        log.info("Auto-update: skipping %s (already on disk)", filename)
                        continue
                    # StreetZim's builds live on the Internet Archive, a plain
                    # HTTPS fetch of a .zim: the import path, as on first download.
                    if url.startswith("https://archive.org/"):
                        dl_id, err = _start_import(url)
                    else:
                        dl_id, err = _start_download(url)
                    if err:
                        log.warning(
                            "Auto-update download failed for %s: %s",
                            upd.get("name", "?"),
                            err,
                        )
                    else:
                        log.info(
                            "Auto-update started download: %s (id=%s)",
                            upd.get("name", "?"),
                            dl_id,
                        )
            else:
                log.info("Auto-update: all ZIMs up to date")
        except Exception as e:
            log.warning("Auto-update check failed: %s", e)
        # Sleep in 60s chunks so we can exit cleanly; re-read frequency each cycle
        freq = getattr(_srv, "_auto_update_freq", _auto_update_freq)
        interval = _FREQ_SECONDS.get(freq, 604800)
        for _ in range(max(interval // 60, 1)):
            if not getattr(_srv, "_auto_update_enabled", _auto_update_enabled):
                break
            time.sleep(60)


# ============================================================================
# Library Management
# ============================================================================

_active_downloads = (
    {}
)  # {id: {"url": ..., "filename": ..., "pid": ..., "started": ...}}
_download_counter = 0
_download_lock = threading.Lock()

# Concurrent-download cap authority lives in p2p (get_max_active_downloads);
# _max_concurrent() below delegates. Items beyond the cap queue in
# _download_queue, smallest-first.
_download_queue = []  # [dl, ...] sorted: known sizes ascending, unknown sizes last


# ----------------------------------------------------------------------------
# Global download-speed throttle
# ----------------------------------------------------------------------------
# The BT session enforces its own download_rate_limit; HTTP downloads share
# the same global cap (p2p.get_download_limit_kb) via a token bucket held
# across every download thread — so N concurrent HTTP pulls sum to the cap,
# not N × the cap. 0 = unlimited.
class _DownloadThrottle:
    """Shared byte-rate limiter across all HTTP download threads.

    ``consume`` accounts ``nbytes`` against a token bucket refilled at
    ``rate_bps`` bytes/sec and returns how long the caller should sleep to
    stay under the rate. Pure arithmetic (clock injectable) so the pacing
    math is unit-testable without real sleeps. ``rate_bps <= 0`` disables it.
    """

    def __init__(self, clock=time.monotonic):
        self._lock = threading.Lock()
        self._clock = clock
        self._tokens = 0.0
        self._last = None

    def reset(self):
        with self._lock:
            self._tokens = 0.0
            self._last = None

    def consume(self, nbytes, rate_bps):
        if rate_bps <= 0:
            return 0.0
        with self._lock:
            now = self._clock()
            if self._last is None:
                # Start with a full one-second burst so a fresh (or reset)
                # bucket doesn't stall the very first chunk.
                self._last = now
                self._tokens = rate_bps
            # Refill, capping the burst allowance at one second's worth so a
            # long idle can't bank unlimited credit.
            self._tokens += (now - self._last) * rate_bps
            self._last = now
            if self._tokens > rate_bps:
                self._tokens = rate_bps
            self._tokens -= nbytes
            if self._tokens >= 0:
                return 0.0
            return -self._tokens / rate_bps


_download_throttle = _DownloadThrottle()

# The download cap lives in a prefs file; re-reading it per 64 KB chunk is
# needless I/O. Cache it briefly so a live change still lands within ~2s.
_rate_cache = {"ts": 0.0, "bps": 0}
_RATE_CACHE_TTL = 2.0


def _download_rate_bps():
    """Current global download cap in bytes/sec (0 = unlimited), cached ~2s."""
    now = time.monotonic()
    if now - _rate_cache["ts"] > _RATE_CACHE_TTL:
        try:
            from zimi import p2p as _p2p

            _rate_cache["bps"] = max(0, _p2p.get_download_limit_kb()) * 1024
        except Exception:
            _rate_cache["bps"] = 0
        _rate_cache["ts"] = now
    return _rate_cache["bps"]


# ----------------------------------------------------------------------------
# Scheduled downloads — optional night-window queueing
# ----------------------------------------------------------------------------
# When enabled, downloads started OUTSIDE the configured local-time window are
# held in the queue with a "scheduled" marker instead of starting immediately;
# a background watcher promotes them once the window opens. Disabled by default
# (new downloads start right away — the pre-existing behavior). Times are
# minutes-since-local-midnight; a window may span midnight (start > end).
_DEFAULT_WINDOW_START = "01:00"
_DEFAULT_WINDOW_END = "07:00"
# Trickle cap (KB/s) applied to seeding when uploads are restricted to the
# window and we're outside it. A low positive floor, not 0 — 0 means
# "unlimited" everywhere else in the rate plumbing, which would be the opposite
# of a trickle.
_DEFAULT_UPLOAD_TRICKLE_KB = 50
_schedule_watcher_thread = None
# Last (restrict, in_window) tuple pushed to the BT session by the upload
# restrictor, so a 60s tick only touches libtorrent on an actual transition.
_upload_window_applied = None


def _download_schedule_config_path():
    """Where the download window persists. A function, not a constant, for the
    same reason as _auto_update_config_path(): ZIMI_DATA_DIR can move after
    import and every piece of state has to move with it."""
    return os.path.join(_srv.ZIMI_DATA_DIR, "download_schedule.json")


def _parse_hhmm(s):
    """'HH:MM' -> minutes since midnight, or None if malformed."""
    m = re.match(r"^([01]?\d|2[0-3]):([0-5]\d)$", str(s or "").strip())
    if not m:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def _fmt_hhmm(minutes):
    """Minutes since midnight -> 'HH:MM'."""
    minutes = int(minutes) % 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _in_window(now_min, start_min, end_min):
    """True if now_min falls inside [start, end). Equal bounds = always open
    (a degenerate 24h window). Spans midnight when start > end."""
    if start_min == end_min:
        return True
    if start_min < end_min:
        return start_min <= now_min < end_min
    return now_min >= start_min or now_min < end_min


def _load_download_schedule():
    """Return {'enabled', 'start', 'end'} for the download window.

    ZIMI_DL_WINDOW='HH:MM-HH:MM' locks the window and forces scheduling on;
    otherwise the persisted config (default: disabled, 01:00-07:00)."""
    env_win = os.environ.get("ZIMI_DL_WINDOW", "").strip()
    if env_win and "-" in env_win:
        a, b = env_win.split("-", 1)
        if _parse_hhmm(a) is not None and _parse_hhmm(b) is not None:
            return {
                "enabled": True,
                "start": a.strip(),
                "end": b.strip(),
                "locked": True,
                "upload_restrict": False,
                "upload_trickle_kb": _DEFAULT_UPLOAD_TRICKLE_KB,
                "tz": None,
            }
    cfg_path = _download_schedule_config_path()
    try:
        with open(cfg_path, encoding="utf-8") as f:
            cfg = json.loads(f.read())
        start = cfg.get("start", _DEFAULT_WINDOW_START)
        end = cfg.get("end", _DEFAULT_WINDOW_END)
        if _parse_hhmm(start) is None:
            start = _DEFAULT_WINDOW_START
        if _parse_hhmm(end) is None:
            end = _DEFAULT_WINDOW_END
        try:
            trickle = max(
                1, int(cfg.get("upload_trickle_kb", _DEFAULT_UPLOAD_TRICKLE_KB))
            )
        except (ValueError, TypeError):
            trickle = _DEFAULT_UPLOAD_TRICKLE_KB
        return {
            "enabled": bool(cfg.get("enabled", False)),
            "start": start,
            "end": end,
            "locked": False,
            "upload_restrict": bool(cfg.get("upload_restrict", False)),
            "upload_trickle_kb": trickle,
            # The zone the window was set in; None = server local time
            # (a window saved before zones were kept).
            "tz": _valid_tz(cfg.get("tz")),
        }
    except (OSError, json.JSONDecodeError, ValueError):
        return {
            "enabled": False,
            "start": _DEFAULT_WINDOW_START,
            "end": _DEFAULT_WINDOW_END,
            "locked": False,
            "upload_restrict": False,
            "upload_trickle_kb": _DEFAULT_UPLOAD_TRICKLE_KB,
            "tz": None,
        }


def _save_download_schedule(
    enabled, start, end, upload_restrict=None, upload_trickle_kb=None, tz=None
):
    """Persist the download window. Returns False if the config is env-locked
    or the write fails.

    The upload-window fields (restrict seeding to the window + the trickle cap)
    are UI-only — no env lock — and preserved when the caller passes None, so a
    window edit doesn't clobber the seeding policy and vice versa.
    """
    cur = _load_download_schedule()
    if cur.get("locked"):
        return False
    if upload_restrict is None:
        upload_restrict = cur["upload_restrict"]
    if upload_trickle_kb is None:
        upload_trickle_kb = cur["upload_trickle_kb"]
    tz = _valid_tz(tz) or cur["tz"]
    try:
        trickle = max(1, int(upload_trickle_kb))
    except (ValueError, TypeError):
        trickle = _DEFAULT_UPLOAD_TRICKLE_KB
    cfg_path = _download_schedule_config_path()
    try:
        _srv._atomic_write_json(
            cfg_path,
            {
                "enabled": bool(enabled),
                "start": start,
                "end": end,
                "upload_restrict": bool(upload_restrict),
                "upload_trickle_kb": trickle,
                "tz": tz,
            },
        )
        # A policy change is a transition — push the right cap now instead of
        # waiting up to a full tick for the watcher to notice.
        _apply_upload_window(force=True)
        return True
    except OSError as e:
        log.warning("could not persist download schedule: %s", e)
        return False


def _now_local_minutes():
    lt = time.localtime()
    return lt.tm_hour * 60 + lt.tm_min


def _valid_tz(name):
    """An IANA zone name this machine's Python can use, or None.

    Docker images run on UTC unless TZ is set, so a window read in the
    server's own time is hours off for the person who set it. Without a TZ,
    the window keeps the zone of the browser that saved it. A machine without
    zone data (Windows with no tzdata package) answers None and falls back
    to its own local time, which on a desktop is the person's anyway."""
    if not isinstance(name, str) or not name or len(name) > 64:
        return None
    try:
        from zoneinfo import ZoneInfo

        ZoneInfo(name)
        return name
    except (ValueError, KeyError, OSError, ImportError):
        return None


def _operator_tz():
    """The zone the operator gave this server (TZ), or None. It wins over the
    zone of whoever set the window: the operator chose it on purpose."""
    return _valid_tz(os.environ.get("TZ", "").lstrip(":"))


def _window_tz(sched):
    """The zone the window is read in: TZ, else the one it was saved in,
    else None (the server's local time)."""
    return _operator_tz() or sched.get("tz")


def _server_tz_name():
    """This machine's own zone, as a name to show beside the window's times:
    TZ when set, else what /etc/localtime points at, else the abbreviation
    (UTC in a container nobody gave a zone)."""
    name = _operator_tz()
    if name:
        return name
    try:
        target = os.path.realpath("/etc/localtime")
        _, sep, tail = target.partition("/zoneinfo/")
        if sep and _valid_tz(tail):
            return tail
    except OSError:
        pass
    return time.strftime("%Z") or "UTC"


def _now_minutes_in(tz):
    """Minutes since midnight now in zone ``tz``; server local time without one."""
    if _valid_tz(tz):
        from zoneinfo import ZoneInfo

        now = datetime.datetime.now(ZoneInfo(tz))
        return now.hour * 60 + now.minute
    return _now_local_minutes()


def _within_download_window(now_min=None):
    """True when downloads may start NOW. Always True when scheduling is off,
    or when the window is malformed (never trap downloads on bad config)."""
    sched = _load_download_schedule()
    return not sched["enabled"] or _in_window_now(sched, now_min)


def _schedule_defers_now():
    """True when a newly-started download should be held for the window
    instead of starting immediately."""
    return _load_download_schedule()["enabled"] and not _within_download_window()


def _in_window_now(sched=None, now_min=None):
    """Raw window membership, IGNORING the ``enabled`` flag.

    The upload restrictor has its own toggle (``upload_restrict``) over the same
    window bounds, so it can't reuse ``_within_download_window`` (which
    short-circuits to True when download-queueing is off). Malformed bounds → in
    window (never throttle on bad config)."""
    sched = sched or _load_download_schedule()
    start = _parse_hhmm(sched["start"])
    end = _parse_hhmm(sched["end"])
    if start is None or end is None:
        return True
    if now_min is None:
        now_min = _now_minutes_in(_window_tz(sched))
    return _in_window(now_min, start, end)


def _apply_upload_window(force=False):
    """Push the correct upload cap to the BT session for the current window.

    When ``upload_restrict`` is on and we're OUTSIDE the window, seeding is
    trickled to ``upload_trickle_kb``; inside the window (or when the option is
    off) the normal up limit is restored. Idempotent — only touches libtorrent
    on a state change, so a 60s tick is free when nothing moved."""
    global _upload_window_applied
    from zimi import p2p as _p2p

    sched = _load_download_schedule()
    restrict = sched["upload_restrict"]
    inside = _in_window_now(sched)
    state = (restrict, inside)
    if not force and state == _upload_window_applied:
        return
    _upload_window_applied = state
    if restrict and not inside:
        _p2p.set_upload_window_cap(sched["upload_trickle_kb"])
    else:
        _p2p.set_upload_window_cap(None)


def _download_schedule_status():
    """Serialize the schedule config for the /manage/download-schedule endpoint."""
    from zimi import p2p as _p2p

    sched = _load_download_schedule()
    return {
        "enabled": sched["enabled"],
        "start": sched["start"],
        "end": sched["end"],
        "locked": sched["locked"],
        # The zone the times are read in, as a name to show, and the time
        # there now, so nobody has to guess whose clock the window follows.
        "tz": _window_tz(sched) or _server_tz_name(),
        "tz_now": _fmt_hhmm(_now_minutes_in(_window_tz(sched))),
        "in_window": _within_download_window(),
        # The global download-speed cap lives with the BT down limit — one
        # number governs every transport (see p2p.get_download_limit_kb).
        "download_kb": _p2p.get_download_limit_kb(),
        "download_kb_locked": _p2p.is_bt_down_env_locked(),
        # Upload-window restrictor: throttle seeding to a trickle outside the
        # window. Shares the window bounds above but is independently toggled.
        "upload_restrict": sched["upload_restrict"],
        "upload_trickle_kb": sched["upload_trickle_kb"],
        "upload_kb": _p2p.get_bt_up_limit_kb(),
        "upload_kb_locked": _p2p.is_bt_up_env_locked(),
        # How many downloads run at once, HTTP and BitTorrent alike.
        "max_active_downloads": _p2p.get_max_active_downloads(),
        "max_active_downloads_locked": _p2p.is_max_active_downloads_env_locked(),
        # True right now: uploads are actively trickled (restrict on + outside).
        "upload_throttled": sched["upload_restrict"] and not _in_window_now(sched),
    }


def _download_schedule_tick():
    """One watcher pass: release scheduled downloads once the window is open and
    keep the upload cap in step with the window. Cheap no-op otherwise.
    Extracted so tests can drive it without the loop."""
    if _within_download_window():
        with _download_lock:
            if _download_queue:
                _drain_queue()
    _apply_upload_window()


def _download_schedule_loop(interval=60):
    """Background watcher that opens the gate when the window arrives.

    Ticks every ``interval`` seconds. Laptop-sleep resilient: a missed window
    start just means scheduled downloads begin at the next tick inside the
    window, not that they're lost. Runs for the process lifetime (daemon)."""
    while True:
        try:
            _download_schedule_tick()
        except Exception as e:
            log.debug("download schedule tick failed: %s", e)
        time.sleep(interval)


def start_download_scheduler():
    """Start the singleton schedule watcher thread (idempotent)."""
    global _schedule_watcher_thread
    if _schedule_watcher_thread and _schedule_watcher_thread.is_alive():
        return
    _schedule_watcher_thread = threading.Thread(
        target=_download_schedule_loop, daemon=True, name="download-scheduler"
    )
    _schedule_watcher_thread.start()
    # Set the upload cap to match wherever the window sits right now, so a
    # process that boots outside its window starts throttled without waiting a
    # full tick.
    try:
        _apply_upload_window(force=True)
    except Exception as e:
        log.debug("initial upload-window apply failed: %s", e)


def _max_concurrent():
    """Concurrent-download cap. Authority lives in p2p (legacy
    ZIMI_MAX_CONCURRENT_DOWNLOADS > ZIMI_BT active= > persisted UI pref >
    default) so the BitTorrent settings card and this download queue read one
    number. Invalid/zero values clamp to a safe minimum there."""
    from zimi import p2p as _p2p

    return _p2p.get_max_active_downloads()


def drain_download_queue():
    """Promote queued downloads into freshly-available slots — e.g. right
    after the concurrency cap is raised in the UI, when nothing else would
    trigger a drain until a download finishes. Safe to call any time."""
    with _download_lock:
        _drain_queue()


def _active_count():
    """Number of in-flight downloads (not done). Hold _download_lock when calling."""
    return sum(1 for d in _active_downloads.values() if not d.get("done"))


def _launch_download(dl):
    """Move dl into an active slot and spawn its thread. Hold _download_lock."""
    dl.pop("scheduled", None)
    _active_downloads[dl["id"]] = dl
    threading.Thread(target=_download_thread, args=(dl,), daemon=True).start()


def _insert_into_queue(dl):
    """Insert dl into the queue, known sizes ascending, unknown sizes last.
    Hold _download_lock."""
    sz = dl.get("size_bytes")
    pos = len(_download_queue)
    if sz is not None:
        for i, q in enumerate(_download_queue):
            qsz = q.get("size_bytes")
            if qsz is None or sz < qsz:
                pos = i
                break
    _download_queue.insert(pos, dl)


def _enqueue_or_start(dl):
    """Either start the download immediately or place it in the queue.

    Returns True if queued, False if started. Caller must hold _download_lock.
    When download scheduling is on and we're outside the window, the download
    is queued as ``scheduled`` regardless of free slots — the watcher (or the
    window opening) releases it later.
    """
    if _schedule_defers_now():
        dl["scheduled"] = True
        _insert_into_queue(dl)
        _persist_pending_downloads()
        return True
    if _active_count() < _max_concurrent():
        _launch_download(dl)
        _persist_pending_downloads()
        return False
    _insert_into_queue(dl)
    _persist_pending_downloads()
    return True


def _drain_queue():
    """Promote eligible queued downloads into active slots while there's room.

    Caller must hold _download_lock. Items marked ``scheduled`` stay put while
    we're outside the download window; everything else promotes as before.
    """
    in_window = _within_download_window()
    i = 0
    while _active_count() < _max_concurrent() and i < len(_download_queue):
        dl = _download_queue[i]
        if dl.get("scheduled") and not in_window:
            i += 1
            continue
        _download_queue.pop(i)
        _launch_download(dl)


# Refuse downloads that would obviously fill the disk: the expected size
# plus a safety floor must fit in free space. The floor is shared with
# the seeding pause in p2p (canonical definition lives there).
from zimi.p2p import DISK_FLOOR_BYTES as _DISK_FLOOR_BYTES


def _refuse_for_disk_space(size_bytes, dest=None):
    """Return an error string when there's no room, else None.

    A resumable partial (.tmp) already occupies its bytes — count only
    what's left to fetch, or a 90%-done resume gets refused for the
    space it has already used."""

    try:
        usage = shutil.disk_usage(_srv.ZIM_DIR)
    except OSError:
        return None  # can't tell — don't block
    needed = int(size_bytes or 0)
    if needed and dest:
        try:
            needed = max(0, needed - os.path.getsize(dest + ".tmp"))
        except OSError:
            pass
    if needed and usage.free < needed + _DISK_FLOOR_BYTES:
        return "Not enough disk space (%s free, %s needed)" % (
            _fmt_gb(usage.free),
            _fmt_gb(needed + _DISK_FLOOR_BYTES),
        )
    # Absolute floor for unknown sizes. The percent-based seeding
    # threshold is wrong here: 5% of a big drive is 100+ GB of free
    # space, which refused perfectly safe downloads (found when the
    # suite ran on a nearly-full Mac).
    if usage.free < _DISK_FLOOR_BYTES:
        return "Disk space is critically low"
    return None


def _fmt_gb(n):
    return _srv.format_bytes(n)


def _torrent_info_hash(data):
    """Infohash (hex sha1 of the bencoded info dict) from raw .torrent
    bytes. Minimal bencode scanner — no external deps. Returns None on
    malformed input."""
    import hashlib as _hl

    def _span(i):
        """End index of the bencoded element starting at i."""
        c = data[i : i + 1]
        if c == b"i":
            return data.index(b"e", i) + 1
        if c in (b"l", b"d"):
            i += 1
            while data[i : i + 1] != b"e":
                i = _span(i)
            return i + 1
        if c.isdigit():
            colon = data.index(b":", i)
            return colon + 1 + int(data[i:colon])
        raise ValueError("bad bencode")

    try:
        if data[:1] != b"d":
            return None
        i = 1
        while data[i : i + 1] != b"e":
            key_end = _span(i)
            key = data[i:key_end]
            val_end = _span(key_end)
            if key == b"4:info":
                return _hl.sha1(data[key_end:val_end]).hexdigest()
            i = val_end
        return None
    except (ValueError, IndexError, RecursionError):
        # RecursionError: absurdly nested (hostile) input — skip this file
        return None


_magnets_ensured = False
_magnets_lock = threading.Lock()

# One-way latch: may ensure_magnets_for_installed() touch the network when
# the caller didn't say? False for the entire boot window by construction —
# the only code that flips it is maintenance_catalog_refresh(), which runs
# exclusively on the jittered 12h maintenance loop, hours after startup.
# WHY a latch instead of a parameter at the call sites: the boot call and
# the maintenance call in server.py are textually identical
# (ensure_magnets_for_installed() with no arguments), and server.py cannot
# be edited from a magnet bugfix without dragging the whole startup path
# into review. The latch encodes "a maintenance pass has happened" — the
# earliest moment the 1.8.2 politeness contract allows background traffic.
_magnet_network_ok = False


def ensure_magnets_for_installed(spacing=0.4, network_ok=None):
    """Every user keeps the catalog + a magnet per installed ZIM; only
    mirrors keep the .torrent files themselves (Eric's split). For
    installed ZIMs with no recorded infohash, extract the infohash from an
    archived .torrent when one is on disk (fully offline), else download
    the catalog's matching .torrent — network permitting. Keeps the
    torrent bytes on disk only in mirror mode. Once per run, politely
    paced; re-arms itself whenever work remains.

    Network discipline (the 1.8.2 promise: an idle instance makes zero
    catalog requests — and boot makes zero network requests, period):

    * The catalog is NEVER fetched from here. The filename -> torrent-URL
      map comes exclusively from browse pages already cached on disk
      (_cached_catalog_zim_urls), stale included. A ZIM the user already
      holds has a fixed dated filename, so even a weeks-old page maps it
      correctly; at worst the entry is absent and resolution waits for
      the next trigger. This function historically called
      _fetch_kiwix_catalog at boot, which made every default install hit
      library.kiwix.org seconds after start — the exact traffic the
      1.8.2 gating was built to eliminate.

    * .torrent downloads happen only when network_ok resolves True:
      passed explicitly by _kick_magnet_resolution (the catalog was just
      fetched over the network for a real reason — piggyback on that
      moment), or via the _magnet_network_ok maintenance latch. The boot
      call passes nothing and predates the first maintenance pass, so it
      is offline by construction and still harvests archived .torrent
      files — which is all boot-time seeding of already-known torrents
      needs."""
    global _magnets_ensured
    from zimi import p2p as _p2p

    if _magnets_ensured or not _p2p.is_torrent_enabled():
        return 0
    if network_ok is None:
        network_ok = _magnet_network_ok
    # The piggyback thread and the maintenance pass can overlap; whoever
    # holds the lock does the (paced, slow) work, the loser walks away —
    # same non-blocking pattern as _mirror_sync_lock.
    if not _magnets_lock.acquire(blocking=False):
        return 0
    try:
        return _ensure_magnets_locked(spacing, network_ok, _p2p)
    finally:
        _magnets_lock.release()


def _ensure_magnets_locked(spacing, network_ok, _p2p):
    global _magnets_ensured
    _magnets_ensured = True

    manifest_path = _torrents_manifest_path()
    manifest = _get_torrent_metadata()
    installed = {
        os.path.basename(path)
        for path in glob.glob(os.path.join(_srv.ZIM_DIR, "*.zim"))
    }
    # A StreetZim map has no magnet of its own (its torrent holds the whole
    # item); it seeds from the item's torrent, named from the file.
    missing = [
        f
        for f in sorted(installed)
        if not (manifest.get(f) or {}).get("info_hash") and not _is_streetzim_map(f)
    ]
    if not missing:
        return 0

    # Exact-filename matches from catalog pages already on disk — never a
    # fetch, stale is fine (see docstring).
    catalog_urls = {f: u + ".torrent" for f, u in _cached_catalog_zim_urls().items()}

    keep_files = _p2p.is_mirror_enabled()
    tdir = _srv.torrents_dir()
    updated = 0
    unresolved = 0
    for filename in missing:
        data = None
        archived = os.path.join(tdir, filename + ".torrent")
        if os.path.isfile(archived):
            try:
                with open(archived, "rb") as f:
                    data = f.read()
            except OSError:
                data = None
        elif network_ok and filename in catalog_urls:
            try:
                from zimi import snapcache

                data = snapcache.fetch_bytes(
                    catalog_urls[filename], _srv.TORRENT_MAX_BYTES, TORRENT_FETCH_TIMEOUT_S
                )
            except Exception:  # includes a torrent past the cap: refused, not truncated
                data = None
            time.sleep(spacing)
        if not data:
            unresolved += 1
            continue
        info_hash = _torrent_info_hash(data)
        if not info_hash:
            unresolved += 1
            continue
        entry = dict(manifest.get(filename) or {})
        entry["info_hash"] = info_hash
        entry["magnet"] = "magnet:?xt=urn:btih:" + info_hash
        entry.setdefault("torrent_url", catalog_urls.get(filename, ""))
        entry.setdefault("added", time.time())
        if keep_files and not os.path.isfile(archived):
            try:
                os.makedirs(tdir, exist_ok=True)
                with open(archived + ".tmp", "wb") as f:
                    f.write(data)
                os.replace(archived + ".tmp", archived)
                entry["torrent_file"] = archived
            except OSError:
                pass
        manifest[filename] = entry
        updated += 1
    if updated:
        os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
        _srv._atomic_write_json(manifest_path, manifest)
        log.info("Magnet manifest: %d installed ZIM(s) added", updated)
    if unresolved:
        # Re-arm the once-per-run guard: work remains, whether because
        # this was the offline boot pass, no catalog page is cached yet,
        # or a .torrent fetch failed transiently. The next trigger — a
        # real catalog fetch (piggyback) or the maintenance pass — gets
        # to retry instead of the manifest silently never completing.
        # ZIMs that simply aren't in the Kiwix catalog (self-built) stay
        # "unresolved" forever; each retry costs one glob and a dict
        # lookup, no network, so that steady state is harmless.
        _magnets_ensured = False
        log.debug(
            "Magnet manifest: %d pending (network_ok=%s, %d catalog URLs cached)",
            unresolved,
            network_ok,
            len(catalog_urls),
        )
    return updated


def _torrents_manifest_path():
    return os.path.join(_srv.ZIMI_DATA_DIR, "bt", "torrents.json")


def _record_torrent_metadata(filename, *, info_hash, torrent_url, staging_dir):
    """Post-world resilience: keep everything needed to re-seed or share a
    ZIM without internet. The manifest maps filename -> infohash/magnet +
    torrent URL; the .torrent file itself, when a copy was left in staging,
    is preserved under ZIMI_DATA_DIR/bt/torrents/."""
    manifest_path = _torrents_manifest_path()
    os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
    manifest = _srv._read_json_file(manifest_path, {})
    entry = {
        "info_hash": info_hash or "",
        "torrent_url": torrent_url or "",
        "added": time.time(),
    }
    if info_hash:
        entry["magnet"] = "magnet:?xt=urn:btih:" + info_hash
    # Preserve any .torrent file left in staging (staging/<name>.torrent)
    tdir = _srv.torrents_dir()
    for cand in (
        os.path.join(staging_dir, filename + ".torrent"),
        os.path.join(staging_dir, os.path.splitext(filename)[0] + ".torrent"),
    ):
        if os.path.isfile(cand):
            os.makedirs(tdir, exist_ok=True)
            kept = os.path.join(tdir, filename + ".torrent")
            try:
                shutil.copyfile(cand, kept)
                entry["torrent_file"] = kept
            except OSError:
                pass
            break
    manifest[filename] = entry
    _srv._atomic_write_json(manifest_path, manifest)


def _get_torrent_metadata():
    """The saved filename -> {info_hash, magnet, torrent_url, ...} map."""
    return _srv._read_json_file(_torrents_manifest_path(), {})


# ── Seed intent ledger ──
# The old sidecar's session resume proved lossy: a restart could silently
# drop a live seed (the session stored a .torrent URL and trusted the sidecar
# to re-materialize it — observed failing in production with no error logged).
# libtorrent's fastresume is sturdier, but Zimi therefore still
# keeps its OWN record of which files it intends to seed, and re-adds any
# that are missing after startup. Intent is added when a seed is created and
# removed by every deliberate stop (policy stop, mirror off, user stop,
# retire of a deleted file) — so a restart can never lose a seed, and a stop
# is never resurrected.


# One coarse lock around every ledger read->mutate->write. Writers live on
# the startup thread, the 30s accounting daemon, settings-change threads,
# the stop-action handler, download completions, and the atexit flush —
# unserialized, two of them doing load/modify/save would silently drop each
# other's updates (a recorded intent vanishing is precisely the failure the
# ledger exists to prevent). Cadence is seconds-scale, so contention is nil.
_seed_ledger_lock = threading.Lock()


def _seed_ledger_path():
    return os.path.join(_srv.ZIMI_DATA_DIR, "bt", "seeds.json")


def _seed_ledger():
    return _srv._read_json_dict(_seed_ledger_path())


def record_seed(filename, origin="download"):
    """Note that Zimi intends `filename` to be seeding.

    origin distinguishes mirror-sync seeds from personal post-download
    seeds, so Mirror-off can stop exactly the seeds Mirror created. The
    entry also accumulates uploaded bytes across sessions — Zimi enforces
    the ratio cap itself in the ledger (see apply_seed_policy), the sole
    cap authority now that seeds run uncapped at the engine layer."""
    try:
        with _seed_ledger_lock:
            ledger = _seed_ledger()
            if filename not in ledger:
                ledger[filename] = {
                    "added": time.time(),
                    "origin": origin,
                    "uploaded": 0,
                }
                os.makedirs(os.path.dirname(_seed_ledger_path()), exist_ok=True)
                _srv._atomic_write_json(_seed_ledger_path(), ledger)
    except Exception as e:
        log.debug("seed ledger record failed for %s: %s", filename, e)


def seed_ledger_snapshot():
    """Read-only copy of the seed intent ledger: {filename: entry}. Entries
    carry cumulative cross-session upload in ``uploaded`` and ``origin``
    (``mirror``|``download``). Used by /manage/seeding to show lifetime
    uploaded bytes rather than just this session's."""
    with _seed_ledger_lock:
        return {k: dict(v) for k, v in _seed_ledger().items()}


def restore_seed_intents(intents, overwrite=False):
    """Restore seed-intent entries from a full-server backup.

    ``overwrite`` replaces the whole ledger; otherwise incoming entries are
    merged in (union by filename, incoming wins on conflict) so a restore never
    drops a seed this machine already intends. Entries whose ZIM is absent are
    harmless — reseed_from_ledger drops them at startup. Returns how many
    entries were added/updated."""
    if not isinstance(intents, dict):
        return 0
    clean = {
        k: v for k, v in intents.items() if isinstance(k, str) and isinstance(v, dict)
    }
    try:
        with _seed_ledger_lock:
            ledger = {} if overwrite else _seed_ledger()
            before = dict(ledger)
            ledger.update(clean)
            os.makedirs(os.path.dirname(_seed_ledger_path()), exist_ok=True)
            _srv._atomic_write_json(_seed_ledger_path(), ledger)
            return sum(1 for k, v in clean.items() if before.get(k) != v)
    except Exception as e:
        log.debug("seed ledger restore failed: %s", e)
        return 0


def unrecord_seed(filename):
    """A deliberate stop: this file should NOT come back at startup."""
    try:
        with _seed_ledger_lock:
            ledger = _seed_ledger()
            if filename in ledger:
                del ledger[filename]
                _srv._atomic_write_json(_seed_ledger_path(), ledger)
    except Exception as e:
        log.debug("seed ledger unrecord failed for %s: %s", filename, e)


def bt_work_waiting():
    """Has the BitTorrent engine anything to do at boot: torrents it was
    running when the server stopped (their resume files come back with the
    session), seeds someone kept, or Mirror mode? With none of those the
    engine waits for the first download, so an idle Zimi joins no swarm and
    no DHT (Eric, 2026-09-28: "i'm not positive how i feel about unexpected
    network calls from zimi")."""
    from zimi import p2p as _p2p

    if not _p2p.is_torrent_enabled():
        return False
    if _p2p.is_mirror_enabled():
        return True
    if _p2p.is_seeding_enabled() and _seed_ledger():
        return True
    try:
        names = os.listdir(_p2p.resume_dir(_srv.ZIMI_DATA_DIR))
    except OSError:
        return False
    return any(n.endswith(".fastresume") for n in names)


def reseed_from_ledger():
    """Re-add any intended seed that isn't live — run after startup.

    Sources resolve exactly like _seed_after_http_download: the preserved
    local .torrent first, then the recorded URL. Entries whose ZIM is gone
    are dropped (the delete already happened; intent follows the file).
    Returns how many seeds were re-added."""
    from zimi import p2p as _p2p

    backend = _p2p.peek_backend()
    if backend is None:
        return 0
    if backend.external:
        try:
            backend.lift_limits()
        except Exception as e:
            log.debug("reseed: could not lift the client's limits: %s", e)
    if not _p2p.is_seeding_enabled():
        return 0
    mirror = _p2p.is_mirror_enabled()
    cap = _p2p.get_seed_ratio_cap()
    if not mirror and cap <= 0:
        return 0
    ledger = _seed_ledger()
    if not ledger:
        return 0
    try:
        managed = set()
        for raw in backend.list_managed():
            for f in raw.get("files", []):
                if f.get("path"):
                    managed.add(os.path.basename(f["path"]))
    except Exception:
        return 0
    if backend.external and not backend.sees_library():
        # Intents stay: switching back, or mapping the library, seeds them.
        log.info(
            "%d seed(s) wait: %s cannot see the library (Settings > BitTorrent:"
            " map %s to seed them in place)",
            sum(1 for f in ledger if f not in managed),
            backend.name,
            _srv.ZIM_DIR,
        )
        return 0
    meta_all = _get_torrent_metadata()
    catalog_urls = _cached_catalog_zim_urls()
    readded = 0
    for filename in list(ledger):
        if filename in managed:
            continue
        if not os.path.exists(os.path.join(_srv.ZIM_DIR, filename)):
            unrecord_seed(filename)
            continue
        source = _torrent_source_for(
            filename, meta_all.get(filename), catalog_urls=catalog_urls
        )
        if not source or not _engine_can_carry(backend, filename):
            log.debug("reseed: no torrent source recorded for %s", filename)
            continue
        try:
            # Verify the file we already have, then seed — never fetch.
            # That's libtorrent's native behavior when save_path points at
            # the existing file; Zimi enforces the ratio cap in the ledger.
            backend.add_torrent(
                source, dest_dir=_srv.ZIM_DIR, options=_select_options(filename) or None
            )
            readded += 1
        except Exception as e:
            log.debug("reseed of %s failed: %s", filename, e)
    if readded:
        log.info("Restored %d seed(s) from the intent ledger", readded)
    return readded


def _pending_downloads_path():
    return os.path.join(_srv.ZIMI_DATA_DIR, "downloads.json")


def _persist_pending_downloads():
    """Snapshot every not-yet-finished download so a restart can resume
    them (queue and active slots are otherwise memory-only). Callers hold
    _download_lock; the write is atomic and tiny."""
    items = []
    for dl in list(_active_downloads.values()) + list(_download_queue):
        # NOMAD owns a job it was handed: it keeps going across our restarts.
        if dl.get("done") or dl.get("cancelled") or dl.get("_source") == "nomad":
            continue
        items.append(
            {
                # The .meta4 URL re-resolves fresh mirrors on resume
                "url": dl.get("_meta4") or dl["url"],
                "filename": dl["filename"],
                "size_bytes": dl.get("size_bytes"),
                "source": dl.get("_source", ""),
                "peer_name": dl.get("peer_name", ""),
                # A download that names its file's checksum keeps it across a restart, so the resumed file is
                # still checked (Almanac HD's release file).
                "sha256": dl.get("_sha256") or None,
            }
        )
    _srv._atomic_write_json(_pending_downloads_path(), {"pending": items})


def resume_pending_downloads():
    """Re-submit downloads that were pending when the server stopped.

    Each entry goes back through its own validated entry point (catalog /
    peer / import), so trust checks re-run and .zim.tmp partials resume
    via the normal range machinery. Returns how many were resubmitted.
    """
    path = _pending_downloads_path()
    data = _srv._read_json_file(path)
    if data is None:
        return 0
    items = data.get("pending", [])

    # The manifest is NOT deleted up front: a crash during the resume
    # window must not lose every pending transfer. The single rewrite at
    # the end (under the lock) is the source of truth.
    def _already_pending(filename):
        with _download_lock:
            if any(
                d.get("filename") == filename and not d.get("done")
                for d in _active_downloads.values()
            ):
                return True
            return any(q.get("filename") == filename for q in _download_queue)

    # Peer entries need mDNS to have found the peer again — discovery
    # starts in the same breath as this call, so give it a moment rather
    # than dropping the transfer (resume runs on a background thread).
    from zimi import p2p_discovery as _disc

    if any(it.get("source") == "peer" for it in items) and _disc.is_share_enabled():
        wanted = {it.get("peer_name") for it in items if it.get("source") == "peer"}
        deadline = time.time() + 30
        while time.time() < deadline:
            present = {p.get("name") for p in (_disc.get_peers() or [])}
            if wanted <= present:
                break
            time.sleep(2)

    resumed = 0
    kept = []
    for it in items:
        try:
            filename = it.get("filename", "?")
            if _already_pending(filename):
                continue
            if it.get("source") == "peer" and it.get("peer_name"):
                dl_id, err = _start_peer_download(
                    it["peer_name"], filename, it.get("size_bytes")
                )
                if not dl_id:
                    # Peer not back yet — keep the entry for the next
                    # restart instead of silently discarding the transfer.
                    kept.append(it)
                    log.info("Peer resume deferred for %s: %s", filename, err)
                    continue
            elif it.get("source") == "almanac_hd":
                # Through its own entry point: the release, its checksum and the outbound setting are asked afresh.
                from zimi import almanachd

                dl_id, err = almanachd.start(None, saved=it)
                if err in ("installed", "never"):
                    continue
            elif _offline_refusal():
                # Waits for a run that may use the internet, rather than
                # being dropped from the list.
                kept.append(it)
                log.info("Not resuming %s while offline", filename)
                continue
            elif _is_trusted_kiwix_url(it.get("url", "")):
                dl_id, err = _start_download(it["url"], it.get("size_bytes"))
            else:
                dl_id, err = _start_import(it["url"], it.get("size_bytes"))
            if dl_id:
                resumed += 1
            elif err:
                log.info("Not resuming %s: %s", filename, err)
        except Exception as e:
            log.warning("Resume failed for %s: %s", it.get("filename"), e)
    # Single atomic rewrite, entirely under the lock: active/queued
    # entries from the resubmissions plus the deferred (kept) ones. A
    # download completing concurrently can't be resurrected as pending,
    # because nothing here reads the file back outside the lock.
    with _download_lock:
        _persist_pending_downloads()
        if kept:
            current = _srv._read_json_file(path, {}).get("pending", [])
            have = {c.get("filename") for c in current}
            current.extend(k for k in kept if k.get("filename") not in have)
            _srv._atomic_write_json(path, {"pending": current})
    if resumed:
        log.info("Resumed %d pending download(s) from the previous run", resumed)
    return resumed


def _pending_download_filenames():
    """Filenames recorded in downloads.json — these resume on next start, so
    their partials are still wanted even before the resume actually fires."""
    pending = _srv._read_json_file(_pending_downloads_path(), {}).get("pending", [])
    return {it.get("filename") for it in pending if it.get("filename")}


def classify_partials():
    """Split ZIM_DIR's ``*.zim.tmp`` partials into ``(protected, orphaned)``.

    Protection is *state-based*, never based on a file's age or size: a partial
    ``<name>.zim.tmp`` is protected only when a download record still wants it —
    an entry in the active table (including a failed-but-retryable one that the
    UI still shows a Retry button for; Retry resumes it from the partial via
    Range), a queued entry, or a pending entry that resumes on next start. A
    cancelled download is not protected — its partial was already removed. A
    bare ``.zim.tmp`` with no matching download record is *orphaned* — the only
    thing cleanup targets — regardless of how recent it is. Each list holds
    ``{filename, size_bytes, age_hours}`` dicts.
    """
    with _download_lock:
        # Include done-with-error entries: those are the "Download failed /
        # Retry" state, still tracked and resumable, so their partials stay
        # wanted. Only a cancelled download disowns its partial.
        wanted = {
            d["filename"]
            for d in _active_downloads.values()
            if not d.get("cancelled") and d.get("filename")
        }
        wanted |= {q["filename"] for q in _download_queue if q.get("filename")}
    wanted |= _pending_download_filenames()

    protected, orphaned = [], []
    try:
        names = os.listdir(_srv.ZIM_DIR)
    except OSError:
        return protected, orphaned
    now = time.time()
    for f in names:
        # The HTTP partial, or one the built-in engine is holding.
        suffix = next((s for s in (".tmp", BT_HELD_SUFFIX) if f.endswith(".zim" + s)), None)
        if suffix is None:
            continue
        fpath = os.path.join(_srv.ZIM_DIR, f)
        try:
            size = os.path.getsize(fpath)
            age_hours = (now - os.path.getmtime(fpath)) / 3600
        except OSError:
            continue
        info = {"filename": f, "size_bytes": size, "age_hours": round(age_hours, 1)}
        base = f[: -len(suffix)]  # "<name>.zim.tmp" → "<name>.zim"
        if base in wanted:
            protected.append(info)
        else:
            orphaned.append(info)
    return protected, orphaned


def _cancel_download(dl_id):
    """Cancel an active or queued download. Returns (status, code).

    status: "cancelling" | "removed" | "not_found" | "already_done"
    """
    with _download_lock:
        # Queued items: just drop
        for i, q in enumerate(_download_queue):
            if q["id"] == dl_id:
                del _download_queue[i]
                _persist_pending_downloads()
                return "removed", 200
        dl = _active_downloads.get(dl_id)
        if not dl:
            return "not_found", 404
        if dl.get("done"):
            return "already_done", 400
        dl["cancelled"] = True
        _persist_pending_downloads()
    return "cancelling", 200


def _start_scheduled_now(dl_id):
    """Override the schedule for one queued item: start it now if a slot is
    free, else clear its ``scheduled`` marker so it drains like any normal
    queued download. Returns (status, code).

    status: "started" | "queued" | "already_active" | "not_found"
    """
    with _download_lock:
        for i, q in enumerate(_download_queue):
            if q["id"] == dl_id:
                q.pop("scheduled", None)
                if _active_count() < _max_concurrent():
                    _download_queue.pop(i)
                    _launch_download(q)
                    _persist_pending_downloads()
                    return "started", 200
                _persist_pending_downloads()
                return "queued", 200
        dl = _active_downloads.get(dl_id)
        if dl and not dl.get("done"):
            return "already_active", 200
    return "not_found", 404


def _switch_to_direct(dl_id):
    """Abandon the BitTorrent transfer for an active download and pull it
    over HTTP instead. Returns (status, code).

    status: "switching" | "not_found" | "already_done" | "not_bt"

    Cooperative, like _cancel_download: sets a flag the BT poll loop observes
    and then bails to the HTTP mirror loop. A no-op for downloads that aren't
    currently on the BT transport.
    """
    with _download_lock:
        dl = _active_downloads.get(dl_id)
        if not dl:
            return "not_found", 404
        if dl.get("done"):
            return "already_done", 400
        if dl.get("_source") != "bt":
            return "not_bt", 400
        dl["switch_direct"] = True
    return "switching", 200


KIWIX_OPDS_BASE = "https://library.kiwix.org/catalog/v2/entries"

# Server-side catalog cache: {cache_key: (timestamp, total, items)}
_opds_cache = {}
_opds_lock = threading.Lock()
_OPDS_CACHE_TTL = 86400  # 24 hours — catalog changes rarely
_OPDS_DISK_KEYS_MAX = 40  # main browse pages; enough for full offline browse

# Post-world resilience: the last good catalog persists to disk and is
# served (marked stale) when Kiwix is unreachable — the library must stay
# browsable with zero internet. When a stale copy was served, this holds
# its fetch timestamp for the API response.
_catalog_stale_ts = None
_opds_disk_loaded = False

# Stale-while-revalidate: cache keys with a background refresh in flight, so
# concurrent requests for the same stale page share one Kiwix round trip
# instead of stampeding it. `_OPDS_BG_REFRESH` is a test seam — set False to
# keep the stale-serve path fully synchronous (no threads spawned).
_opds_refreshing = set()
_OPDS_BG_REFRESH = True

# HTTP validators (ETag / Last-Modified) per catalog cache key, plus any
# server-granted TTL longer than ours. With a cached body to fall back on,
# a stale page revalidates with a conditional GET and a 304 answer costs
# Kiwix a header exchange instead of a full ~570 KB page. Kept in a sidecar
# file so the on-disk catalog cache format stays unchanged.
_opds_validators = {}

# After a failed Kiwix round trip, hold off background revalidation for a
# cooldown window: stale-serving callers would otherwise re-kick a doomed
# refresh on every request while Kiwix (or the network) is down.
_opds_last_fail = 0.0
_OPDS_FAIL_COOLDOWN = 300  # seconds
# The cache keys whose last try at Kiwix failed (no answer, or one that cannot be read), until a try brings them.
_opds_failed = set()

# The standing 12h maintenance refresh only runs for instances that actually
# consume the catalog: Mirror mode, auto-update, or a user who browsed the
# catalog recently. An idle unattended Zimi makes zero kiwix.org requests.
_catalog_last_used = 0.0
_CATALOG_USED_WINDOW = 7 * 86400  # a week of quiet = stop standing refreshes


def _catalog_cache_path():
    return os.path.join(_srv.ZIMI_DATA_DIR, "catalog_cache.json")


def _validators_path():
    return os.path.join(_srv.ZIMI_DATA_DIR, "catalog_validators.json")


def _load_opds_disk_cache():
    """Merge the persisted catalog into the in-memory cache once."""
    global _opds_disk_loaded
    if _opds_disk_loaded:
        return
    _opds_disk_loaded = True
    try:
        with open(_catalog_cache_path(), encoding="utf-8") as f:
            data = json.load(f)
        with _opds_lock:
            for key, (ts, total, items) in data.items():
                _opds_cache.setdefault(key, (ts, total, items))
        if data:
            log.info("Catalog cache loaded from disk (%d queries)", len(data))
    except (OSError, ValueError):
        pass
    try:
        with open(_validators_path(), encoding="utf-8") as f:
            vals = json.load(f)
        with _opds_lock:
            for key, v in vals.items():
                if isinstance(v, dict):
                    _opds_validators.setdefault(key, v)
    except (OSError, ValueError):
        pass


def _is_browse_key(key):
    """Main catalog browse pages (empty query) — the offline backbone."""
    return key.startswith("|")


def _persist_opds_cache():
    """Write cache entries to disk (atomic, size-capped). Browse pages are
    the offline catalog backbone — they persist ahead of one-off search
    keys regardless of freshness, or heavy searching would quietly evict
    the post-world copy."""
    try:
        with _opds_lock:
            entries = list(_opds_cache.items())
        entries.sort(key=lambda kv: (not _is_browse_key(kv[0]), -kv[1][0]))
        kept = dict(entries[:_OPDS_DISK_KEYS_MAX])
        _srv._atomic_write_json(_catalog_cache_path(), kept)
        # Validators only matter for pages we still hold a body for; prune
        # to the persisted set so the sidecar cannot grow unbounded.
        with _opds_lock:
            vals = {k: v for k, v in _opds_validators.items() if k in kept}
        _srv._atomic_write_json(_validators_path(), vals)
    except OSError as e:
        log.debug("catalog cache persist failed: %s", e)


def _catalog_zim_urls(items):
    """filename -> canonical .zim URL for catalog items. Kiwix advertises
    mirrored .meta4 links, sometimes with query strings — strip both so the
    basename matches the installed file exactly. (Shared by the magnet
    manifest, mirror sync, and the torrent archive — this mapping used to
    be copy-pasted at all three sites.)"""
    urls = {}
    for it in items or []:
        u = (it.get("download_url") or "").split("?")[0]
        if u.endswith(".meta4"):
            u = u[: -len(".meta4")]
        if u.endswith(".zim"):
            urls[os.path.basename(u)] = u
    return urls


def _cached_catalog_zim_urls():
    """The filename -> .zim URL map answerable with ZERO network: the union
    of every catalog browse page already cached (memory or the persisted
    disk copy), stale included. This is the stale-only sibling of
    _fetch_kiwix_catalog — that function always falls through to a fetch on
    a cold or expired cache, which is exactly what background machinery
    must never trigger. Reading all cached browse pages (not just page 0)
    also covers installs whose entry sits past the first 500 catalog items,
    which the old single-page lookup silently missed."""
    _load_opds_disk_cache()
    with _opds_lock:
        pages = [v for k, v in _opds_cache.items() if _is_browse_key(k)]
    urls = {}
    for _ts, _total, items in pages:
        urls.update(_catalog_zim_urls(items))
    return urls


def _kick_magnet_resolution():
    """A catalog page was just fetched over the network for a real reason
    (user browsing, auto-update, mirror sync, a wanted maintenance
    refresh). That is the polite moment to also resolve missing magnets:
    the instance is demonstrably not idle, and the freshly cached page is
    the URL source, so no extra catalog request is ever made. Runs the
    paced .torrent downloads in a background thread so the catalog caller
    never waits on them; the guards stay synchronous and cheap (one glob,
    one small JSON read) so instances with nothing missing — and the test
    suite's ZIM-less fixtures — never spawn a thread at all. Returns the
    Thread when one was started (test seam), else None."""
    from zimi import p2p as _p2p

    if _magnets_ensured or not _p2p.is_torrent_enabled():
        return None
    manifest = _get_torrent_metadata()
    if not any(
        not (manifest.get(os.path.basename(p)) or {}).get("info_hash")
        and not _is_streetzim_map(os.path.basename(p))
        for p in glob.glob(os.path.join(_srv.ZIM_DIR, "*.zim"))
    ):
        return None

    def _run():
        try:
            ensure_magnets_for_installed(network_ok=True)
        except Exception as e:
            log.debug("magnet piggyback failed: %s", e)

    t = threading.Thread(target=_run, daemon=True, name="magnet-resolve")
    t.start()
    return t


def _thumb_dir():
    """Lazily create and return thumbnail cache directory."""
    d = os.path.join(_srv.ZIMI_DATA_DIR, "thumbs")
    os.makedirs(d, exist_ok=True)
    return d


_THUMB_MAX_BYTES = 2 * 1024 * 1024  # ceiling on one cached catalog thumbnail


# The two catalogs a thumbnail may come from: Kiwix's, and the community's.
COMMUNITY_OPDS_BASE = "https://opds.community.library.kiwix.org"
_THUMB_PREFIXES = ("https://library.kiwix.org/", COMMUNITY_OPDS_BASE + "/")


def is_thumb_url(url):
    return bool(url) and url.startswith(_THUMB_PREFIXES)


def _fetch_thumb(url):
    """Fetch a thumbnail from Kiwix, caching to disk. Returns (bytes, content_type) or (None, None)."""
    if not is_thumb_url(url):
        return None, None
    # Use URL hash as filename
    import hashlib as _hl

    key = _hl.md5(url.encode()).hexdigest()
    cache_path = os.path.join(_thumb_dir(), key)
    meta_path = cache_path + ".meta"
    # Serve from disk cache if exists
    if os.path.exists(cache_path) and os.path.exists(meta_path):
        with open(meta_path, encoding="utf-8") as f:
            ct = f.read().strip() or "image/png"
        with open(cache_path, "rb") as f:
            return f.read(), ct
    # Cache miss means the network, so the air-gap switch decides here — the
    # catalog grid asks for dozens of these at once, and ZIMI_OFFLINE promises
    # no packets leave the box, not that they leave and time out.
    from zimi import p2p as _p2p

    if _p2p.is_offline():
        log.debug("Offline: skipping thumbnail fetch for %s", loggable(url))
        return None, None
    # Fetch from Kiwix. Follow redirects only within *.kiwix.org (Kiwix
    # redirects library → opds); a redirect off-Kiwix is blocked (SSRF).
    try:
        opener = _KIWIX_REDIRECT_OPENER
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with opener.open(req, timeout=10) as resp:
            ct = resp.headers.get("Content-Type", "image/png")
            # Only serve image content types
            if not ct.startswith("image/"):
                return None, None
            # Read one byte past the ceiling so an oversized body is detected
            # and dropped rather than written into the cache dir.
            data = resp.read(_THUMB_MAX_BYTES + 1)
            if len(data) > _THUMB_MAX_BYTES:
                log.debug(
                    "Thumbnail over %d bytes, dropped: %s",
                    _THUMB_MAX_BYTES,
                    loggable(url),
                )
                return None, None
        # Write to disk cache
        with open(cache_path, "wb") as f:
            f.write(data)
        with open(meta_path, "w", encoding="utf-8") as f:
            f.write(ct)
        return data, ct
    except Exception as e:
        log.debug("Failed to fetch thumbnail from %s: %s", loggable(url), loggable(e))
        return None, None


def _clear_thumb_cache():
    """Remove all cached thumbnails."""
    d = os.path.join(_srv.ZIMI_DATA_DIR, "thumbs")
    if os.path.isdir(d):
        shutil.rmtree(d, ignore_errors=True)


def _kick_catalog_refresh(query, lang, count, start, _internal=False):
    """Spawn at most one background thread per cache key to revalidate a stale
    catalog page against Kiwix. Concurrent callers hitting the same stale page
    share the single in-flight refresh — no thundering herd on Kiwix. No-op
    when background refresh is disabled, and backs off for a cooldown after a
    failed round trip so an outage is not retried hot on every stale serve."""
    if not _OPDS_BG_REFRESH:
        return
    from zimi import p2p as _p2p

    # ZIMI_OFFLINE promises no packets leave the box: what is here is served
    # and nothing goes to check it.
    if _p2p.is_offline():
        return
    if time.time() - _opds_last_fail < _OPDS_FAIL_COOLDOWN:
        return
    cache_key = f"{query}|{lang}|{count}|{start}"
    with _opds_lock:
        if cache_key in _opds_refreshing:
            return
        _opds_refreshing.add(cache_key)

    def _run():
        try:
            _fetch_kiwix_catalog(
                query, lang, count, start, _background=True, _internal=_internal
            )
        except Exception as e:
            log.debug("background catalog refresh failed: %s", e)
        finally:
            with _opds_lock:
                _opds_refreshing.discard(cache_key)

    threading.Thread(target=_run, name="catalog-refresh", daemon=True).start()


# ── The full catalog, and where it comes from ──────────────────────────────
#
# Three states, and a person is always in exactly one:
#
#   never online          the snapshot that ships in the package
#   online once, now not  the cached catalog, dated
#   online                the live fetch
#
# The handover is one rule: a successful live fetch replaces the cache
# WHOLESALE, and the cache outranks the shipped snapshot from then on. The
# snapshot is never written to, never merged into, and never consulted again
# once a cache exists. Eric, 2026-09-16: "we update on first load or when first
# getting internet seamlessly and store the new cache instead."
#
# Merging would be worse than either: a library half of which is six months old
# with nothing to say which half.
#
# This is separate from the page cache above (catalog_cache.json), which keys
# on query+offset and is capped at 40 keys. That is a cache of REQUESTS, so
# what survives offline depends on which pages somebody happened to browse. The
# full catalog is one file, written once, holding every entry.


def _full_catalog_path():
    return os.path.join(_srv.ZIMI_DATA_DIR, "catalog_full.json")


def persist_full_catalog(items):
    """Write the whole catalog to disk, replacing whatever was there.

    Called after a successful full fetch. Best-effort: a machine that cannot
    write its data directory still browses fine from the live fetch, it just
    will not survive going offline.
    """
    if not items:
        return False
    path = _full_catalog_path()
    try:
        _srv._atomic_write_json(
            path,
            {"fetched_at": time.time(), "count": len(items), "items": items},
        )
    except (OSError, ValueError) as e:
        log.debug("could not cache the full catalog: %s", e)
        return False
    # _atomic_write_json logs and returns on failure rather than raising, so
    # the only honest way to report success is to look. Claiming a cache that
    # is not there would promise offline survival this machine does not have.
    if not os.path.exists(path):
        return False
    log.info("Full catalog cached (%d entries)", len(items))
    return True


def _load_full_catalog():
    """(items, fetched_at) from disk, or (None, 0)."""
    try:
        with open(_full_catalog_path(), encoding="utf-8") as f:
            data = json.load(f)
        items = data.get("items")
        if isinstance(items, list) and items:
            return items, float(data.get("fetched_at") or 0)
    except (OSError, ValueError, TypeError):
        pass
    return None, 0


def maybe_persist_full_catalog(total):
    """Assemble the whole catalog out of the page cache and write it down.

    Costs no network. The browse pages the UI just walked are already in
    ``_opds_cache``, so once they cover ``total`` entries the full catalog can
    be stitched together from memory and persisted. That is what makes a
    machine that is online once stay useful forever after.

    Runs on the caller's thread only long enough to notice it has everything;
    the write itself is small and atomic. Returns True when it wrote.
    """
    if not total:
        return False
    with _opds_lock:
        pages = [
            (key, entry) for key, entry in _opds_cache.items() if _is_browse_key(key)
        ]
    seen, items = set(), []
    for _key, (_ts, _total, page_items) in pages:
        for item in page_items or []:
            name = item.get("name")
            if name and name not in seen:
                seen.add(name)
                items.append(item)
    # Only when the cache genuinely covers the catalog. A partial write would
    # be worse than none: it would satisfy offline_catalog() forever with half
    # a library and no sign that it was half.
    if len(items) < total:
        return False
    return persist_full_catalog(items)


def _offline_catalog_stamped():
    """The best catalog available without touching the network.

    Returns ``(items, source, as_of, stamp)`` where stamp is the epoch seconds
    of what it hands back (when the cache was fetched, or the snapshot's build
    date; 0 when unknown), found from the same one read, and source is "cache", "snapshot" or
    "none", and as_of is an ISO date for the UI to show, or "".

    Cache first, always: it is the fresher of the two and it is what the
    handover rule promises. The snapshot is the floor, not a supplement.
    """
    items, fetched_at = _load_full_catalog()
    if items:
        as_of = ""
        if fetched_at:
            as_of = datetime.datetime.fromtimestamp(fetched_at).date().isoformat()
        return items, "cache", as_of, fetched_at

    from zimi import catalog_snapshot

    if catalog_snapshot.available():
        # The snapshot stores an icon's CONTENT HASH, not a URL: the URL it
        # came from points at a server this machine cannot reach, which is the
        # whole situation. Hand the UI a local path instead, so the same
        # rendering code works without knowing where the catalog came from.
        #
        # Copied, not mutated: entries() returns the module's own list.
        shipped = []
        for entry in catalog_snapshot.entries():
            item = dict(entry)
            digest = item.pop("icon", "")
            if digest:
                item["icon_url"] = "/catalog-icon/" + digest
            shipped.append(item)
        built = catalog_snapshot.built_at()
        stamp = 0
        if built:
            try:
                stamp = datetime.datetime.fromisoformat(built).timestamp()
            except ValueError:
                pass
        return shipped, "snapshot", built, stamp
    return [], "none", "", 0


def offline_catalog():
    """``(items, source, as_of)`` of the best catalog without the network (see _offline_catalog_stamped)."""
    items, source, as_of, _stamp = _offline_catalog_stamped()
    return items, source, as_of


def _offline_catalog_matching_stamped(query):
    """``(items, stamp)``: the catalog on disk (or the package's snapshot),
    narrowed to `query`, and its stamp, from one read."""
    items, _source, _as_of, stamp = _offline_catalog_stamped()
    if not query:
        return items, stamp
    needle = query.lower()
    return [
        it
        for it in items
        if needle in str(it.get("title", "")).lower()
        or needle in str(it.get("name", "")).lower()
    ], stamp


def _offline_catalog_matching(query):
    """The catalog on disk (or the package's snapshot), narrowed to `query`."""
    return _offline_catalog_matching_stamped(query)[0]


def _installed_bases():
    """The date-stripped file names of every book on disk, lower-cased, for
    the catalog's installed mark. A book in another program's folder is
    installed too (the catalog does not offer a second copy), and a split
    book counts under its whole name."""
    from zimi import libfolders

    return {
        _srv._extract_zim_date(zimparts.book_filename(path))[0].lower()
        for path in zimparts.in_folder(_srv.ZIM_DIR) + libfolders.zim_paths()
    }


def _download_installed(download_url, local_bases):
    """Whether a ZIM with this download's name (date aside) is installed."""
    if not download_url:
        return False
    dl_base, _ = _srv._extract_zim_date(download_url.split("/")[-1])
    return dl_base.lower() in local_bases


#: The namespaces an OPDS catalog feed (Kiwix's, another Zimi's) is read with.
_OPDS_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "opds": "http://opds-spec.org/2010/catalog",
    "dc": "http://purl.org/dc/terms/",
}


def _parse_opds_items(root, ns, icon_base, source=""):
    """The entries of an OPDS feed as catalog items. ``icon_base`` completes a
    relative thumbnail link; ``source`` tags every item (community ZIMs)."""
    atom_ns = ns["atom"]
    local_bases = _installed_bases()
    items = []
    for entry in root.findall("atom:entry", ns):
        name = ""
        title = ""
        summary = ""
        language = ""
        category = ""
        author = ""
        date = ""
        article_count = 0
        media_count = 0
        size_bytes = 0
        download_url = ""
        torrent_url = ""
        icon_url = ""

        # Most fields are in the Atom namespace (default)
        _t = lambda tag: entry.findtext(f"{{{atom_ns}}}{tag}") or ""
        name = _t("name")
        title = _t("title")
        summary = _t("summary")
        language = _t("language")
        category = _t("category")
        try:
            article_count = int(_t("articleCount"))
        except (ValueError, TypeError):
            pass
        try:
            media_count = int(_t("mediaCount"))
        except (ValueError, TypeError):
            pass

        # Author is nested: <author><name>...</name></author>
        author_el = entry.find("atom:author/atom:name", ns)
        if author_el is not None and author_el.text and author_el.text != "-":
            author = author_el.text

        # Date from dc:issued
        date_el = entry.find("dc:issued", ns)
        if date_el is not None and date_el.text:
            date = date_el.text[:10]  # Just YYYY-MM-DD

        for link in entry.findall("atom:link", ns):
            rel = link.get("rel", "")
            href = link.get("href", "")
            ltype = link.get("type", "")
            if rel == nearbycatalog.OPDS_ACQUISITION and ltype == "application/x-zim":
                download_url = href
                try:
                    size_bytes = int(link.get("length", "0"))
                except (ValueError, TypeError):
                    pass
            elif rel == nearbycatalog.OPDS_ACQUISITION and ltype == "application/x-bittorrent":
                torrent_url = href
            elif rel == "http://opds-spec.org/image/thumbnail":
                icon_url = icon_base + href if href.startswith("/") else href
        # The icon shipped with the snapshot loads at once and offline; the
        # live one is one round trip to Kiwix per picture.
        from zimi import catalog_snapshot

        shipped_icon = catalog_snapshot.icon_for(name)
        if shipped_icon:
            icon_url = "/catalog-icon/" + shipped_icon

        # Determine if installed by matching download URL filename against local ZIMs
        installed = _download_installed(download_url, local_bases)

        # Normalize language to 2-letter codes (OPDS uses 3-letter)
        if language:
            norm_parts = []
            for lp in language.split(","):
                lp = lp.strip().lower()
                if lp:
                    norm_parts.append(_srv._ISO639_3_TO_1.get(lp, lp))
            language = ",".join(norm_parts)
        item = {
            "name": name,
            "title": title,
            "summary": summary,
            "language": language,
            "category": category,
            "author": author,
            "date": date,
            "article_count": article_count,
            "media_count": media_count,
            "size_bytes": size_bytes,
            "download_url": download_url,
            "icon_url": icon_url,
            "installed": installed,
        }
        if torrent_url:
            item["torrent_url"] = torrent_url
        if source:
            item["source"] = source
        items.append(item)
    return items


def parse_peer_catalog(feed):
    """The items of another Zimi's catalog feed (nearbycatalog.py), read with
    the parser the Kiwix feed uses; ``feed`` is its bytes or its parsed root.
    Links are the peer's own absolute URLs."""
    root = ET.fromstring(feed) if isinstance(feed, (bytes, str)) else feed
    return _parse_opds_items(root, _OPDS_NS, "")


def peer_catalog_rows(xml_bytes):
    """Another Zimi's feed as /list-shaped rows (what the peer pills and the
    Nearby section read), each with the details the feed carries."""
    root = ET.fromstring(xml_bytes)
    atom = "{http://www.w3.org/2005/Atom}"
    exports = {
        (e.findtext(atom + "id") or "")[len("urn:zimi:") :]
        for e in root.findall(atom + "entry")
        if e.findtext(atom + "zimiExport")
    }
    rows = []
    for it in parse_peer_catalog(root):
        file, err = _validate_zim_filename(urlparse(it.get("download_url", "")).path)
        if file is None:
            continue
        stem, _date = _srv._extract_zim_date(file)
        flavour = nearbycatalog.split_name(file)[1]
        row = {
            "file": file,
            "name": stem,
            "title": it.get("title") or stem,
            "description": it.get("summary", ""),
            "language": it.get("language", ""),
            "category": it.get("category", ""),
            "date": it.get("date", ""),
            "flavour": flavour,
            "article_count": it.get("article_count", 0),
            "size_bytes": it.get("size_bytes", 0),
        }
        if it.get("torrent_url"):
            row["torrent_url"] = it["torrent_url"]
        if file in exports:
            row["zimi_export"] = True
        rows.append(row)
    return rows


def _fetch_kiwix_catalog(
    query="", lang="eng", count=20, start=0, _background=False, _internal=False
):
    """Fetch and parse the Kiwix OPDS catalog. Returns (total, items, error).
    Results are cached server-side (24h TTL) to avoid hammering Kiwix.

    Politeness: requests go out gzip-encoded (a 500-entry page is ~44 KB
    compressed vs ~570 KB raw) and, when a cached body exists, conditionally
    (If-None-Match / If-Modified-Since). Kiwix's Varnish answers 304 when
    nothing changed, so a routine revalidation costs them almost nothing.
    A server Cache-Control max-age longer than our TTL is honored.
    `_internal=True` marks machinery calls (maintenance, auto-update, magnet
    manifest, mirror archive) so they neither count as user catalog activity
    nor trigger the thumbnail prefetch.

    Stale-while-revalidate: when a cached copy exists but has expired, the
    stale copy is returned *immediately* (marked stale for the client) and a
    single background thread revalidates it against Kiwix, so the catalog UI
    never blocks on a NAS→Kiwix round trip. A cold cache (no copy at all) still
    fetches synchronously. Background refreshes pass `_background=True` to skip
    the stale-serve shortcut and actually hit the network."""
    global _catalog_stale_ts, _opds_last_fail, _catalog_last_used
    _load_opds_disk_cache()
    if not _background and not _internal:
        # A real consumer (catalog UI via /manage/catalog) touched the
        # catalog: keep the standing maintenance refresh alive for a while.
        _catalog_last_used = time.time()
    cache_key = f"{query}|{lang}|{count}|{start}"
    serve_stale = None
    with _opds_lock:
        cached = _opds_cache.get(cache_key)
        validators = dict(_opds_validators.get(cache_key) or {})
        if cached:
            ts, total, items = cached
            # Honor a server-granted TTL when it is longer than our default
            # (today Kiwix sends max-age=0, so this is our 24h).
            ttl = max(_OPDS_CACHE_TTL, validators.get("ttl") or 0)
            if time.time() - ts < ttl:
                _catalog_stale_ts = None
                return total, items, None
            # Expired but present. Foreground callers get it instantly
            # (stale-while-revalidate); a background refresh falls through to
            # actually re-fetch. Expired entries are kept as the offline
            # fallback — deleted only once a fresh fetch replaces them.
            if not _background:
                _catalog_stale_ts = ts
                serve_stale = (total, items)
        # Cap: evict only one-off search keys. Browse pages are the
        # offline catalog and must survive any amount of searching.
        if len(_opds_cache) > 100:
            for k in [k for k in _opds_cache if not _is_browse_key(k)]:
                del _opds_cache[k]

    if serve_stale is not None:
        # Hand back the stale copy now. Only the update check and the upkeep
        # (_internal) revalidate it: opening the catalog never reaches Kiwix.
        if _internal:
            _kick_catalog_refresh(query, lang, count, start, _internal=True)
        return serve_stale[0], serve_stale[1], None

    if not _background and not _internal:
        # Cold: nothing cached for this page yet. The catalog on disk (or the
        # snapshot in the package) answers now, and nothing is fetched behind
        # it: the update check and the upkeep bring the live one ("refresh
        # only when Zimi does its update check, never on catalog open").
        fallback, fallback_stamp = _offline_catalog_matching_stamped(query)
        if fallback:
            _catalog_stale_ts = fallback_stamp or time.time()
            return len(fallback), fallback[start : start + count], None

    from zimi import p2p as _p2p

    if _p2p.is_offline():
        # The network is not an option: the snapshot answers (matched as the
        # cold path above matches it), or nothing does.
        fallback = _offline_catalog_matching(query)
        return (
            len(fallback),
            fallback[start : start + count],
            None if fallback else "offline",
        )

    params = {"count": str(count), "start": str(start)}
    if query:
        params["q"] = query
    if lang:
        params["lang"] = lang
    url = KIWIX_OPDS_BASE + "?" + urlencode(params)

    headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    if cached:
        # Only revalidate when a cached body exists to fall back on; a 304
        # with nothing cached would leave us empty-handed.
        if validators.get("etag"):
            headers["If-None-Match"] = validators["etag"]
        if validators.get("last_modified"):
            headers["If-Modified-Since"] = validators["last_modified"]
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=15, context=_srv.SSL_CTX) as resp:
            xml_bytes = resp.read()
            resp_headers = getattr(resp, "headers", None)
        if (
            resp_headers is not None
            and (resp_headers.get("Content-Encoding") or "").lower() == "gzip"
        ):
            xml_bytes = gzip.decompress(xml_bytes)
        if resp_headers is not None:
            _note_opds_response_headers(cache_key, resp_headers)
    except urllib.error.HTTPError as e:
        if e.code == 304 and cached:
            # Not modified: the cached copy is still current. Refresh its
            # TTL and keep serving it; Kiwix paid only a header exchange.
            ts, total, items = cached
            with _opds_lock:
                _opds_cache[cache_key] = (time.time(), total, items)
            _opds_failed.discard(cache_key)
            _catalog_stale_ts = None
            _persist_opds_cache()
            # A 304 is still a real network round trip made for a real
            # reason — as valid a piggyback moment as a 200 (below).
            _kick_magnet_resolution()
            return total, items, None
        _opds_last_fail = time.time()
        _opds_failed.add(cache_key)
        log.warning("OPDS fetch failed: %s", e)
        if cached:
            ts, total, items = cached
            _catalog_stale_ts = ts
            log.info("Serving stale catalog from %s", time.ctime(ts))
            return total, items, None
        return 0, [], "Catalog fetch failed"
    except Exception as e:
        _opds_last_fail = time.time()
        _opds_failed.add(cache_key)
        log.warning("OPDS fetch failed: %s", e)
        if cached:
            # Offline: a day-old catalog beats an error page (post-world:
            # this is how the library stays browsable with no internet).
            ts, total, items = cached
            _catalog_stale_ts = ts
            log.info("Serving stale catalog from %s", time.ctime(ts))
            return total, items, None
        return 0, [], "Catalog fetch failed"

    # Parse OPDS (Atom) XML
    ns = _OPDS_NS
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as e:
        _opds_failed.add(cache_key)
        log.warning("OPDS parse failed: %s", e)
        return 0, [], "Catalog parse failed"

    # Total results — Kiwix puts this in the Atom namespace (not OpenSearch)
    atom_ns = ns["atom"]
    total_el = root.find(f"{{{atom_ns}}}totalResults")
    if total_el is None:
        total_el = root.find(".//{http://a9.com/-/spec/opensearch/1.1/}totalResults")
    try:
        total = int(total_el.text or "0") if total_el is not None else 0
    except (ValueError, TypeError):
        total = 0

    items = _parse_opds_items(root, ns, "https://library.kiwix.org")
    for item in items:
        # The feed links the .zim itself; its metalink, beside it, is where the mirrors and the torrent are found.
        if item["download_url"].endswith(".zim"):
            item["download_url"] += ".meta4"

    with _opds_lock:
        _opds_cache[cache_key] = (time.time(), total, items)
    _opds_failed.discard(cache_key)
    _catalog_stale_ts = None
    _persist_opds_cache()
    if not _internal:
        # Warm thumbnails only off user-facing fetches; headless machinery
        # (maintenance, auto-update) should not pull images nobody views.
        _prefetch_thumbs(items)
    # The catalog just crossed the network for a real reason — resolve any
    # missing magnets off the back of it (never triggers its own catalog
    # fetch; see _kick_magnet_resolution). Deliberately NOT on the
    # stale-serve or failure paths above: those make no successful network
    # contact, so they earn no follow-on traffic.
    _kick_magnet_resolution()
    return total, items, None


# ── community ZIMs ────────────────────────────────────────────────────────
# Kiwix's community library (kiwix/operations#822) is a second OPDS catalog, a
# few dozen entries. Its items join the main catalog's last page, tagged
# source "community", so search, categories and downloads treat them as any
# other. They are read from memory, the copy on disk, or the snapshot shipped
# in the package: opening the catalog never reaches the network. The copy is
# refreshed only by the update check and the standing upkeep (refresh_community):
# one conditional request (ETag), and a failure waits longer each time.
COMMUNITY_OPDS_URL = COMMUNITY_OPDS_BASE + "/catalog/v2/entries?count=500"
COMMUNITY_SOURCE = "community"
_COMMUNITY_TTL = 86400  # a copy younger than this is not asked for again
_COMMUNITY_TIMEOUT_S = 15
_COMMUNITY_BACKOFF_S = 3600  # after one failure; doubled for each more, up to a day
_COMMUNITY_BACKOFF_MAX_S = 86400
_community = None  # {"at", "items", "etag", "fails", "next_try"}
_community_lock = threading.Lock()


def _community_path():
    return os.path.join(_srv.ZIMI_DATA_DIR, "catalog_community.json")


def _community_state():
    """The community catalog as last kept: memory, else disk, else the snapshot
    shipped in the package (``at`` 0: never fetched here)."""
    global _community
    with _community_lock:
        if _community is not None:
            return _community
    try:
        with open(_community_path(), encoding="utf-8") as f:
            data = json.load(f)
        state = {
            "at": float(data["at"]),
            "items": list(data["items"]),
            "etag": str(data.get("etag") or ""),
            "fails": int(data.get("fails") or 0),
            "next_try": float(data.get("next_try") or 0),
        }
    except (OSError, ValueError, KeyError, TypeError):
        from zimi import catalog_snapshot

        state = {"at": 0.0, "items": catalog_snapshot.community_entries(), "etag": "", "fails": 0, "next_try": 0.0}
    with _community_lock:
        if _community is None:
            _community = state
        return _community


def _community_save(state):
    global _community
    with _community_lock:
        _community = state
    try:
        _srv._atomic_write_json(_community_path(), state)
    except OSError as e:
        log.debug("community catalog persist failed: %s", e)


def parse_community(xml_bytes):
    """The items of the community feed's XML."""
    ns = {"atom": "http://www.w3.org/2005/Atom", "dc": "http://purl.org/dc/terms/"}
    return _parse_opds_items(ET.fromstring(xml_bytes), ns, COMMUNITY_OPDS_BASE, COMMUNITY_SOURCE)


def refresh_community():
    """Ask the community catalog whether it changed: one conditional request,
    never more than once a day, and after a failure not again until a longer
    wait has passed. True when new entries arrived. Called by the update check
    and the standing upkeep only."""
    from zimi import p2p as _p2p

    if _p2p.is_offline():
        return False
    state = dict(_community_state())
    now = time.time()
    if now < state["next_try"] or now - state["at"] < _COMMUNITY_TTL:
        return False
    headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    if state["etag"] and state["at"]:
        headers["If-None-Match"] = state["etag"]
    try:
        req = urllib.request.Request(COMMUNITY_OPDS_URL, headers=headers)
        with urllib.request.urlopen(req, timeout=_COMMUNITY_TIMEOUT_S, context=_srv.SSL_CTX) as resp:
            body = resp.read()
            if (resp.headers.get("Content-Encoding") or "").lower() == "gzip":
                body = gzip.decompress(body)
            etag = resp.headers.get("ETag") or ""
        items = parse_community(body)
    except urllib.error.HTTPError as e:
        if e.code == 304 and state["at"]:
            _community_save({**state, "at": now, "fails": 0, "next_try": 0.0})
            return False
        return _community_failed(state, now, e)
    except Exception as e:
        return _community_failed(state, now, e)
    _community_save({"at": now, "items": items, "etag": etag, "fails": 0, "next_try": 0.0})
    return True


def _community_failed(state, now, err):
    fails = state["fails"] + 1
    wait = min(_COMMUNITY_BACKOFF_S * 2 ** (fails - 1), _COMMUNITY_BACKOFF_MAX_S)
    log.warning("Community catalog refresh failed (next try in %d s): %s", wait, loggable(err))
    _community_save({**state, "fails": fails, "next_try": now + wait})
    return False


def community_items(query="", lang=""):
    """The community catalog's items matching ``query`` (title, name or summary)
    and ``lang`` (a 3-letter code or the 2-letter one). Never fetches."""
    items = _community_state()["items"]
    needle = query.lower()
    short = _srv._ISO639_3_TO_1.get(lang, lang)
    local_bases = _installed_bases()
    return [
        {**it, "installed": _download_installed(it["download_url"], local_bases)}
        for it in items
        if (
            not needle
            or needle in it["title"].lower()
            or needle in it["name"].lower()
            or needle in it["summary"].lower()
        )
        and (not lang or short in it["language"].split(","))
    ]


def _note_opds_response_headers(cache_key, headers):
    """Record HTTP validators and any server-granted TTL for a catalog page.

    Kiwix's Varnish sends an ETag and max-age=0/must-revalidate today; if it
    ever grants a max-age longer than our 24h TTL we honor theirs instead."""
    try:
        val = {}
        etag = headers.get("ETag")
        if etag:
            val["etag"] = etag
        lm = headers.get("Last-Modified")
        if lm:
            val["last_modified"] = lm
        m = re.search(r"max-age=(\d+)", headers.get("Cache-Control") or "")
        if m and int(m.group(1)) > _OPDS_CACHE_TTL:
            val["ttl"] = int(m.group(1))
        with _opds_lock:
            if val:
                _opds_validators[cache_key] = val
            else:
                _opds_validators.pop(cache_key, None)
    except Exception as e:
        log.debug("catalog validator capture failed: %s", e)


def _catalog_refresh_wanted():
    """Does this instance actually consume a fresh catalog?"""
    from zimi import p2p as _p2p

    if _p2p.is_torrent_enabled() and _p2p.is_mirror_enabled():
        return True  # mirrors hold the full catalog plus the torrent archive
    if getattr(_srv, "_auto_update_enabled", _auto_update_enabled):
        return True  # update checks match installed ZIMs against the catalog
    return (time.time() - _catalog_last_used) < _CATALOG_USED_WINDOW


def maintenance_catalog_refresh():
    """Standing 12h catalog upkeep, gated on actual need.

    Idle instances (no Mirror mode, no auto-update, catalog not browsed in a
    week) skip the fetch entirely, so a fleet of unattended Zimis puts zero
    standing load on kiwix.org. The stale-while-revalidate path still
    refreshes on the next real use, and a needed refresh is a conditional
    request that usually ends in a 304."""
    global _magnet_network_ok
    # Reaching here means a maintenance pass is underway — the earliest
    # moment magnet resolution may use the network. Flipped even when the
    # catalog refresh below is skipped as idle: resolving from a STALE
    # cached page costs kiwix.org zero catalog requests, and the .torrent
    # downloads themselves are finite (once per installed ZIM, then
    # recorded in the manifest forever). What stays forbidden is the boot
    # window — server startup happens daily on desktops; maintenance
    # passes start hours later and are jittered.
    _magnet_network_ok = True
    if not _catalog_refresh_wanted():
        log.debug("maintenance: catalog refresh skipped (idle instance)")
        return False
    _full_catalog()  # the pages the catalog view reads, each revalidated if stale
    refresh_community()
    return True


_thumb_prefetch_started = False


def _prefetch_thumbs(items, limit=200, spacing=0.15):
    """Warm the thumbnail disk cache in the background so catalog browsing
    doesn't trickle images in one at a time. Once per server run, gently
    paced (~7/s), capped, and skips everything already cached."""
    global _thumb_prefetch_started
    if _thumb_prefetch_started:
        return
    _thumb_prefetch_started = True
    urls = []
    for it in items or []:
        u = it.get("icon_url")
        if u and u.startswith("https://"):  # a shipped icon needs no warming
            urls.append(u)
        if len(urls) >= limit:
            break
    if not urls:
        return

    def _run():
        import hashlib as _hl

        fetched = 0
        for u in urls:
            key = _hl.md5(u.encode()).hexdigest()
            if os.path.exists(os.path.join(_thumb_dir(), key)):
                continue
            data, _ct = _fetch_thumb(u)
            if data:
                fetched += 1
            time.sleep(spacing)
        if fetched:
            log.info("Thumbnail prefetch: %d cached", fetched)

    threading.Thread(target=_run, daemon=True, name="thumb-prefetch").start()


_mirror_sync_lock = threading.Lock()
# Live progress for the settings UI: {"phase": "seeding"|"archiving"|None,
# "done": int, "total": int}
_mirror_progress = {"phase": None, "done": 0, "total": 0}


def _set_mirror_progress(phase, done=0, total=0):
    _mirror_progress["phase"] = phase
    _mirror_progress["done"] = done
    _mirror_progress["total"] = total


def mirror_sync():
    """True mirror mode: seed every installed ZIM, not just ones we
    downloaded over BT. Sources, in order: the saved .torrent files from
    past downloads (works fully offline), then <download_url>.torrent for
    catalog entries whose dated filename exactly matches an installed
    file. The engine hash-checks the existing file and seeds without
    re-downloading. Returns how many torrents were added."""
    from zimi import p2p as _p2p

    if not (_p2p.is_torrent_enabled() and _p2p.is_mirror_enabled()):
        return 0
    if not _mirror_sync_lock.acquire(blocking=False):
        return 0  # already running (startup + toggle + maintenance overlap)
    try:
        return _mirror_sync_locked(_p2p)
    finally:
        _mirror_sync_lock.release()


def _mirror_sync_locked(_p2p):
    if _p2p.should_pause_for_disk_pressure(_srv.ZIM_DIR):
        log.info("Mirror sync skipped: disk pressure")
        return 0
    backend = _p2p.get_backend(data_dir=_srv.ZIMI_DATA_DIR)
    if backend is None:
        return 0

    # What the sidecar already manages, by target file basename
    managed = set()
    try:
        for raw in backend.list_managed():
            for f in raw.get("files", []):
                managed.add(os.path.basename(f.get("path", "")))
    except Exception as e:
        log.debug("mirror: list_managed failed: %s", e)
        return 0

    installed = {
        os.path.basename(path)
        for path in glob.glob(os.path.join(_srv.ZIM_DIR, "*.zim"))
    }
    saved = _get_torrent_metadata()

    # Catalog lookup (stale copy is fine — that's the post-world path)
    catalog_urls = {}
    try:
        _total, items, _err = _fetch_kiwix_catalog("", "eng", 500, 0, _internal=True)
        catalog_urls = _catalog_zim_urls(items)
    except Exception:
        pass

    added = 0
    todo = sorted(installed - managed)
    _set_mirror_progress("seeding", 0, len(todo))
    for _mi, filename in enumerate(todo):
        _set_mirror_progress("seeding", _mi + 1, len(todo))
        source = _torrent_source_for(filename, saved.get(filename), catalog_urls=catalog_urls)
        if not source or not _engine_can_carry(backend, filename):
            continue
        try:
            # Verify the existing file, then seed it — never fetch. That's
            # libtorrent's native behavior when save_path points at the
            # installed file; mirrors seed without a cap.
            backend.add_torrent(
                source, dest_dir=_srv.ZIM_DIR, options=_select_options(filename) or None
            )
            added += 1
            record_seed(filename, origin="mirror")
        except Exception as e:
            log.debug("mirror: add %s failed: %s", filename, e)
    _set_mirror_progress(None)
    if added:
        log.info("Mirror mode: seeding %d installed ZIM(s)", added)
    return added


_catalog_torrents_archived = False


def _archive_one_torrent(url, dest, max_bytes, redirects=True):
    """Keep one .torrent at ``dest``. Returns the bytes kept, 0 when it was
    not a torrent or could not be fetched. ``redirects=False`` for a LAN
    peer: one that passed the LAN-host check must not send us elsewhere."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        opened = (
            urllib.request.urlopen(req, timeout=TORRENT_FETCH_TIMEOUT_S, context=_srv.SSL_CTX)
            if redirects
            else _NO_REDIRECT_OPENER.open(req, timeout=TORRENT_FETCH_TIMEOUT_S)
        )
        with opened as resp:
            data = resp.read(max_bytes + 1)
        # bencoded dict or it isn't a torrent (error pages, redirects)
        if not data.startswith(b"d") or len(data) > max_bytes:
            return 0
        tmp = dest + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, dest)
        return len(data)
    except Exception as e:
        log.debug("torrent archive: %s failed: %s", os.path.basename(dest), e)
        return 0


def _archive_streetzim_torrents(tdir, spacing, max_bytes):
    """Mirror mode holds the item torrent of every current StreetZim build,
    under the build's own name like the catalog's, from the listing already
    on hand (a machine that has none holds none). Returns how many it kept."""
    from zimi import p2p as _p2p
    from zimi import streetzim

    if _p2p.is_offline():
        return 0
    items = streetzim.get(allow_refresh=False)[0]
    todo = []
    for it in items:
        found = streetzim.torrent_for_url(it.get("download_url", ""))
        dest = os.path.join(tdir, found[1] + ".torrent") if found else ""
        if found and not os.path.exists(dest):
            todo.append((found[0], dest))
    kept = 0
    for url, dest in todo:
        if _archive_one_torrent(url, dest, max_bytes):
            kept += 1
        time.sleep(spacing)
    return kept


def archive_catalog_torrents(spacing=0.4, _max_bytes=_srv.TORRENT_MAX_BYTES):
    """Mirror-mode duty: hold the .torrent for EVERY catalog item, not just
    installed ones — ~40-80 MB total for the full Kiwix catalog (measured
    avg ~34 KB each). With the persisted catalog and DHT this makes a
    mirror node a complete post-world index: any ZIM can be fetched,
    verified, and re-seeded with zero internet. Paced politely, skips
    files already archived (dated names make this incremental), runs once
    per server run and only when mirror mode is on."""
    global _catalog_torrents_archived
    from zimi import p2p as _p2p

    if _catalog_torrents_archived:
        return 0
    if not (_p2p.is_torrent_enabled() and _p2p.is_mirror_enabled()):
        return 0
    _catalog_torrents_archived = True

    tdir = _srv.torrents_dir()
    os.makedirs(tdir, exist_ok=True)

    # Full catalog, all pages (English slice, as before).
    catalog = _full_catalog("eng")
    if not catalog:
        _catalog_torrents_archived = False  # retry next run
        return _archive_streetzim_torrents(tdir, spacing, _max_bytes)
    urls = {f: u + ".torrent" for f, u in _catalog_zim_urls(catalog).items()}

    fetched = 0
    fetched_bytes = 0
    _todo = sorted(urls.items())
    _set_mirror_progress("archiving", 0, len(_todo))
    for _ai, (filename, turl) in enumerate(_todo):
        _set_mirror_progress("archiving", _ai + 1, len(_todo))
        dest = os.path.join(tdir, filename + ".torrent")
        if os.path.exists(dest):
            continue
        got = _archive_one_torrent(turl, dest, _max_bytes)
        if got:
            fetched += 1
            fetched_bytes += got
        time.sleep(spacing)
    fetched += _archive_streetzim_torrents(tdir, spacing, _max_bytes)
    _set_mirror_progress(None)
    if fetched:
        log.info(
            "Catalog torrent archive: %d fetched (%.1f MB), %d total held",
            fetched,
            fetched_bytes / 1024 / 1024,
            len(os.listdir(tdir)),
        )
    return fetched


def _seed_file(backend, raw, path, *, gone=False):
    """The library file name an engine row seeds, or None. A torrent saved
    in the library seeds that file; a client the operator runs may instead
    seed its own finished copy of one (the library is not mapped), which
    counts as the same seed. ``gone`` asks for those whose library file is
    no longer there, which only the ledger can vouch were seeds."""
    if not path or not path.endswith(".zim"):
        return None
    fname = os.path.basename(path)
    if os.path.normpath(os.path.dirname(path)) == os.path.normpath(_srv.ZIM_DIR):
        return fname if not gone or not os.path.exists(path) else None
    if not backend.external or raw.get("seeder") not in ("true", True):
        return None
    in_lib = os.path.exists(os.path.join(_srv.ZIM_DIR, fname))
    if gone:
        return fname if not in_lib and fname in _seed_ledger() else None
    return fname if in_lib else None


def apply_seed_policy():
    """Make the CURRENT seed settings govern every live library seed — and
    enforce the ratio cap in the ledger, the sole cap authority.

    Seeds run uncapped at the engine layer (a re-seed's engine-side ratio
    would measure upload against THIS SESSION's download, which is zero
    for a hash-checked library file — so any positive engine cap stopped
    the seed the moment a real peer took a piece). This function — at
    startup, on settings changes, and every maintenance pass — does the
    honest bookkeeping instead:

    - adopts live library seeds the ledger doesn't know (pre-ledger
      installs) so they gain intent + accounting;
    - accumulates uploaded bytes per file across sessions in the ledger;
    - stops seeds once cumulative upload >= cap x file size (unless
      Mirror is on — mirrors seed without a cap), removing their intent;
    - with seeding off entirely, stops all library seeds (files and the
      ledger's intent stay; see apply_seed_settings).

    Returns how many seeds were updated or stopped."""
    from zimi import p2p as _p2p

    backend = _p2p.peek_backend()
    if backend is None:
        return 0
    mirror = _p2p.is_mirror_enabled()
    cap = _p2p.get_seed_ratio_cap()
    seeding = _p2p.is_seeding_enabled() and (mirror or cap > 0)
    try:
        entries = backend.list_managed()
    except Exception:
        return 0
    with _seed_ledger_lock:
        ledger = _seed_ledger()
        ledger_dirty = False
        changed = 0
        for raw in entries:
            if raw.get("status") not in (None, "active", "waiting", "paused"):
                continue
            for f in raw.get("files", []):
                fname = _seed_file(backend, raw, f.get("path", ""))
                if not fname:
                    continue
                gid = raw.get("gid", "")
                try:
                    if not seeding:
                        # Stopped, not forgotten: the intent stays, so turning
                        # seeding back on re-seeds it (apply_seed_settings), and
                        # startup leaves it alone while seeding is off.
                        backend.remove(gid, delete_files=True)
                        changed += 1
                        break

                    # Adopt seeds the ledger doesn't know, then account upload.
                    entry = ledger.get(fname)
                    if entry is None:
                        entry = {
                            "added": time.time(),
                            "origin": "mirror" if mirror else "download",
                            "uploaded": 0,
                        }
                        ledger[fname] = entry
                        ledger_dirty = True
                    up_now = int(raw.get("uploadLength", 0) or 0)
                    total = int(raw.get("totalLength", 0) or 0)
                    if entry.get("last_gid") == gid:
                        delta = up_now - int(entry.get("last_up", 0) or 0)
                    else:
                        delta = up_now  # new engine session for this file
                    if delta > 0:
                        entry["uploaded"] = int(entry.get("uploaded", 0) or 0) + delta
                        ledger_dirty = True
                    if entry.get("last_gid") != gid or entry.get("last_up") != up_now:
                        entry["last_gid"] = gid
                        entry["last_up"] = up_now
                        ledger_dirty = True

                    # The cap, in bytes uploaded over the file's lifetime.
                    if not mirror and total > 0 and entry["uploaded"] >= cap * total:
                        backend.remove(gid, delete_files=True)
                        del ledger[fname]
                        ledger_dirty = True
                        changed += 1
                        log.info(
                            "Seed cap reached for %s (%.1fx of %d bytes) — stopped",
                            fname,
                            entry["uploaded"] / total,
                            total,
                        )
                except Exception:
                    pass
                break
        if ledger_dirty:
            try:
                os.makedirs(os.path.dirname(_seed_ledger_path()), exist_ok=True)
                _srv._atomic_write_json(_seed_ledger_path(), ledger)
            except Exception as e:
                log.debug("seed ledger save failed: %s", e)
    if changed:
        log.info(
            "Seed policy pass: %d seed(s) %s",
            changed,
            "stopped" if not seeding else "updated/stopped",
        )
    return changed


# Upload accounting cadence. The engine only counts upload per session, so
# the ledger must sample often to stay truthful: a 12h-only sample lost up to
# 12h of upload at every restart (undercount -> the cap overshoots). At 30s
# the books are near-continuous, cap enforcement reacts within half a
# minute, and a clean shutdown flushes the tail — worst case after a power
# cut is ~30s of unaccounted upload.
_SEED_ACCOUNTING_INTERVAL = 30.0


def apply_seed_settings():
    """The seed settings just changed: govern the live seeds by them, then
    re-add what the ledger intends and is not running (seeding back on, a
    ratio raised). Off then on used to lose every seed for good."""
    changed = apply_seed_policy()
    return changed + reseed_from_ledger()


def seed_accounting_loop():
    """Daemon loop: account upload + enforce the cap every 30s."""
    while True:
        time.sleep(_SEED_ACCOUNTING_INTERVAL)
        try:
            apply_seed_policy()
        except Exception as e:
            log.debug("seed accounting tick failed: %s", e)


def flush_seed_accounting():
    """Final accounting pass before the engine goes down, so a clean
    shutdown loses none of the session's upload. Skips straight out when
    the engine is already dead."""
    from zimi import p2p as _p2p

    backend = _p2p.peek_backend()
    if backend is None or not backend.is_alive():
        return
    try:
        apply_seed_policy()
    except Exception:
        pass


def stop_mirror_seeds():
    """Mirror off: stop the MIRROR seeds, keep everything else.

    Seeds are told apart by their recorded ledger origin, not by any
    engine-side option (every seed runs uncapped now). Regular
    ratio-capped seeding continues untouched, and the ZIMs + torrent
    archive stay on disk — flipping Mirror back on re-seeds instantly.
    Turning a toggle off never deletes a backup."""
    from zimi import p2p as _p2p

    backend = _p2p.peek_backend()
    if backend is None:
        return 0
    removed = 0
    try:
        entries = backend.list_managed()
    except Exception:
        return 0
    # Every seed runs uncapped now (Zimi enforces caps in the ledger), so
    # the old "uncapped = mirror" option test can't discriminate. The
    # ledger's recorded origin can: stop what Mirror created, keep personal.
    ledger = _seed_ledger()
    for raw in entries:
        for f in raw.get("files", []):
            fname = _seed_file(backend, raw, f.get("path", ""))
            if fname:
                if ledger.get(fname, {}).get("origin") == "mirror":
                    try:
                        backend.remove(raw.get("gid", ""), delete_files=True)
                        removed += 1
                        unrecord_seed(fname)
                    except Exception:
                        pass
                break
    if removed:
        log.info("Mirror off: stopped %d mirror seed(s); archive kept", removed)
    return removed


def retire_stale_seeds():
    """Drop sidecar torrents whose library file is gone — an update
    replaced it, or the user deleted the ZIM. Without this, the engine keeps
    advertising (and hash-check failing) old versions forever. Only
    library seeds are touched (an operator's client may seed its own copy
    of one: see _seed_file); staging transfers belong to the download
    machinery. Returns how many were removed."""
    from zimi import p2p as _p2p

    backend = _p2p.peek_backend()
    if backend is None:
        return 0
    removed = 0
    try:
        entries = backend.list_managed()
    except Exception:
        return 0
    for raw in entries:
        for f in raw.get("files", []):
            fname = _seed_file(backend, raw, f.get("path", ""), gone=True)
            if fname:
                try:
                    backend.remove(raw.get("gid", ""), delete_files=True)
                    removed += 1
                    unrecord_seed(fname)
                    log.info("Retired stale seed: %s", fname)
                except Exception:
                    pass
                break
    return removed


def _find_previous_version(filename):
    """Return the newest already-installed version of the same ZIM as
    `filename` (matching base name, different date stamp), or None.

    Uses the same base-name derivation as the update detector in
    _enqueue_zim_download so "is an update" and "which old file to reuse"
    can never disagree. Date-stamped names sort lexically by date, so the
    max is the most recent — the best delta source (closest content).
    """
    # Either date shape: Kiwix's _YYYY-MM and StreetZim's -YYYY-MM-DD.
    name_prefix, date = _srv._extract_zim_date(filename)
    if not date or not os.path.isdir(_srv.ZIM_DIR):
        return None  # not a date-stamped name → no versioned predecessor
    candidates = [
        f
        for f in os.listdir(_srv.ZIM_DIR)
        if f != filename
        and f.endswith(".zim")
        and _srv._extract_zim_date(f)[1] is not None
        and _srv._extract_zim_date(f)[0] == name_prefix
        and os.path.isfile(os.path.join(_srv.ZIM_DIR, f))
    ]
    return max(candidates) if candidates else None


def _prepare_delta_staging(dl, staging_dir):
    """Delta update via BitTorrent piece reuse.

    When updating a ZIM, copy the previous version into the staging dir under
    the NEW filename before the torrent is added. libtorrent then hash-checks
    that pre-seeded file and salvages every piece the two versions share —
    Wikipedia monthlies overlap heavily, so only the changed pieces download.
    Zero new infra: the honest-seeding path already relies on libtorrent
    hash-checking an existing file, so this just points that mechanism at the
    old version.

    Fail-soft by construction: not an update, no predecessor, no disk space,
    an existing staging partial (a resume — never clobber it), or any copy
    error all leave staging untouched, and the caller does a normal full
    download. Sets dl['delta_from'] only when a copy actually happened.
    """
    if not dl.get("is_update"):
        return
    old = _find_previous_version(dl["filename"])
    if not old:
        return
    staged = os.path.join(staging_dir, dl["filename"])
    if os.path.exists(staged):
        return  # a resume already has staged data — don't overwrite it
    old_path = os.path.join(_srv.ZIM_DIR, old)
    try:
        old_size = os.path.getsize(old_path)
    except OSError:
        return
    # A delta copy needs room for a full second copy of the old file in
    # staging (staging may sit on a different filesystem than ZIM_DIR, so
    # measure the staging target, not ZIM_DIR).
    try:
        os.makedirs(staging_dir, exist_ok=True)
        free = shutil.disk_usage(staging_dir).free
    except OSError:
        return
    if free < old_size + _DISK_FLOOR_BYTES:
        log.info(
            "delta-update: not enough staging space to pre-seed %s from %s "
            "(%s free, %s needed) — full download",
            dl["filename"],
            old,
            _fmt_gb(free),
            _fmt_gb(old_size + _DISK_FLOOR_BYTES),
        )
        return
    try:
        # v1: plain copy. A reflink (cp --reflink / clonefile) would make this
        # near-instant and space-free on APFS/btrfs, but shutil.copyfile is
        # portable and correct; reflink is a later optimization.
        shutil.copyfile(old_path, staged)
    except Exception as e:
        log.info(
            "delta-update: pre-seed copy of %s failed (%s) — full download",
            dl["filename"],
            e,
        )
        try:
            os.remove(staged)
        except OSError:
            pass
        return
    dl["delta_from"] = old
    log.info(
        "delta-update: pre-seeded staging for %s from %s (%s) — libtorrent "
        "will salvage unchanged pieces",
        dl["filename"],
        old,
        _fmt_gb(old_size),
    )


# Set by an atexit hook registered in server.py, before the engine is torn
# down. A stopped engine at exit means "resume next start"; a stopped engine
# any other time means somebody turned BitTorrent off, and the download must
# carry on over HTTP.
_exiting = False


def note_exiting():
    global _exiting
    _exiting = True


# How many engines one download will try before HTTP: the first, and the
# next two a person switches to while it runs.
ENGINE_RESTARTS = 3
# A client the operator runs (in its own container, behind a VPN) restarts now
# and then: this long of failed status polls in a row before HTTP takes over.
STATUS_FAIL_S = 120


# Why a download is on HTTP instead of BitTorrent: a short code on the record
# (the row maps it to a line in the person's language) and one info line in the
# server log. "switched" and "off" (BitTorrent turned off) are the person's own
# choices and get no line in the row.
BT_FALLBACK_CODES = (
    "off",
    "no_engine",
    "no_torrent",
    "cant_carry",
    "no_peers",
    "stalled",
    "engine_error",
    "restarts",
    "partial",
    "switched",
)


BT_FALLBACK_SILENT = ("off", "switched")


def fallback_row_key(dl):
    """The i18n key of the line a row shows for why it is on HTTP, "" when it
    shows none (on BitTorrent, no reason, or the person's own choice). The row
    holds no list of codes: whatever key arrives is looked up and shown."""
    code = dl.get("fallback")
    if not code or code in BT_FALLBACK_SILENT or dl.get("_source") == "bt":
        return ""
    return "dl_fb_" + code


def _why_not_bt(backend, torrent_url, torrent_enabled):
    """The fallback code for a download that cannot start on BitTorrent."""
    if not backend:
        return "no_engine" if torrent_enabled else "off"
    if not torrent_url:
        return "no_torrent"
    return "cant_carry"


def _http_partial_bytes(tmp_dest):
    """Bytes an earlier HTTP attempt left in the download's .tmp (0 when none)."""
    try:
        return os.path.getsize(tmp_dest)
    except OSError:
        return 0


# Where the built-in engine keeps an HTTP partial while it checks and finishes
# it: beside the download, so no copy and no second filesystem, under a name
# the HTTP resume never reads. The engine may grow the file to full size with
# holes; only _reclaim_held_partial hands it back to HTTP, cut to what verifies.
BT_HELD_SUFFIX = ".bt.tmp"
PIECE_HASH_LEN = 20  # a v1 piece hash is one SHA-1


def _torrent_bytes(source):
    """The .torrent's bytes for a URL or a local path; None for a magnet."""
    if source.startswith("magnet:"):
        return None
    if source.startswith(("http://", "https://")):
        from zimi import p2p as _p2p

        return _p2p.fetch_torrent_bytes(source)
    with open(source, "rb") as f:
        return f.read()


def _torrent_span(data, filename):
    """Where ``filename`` sits in a v1 torrent's byte stream: offset, length,
    piece_length, pieces, and name (the single file's own name; None in a
    multi-file torrent). None when the torrent does not hold it."""
    try:
        info = _bdecode(data)[0][b"info"]
        span = {"piece_length": int(info[b"piece length"]), "pieces": info[b"pieces"]}
        if b"files" not in info:
            span.update(offset=0, length=int(info[b"length"]), name=info[b"name"].decode())
            return span
        offset = 0
        for f in info[b"files"]:
            if f[b"path"] and f[b"path"][-1] == filename.encode():
                span.update(offset=offset, length=int(f[b"length"]), name=None)
                return span
            offset += int(f[b"length"])
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, UnicodeDecodeError):
        pass
    return None


def _verified_prefix(path, span, max_pieces=None):
    """How many bytes at the start of the file at ``path`` are this torrent's
    file: the head before its first whole piece (shared with the file before
    it, so only an HTTP fetch can have put bytes there), then each whole piece
    in turn while it hashes to the torrent's. 0 when the first whole piece
    does not, or none fits."""
    import hashlib

    pl, off = span["piece_length"], span["offset"]
    size = min(os.path.getsize(path), span["length"])
    k = -(-off // pl)  # the first piece that starts inside the file
    head = start = k * pl - off
    good = 0
    with open(path, "rb") as f:
        f.seek(start)
        while start + pl <= size and (max_pieces is None or good < max_pieces):
            want = span["pieces"][PIECE_HASH_LEN * k : PIECE_HASH_LEN * (k + 1)]
            if hashlib.sha1(f.read(pl)).digest() != want:
                break
            good, k, start = good + 1, k + 1, start + pl
    return head + good * pl if good else 0


def _bt_home_for_partial(backend, dl, tmp_dest, torrent_url, staging_dir):
    """Hand bytes already downloaded to the engine, so its check keeps every
    piece they hold and only the rest comes from the swarm. Returns:

    a dict (dest_dir, options, path, span): add the torrent with these and the
        engine checks the bytes where they now are;
    {}: they are not this torrent's file (or under one piece): BitTorrent
        starts clean, and they stay for HTTP until the torrent completes;
    None: this engine cannot take them over; HTTP finishes the file.
    """
    held = dl["dest"] + BT_HELD_SUFFIX
    src = held if os.path.exists(held) else tmp_dest
    try:
        data = _torrent_bytes(torrent_url)
        span = _torrent_span(data, dl["filename"]) if data else None
        kept = _verified_prefix(src, span, max_pieces=1) if span else 0
    except Exception as e:
        log.info("BT: cannot read %s's torrent to take over its partial: %s", dl["filename"], e)
        return None
    if span is None:
        return None
    if not kept:
        log.info(
            "BT: the bytes already downloaded for %s are not the torrent's file; "
            "it starts clean and they stay until it finishes",
            dl["filename"],
        )
        return {}
    try:
        home = backend.take_partial(
            src, held=held, torrent_name=span["name"], staging_dir=staging_dir
        )
    except Exception as e:
        log.info("BT: %s could not take %s's partial: %s", backend, dl["filename"], e)
        home = None
    if home:
        home["span"] = span
    return home


def _reclaim_held_partial(dl, tmp_dest, span=None):
    """Before HTTP carries a download on: bytes the built-in engine was
    holding go back to the HTTP partial, cut to the prefix that verifies, so an
    HTTP resume only ever appends to good bytes. Left alone when the torrent
    cannot be read (a later attempt reclaims it)."""
    held = dl["dest"] + BT_HELD_SUFFIX
    if not os.path.exists(held):
        return
    try:
        if os.path.exists(tmp_dest):
            os.remove(held)  # HTTP has its own; never two partials
            return
        if span is None:
            data = _torrent_bytes(_resolve_torrent_url(dl["url"]) or "")
            span = _torrent_span(data, dl["filename"]) if data else None
        keep = _verified_prefix(held, span) if span else 0
        if keep:
            os.truncate(held, keep)
            os.replace(held, tmp_dest)
        else:
            os.remove(held)
        log.info(
            "BT: %s goes on over HTTP from %s already verified",
            dl["filename"],
            _fmt_gb(keep),
        )
    except Exception as e:
        log.warning("BT: could not hand %s's partial back to HTTP: %s", dl["filename"], e)


def _drop_partials(dl, tmp_dest):
    """The download is over (done or cancelled): no partial of it stays."""
    for path in (tmp_dest, dl["dest"] + BT_HELD_SUFFIX):
        try:
            os.remove(path)
        except OSError:
            pass


def _checked_bytes(dl, status, key):
    """Once the engine's check of what was already on disk is over, the bytes
    it kept, recorded once under ``key``. None until then (and after)."""
    if key in dl or status.get("checking") or status.get("state") == "paused":
        return None
    dl[key] = status.get("completed_bytes", 0)
    return dl[key]


def _bt_give_up(backend, tid, dl, home):
    """Take a torrent out of the engine because HTTP carries the file on. An
    external client deletes its data on removal, so when it was handed an HTTP
    partial the torrent leaves without its files and the file is brought back
    beside the download, where _reclaim_held_partial cuts it to what verifies
    (never an append after holes). Anything else goes with its files."""
    kept = (home or {}).get("path") if backend.external else None
    try:
        backend.remove(tid, delete_files=not kept)
    except Exception:
        return
    if not kept:
        return
    # a client may mark an unfinished file with a suffix of its own
    for src in (kept, kept + ".!qB", kept + ".part"):
        if os.path.exists(src):
            try:
                os.replace(src, dl["dest"] + BT_HELD_SUFFIX)
            except OSError as e:
                log.info("BT: could not take %s's bytes back from the client: %s", dl["filename"], e)
            return


def _bt_fallback(dl, code):
    dl["fallback"] = code
    log.info("Download %s is on HTTP, not BitTorrent: %s", dl.get("filename", ""), code)
    return "fallback"


def _try_bt_download(
    backend,
    dl,
    *,
    torrent_url,
    staging_dir,
    poll_interval=2.0,
    no_peers_timeout=60.0,
    no_progress_timeout=180.0,
    home=None,
):
    """Attempt to download via the BT backend, with explicit fallback.

    ``home`` (from _bt_home_for_partial) adds the torrent where bytes already
    downloaded now sit, so the engine's check keeps them.

    Returns one of:
      "success"   — file written to dl['dest']; caller is done
      "fallback"  — BT didn't pan out; caller should run the HTTP path
      "cancelled" — user cancelled; backend cleaned up; caller stops
      "stopped"   — the engine was shut down under us (server exiting);
                    caller leaves the record alone, it resumes next start
      "restart"   — the engine was replaced or restarted under us (Settings);
                    caller asks for the engine again and carries on there
      "error"     — terminal (rare); caller should report

    On every poll we update dl with downloaded_bytes / total_bytes /
    bt_peers / bt_info_hash so the existing /manage/downloads UI surfaces
    BT progress without further wiring.
    """
    from zimi import p2p as _p2p

    # Delta update: seed the staging file from the previous version so the
    # hash check below salvages every unchanged piece. Fail-soft — a no-op on
    # anything but a genuine update with room to copy.
    home = home or {}
    try:
        if not backend.external and not home:  # an external engine saves where it saves
            _prepare_delta_staging(dl, staging_dir)
    except Exception as e:
        log.debug("delta-update pre-seed skipped for %s: %s", dl["filename"], e)

    # Seeding after completion is handled below (re-add against the library
    # path); the download itself needs no per-torrent options — the global
    # rate caps govern bandwidth and the ledger governs the ratio cap.
    dest_dir = home.get("dest_dir", staging_dir)
    options = dict(_select_options(dl["filename"]) or {}, **home.get("options", {}))
    try:
        tid = backend.add_torrent(torrent_url, dest_dir=dest_dir, options=options or None)
    except Exception as e:
        log.warning(
            "BT add_torrent failed for %s: %s — falling back to HTTP", dl["filename"], e
        )
        return _bt_fallback(dl, "engine_error")

    started = time.time()
    was_paused = False
    last_bytes = 0
    last_progress_t = started
    poll_fails = 0
    failing_since = None
    while True:
        if dl.get("cancelled"):
            try:
                backend.remove(tid, delete_files=True)
            except Exception:
                pass
            return "cancelled"

        # User bailed on the swarm — hand off to the HTTP mirror loop. The
        # BT partial lives in the staging dir and can't feed the HTTP resume,
        # so drop it; the caller re-downloads over HTTP into its own .tmp.
        if dl.get("switch_direct"):
            _bt_give_up(backend, tid, dl, home)
            log.info(
                "Switch-to-direct requested for %s — falling back to HTTP",
                dl["filename"],
            )
            return _bt_fallback(dl, "switched")

        # Propagate UI pause/resume to the engine — without this, "paused" is a
        # lie: the flag flips in the dl dict while bytes keep flowing.
        if bool(dl.get("paused")) != was_paused:
            was_paused = bool(dl.get("paused"))
            try:
                (backend.pause if was_paused else backend.resume)(tid)
            except Exception as e:
                log.debug("BT pause/resume propagate failed: %s", e)

        # Shutdown, not failure: stop() has written this torrent's resume
        # data and cleared its handle. Falling back here would delete that
        # data and start an HTTP copy of the same file in the seconds before
        # the process exits.
        if not backend.is_alive() or backend.retired:
            if _exiting:
                log.info(
                    "BT engine stopped under %s; it resumes on next start",
                    dl["filename"],
                )
                return "stopped"
            if backend.retired or _p2p.is_torrent_enabled():
                # Another engine took over, or this one restarted (a port
                # change). The torrent stays where it is: the same engine
                # picks it up where it was, and a different one was handed
                # over clean (p2p.switch_engine).
                log.info(
                    "BT engine changed under %s; carrying on with the new one",
                    dl["filename"],
                )
                return "restart"
            # Not exiting: the engine was turned off (or its port changed)
            # from Settings while this download ran. That is what the HTTP
            # fallback is for, as it was before; the partial in staging is
            # not wanted, and neither is its resume data.
            log.warning(
                "BT engine stopped under %s while running; falling back to HTTP",
                dl["filename"],
            )
            _bt_give_up(backend, tid, dl, home)
            return _bt_fallback(dl, "engine_error")
        try:
            status = backend.status(tid)
        except Exception as e:
            if backend.retired:
                return "restart"  # taken apart between the check and the poll
            poll_fails += 1
            failing_since = failing_since or time.monotonic()
            if (
                getattr(backend, "external", False)
                and time.monotonic() - failing_since < STATUS_FAIL_S
            ):
                log.info(
                    "BT status poll failed for %s (%d): %s",
                    dl["filename"],
                    poll_fails,
                    e,
                )
                time.sleep(poll_interval)
                continue
            log.warning(
                "BT status poll failed for %s: %s — falling back", dl["filename"], e
            )
            _bt_give_up(backend, tid, dl, home)
            return _bt_fallback(dl, "engine_error")

        poll_fails, failing_since = 0, None
        if backend.retired:
            return "restart"
        # Surface progress to the existing UI.
        dl["downloaded_bytes"] = status.get("completed_bytes", 0)
        dl["total_bytes"] = status.get("total_bytes", 0)
        dl["bt_peers"] = status.get("peers", 0)
        dl["bt_info_hash"] = status.get("info_hash", "")
        dl["_source"] = "bt"
        # libtorrent verifying what is already on disk. completed_bytes climbs
        # at disk speed while this is set and nothing is arriving, which read
        # as "the download restarted" until the row could say otherwise.
        dl["checking"] = bool(status.get("checking"))

        # Delta salvage: once the hash check finishes, completed_bytes is the
        # fraction libtorrent reused from the pre-seeded old version. Snapshot
        # it once so the UI can show "reused N GB from the previous version".
        _total = status.get("total_bytes", 0) or 1
        if dl.get("delta_from") and _checked_bytes(dl, status, "reused_bytes") is not None:
            log.info(
                "delta-update: hash check salvaged %s (%.1f%%) for %s from %s",
                _fmt_gb(dl["reused_bytes"]),
                100.0 * dl["reused_bytes"] / _total,
                dl["filename"],
                dl["delta_from"],
            )
        # Bytes an earlier HTTP attempt fetched: what the check kept of them.
        if home and _checked_bytes(dl, status, "kept_bytes") is not None:
            log.info(
                "BT kept %s (%.1f%%) already downloaded for %s; fetching the rest",
                _fmt_gb(dl["kept_bytes"]),
                100.0 * dl["kept_bytes"] / _total,
                dl["filename"],
            )

        state = status.get("state")
        if state == "complete":
            try:
                backend.finish_writes(tid)  # validated and moved only once all on disk
                staged = backend.payload_path(
                    tid, os.path.basename(home.get("path") or dl["filename"]), dest_dir
                )
            except Exception as e:
                log.warning("BT payload lookup failed for %s: %s", dl["filename"], e)
                staged = ""
            if not staged or not os.path.exists(staged):
                log.warning(
                    "BT reported complete but staged file missing: %s"
                    " — falling back%s",
                    staged,
                    (
                        f" (can Zimi see {backend.name}'s download folder? Settings > "
                        "BitTorrent > Folders)"
                        if backend.external
                        else ""
                    ),
                )
                try:
                    backend.remove(tid, delete_files=True)
                except Exception:
                    pass
                return _bt_fallback(dl, "engine_error")
            # Never install a structurally invalid file. Existence and size
            # prove nothing on their own — the corrupt-ZIM class of bug (the
            # old two-phase metadata GID) installed full-size garbage ZIMs
            # before release, so libzim must validate the file first.
            try:
                _srv.open_archive(staged)
            except Exception as e:
                log.warning(
                    "BT staged file failed libzim validation (%s): %s — falling back",
                    dl["filename"],
                    e,
                )
                try:
                    backend.remove(tid, delete_files=True)
                except Exception:
                    pass
                return _bt_fallback(dl, "engine_error")
            try:
                os.makedirs(os.path.dirname(dl["dest"]), exist_ok=True)
                tid = backend.install(tid, staged, dl["dest"]) or tid
            except Exception as e:
                if backend.retired:
                    return "restart"  # the next engine picks it up
                log.warning("BT staging→dest failed for %s: %s", dl["filename"], e)
                # HTTP brings the file now; the engine's torrent must not land
                # on top of it later. Its finished files stay where they are
                # (a move the client never made is not a reason to delete a
                # whole download); remove never touches the library.
                try:
                    backend.remove(tid, delete_files=False)
                except Exception:
                    pass
                log.warning(
                    "BT: %s stays where the engine put it: %s", dl["filename"], staged
                )
                return _bt_fallback(dl, "engine_error")
            # Post-world resilience: remember how to seed this file with
            # zero internet — infohash + .torrent survive in ZIMI_DATA_DIR
            # even after the sidecar forgets the download.
            try:
                _record_torrent_metadata(
                    dl["filename"],
                    info_hash=status.get("info_hash", ""),
                    torrent_url=torrent_url,
                    staging_dir=staging_dir,
                )
            except Exception as e:
                log.debug("torrent metadata save failed: %s", e)
            # Honest seeding: re-add the torrent pointing at the LIBRARY
            # file. The old in-place seed rode an open file handle to a
            # renamed path — it died silently on restart or cross-fs moves.
            # No re-hash needed: libtorrent seeds the existing file when
            # save_path points at it, and libzim just validated it.
            _cap = _p2p.get_seed_ratio_cap()
            _seed = _p2p.is_seeding_enabled() and (_cap > 0 or _p2p.is_mirror_enabled())
            if backend.external:
                # It keeps seeding the file it has (moved into the library, or
                # its own copy); the ledger caps it like any other seed. Not
                # seeding: let it go, and its own copy with it (remove never
                # deletes a library file).
                if _seed:
                    record_seed(dl["filename"])
                    dl["bt_gid"] = tid
                else:
                    try:
                        backend.remove(tid, delete_files=True)
                    except Exception as e:
                        log.debug("external engine remove failed: %s", e)
                return "success"
            # Zimi's "ratio 0" means never seed; the engine seeds without a
            # cap and the ledger enforces the user's. Only mirror mode or a
            # positive cap re-adds the library seed.
            if _seed:
                # Remove the staging torrent FIRST. It still holds this
                # info-hash as an active seeder (now pointing at the moved-away
                # staging path), so adding the library-path torrent before
                # removing it makes the engine reject the add as a duplicate
                # info-hash — the seed was silently never created and the
                # staging torrent snagged "file missing". Remove-then-add.
                try:
                    backend.remove(tid, delete_files=True)
                except Exception as e:
                    log.debug("pre-reseed staging remove failed: %s", e)
                try:
                    _meta = _get_torrent_metadata().get(dl["filename"]) or {}
                    _src = _meta.get("torrent_file") or torrent_url
                    # seed_mode: every piece of this payload was already
                    # hash-verified by the engine during the download and the
                    # file was only MOVED since, so a fresh full re-hash buys
                    # nothing — and on a Pi seeding a multi-GB ZIM from a NAS
                    # mount it pins the disk for minutes right when the
                    # library registers the new ZIM (#51). Still honest:
                    # libtorrent verifies each piece on first upload and
                    # drops out of seed mode on any mismatch. No ratio cap in
                    # options: the engine seeds uncapped and Zimi enforces
                    # the user's cap in apply_seed_policy (a positive engine
                    # cap would measure this session's DOWNLOAD — zero for a
                    # re-seed — and kill the seed on its first uploaded
                    # piece).
                    seed_gid = backend.add_torrent(
                        _src,
                        dest_dir=os.path.dirname(dl["dest"]),
                        options={"seed_mode": True, **_select_options(dl["filename"])},
                    )
                    if seed_gid:
                        tid = seed_gid  # track the library seed, not staging
                        record_seed(dl["filename"])
                except Exception as e:
                    log.debug("library re-seed failed (%s): %s", dl["filename"], e)
            elif _p2p.is_seeding_enabled():
                # Seeding on but cap 0: leech-only by policy
                try:
                    backend.remove(tid, delete_files=True)
                except Exception:
                    pass
            # Leech-only (seeding disabled): drop the finished torrent.
            if not _p2p.is_seeding_enabled():
                try:
                    backend.remove(tid)
                except Exception:
                    pass
            else:
                dl["bt_gid"] = tid  # keep so /manage/seeding can find it
                log.info(
                    "Seeding %s up to %.1fx ratio",
                    dl["filename"],
                    _p2p.get_seed_ratio_cap(),
                )
            return "success"

        if state == "error":
            log.warning(
                "BT reported error for %s: %s — falling back",
                dl["filename"],
                status.get("error_message", ""),
            )
            _bt_give_up(backend, tid, dl, home)
            return _bt_fallback(dl, "engine_error")

        # Stall detection. Track byte progress so a swarm that connects but
        # never sends data can't hang forever.
        now_t = time.time()
        elapsed = now_t - started
        cb = status.get("completed_bytes", 0)
        total = status.get("total_bytes", 0) or 1
        pct = cb / total
        if was_paused:
            last_progress_t = now_t  # don't count paused time toward a stall
        elif cb > last_bytes:
            last_bytes = cb
            last_progress_t = now_t

        # (a) 0 peers AND <1% progress past the no-peers timeout.
        if (
            not was_paused
            and elapsed >= no_peers_timeout
            and status.get("peers", 0) == 0
            and pct < 0.01
        ):
            log.info(
                "BT stalled for %s after %.0fs (0 peers, %.1f%%) — falling back",
                dl["filename"],
                elapsed,
                pct * 100,
            )
            _bt_give_up(backend, tid, dl, home)
            return _bt_fallback(dl, "no_peers")

        # (b) Peers present but no bytes for no_progress_timeout — a choked or
        # seedless-but-peered swarm dodges the 0-peers check above and would
        # otherwise loop forever showing an honest-looking "0% · 0.0 MB/s".
        if (
            not was_paused
            and pct < 0.999
            and (now_t - last_progress_t) >= no_progress_timeout
        ):
            log.info(
                "BT made no progress for %s in %.0fs (%.1f%%, %d peers) — "
                "falling back",
                dl["filename"],
                now_t - last_progress_t,
                pct * 100,
                status.get("peers", 0),
            )
            _bt_give_up(backend, tid, dl, home)
            return _bt_fallback(dl, "stalled")

        time.sleep(poll_interval)


def _seed_after_http_download(dl):
    """Seed a file that completed over HTTP, so the BitTorrent toggle keeps
    its promise ("Download AND seed") even when the transport fell back.

    The BT path seeds inline on completion; the HTTP path historically did
    not, so any ZIM whose .torrent had no live seeders (common for niche or
    freshly-updated files — BT stalls after no_peers_timeout and falls back)
    silently never seeded. Best-effort: needs seeding on, a running backend,
    and a resolvable .torrent companion. Hash-checks the finished library
    file, then seeds it — never re-fetches. No-op on any missing piece.
    """
    from zimi import p2p as _p2p

    if not (_p2p.is_torrent_enabled() and _p2p.is_seeding_enabled()):
        return
    cap = _p2p.get_seed_ratio_cap()
    # Zimi's ratio 0 means "never seed" (the engine itself seeds uncapped).
    if cap <= 0 and not _p2p.is_mirror_enabled():
        return
    try:
        backend = _p2p.get_backend(data_dir=_srv.ZIMI_DATA_DIR)
    except Exception:
        backend = None
    if not backend or not _engine_can_carry(backend, dl["filename"]):
        return
    # Torrent source: saved metadata first, then the Kiwix companion URL.
    source = _torrent_source_for(
        dl["filename"], _get_torrent_metadata().get(dl["filename"]), url=dl["url"]
    )
    if not source:
        return
    try:
        # No ratio option: libtorrent verifies then seeds the file we
        # already have when save_path points at it — never fetches. Zimi
        # enforces the user's cap in the ledger (a positive engine cap would
        # count this session's download = 0 and stop the seed immediately).
        backend.add_torrent(
            source, dest_dir=_srv.ZIM_DIR, options=_select_options(dl["filename"]) or None
        )
        record_seed(dl["filename"])
        log.info(
            "Seeding HTTP-downloaded %s (cap %sx, Zimi-enforced)",
            dl["filename"],
            _p2p.get_seed_ratio_cap(),
        )
    except Exception as e:
        log.debug("post-HTTP seed of %s failed: %s", dl["filename"], e)


def _resolve_torrent_url(url):
    """Return the Kiwix `.torrent` companion URL for a given download URL,
    or None if no plausible companion exists.

    Kiwix publishes `<file>.zim.torrent` next to every `<file>.zim`. We
    trust only Kiwix-controlled hosts to avoid attacker-controlled metadata
    being injected via a third-party URL.
    """
    from zimi import streetzim

    # StreetZim's builds: the Archive item's torrent, one file selected.
    found = streetzim.torrent_for_url(url)
    if found:
        return found[0]
    if not _is_trusted_kiwix_url(url):
        return None
    if url.endswith(".torrent"):
        return url
    if url.endswith(".meta4"):
        url = url[: -len(".meta4")]
    if not url.endswith(".zim"):
        return None
    return url + ".torrent"


def _is_streetzim_map(filename):
    from zimi import streetzim

    return streetzim.is_map_file(filename)


def _select_options(filename):
    """Engine options for a ZIM whose torrent holds more than that ZIM: a
    StreetZim item's torrent lists every dated build, and only this file is
    wanted. Empty for everything else."""
    from zimi import streetzim

    return {"only_file": filename} if streetzim.is_map_file(filename) else {}


def _engine_can_carry(backend, filename):
    """An engine that cannot select one file never gets a torrent that needs it."""
    return not _select_options(filename) or getattr(backend, "supports_file_select", False)


_local_torrent_path = nearbycatalog.torrent_file_path


def _torrent_source_for(filename, meta, catalog_urls=None, url=None):
    """Where an installed file's torrent comes from, one chain for every
    caller (restart reseed, mirror seeding, seeding after an HTTP download):
    the recorded torrent file when it is still on disk, the recorded torrent
    URL, the catalog's URL + ".torrent" (``catalog_urls``: filename -> .zim
    URL), the StreetZim seed, then the companion of the download ``url``.
    None when nothing names one."""
    meta = meta or {}
    tfile = meta.get("torrent_file")
    if tfile and os.path.isfile(tfile):
        return tfile
    if meta.get("torrent_url"):
        return meta["torrent_url"]
    if catalog_urls and filename in catalog_urls:
        return catalog_urls[filename] + ".torrent"
    seed = _streetzim_seed_source(filename)
    if seed:
        return seed
    return _resolve_torrent_url(url) if url else None


def _streetzim_seed_source(filename):
    """Where an installed StreetZim map's torrent comes from when nothing was
    recorded for it: the copy a mirror archived, else the Archive's own
    (named from the map, never a request unless offline is off)."""
    from zimi import p2p as _p2p
    from zimi import streetzim

    if not streetzim.is_map_file(filename):
        return None
    kept = _local_torrent_path(filename)
    if os.path.isfile(kept):
        return kept
    if _p2p.is_offline():
        return None
    return streetzim.torrent_url_for_file(filename)


def _detect_flavor(filename_or_base):
    """Return 'maxi' / 'nopic' / 'mini' / None for a ZIM file basename.

    Used by _check_updates to constrain matches to the same flavor — never
    propose a mini as the update for an installed maxi (#16).
    """
    if not filename_or_base:
        return None
    s = filename_or_base.lower()
    if "_maxi_" in s or s.endswith("_maxi"):
        return "maxi"
    if "_nopic_" in s or s.endswith("_nopic"):
        return "nopic"
    if "_mini_" in s or s.endswith("_mini"):
        return "mini"
    return None


# Bound on simultaneous Kiwix round trips when a cold _full_catalog() has to
# fetch every page itself. The real catalog has grown past 3,600 entries (8
# pages at count=500) since the ~1,072-entry / 3-page figure the cache-reuse
# fix was measured against — fetching pages one at a time (~2s/page against
# the real Kiwix OPDS endpoint) turned a warm-cache non-issue back into a
# 15s+ "Loading..." on every cold check.
_FULL_CATALOG_MAX_PARALLEL = 6
# Page size for the full-catalog fan-out. The request count and the offset
# stride must stay the same number: if they diverge the pages either overlap or
# leave gaps, and a gap means installed ZIMs silently never get offered an
# update.
_FULL_CATALOG_PAGE_SIZE = 500

# Hard ceiling on the concurrent page-fetch phase. Every page fetch already
# carries its own socket timeout, but a connection whose timeout never fires
# (observed only inside the frozen desktop app) would otherwise wedge a worker
# thread and block the join forever — the "check for updates" flow that never
# finishes. Past this deadline we return whatever pages completed; the workers
# are daemon threads, so an abandoned one can't hold up the process.
_FULL_CATALOG_TOTAL_TIMEOUT = 90.0


def _full_catalog(lang="", report=None):
    """Every catalog entry across all pages, served from the SWR cache when warm.

    Defaults to the SAME (query, lang, count) the browse UI warms — empty lang,
    count 500 — so a manual update check reuses the already-cached catalog and
    makes ZERO network round trips on the common path (the browse view, or a
    prior check, has populated the cache). A warm cache still resolves every
    page from the in-memory dict, so the concurrency below only matters when
    genuinely cold.

    Empty lang (not "eng") also matters for correctness: an eng-filtered catalog
    omits non-English installs (wikipedia_de, wikipedia_he, ...), which would
    then silently never be offered an update. Callers that deliberately want the
    English slice pass lang="eng".

    Pages after the first are fetched concurrently (bounded by
    _FULL_CATALOG_MAX_PARALLEL in-flight requests), not one-at-a-time — on a
    cold cache this turns N sequential Kiwix round trips into ~N/parallelism,
    matching how the browse UI's client-side fetch already parallelizes pages
    (see _fetchCatalogItems in app.js). A page that errors is simply omitted
    rather than truncating the rest of an otherwise-successful fetch.

    ``report``: a dict that gets ``complete`` (every page arrived), for a
    caller that may only conclude something from what is absent.
    """
    report = {} if report is None else report
    report["complete"] = False
    total, items, err = _fetch_kiwix_catalog(
        query="", lang=lang, count=_FULL_CATALOG_PAGE_SIZE, start=0, _internal=True
    )
    if err:
        return []
    all_items = list(items or [])
    starts = list(range(len(all_items), total, _FULL_CATALOG_PAGE_SIZE))
    if not starts:
        report["complete"] = True
        return all_items

    pages = {}
    sem = threading.Semaphore(_FULL_CATALOG_MAX_PARALLEL)

    def _fetch_page(start):
        try:
            with sem:
                _t, more, page_err = _fetch_kiwix_catalog(
                    query="",
                    lang=lang,
                    count=_FULL_CATALOG_PAGE_SIZE,
                    start=start,
                    _internal=True,
                )
            pages[start] = None if page_err else (more or None)
        except Exception as e:
            # A page that raises is a failed page, not a crashed worker: record
            # the miss and let the rest of the fetch complete.
            log.debug("catalog page fetch raised (start=%d): %s", start, e)
            pages[start] = None

    threads = [
        threading.Thread(target=_fetch_page, args=(start,), daemon=True)
        for start in starts
    ]
    for th in threads:
        th.start()
    # Bounded join: never wait past the overall deadline, so a single wedged
    # page fetch can't hang the whole update check. Threads still running at
    # the deadline are abandoned (daemon) and their pages simply omitted.
    deadline = time.monotonic() + _FULL_CATALOG_TOTAL_TIMEOUT
    for th in threads:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        th.join(timeout=remaining)

    for start in starts:
        page = pages.get(start)
        if page:
            all_items.extend(page)
    report["complete"] = all(pages.get(start) for start in starts)
    return all_items


def _check_streetzim_updates(installed_files):
    """Newer builds of installed StreetZim maps, from StreetZim's own listing.

    Kiwix's catalog knows nothing of them. The installed file's date is to
    the day (osm-hawaii-2026-09-08.zim), and so is the listing's; a newer
    date on the same region is an update, fetched from the Archive through
    the import path like the first download was."""
    from zimi import streetzim

    maps = [f for f in installed_files if f["filebase"].startswith("osm-")]
    if not maps:
        return []
    items, _source, _as_of, _refreshing = streetzim.get()
    by_name = {it.get("name"): it for it in items if it.get("name")}
    updates = []
    for inst in maps:
        base, date = _srv._extract_zim_date(inst["filename"])
        item = by_name.get(base)
        if not item or not item.get("date") or item["date"] <= (date or ""):
            continue
        updates.append(
            {
                "name": inst["name"],
                "installed_file": inst["filename"],
                "installed_date": date,
                "latest_date": item["date"],
                "download_url": item.get("download_url", ""),
                "title": item.get("title", ""),
                "size_bytes": item.get("size_bytes", 0),
            }
        )
    return updates


def _owned_zim_files():
    """The ZIMs Zimi may update, ``{name: path}``: everything except what lives
    in a folder another program owns. Updating replaces a file, and that is not
    Zimi's to do in someone else's folder, unless that program is Project NOMAD
    and does the updating itself (zimi/nomadapi.py)."""
    from zimi import libfolders

    folder_labels = libfolders.labels()
    from zimi import nomadapi

    # Project NOMAD's folder joins in once NOMAD itself does the updating.
    through_nomad = nomadapi.managed()
    return {
        name: path
        for name, path in _srv.get_zim_files().items()
        if libfolders.owner(path, folder_labels) is None
        or (through_nomad and nomadapi.is_nomad_path(path))
    }


CATALOG_REFRESH_WAIT_S = 20.0


def catalog_check_failed():
    """Whether the last try at any page of Kiwix's whole catalog failed: "no updates" is then not known."""
    return any(key in _opds_failed for key in _full_catalog_keys())


def _full_catalog_keys():
    """The cache keys of the whole catalog's pages (_full_catalog), as many as the first one says there are."""
    with _opds_lock:
        first = _opds_cache.get(f"||{_FULL_CATALOG_PAGE_SIZE}|0")
    return [f"||{_FULL_CATALOG_PAGE_SIZE}|{start}" for start in range(0, max(1, first[1] if first else 0), _FULL_CATALOG_PAGE_SIZE)]


def wait_for_catalog_refresh():
    """Wait (CATALOG_REFRESH_WAIT_S at most) for the whole catalog's pages being fetched behind an old copy of them.
    True when there were any: what was read before is then worth reading again."""
    keys, deadline, waited = _full_catalog_keys(), time.monotonic() + CATALOG_REFRESH_WAIT_S, False
    while time.monotonic() < deadline:
        with _opds_lock:
            if not _opds_refreshing.intersection(keys):
                break
        waited = True
        time.sleep(0.1)
    return waited


def _check_updates():
    """Compare installed ZIMs against Kiwix catalog to find available updates.

    Fetches a large batch from the catalog and matches by base name.
    Returns list of {name, installed_date, latest_date, download_url}.
    """
    refresh_community()  # the community copy is asked for here, with the Kiwix pages below
    zims = _owned_zim_files()
    listed = {z.get("name"): z for z in _srv._zim_list_cache or []}
    # Build lookup: catalog_prefix → (short_name, installed_date, filename)
    # Match by checking if installed filename starts with catalog name + '_'
    installed_files = []
    for name, path in zims.items():
        if zimparts.is_split(path):
            # Split by hand to fit its disk (FAT32's 4 GB cap); an update
            # would download one whole file the disk may not hold, and the
            # old chunks would outlive it. The operator updates it by hand.
            continue
        filename = os.path.basename(path)
        prefix, date = _srv._extract_zim_date(filename)
        if date:
            info = listed.get(name) or {}
            installed_files.append(
                {
                    "name": name,
                    "date": date,
                    "filename": filename,
                    "filebase": filename.replace(".zim", ""),
                    "path": path,
                    "prefix": prefix,
                    "title": info.get("title", ""),
                    "language": _srv._ISO639_3_TO_1.get(
                        info.get("language", ""), info.get("language", "")
                    ),
                    "size_bytes": info.get("size_bytes", 0),
                }
            )

    if not installed_files:
        return []
    updates = _check_streetzim_updates(installed_files)

    # Full catalog across all pages — reuses the browse UI's warm SWR cache
    # (empty lang, count 500), so the common path makes no extra Kiwix requests.
    # The community catalog's copy (read from memory, no request) is matched alike.
    fetched = {}
    all_items = _full_catalog(report=fetched) + community_items()
    if not all_items:
        return updates

    # Build index: for each catalog item, gather candidate prefixes to match
    # installed filenames against. OPDS `name` field can be truncated/
    # inconsistent (e.g. "canadian_prep_winterprepping" for a file actually
    # named "canadian_prepper_winterprepping_en_2026-02.zim"). Falling back to
    # the prefix derived from download_url recovers those cases.
    #
    # Each catalog entry also carries its detected flavor (maxi/nopic/mini/None)
    # so we only suggest same-flavor updates. Crossing flavors would replace a
    # maxi (with images) install with a mini (text-only) — issue #16.
    catalog_index = []
    for item in all_items:
        dl_url = item.get("download_url", "")
        if not dl_url:
            continue
        cat_name = item.get("name", "")
        cat_date = item.get("date", "")[:7] if item.get("date") else ""
        if not cat_date or not cat_name:
            continue
        url_fname = dl_url.rsplit("/", 1)[-1]
        url_fname = re.sub(r"\.meta4$", "", url_fname)
        url_fname = re.sub(r"\.zim$", "", url_fname)
        url_prefix, url_date = _srv._extract_zim_date(url_fname + ".zim")
        if url_date and url_date.startswith(cat_date):
            cat_date = url_date  # a re-issue's letter (2026-07b) makes it newer than the month it re-issues
        prefixes = [cat_name]
        if url_prefix and url_prefix != cat_name:
            prefixes.append(url_prefix)
        cat_flavor = _detect_flavor(url_fname)
        catalog_index.append((prefixes, cat_date, cat_flavor, item))

    # For each installed ZIM, find the best catalog match. Match flavor
    # first (only same-flavor updates considered), then longest prefix.
    for inst in installed_files:
        if inst["filebase"].startswith("osm-"):
            continue  # a StreetZim map; found above from its own listing
        inst_flavor = _detect_flavor(inst["filebase"])
        best = None
        best_len = 0
        for prefixes, cat_date, cat_flavor, item in catalog_index:
            if cat_date <= inst["date"]:
                continue
            if cat_flavor != inst_flavor:
                continue
            for p in prefixes:
                if inst["filebase"].startswith(p + "_") and len(p) > best_len:
                    best = (p, cat_date, item)
                    best_len = len(p)
        renamed_to = None
        if not best:
            renamed_to = _renamed_successor(inst, catalog_index, installed_files)
            if renamed_to:
                _, cat_date, item = renamed_to
                best = (renamed_to[0], cat_date, item)
        followed = None
        if not best and fetched.get("complete"):  # "no longer published" needs every page: a missing one may hold it
            followed = _flavour_successor(inst, catalog_index, installed_files)
            if followed:
                _, cat_date, item = followed
                best = (followed[0], cat_date, item)
        if best:
            _, cat_date, item = best
            upd = {
                "name": inst["name"],
                "installed_file": inst["filename"],
                "installed_date": inst["date"],
                "latest_date": cat_date,
                "download_url": item.get("download_url", ""),
                "title": item.get("title", ""),
                "size_bytes": item.get("size_bytes", 0),
            }
            if renamed_to or followed:
                # The new file has another name; the download that follows
                # removes this one and carries its settings across.
                if renamed_to:
                    upd["renamed_to"] = renamed_to[0]
                new_base = _srv._extract_zim_date(
                    item.get("download_url", "")
                    .rsplit("/", 1)[-1]
                    .replace(".meta4", "")
                )[0]
                _renames.remember(new_base, inst["path"])
            updates.append(upd)

    return updates


def _installed_creator(path):
    """The Creator metadata of an installed ZIM; "" when unreadable."""
    try:
        archive = _srv.open_archive(path)
        if "Creator" in archive.metadata_keys:
            return bytes(archive.get_metadata("Creator")).decode("utf-8", "replace")
    except Exception as e:
        log.debug("could not read the Creator of %s: %s", path, e)
    return ""


def _flavour_successor(inst, catalog_index, installed_files):
    """(prefix, date, item) of the newest other flavour of the same book, when the installed flavour is no longer
    published at all (Kiwix stopped making wiktionary_en_all maxi; nopic goes on). A flavour that is still
    published, even at an older date, is left to the ordinary check; and a flavour the library already holds is
    not offered again."""
    flavor = _detect_flavor(inst["filebase"])
    if not flavor:
        return None
    book = inst["prefix"][: -len(flavor) - 1] if inst["prefix"].endswith("_" + flavor) else None
    if not book:
        return None
    best = None
    for prefixes, cat_date, cat_flavor, item in catalog_index:
        if cat_flavor == flavor:
            if any(inst["filebase"].startswith(p + "_") for p in prefixes):
                return None  # still published
            continue
        match = [p for p in prefixes if p == (f"{book}_{cat_flavor}" if cat_flavor else book)]
        if not match or cat_date <= inst["date"]:
            continue
        if any(f["prefix"] == match[0] for f in installed_files):
            continue  # exact: every flavour's file starts with the untagged build's prefix
        key = (cat_date, _srv._FLAVOR_RANKS[cat_flavor])
        if best is None or key > best[0]:
            best = (key, (match[0], cat_date, item))
    return best[1] if best else None


def _renamed_successor(inst, catalog_index, installed_files):
    """(prefix, date, item) of the catalog entry an installed ZIM was renamed
    to, unless the library already holds that one."""
    found = _renames.find_successor(
        {**inst, "flavor": _detect_flavor(inst["filebase"])},
        catalog_index,
        creator_of=lambda: _installed_creator(inst["path"]),
    )
    if not found:
        return None
    # Every name the catalog gives that entry (its OPDS name, its file's), since
    # the successor may be installed under either.
    names = next((p for p, _d, _f, i in catalog_index if i is found[2]), [found[0]])
    if any(f["filebase"].startswith(n + "_") for n in {found[0], *names} for f in installed_files):
        return None
    return found


_SHA_CHUNK = 1 << 20  # read a file this much at a time to hash it


def _file_sha256(path):
    """Hex sha256 of a file, read in chunks (a ZIM can be gigabytes)."""
    import hashlib as _hl

    h = _hl.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(_SHA_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def _checksum_ok(dl, path):
    """True unless the download names a checksum (``_sha256``) the file does not have."""
    want = dl.get("_sha256")
    return not want or _file_sha256(path) == str(want).lower()


MIRROR_ROUNDS = 2  # a .meta4 download tries every mirror this many times, no more
MIRROR_ROUND_WAIT_S = 5  # the wait between rounds
MIRROR_WAIT_STEP_S = 0.2  # how often the wait looks at Cancel and Pause
PAUSE_RESUMES_MAX = 3  # same-mirror reconnects after a pause, per attempt
PAUSE_POLL_S = 1  # how often a paused read loop looks at Pause and Cancel


def _wait_before_next_round(dl):
    """Wait MIRROR_ROUND_WAIT_S before the mirrors' second round. Pause holds
    the clock, Cancel ends the wait at once. False when cancelled."""
    waited = 0.0
    while waited < MIRROR_ROUND_WAIT_S:
        if dl.get("cancelled"):
            return False
        time.sleep(MIRROR_WAIT_STEP_S)
        if not dl.get("paused"):
            waited += MIRROR_WAIT_STEP_S
    return not dl.get("cancelled")


def _resume_after_pause(dl, url, tmp_dest, pause_resumes_left):
    """A connection that broke after a pause is the pause's doing, not the
    mirror's: reconnect to the same mirror from the partial. Bounded by
    PAUSE_RESUMES_MAX; a break with no pause in between is a real failure."""
    log.info("Connection dropped after a pause (%s): resuming on the same mirror", dl["filename"])
    return _download_from_url(dl, url, tmp_dest, pause_resumes_left - 1)


def _download_from_url(dl, url, tmp_dest, pause_resumes_left=PAUSE_RESUMES_MAX):
    """Attempt to download from a single URL. Returns (success, error_msg).

    Downloads to a .zim.tmp file first. Supports resuming via HTTP Range header.
    On transient failure, keeps the .tmp file for resume on the next mirror.
    """
    dl["_mirror_url"] = url  # track current mirror for UI display
    existing_size = 0
    if os.path.exists(tmp_dest):
        existing_size = os.path.getsize(tmp_dest)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    if existing_size > 0:
        req.add_header("Range", f"bytes={existing_size}-")
        log.info(
            "Resuming download of %s from %d bytes via %s",
            dl["filename"],
            existing_size,
            urlparse(url).hostname,
        )
    else:
        log.info("Downloading %s from %s", dl["filename"], urlparse(url).hostname)
    try:
        if dl.get("_source") == "peer":
            # Peer pulls are plain HTTP to a LAN IP literal; refuse redirects
            # so a peer can't bounce us off-LAN. No SSL context needed.
            resp = _NO_REDIRECT_OPENER.open(req, timeout=600)
        elif dl.get("_public_only"):
            from zimi import netguard as _ng

            opener = urllib.request.build_opener(
                _PublicOnlyRedirectHandler(_ng.PrivateGuard()),
                _PublicOnlyHTTPHandler(),
                _PublicOnlyHTTPSHandler(context=_srv.SSL_CTX),
            )
            resp = opener.open(req, timeout=600)
        else:
            resp = urllib.request.urlopen(req, timeout=600, context=_srv.SSL_CTX)
    except urllib.error.HTTPError as e:
        if e.code == 416 and existing_size > 0:
            # Range not satisfiable — file already complete
            return True, None
        return False, f"HTTP {e.code} from {urlparse(url).hostname}"
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        return False, f"{type(e).__name__} from {urlparse(url).hostname}: {e}"
    if resp.status == 206:
        content_range = resp.headers.get("Content-Range", "")
        try:
            if "/" in content_range:
                total = int(content_range.split("/")[1])
            else:
                total = existing_size + int(resp.headers.get("Content-Length", 0))
        except (ValueError, IndexError):
            total = existing_size + int(resp.headers.get("Content-Length", 0))
        # Resume sanity: the partial on disk was written toward a known total.
        # If this mirror reports a different total, the remote file changed (or
        # the mirror serves a different build) and appending would splice two
        # files into a corrupt ZIM. Discard the partial and restart this mirror
        # clean rather than resume onto a mismatched file.
        expected = dl.get("size_bytes") or 0
        if expected and total and total != expected:
            resp.close()
            log.warning(
                "Resume size mismatch for %s (partial expected %d, %s has %d) "
                "— discarding partial and restarting clean",
                dl["filename"],
                expected,
                urlparse(url).hostname,
                total,
            )
            try:
                os.remove(tmp_dest)
            except OSError as e:
                # The retry below only works because the partial is gone — with
                # it still on disk we would send Range again, get the same
                # mismatched 206, and recurse until the stack blew.
                log.error("Cannot remove stale partial %s: %s", tmp_dest, e)
                return False, "could not discard mismatched partial download"
            # Re-enter with no partial present → plain GET (200/wb) from zero.
            return _download_from_url(dl, url, tmp_dest)
        dl["total_bytes"] = total
        dl["downloaded_bytes"] = existing_size
        mode = "ab"
    else:
        total = int(resp.headers.get("Content-Length", 0))
        dl["total_bytes"] = total
        dl["downloaded_bytes"] = 0  # reset: mirror doesn't support resume
        existing_size = 0
        mode = "wb"
    ranges_ok = resp.status == 206 or "bytes" in (resp.headers.get("Accept-Ranges") or "")
    paused_here = False
    try:
        with open(tmp_dest, mode) as f:
            while not dl.get("cancelled"):
                # Pause = freeze the read loop without releasing the slot. The
                # user can pause some active downloads to give bandwidth to
                # another. The HTTP connection may idle-timeout while paused;
                # if so, the next read fails and the mirror loop retries.
                while dl.get("paused") and not dl.get("cancelled"):
                    paused_here = True
                    time.sleep(PAUSE_POLL_S)
                if dl.get("cancelled"):
                    break
                chunk = resp.read(65536)
                if not chunk:
                    break
                f.write(chunk)
                dl["downloaded_bytes"] = dl.get("downloaded_bytes", 0) + len(chunk)
                # Global download-speed cap (shared across all HTTP pulls).
                delay = _download_throttle.consume(len(chunk), _download_rate_bps())
                if delay > 0:
                    time.sleep(delay)
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, http.client.HTTPException) as e:
        resp.close()
        if getattr(e, "errno", None) == errno.ENOSPC:
            dl["_nospace"] = True   # the disk, not the network: said as such (Almanac HD's gear)
        elif paused_here and ranges_ok and pause_resumes_left > 0:
            return _resume_after_pause(dl, url, tmp_dest, pause_resumes_left)
        return False, f"Transfer error from {urlparse(url).hostname}: {e}"
    resp.close()
    if dl.get("cancelled"):
        return True, "Cancelled"
    # Verify size
    if total > 0:
        actual = os.path.getsize(tmp_dest)
        if actual != total:
            if paused_here and ranges_ok and pause_resumes_left > 0:
                return _resume_after_pause(dl, url, tmp_dest, pause_resumes_left)
            return (
                False,
                f"Size mismatch from {urlparse(url).hostname}: expected {total}, got {actual}",
            )
    return True, None


def _title_from_filename(filename):
    """Extract a readable title from a ZIM filename for history events."""
    name = _srv._extract_zim_date(filename)[0]
    # Try OPDS cache for a proper title
    for _ts, _total, items in _opds_cache.values():
        for it in items:
            dl_fn = (it.get("download_url") or "").split("/")[-1]
            if dl_fn == filename:
                return {"title": it.get("title", ""), "name": it.get("name", name)}
    # Fallback: humanize filename
    return {"title": name.replace("_", " ").title(), "name": name}


def _download_by_id(dl_id):
    """The download record with this id — active or still queued — or None."""
    with _download_lock:
        dl = _active_downloads.get(dl_id)
        if dl is not None:
            return dl
        return next((q for q in _download_queue if q.get("id") == dl_id), None)


def download_subject(dl):
    """What to call this transfer in the activity journal: the library's title
    for the ZIM if it already knows one, else the name read off the filename.
    Never the path — the journal is read by people, and it travels in backups.
    """
    filename = dl.get("filename", "")
    try:
        for z in _srv._zim_list_cache or []:
            if z.get("file") == filename:
                return z.get("title") or z.get("name") or filename
    except Exception as e:
        log.debug("Could not name %s from the library cache: %s", filename, e)
    named = _title_from_filename(filename)
    return named.get("title") or named.get("name") or filename


def _record_download_activity(dl, outcome, detail=""):
    """File a finished transfer in the activity journal, under whoever asked.

    A download with no actor on it is one the SERVER started: the auto-updater,
    the nightly scheduler, or a resume after a restart (the pending-downloads
    snapshot deliberately keeps only what it takes to restart a transfer, so a
    resumed one is genuinely the server's doing).
    """
    tag = dl.get("_activity") or {}
    try:
        from zimi import manage as _manage

        _manage.record_activity(
            tag.get("type") or ("update" if dl.get("is_update") else "download"),
            download_subject(dl),
            outcome=outcome,
            detail=detail,
            actor=tag.get("actor"),
            size_bytes=dl.get("total_bytes") or dl.get("size_bytes"),
        )
    except Exception as e:
        log.debug("Could not journal activity for %s: %s", dl.get("filename"), e)


def _remove_renamed_predecessor(dl, removed_versions):
    """The download is the successor of a ZIM renamed upstream: remove the old
    file now the new one is complete. Returns the old file's short name."""
    old_path = dl.get("replaces")
    if not old_path or not os.path.isfile(old_path) or not os.path.isfile(dl["dest"]):
        return None
    old_short = _srv._zim_short_name(old_path)
    try:
        _srv.release_zim_handles([old_short])
        os.remove(old_path)
        removed_versions.append(os.path.basename(old_path))
        log.info("Removed renamed ZIM: %s", os.path.basename(old_path))
    except OSError as e:
        log.warning("Could not remove renamed ZIM %s: %s", old_path, e)
        return None
    return old_short


def _carry_zim_state(old, new):
    """What is kept per ZIM, keyed by its short name, follows a rename:
    favorites, collections, the category override and who may read it."""
    if old == new:
        return

    def swap(names):
        out = [new if n == old else n for n in names]
        return [n for i, n in enumerate(out) if n not in out[:i]]

    try:
        with _srv._collections_lock:
            data = _srv._load_collections()
            data["favorites"] = swap(data.get("favorites", []))
            for col in data.get("collections", {}).values():
                col["zims"] = swap(col.get("zims", []))
            _srv._save_collections(data)
        with _srv._library_layout_lock:
            layout = _srv._load_library_layout()
            if old in layout["overrides"]:
                layout["overrides"].setdefault(new, layout["overrides"].pop(old))
                _srv._save_library_layout(layout)
        if old in _srv._auto_update_skips:
            set_auto_update_skip(old, False)
            set_auto_update_skip(new, True)
        from zimi import users

        users.rename_zim(old, new)
    except Exception as e:
        log.warning("Could not carry %s's settings to %s: %s", old, new, e)


def _replacement_checks_out(path):
    """True when the file that replaces an older one opens and holds entries; only then does the older one go."""
    try:
        archive = _srv.open_archive(path)
        return int(archive.all_entry_count) > 0
    except Exception as e:
        log.warning("Replacement %s does not open: %s", loggable(os.path.basename(path)), loggable(type(e).__name__))
        return False


def _post_download_finalize(dl):
    """Bookkeeping shared by both the HTTP-mirror and BT success paths.

    Removes older versions of the same ZIM, refreshes server caches,
    appends to history. Idempotent — safe if dl['dest'] already exists.
    """
    # Remove older versions of the same ZIM
    removed_versions = []
    prefix, new_date = _srv._extract_zim_date(dl["filename"])
    checks_out = _replacement_checks_out(dl["dest"]) if (new_date or dl.get("replaces")) else False
    old_short = _remove_renamed_predecessor(dl, removed_versions) if checks_out else None
    # Almanac HD's other size goes in almanachd.on_installed; an older month of the same size goes here, like any ZIM.
    almanac = dl.get("_source") == "almanac_hd"
    if new_date and not checks_out:
        log.warning("Keeping the older version of %s: the new file did not check out", dl["filename"])
    elif new_date:
        try:
            for f in os.listdir(_srv.ZIM_DIR):
                if (
                    _srv._extract_zim_date(f)[1] is not None
                    and _srv._extract_zim_date(f)[0] == prefix
                    and f.endswith(".zim")
                    and f != dl["filename"]
                ):
                    try:
                        # Release the superseded edition's pooled handles
                        # first. Windows will not unlink a file anyone still
                        # has open, and the reader who triggered this update
                        # has almost certainly had it open — so this remove
                        # failed there, into an `except OSError: pass`, and
                        # every update silently left its predecessor on disk.
                        # A no-op on POSIX.
                        try:
                            _srv.release_zim_handles([_srv._zim_short_name(f)])
                        except Exception as e:
                            log.debug("Handle release before removing %s: %s", f, e)
                        os.remove(os.path.join(_srv.ZIM_DIR, f))
                        removed_versions.append(f)
                        log.info("Removed old version: %s", f)
                    except OSError as e:
                        log.warning("Could not remove old version %s: %s", f, e)
        except OSError:
            pass
    # Register ONLY the new file. The old shape here — load_cache(force=True)
    # under _zim_lock — re-scanned every archive in the library while holding
    # the lock every libzim request needs; on a Pi serving a big library off a
    # NAS mount that starved all requests for minutes and read as a crash
    # (#51). register_zim_file extracts the new ZIM's metadata OFF the lock
    # and only splices under it; the full rescan survives as the fallback.
    registered = False
    try:
        registered = _srv.register_zim_file(dl["dest"], removed_files=removed_versions)
    except Exception as e:
        log.warning(
            "Incremental registration of %s failed (%s) — falling back to a "
            "full library rescan",
            dl["filename"],
            e,
        )
    if not registered:
        with _srv._zim_lock:
            _srv.load_cache(force=True)
    if old_short:
        _carry_zim_state(old_short, _srv._zim_short_name(dl["filename"]))
    _srv._search_cache_clear()
    _srv._suggest_cache_clear()
    _srv._clean_stale_title_indexes()
    threading.Thread(target=_srv._build_all_qid_indexes, daemon=True).start()
    zim_info = {}
    try:
        for z in _srv._zim_list_cache or []:
            if z.get("file") == dl["filename"]:
                zim_info = {
                    "title": z.get("title", ""),
                    "name": z.get("name", ""),
                    "has_icon": z.get("has_icon", False),
                }
                break
    except Exception as e:
        log.debug("Failed to cache ZIM metadata for download history: %s", e)
    if almanac:
        from zimi import almanachd

        almanachd.on_installed("max" if almanachd._MAX_RE.match(dl["filename"]) else "hd")
    _record_download_activity(dl, "ok")
    event_type = "updated" if dl.get("is_update") else "download"
    _srv._append_history(
        {
            "event": event_type,
            "ts": time.time(),
            "filename": dl["filename"],
            "size_bytes": dl.get("total_bytes", 0),
            **zim_info,
        }
    )


def _download_thread(dl):
    """Background thread that downloads a file with mirror rotation.

    Tries mirrors in random order for load distribution. On failure, rotates
    to the next mirror. Downloads to a .zim.tmp file first, then atomically
    renames on completion. The .tmp file is preserved across mirror attempts
    so resume works even when switching mirrors.

    On any exit path the queue drains so a waiting download can take this slot.
    """
    tmp_dest = dl["dest"] + ".tmp"
    mirrors = list(dl.get("mirrors", [dl["url"]]))
    # Resolve the metalink mirror list here, off the request thread (a slow
    # or unreachable meta4 fetch must never stall the /manage/download POST).
    meta4 = dl.get("_meta4")
    if meta4:
        # Kiwix ranks its mirrors (priority, lowest first): keep that order,
        # the direct URL (a redirector) last.
        direct = mirrors
        mirrors = []
        try:
            mirrors = list(_fetch_mirrors(meta4))
        except Exception as e:
            log.debug("meta4 mirror fetch failed (%s) — using direct URL", e)
        mirrors += [m for m in direct if m not in mirrors]
    else:
        _random.shuffle(mirrors)
    try:
        # BT-first attempt when a backend is configured AND we can find a
        # plausible torrent companion. Falls through to the HTTP mirror loop
        # on any non-success outcome — never strands the user's download.
        from zimi import p2p as _p2p

        _bt_outcome = None
        _torrent_url = None
        # An engine switch mid-download carries on with the new engine; a
        # second switch inside the same download is a person trying engines,
        # and the third gets HTTP.
        _home = None
        for _attempt in range(ENGINE_RESTARTS):
            _home = None
            try:
                _backend = _p2p.get_backend(data_dir=_srv.ZIMI_DATA_DIR)
            except Exception:
                _backend = None
            if _backend and _torrent_url is None:
                _torrent_url = _resolve_torrent_url(dl["url"]) or ""
            _why = None
            if not (
                _backend
                and _torrent_url
                and _engine_can_carry(_backend, dl["filename"])
            ):
                _why = _why_not_bt(_backend, _torrent_url, _p2p.is_torrent_enabled())
            elif _http_partial_bytes(tmp_dest) or os.path.exists(
                dl["dest"] + BT_HELD_SUFFIX
            ):
                # Bytes already downloaded go to the engine, whose check keeps
                # every piece they hold; HTTP finishes them only when this
                # engine cannot take them.
                _home = _bt_home_for_partial(
                    _backend,
                    dl,
                    tmp_dest,
                    _torrent_url,
                    _p2p.get_staging_dir(_srv.ZIMI_DATA_DIR),
                )
                if _home is None:
                    _why = "partial"
            if _why:
                _bt_outcome = None if _bt_outcome is None else "fallback"
                _bt_fallback(dl, _why)
                break
            try:
                _bt_outcome = _try_bt_download(
                    _backend,
                    dl,
                    torrent_url=_torrent_url,
                    staging_dir=_p2p.get_staging_dir(_srv.ZIMI_DATA_DIR),
                    home=_home,
                )
            except Exception as e:
                log.warning("BT path raised: %s — falling back to HTTP", e)
                _bt_outcome = _bt_fallback(dl, "engine_error")
            if _bt_outcome != "restart":
                break
        if _bt_outcome == "restart":
            # Out of restarts: HTTP brings the file, so the torrent the last
            # engine may still hold goes (remove never touches the library).
            _bt_outcome = _bt_fallback(dl, "restarts")
            if dl.get("bt_info_hash"):
                # The retired engine, and the live one when it is the same
                # client restarted, may each still hold it.
                for engine in {
                    id(e): e for e in (_backend, _p2p.peek_backend()) if e is not None
                }.values():
                    try:
                        engine.remove(dl["bt_info_hash"], delete_files=True)
                    except Exception as e:
                        log.debug(
                            "BT: could not drop %s after restarts: %s",
                            dl["filename"],
                            e,
                        )
        if _bt_outcome is not None:
            if _bt_outcome == "success":
                dl["done"] = True
                log.info("BT download complete: %s", dl["filename"])
                _drop_partials(dl, tmp_dest)
                _post_download_finalize(dl)
                return
            if _bt_outcome == "cancelled":
                _drop_partials(dl, tmp_dest)
                dl["done"] = True
                dl["error"] = "Cancelled"
                return
            if _bt_outcome == "stopped":
                return  # still pending; the next start picks it up
            # Otherwise fall through to HTTP — nothing else to do here.
            # A BT attempt left _source="bt" and stale peer counts on the dl;
            # reset them so the UI reflects the HTTP transport it's now on
            # (matters most for a user-triggered switch-to-direct).
            if dl.get("_source") in (None, "bt"):   # an own source (almanac_hd) keeps its name: it decides what happens after
                dl["_source"] = "http"
            dl["bt_peers"] = 0
            dl["switch_direct"] = False
            dl["checking"] = (
                False  # HTTP verifies nothing; the row must not say it does
            )
        _reclaim_held_partial(dl, tmp_dest, (_home or {}).get("span"))

        success = False
        last_error = None
        rounds = MIRROR_ROUNDS if meta4 else 1
        for round_no in range(rounds):
            if round_no and not _wait_before_next_round(dl):
                dl["done"] = True
                dl["error"] = "Cancelled"
                return
            for mirror_url in mirrors:
                if dl.get("cancelled"):
                    dl["done"] = True
                    dl["error"] = "Cancelled"
                    return
                ok, err = _download_from_url(dl, mirror_url, tmp_dest)
                if ok:
                    if err == "Cancelled":
                        dl["done"] = True
                        dl["error"] = "Cancelled"
                        return
                    success = True
                    break
                last_error = err
                log.warning("Mirror failed for %s: %s", dl["filename"], err)
            if success:
                break
        if not success:
            dl["done"] = True
            tries = f" after {rounds} tries" if rounds > 1 else ""
            dl["error"] = f"All {len(mirrors)} mirror(s) failed{tries}. Last: {last_error}"
            if dl.get("_source") == "almanac_hd":
                from zimi import almanachd

                almanachd.on_failed(dl, "disk" if dl.get("_nospace") else "network", str(last_error or ""))
            _record_download_activity(dl, "failed", str(last_error or ""))
            _srv._append_history(
                {
                    "event": "download_failed",
                    "ts": time.time(),
                    "filename": dl["filename"],
                    "error": dl["error"],
                    **_title_from_filename(dl["filename"]),
                }
            )
            return
        # Same libzim gate as the BT path: a complete-but-corrupt file must
        # never be installed, whatever transport delivered it. Raising here
        # lands in the non-transient handler below (tmp removed, error set).
        try:
            if not dl.get("_chunk"):  # a chunk of a split book is not a ZIM alone: the whole book is opened once it is in
                _srv.open_archive(tmp_dest)
        except Exception as e:
            log.error(
                "Downloaded file failed libzim validation (%s): %s",
                dl["filename"],
                e,
            )
            raise RuntimeError("downloaded file failed validation") from e
        # A download that names its checksum (Almanac HD's release file) installs only that file.
        if not _checksum_ok(dl, tmp_dest):
            log.error("Downloaded file does not match its checksum: %s", loggable(dl["filename"]))
            raise RuntimeError("downloaded file does not match its checksum")
        # Atomic rename: tmp → final
        os.replace(tmp_dest, dl["dest"])
        dl["done"] = True  # Mark done immediately so UI shows completion
        if dl.get("_chunk"):
            # A chunk of Almanac HD's Maximum, staged out of the library's sight: the book goes in once all are here.
            from zimi import almanachd

            almanachd.finish_max(dl)
            return
        log.info(
            "Download complete: %s via %s, refreshing library",
            dl["filename"],
            urlparse(dl.get("_mirror_url", dl["url"])).hostname,
        )
        _post_download_finalize(dl)
        if dl.get("_source") == "peer":
            _adopt_peer_torrent_then_seed(dl)
        else:
            # The BT toggle promises seeding; an HTTP completion (fresh download
            # or BT fallback) must seed too, or niche/updated ZIMs never share.
            _seed_after_http_download(dl)
    except Exception as e:
        is_transient = isinstance(
            e, (urllib.error.URLError, TimeoutError, ConnectionError, OSError)
        )
        if dl.get("_source") == "almanac_hd" and not dl.get("cancelled"):
            from zimi import almanachd

            reason = "disk" if getattr(e, "errno", None) == errno.ENOSPC else (
                "checksum" if "checksum" in str(e) or "validation" in str(e) else "network" if is_transient else "failed")
            almanachd.on_failed(dl, reason, type(e).__name__)
        if not is_transient:
            try:
                os.remove(tmp_dest)
            except OSError:
                pass
        dl["done"] = True
        log.error(
            "Download thread exception for %s: %s", dl["filename"], e, exc_info=True
        )
        dl["error"] = "Download failed"
        if not dl.get("cancelled"):
            # dl["error"], not str(e): the exception can name a local path and
            # the journal is a display surface (and travels in backups). The
            # traceback is already in the log above.
            _record_download_activity(dl, "failed", dl["error"])
            _srv._append_history(
                {
                    "event": "download_failed",
                    "ts": time.time(),
                    "filename": dl["filename"],
                    "error": "Download failed",
                    **_title_from_filename(dl["filename"]),
                }
            )
    finally:
        # Always promote the next queued download into this freed slot.
        with _download_lock:
            _drain_queue()
            _persist_pending_downloads()
        # An installed update leaves the old version's seed pointing at a
        # deleted file — retire it (cheap no-op otherwise).
        if dl.get("is_update") and dl.get("done") and not dl.get("error"):
            try:
                retire_stale_seeds()
            except Exception:
                pass


def _fetch_mirrors(meta4_url):
    """Fetch mirror URLs from a Metalink .meta4 file. Returns list of URLs sorted by priority."""
    try:
        req = urllib.request.Request(meta4_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=15, context=_srv.SSL_CTX) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        ns = "urn:ietf:params:xml:ns:metalink"
        mirrors = []
        for file_el in root.findall(f"{{{ns}}}file"):
            for url_el in file_el.findall(f"{{{ns}}}url"):
                href = (url_el.text or "").strip()
                if not href or not href.startswith("https://"):
                    continue
                # Skip publisher URL (kiwix.org root)
                if href.rstrip("/") == "https://kiwix.org":
                    continue
                try:
                    priority = int(url_el.get("priority", "99"))
                except (ValueError, TypeError):
                    priority = 99
                location = url_el.get("location", "")
                mirrors.append((priority, location, href))
        mirrors.sort(key=lambda x: x[0])
        return [m[2] for m in mirrors]
    except Exception as e:
        log.warning("Failed to fetch mirrors from %s: %s", meta4_url, e)
        return []


_validate_zim_filename = nearbycatalog.validate_zim_filename


def _live_download_id(filename):
    """Id of an active or queued download of `filename`, else None.

    One download per filename: a second request while the first is still
    running (a double click, an Update click from two tabs, a client retry)
    used to start a second worker for the same file. Both raced for the same
    staging file and destination; the loser found its staged file already
    moved and fell back to a full HTTP download of the same ZIM. Callers hand
    back the existing id instead. Takes _download_lock itself; code already
    holding it calls _live_download_id_locked.
    """
    with _download_lock:
        return _live_download_id_locked(filename)


def _live_download_id_locked(filename):
    for existing in list(_active_downloads.values()) + list(_download_queue):
        if (
            existing.get("filename") == filename
            and not existing.get("done")
            and not existing.get("cancelled")
        ):
            log.info(
                "Download already in progress, not starting another: %s",
                loggable(filename),
            )
            return existing["id"]
    return None


def _enqueue_zim_download(url, mirrors, filename, size_bytes=None, extra=None):
    """Build the download record and enqueue it.

    Shared by the Kiwix-catalog and LAN-peer paths — each validates its own
    source and filename before calling this. `extra` merges extra fields into
    the download record (e.g. _source/peer_name for peer pulls).
    """
    global _download_counter
    from zimi import nomadapi

    # Before the NOMAD hand-off and the disk-space gate, so a repeat request
    # gets the running download's id whichever route it took, and a nearly
    # full disk can't turn a harmless repeat into an error.
    existing_id = _live_download_id(filename)
    if existing_id:
        return existing_id, None

    # The catalog's downloads go to NOMAD's library through NOMAD, when asked to.
    if nomadapi.managed() and not (extra or {}).get("_source"):
        return _hand_to_nomad(url, filename, size_bytes, extra)
    dest = join_inside(_srv.ZIM_DIR, filename)
    if dest is None:
        return None, "Invalid filename in URL"

    space_err = _refuse_for_disk_space(size_bytes, dest=dest)
    if space_err:
        log.info("download rejected: %s (%s)", loggable(space_err), loggable(filename))
        return None, space_err

    # Detect if this replaces an existing ZIM (update vs fresh download)
    # Same base (name without its date), either date shape: Kiwix's _YYYY-MM
    # and StreetZim's -YYYY-MM-DD. _extract_zim_date knows both.
    name_prefix, _date = _srv._extract_zim_date(filename)
    is_update = (
        any(
            f != filename
            and f.endswith(".zim")
            and _srv._extract_zim_date(f)[1] is not None
            and _srv._extract_zim_date(f)[0] == name_prefix
            for f in os.listdir(_srv.ZIM_DIR)
            if os.path.isfile(os.path.join(_srv.ZIM_DIR, f))
        )
        if os.path.isdir(_srv.ZIM_DIR)
        else False
    )

    with _download_lock:
        # Re-check under the lock: another request may have registered the
        # same file since the early check above.
        existing_id = _live_download_id_locked(filename)
        if existing_id:
            return existing_id, None
        _download_counter += 1
        dl_id = str(_download_counter)
        dl = {
            "id": dl_id,
            "url": url,
            "mirrors": mirrors,
            "filename": filename,
            "dest": dest,
            "started": time.time(),
            "done": False,
            "error": None,
            "is_update": is_update,
            "size_bytes": size_bytes,
        }
        if extra:
            dl.update(extra)
        queued = _enqueue_or_start(dl)
    log.info(
        "Download %s: %s (%d mirror%s available)",
        loggable("queued" if queued else "started"),
        loggable(filename),
        len(mirrors),
        loggable("s" if len(mirrors) != 1 else ""),
    )
    return dl_id, None


def _hand_to_nomad(url, filename, size_bytes, extra):
    """Ask Project NOMAD to download into its own library and show its progress
    as an ordinary download here. NOMAD stages, renames, records, rebuilds its
    Kiwix library and indexes the ZIM; Zimi only follows."""
    global _download_counter
    from zimi import libfolders, nomadapi

    folder = libfolders.nomad_folder()
    prefix, _date = _srv._extract_zim_date(filename)
    is_update = any(
        f != filename
        and _srv._extract_zim_date(f)[1] is not None
        and _srv._extract_zim_date(f)[0] == prefix
        for f in nomadapi.nomad_files()
    )
    with _download_lock:
        _download_counter += 1
        dl_id = str(_download_counter)
    dl = {
        "id": dl_id,
        "url": url,
        "filename": filename,
        "dest": os.path.join(folder, filename),
        "started": time.time(),
        "done": False,
        "error": None,
        "is_update": is_update,
        "size_bytes": size_bytes,
        "_source": "nomad",
        **(extra or {}),
    }
    named = _title_from_filename(filename)
    try:
        job_id = nomadapi.hand_off(dl, named.get("title") or named.get("name"))
    except nomadapi.NomadError as e:
        log.info("Project NOMAD refused %s: %s", loggable(filename), loggable(e))
        return None, str(e)
    with _download_lock:
        _active_downloads[dl_id] = dl
    log.info(
        "Download handed to Project NOMAD: %s (job %s)",
        loggable(filename),
        loggable(job_id),
    )

    def landed(base):
        gone = [p for p in nomadapi.nomad_files().values() if not os.path.exists(p)]
        libfolders.settle(added=[dl["dest"]], gone=gone)
        # NOMAD replaces an edition by its own name only; a ZIM renamed
        # upstream leaves its old name behind, so Zimi asks NOMAD to delete
        # it and carries its settings, as _post_download_finalize does.
        old = dl.get("replaces")
        if old and nomadapi.is_nomad_path(old) and os.path.isfile(old):
            try:
                nomadapi.delete(os.path.basename(old))
                _carry_zim_state(
                    _srv._zim_short_name(old), _srv._zim_short_name(filename)
                )
            except nomadapi.NomadError as e:
                log.warning(
                    "Project NOMAD kept renamed ZIM %s: %s", loggable(old), loggable(e)
                )
        _record_download_activity(dl, "ok")
        _srv._append_history(
            {
                "event": "updated" if is_update else "download",
                "ts": time.time(),
                "filename": filename,
                "size_bytes": dl.get("total_bytes", 0),
                **named,
            }
        )
        log.info("Project NOMAD finished %s", filename)

    def failed(reason):
        log.warning("Project NOMAD download failed: %s: %s", filename, reason)
        _record_download_activity(dl, "failed", "Download failed")
        _srv._append_history(
            {
                "event": "download_failed",
                "ts": time.time(),
                "filename": filename,
                "error": "Download failed",
                **named,
            }
        )

    nomadapi.follow(dl, job_id, landed, failed)
    return dl_id, None


# ZIMI_OFFLINE refuses a download from the internet: the switch promises
# nothing leaves for the internet, and Auto-update would otherwise start one
# from the cached catalog on its own. A LAN peer (_start_peer_download) is
# not the internet and stays allowed.
OFFLINE_DOWNLOAD_ERROR = "Zimi is offline (ZIMI_OFFLINE)"


def _offline_refusal():
    from zimi import p2p as _p2p

    return OFFLINE_DOWNLOAD_ERROR if _p2p.is_offline() else None


def _start_download(url, size_bytes=None, actor=None):
    """Start a background download via urllib. Returns (download_id, error).

    If the concurrent-download cap is reached, the download is queued.
    `size_bytes` is used to order the queue smallest-first; pass it from the
    catalog when available. Unknown sizes are dispatched after known ones.
    `actor` is whoever asked for it (None = the server did), carried on the
    record so the activity journal can say who when the transfer lands — an
    hour later, on a thread that never saw the request.
    """
    refused = _offline_refusal()
    if refused:
        return None, refused
    # Validate URL — only allow Kiwix-controlled hosts (download.kiwix.org,
    # lbo.download.kiwix.org load-balanced origin, dumps.wikimedia.org/kiwix
    # mirror, any other *.kiwix.org). Prevents attacker-controlled metadata.
    # Stale clients and old catalog caches sometimes carry http:// URLs;
    # upgrading the scheme for otherwise-trusted hosts beats rejecting.
    if url and url.startswith("http://"):
        candidate = "https://" + url[len("http://") :]
        if _is_trusted_kiwix_url(candidate):
            url = candidate
    if not _is_trusted_kiwix_url(url):
        # The 400 alone is undebuggable from a syslog (issue #26) — say why.
        log.info("download rejected: untrusted URL %.120s", loggable(repr(url)))
        return None, "URL not from a trusted Kiwix host"

    # OPDS catalog provides .meta4 metalink URLs. Resolving the mirror list
    # requires a network fetch, which used to run right here in the request
    # thread — five parallel update clicks meant five 15-second stalls
    # (issue #26's "Request timed out" spam). The download thread resolves
    # it instead; the direct URL is always a valid fallback.
    meta4_url = None
    if url.endswith(".meta4"):
        meta4_url = url
        url = url[: -len(".meta4")]

    # A rejected name always comes back as (None, error) — testing the name
    # rather than the message is the same check, and leaves no None to carry
    # into the download record.
    filename, err = _validate_zim_filename(url.split("/")[-1])
    if filename is None:
        log.info(
            "download rejected: %s (url=%.120s)", loggable(err), loggable(repr(url))
        )
        return None, err
    extra = {"_activity": {"actor": actor}}
    if meta4_url:
        extra["_meta4"] = meta4_url
    # A download that is a renamed ZIM's successor replaces the old file.
    old_path = _renames.replaced_by(_srv._extract_zim_date(filename)[0])
    if old_path and os.path.isfile(old_path):
        extra["replaces"] = old_path
        extra["is_update"] = True
    return _enqueue_zim_download(
        url,
        [url],
        filename,
        size_bytes=size_bytes,
        extra=extra,
    )


def _peer_torrent_pending(filename):
    """Where a peer's torrent waits until the pulled file proves it."""
    return _local_torrent_path(filename) + ".peer"


def _fetch_peer_torrent(peer_base, filename, _max_bytes=_srv.TORRENT_MAX_BYTES):
    """Fetch the peer's .torrent of a file being pulled from it and hold it
    aside. It joins the torrent cache only once the pulled file matches it
    (_adopt_peer_torrent). Best effort and quiet: a peer without one answers
    404 and nothing changes."""
    dest = _local_torrent_path(filename)
    if os.path.exists(dest):
        return 0
    try:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
    except OSError:
        return 0
    return _archive_one_torrent(
        f"{peer_base}/torrent/{quote(filename + '.torrent')}",
        _peer_torrent_pending(filename),
        _max_bytes,
        redirects=False,
    )


def _bdecode(data, i=0, depth=0):
    """(value, next index) of the bencoded element at ``i``; ValueError on
    anything malformed. Strings stay bytes."""
    if depth > 32:
        raise ValueError("too deep")
    c = data[i : i + 1]
    if c == b"i":
        end = data.index(b"e", i)
        return int(data[i + 1 : end]), end + 1
    if c == b"l":
        i, out = i + 1, []
        while data[i : i + 1] != b"e":
            v, i = _bdecode(data, i, depth + 1)
            out.append(v)
        return out, i + 1
    if c == b"d":
        i, out = i + 1, {}
        while data[i : i + 1] != b"e":
            k, i = _bdecode(data, i, depth + 1)
            out[k], i = _bdecode(data, i, depth + 1)
        return out, i + 1
    if c.isdigit():
        colon = data.index(b":", i)
        n = int(data[i:colon])
        if colon + 1 + n > len(data):
            raise ValueError("short string")
        return data[colon + 1 : colon + 1 + n], colon + 1 + n
    raise ValueError("bad bencode")


def _torrent_describes(data, filename, zim_path):
    """Whether the .torrent is the one for the file at ``zim_path``: a single
    file named ``filename`` whose bytes hash to every piece the torrent lists.
    A peer's torrent is otherwise only its word; the pieces are what make it
    safe to seed and to hand on. A multi-file torrent cannot be proven from
    one of its files, so it is not kept."""
    try:
        top, _ = _bdecode(data)
        info = top[b"info"]
        length, piece_len, pieces = info[b"length"], info[b"piece length"], info[b"pieces"]
        if info.get(b"name") != filename.encode() or b"files" in info:
            return False
        if length != os.path.getsize(zim_path) or piece_len <= 0 or len(pieces) % 20:
            return False
        if len(pieces) // 20 != -(-length // piece_len):
            return False
        import hashlib

        with open(zim_path, "rb") as f:
            for i in range(0, len(pieces), 20):
                if hashlib.sha1(f.read(piece_len)).digest() != pieces[i : i + 20]:
                    return False
        return True
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, OSError):
        return False


def _adopt_peer_torrent(filename, zim_path):
    """Move the held-aside peer torrent into the torrent cache when the pulled
    file matches it; discard it when it does not."""
    pending = _peer_torrent_pending(filename)
    data = nearbycatalog.read_torrent_file(pending)
    if not data and not os.path.exists(pending):
        return False
    try:
        ok = _torrent_describes(data, filename, zim_path)
        if ok:
            os.replace(pending, _local_torrent_path(filename))
            return True
    except OSError:
        pass
    try:
        os.remove(pending)
    except OSError:
        pass
    log.info("peer torrent for %s does not match the file: discarded", loggable(filename))
    return False


def _adopt_peer_torrent_then_seed(dl):
    """Check the peer's torrent against the pulled file and seed it, in the
    background. Hashing every piece of a large ZIM takes minutes, and the
    download is already done and in the library; a torrent whose pieces do not
    hash the file is removed before anything is seeded. Returns the thread."""

    def run():
        try:
            _adopt_peer_torrent(dl["filename"], dl["dest"])  # a torrent that fails is removed: nothing to seed under
            _seed_after_http_download(dl)
        except Exception as e:
            log.warning("peer torrent check failed for %s: %s", loggable(dl["filename"]), type(e).__name__)

    t = threading.Thread(target=run, name="peer-torrent-check", daemon=True)
    t.start()
    return t


def _start_peer_download(peer_name, filename, size_bytes=None, actor=None):
    """Download a ZIM directly from a discovered LAN peer over HTTP.

    Gated on the share toggle in BOTH directions — with sharing off the
    user has said "internet sources only", so we don't pull from peers
    either. (The /dl serving side checks the same flag.)

    The target URL is built server-side from the *discovered* peer's
    host/port — never from a client-supplied URL — so this can't be coerced
    into fetching an arbitrary host (the peer equivalent of the Kiwix trust
    check). The pull is plain HTTP from the peer's /dl/ endpoint and works
    fully offline; the existing mirror loop handles range/resume and verifies
    the transfer against the peer's Content-Length.
    """
    from zimi import p2p_discovery as _disc

    filename, err = _validate_zim_filename(filename)
    if filename is None:
        return None, err

    if not _disc.is_share_enabled():
        return None, "LAN sharing is turned off"

    peer = next((p for p in _disc.get_peers() if p.get("name") == peer_name), None)
    if peer is None:
        return None, "Peer not found"
    host, port = peer.get("host"), peer.get("port")
    if not host or not port:
        return None, "Peer address unavailable"
    # mDNS is unauthenticated — a hostile responder could advertise a peer at
    # 169.254.169.254 (cloud metadata), a public host, or a localhost-only
    # service. Only pull from LAN/loopback IP literals (see _is_lan_host).
    if not _is_lan_host(host):
        return None, "Peer host not on LAN"

    # Prefer the size the peer advertises (queue ordering + truncation check).
    if size_bytes is None:
        for z in _disc.fetch_peer_list(peer_name) or []:
            if z.get("file") == filename:
                size_bytes = z.get("size_bytes")
                break

    url = f"http://{host}:{int(port)}/dl/{quote(filename)}"
    threading.Thread(
        target=_fetch_peer_torrent,
        args=(f"http://{host}:{int(port)}", filename),
        daemon=True,
    ).start()
    return _enqueue_zim_download(
        url,
        [url],
        filename,
        size_bytes=size_bytes,
        extra={
            "_source": "peer",
            "peer_name": peer_name,
            "_activity": {"actor": actor},
        },
    )


def _start_import(url, size_bytes=None, actor=None):
    """Start a background download from any HTTPS URL. Returns download ID."""
    global _download_counter
    refused = _offline_refusal()
    if refused:
        return None, refused
    if not url.startswith("https://"):
        return None, "URL must use HTTPS"

    # Strip query string and fragment before extracting filename
    clean_url = url.split("?")[0].split("#")[0]
    filename = clean_url.split("/")[-1]
    filename = os.path.basename(filename)
    if not filename or ".." in filename:
        return None, "Invalid filename in URL"
    if not filename.endswith(".zim"):
        return None, "Only .zim files can be imported"
    if not re.match(r"^[\w.\-]+$", filename):
        return None, "Invalid characters in filename"
    public_only = _imports_public_only()
    if public_only:
        from zimi import netguard as _ng

        if _ng.PrivateGuard().refuses(urlparse(url).hostname or ""):
            return None, "That address is on a private network"
    dest = join_inside(_srv.ZIM_DIR, filename)
    if dest is None:
        return None, "Invalid filename in URL"

    space_err = _refuse_for_disk_space(size_bytes, dest=dest)
    if space_err:
        log.info("import rejected: %s (%s)", loggable(space_err), loggable(filename))
        return None, space_err

    with _download_lock:
        _download_counter += 1
        dl_id = str(_download_counter)
        dl = {
            "id": dl_id,
            "url": url,
            "filename": filename,
            "dest": dest,
            "started": time.time(),
            "done": False,
            "error": None,
            "is_update": False,
            "size_bytes": size_bytes,
            # An import is its own kind of event in the activity journal: the
            # admin pointed at a URL nobody's catalog knows about.
            "_activity": {"actor": actor, "type": "import"},
            "_public_only": public_only,
        }
        _enqueue_or_start(dl)
    return dl_id, None


def _get_downloads():
    """Get status of all active/queued/completed downloads.

    Queued items get `queued: True` and zero-progress fields so the UI can
    render them as pending. They keep their position in the list (active
    first, queued after — both sorted by id ascending).
    """
    results = []
    with _download_lock:
        to_remove = []
        for dl_id, dl in _active_downloads.items():
            done = dl.get("done", False)
            error = dl.get("error")
            size = 0
            try:
                if os.path.exists(dl["dest"]):
                    size = os.path.getsize(dl["dest"])
            except OSError:
                pass
            total = dl.get("total_bytes", 0)
            downloaded = dl.get("downloaded_bytes", 0)
            pct = min(100.0, round(downloaded / total * 100, 1)) if total > 0 else 0
            mirror_host = urlparse(dl.get("_mirror_url", dl["url"])).hostname or ""
            mirror_count = len(dl.get("mirrors", []))
            results.append(
                {
                    "id": dl_id,
                    "filename": dl["filename"],
                    "url": dl["url"],
                    "mirror_host": mirror_host,
                    "mirror_count": mirror_count,
                    "size_bytes": size,
                    "total_bytes": total,
                    "downloaded_bytes": downloaded,
                    "percent": pct,
                    "done": done,
                    "error": error,
                    "elapsed": round(time.time() - dl["started"], 1),
                    "is_update": dl.get("is_update", False),
                    "queued": False,
                    "paused": bool(dl.get("paused", False)),
                    "source": dl.get("_source", "http"),
                    "bt_peers": dl.get("bt_peers", 0),
                    "fallback": dl.get("fallback", ""),
                    "fallback_key": fallback_row_key(dl),
                    "checking": bool(dl.get("checking")),
                    "switching_direct": bool(dl.get("switch_direct", False)),
                    "reused_bytes": dl.get("reused_bytes", 0),
                    "kept_bytes": dl.get("kept_bytes", 0),
                }
            )
            # Clean up completed downloads older than 1 hour
            if done and (time.time() - dl["started"]) > 3600:
                to_remove.append(dl_id)
        for dl in _download_queue:
            results.append(
                {
                    "id": dl["id"],
                    "filename": dl["filename"],
                    "url": dl["url"],
                    "mirror_host": "",
                    "mirror_count": len(dl.get("mirrors", [])),
                    "size_bytes": 0,
                    "total_bytes": dl.get("size_bytes") or 0,
                    "downloaded_bytes": 0,
                    "percent": 0,
                    "done": False,
                    "error": None,
                    "elapsed": round(time.time() - dl["started"], 1),
                    "is_update": dl.get("is_update", False),
                    "queued": True,
                    "scheduled": bool(dl.get("scheduled", False)),
                }
            )
        for dl_id in to_remove:
            del _active_downloads[dl_id]
    return results
