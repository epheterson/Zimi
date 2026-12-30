"""HTTP request handler for Zimi.

Rate limiting, metrics, usage tracking, template loading, and the ZimHandler
class. Public API routes (search, read, suggest, list, random, resolve, etc.)
and static/ZIM content serving. Manage routes delegate to zimi.manage.
"""

import base64
import datetime
import gzip
import hashlib
import ipaddress
import json
import logging
import os
import random as _random
import re
import select
import shutil
import socket
import sys
import threading
import time
import traceback
import zlib
from html import escape
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote, quote

import zimi.server as _srv
from zimi import bestanswer as _bestanswer
from zimi import bookpages as _bookpages
from zimi import changes as _changes
from zimi import debuglog as _debuglog
from zimi import zimparts
from zimi import manage as _manage_mod
from zimi import netguard as _netguard
from zimi import sso as _sso
from zimi import users as _users
from zimi import zimblob as _zimblob
from zimi.manage import (
    _manage_auth_challenge,
    handle_manage_get,
    handle_manage_post,
)
from zimi.safety import header_value, join_inside, loggable

log = logging.getLogger("zimi")

# A game that showed "This game failed to start" says so here, so the cause
# lands in the server log. Capped per hour: anyone can post it.
_GAMES_START_LOG_PER_HOUR = 30
_games_start_logged = []


def _log_games_start(data):
    now = time.time()
    _games_start_logged[:] = [t for t in _games_start_logged if now - t < 3600]
    if len(_games_start_logged) >= _GAMES_START_LOG_PER_HOUR or not isinstance(
        data, dict
    ):
        return
    _games_start_logged.append(now)

    def clean(v):
        return loggable(v or "")[:300]

    log.warning(
        "ZimiGames start: %s on %s: %s",
        clean(data.get("outcome")),
        clean(data.get("page")),
        clean(data.get("why")) or "no error recorded",
    )


# A client that hangs up mid-response surfaces as one of these when the
# handler writes to the dead socket. That is the CLIENT's doing, not a server
# error — under load (e.g. every UI poller timing out at once, #51) treating
# it as an error printed an interleaved traceback storm plus bogus 500s that
# read like a crash. Every dispatch backstop routes these to one debug line.
# Windows reports a client that closed its end as ConnectionAbortedError
# (WinError 10053) on the next write, where macOS and Linux say BrokenPipe.
_DISCONNECT_ERRS = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)

# ============================================================================
# Rate Limiting
# ============================================================================


# Reverse-proxy hops whose forwarded client-IP headers we trust. Optional
# operator override (comma-separated CIDRs); empty default = trust any private/
# loopback/link-local hop. The origin is never directly WAN-reachable — a
# forwarding hop is always private — so the default is safe, and an operator on
# an unusual topology can still pin it explicitly.
def _load_trusted_proxy_cidrs():
    raw = os.environ.get("ZIMI_TRUSTED_PROXIES", "").strip()
    if not raw:
        return None  # sentinel: use the "any private hop" heuristic
    nets = []
    for tok in raw.split(","):
        tok = tok.strip()
        if not tok:
            continue
        try:
            nets.append(ipaddress.ip_network(tok, strict=False))
        except ValueError:
            pass
    return nets or None


_TRUSTED_PROXY_CIDRS = _load_trusted_proxy_cidrs()

# Carrier-grade NAT / overlay-network shared address space (RFC 6598). Tailscale
# hands every node a 100.64.0.0/10 address (and ZeroTier-style overlays live in
# comparable private-by-convention ranges); the block is deliberately excluded
# from the public routing table. Python's ipaddress.is_private is False for it,
# so without this Zimi classifies Tailscale peers as PUBLIC and locks management
# on them (#36 — the lock "came and went" as the reporter switched between LAN
# and Tailscale). Defined in zimi.netguard, which also keeps web captures
# off it.
CGNAT_NET = _netguard.CGNAT_NET

# Default on. An inbound TCP connection with a 100.64/10 source cannot complete a
# handshake from the public internet — the return path to that range is
# unroutable — so such a connection means genuine membership in a shared/overlay
# network (Tailscale, ZeroTier), which is a private-tier peer. Residual risk: a
# host whose OWN uplink sits inside a carrier's CGNAT could in theory see other
# subscribers of that carrier in the same range; operators in that situation set
# a management password (and ZIMI_TRUST_CGNAT=0) to opt out.
_TRUST_CGNAT = os.environ.get("ZIMI_TRUST_CGNAT", "1").strip().lower() not in (
    "0",
    "false",
    "no",
    "off",
    "",
)


def _is_trusted_net(ip):
    """True when an ipaddress object is on a private-tier network: RFC1918/ULA
    private, loopback, link-local, or (unless ZIMI_TRUST_CGNAT=0) the
    100.64.0.0/10 CGNAT/overlay range Tailscale and similar mesh VPNs use.

    This is the single source of truth for "trusted tier" so the direct-client
    check, the proxy-hop check, and the forwarded-claim refusal stay symmetric:
    any address this trusts as a direct peer is equally refused when merely
    *claimed* in a forwarded header from a trusted hop.
    """
    if ip.is_private or ip.is_loopback or ip.is_link_local:
        return True
    if _TRUST_CGNAT and ip in CGNAT_NET:
        return True
    return False


# GET /events: a comment this often on a quiet stream (well inside proxies'
# idle limits: Cloudflare closes at 100 s), a new stream this often, and the
# browser's wait before opening it again after the server went away.
_EVENTS_HEARTBEAT_S = 25
_EVENTS_MAX_S = 15 * 60
_EVENTS_RETRY_MS = 5000
# Each open stream holds a thread and a socket for up to _EVENTS_MAX_S, so how
# many may be open is capped: all together, and per client (the real client
# address, _client_ip: a few windows of one person, not a few thousand of one
# script; not for this machine or the local network reached directly, which the
# rate limiter leaves unlimited too). A full server answers 429 with
# Retry-After; the page waits that long (app.js _LIVE_RETRY_MS) rather than
# asking again at once. A closed tab gives its slot back within
# _EVENTS_PEER_CHECK_S: the stream looks at its socket that often, because a
# write to a closed peer can still succeed once, so the heartbeat alone takes
# up to two of them to notice.
_EVENTS_MAX_STREAMS = 256
_EVENTS_MAX_PER_IP = 8
_EVENTS_FULL_RETRY_S = 60
_EVENTS_PEER_CHECK_S = 1
_events_open = {}  # client ip -> streams open now
_events_lock = threading.Lock()


def _events_enter(ip, per_client=True):
    """Count one more stream for ``ip``: False when the server already holds as
    many as it may, or (``per_client``) that client does."""
    with _events_lock:
        if sum(_events_open.values()) >= _EVENTS_MAX_STREAMS or (
            per_client and _events_open.get(ip, 0) >= _EVENTS_MAX_PER_IP
        ):
            return False
        _events_open[ip] = _events_open.get(ip, 0) + 1
        return True


_SEARCH_PEER_POLL_S = 0.5  # how often a streamed search looks for its client having left


def _peer_gone(sock):
    """True when the client has closed its end: the socket reads as ready with
    nothing to read. A client sends nothing on an open stream. Plain sockets
    only: ``recv`` with flags raises on a TLS socket, which would read as gone."""
    try:
        ready, _, _ = select.select([sock], [], [], 0)
        return bool(ready) and sock.recv(1, socket.MSG_PEEK) == b""
    except (OSError, ValueError):
        return True


def _events_leave(ip):
    with _events_lock:
        left = _events_open.get(ip, 0) - 1
        if left > 0:
            _events_open[ip] = left
        else:
            _events_open.pop(ip, None)


RATE_LIMIT = int(
    os.environ.get("ZIMI_RATE_LIMIT", "60")
)  # API requests per minute per IP (0 = disabled)
# This machine and the local network search unlimited (#104: "If everything
# is local, searches shouldn't be restricted"). The budget is for anonymous
# internet clients. An operator who sets ZIMI_RATE_LIMIT gets it everywhere,
# private clients on the trusted tier as before.
RATE_LIMIT_EXPLICIT = bool(os.environ.get("ZIMI_RATE_LIMIT", "").strip())
RATE_LIMIT_CONTENT = (
    RATE_LIMIT * 20
)  # /w/ sub-resources: icons, CSS, images (1200/min default)
# The Almanac's background lookups: one or two a draw, and a /almanac-links batch can try hundreds of titles under the
# archive lock, so a budget of their own well under the content one (120/min default).
RATE_LIMIT_ALMANAC = RATE_LIMIT * 2
# Trusted clients (valid manage credential, or any private-network client on
# a passwordless instance) get 10x headroom: the manage UI polls downloads/
# peers/BT status every couple of seconds and was 429-ing itself off the
# base budget (#30). Anonymous public traffic keeps the base limit.
RATE_LIMIT_TRUSTED = int(
    os.environ.get("ZIMI_RATE_LIMIT_TRUSTED", str(RATE_LIMIT * 10))
)
# Credential checks get their own much tighter budget. /login is the one
# unauthenticated endpoint that runs PBKDF2 (600k iterations), so the same cap
# defends against both password guessing and CPU exhaustion.
RATE_LIMIT_LOGIN = int(os.environ.get("ZIMI_RATE_LIMIT_LOGIN", "10"))
_rate_buckets = {}  # {ip: [timestamps]} — API endpoints
_rate_buckets_content = {}  # {ip: [timestamps]} — /w/ content
# The offline keeper (sw.js keepOwnZim) pulls the games' and the Almanac's few hundred pages in the background, on
# every deploy and every new device. On the page's own /w/ budget it ate the whole minute, and the page that was being
# opened got `rate limited` for a script ("This game failed to start" on Loopy and Quizzical). Its requests, which
# say so and ask only for Zimi's own ZIMs, count in a bucket of their own.
KEEP_HEADER = "X-Zimi-Keep"
_OWN_ZIM_PATH_PREFIX = "/w/zimi_"
_rate_buckets_keep = {}  # {ip: [timestamps]}
# Both apps whole are ~1,200 files (the games' puzzles and thumbnails included), kept in one burst: the keeper's budget
# is a multiple of the page's, or the second app's pages came back 429 and its mark was never written.
RATE_LIMIT_KEEP_FACTOR = 4
# The Almanac's background lookups (/almanac-links, /almanac-place) fire on their own whenever it draws; on the
# strict API budget they ate what the person's taps (search, read) needed, and answered 429 themselves. They
# count in a bucket of their own (RATE_LIMIT_ALMANAC).
_ALMANAC_BACKGROUND_PATHS = frozenset(("/almanac-links", "/almanac-place"))
_rate_buckets_almanac = {}  # {ip: [timestamps]}
_rate_buckets_login = {}  # {ip: [timestamps]} — POST /login
_rate_lock = threading.Lock()
# A signed-in account's bucket: its name behind a prefix no address can start with.
_ACCOUNT_RATE_KEY = "account:"

# How long a browser may reuse a ZIM entry without asking.
#
# The trade is staleness against round trips, and both sides have burned us. An
# immutable 24h cache once left a deleted capture's unstyled pages on a phone
# for an afternoon; `no-cache` then made Back to a 400-file captured page
# revalidate 52 assets and take eight seconds. A minute is long enough that
# going back to what you were just reading is instant, and short enough that a
# replaced archive corrects itself before anybody files a bug — the ETag
# carries the ZIM file's size and mtime, so the correction is automatic.
ZIM_CONTENT_MAX_AGE = 60
_OWN_ZIM_NAMES = frozenset(
    o.name for o in __import__("zimi.ownzims", fromlist=["OWN"]).OWN
)


def own_zims_version():
    """One token for Zimi's own ZIMs (the games, the Almanac), from the
    stamp beside each built file (the hash of its source). A rebuilt own
    ZIM is then a different worker, so the phone drops the copies of its
    pages it kept and every open window reloads, as for a changed script:
    they are code, and the page, its scripts and its strings must match."""
    from zimi import ownzims

    out = []
    try:
        for fn in sorted(os.listdir(ownzims.OUT_DIR)):
            if fn.endswith(".zim.source"):
                with open(os.path.join(ownzims.OUT_DIR, fn), encoding="ascii") as f:
                    out.append(fn + f.read().strip())
    except OSError:
        pass
    return hashlib.md5("".join(out).encode()).hexdigest()[:8]


# A word said by the server: kept by the browser for a minute, so a second
# tap is instant and a voice downloaded or removed is heard a minute later
# at most (the server keeps its own cache).
VOICE_MAX_AGE_S = 60
VOICE_SAMPLE_MAX_AGE_S = 86400  # a clip ships with the build and changes with it

# Verified Bearer credentials, keyed by digest so the PBKDF2 check runs once
# per credential per TTL — not on every polled request.
_authed_cache = {}  # {sha256(bearer): expiry_ts}
_AUTHED_CACHE_TTL = 300.0
# An article opened on its own over plain http (a bookmark, a shared link, a
# new tab on http://knowledge.lan) cannot be told from the reader's own iframe
# load: browsers send Sec-Fetch-Dest only to secure origins, so the server
# served the bare page. The page can tell: framed, it stays; alone, it reopens
# through the shell (?view=1, which the /w/ route already honours). Only added
# where the header is missing; https and localhost never see it.
_REOPEN_IN_SHELL_SCRIPT = (
    "<script>(function(){if(window.top!==window.self)return;"
    "var u=new URL(location.href);if(u.searchParams.has('raw'))return;"
    "u.searchParams.set('view','1');location.replace(u.href)})()</script>"
)
_HEAD_OPEN_RE = re.compile(r"<head\b[^>]*>", re.IGNORECASE)


def _with_reopen_in_shell(text):
    m = _HEAD_OPEN_RE.search(text)
    at = m.end() if m else 0
    return text[:at] + _REOPEN_IN_SHELL_SCRIPT + text[at:]


# A zimit 1 ZIM (Off the Grid, the 2023 web captures) opens on A/index.html,
# whose load.js registers a replay service worker and then sends the page on
# to the capture. Two things in it assume nothing else controls the page:
# - it waits only for "a controller", and Zimi's own worker (scope /) already
#   is one, so the first open posted to the wrong worker and spun forever;
# - it moves on with location.href =, which leaves index.html in history, so
#   Back (the iPhone edge swipe) landed on it and was sent forward again.
# Served through Zimi, it waits for the replay worker and moves on with
# location.replace. The ETag carries ZIMIT1_LOADER_MEND so a copy cached
# before the mend is fetched again.
ZIMIT1_LOADER_MEND = "zimit1-loader-2"
_ZIMIT1_LOADER_ENTRY = "load.js"
_ZIMIT1_REPLAY_SW = "sw.js?replayPrefix"
_ZIMIT1_WAIT_RE = re.compile(r"if\s*\(\s*!\s*sw\.controller\s*\)")
_ZIMIT1_GO_RE = re.compile(r"window\.location\.href\s*=\s*prefix\s*;")


def _is_zimit1_loader(entry_path):
    return entry_path.rsplit("/", 1)[-1] == _ZIMIT1_LOADER_ENTRY


def _mend_zimit1_loader(text):
    if "addColl" not in text or "topTemplateUrl" not in text:
        return text
    text = _ZIMIT1_WAIT_RE.sub(
        "if (!sw.controller || sw.controller.scriptURL.indexOf(%r) < 0)"
        % _ZIMIT1_REPLAY_SW,
        text,
    )
    return _ZIMIT1_GO_RE.sub("window.location.replace(prefix);", text)


# "Remember me" user-session cookie lifetime (seconds). 30 days — long enough
# for a kid's device to stay logged in, short enough to age out abandoned tokens.
SESSION_COOKIE_MAX_AGE = 30 * 24 * 3600


def games_day(now=None):
    """The server's day (YYYY-MM-DD) and its UTC offset in minutes, in its own time zone."""
    now = now or datetime.datetime.now().astimezone()
    return {
        "day": now.date().isoformat(),
        "utcOffsetMin": int(now.utcoffset().total_seconds() // 60),
    }


# Snippets ride the content bucket: one search fans out to ~10 snippet
# fetches, which burned the whole API budget in a few searches (#30's
# cousin). Pinned by tests — moving /snippet back to the API bucket is a
# regression, not a cleanup.
_RATE_LIMITED_API_PATHS = (
    "/search",
    "/games/board",
    "/zim-updates",
    "/places",
    "/places/suggest",
    "/map-for",
    "/tube",
    "/tube/play",
    "/exchange",
    "/reddot",
    "/wiki",
    "/books",
    "/dictionary",
    "/fieldguide",
    "/map-home",
    "/read",
    "/suggest",
    "/random",
    "/chunks",
    "/entries",
    "/bestanswer",
    "/openapi.json",
    "/almanac-links",
    "/almanac-satellites",
    "/almanac-hd",
    "/almanac-ages",
    "/almanac-place",
    "/games-links",
    "/almanac-view",
    "/games-search",
    "/own-offline",
    "/events",
    "/debuglog",
)

# The apps' routes below their bare path (/exchange/question, /reddot/post):
# matched exactly, they answered without limit.
_RATE_LIMITED_API_PREFIXES = (
    "/exchange/",
    "/reddot/",
    "/tube/",
    "/wiki/",
    "/books/",
    "/dictionary/",
    "/fieldguide/",
)

# High-frequency read-only manage polls. While a download runs the manage UI
# keeps three independent timers alive — downloads+seeding every 2s, activity
# every 5s, BT status in bursts — which together demand ~72 req/min, over the
# 60/min base API budget. The v1.7.2 fix leaned on the 10x "trusted" tier, but
# that only applies to a valid Bearer credential or a private-IP passwordless
# instance; behind a reverse proxy (non-private client IP) or with a manage
# password set, the client drops to the base budget and the panel 429s itself
# blank (#30, reopened). These are cheap local JSON reads, so they ride the
# generous content bucket (1200/min) — trust-independent — instead. Still
# capped, so it's not an abuse hole; just not on the strict search/read budget.
_POLL_PATHS = frozenset(
    (
        "/manage/downloads",
        "/manage/seeding",
        "/manage/activity",
        "/manage/bt-status",
        "/manage/status",
        "/manage/mirror",
        "/manage/health",
        "/manage/export-bookmarks",
        # /metrics is the same shape of traffic from a different client: a
        # Prometheus scraper polling on a fixed interval (15s is the stock
        # default, and several replicas may scrape the same target). It is a
        # cheap in-memory read, so it belongs on the generous content bucket
        # rather than competing with search for the 60/min API budget. It must
        # be rate-limited AT ALL, though: it is admin-gated, and that gate can
        # run PBKDF2 on an attacker-supplied Bearer, so leaving it unlimited
        # would hand out a CPU-exhaustion oracle that every /manage/ path
        # already denies.
        "/metrics",
    )
)

# The ONLY paths an anonymous visitor may reach when the public-access policy is
# ``private``. Everything else 401s until they log in. The set is deliberately
# minimal — enough to render the login screen and authenticate, nothing that
# reveals library contents:
#   /                     the SPA shell (static HTML, no data)
#   /whoami               so the client learns it must show the login screen
#   /health               aggregate status; already allow-filtered (→ 0 zims)
#   /login /logout        the auth transitions themselves
#   favicons / touch icon chrome the shell references
# Prefixes: /static/ (app.js, app.css, i18n, sw.js, pdfjs, manifest) and
# /manage/ (self-gated — its own admin challenge blocks non-admins, while the
# pre-auth has-password/has-token the login modal needs stay reachable).
_PRIVATE_LOGIN_SURFACE_EXACT = frozenset(
    (
        "/",
        "/whoami",
        "/health",
        "/login",
        "/logout",
        "/favicon.ico",
        "/favicon.png",
        "/favicon-64.png",
        "/apple-touch-icon.png",
    )
)
# The Field Guide's quotes: public-domain text, open to whoever is at the door
# (the library behind them is not; see _fieldguide_is_bare). /match names a
# situation from the guide's own phrase lists; it reads no ZIM, so the "What's
# happening?" box works at the door too. On the door's and the setup's lists
# only while ZIMI_FIELDGUIDE is on (_open_at_the_door).
_FIELDGUIDE_DOOR = frozenset(
    (
        "/fieldguide",
        "/fieldguide/home",
        "/fieldguide/situation",
        "/fieldguide/print",
        "/fieldguide/match",
    )
)
_PRIVATE_LOGIN_SURFACE_PREFIX = ("/static/", "/manage/")
# What a fresh install answers before its setup is done: the page itself.
_SETUP_SURFACE = frozenset(
    (
        "/manage/has-password",
        "/manage/access",
        "/manifest.json",
        "/sw.js",
    )
)


def _open_at_the_door(path, surface):
    """Whether a path is on a pre-sign-in list: the list itself, or the Field
    Guide's quotes while that feature is on."""
    return path in surface or (path in _FIELDGUIDE_DOOR and _srv.fieldguide_enabled())


# Asked by the shell once for every wiki article opened (its language menu,
# and Zimipedia's reader beside it): the traffic of reading, like /snippet,
# so it rides the content bucket. On the API budget, a 429 left the language
# menu silently empty.
_CONTENT_PATHS = frozenset(("/snippet", "/wiki/article"))


_HD_TILE_PREFIX = "/w/zimi_almanac_"


def _is_almanac_hd_file(path):
    """An Almanac HD tile or list of layers (any ZIM of the set, the flavour's hd/ folder included): small static files
    the 3D view asks for by the dozen a second when it flies (six at a time, each a few dozen KB). They are the picture,
    not a lookup: no budget, or a fast fly-through answered 429 and the globe went blind.
    """
    if not path.startswith(_HD_TILE_PREFIX) or not (
        path.endswith(".webp") or path.endswith("/hd.json")
    ):
        return False
    if not ("/hd/" in path or "_hd" in path):
        return False
    # Only a name of the data set: any other ZIM under this prefix is a lookup under the global lock, and limited.
    from zimi.server import DATA_PACKS

    return path[len("/w/") :].split("/", 1)[0] in DATA_PACKS


def _rate_class(path):
    """(is_rate_limited, uses_content_bucket) for a GET path."""
    if _is_almanac_hd_file(path):
        return False, True
    is_content = path.startswith("/w/") or path in _CONTENT_PATHS or path in _POLL_PATHS
    limited = (
        is_content
        or path in _RATE_LIMITED_API_PATHS
        or path.startswith(_RATE_LIMITED_API_PREFIXES)
        or path.startswith("/manage/")
    )
    return limited, is_content


def _check_rate_limit(ip, content=False, limit=None, buckets=None):
    """Check if IP has exceeded rate limit. Returns seconds to wait, or 0 if OK."""
    if limit is None:
        limit = RATE_LIMIT_CONTENT if content else RATE_LIMIT
    if limit <= 0:
        return 0
    if buckets is None:
        buckets = _rate_buckets_content if content else _rate_buckets
    now = time.time()
    window = 60.0  # 1 minute window
    with _rate_lock:
        timestamps = buckets.get(ip, [])
        # Prune old entries
        timestamps = [t for t in timestamps if now - t < window]
        if len(timestamps) >= limit:
            retry_after = max(1, int(timestamps[0] + window - now) + 1)
            buckets[ip] = timestamps
            return retry_after
        timestamps.append(now)
        buckets[ip] = timestamps
        # Periodic cleanup of stale IPs
        if len(buckets) > 1000:
            stale = [k for k, v in buckets.items() if not v or now - v[-1] > window]
            for k in stale:
                del buckets[k]
        # Hard cap: prevent unbounded memory growth from IP spoofing
        if len(buckets) > 10000:
            buckets.clear()
    return 0


# The Almanac's "What stops being true" sheet: how old each piece of outside
# data on this machine is. Every answer is a file read here; nothing is
# fetched, and asking never starts a refresh.
_TZDATA_FILES = ("/usr/share/zoneinfo/tzdata.zi", "/usr/share/zoneinfo/+VERSION")
_tz_map_source = None


def _tzdata_version():
    """The IANA time zone database version this machine's Python sees."""
    try:
        import tzdata  # the pip package, when installed (Windows, slim images)

        return tzdata.IANA_VERSION
    except (ImportError, AttributeError):
        pass
    for path in _TZDATA_FILES:
        try:
            with open(path, encoding="ascii", errors="replace") as f:
                head = f.readline().strip()
        except OSError:
            continue
        m = re.search(r"(\d{4}[a-z])", head)
        if m:
            return m.group(1)
    return None


def _almanac_ages():
    global _tz_map_source
    from zimi import catalog_snapshot as _snap
    from zimi import library as _lib
    from zimi import satellites as _sats

    if _tz_map_source is None:
        try:
            with open(
                os.path.join(_STATIC_DIR, "tz-borders.json"), encoding="utf-8"
            ) as f:
                m = re.search(r'"source":"[^"]*?(\d{4}[a-z])', f.read(512))
            _tz_map_source = m.group(1) if m else ""
        except OSError:
            _tz_map_source = ""
    sats = _sats.get(allow_refresh=False)
    cache = _lib._full_catalog_path()
    if os.path.exists(cache):
        catalog = {
            "source": "cache",
            "as_of": time.strftime("%Y-%m-%d", time.gmtime(os.path.getmtime(cache))),
        }
    else:
        catalog = {"source": "snapshot", "as_of": _snap.built_at() or None}
    return {
        "tzdata": _tzdata_version(),
        "tz_map": _tz_map_source or None,
        "satellites": {"fetched": sats.get("fetched"), "source": sats.get("source")},
        "catalog": catalog,
    }


def _almanac_links_response(handler, qids, langs, titles=None):
    """Shared GET/POST handler body for /almanac-links.

    Validates the batch shape/size, then batch-resolves the closed set of
    Wikidata Q-IDs to installed articles (hits only). Q-ID format validation
    lives in resolve_almanac_qids, so a malformed token is silently skipped,
    not an error. `titles` is an optional {qid: english_title} map (POST only)
    powering the exact-title fallback for ZIMs without a prebuilt Q-ID index.
    Returns {"links": {qid: {zim, path, title}}}.
    """
    if not isinstance(qids, list):
        return handler._json(400, {"error": "'qids' must be a list"})
    if len(qids) > _srv.ALMANAC_QID_BATCH_MAX:
        return handler._json(
            400,
            {"error": f"too many qids (max {_srv.ALMANAC_QID_BATCH_MAX})"},
        )
    if langs is not None and not isinstance(langs, list):
        return handler._json(400, {"error": "'langs' must be a list"})
    if titles is not None and not isinstance(titles, dict):
        return handler._json(400, {"error": "'titles' must be an object"})
    links = _srv.resolve_almanac_qids(qids, langs, titles)
    return handler._json(200, {"links": links})


# ============================================================================
# Metrics
# ============================================================================

_metrics = {
    "start_time": time.time(),
    "requests": {},  # {endpoint: count}
    "latency_sum": {},  # {endpoint: total_seconds}
    "errors": 0,
    "rate_limited": 0,
}
_metrics_lock = threading.Lock()

# The endpoint keys in _metrics are a CLOSED SET of source literals — every
# _record_metric call site passes a hardcoded string ("/search", "/read",
# "/chunks", "/suggest", "/snippet", "/random"). That invariant is what makes
# it safe to publish them as a Prometheus label: label cardinality is bounded
# by the number of call sites, not by traffic.
#
# NEVER pass a request-derived value here (parsed.path, a ZIM name, a query, a
# user agent). A crawler walking /w/<zim>/<anything> would mint a new time
# series per URL, and an unbounded label is how you take down the scraper's
# TSDB from the outside. The cap below is the belt to that suspenders: once we
# hold this many distinct endpoints, new keys stop being created (existing ones
# keep counting), the same bounding _SEARCH_QUERY_CAP applies to query stats.
# It cannot trigger today; it exists so a future careless call site degrades
# into a missing series instead of a cardinality explosion.
_METRIC_ENDPOINT_CAP = 64


def _zim_scope(zim_param):
    """A ?zim= value as search takes it: None (every ZIM), one name, or a list."""
    names = [z.strip() for z in (zim_param or "").split(",") if z.strip()]
    return names[0] if len(names) == 1 else (names or None)


def _search_answer(result, filter_zim, fast):
    """A full /search answer with `incomplete`: the searched sources whose
    title index is still building or that have no full-text index (see
    search.index_gaps). Read at answer time, so a cached result never carries
    a stale state; a copy, so the cache keeps none. The fast path, titles by
    design and run on every keystroke, does not ask."""
    if fast or result.get("error"):
        return result
    from zimi.search import index_gaps

    scope = [filter_zim] if isinstance(filter_zim, str) else filter_zim
    gaps = index_gaps(scope, {r["zim"] for r in result.get("results", [])})
    return dict(result, incomplete=gaps) if gaps else result


def _fieldguide_hint(query, lang="en"):
    """The Field Guide's hint for a typed query in the reader's language (and
    English), or None. Never fails a search; None while the guide is off."""
    if not _srv.fieldguide_enabled():
        return None
    try:
        from zimi import fieldguide

        return fieldguide.hint(query, lang)
    except Exception:
        log.exception("field guide hint failed")
        return None


def _with_fieldguide(answer, guide):
    """A search answer with the Field Guide's hint beside its results (a
    copy: the answer may be a cached one). A situation's own word is not a
    misspelling: "lost" is not offered "lit"."""
    if not guide or answer.get("error"):
        return answer
    return {k: v for k, v in answer.items() if k != "did_you_mean"} | {
        "fieldguide": guide
    }


def _record_metric(endpoint, latency, error=False):
    """Record a request metric."""
    # When somebody last wanted something. Read by the shape worker, which will
    # not touch the libzim lock while a person is using the library — see
    # server._shape_backfill. Written without a lock on purpose: it is a float
    # nobody coordinates on, and putting the metrics mutex on the fast path of
    # every request to keep a heartbeat exact would cost more than it buys.
    _srv.LAST_REQUEST_AT = time.time()
    with _metrics_lock:
        known = endpoint in _metrics["requests"]
        if known or len(_metrics["requests"]) < _METRIC_ENDPOINT_CAP:
            _metrics["requests"][endpoint] = _metrics["requests"].get(endpoint, 0) + 1
            _metrics["latency_sum"][endpoint] = (
                _metrics["latency_sum"].get(endpoint, 0) + latency
            )
        if error:
            _metrics["errors"] += 1


def _metrics_snapshot():
    """A consistent copy of the RAW counters, taken under one lock acquisition.

    Both renderers (the JSON at /manage/stats and the Prometheus exposition at
    /metrics) build from this, so they can never disagree about what a request
    count was, and neither holds the lock while formatting strings. Raw means
    raw: the latency SUM, not a derived average — Prometheus needs the sum and
    the count separately, and the JSON does its own rounding.
    """
    with _metrics_lock:
        return {
            "start_time": _metrics["start_time"],
            "requests": dict(_metrics["requests"]),
            "latency_sum": dict(_metrics["latency_sum"]),
            "errors": _metrics["errors"],
            "rate_limited": _metrics["rate_limited"],
        }


def _get_metrics():
    """Get current metrics snapshot.

    This shape is consumed by the admin UI (via /manage/stats) and is frozen —
    /metrics adds a second rendering of the same counters, it does not replace
    this one.
    """
    snap = _metrics_snapshot()
    uptime = time.time() - snap["start_time"]
    total_reqs = sum(snap["requests"].values())
    endpoints = {}
    for ep, count in snap["requests"].items():
        avg_latency = snap["latency_sum"].get(ep, 0) / count if count > 0 else 0
        endpoints[ep] = {
            "count": count,
            "avg_latency_ms": round(avg_latency * 1000, 1),
        }
    return {
        "uptime_seconds": round(uptime),
        "total_requests": total_reqs,
        "errors": snap["errors"],
        "rate_limited": snap["rate_limited"],
        "endpoints": endpoints,
    }


# ── Prometheus text exposition (GET /metrics) ────────────────────────────────
#
# Why a SEPARATE PATH rather than ?format=prometheus or Accept negotiation on
# the existing JSON:
#
#   * There is no JSON caller at /metrics to keep compatible. The snapshot has
#     never had a URL of its own — it is one field of the admin-only
#     /manage/stats payload the SPA reads. So "add a format, don't replace one"
#     is satisfied by construction: /manage/stats is not touched.
#   * `metrics_path` in a Prometheus scrape_config already defaults to
#     /metrics. A separate path means an operator writes a target and nothing
#     else. A query parameter would work (`params: {format: [prometheus]}`) but
#     it is a stanza every operator has to know about and every copy-pasted
#     config has to carry — a contortion for zero gain.
#   * Accept negotiation is the worst of the three: the scraper sends its own
#     Accept header (an OpenMetrics/text preference list), so we would be
#     negotiating against a header we do not control, and per-scrape request
#     headers are a recent and unevenly available Prometheus feature.
#
# The exposition follows text format version 0.0.4: HELP and TYPE exactly once
# per family, counters suffixed _total, latency published as a summary's _sum
# and _count pair. We deliberately do NOT publish a precomputed average — an
# average is not aggregatable across instances or over time, which is the whole
# reason the format wants sum and count. The JSON keeps its avg_latency_ms
# because the admin UI displays exactly one instance.
#
# Not a histogram: a histogram would need bucket boundaries chosen up front and
# a per-bucket counter recorded at request time, i.e. a change to what
# _record_metric stores. That is a real upgrade (it buys you quantiles and
# proper SLO math) and a real cost (more series, and a choice of buckets that is
# wrong for somebody). It is a deliberate follow-up, not a silent one; today's
# data is a sum and a count and a summary is its exact, honest mapping.

_PROM_CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"

# Label-value escaping per the exposition format. Backslash MUST be replaced
# first, or the backslashes introduced by the quote/newline escapes would
# themselves be doubled on a later pass.
_PROM_LABEL_ESCAPES = (("\\", "\\\\"), ('"', '\\"'), ("\n", "\\n"))


def _prom_escape(value):
    """Escape a label value: backslash, double quote, newline."""
    text = str(value)
    for raw, escaped in _PROM_LABEL_ESCAPES:
        text = text.replace(raw, escaped)
    return text


def _prom_labels(labels):
    """Render ``{k="v",...}`` for a label mapping, or ``""`` when empty."""
    if not labels:
        return ""
    return "{" + ",".join(f'{k}="{_prom_escape(v)}"' for k, v in labels.items()) + "}"


def _prom_value(value):
    """Format a sample value.

    Integers stay exact. Floats get fixed six-decimal notation rather than
    repr(): exponent form ("1e-05") is legal in the spec but trips naive
    parsers and is harder to eyeball, and microsecond resolution is more than
    enough for a latency sum measured in seconds.
    """
    if isinstance(value, bool) or isinstance(value, int):
        return str(int(value))
    return f"{float(value):.6f}"


def _prom_family(lines, name, help_text, metric_type, samples):
    """Append one metric family to ``lines``: its HELP/TYPE header, then its
    samples.

    ``samples`` is an iterable of ``(name_suffix, labels, value)``. The suffix
    exists for summaries, whose samples are ``<name>_sum`` and ``<name>_count``
    while HELP and TYPE are declared once, on the base name. Emitting the
    header exactly once per family is not cosmetic — a second HELP or TYPE for
    a name already seen is a hard parse error at the scraper, which drops the
    whole scrape, not just the offending line.
    """
    lines.append(f"# HELP {name} {help_text}")
    lines.append(f"# TYPE {name} {metric_type}")
    for suffix, labels, value in samples:
        lines.append(f"{name}{suffix}{_prom_labels(labels)} {_prom_value(value)}")


def _prometheus_metrics(zim_count=0, version=None):
    """Render the current counters as Prometheus text exposition (a str ending
    in a newline — the format requires a trailing newline).

    Takes ``zim_count``/``version`` as arguments rather than reading server
    state so the renderer stays a pure function of its inputs and can be tested
    without a ZIM library on disk.
    """
    snap = _metrics_snapshot()
    lines = []

    # The conventional way to expose a version: a constant-1 gauge carrying the
    # version as a label, so a dashboard can join on it and an upgrade shows up
    # as a label change rather than an unhelpful numeric series.
    _prom_family(
        lines,
        "zimi_build_info",
        "Zimi build information; always 1, the version lives in the label.",
        "gauge",
        [("", {"version": version or _srv.ZIMI_VERSION}, 1)],
    )
    _prom_family(
        lines,
        "zimi_uptime_seconds",
        "Seconds since this Zimi process started.",
        "gauge",
        [("", None, int(round(time.time() - snap["start_time"])))],
    )
    _prom_family(
        lines,
        "zimi_zim_files",
        "ZIM files currently visible to this instance.",
        "gauge",
        [("", None, int(zim_count))],
    )

    # Sorted so the output is stable between scrapes. Prometheus does not care
    # about ordering, but a stable byte layout makes diffs and tests readable.
    endpoints = sorted(snap["requests"])
    _prom_family(
        lines,
        "zimi_http_requests_total",
        "Instrumented HTTP requests handled, by endpoint.",
        "counter",
        [("", {"endpoint": ep}, snap["requests"][ep]) for ep in endpoints],
    )
    _prom_family(
        lines,
        "zimi_http_request_duration_seconds",
        "Instrumented HTTP request latency, by endpoint.",
        "summary",
        [
            sample
            for ep in endpoints
            for sample in (
                ("_sum", {"endpoint": ep}, float(snap["latency_sum"].get(ep, 0.0))),
                ("_count", {"endpoint": ep}, snap["requests"][ep]),
            )
        ],
    )
    _prom_family(
        lines,
        "zimi_http_errors_total",
        "Instrumented requests that ended in a handler error.",
        "counter",
        [("", None, snap["errors"])],
    )
    _prom_family(
        lines,
        "zimi_http_rate_limited_total",
        "Requests rejected with 429 by the rate limiter.",
        "counter",
        [("", None, snap["rate_limited"])],
    )

    return "\n".join(lines) + "\n"


# ============================================================================
# Usage Stats
# ============================================================================

# Bound the search-query counter so it can't grow unbounded under attack
# or simply many distinct queries. Once we hit the cap we stop adding new
# keys; existing keys keep counting.
_SEARCH_QUERY_CAP = 5000
_TOP_SEARCHES_LIMIT = 10

_usage_stats = {
    "searches": 0,
    "article_reads": 0,
    "by_zim": {},  # {zim_name: {"reads": N, "searches": N}}
    "by_query": {},  # {normalized_query: count}
}
_usage_lock = threading.Lock()


def _normalize_query(q):
    """Lowercase + collapse whitespace so 'Paris' and 'paris  ' bucket together."""
    return " ".join((q or "").lower().split())


def _record_usage(event_type, zim_name=None, query=None):
    """Record a usage event. Thread-safe.

    For searches, also buckets the normalized query string (capped at
    _SEARCH_QUERY_CAP keys to bound memory). Per-ZIM stats are only kept
    for known ZIM names, so deleted ZIMs stop accumulating.
    """
    with _usage_lock:
        if event_type == "search":
            _usage_stats["searches"] += 1
            norm = _normalize_query(query)
            if norm:
                if norm in _usage_stats["by_query"]:
                    _usage_stats["by_query"][norm] += 1
                elif len(_usage_stats["by_query"]) < _SEARCH_QUERY_CAP:
                    _usage_stats["by_query"][norm] = 1
                # Otherwise: bucket cap reached, drop silently rather than
                # evict so the established top-N stays stable.
        elif event_type in ("read", "iframe"):
            _usage_stats["article_reads"] += 1
        if zim_name and zim_name in _srv.get_zim_files():
            if zim_name not in _usage_stats["by_zim"]:
                _usage_stats["by_zim"][zim_name] = {"reads": 0, "searches": 0}
            bucket = _usage_stats["by_zim"][zim_name]
            if event_type == "search":
                bucket["searches"] += 1
            else:
                bucket["reads"] += 1


def _get_usage_stats():
    """Return usage snapshot: top ZIMs, totals, top search queries."""
    with _usage_lock:
        by_zim = dict(_usage_stats["by_zim"])
        top = sorted(
            by_zim.items(),
            key=lambda x: x[1]["reads"] + x[1]["searches"],
            reverse=True,
        )[:10]
        top_queries = sorted(
            _usage_stats["by_query"].items(), key=lambda x: x[1], reverse=True
        )[:_TOP_SEARCHES_LIMIT]
        return {
            "searches": _usage_stats["searches"],
            "article_reads": _usage_stats["article_reads"],
            "top_zims": [{"name": n, **v} for n, v in top],
            "top_searches": [{"query": q, "count": c} for q, c in top_queries],
            "tracked_queries": len(_usage_stats["by_query"]),
        }


# The space figures cost a statvfs plus a getsize() over every .zim in the
# library — cheap on an SSD, seconds on a spun-down NAS or a Pi's SD card, and
# several UI panes poll /manage/stats. They are gigabyte-rounded, so a half
# minute of staleness is imperceptible and they are memoized. The partials
# list is NOT: it is a handful of stats, and it changes the moment a download
# starts, so a stale one would visibly lie.
_DISK_USAGE_TTL = 30
# (zim_dir, computed_at, payload) — one tuple, swapped atomically. The
# directory is part of the key because it can change under a running server
# (the desktop folder picker), and pointing at another drive must not keep
# reporting the old one's free space.
_disk_usage_cache = (None, 0.0, None)


def _reset_disk_usage_cache():
    """Drop the memoized answer. For the moments the library provably changed
    size (a deletion), where showing the old free-space figure looks broken."""
    global _disk_usage_cache
    _disk_usage_cache = (None, 0.0, None)


def _get_disk_space():
    """The memoized half of the disk report: free/used space and library size.

    A racing caller may recompute rather than wait — duplicated work is
    harmless here, a lock held across a slow filesystem walk is not."""
    global _disk_usage_cache
    zim_dir, computed_at, cached = _disk_usage_cache
    if (
        cached is not None
        and zim_dir == _srv.ZIM_DIR
        and (time.time() - computed_at) < _DISK_USAGE_TTL
    ):
        return cached
    space = _read_disk_space()
    _disk_usage_cache = (_srv.ZIM_DIR, time.time(), space)
    return space


def _read_disk_space():
    try:
        usage = shutil.disk_usage(_srv.ZIM_DIR)
        total = usage.total
        zim_size = sum(zimparts.size(p) for p in zimparts.in_folder(_srv.ZIM_DIR))
        return {
            "zim_dir": _srv.ZIM_DIR,
            "data_dir": _srv.ZIMI_DATA_DIR,
            "disk_total_gb": round(total / _srv._BYTES_PER_GB, 1),
            "disk_free_gb": round(usage.free / _srv._BYTES_PER_GB, 1),
            "disk_used_gb": round(usage.used / _srv._BYTES_PER_GB, 1),
            "disk_pct": round(usage.used / total * 100, 1) if total > 0 else 0,
            "zim_size_gb": round(zim_size / _srv._BYTES_PER_GB, 1),
        }
    except (OSError, AttributeError):
        return {}


def _get_disk_usage():
    """Get disk usage info for ZIM directory. Works on all platforms."""
    space = _get_disk_space()
    if not space:
        return {}
    # Only surface genuinely orphaned partials for cleanup — an active,
    # queued, or resumable-with-progress .zim.tmp is still wanted and must
    # never be offered for deletion.
    from zimi import library as _lib

    _protected, tmp_files = _lib.classify_partials()
    return dict(space, tmp_files=tmp_files)


# ============================================================================
# UI Templates
# ============================================================================

# MIME types that benefit from gzip (text-based, not already compressed)
COMPRESSIBLE_TYPES = {
    "text/",
    "application/javascript",
    "application/json",
    "application/xml",
    "image/svg+xml",
}
# Below this a body goes as it is: gzip's own header and trailer take back
# most of what it would save.
GZIP_MIN_BYTES = 256
# zlib's level 4: most of level 9's saving on text, at a fraction of its time.
GZIP_LEVEL = 4


# Static bodies gzipped once rather than on every request: app.js alone is
# ~25 ms of zlib per page load here, several times that on a NAS. Keyed by
# path and holding the very body it was made from, so a file that changes
# (a new body from the mtime-checked cache) is compressed afresh.
_gzip_memo_lock = threading.Lock()
_gzip_memo_kept = {}


def _gzip_memo(key, body):
    with _gzip_memo_lock:
        kept = _gzip_memo_kept.get(key)
    if kept is not None and kept[0] is body:
        return kept[1]
    gz = gzip.compress(body, compresslevel=GZIP_LEVEL)
    with _gzip_memo_lock:
        _gzip_memo_kept[key] = (body, gz)
    return gz


# APP_JS_REWRITTEN as the bytes that go out, encoded once (and again only if
# it is replaced), so its gzip above is kept too.
_app_js_encoded = [None, b""]


def _app_js_bytes():
    src = APP_JS_REWRITTEN
    if _app_js_encoded[0] is not src:
        _app_js_encoded[:] = [src, src.encode("utf-8")]
    return _app_js_encoded[1]


def _compressible(content_type):
    """Whether a body of this type is worth gzip: text, never a picture or
    a PDF, which are compressed already."""
    base = content_type.split(";", 1)[0].strip()
    return any(base.startswith(t) for t in COMPRESSIBLE_TYPES)


_TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
try:
    with open(os.path.join(_TEMPLATE_DIR, "index.html"), encoding="utf-8") as f:
        SEARCH_UI_HTML = f.read()
except FileNotFoundError:
    SEARCH_UI_HTML = "<html><body><h1>Zimi</h1><p>UI template not found. API endpoints are still available.</p></body></html>"

# The design tokens (static/tokens.css) are declared once and inlined where they are read: here in the shell's head, and
# in front of apps.css in each app page, so neither document asks for them. The footer's two files (static/zimifooter.*,
# one definition for Home, the Almanac and the Games) go in the same way.
_PKG_DIR = os.path.dirname(os.path.abspath(__file__))
_TOKENS_MARK = "<!--@tokens.css@-->"
# The kit's two stylesheets, in the order every page reads them: the tokens (properties), then the shared rules that use them.
_KIT_CSS = ("tokens.css", "kit.css")
_FOOTER_MARKS = (
    ("<!--@zimifooter.css@-->", "zimifooter.css", "<style>\n", "</style>"),
    ("<!--@zimifooter.js@-->", "zimifooter.js", "<script>\n", "</script>"),
)
try:
    _kit_css = []
    for _kit_name in _KIT_CSS:
        with open(os.path.join(_PKG_DIR, "static", _kit_name), encoding="utf-8") as f:
            _kit_css.append(f.read())
    SEARCH_UI_HTML = SEARCH_UI_HTML.replace(
        _TOKENS_MARK, "<style>\n" + "".join(_kit_css) + "</style>", 1
    )
except OSError as e:
    log.warning("the shell is served without its design tokens: %s", e)
for _mark, _name, _open, _close in _FOOTER_MARKS:
    try:
        with open(os.path.join(_PKG_DIR, "static", _name), encoding="utf-8") as f:
            SEARCH_UI_HTML = SEARCH_UI_HTML.replace(_mark, _open + f.read() + _close, 1)
    except OSError as e:
        SEARCH_UI_HTML = SEARCH_UI_HTML.replace(_mark, "", 1)
        log.warning("the shell is served without %s: %s", _name, e)

# Where app.js takes the language-code table (server._ISO639_3_TO_1, from
# assets/lang-codes.json): one table for both sides, put in as app.js is
# served, so the file itself carries none of its own.
_LANG_CODES_MARK = "/*@lang-codes.json@*/{}"


def _inline_lang_codes(js):
    if _LANG_CODES_MARK not in js:
        log.warning("app.js has no %s: its language table is empty", _LANG_CODES_MARK)
        return js
    return js.replace(
        _LANG_CODES_MARK,
        json.dumps(_srv._ISO639_3_TO_1, separators=(",", ":"), sort_keys=True),
    )


# Auto-version static assets: replace ?v=N with content-hash so deploys bust caches.
# This eliminates manual version bumping — any file change gets a new URL automatically.
_STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
_ASSET_BUNDLE_HASH = "dev"  # overridden below when the static dir is present
_i18n_hash = _alm_i18n_hash = "0"  # likewise
if os.path.isdir(_STATIC_DIR):

    def _static_hash(fname):
        """Short content hash for a static file."""
        p = os.path.join(_STATIC_DIR, fname)
        if os.path.exists(p):
            return hashlib.md5(open(p, "rb").read()).hexdigest()[:8]
        return "0"

    def _keep_scripts_version():
        """One token for the files the service worker imports to read ZIMs kept
        on a phone (the decoder, the reader, the storage): a change to any of
        them is a different worker."""
        return "".join(
            _static_hash(f) for f in ("fzstd.js", "zimreader.js", "keepstore.js")
        )

    # Replace versioned references: /static/foo.js?v=39 → /static/foo.js?v=a1b2c3d4
    def _replace_static_ver(m):
        fname = m.group(1)
        return f"/static/{fname}?v={_static_hash(fname)}"

    # Same rewrite for inline ?v=N refs inside app.js (e.g. almanac.js loader).
    # Cached in memory so we don't write to a possibly-read-only filesystem;
    # the static-asset handler serves APP_JS_REWRITTEN when set.
    _app_js_path = os.path.join(_STATIC_DIR, "app.js")
    APP_JS_REWRITTEN = None
    if os.path.exists(_app_js_path):
        with open(_app_js_path, "r", encoding="utf-8") as _f:
            _app_js_src = _f.read()
        _rewritten = _inline_lang_codes(
            re.sub(r"/static/([\w./-]+)\?v=\d+", _replace_static_ver, _app_js_src)
        )
        if _rewritten != _app_js_src:
            APP_JS_REWRITTEN = _rewritten

            # app.js must be versioned by what we actually SERVE (the
            # rewritten text), not the on-disk source. Otherwise a deploy
            # that only changes a lazy-loaded asset (e.g. almanac.js) keeps
            # app.js's URL identical while its embedded asset hash changed —
            # immutable-cached clients would never see the new asset.
            _app_js_served_hash = hashlib.md5(APP_JS_REWRITTEN.encode()).hexdigest()[:8]
            _orig_static_hash = _static_hash

            def _static_hash(fname):
                if fname == "app.js":
                    return _app_js_served_hash
                return _orig_static_hash(fname)

    # index.html references app.js — rewrite AFTER the served-hash override
    # above so app.js's URL reflects the rewritten content.
    SEARCH_UI_HTML = re.sub(
        r"/static/([\w./-]+)\?v=\d+", _replace_static_ver, SEARCH_UI_HTML
    )
    # Inject build config into inline script so app.js can read versioned values.
    # Template has: var __ZIMI_CONFIG = {discoverStamp:'disc6',i18nHash:'0'};
    _build_stamp = _static_hash("app.js")[:6]
    def _i18n_dir_hash(sub):
        """What the words in ``i18n/<sub>`` say, as a short token. Home's folder and the Almanac's are hashed apart, so a
        changed Almanac string does not make every window fetch Home's file again."""
        folder = os.path.join(_STATIC_DIR, "i18n", sub)
        if not os.path.isdir(folder):
            return "0"
        digest = hashlib.md5()
        for n in sorted(os.listdir(folder)):
            path = os.path.join(folder, n)
            if n.endswith(".json") and os.path.isfile(path):
                with open(path, "rb") as f:
                    digest.update(f.read())
        return digest.hexdigest()[:8]

    _i18n_hash = _i18n_dir_hash("")
    _alm_i18n_hash = _i18n_dir_hash("almanac")
    # The data files under /static that pages fetch at their own names (the 3D view's models, maps and tables, the stars, the world
    # map). /static is sent immutable for a year, so a file whose content changed under the same name is only fetched afresh when its
    # address changes: each carries its own content hash, which the page's _almAsset adds to the address as ?v=. A file that did not
    # change keeps its cached copy across deploys.
    _STATIC_DATA_DIRS = ("earth", "golden-record", "rosetta")
    _STATIC_DATA_FILES = ("world-map.svg", "tz-borders.json")
    _STATIC_DATA_EXT = ("bin", "json", "webp", "jpg", "jpeg", "png", "svg", "glb")

    def _static_data_hashes():
        out = {}
        names = list(_STATIC_DATA_FILES)
        for d in _STATIC_DATA_DIRS:
            root = os.path.join(_STATIC_DIR, d)
            for dirpath, _dirs, files in os.walk(root):
                for f in files:
                    if f.rsplit(".", 1)[-1] not in _STATIC_DATA_EXT:
                        continue
                    names.append(
                        os.path.relpath(os.path.join(dirpath, f), _STATIC_DIR).replace(
                            os.sep, "/"
                        )
                    )
        for rel in sorted(names):
            fp = os.path.join(_STATIC_DIR, rel)
            if os.path.isfile(fp):
                with open(fp, "rb") as fh:
                    out[rel] = hashlib.md5(fh.read()).hexdigest()[:8]
        return out

    STATIC_DATA_HASHES = _static_data_hashes()
    SEARCH_UI_HTML = SEARCH_UI_HTML.replace(
        "discoverStamp:'disc6'", f"discoverStamp:'d{_build_stamp}'"
    ).replace("i18nHash:'0'", f"i18nHash:'{_i18n_hash}',almI18nHash:'{_alm_i18n_hash}'")
    SEARCH_UI_HTML = SEARCH_UI_HTML.replace(
        "assets:{}", "assets:" + json.dumps(STATIC_DATA_HASHES, separators=(",", ":"))
    )
    SEARCH_UI_HTML = SEARCH_UI_HTML.replace(
        "bestAnswer:0", f"bestAnswer:{int(_bestanswer.enabled())}"
    )

    # Content token for the service worker's cache key (and /health). It
    # changes whenever ANY app asset changes, so every deploy — even within
    # a single version like 1.7.2 — produces different sw.js bytes. That is
    # what makes the browser install a fresh SW whose activate wipes the old
    # cache. The old scheme keyed the cache on the version string alone, so
    # same-version deploys never busted the SW cache and served stale JS.
    _ASSET_BUNDLE_HASH = hashlib.md5(
        (
            _static_hash("app.js")
            + _static_hash("app.css")
            + _static_hash("tokens.css")
            + _static_hash("kit.css")
            + _static_hash("zimifooter.css")
            + _static_hash("zimifooter.js")
            + _static_hash("readaloud.js")  # Read aloud, fetched on first use
            + _static_hash(
                "debuglog.js"
            )  # the debug log's recorder, fetched while the server's log is on
            + _static_hash("manage.js")  # the Library Manager, fetched on first use
            + _static_hash("almanac.js")
            + _static_hash("almanac.css")
            # Almanac was split into sibling modules; all of them must feed the
            # bundle hash or a change to one ships behind a stale SW cache.
            + _static_hash("almanac-orrery.js")
            + _static_hash("almanac-sky.js")
            + _static_hash("almanac-skygl.js")
            + _static_hash("almanac-onesky.js")
            + _static_hash("almanac-skyfacts.js")
            + _static_hash("almanac-skyscene.js")
            + _static_hash("capability.js")
            + _static_hash("zone-places.js")
            + _static_hash("almanac-vsop87.js")
            + _static_hash("almanac-ephem.js")
            + _static_hash("almanac-earth.js")
            + _static_hash("almanac-reference.js")
            + _static_hash("almanac-tables.js")
            + _static_hash("almanac-reference.css")
            + _static_hash("almanac-navdata.js")
            + _static_hash("almanac-tides.js")
            + _static_hash("almanac-tides.css")
            + _static_hash("highlights.js")
            + _static_hash("bookmath.js")
            + _static_hash("find.js")
            + _static_hash("tube.html")
            + _static_hash("exchange.html")
            + _static_hash("reddot.html")
            + _static_hash("wiki.html")
            + _static_hash("wiki-reader.js")
            + _static_hash("books.html")
            + _static_hash("dictionary.html")
            + _static_hash("mapflow.js")
            + _static_hash("almanac-maps.js")
            + _static_hash("almanac-look.js")
            + _static_hash("almanac-oneland.js")
            + _static_hash("almanac-skyland.js")
            + _static_hash("almanac-sun.js")
            + _static_hash("almanac-staticglobe.js")
            + _static_hash("almanac-skyfind.js")
            + _static_hash("almanac-terrain.js")
            + _static_hash("almanac-terrainshade.js")
            + _static_hash("almanac-standlook.js")
            + _static_hash("almanac-standhost.js")
            + _static_hash("almanac-standgl.js")
            + _static_hash("almanac-stand.js")
            + _static_hash("almanac-oneair.js")
            + _static_hash("almanac-sites.js")
            + _static_hash("almanac-sites-ground.js")
            + _static_hash("almanac-sites-drive.js")
            + _static_hash("almanac-sites-launch.js")
            + _static_hash("almanac-sites-trail.js")
            + _static_hash("almanac-missions.js")
            + _static_hash("almanac-missions-plan.js")
            + _static_hash("almanac-sent.js")
            + _static_hash("almanac-padview.js")
            + _static_hash("almanac-sats.js")
            + _static_hash("almanac-orrery3d.js")
            + _static_hash("almanac-fly.js")
            + _static_hash("almanac-debug3d.js")
            + _static_hash("almanac-gamesky.js")
            + _static_hash("fieldguide.html")
            + _static_hash("fieldguide-card.js")
            + _static_hash("fieldguide-offline.js")
            + _keep_scripts_version()
            + own_zims_version()
            + _static_hash("apps.css")
            + _static_hash("apps.js")
            # The PDF viewer and Zimi's reader inlined into it.
            + _static_hash("pdfjs/web/viewer.html")
            + _static_hash("pdfreader.css")
            + _static_hash("pdfreader.js")
            + _i18n_hash
            + _alm_i18n_hash
            + hashlib.md5(
                json.dumps(STATIC_DATA_HASHES, sort_keys=True).encode()
            ).hexdigest()[
                :8
            ]  # a data file's change is a new build
        ).encode()
    ).hexdigest()[:8]


# What the service worker keeps so the shell, the Almanac and the Field Guide
# run with no server. Read from the pages themselves, so the addresses carry
# the content hashes the pages ask for; only the files named here are kept.
_OFFLINE_SHELL_FILE = re.compile(
    r"/static/((?:app\.(?:js|css)|almanac[\w-]*\.(?:js|css)|capability\.js|zone-places\.js"
    r"|world-map\.svg|tz-borders\.json|fieldguide[\w-]*\.(?:html|json|js)|highlights\.js|find\.js|readaloud\.js|manage\.js"
    r"|keepstore\.js|keepworker\.js|zimreader\.js|fzstd\.js|rosetta/manifest\.json"
    r"|earth/(?:landmarks-v1\.json|landmarks-earth-v1\.json|landmarks-earth-names-[a-z]{2}-v1\.json|sites-v1\.json|site-thumbs-v1\.webp|sent-v1\.json|sent-thumbs-v1\.webp|go-discs-v2\.webp|go-maps-v1\.webp|traverses-v1\.json|moon-v1\.webp|moon-2k-v1\.webp|stars-v1\.bin|landcover-v1\.bin|nightlights-v1\.bin|stars-names-v1\.json|constellations-v1\.json|milkyway-v1\.webp"
    r"|satellite-[\d.]+\.min\.js|three-r\d+\.min\.js|earth-(?:day|night)-v1\.webp))"
    r"(?:\?v=[0-9a-z]+)?)"
)
# Of those, the Almanac's own and its 3D Earth's (~1 MB compressed): kept on a
# device only once it has a reason to want them offline, a ZIM kept there or
# the Almanac opened (sw.js ALMANAC_URLS), not on every visit after a deploy.
# The 4096 Moon map is left to the first time it is shown.
_ALMANAC_PACK_FILE = re.compile(
    r"^/static/(?:almanac[\w-]*\.(?:js|css)|capability\.js|world-map\.svg|tz-borders\.json|rosetta/|earth/)"
)

SATELLITES_PATH = "/almanac-satellites"


def _offline_urls():
    """Every /static/ address (with its ?v= hash) the shell and the pages it
    opens ask for, among the files kept for offline, sorted."""
    # The pages as they are served: the shell and app.js rewritten, the
    # Field Guide page and the Almanac's scripts as written. An address in a
    # comment is not asked for; one with a version is, so a bare address is
    # dropped when a versioned one of the same file exists.
    sources = [SEARCH_UI_HTML]
    for name in sorted(os.listdir(_STATIC_DIR)):
        if name == "app.js" and APP_JS_REWRITTEN is not None:
            sources.append(APP_JS_REWRITTEN)
        elif name in ("app.js", "fieldguide.html") or (
            name.startswith("almanac") and name.endswith(".js")
        ):
            try:
                with open(os.path.join(_STATIC_DIR, name), encoding="utf-8") as f:
                    sources.append(f.read())
            except OSError:
                pass
    found = {
        "/static/" + m.group(1)
        for src in sources
        for m in _OFFLINE_SHELL_FILE.finditer(src)
    }
    # The landing sites' models are asked for by a name built at run time (craft-site-<model>-v1.bin), so no page
    # spells them: every one is kept with the Almanac, for a visit with no network.
    earth = os.path.join(_STATIC_DIR, "earth")
    if os.path.isdir(earth):
        found |= {
            "/static/earth/" + n
            for n in os.listdir(earth)
            if n.startswith("craft-site-") and n.endswith(".bin")
        }
    # A data file is asked for as <path>?v=<its hash> (the page's _almAsset): kept at that address, so offline it is the exact one.
    found = {
        (
            u + "?v=" + STATIC_DATA_HASHES[u[len("/static/") :]]
            if "?" not in u and u[len("/static/") :] in STATIC_DATA_HASHES
            else u
        )
        for u in found
    }
    versioned = {u.split("?")[0] for u in found if "?" in u}
    found = {u for u in found if "?" in u or u not in versioned}
    if _srv.fieldguide_enabled():
        found.add("/static/" + FIELDGUIDE_OFFLINE)
    else:
        found = {u for u in found if not u.startswith("/static/fieldguide")}
    return sorted(found)


def _offline_shell_urls():
    """What the worker keeps when it installs (sw.js SHELL_URLS): the shell,
    and the Field Guide when it is on."""
    return [u for u in _offline_urls() if not _ALMANAC_PACK_FILE.match(u)]


def _almanac_pack_urls():
    """What the worker keeps when asked to (sw.js ALMANAC_URLS): the
    Almanac's files, the 3D Earth's, and the satellites' orbital elements
    (an answer, not a file: the server's freshest when it was kept)."""
    return (
        [u for u in _offline_urls() if _ALMANAC_PACK_FILE.match(u)]
        + _almanac_words_urls()
        + [SATELLITES_PATH]
    )


def _almanac_words_urls():
    """The Almanac's words in every language, at the address the page asks (app.js _i18nFetch, I18N_ALMANAC_DIR). Since
    they left Home's file the Almanac opened with no network found none and did not open; the worker cannot know
    which language the person reads in, so all of them (~340 KB compressed beside the Almanac's ~1 MB)."""
    folder = os.path.join(_STATIC_DIR, "i18n", "almanac")
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(".json"))
    except OSError:
        return []
    return ["/static/i18n/almanac/%s?v=%s" % (n, _alm_i18n_hash) for n in names]


def _asset_version():
    """Cache-busting token: version + a hash of the app bundle. Serves as the
    service-worker cache key and is exposed at /health so the SW can detect a
    changed deploy and drop its stale cache."""
    return f"zimi-v{_srv.ZIMI_VERSION}-{_ASSET_BUNDLE_HASH}"


# The build the page is, beside the build /events' ticks say this server
# serves: a window open across a deploy hears a different one and updates.
SEARCH_UI_HTML = SEARCH_UI_HTML.replace("build:''", "build:'%s'" % _asset_version())


# ============================================================================
# About this ZIM — the file's own metadata, and the provenance it carries
# ============================================================================
#
# What a ZIM says about itself lives in its metadata, and every reader of the
# library is entitled to see it: this is description, not administration, so it
# is gated exactly like /list (allowlist-filtered, anonymous-readable on an open
# instance) rather than like /manage/* (admin-only). Two shapes on one path:
#
#   /zim-info?zim=<name>  everything one ZIM knows about itself — the openZIM
#                         fields plus, when the file carries one, the parsed
#                         X-Zimi-History provenance records.
#   /zim-info?kinds=1     the compact per-ZIM provenance FACTS the library cards
#                         turn into type badges, for every ZIM Zimi made.
#
# Nothing here invents a field. A ZIM published by somebody else simply has no
# history and no kind, and both shapes say so by omission.

# Illustrations are PNG bytes; every other metadata value is text.
_ILLUSTRATION_METADATA_PREFIX = "Illustration"
_TAG_SEPARATOR = ";"
# The tag zimi.alive writes. A replay ZIM is a genuinely different artifact from
# an article ZIM, and this is the one place the file says which it is.
_ALIVE_TAG = "zimi:alive"
_ALIVE_SCRAPER_MARKER = "warc2zim"
# Metadata keys the panel gives a row (or the timeline) of their own. Everything
# else a publisher wrote travels in `other` and is listed verbatim, so a ZIM's
# own extra fields are shown rather than silently dropped — the panel's whole
# job is to say what the file says.
_PRESENTED_METADATA_KEYS = frozenset(
    {
        "Title",
        "Description",
        "LongDescription",
        "Language",
        "Date",
        "Creator",
        "Publisher",
        "Source",
        "License",
        "Relation",
        "Scraper",
        "Flavour",
        "Tags",
        "X-Zimi-History",
    }
)

# Provenance facts, memoized per process: reading them means opening the
# archive, and a large library must pay that at most once. Keyed by ZIM name,
# invalidated by the file identity the list cache already tracks.
_zim_kind_memo = {}
_zim_kind_lock = threading.Lock()


def _zim_list_entry(name):
    """The list entry for ``name``, or None. The metadata cache already holds
    size/date/counts, so the panel never re-stats a 100 GB file.

    Deliberately via ``list_zims()`` rather than the raw ``_zim_list_cache``:
    that is the call /list itself makes, and it is where the per-request
    allowlist is applied. Reading the cache directly would answer for a ZIM the
    requester may not see — the panel becoming exactly the leak the listing
    exists to prevent."""
    for z in _srv.list_zims():
        if z.get("name") == name:
            return z
    return None


def _random_pick_verdict(
    result, preview, *, is_gutenberg, is_wiktionary, is_wikiquote, require_thumb
):
    """Whether a random pick is the one to serve.

    ``"accept"`` means stop looking. ``"fallback"`` means it will do if nothing
    better turns up, which is what makes the dice always land on something.

    Its own function because the judging happens OUTSIDE the libzim lock while
    the reading happens inside it, and because each source wants a different
    thing: a Gutenberg cover page rather than chapter nine, a Wiktionary entry
    for a word of the wiki's own language that it defines and that is not a
    bare inflection, a Wikiquote page that actually carries a quote, and for
    the Discover strip, anything with a picture."""
    # A Gutenberg pick that is not the cover is only ever a fallback. One that
    # IS the cover still has to satisfy whatever else was asked for, so it
    # falls through rather than being accepted here.
    if is_gutenberg and "_cover" not in (result.get("path") or ""):
        return "fallback"
    if is_wiktionary and preview:
        dull = (
            preview.get("other_language")
            or preview.get("boring")
            or preview.get("crude")
            or not preview.get("blurb")
        )
        return "fallback" if dull else "accept"
    if is_wikiquote and preview:
        blurb = preview.get("blurb") or ""
        return "accept" if (blurb and blurb[0] in ("\u201c", '"')) else "fallback"
    if not require_thumb or (preview and preview["thumbnail"]):
        return "accept"
    return "fallback"


# Bookkeeping the server keeps on a library entry and no client has any use
# for. It rides on the same dict as the facts, because that dict IS the cache —
# but /list is the payload the home screen waits on, and on a 74-ZIM library
# these two were 19% of it (9 KB of 47 KB): a copy of the provenance record
# that /zim-info?kinds=1 already serves on purpose, and an mtime that
# first_seen and updated_at already answer for.
_PRIVATE_ZIM_FIELDS = ("zimi_kind", "mtime", "own_h")
_ZIM_UPDATES_ASK_MAX = 50  # an app is a few dozen ZIMs at most


def _public_zim_entry(entry):
    """One library entry as a client should see it."""
    if not any(k in entry for k in _PRIVATE_ZIM_FIELDS):
        return entry
    return {k: v for k, v in entry.items() if k not in _PRIVATE_ZIM_FIELDS}


def _library_folders():
    """The other programs' folders for /list?layout=1, no paths."""
    from zimi import libfolders

    return libfolders.summary()


# kiwix-serve addresses that are in links people already have. Project NOMAD's
# Information Library is kiwix-serve, and what it shows in the address bar
# (/content/<book>/<page>, /viewer#<book>/<page>, a search) is what gets
# bookmarked and pasted; its translation add-on forwards the same paths. Each
# lands on the Zimi address that does the same job. Nothing else of Kiwix's is
# imitated: nothing in NOMAD calls its OPDS catalog or /raw.
_KIWIX_CONTENT = "/content/"

# The page at /viewer. The book and page ride in the URL's fragment, which a
# server never sees, so this hands them to the /w/ address in the browser.
# `#<book>/<page>` opens the page, `#<book>` the book, and Kiwix's
# `#search?content=<book>&pattern=<words>` the search. The page goes through
# /content/, which says the book's name the way Zimi does.
_VIEWER_PAGE = """<!doctype html><meta charset="utf-8"><title>Zimi</title>
<script>
(function () {
  var h = location.hash.replace(/^#/, ''), to = '/';
  var m = /^search\\?(.*)$/.exec(h);
  if (m) {
    var q = new URLSearchParams(m[1]), words = q.get('pattern') || '', book = q.get('content') || q.get('books.name') || '';
    to = words ? '/search?pattern=' + encodeURIComponent(words) + (book ? '&content=' + encodeURIComponent(book) : '') : (book ? '/content/' + encodeURIComponent(book) : '/');
  } else if (h) {
    to = '/content/' + h;
  }
  location.replace(to);
})();
</script>
<noscript><a href="/">Zimi</a></noscript>
"""


def _opens_as_page(headers):
    """A browser opening an address as a page, not a script or a frame
    fetching it. ``Sec-Fetch-Dest`` says so, but browsers send it only to https
    and localhost: a LAN address over plain http (a NOMAD box) carries just
    Accept, which for a page starts with text/html and for curl or a script is
    ``*/*`` or JSON."""
    dest = (headers.get("Sec-Fetch-Dest") or "").lower()
    if dest:
        return dest == "document"
    return "text/html" in (headers.get("Accept") or "").lower()


def _kiwix_book(book):
    """Zimi's name for a book as Kiwix names it. Kiwix's is the file's name
    with its date (``wikipedia_en_100_2026-08``); Zimi's is the same without
    the date, and a name that is already Zimi's stays."""
    names = _srv.get_zim_files()
    book = unquote(book)
    if book in names:
        return book
    for name, path in names.items():
        if zimparts.book_filename(path)[: -len(".zim")] == book:
            return name
    base = _srv._zim_base_name(book + ".zim")
    return base if base in names else book


def _kiwix_alias(parsed, params, document, resolve=lambda book: book):
    """What to do with a kiwix-serve address: ``("redirect", location)``,
    ``("path", new_path)`` to serve as the /w/ address it stands for, or None
    when it is not one. ``document`` is a browser opening it as a page, which
    belongs in the shell at /w/; anything else (an iframe, a script, curl) is
    given the page itself."""
    path = parsed.path
    if path.startswith(_KIWIX_CONTENT):
        rest = path[len(_KIWIX_CONTENT) :]
        book, _, entry = rest.partition("/")
        if not book:
            return None
        book = quote(resolve(book), safe="")
        if not entry:  # the book's own address: its main page, as Kiwix does
            return "redirect", "/w/" + book
        if document:
            return "redirect", "/w/%s/%s" % (book, entry) + (
                "?" + parsed.query if parsed.query else ""
            )
        return "path", "/w/%s/%s" % (book, entry)
    if document and path == "/search" and "q" not in params and "pattern" in params:
        book = resolve((params.get("content") or params.get("books.name") or [""])[0])
        words = quote(params["pattern"][0], safe="")
        return (
            "redirect",
            ("/w/" + quote(book, safe="") if book else "/") + "?q=" + words,
        )
    return None


def _mark_external(entries):
    """What the page needs to know about ZIMs in a folder another program owns.
    ``external`` is that folder's label (the page hides Delete and Update: the
    file is not Zimi's to change); ``unreadable`` says why such a ZIM will not
    open; ``also_in`` marks one of Zimi's own that a copy there lost its name
    to. Strings and dicts, no disk (why_unreadable asks once per file)."""
    from zimi import libfolders

    folder_labels = libfolders.labels()
    if not folder_labels:
        return entries
    from zimi import nomadapi

    through_nomad = nomadapi.managed()
    paths = _srv.get_zim_files()
    twins = libfolders.also_in()
    out = []
    for z in entries:
        path = paths.get(z.get("name"), "")
        label = libfolders.owner(path, folder_labels)
        extra = {}
        if label:
            # Through NOMAD the page treats the ZIM as its own (Delete and
            # Update work, NOMAD does them); elsewhere it is read-only.
            key = (
                "via"
                if through_nomad and label == libfolders.NOMAD_LABEL
                else "external"
            )
            extra[key] = label
            if z.get("entries") == "?":
                extra["unreadable"] = libfolders.why_unreadable(path)
        elif os.path.normpath(path) in twins:
            extra["also_in"] = twins[os.path.normpath(path)]
        out.append({**z, **extra} if extra else z)
    return out


def _zim_file_sig(entry):
    """The file identity a memoized provenance record is valid for."""
    return (entry or {}).get("file", ""), (entry or {}).get("size_bytes", 0)


def _read_zim_metadata(archive):
    """Every TEXT metadata entry of an open archive, decoded and stripped.

    Illustrations are skipped (they are PNG bytes, and the reader already serves
    them at /w/<zim>/-/icon). An entry that will not decode is dropped rather
    than failing the read — one bad field must not cost the panel every other."""
    from zimi import zimwriter as _zw

    binary = (_zw.SHOT_METADATA_KEY, _zw.SHOT_ZIM_METADATA_KEY)
    out = {}
    for key in archive.metadata_keys:
        if key.startswith(_ILLUSTRATION_METADATA_PREFIX):
            continue
        if key in binary:
            # JPEG bytes, like the illustration. Decoding one would produce a
            # page of mojibake in the panel; what a caller needs to know is
            # only that it is there, and the reader serves it at -/shot-*.
            out[key] = "1"
            continue
        try:
            out[key] = (
                bytes(archive.get_metadata(key)).decode("utf-8", "replace").strip()
            )
        except Exception as e:
            log.debug("metadata key %r unreadable: %s", key, e)
    return out


def _split_tags(value):
    """A Tags value as a list. The spec's separator is ";"."""
    return [t.strip() for t in str(value or "").split(_TAG_SEPARATOR) if t.strip()]


def _creation_record(history):
    """The record that says what a ZIM IS — its creation. Later records are
    edits to it, and a truncated history may have lost the original, in which
    case the earliest surviving record that names a real mode stands in for it.

    The truncation marker is skipped in that fallback: its ``mode`` is the
    bookkeeping value ``history``, not a capture mode, and letting it win would
    badge an over-edited ZIM with the name of its own overflow record."""
    from zimi import zimwriter as _zw

    for record in history:
        if record.get("op") == "created" and record.get("mode"):
            return record
    for record in history:
        if record.get("mode") and record.get("op") != _zw.TRUNCATED_OP:
            return record
    return None


# The tool a rendered capture names in its creation record. One key, because
# one browser drives the engine; a capture that ran anything else is not this.
_RENDERED_TOOL = "chromium"


def _rendered_engine(created):
    """ "rendered" when the creation record names the browser that made it, "" when
    it names none. Evidence, not inference — the alternative is telling a
    builtin capture apart from a browser one by the shape of its metadata,
    which the two have in common."""
    tools = (created or {}).get("tools") or {}
    return "rendered" if tools.get(_RENDERED_TOOL) else ""


def _zimi_kind(meta):
    """The provenance FACTS a Zimi-made ZIM carries, or None for one Zimi did
    not make. Facts only — the label and the sentence are the client's job, in
    the reader's language.

    ``engine`` is "alive" for a replay capture, "rendered" for a headless-
    browser one, and "" for the builtin fetcher. Rendered is read from the
    creation record's named tools rather than guessed: a browser capture stamps
    the Chromium version it actually ran, and a ZIM that names no browser was
    not made by one. ZIMs written before that stamp existed name no tools and
    so read as "" — the old answer, which was always the honest one for a file
    that carries no evidence either way.

    The two warc2zim-written kinds are told apart by the tag, not the Scraper:
    `zimi import` and the alive engine both run the same converter, and only the
    alive engine writes ``zimi:alive``. Neither leaves an X-Zimi-History, so the
    Scraper suffix Zimi appends is the whole signal that Zimi was involved —
    matched with its trailing space so the unrelated "zimit" scraper cannot."""
    from zimi import ownzims as _ownzims
    from zimi import zimwriter as _zw

    history = _zw.parse_history(meta.get(_zw.HISTORY_METADATA_KEY, ""))
    tags = _split_tags(meta.get("Tags"))
    scraper = meta.get("Scraper") or ""
    alive = _ALIVE_TAG in tags
    converted = _ALIVE_SCRAPER_MARKER in scraper.lower()
    made_by_zimi = bool(history) or alive or "Zimi " in scraper
    # Zimi's own ZIMs (ZimiGames, the Almanac) ship with Zimi; nobody here made them.
    if not made_by_zimi or _ownzims.OWN_TAG in tags:
        return None
    created = _creation_record(history)
    kind = {
        # A converted archive that is not a live capture is an import, and its
        # mode is the only one no history record ever states.
        "mode": (created or {}).get("mode", "")
        or ("import" if converted and not alive else ""),
        "engine": "alive" if alive else _rendered_engine(created),
        # How many times this ZIM was touched AFTER it was made. Zero for a
        # freshly created file; the tooltip says so only when it isn't.
        "edits": max(0, len(history) - 1),
    }
    if created:
        if created.get("ts"):
            kind["ts"] = created["ts"]
        if created.get("counts"):
            kind["counts"] = created["counts"]
        if created.get("blocked"):
            kind["blocked"] = created["blocked"]
    return kind


def _zim_metadata_for(name):
    """``(metadata, readable)`` for one installed, permitted ZIM.

    ``readable`` is False when the archive will not open — a broken or empty
    ZIM still deserves the panel its cached facts can fill, so this reports the
    failure instead of raising it. Takes the libzim lock for the duration of the
    read and no longer: a library-wide walk must never hold it across files."""
    with _srv._zim_lock:
        archive = _srv.get_archive(name)
        if archive is None:
            return {}, False
        try:
            return _read_zim_metadata(archive), True
        except Exception as e:
            log.debug("metadata unreadable for %s: %s", loggable(name), loggable(e))
            return {}, False


# Provenance answers found this pass that the disk cache has not got yet.
# Written once, by the walk that fills it, rather than once per ZIM: a cold
# library would otherwise rewrite the cache file seventy-three times.
_zim_kind_pending = {}


def _zim_kind_for(entry):
    """Memoized provenance facts for one list entry. Reads the archive at most
    once per file identity per process, and — once the disk cache has it — at
    most once per file identity ever."""
    name = entry.get("name")
    sig = _zim_file_sig(entry)
    with _zim_kind_lock:
        memo = _zim_kind_memo.get(name)
    if memo and memo[0] == sig:
        return memo[1]
    # The cache outlives the process; the memo does not. `kind` is legitimately
    # None for a ZIM somebody else published, which is most of them, so the
    # record wraps it — an absent record means "never looked", not "not ours".
    stored = entry.get("zimi_kind")
    if isinstance(stored, dict) and stored.get("sig") == list(sig):
        kind = stored.get("kind")
        with _zim_kind_lock:
            _zim_kind_memo[name] = (sig, kind)
        return kind
    meta, readable = _zim_metadata_for(name)
    kind = _zimi_kind(meta) if readable else None
    with _zim_kind_lock:
        _zim_kind_memo[name] = (sig, kind)
        _zim_kind_pending[name] = {
            "file": entry.get("file", ""),
            "sig": list(sig),
            "kind": kind,
        }
    return kind


def flush_zim_kinds():
    """Write what this pass learned into the cache that survives a restart.

    Called by the walks, after they have walked. Never raises: provenance is a
    badge and a breakdown, and neither is worth failing a page over."""
    with _zim_kind_lock:
        if not _zim_kind_pending:
            return
        records = dict(_zim_kind_pending)
        _zim_kind_pending.clear()
    try:
        _srv.kind_store(records)
    except Exception as e:
        log.debug("could not remember provenance for %d ZIMs: %s", len(records), e)


def _zim_kinds():
    """``{name: facts}`` for every permitted ZIM that Zimi made. ZIMs published
    by somebody else are absent rather than present-and-empty — a card with no
    entry here gets no badge, which is the whole point."""
    t0 = time.time()
    entries = _srv.list_zims()
    kinds = {}
    for entry in entries:
        kind = _zim_kind_for(entry)
        if kind:
            kinds[entry["name"]] = kind
    flush_zim_kinds()
    elapsed = time.time() - t0
    # Only the cold pass costs anything (every later one is memoized), and on a
    # large library that pass is worth a line in the log.
    if elapsed > 1:
        log.info("provenance scan: %d ZIMs in %.1fs", len(entries), elapsed)
    return kinds


def _faces_summary(meta):
    """The site's two faces, when the capture kept both, or None.

    A site with a media-query dark mode serves a different page to a reader who
    prefers dark. The capture keeps both and this says which entry is which, so
    the reader can open the one that matches the theme in front of the person.
    """
    import json as _json

    from zimi import creator as _creator

    raw = meta.get(_creator.FACES_METADATA_KEY) or ""
    if not raw:
        return None
    try:
        faces = _json.loads(raw)
    except Exception:
        return None
    if not isinstance(faces, dict):
        return None
    other = faces.get("other")
    if not isinstance(other, dict) or not other.get("path") or not other.get("scheme"):
        return None
    return {"main": faces.get("main", ""), "other": other}


def _capture_summary(meta):
    """What a capture recorded about itself, or None.

    The record is the only place the truth about a warc2zim-written ZIM lives:
    the converter reports two "articles" for a whole site, one of which can be
    a third-party widget it happened to store as HTML."""
    import json as _json

    from zimi import zimpatch as _zimpatch

    raw = meta.get(_zimpatch.CAPTURE_METADATA_KEY) or ""
    if not raw:
        return None
    try:
        record = _json.loads(raw)
    except Exception:
        return None
    if not isinstance(record, dict):
        return None
    return {
        "engine": record.get("engine", ""),
        "captured": record.get("captured", ""),
        "assets": record.get("assets", 0),
        "pages": len(record.get("pages") or []),
        "stopped": str(record.get("stopped") or ""),
    }


def _zim_info(name):
    """Everything one ZIM knows about itself, or None when it is not installed
    (or not permitted, which reads the same way to a restricted user).

    Every field comes from the file: the openZIM metadata as written, the size
    and counts the library cache already holds, and the parsed X-Zimi-History
    records when the file carries them."""
    from zimi import zimwriter as _zw

    entry = _zim_list_entry(name)
    meta, readable = _zim_metadata_for(name)
    if entry is None and not readable:
        return None
    entry = entry or {"name": name}
    history = _zw.parse_history(meta.get(_zw.HISTORY_METADATA_KEY, ""))
    # openZIM's Source is a URL and is written only when the source IS one;
    # X-Zimi-Source is the uniform field (folder name, playlist, archive) that
    # Zimi writes whenever it knows the answer. Prefer the standard field.
    source = meta.get("Source") or meta.get(_zw.SOURCE_METADATA_KEY) or ""
    # The picture of the live page, when the capture stored one. Handed over as
    # the entry path, not as bytes: the panel loads it through /w/ like any
    # other entry, so a 200 KB screenshot never rides inside a JSON payload the
    # library view fetches for every card.
    info = {
        "name": name,
        "shot": f"/w/{name}/-/shot-live" if meta.get(_zw.SHOT_METADATA_KEY) else "",
        "shot_zim": (
            f"/w/{name}/-/shot-zim" if meta.get(_zw.SHOT_ZIM_METADATA_KEY) else ""
        ),
        "file": entry.get("file", ""),
        # The card's title/description come from the same cache, so the panel
        # agrees with the card it opened from even for an unreadable archive.
        "title": meta.get("Title") or entry.get("title") or name,
        "description": meta.get("Description") or entry.get("description", ""),
        "long_description": meta.get("LongDescription", ""),
        # The normalized code the rest of the UI speaks (the cache resolves
        # ISO 639-3 and the filename fallback); the raw field rides along.
        "language": entry.get("language", ""),
        "language_raw": meta.get("Language", ""),
        # Whether /w/<name>/-/icon will actually serve something, so the panel
        # falls back to the same initial-letter tile the cards use instead of
        # painting an empty frame.
        "has_icon": bool(entry.get("has_icon")),
        # What the ZIM is MADE of — the composition bar's data. A FACT ABOUT THE
        # FILE, cached beside its size and entry count and computed in the same
        # place, which is why this line is a dict lookup and not a measurement.
        #
        # It was a second endpoint that read the archive on demand, and that was
        # the wrong shape: it put a disk read behind a panel whose whole job is
        # to open instantly, and it did it without the libzim lock. Absent here
        # simply means "not measured yet" and the panel draws no bar, which is
        # the honest thing for a fact nobody has established.
        "shape": entry.get("shape"),
        "date": meta.get("Date") or entry.get("date", ""),
        "size_bytes": entry.get("size_bytes", 0),
        "size_gb": entry.get("size_gb", 0),
        "entries": entry.get("entries", "?"),
        "creator": meta.get("Creator", ""),
        "publisher": meta.get("Publisher", ""),
        "source": source,
        "scraper": meta.get("Scraper", ""),
        "flavour": meta.get("Flavour", ""),
        "license": meta.get("License", ""),
        # Another book this one goes with (openZIM's Relation), as written.
        "relation": meta.get("Relation", ""),
        "tags": _split_tags(meta.get("Tags")),
        "history": history,
        "kind": _zimi_kind(meta),
        "capture": _capture_summary(meta),
        "faces": _faces_summary(meta),
        "readable": readable,
    }
    if entry.get("article_count") is not None:
        info["article_count"] = entry["article_count"]
    if entry.get("first_seen"):
        info["first_seen"] = entry["first_seen"]
    if entry.get("updated_at"):
        info["updated_at"] = entry["updated_at"]
    # Anything else the publisher wrote, so the panel can show a ZIM's own
    # extra fields instead of silently dropping them.
    other = {
        k: v
        for k, v in sorted(meta.items())
        if k not in _PRESENTED_METADATA_KEYS and v
        # X-Zimi-Source is the uniform twin of Source; listing it again when it
        # says the same thing is noise, and listing it when it does NOT is the
        # only way to see that the two disagree.
        and not (k == _zw.SOURCE_METADATA_KEY and v == source)
    }
    if other:
        info["other"] = other
    return info


# ============================================================================
# Mirrored-URL ZIMs, and the page for one that stops short
# ============================================================================
#
# Most ZIMs hold ARTICLES: the entry path is a title, and a path that is not
# there is a broken link inside the file. A ZIM written by warc2zim holds a
# WEBSITE: every entry path is the URL it was fetched from, minus the scheme.
# In one of those, a missing entry means something completely different and
# much less alarming — a page of a real site that this capture did not reach —
# and it is answerable, because the path IS the address.
#
# Two ways to know a ZIM is one of those, because there are two ways to get
# one. Zimi's own alive engine writes _ALIVE_TAG (see zimi.alive._tags);
# anything else warc2zim produced — Kiwix's zimit ZIMs, a hand-run conversion —
# is known by the replay shell it embeds, which is a file at a fixed path.
_REPLAY_SHELL_ENTRY = "_zim_static/wombat.js"
# {zim name: (cache generation, answer)}. The probe is two libzim reads and the
# answer only changes when the library is rescanned, which is exactly what the
# generation counter marks.
_mirrors_urls_cache = {}
_mirrors_urls_lock = threading.Lock()

# The localStorage keys the interstitial reads, owned by app.js (SK.UI_LANG and
# SK.APP_THEME). Named here rather than repeated in the template so the day one
# of them moves there is one place to follow it to.
_UI_LANG_KEY = "zimi_ui_lang"
_APP_THEME_KEY = "zimi_app_theme"

# English, and the fallback for every language: the page is rendered with these
# server-side and re-translated in the browser, so a reader with no JavaScript
# still gets a sentence rather than a key name. The keys are the SAME ones in
# static/i18n/*.json — one string per idea, one place to change it.
_UNCAPTURED_STRINGS = {
    "uncaptured_title": "This page wasn't captured",
    "uncaptured_body": (
        "This archive holds part of a website, and this page is not one of the "
        "parts that was recorded. Nothing is broken — it was simply never "
        "collected."
    ),
    "uncaptured_url_label": "The page you asked for",
    "uncaptured_open": "Open on the live web",
    "uncaptured_back": "Go back",
}

# The page for a ZIM that is not installed (deleted, renamed, or never here).
# A person lands on this from an old bookmark, a history entry, or a link
# minted while the source still existed; raw JSON here reads as a server
# fault on a phone screen. Same self-contained shell as the uncaptured page.
_GONE_STRINGS = {
    "zim_gone_title": "This source isn't in the library",
    "zim_gone_body": (
        "The source this page belonged to has been removed or renamed. "
        "Old bookmarks and history entries keep pointing here — the rest "
        "of the library is fine."
    ),
    "zim_gone_home": "Back to the library",
    "zim_gone_source": "Source",
}

# The page for a link, in an ordinary ZIM, to an article the ZIM does not hold
# (a selection of a larger wiki linking outside itself). It used to be JSON.
_MISSING_ENTRY_STRINGS = {
    "entry_missing_title": "This article isn't in this ZIM",
    "entry_missing_body": (
        "The link leads to a page this ZIM does not contain. Many ZIMs are a "
        "selection from a larger site, and their links can point outside it."
    ),
    "entry_missing_search": "Search the library for it",
}

# Deliberately self-contained: no app.css, no app.js. This renders inside the
# reader's iframe, where the SPA's stylesheet would style a document it was
# never written for, and it has to be readable when the page it replaces was
# opened directly. The colours are app.css's, restated rather than imported —
# both themes, because the reader has both and this page picks up whichever one
# the reader is in.
#
# The external link is `rel="noreferrer"` and `target="_blank"`: leaving the
# archive is a decision the reader makes explicitly, in a new tab, and the site
# it lands on learns nothing about where it came from.
_UNCAPTURED_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="zimi-page" content="zimi">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} — {zim}</title>
<style>
  :root {{ color-scheme: dark;
    --bg:#0a0a0b; --surface:#141416; --border:#27272b;
    --text:#e8e8ed; --text2:#8a8a94; --amber:#f59e0b; --on-amber:#000; }}
  html.night-red {{ --bg:#000; --surface:#0d0000; --border:#5c0e06;
    --text:#ff2a14; --text2:#f01a0a; --amber:#ff2010; --on-amber:#000; }}
  html[data-theme="light"] {{ color-scheme: light;
    --bg:#f2efe8; --surface:#fbfaf6; --border:#e4dfd4;
    --text:#26241f; --text2:#6a675e; --amber:#9d4a08; --on-amber:#fff; }}
  body {{ margin:0; min-height:100vh; display:flex; align-items:center;
    justify-content:center; padding:32px 20px; box-sizing:border-box;
    background:var(--bg); color:var(--text);
    font:16px/1.6 -apple-system,BlinkMacSystemFont,'Segoe UI',system-ui,sans-serif; }}
  main {{ max-width:36rem; width:100%; }}
  h1 {{ font-size:1.4rem; font-weight:600; margin:0 0 12px; }}
  p {{ margin:0 0 20px; color:var(--text2); }}
  .url {{ display:block; padding:12px 14px; margin:0 0 20px;
    background:var(--surface); border:1px solid var(--border); border-radius:10px;
    font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;
    color:var(--text); word-break:break-all; }}
  .label {{ display:block; font-size:11px; letter-spacing:.08em;
    text-transform:uppercase; color:var(--text2); margin:0 0 6px; }}
  .actions {{ display:flex; flex-wrap:wrap; gap:10px; }}
  a.btn, button.btn {{ display:inline-block; padding:9px 16px; border-radius:999px;
    font:inherit; font-size:.95rem; cursor:pointer; text-decoration:none;
    border:1px solid var(--border); background:transparent; color:var(--text); }}
  a.primary {{ background:var(--amber); border-color:var(--amber); color:var(--on-amber); }}
  a.btn:focus-visible, button.btn:focus-visible {{ outline:2px solid var(--amber);
    outline-offset:2px; }}
</style></head>
<body data-zimi-uncaptured="1"><main>
  <h1 data-i18n="{title_key}">{title}</h1>
  <p data-i18n="{body_key}">{body}</p>
  <span class="label" data-i18n="{url_label_key}">{url_label}</span>
  <!-- dir=ltr because a URL is left-to-right text even on a right-to-left
       page: without it the trailing slash of https://host/path/ jumps to the
       front and the address reads as something the site never served. -->
  <code class="url" dir="ltr">{url_text}</code>
  <div class="actions">
    <!-- data-zimi-live marks this as a DELIBERATE exit for the parent app's
         link interceptor: without it the stay-in-archive fallback catches
         the click (this domain maps to the ZIM that just missed) and
         navigates straight back to this page. -->
    <a class="btn primary" id="live-link" href="{url_attr}" target="_blank"
       rel="noreferrer noopener" data-zimi-live="1"
       data-i18n="{open_key}">{open_label}</a>
    <button class="btn" onclick="history.back()"
       data-i18n="uncaptured_back">{back_label}</button>
  </div>
</main>
<script>
(function () {{
  // Cross-ZIM rescue: this archive missed, but ANOTHER installed source may
  // hold the page (a fuller capture of the same site, a Wikipedia article
  // behind a wiki URL). Ask the resolver; when it answers, offer the
  // in-library copy as the first choice and let the live web stay the exit.
  try {{
    var missed = document.getElementById('live-link').getAttribute('href');
    if (!/^https?:/.test(missed)) return;  // only a web address can be elsewhere
    fetch('/resolve?url=' + encodeURIComponent(missed))
      .then(function (r) {{ return r.ok ? r.json() : null; }})
      .then(function (data) {{
        if (!data || !data.found) return;
        var live = document.getElementById('live-link');
        var a = document.createElement('a');
        a.className = 'btn primary';
        a.href = '/w/' + encodeURIComponent(data.zim) + '/' +
          data.path.split('/').map(encodeURIComponent).join('/');
        a.setAttribute('data-i18n', 'uncaptured_in_library');
        a.textContent = 'Read it in this library';
        live.classList.remove('primary');
        live.parentNode.insertBefore(a, live);
        try {{
          fetch('/static/i18n/' + (localStorage.getItem('{lang_key}') || 'en') + '.json')
            .then(function (r) {{ return r.ok ? r.json() : null; }})
            .then(function (s) {{
              if (s && s.uncaptured_in_library) a.textContent = s.uncaptured_in_library;
            }});
        }} catch (e) {{}}
      }})
      .catch(function () {{}});
  }} catch (e) {{}}
}})();
(function () {{
  // Theme and language both live in the reader's own localStorage, which this
  // page shares because it is served from the same origin. Everything here is
  // best-effort: a browser that refuses storage gets the dark English page it
  // was already sent.
  try {{
    var theme = localStorage.getItem('{theme_key}');
    if (theme === 'red') {{
      document.documentElement.setAttribute('data-theme', 'dark');
      document.documentElement.classList.add('night-red');
    }} else if (theme === 'light' || theme === 'dark') {{
      document.documentElement.setAttribute('data-theme', theme);
    }} else if (window.matchMedia &&
               window.matchMedia('(prefers-color-scheme: light)').matches) {{
      document.documentElement.setAttribute('data-theme', 'light');
    }}
  }} catch (e) {{}}
  var lang;
  try {{ lang = localStorage.getItem('{lang_key}'); }} catch (e) {{}}
  if (!lang || lang === 'en' || !/^[a-z]{{2}}$/.test(lang)) return;
  fetch('/static/i18n/' + lang + '.json')
    .then(function (r) {{ return r.ok ? r.json() : null; }})
    .then(function (strings) {{
      if (!strings) return;
      document.documentElement.lang = lang;
      // The same four languages app.js turns the interface around for.
      if (['ar', 'he', 'fa', 'ur'].indexOf(lang) >= 0) {{
        document.documentElement.setAttribute('dir', 'rtl');
      }}
      document.querySelectorAll('[data-i18n]').forEach(function (el) {{
        var s = strings[el.dataset.i18n];
        if (s) el.textContent = s;
      }});
    }})
    .catch(function () {{}});
}})();
</script>
</body></html>
"""


def _mirrors_web_urls(zim_name, archive):
    """Whether this ZIM's entry paths are web URLs — a warc2zim capture.

    Answered from the ZIM itself rather than from its filename or its
    registration, because the property belongs to the file: a zimit ZIM
    downloaded from Kiwix has it and was never near this machine's capture
    engine. Cached per library generation; any failure to read is a No, which
    leaves the caller on the path it took before this existed."""
    generation = _srv._cache_generation
    with _mirrors_urls_lock:
        cached = _mirrors_urls_cache.get(zim_name)
    if cached is not None and cached[0] == generation:
        return cached[1]
    answer = False
    try:
        tags = bytes(archive.get_metadata("Tags")).decode("utf-8", "replace")
        answer = _ALIVE_TAG in _split_tags(tags)
    except Exception:
        pass  # a ZIM without Tags is most ZIMs
    if not answer:
        try:
            answer = bool(archive.has_entry_by_path(_REPLAY_SHELL_ENTRY))
        except Exception as e:
            log.debug(
                "could not probe %s for a replay shell: %s",
                loggable(zim_name),
                loggable(e),
            )
    with _mirrors_urls_lock:
        _mirrors_urls_cache[zim_name] = (generation, answer)
    return answer


def _reconstruct_source_url(archive, entry_path):
    """The live URL a site-relative ``entry_path`` points at, built from the
    ZIM's Source origin — so the uncaptured-page interstitial can offer the real
    address for a link a single-page/site capture did not reach. None when the
    ZIM records no http(s) Source (then the interstitial falls back to its own
    scheme guess)."""
    try:
        source = (
            bytes(archive.get_metadata("Source")).decode("utf-8", "replace").strip()
        )
    except Exception:
        return None
    if not source.lower().startswith(("http://", "https://")):
        return None
    parts = urlparse(source)
    if not parts.netloc:
        return None
    path = entry_path.lstrip("/")
    # The entry path may ALREADY be a scheme-less URL — a capture's off-site
    # links are stored host-first ("www.cnn.com/2026/..."), and prepending the
    # origin to that produced https://www.cnn.com/www.cnn.com/2026/... (Eric:
    # "links out ooops ... doubled"). A first segment that looks like a host is
    # one: give it a scheme instead of a second origin.
    head = path.split("/", 1)[0].lower()
    if head == parts.netloc.lower() or ("." in head and " " not in head):
        return f"{parts.scheme}://{path}"
    return f"{parts.scheme}://{parts.netloc}/" + path


# ============================================================================
# HTTP Request Handler
# ============================================================================


APP_PAGES = (
    "tube.html",
    "exchange.html",
    "reddot.html",
    "wiki.html",
    "books.html",
    "dictionary.html",
    "fieldguide.html",
)
# Pages that show a ZIM's own HTML may load only from Zimi: inline styles and
# scripts run (ZIM content uses them), anything on another host is refused,
# and nothing outside Zimi may frame them. A ZIM's article and an app page
# showing a question or a post from one (ZimiExchange keeps a body's absolute
# image URLs as they are) both carry it, so neither reaches the internet
# because of what a ZIM holds.
ZIM_HTML_CSP = (
    "default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:; "
    "frame-ancestors 'self'"
)
_APPS_CSS_MARK = b"<!--@apps.css@-->"
_APPS_JS_MARK = b"<!--@apps.js@-->"
# Red night light, stamped in the head before the first paint (apps.js keeps
# it in step afterwards): an app page opened at night never flashes white.
_NIGHT_STAMP = (
    b"<script>try{document.documentElement.classList.toggle('night-red',"
    b"localStorage.getItem('zimi_app_theme')==='red')}catch(e){}</script>\n"
)
_APP_ASSETS = (
    (
        _APPS_CSS_MARK,
        (*_KIT_CSS, "apps.css"),
        _NIGHT_STAMP + b"<style>\n",
        b"</style>",
    ),
    (_APPS_JS_MARK, "apps.js", b"<script>\n", b"</script>"),
)
# The PDF viewer (pdf.js's page) with Zimi's own reading chrome, inlined the
# same way: no second request before the first page, and like an app page it
# is loaded at its bare address, so it is asked for each time (no-cache)
# rather than kept a year on a phone that then never sees a fix.
PDF_VIEWER = "pdfjs/web/viewer.html"
# The Field Guide's quotes and phrase tables as one file (built, not stored).
FIELDGUIDE_OFFLINE = "fieldguide-offline.json"
_PDF_ASSETS = (
    (b"<!--@pdfreader.css@-->", "pdfreader.css", b"<style>\n", b"</style>"),
    (b"<!--@pdfreader.js@-->", "pdfreader.js", b"<script>\n", b"</script>"),
)
# Pages whose shared parts are put in as they are served: never from the
# in-memory cache, always revalidated by the browser.
_INLINED_PAGES = {name: _APP_ASSETS for name in APP_PAGES}
# The Field Guide page also carries its card renderer, which the shell loads on its own
# to draw a situation above search results.
_INLINED_PAGES["fieldguide.html"] = (
    (b"<!--@fieldguide-card.js@-->", "fieldguide-card.js", b"<script>\n", b"</script>"),
    (
        b"<!--@fieldguide-offline.js@-->",
        "fieldguide-offline.js",
        b"<script>\n",
        b"</script>",
    ),
) + _APP_ASSETS
_INLINED_PAGES[PDF_VIEWER] = _PDF_ASSETS


def _inline_apps_assets(body, assets=_APP_ASSETS):
    """The shared stylesheet and script, inlined at their marks, so an app
    page (or the PDF viewer, with its own) is still one document."""
    for mark, names, open_tag, close_tag in assets:
        try:
            parts = []
            for part in (names,) if isinstance(names, str) else names:
                with open(os.path.join(_STATIC_DIR, part), "rb") as f:
                    parts.append(f.read())
            body = body.replace(mark, open_tag + b"".join(parts) + close_tag, 1)
        except OSError as e:
            # The page still serves, without its shared parts: say so in the
            # log rather than let a broken app page pass for a styling bug.
            log.warning("app page served without %s: %s", names, e)
    return body


def _shell_html():
    """The shell as served: stamped ``data-zimi-fieldguide`` on <html> while
    the Field Guide is on, so the client draws no Help now and no guide card
    when it is not. Every shell response (sign-in, setup and home) goes
    through here. A fresh install still being set up is stamped
    ``data-zimi-setup`` too: the stylesheet then paints the Welcome card's
    backdrop and nothing of the library, so Home never shows first."""
    marks = ""
    if _srv.fieldguide_enabled():
        marks += ' data-zimi-fieldguide="1"'
    if _manage_mod.setup_pending():
        marks += ' data-zimi-setup="1"'
    if not marks:
        return SEARCH_UI_HTML
    return SEARCH_UI_HTML.replace(
        '<html lang="en">', '<html lang="en"%s>' % marks, 1
    )


def _index_content(apps=True):
    """The shell, stamped when the server offers fewer than all the apps
    (``0`` for none, else the names), so the client knows before it draws
    the home page."""
    html = _shell_html()
    stamp = _srv.apps_stamp(apps)
    if stamp is None:
        return html
    return html.replace("<body>", '<body data-zimi-apps="%s">' % stamp, 1)


def _prefs_reply(prefs):
    """An account's own preferences as the client reads them."""
    shown = _srv.user_apps_shown(prefs.get("apps"))
    return {"apps": bool(shown), "shown": [n for n in _srv.APP_NAMES if n in shown]}


# A line break inside a header ends it; two end the headers, and what
# follows is the body. BaseHTTPRequestHandler writes a header as it is given.
_HEADER_BREAK_RE = re.compile(r"[\r\n]")


def _almanac_pdf_post(handler, data):
    """POST /almanac/pdf {html, paper, name}: the Almanac's print document
    as a PDF (zimi/almanacpdf.py, set by zimi/almanacbook.py); answers {id, url}.
    501 where PyMuPDF is missing, so the page prints it itself."""
    from zimi import almanacpdf as _apdf

    html = data.get("html") if isinstance(data, dict) else None
    if not isinstance(html, str) or not html.strip():
        return handler._json(400, {"error": "'html' must be the document"})
    if not _apdf.available():
        return handler._json(501, {"error": "unavailable"})
    try:
        pdf_id, name = _apdf.make(html, data.get("paper"), data.get("name"))
    except _apdf.Busy:
        return handler._json(
            503, {"error": "busy"}, retry_after=_apdf.RETRY_AFTER_SECONDS
        )
    except Exception as e:
        log.warning("almanac pdf: render failed: %s: %s", type(e).__name__, e)
        return handler._json(500, {"error": "render failed"})
    return handler._json(
        200,
        {"id": pdf_id, "url": "/almanac/pdf/%s/%s" % (pdf_id, quote(name))},
    )


def _almanac_pdf_get(handler, path):
    """GET /almanac/pdf/<id>/<name>.pdf: a kept PDF, while it lasts."""
    from zimi import almanacpdf as _apdf

    parts = path.split("/")
    got = _apdf.lookup(parts[3]) if len(parts) >= 4 else None
    if not got:
        return handler._json(404, {"error": "not found"})
    try:
        with open(got[0], "rb") as f:
            data = f.read()
    except OSError:
        return handler._json(404, {"error": "not found"})
    handler.send_response(200)
    handler.send_header("Content-Type", "application/pdf")
    handler.send_header(
        "Content-Disposition", "inline; filename*=UTF-8''" + quote(got[1])
    )
    handler.send_header("Cache-Control", "private, no-store")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


class _NoBody:
    """The response stream of a HEAD answered by do_GET: the headers went
    out, the body is dropped, and the connection itself is left alone."""

    def __init__(self, real):
        self._real = real

    def write(self, data):
        return len(data)

    def __getattr__(self, name):
        return getattr(self._real, name)


class ZimHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30  # seconds — prevents slow-client DoS on POST bodies
    # A HEAD of a /w/ entry: do_GET answers it, the body dropped after the
    # headers, so the status, length and Accept-Ranges are the GET's own.
    _head_only = False

    def end_headers(self):
        super().end_headers()
        if self._head_only and not isinstance(self.wfile, _NoBody):
            self.wfile = _NoBody(self.wfile)

    def send_header(self, keyword, value):
        """Every header Zimi sends, refused when its name or value carries a
        line break: an EPUB's manifest type once put ``\\r\\n\\r\\n<script>`` in
        a Content-Type, which ended the headers early, pushed the policy
        into the body and ran the script on Zimi's origin. The answer begun
        is dropped with it, so the caller's error reply starts clean."""
        if _HEADER_BREAK_RE.search(str(keyword)) or _HEADER_BREAK_RE.search(str(value)):
            self._headers_buffer = []
            raise ValueError(f"a line break in the {str(keyword)[:40]!r} header")
        super().send_header(keyword, value)

    def handle_one_request(self):
        """Backstop for disconnects escaping ANY write path (rate-limit
        responses, HEAD, auth denials…). Without this they reach
        socketserver.handle_error, which prints a full unlocked traceback per
        request — many threads at once interleave into unreadable noise.

        Also the single place the per-request ZIM allowlist is cleared. The
        dispatchers set it early and then have several ways out that never
        reach their own cleanup (the private-mode 401, the 429), so the clear
        belongs at the one point every request — of every method — passes
        through on its way out."""
        try:
            super().handle_one_request()
        except _DISCONNECT_ERRS:
            # The connection is unusable; make the keep-alive loop stop.
            self.close_connection = True
            log.debug("client disconnected: %s", loggable(getattr(self, "path", "?")))
        finally:
            _srv.clear_request_allow()

    def _dispatch_error(self, e):
        """Terminal `except` for the do_* dispatchers. Disconnects get one
        debug line and NO 500 — the socket is dead and writing to it would
        just raise again. Real failures keep the traceback + generic 500."""
        if isinstance(e, _DISCONNECT_ERRS):
            log.debug(
                "client disconnected mid-response: %s %s",
                loggable(self.command),
                loggable(self.path),
            )
            return
        traceback.print_exc()
        try:
            return self._json(500, {"error": "Internal server error"})
        except _DISCONNECT_ERRS:
            # Client vanished between the failure and the error reply.
            log.debug(
                "client disconnected before error reply: %s %s",
                loggable(self.command),
                loggable(self.path),
            )

    def do_HEAD(self):
        """Handle HEAD requests (Traefik health checks, uptime monitors)."""
        parsed = urlparse(self.path)
        if parsed.path.startswith("/w/"):
            self._head_only = True
            try:
                return self.do_GET()
            finally:
                self._head_only = False
                if isinstance(self.wfile, _NoBody):
                    self.wfile = self.wfile._real
        if parsed.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
        else:
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
        self.end_headers()

    def _client_ip(self):
        """Resolve the real client IP. Drives /dl/ whole-ZIM serving and the
        trusted rate tier, so a spoofable answer here opens both to the internet.

        Rules, in order:

        1. A forwarded header counts only from a trusted proxy hop — the
           ZIMI_TRUSTED_PROXIES CIDR allowlist if set, else any trusted-tier
           address (private/loopback/link-local + CGNAT/overlay). The origin is
           never directly WAN-reachable, so a forwarding hop is always one of
           those; the heuristic covers a docker bridge gateway on any subnet
           without hardcoding one.
        2. Prefer CF-Connecting-IP over X-Forwarded-For's leftmost value:
           Cloudflare strips any client-supplied copy at its edge, so it can't
           be forged through the tunnel, whereas XFF's leftmost can.
        3. Reject a forwarded value that itself claims a trusted-tier address,
           so a permitted forwarder (or a LAN client) can't spoof one to borrow
           that trust.
        4. With no usable forwarded value, fail closed to public when an
           explicit allowlist marks the hop as only-ever-a-proxy. In heuristic
           mode keep the direct peer — it can't distinguish a direct LAN client
           from a header-stripping proxy."""
        direct_ip = self.client_address[0]
        try:
            dip = ipaddress.ip_address(direct_ip)
        except ValueError:
            return direct_ip
        if _TRUSTED_PROXY_CIDRS is not None:
            hop_trusted = any(dip in net for net in _TRUSTED_PROXY_CIDRS)
        else:
            hop_trusted = _is_trusted_net(dip)
        if not hop_trusted:
            return direct_ip
        fwd = self.headers.get("CF-Connecting-IP")
        if not fwd:
            xff = self.headers.get("X-Forwarded-For", "")
            fwd = xff.split(",")[0].strip() or None
        if fwd:
            try:
                fip = ipaddress.ip_address(fwd)
                # A real forwarded external client is public. Refuse a claim of
                # ANY trusted-tier address (private/loopback/link-local + CGNAT/
                # overlay — the same set _is_private_client trusts via
                # _is_trusted_net) so a spoofed header can't borrow that trust; a
                # genuine internal client still falls back to the (private,
                # trusted) direct hop below.
                if not _is_trusted_net(fip):
                    return fwd
            except ValueError:
                pass
        # No usable forwarded client IP. With an explicit ZIMI_TRUSTED_PROXIES
        # allowlist the hop is *only* ever a proxy, never an end client, so a
        # missing/rejected client means we can't identify the caller: fail
        # closed to public rather than trust the proxy's own private address
        # (an unparseable value → _is_private_client False). Without an
        # allowlist we can't tell a real direct LAN client from a
        # header-stripping proxy, so keep the direct peer as before.
        if _TRUSTED_PROXY_CIDRS is not None:
            return "proxy-unknown"
        return direct_ip

    def _sso_block(self):
        """Enforce trusted-header SSO. Returns True (and sends a 401) when the
        request carries an identity header from the proxy that does not verify;
        False to proceed.

        Runs before anything else resolves identity so a bad assertion can never
        fall through to being treated as anonymous — which, on an ``open``
        instance, would silently serve the library to a forged or expired token
        instead of refusing it. A request with NO header takes the (None, None)
        path and every existing auth route is untouched.
        """
        _, reason = _sso.resolve(self)
        if not reason:
            return False
        # The reason stays in the log. A client learns only that it must
        # authenticate — a verifier that explains itself is a tuning oracle.
        self._json(401, {"error": "authentication required"})
        return True

    def _fieldguide_is_bare(self):
        """True when the Field Guide may show its quotes and nothing of the
        library: a fresh install still being set up, or a private server's
        anonymous visitor at the sign-in screen. In an emergency the words
        must be there; what the library holds is not theirs yet."""
        if _manage_mod.setup_pending():
            return True
        mode, _ = _users.get_public_access()
        return mode == "private" and not (
            _users.resolve_request_user(self) or _users._request_is_admin(self)
        )

    def _private_access_block(self, parsed):
        """Enforce ``private`` public-access mode. Returns True (and sends a 401)
        when an ANONYMOUS request targets anything outside the login surface;
        False to proceed. Admins and logged-in users always proceed.

        Checks the cheap static path allowlist BEFORE probing identity, so
        serving the login shell + assets costs no session/admin file reads.
        """
        mode, _ = _users.get_public_access()
        if mode != "private":
            return False
        path = parsed.path
        if _open_at_the_door(path, _PRIVATE_LOGIN_SURFACE_EXACT) or path.startswith(
            _PRIVATE_LOGIN_SURFACE_PREFIX
        ):
            return False
        if _users.resolve_request_user(self) or _users._request_is_admin(self):
            return False
        # A person who typed or clicked a URL gets the sign-in screen. A
        # program gets JSON.
        #
        # This gate answered every blocked request with
        # {"error": "authentication required"} — right for a fetch, and for
        # somebody opening https://…/w/www_cnn_com it is a page of raw JSON
        # where a login form belongs. Zimi HAS a login screen and simply was
        # not showing it.
        #
        # The SPA shell is the answer: it boots, asks /whoami, finds nobody
        # signed in, and shows the form. The address is untouched, so once
        # they are in, the same boot routes them to the article they were
        # trying to open — the request is not lost, only deferred.
        #
        # Still 401. The status is what it always was; only the body now suits
        # whoever asked. `Vary` because the same URL genuinely has two correct
        # answers depending on how it was requested.
        if self._wants_html():
            self._html(401, _shell_html(), vary="Accept, Sec-Fetch-Dest")
            return True
        self._json(401, {"error": "authentication required", "login_required": True})
        return True

    def _cross_site_block(self):
        """Refuse a change another website's page asks for: with no password
        that page needs only the address of this server, and the browser of
        whoever opened it. True (and a 403 sent) when it is one.

        A browser says whose page asks (``Sec-Fetch-Site``, over https and on
        this machine) or at least its address (``Origin``). A proxy may hand on
        another ``Host`` than the reader's, so an ``Origin`` that does not
        match is let through when the body is JSON: a page of another site has
        to ask before it sends that, and is never answered. A program sends
        neither header."""
        site = (self.headers.get("Sec-Fetch-Site") or "").lower()
        if site:
            ours = site in ("same-origin", "none")
        else:
            origin = self.headers.get("Origin")
            host = (self.headers.get("Host") or "").lower()
            kind = (self.headers.get("Content-Type") or "").split(";")[0]
            ours = (
                origin is None
                or origin.partition("://")[2].lower() == host
                or kind.strip().lower() == "application/json"
            )
        if ours:
            return False
        # What was sent is read first: closed on bytes nobody read, the
        # connection is reset and the answer lost with it (Windows).
        length = self.headers.get("Content-Length") or ""
        if length.isdigit():
            self.rfile.read(min(int(length), _srv.MAX_POST_BODY))
        self.close_connection = True
        self._json(403, {"error": "another site's page cannot change this one"})
        return True

    def _setup_gate_block(self, parsed):
        """A fresh install answers nothing but its setup until its owner has
        said who can change settings (manage.init_setup_gate). Returns True
        (and sends a 503) when this request has to wait. The shell, its files
        and the setup endpoints stay open so the page can be shown; whoever
        proves ownership (manage._owner_proof: this machine in the first
        hour, the setup key's holder, the home network in the first hour)
        keeps the API."""
        if not _manage_mod.setup_pending():
            return False
        path = parsed.path
        if (
            _open_at_the_door(path, _PRIVATE_LOGIN_SURFACE_EXACT)
            or path.startswith("/static/")
            or _open_at_the_door(path, _SETUP_SURFACE)
        ):
            return False
        if _manage_mod._owner_proof(self):
            return False
        if self._wants_html():
            self._html(503, _shell_html(), vary="Accept, Sec-Fetch-Dest")
            return True
        self._json(503, {"error": "setup_pending"})
        return True

    def _wants_html(self):
        """Whether this request came from a browser navigating, not a fetch.

        `Sec-Fetch-Dest: document` is the browser saying so outright and is the
        signal every current browser sends. Accept is the fallback for anything
        older, and it has to prefer HTML over JSON rather than merely mention
        it — an API client that accepts anything must not be handed a page."""
        if (self.headers.get("Sec-Fetch-Dest") or "").lower() == "document":
            return True
        accept = (self.headers.get("Accept") or "").lower()
        return "text/html" in accept and "application/json" not in accept

    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        def param(key, default=None):
            return params.get(key, [default])[0]

        alias = _kiwix_alias(
            parsed,
            params,
            _opens_as_page(self.headers),
            _kiwix_book,
        )
        if alias and alias[0] == "redirect":
            self.send_response(302)
            self.send_header("Location", header_value(alias[1]))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if alias:  # /content/... is the /w/ address, for everything the gates ask
            parsed = parsed._replace(path=alias[1])

        # Trusted-header SSO: verify (once per request — a keep-alive connection
        # reuses this handler) before any identity is resolved from it.
        _sso.clear_request_cache(self)
        if self._sso_block():
            return

        # Multi-user: restrict this request's ZIM view to the logged-in user's
        # allowlist (None = admin/anonymous/all-access). Set FIRST so a kept-alive
        # connection re-sets it per request; handle_one_request clears it on the
        # way out, including the early returns below.
        _srv.set_request_allow(_users.request_allow(self))

        if self._setup_gate_block(parsed):
            return
        # Private mode: block anonymous reads before any handler runs.
        try:
            if self._private_access_block(parsed):
                return
        except Exception:
            # Fail closed: if the policy can't be evaluated, deny rather than
            # risk serving content an intended-private instance meant to hide.
            self._json(401, {"error": "authentication required"})
            return

        # Rate limit: API endpoints at RATE_LIMIT (10x for trusted clients),
        # /w/ content and /snippet at 20x.
        limited, is_w_content = _rate_class(parsed.path)
        if limited:
            background = parsed.path in _ALMANAC_BACKGROUND_PATHS
            rate_key, api_limit = self._rate_subject()
            limit = (
                RATE_LIMIT_ALMANAC
                if background
                else (None if is_w_content else api_limit)
            )
            keeping = (
                is_w_content
                and parsed.path.startswith(_OWN_ZIM_PATH_PREFIX)
                and self.headers.get(KEEP_HEADER) == "1"
            )
            if keeping:
                limit = RATE_LIMIT_CONTENT * RATE_LIMIT_KEEP_FACTOR
            retry_after = _check_rate_limit(
                rate_key,
                content=is_w_content or background,
                limit=limit,
                buckets=(
                    _rate_buckets_keep
                    if keeping
                    else (_rate_buckets_almanac if background else None)
                ),
            )
            if retry_after > 0:
                with _metrics_lock:
                    _metrics["rate_limited"] += 1
                self.send_response(429)
                self.send_header("Retry-After", str(retry_after))
                self.send_header("Content-Type", "application/json")
                msg = json.dumps(
                    {"error": "rate limited", "retry_after": retry_after}
                ).encode()
                self.send_header("Content-Length", str(len(msg)))
                self.end_headers()
                self.wfile.write(msg)
                return

        try:
            if parsed.path == "/search":
                q = param("q")
                if not q:
                    return self._json(400, {"error": "missing ?q= parameter"})
                try:
                    limit = max(1, min(int(param("limit", "5")), _srv.MAX_SEARCH_LIMIT))
                except (ValueError, TypeError):
                    limit = 5
                zim_param = param("zim")
                collection = param("collection")
                lang_filter = param("lang", "")
                # Resolve collection → zim list
                if collection:
                    cdata = _srv._load_collections()
                    coll = cdata.get("collections", {}).get(collection)
                    if not coll:
                        return self._json(
                            400, {"error": f"Collection '{collection}' not found"}
                        )
                    filter_zim = coll.get("zims", []) or None
                else:
                    filter_zim = _zim_scope(zim_param)
                # Apply language filter: restrict to ZIMs matching the given language
                if lang_filter:
                    lang_zims = [
                        z["name"]
                        for z in (_srv._zim_list_cache or [])
                        if z.get("language", "") == lang_filter
                        and _srv.zim_allowed(z["name"])
                    ]
                    if not lang_zims:
                        return self._json(
                            200,
                            {
                                "results": [],
                                "by_source": {},
                                "by_language": {},
                                "total": 0,
                                "elapsed": 0,
                                "partial": False,
                            },
                        )
                    if filter_zim is None:
                        filter_zim = lang_zims
                    else:
                        # Intersect with existing filter
                        allowed = set(lang_zims)
                        filter_zim = [
                            z
                            for z in (
                                filter_zim
                                if isinstance(filter_zim, list)
                                else [filter_zim]
                            )
                            if z in allowed
                        ]
                        if not filter_zim:
                            return self._json(
                                200,
                                {
                                    "results": [],
                                    "by_source": {},
                                    "by_language": {},
                                    "total": 0,
                                    "elapsed": 0,
                                    "partial": False,
                                },
                            )
                fast = param("fast") == "1"
                zim_scope_str = (
                    ",".join(sorted(filter_zim))
                    if isinstance(filter_zim, list)
                    else (filter_zim or "")
                )
                zim_label = (
                    ",".join(filter_zim)
                    if isinstance(filter_zim, list)
                    else (filter_zim or "all")
                )

                # A near: search's own place (the Almanac's), which picks among
                # places of one name; part of the cache key, since it can
                # change the answer.
                near_at = _srv.parse_latlng(param("near_at"))
                # The reader's language ranks a query whose words name none.
                ui_lang = param("ui") or ""

                def run(fast_pass):
                    # Key includes the request's allowlist identity (see
                    # _search_cache_key) so a restricted user never receives
                    # another session's broader results. Neither pass takes
                    # _zim_lock: the quick one reads title indexes and
                    # _suggest_pool, the full one _fts_pool's per-ZIM locks.
                    key = _srv._search_cache_key(
                        q + ("\x00%s,%s" % near_at if near_at else ""),
                        zim_scope_str,
                        limit,
                        fast_pass,
                        ui_lang,
                    )
                    t0 = time.time()
                    result, hit = _srv.search_cached(
                        key,
                        lambda: _srv.search_all(
                            q,
                            limit=limit,
                            filter_zim=filter_zim,
                            fast=fast_pass,
                            ui_lang=ui_lang,
                            # Only a near: search's request carries it.
                            **({"near_at": near_at} if near_at else {}),
                        ),
                    )
                    dt = 0 if hit else time.time() - t0
                    _record_metric("/search", dt)
                    if not hit:
                        log.info(
                            "search q=%s limit=%d zim=%s fast=%s %.1fs",
                            loggable(repr(q)),
                            limit,
                            loggable(zim_label),
                            loggable(fast_pass),
                            dt,
                        )
                    return result

                _record_usage("search", query=q)
                # Typed words that name a situation: the Field Guide's hint,
                # in memory (see fieldguide.hint); not for a search inside
                # one ZIM, which is not asking for help.
                guide = (
                    _fieldguide_hint(q, param("ui") or "en")
                    if filter_zim is None
                    else None
                )
                if param("stream") == "1":
                    return self._search_stream(run, guide)
                result = run(fast)
                # Scoped to a ZIM that is not here: 404, as /read and /chunks.
                return self._json(
                    404 if result.get("error") else 200,
                    _with_fieldguide(_search_answer(result, filter_zim, fast), guide),
                )

            elif parsed.path == "/read":
                zim = param("zim")
                path = param("path")
                if not zim or not path:
                    return self._json(
                        400, {"error": "missing ?zim= and ?path= parameters"}
                    )
                try:
                    max_len = min(
                        int(param("max_length", str(_srv.MAX_CONTENT_LENGTH))),
                        _srv.READ_MAX_LENGTH,
                    )
                except ValueError:
                    max_len = _srv.MAX_CONTENT_LENGTH
                t0 = time.time()
                with _srv._zim_lock:
                    result = _srv.read_article(zim, path, max_length=max_len)
                _record_metric("/read", time.time() - t0)
                _record_usage("read", zim)
                # An unknown ZIM or article is a 404, as api-and-mcp.md
                # promises and /chunks already answers; the body is the same.
                return self._json(404 if result.get("error") else 200, result)

            elif parsed.path == "/chunks":
                zim = param("zim")
                path = param("path")
                if not zim or not path:
                    return self._json(
                        400, {"error": "missing ?zim= and ?path= parameters"}
                    )
                # Out-of-range size/overlap are clamped in chunk_article, not
                # rejected; only unparseable values fall back to the defaults.
                try:
                    size = int(param("size", str(_srv.CHUNK_SIZE_DEFAULT)))
                except (ValueError, TypeError):
                    size = _srv.CHUNK_SIZE_DEFAULT
                try:
                    overlap = int(param("overlap", str(_srv.CHUNK_OVERLAP_DEFAULT)))
                except (ValueError, TypeError):
                    overlap = _srv.CHUNK_OVERLAP_DEFAULT
                t0 = time.time()
                with _srv._zim_lock:
                    result = _srv.chunk_article(zim, path, size=size, overlap=overlap)
                _record_metric("/chunks", time.time() - t0)
                if result.get("error") == "not_found":
                    return self._json(404, {"error": "not found"})
                _record_usage("read", zim)
                return self._json(200, result)

            elif parsed.path == "/entries":
                zim = param("zim")
                if not zim:
                    return self._json(400, {"error": "missing ?zim= parameter"})
                with _srv._zim_lock:
                    result = _srv.list_entries(
                        zim,
                        mime=param("mime") or None,
                        prefix=param("prefix") or None,
                        limit=param("limit", "") or None,
                        cursor=param("cursor") or None,
                    )
                err = result.get("error")
                if err:
                    return self._json(404 if "not found" in err else 400, result)
                return self._json(200, result)

            elif parsed.path == "/bestanswer":
                # The card above a question's results. Its own request, made
                # after the search has filled its cache, so a search never
                # waits for it and a changed query cancels it.
                q = param("q")
                if not q:
                    return self._json(400, {"error": "missing ?q= parameter"})
                if not _bestanswer.enabled():  # off by default (ZIMI_BEST_ANSWER)
                    return self._json(200, {"answer": None})
                try:
                    limit = max(
                        1, min(int(param("limit", "10")), _srv.MAX_SEARCH_LIMIT)
                    )
                except (ValueError, TypeError):
                    limit = 10
                filter_zim = _zim_scope(param("zim"))
                scope_str = (
                    ",".join(sorted(filter_zim))
                    if isinstance(filter_zim, list)
                    else (filter_zim or "")
                )
                t0 = time.time()
                # The reader's language, as the search sent it: the same cache entry.
                result = _srv.best_answer_for(q, scope_str, filter_zim, limit, param("ui") or "")
                _record_metric("/bestanswer", time.time() - t0)
                return self._json(200, result)

            elif parsed.path == "/suggest":
                q = param("q")
                if not q:
                    return self._json(400, {"error": "missing ?q= parameter"})
                try:
                    limit = max(
                        1, min(int(param("limit", "10")), _srv.MAX_SEARCH_LIMIT)
                    )
                except (ValueError, TypeError):
                    limit = 10
                zim_param = param("zim")
                collection = param("collection")
                # Resolve collection → zim list
                if collection:
                    cdata = _srv._load_collections()
                    coll = cdata.get("collections", {}).get(collection)
                    zim_names = coll.get("zims", []) if coll else None
                elif zim_param:
                    zim_names = [z.strip() for z in zim_param.split(",") if z.strip()]
                else:
                    zim_names = None
                t0 = time.time()
                # Use the fast search path (parallel, FTS5 title indexes)
                # then reformat to suggest's {zim: [{path, title}, ...]} shape
                filter_zim = ",".join(zim_names) if zim_names else None
                search_result = _srv.search_all(
                    q, fast=True, limit=limit, filter_zim=filter_zim
                )
                result = {}
                for r in search_result.get("results", []):
                    zn = r["zim"]
                    if zn not in result:
                        result[zn] = []
                    result[zn].append({"path": r["path"], "title": r["title"]})
                _record_metric("/suggest", time.time() - t0)
                return self._json(200, result)

            elif parsed.path == "/almanac-links":
                # Closed-set Q-ID → installed-article batch resolution for the
                # almanac. GET form: ?qids=Q1,Q2,...&langs=en,fr (POST carries
                # the same shape as JSON, for large batches).
                qids = [q for q in (param("qids") or "").split(",") if q]
                langs = [x for x in (param("langs") or "").split(",") if x]
                return _almanac_links_response(self, qids, langs)

            elif parsed.path == SATELLITES_PATH:
                # Orbital elements for the Almanac's Earth view: answered at
                # once from the snapshot or cache. A stale set is refreshed in
                # the background only when "Satellite data from the internet"
                # is Automatically; can_change says whether this viewer may
                # change that setting or ask for fresh data (the admin rule
                # every /manage write follows).
                from zimi import satellites as _sats

                from zimi import almanachd as _hd

                if param("all"):
                    # Every active satellite (satcatalog.py): the same setting and rules.
                    from zimi import satcatalog as _cat

                    payload = _cat.get()
                else:
                    payload = _sats.get()
                payload["can_change"] = bool(
                    _srv.ZIMI_MANAGE and _users._request_is_admin(self)
                )
                # Almanac HD's offer, on the answer the view already asks
                # for when it opens (the first ask, under Automatically).
                payload["hd"] = _hd.on_almanac_open()
                return self._json(200, payload)

            elif parsed.path == "/almanac-hd":
                # Almanac HD (almanachd.py): installed, or offered with its
                # size, and the setting. Under Automatically this first ask
                # queues the download. can_change: may this viewer download
                # it or change the setting (the admin rule /manage follows).
                from zimi import almanachd as _hd

                payload = _hd.on_almanac_open()
                payload["can_change"] = bool(
                    _srv.ZIMI_MANAGE and _users._request_is_admin(self)
                )
                return self._json(200, payload)

            elif parsed.path.startswith("/almanac/pdf/"):
                return _almanac_pdf_get(self, parsed.path)
            elif parsed.path == "/almanac-ages":
                return self._json(200, _almanac_ages())
            elif parsed.path == "/own-offline":
                # What the phone keeps of one of Zimi's own ZIMs so it opens
                # with no signal: ownzims.offline_manifest (each file and its
                # content key, in keeping order). Asked by the worker, never by
                # Home. A phone that says which version it holds (have=) and
                # holds this one gets the version alone, not the whole list.
                from zimi import ownzims

                manifest = ownzims.offline_manifest(param("zim") or "")
                have = param("have") or ""
                if have and have == manifest["version"]:
                    return self._json(200, {"version": have, "same": True})
                return self._json(200, manifest)
            elif parsed.path == "/games-links":
                # ZimiGames <-> encyclopedia: which installed article carries
                # each game's Q-ID (zimi/gamelinks.py). Asked once, lazily.
                from zimi import gamelinks

                return self._json(200, gamelinks.links())
            elif parsed.path == "/almanac-view":
                # An article -> the Almanac's 3D view on what it is about (zimi/gamelinks.py almanac_view): asked by the
                # reader once an article is shown, never on the way to it. {link: "v=...&x=..."} or {link: null}.
                from zimi import gamelinks

                return self._json(
                    200,
                    {
                        "link": gamelinks.almanac_view(
                            param("zim") or "", param("path") or ""
                        )
                    },
                )
            elif parsed.path == "/games-day":
                # ZimiGames' dailies: the server's day in its own time zone, so
                # everyone on one Zimi plays the same edition and it turns over
                # at the server's midnight, whatever a device's clock says. The
                # offset lets a page work out that day itself until it asks again.
                return self._send(
                    200,
                    json.dumps(games_day()).encode(),
                    "application/json",
                    cache="no-store",
                )
            elif parsed.path == "/games-search":
                # The main search's Games row: every game's name in ?lang= and
                # the words it is found by (zimi/gamelinks.py). Read once, a
                # fixed file of the package; empty without the games ZIM.
                from zimi import gamelinks

                return self._json(
                    200, {"games": gamelinks.search_index(param("lang") or "en")}
                )
            elif parsed.path == "/almanac-place":
                # Tide stations for the Almanac (zimi/placedata.py):
                # the nearest to ?lat=&lon=, or those named like ?q=. Only
                # shipped data; nothing is fetched.
                from zimi import placedata as _place

                lat = _place.parse_coord(param("lat"), -90, 90)
                lon = _place.parse_coord(param("lon"), -180, 180)
                if lat is None or lon is None:
                    lat = lon = None
                q = (param("q") or "").strip()
                if q:
                    return self._json(200, _place.search(q, lat, lon))
                if lat is None:
                    return self._json(400, {"error": "lat and lon, or q"})
                return self._json(200, _place.near(lat, lon))

            elif parsed.path == "/list":
                # A data pack (server.DATA_PACKS) is a part of Zimi, not a book: not on Home, not in the grid.
                result = [
                    z for z in _srv.list_zims() if z.get("name") not in _srv.DATA_PACKS
                ]
                # Per-ZIM category overrides win over the _categorize_zim
                # heuristic (#37). Applied here, not baked into the disk cache,
                # so clearing an override instantly reverts to the heuristic.
                layout = _srv._load_library_layout()
                overrides = layout.get("overrides", {})
                if overrides:
                    result = [
                        {**z, "category": overrides.get(z["name"], z.get("category"))}
                        for z in result
                    ]
                result = [_public_zim_entry(z) for z in result]
                result = _mark_external(result)
                # Additive envelope: ?layout=1 carries the top-level section_order
                # alongside the ZIMs. The bare array shape stays the default so
                # existing API consumers are unaffected.
                if param("layout"):
                    return self._json(
                        200,
                        {
                            "zims": result,
                            "section_order": layout.get("section_order", []),
                            "sections": layout.get("sections", []),
                            # Folders another program owns, for the empty and
                            # "still downloading" states. Memory only.
                            "folders": _library_folders(),
                        },
                    )
                return self._json(200, result)

            elif parsed.path == "/zim-info":
                # Sits beside /list, and is gated by exactly the same thing: a
                # ZIM's own description belongs to whoever may see the ZIM.
                if param("kinds"):
                    return self._json(200, {"kinds": _zim_kinds()})
                zim = param("zim")
                if not zim:
                    return self._json(400, {"error": "missing ?zim= parameter"})
                info = _zim_info(zim)
                if info is None:
                    return self._json(404, {"error": f"ZIM '{zim}' not found"})
                # How it came to be what it is: About's Last updated and Update history.
                return self._json(
                    200, {**info, "updates": _srv.zim_updates(info.get("name") or zim)}
                )

            elif parsed.path == "/zim-updates":
                # What lit a dot, asked only when someone opens the dot: each ZIM's arrivals and updates
                # (zimi.server.zim_updates). Only the ZIMs this person may see.
                names = [n for n in (param("zims") or "").split(",") if n][
                    :_ZIM_UPDATES_ASK_MAX
                ]
                history = _srv._load_history()  # read once for every name asked
                return self._json(
                    200,
                    {
                        "updates": {
                            n: _srv.zim_updates(n, history)
                            for n in names
                            if _srv.zim_allowed(n)
                        }
                    },
                )

            elif parsed.path == "/whoami":
                return self._uncached(self._handle_whoami)

            elif parsed.path == "/me/prefs":
                # A signed-in user's own preferences that live with the
                # account, not the browser. Today: whether the apps row
                # is shown to them.
                name = _users.resolve_request_user(self)
                if not name:
                    return self._json(401, {"error": "sign in required"})
                prefs = _users.load_user_data(name).get("preferences") or {}
                return self._uncached(lambda: self._json(200, _prefs_reply(prefs)))
            elif parsed.path == "/userdata":
                return self._uncached(self._handle_userdata_get)
            elif parsed.path == "/userdata/settings":
                return self._uncached(self._handle_settings_get)
            elif parsed.path == "/userdata/games":
                return self._uncached(self._handle_games_get)
            elif parsed.path == "/games/board":
                return self._uncached(self._handle_board_get)
            elif parsed.path == "/events":
                return self._handle_events()
            elif parsed.path == "/debuglog":
                return self._uncached(
                    lambda: self._json(200, {"on": _debuglog.enabled()})
                )

            elif parsed.path == "/languages":
                # Installed language summary with native names and ZIM counts
                lang_zims = {}  # {lang_code: [zim_name, ...]}
                for z in _srv._zim_list_cache or []:
                    lang = z.get("language", "")
                    if lang and _srv.zim_allowed(z["name"]):
                        lang_zims.setdefault(lang, []).append(z["name"])
                result = []
                for lang, zim_names in sorted(lang_zims.items()):
                    result.append(
                        {
                            "code": lang,
                            "name": _srv._LANG_NATIVE_NAMES.get(lang, lang),
                            "zim_count": len(zim_names),
                            "zims": zim_names,
                        }
                    )
                return self._json(200, result)

            elif parsed.path == "/article-languages":
                zim = param("zim")
                path = param("path")
                if not zim or not path:
                    return self._json(
                        400, {"error": "missing ?zim= and ?path= parameters"}
                    )
                with _srv._zim_lock:
                    if _srv.get_archive(zim) is None:
                        return self._json(404, {"error": f"ZIM '{zim}' not found"})
                    result = _srv.get_article_languages(zim, path)
                    log.info(
                        "article-languages %s/%s: %d results",
                        loggable(zim),
                        loggable(path),
                        len(result.get("languages", [])),
                    )
                return self._json(200, result)

            elif parsed.path == "/catalog":
                zim = param("zim")
                if not zim:
                    return self._json(400, {"error": "missing ?zim= parameter"})
                with _srv._zim_lock:
                    result = _srv.get_catalog(zim)
                return self._json(200, result)

            elif parsed.path == "/snippet":
                zim = param("zim")
                path = param("path")
                if not zim or not path:
                    return self._json(
                        400, {"error": "missing ?zim= and ?path= parameters"}
                    )
                t0 = time.time()
                result = _srv.result_snippet(zim, path)
                _record_metric("/snippet", time.time() - t0)
                if result is None:
                    return self._json(404, {"error": f"ZIM '{zim}' not found"})
                return self._json(200, result)

            elif parsed.path == "/collections":
                data = _srv._load_collections()
                return self._json(200, data)

            elif parsed.path == "/openapi.json":
                from zimi.openapi import build_openapi

                return self._json(200, build_openapi())

            elif parsed.path == "/health":
                # The server's own count, not the caller's view of it: this is
                # an unauthenticated monitoring endpoint, and a health check
                # that answers 0 about a library of 73 is worse than no health
                # check at all.
                zim_count = _srv.server_zim_count()
                from zimi.p2p import is_offline as _is_offline

                return self._json(
                    200,
                    {
                        "status": "ok",
                        "version": _srv.ZIMI_VERSION,
                        "asset_version": _asset_version(),
                        "zim_count": zim_count,
                        "pdf_support": _srv.HAS_PYMUPDF,
                        # ZIMI_OFFLINE: the reader says a link to the web
                        # needs the internet rather than opening a dead tab.
                        "offline": _is_offline(),
                    },
                )

            elif parsed.path == "/metrics":
                # Gated by the SAME admin challenge as /manage/stats, which is
                # where these counters have always been readable. Request
                # volumes and endpoint mix are operational intelligence about a
                # private library; nothing here becomes public. Concretely:
                # passwordless + private client → allowed (unchanged legacy
                # open-admin rule); passwordless + non-private client → 403
                # public_locked; password set → Bearer (admin password or API
                # token) or an admin session cookie.
                #
                # A scraper cannot carry a session cookie, so the API token is
                # the supported path: Prometheus `authorization: {credentials:
                # <token>}` sends exactly the Bearer header _primary_admin_
                # authorized already accepts. No new credential type, no
                # metrics-only bypass — one more way in is one more thing to
                # get wrong.
                from zimi import manage as _manage

                challenge = _manage._manage_auth_challenge(self)
                if challenge:
                    return self._json(*challenge)
                body = _prometheus_metrics(
                    zim_count=len(_srv.get_zim_files()),
                    version=_srv.ZIMI_VERSION,
                )
                # no-store: a cached scrape is a lying scrape.
                return self._send(
                    200,
                    body.encode("utf-8"),
                    _PROM_CONTENT_TYPE,
                    cache="no-store",
                )

            elif parsed.path == "/reddot" or parsed.path.startswith("/reddot/"):
                # Reddot: subreddits as ZIMs.
                from zimi import reddot as _rd

                sub = parsed.path[len("/reddot") :].strip("/")
                try:
                    pg = max(1, int(param("page", "1")))
                except (TypeError, ValueError):
                    pg = 1
                zim = param("zim")
                if sub in ("", "home"):
                    return self._json(200, _rd.home())
                if sub == "random":
                    got = _rd.random_post()
                    return (
                        self._json(200, got)
                        if got
                        else self._json(404, {"error": "no posts"})
                    )
                if (
                    not zim
                    or zim not in _srv.get_zim_files()
                    or not _srv.zim_allowed(zim)
                ):
                    return self._json(404, {"error": "not found"})
                if sub == "sub":
                    return self._json(
                        200, _rd.listing(zim, param("r"), param("sort", "top"), pg)
                    )
                if sub == "post":
                    got = _rd.post(zim, param("p"))
                    return (
                        self._json(200, got)
                        if got
                        else self._json(404, {"error": "not a post page"})
                    )
                return self._json(404, {"error": "not found"})
            elif parsed.path == "/wiki" or parsed.path.startswith("/wiki/"):
                # Zimipedia: every wiki in the library, as one.
                from zimi import wiki as _wiki

                # Not offered (ZIMI_APPS or a saved list leaves it out): it is
                # not here at all.
                if "wiki" not in _srv.apps_shown():
                    return self._json(404, {"error": "not found"})
                sub = parsed.path[len("/wiki") :].strip("/")
                if sub in ("", "home"):
                    return self._json(200, _wiki.home(param("day"), param("lang")))
                # Only the days a browser can be on: a caller cannot make
                # the server read a year of date pages.
                if sub == "today":
                    day = param("day")
                    if not _wiki.day_open(day):
                        return self._json(400, {"error": "day not open"})
                    names = [n for n in (param("zim") or "").split(",") if n]
                    if not names or len(names) > _wiki.TODAY_BATCH_MAX:
                        return self._json(400, {"error": "zim"})
                    parts = [x for x in (param("parts") or "").split(",") if x]
                    return self._json(200, _wiki.today(day, names, parts))
                if sub == "article":
                    # What the reader shows beside an article, asked once it is
                    # on screen (in place of /article-languages); only=languages
                    # is the shell's language menu, which needs nothing else.
                    got = _wiki.article(
                        param("zim") or "",
                        param("path") or "",
                        languages_only=param("only") == "languages",
                    )
                    return (
                        self._json(200, got)
                        if got
                        else self._json(404, {"error": "not found"})
                    )
                if sub != "onthisday":
                    return self._json(404, {"error": "not found"})
                zim = param("zim")
                if not zim or not _wiki.is_wiki(zim):
                    return self._json(404, {"error": "not found"})
                date = param("date")
                if not _wiki.mmdd_open(date):
                    return self._json(400, {"error": "date not open"})
                events = _wiki.on_this_day(zim, date)
                if events is None:
                    return self._json(503, {"error": "unavailable"})
                return self._json(200, {"events": events})
            elif parsed.path == "/fieldguide" or parsed.path.startswith("/fieldguide/"):
                # Field Guide: situations, their quoted sources and the
                # library behind them (zimi/fieldguide.py).
                if not _srv.fieldguide_enabled():
                    return self._json(404, {"error": "not found"})
                from zimi import fieldguide as _fg

                sub = parsed.path[len("/fieldguide") :].strip("/")
                bare = self._fieldguide_is_bare()
                if sub in ("", "home"):
                    return self._json(200, _fg.home(bare=bare))
                if sub == "situation":
                    got = (
                        _fg.situation_bare(param("id") or "")
                        if bare
                        else _fg.situation(param("id") or "", param("lang") or "en")
                    )
                    return (
                        self._json(200, got)
                        if got
                        else self._json(404, {"error": "not found"})
                    )
                if sub == "library":
                    return self._json(200, _fg.library())
                if sub == "print":
                    return self._json(200, _fg.print_all())
                if sub == "match":
                    q, ui = param("q") or "", param("ui") or "en"
                    got = _fg.lookup(q, ui)
                    return self._json(
                        200,
                        {
                            "id": got[0] if got else None,
                            "kind": got[1] if got else None,
                            "who": _fg.who(q, ui) if got and got[1] == "card" else None,
                        },
                    )
                return self._json(404, {"error": "not found"})
            elif parsed.path == "/books" or parsed.path.startswith("/books/"):
                # Bookshelf: every Project Gutenberg ZIM in the library, as one shelf.
                from zimi import books as _books

                sub = parsed.path[len("/books") :].strip("/")
                if sub in ("", "home"):
                    return self._json(200, _books.home())
                if sub == "list":
                    return self._json(
                        200,
                        _books.listing(
                            q=param("q") or "",
                            author=param("author") or "",
                            shelf_code=param("shelf") or "",
                            lang=param("lang") or "",
                            era=param("era") or "",
                            zim=param("zim") or "",
                            sort=param("sort") or "popular",
                            offset=param("offset") or 0,
                            limit=param("limit") or _books.LIST_LIMIT,
                        ),
                    )
                if sub == "authors":
                    return self._json(
                        200,
                        _books.authors(
                            q=param("q") or "",
                            lang=param("lang") or "",
                            shelf_code=param("shelf") or "",
                            era=param("era") or "",
                            sort=param("sort") or "name",
                            offset=param("offset") or 0,
                            limit=param("limit") or _books.LIST_LIMIT,
                        ),
                    )
                if sub == "book":
                    got = _books.book(param("zim") or "", param("id"))
                    return (
                        self._json(200, got)
                        if got
                        else self._json(404, {"error": "not found"})
                    )
                return self._json(404, {"error": "not found"})
            elif parsed.path == "/dictionary" or parsed.path.startswith("/dictionary/"):
                # Dictionary: one word across every Wiktionary in the library.
                from zimi import dictionary as _dict

                if "dictionary" not in _srv.apps_shown():
                    return self._json(404, {"error": "not found"})
                sub = parsed.path[len("/dictionary") :].strip("/")
                if sub in ("", "home"):
                    return self._json(200, _dict.home())
                if sub == "today":
                    return self._json(200, _dict.today(param("day") or ""))
                if sub == "suggest":
                    return self._json(200, _dict.suggest(param("q") or ""))
                if sub == "random":
                    langs = [x for x in (param("langs") or "").split(",") if x][:8]
                    return self._json(200, _dict.random_words(langs))
                if sub == "five":
                    # ZimiGames' Five Letters: a five-letter word of a
                    # Wiktionary for the day, or whether a guess is one.
                    name = param("zim") or ""
                    if param("define"):
                        got = _dict.define_five_letter_word(name, param("define"))
                        if got is None:
                            return self._json(404, {"error": "not found"})
                        return self._json(200, got)
                    if param("check"):
                        ok = _dict.is_five_letter_word(name, param("check"))
                        if ok is None:
                            return self._json(404, {"error": "not found"})
                        return self._json(200, {"ok": ok})
                    from zimi import wiki as _wiki

                    day = param("day") or ""
                    if day != "chance" and not _wiki.day_open(day):
                        return self._json(400, {"error": "day not open"})
                    got = _dict.five_letters(name, day)
                    if got is None:
                        return self._json(404, {"error": "not found"})
                    return self._json(200, got)
                if sub.startswith("voices/sample/"):
                    return self._voice_sample(unquote(sub[len("voices/sample/") :]))
                if sub in ("voices", "speak"):
                    return self._dictionary_voice(sub, param)
                if sub == "sample":
                    # Settings' Hear: a few words for its sample sentence.
                    return self._uncached(
                        lambda: self._json(200, _dict.sample_words(param("lang") or ""))
                    )
                if sub == "word":

                    def split(v):
                        return [x for x in (v or "").split(",") if x][:8]

                    return self._json(
                        200,
                        _dict.lookup(
                            param("w") or "",
                            langs=split(param("langs")),
                            names=split(param("names")),
                            every=param("tr") == "all",
                        ),
                    )
                return self._json(404, {"error": "not found"})
            elif parsed.path == "/exchange" or parsed.path.startswith("/exchange/"):
                # ZimiExchange: every Stack Exchange site in the library.
                from zimi import exchange as _ex

                sub = parsed.path[len("/exchange") :].strip("/")
                try:
                    pg = max(1, int(param("page", "1")))
                except (TypeError, ValueError):
                    pg = 1
                zim = param("zim")
                if sub in ("", "home"):
                    return self._json(200, _ex.home())
                if sub == "random":
                    got = _ex.random_question()
                    return (
                        self._json(200, got)
                        if got
                        else self._json(404, {"error": "no questions"})
                    )
                if (
                    not zim
                    or zim not in _srv.get_zim_files()
                    or not _srv.zim_allowed(zim)
                ):
                    return self._json(404, {"error": "not found"})
                if sub == "site":
                    return self._json(200, _ex.listing(zim, pg, param("tag")))
                if sub == "tags":
                    return self._json(200, {"tags": _ex.tags(zim)})
                if sub == "q":
                    got = _ex.question(zim, param("q"))
                    return (
                        self._json(200, got)
                        if got
                        else self._json(404, {"error": "not a question page"})
                    )
                return self._json(404, {"error": "not found"})
            elif parsed.path == "/tube/play":
                # ZimiTube's own player: the media behind one video's page.
                from zimi import tube as _tube

                zim, page = param("zim"), param("page")
                if (
                    not zim
                    or not page
                    or zim not in _srv.get_zim_files()
                    or not _srv.zim_allowed(zim)
                ):
                    return self._json(404, {"error": "not found"})
                out = _tube.playback(zim, page)
                if out is None:
                    return self._json(404, {"error": "no media on that page"})
                return self._json(200, out)
            elif parsed.path == "/tube":
                # Zimi Tube's feed: every video in the library, one list.
                from zimi import tube as _tube

                try:
                    # Every video in the library is the point; the page asks
                    # for all of it once and pages what it shows itself.
                    limit = max(1, min(int(param("limit", "60")), 20000))
                    offset = max(0, int(param("offset", "0")))
                except (TypeError, ValueError):
                    limit, offset = 60, 0
                t0 = time.time()
                out = _tube.feed(param("q"), limit=limit, offset=offset)
                _record_metric("/tube", time.time() - t0)
                return self._json(200, out)
            elif parsed.path == "/places":
                # Zimi Maps' one box: places on every installed map.
                q = param("q")
                if not q:
                    return self._json(400, {"error": "missing ?q= parameter"})
                t0 = time.time()
                groups = _srv.find_places(
                    q, near_at=_srv.parse_latlng(param("near_at"))
                )
                _record_metric("/places", time.time() - t0)
                return self._json(
                    200, {"groups": groups, "elapsed": round(time.time() - t0, 3)}
                )
            elif parsed.path == "/places/suggest":
                # A place being typed (near:Spri): the towns that start so.
                q = param("q")
                if not q:
                    return self._json(400, {"error": "missing ?q= parameter"})
                try:
                    limit = min(max(int(param("limit", "8")), 1), 12)
                except (TypeError, ValueError):
                    limit = 8
                t0 = time.time()
                places = _srv.suggest_places(q, limit=limit)
                _record_metric("/places/suggest", time.time() - t0)
                return self._json(
                    200, {"places": places, "elapsed": round(time.time() - t0, 4)}
                )
            elif parsed.path == "/map-for":
                # The maps of a point: the installed ones that hold it, or the ones worth downloading.
                from zimi import mapchoice

                at = _srv.parse_latlng(f"{param('lat')},{param('lng')}")
                if not at:
                    return self._json(
                        400, {"error": "missing ?lat= and ?lng= parameters"}
                    )
                return self._json(200, mapchoice.answer(_srv.list_zims(), at[0], at[1]))
            elif parsed.path == "/map-home":
                # Where a map opens when nobody has been on it yet.
                zim = param("zim")
                if (
                    not zim
                    or zim not in _srv.get_zim_files()
                    or not _srv.zim_allowed(zim)
                ):
                    return self._json(404, {"error": "not found"})
                view = _srv._map_home_view(zim)
                return self._json(200, view or {"error": "no place index"})
            elif parsed.path == "/random":
                zim = param("zim")  # optional: scope to specific ZIM
                if zim:
                    # A ZIM this request may not read is one it cannot see:
                    # the map branch below never reaches get_archive's own gate.
                    if zim not in _srv.get_zim_files() or not _srv.zim_allowed(zim):
                        return self._json(404, {"error": f"ZIM '{zim}' not found"})
                    # A map has no articles; its dice land on a place.
                    if _srv._is_map_zim(zim):
                        place = _srv._random_map_place(zim, notable=param("notable") == "1")
                        return self._json(200, place or {"error": "no places found"})
                    # The day's card from a wiki is Zimipedia's pick for
                    # that day, worked out once and kept (wiki.daily_card):
                    # the home page and Today show one word of the day.
                    if zim == "zimi_games":
                        # Zimi's own games: the game of the day, the one the
                        # shelf shows (gamelinks.game_of_day); without a day,
                        # a game from the shelf, never one of the ZIM's pages
                        # that is not a game (about, a stylesheet, a script).
                        from zimi import gamelinks

                        card = (
                            gamelinks.day_card(param("day"), param("lang"))
                            if param("day")
                            else gamelinks.random_card(
                                param("not"), served=True, lang=param("lang")
                            )
                        )
                        # Never an entry that is not a game: no card is an error, not a draw from the whole ZIM.
                        return (
                            self._json(200, card)
                            if card
                            else self._json(404, {"error": "no games"})
                        )
                    if param("day"):
                        from zimi import wiki as _wiki

                        card = _wiki.daily_card(zim, param("day"))
                        if card:
                            _wiki.say_card_ahead(card)
                            return self._json(200, card)
                    pick_names = [zim]
                else:
                    # Maps are left out: their entries are tiles, and the
                    # dice would come up "no articles found".
                    eligible = [
                        z
                        for z in (_srv._zim_list_cache or [])
                        if isinstance(z.get("entries"), int)
                        and z["entries"] > 100
                        and z.get("kind") != "map"
                        and _srv.zim_allowed(z["name"])
                    ]
                    if not eligible:
                        return self._json(200, {"error": "no ZIMs available"})
                    # One unlucky ZIM (unopenable archive, all picks non-HTML)
                    # must not turn the dice into a no-op — try a few.
                    pick_names = [
                        z["name"]
                        for z in _random.sample(eligible, min(3, len(eligible)))
                    ]
                want_thumb = param("thumb") == "1"
                require_thumb = param("require_thumb") == "1"
                date_param = param("date")  # MMDD format
                seed_param = param("seed")  # For deterministic daily picks
                t0 = time.time()
                best_result = None
                best_preview = None
                archive = None
                pick_name = pick_names[0]
                is_wiktionary = is_gutenberg = is_wikiquote = False
                for pick_name in pick_names:
                    is_wiktionary = "wiktionary" in pick_name.lower()
                    is_gutenberg = "gutenberg" in pick_name.lower()
                    is_wikipedia = "wikipedia" in pick_name.lower()
                    is_wikiquote = "wikiquote" in pick_name.lower()
                    max_tries = (
                        50
                        if is_wiktionary
                        else (
                            30
                            if (is_gutenberg or is_wikiquote)
                            else (
                                5
                                if (require_thumb or (is_wikipedia and date_param))
                                else 1
                            )
                        )
                    )
                    with _srv._zim_lock:
                        archive = _srv.get_archive(pick_name)
                    if archive is None:
                        continue
                    rng = None
                    if seed_param:
                        seed_val = int(
                            hashlib.md5((pick_name + seed_param).encode()).hexdigest()[
                                :8
                            ],
                            16,
                        )
                        rng = _random.Random(seed_val)
                    # ONE attempt per lock acquisition, and stop as soon as a
                    # pick is good enough.
                    #
                    # This used to hold _zim_lock across the whole loop and run
                    # every attempt regardless — so a Wiktionary card read 50
                    # random articles, extracted 50 previews, and held the
                    # global libzim lock for all of it, even when the first pick
                    # was perfect. The lock is the one every search and every
                    # article read needs, and Discover fires one of these per
                    # card in parallel, which is why the whole site stopped
                    # while the strip filled in (Eric, 2026-09-11: "the whole
                    # site is held up while it's loading the discover stuff").
                    #
                    # libzim needs the lock around each READ, not across a
                    # sequence of them; holding it for the sequence was a
                    # throughput trade that cost fairness. Judging each pick as
                    # it arrives also means the usual case reads once.
                    for _try in range(max_tries):
                        with _srv._zim_lock:
                            result = None
                            if date_param and len(date_param) == 4 and _try == 0:
                                result = _srv._get_dated_entry(
                                    archive, pick_name, date_param, rng=rng
                                )
                            if not result:
                                result = _srv.random_entry(archive, rng=rng)
                            preview = None
                            if result and want_thumb:
                                preview = _srv._extract_preview(
                                    archive, pick_name, result["path"]
                                )
                        if not result:
                            continue
                        if (
                            _random_pick_verdict(
                                result,
                                preview,
                                is_gutenberg=is_gutenberg,
                                is_wiktionary=is_wiktionary,
                                is_wikiquote=is_wikiquote,
                                require_thumb=require_thumb,
                            )
                            == "accept"
                        ):
                            best_result = result
                            best_preview = preview
                            break
                        if best_result is None:
                            best_result = result
                            best_preview = preview
                    if best_result is not None:
                        break
                if not best_result:
                    return self._json(200, {"error": "no articles found"})
                dt = time.time() - t0
                chosen = {
                    "zim": pick_name,
                    "path": best_result["path"],
                    "title": best_result["title"],
                }
                # On-this-day: carry the date-anchored event context to the card
                # so it can show "July 27, 1777 — <event>" even when the target
                # article never restates the date.
                if best_result.get("event_year"):
                    chosen["event_year"] = best_result["event_year"]
                if best_result.get("event_text"):
                    chosen["event_text"] = best_result["event_text"]
                if best_preview:
                    # Use extracted title if the entry title looks like a slug
                    if best_preview.get("title"):
                        chosen["title"] = best_preview["title"]
                    if best_preview["thumbnail"]:
                        chosen["thumbnail"] = best_preview["thumbnail"]
                    if best_preview["blurb"]:
                        chosen["blurb"] = best_preview["blurb"]
                    if best_preview.get("attribution"):
                        chosen["attribution"] = best_preview["attribution"]
                    if best_preview.get("speaker"):
                        chosen["speaker"] = best_preview["speaker"]
                    if best_preview.get("author"):
                        chosen["author"] = best_preview["author"]
                    if best_preview.get("part_of_speech"):
                        chosen["part_of_speech"] = best_preview["part_of_speech"]
                # The language the card's Say speaks: the same the server
                # assigns the word on a Wiktionary/Wikiquote (the ISO 639-1
                # code its Language metadata names), so the card need not
                # guess it from the file name.
                if is_wiktionary or is_wikiquote:
                    chosen["lang"] = _srv.zim_lang1(_srv.zim_record(pick_name))
                # XKCD date lookup from archive page (available for clients that want it)
                # Must hold _zim_lock — _xkcd_date_lookup reads ZIM entries via libzim C API
                if "xkcd" in pick_name.lower() and param("with_date") == "1":
                    with _srv._zim_lock:
                        xkcd_date = _srv._xkcd_date_lookup(archive, best_result["path"])
                    if xkcd_date:
                        chosen["date"] = xkcd_date
                _record_metric("/random", dt)
                log.info(
                    "random zim=%s title=%s %.1fs",
                    loggable(pick_name),
                    loggable(repr(best_result["title"])),
                    dt,
                )
                return self._json(200, chosen)

            elif parsed.path == "/resolve":
                # Cross-ZIM URL resolution: given an external URL, find matching ZIM + path
                # Also serves the domain map when ?domains=1 is set
                if param("domains") == "1":
                    return self._json(200, _srv._domain_zim_map)
                url_param = param("url")
                if not url_param:
                    return self._json(400, {"error": "missing ?url= parameter"})
                with _srv._zim_lock:
                    result = _srv._resolve_url_to_zim(url_param)
                if result:
                    # Track cross-ZIM reference if source ZIM provided
                    from_zim = param("from")
                    if from_zim and from_zim != result["zim"]:
                        key = (from_zim, result["zim"])
                        with _srv._xzim_refs_lock:
                            _srv._xzim_refs[key] = _srv._xzim_refs.get(key, 0) + 1
                    return self._json(200, {"found": True, **result})
                return self._json(200, {"found": False})

            elif parsed.path.startswith("/manage/"):
                return handle_manage_get(self, parsed, params)

            elif parsed.path.startswith("/catalog-icon/"):
                return self._serve_catalog_icon(parsed.path[14:])

            elif parsed.path.startswith("/static/"):
                return self._serve_static(parsed.path[8:])  # strip "/static/"

            elif parsed.path in ("/favicon.ico", "/favicon.png", "/favicon-64.png"):
                return self._serve_favicon(parsed.path)

            elif parsed.path == "/apple-touch-icon.png":
                return self._serve_apple_touch_icon()

            elif parsed.path == "/viewer":
                return self._uncached(lambda: self._html(200, _VIEWER_PAGE))

            elif parsed.path == "/":
                return self._serve_index()

            elif parsed.path in ("/catalog/search", "/catalog/v2/entries"):
                # This library as a Kiwix-shaped OPDS feed, for another Zimi
                # nearby to list and pull from. Same gate as /dl/.
                return self._serve_nearby_catalog(parsed.query)

            elif parsed.path.startswith("/torrent/"):
                # The held .torrent of a shared file, next to /dl/. Same gate.
                return self._serve_nearby_torrent(unquote(parsed.path[9:]))

            elif parsed.path.startswith("/dl/"):
                # /dl/<zim_name_or_file> — serve the whole raw .zim file to a
                # LAN peer over HTTP+Range. This is the peer-to-peer sharing
                # transport: another Zimi instance pulls a ZIM directly from
                # us, no internet/Kiwix needed. Gated to private clients by
                # default (see _serve_zim_file).
                _dl_q = parse_qs(parsed.query or "")
                return self._serve_zim_file(
                    unquote(parsed.path[4:]),
                    ticket=(_dl_q.get("t") or [""])[0],
                )

            elif parsed.path.startswith("/keep/"):
                # /keep/<zim> — the raw .zim for the phone's own private
                # storage (keep.js), by HTTP Range so a pull resumes. Same
                # bytes as /dl/, a different door: /dl/ is LAN peer sharing
                # (private clients, the sharing switch); this one is for a
                # person signed in over any network (see _keep_allowed).
                return self._serve_zim_file(unquote(parsed.path[6:]), keep=True)

            elif parsed.path.startswith("/w/"):
                # /w/<zim_name>/<entry_path> — serve raw ZIM content
                rest = parsed.path[3:]  # strip "/w/"
                slash = rest.find("/")
                if slash == -1:
                    zim_name, entry_path = unquote(rest), ""
                else:
                    zim_name = unquote(rest[:slash])
                    entry_path = unquote(rest[slash + 1 :])
                # Top-level browser navigation (reload/bookmark) → serve SPA shell
                # so client-side router can handle the deep link.
                # ?raw=1 bypasses SPA shell (used for PDF new-tab opening).
                # ?view=1 forces SPA shell (used in pushState URLs for PDFs so CDN
                # caching of the raw PDF doesn't break reload).
                qs = parse_qs(parsed.query)
                is_raw = "raw" in qs
                is_view = "view" in qs
                fetch_dest = self.headers.get("Sec-Fetch-Dest", "")
                if is_view or (
                    (fetch_dest == "document" or not entry_path)
                    and not is_raw
                    and not entry_path.lower().endswith(".epub")
                ):
                    return self._serve_index(vary="Sec-Fetch-Dest")
                # Track iframe article loads + passively cache Q-ID
                if fetch_dest == "iframe":
                    _record_usage("iframe", zim_name)
                    # Background Q-ID extraction builds the cache over time
                    if entry_path and _srv._qid_passive_cache:
                        import threading

                        threading.Thread(
                            target=_srv._qid_passive_extract,
                            args=(zim_name, entry_path),
                            daemon=True,
                        ).start()
                return self._serve_zim_content(zim_name, entry_path)

            else:
                return self._json(
                    404,
                    {
                        "error": "not found",
                        "endpoints": [
                            "/search",
                            "/read",
                            "/chunks",
                            "/entries",
                            "/bestanswer",
                            "/suggest",
                            "/list",
                            "/zim-info",
                            "/catalog",
                            "/health",
                            "/metrics",
                            "/w/",
                        ],
                    },
                )

        except Exception as e:
            return self._dispatch_error(e)

    def do_POST(self):
        parsed = urlparse(self.path)
        _sso.clear_request_cache(self)
        if self._cross_site_block():
            return
        if self._sso_block():
            return
        _srv.set_request_allow(_users.request_allow(self))
        if self._setup_gate_block(parsed):
            return
        try:
            if self._private_access_block(parsed):
                return
        except Exception:
            self._json(401, {"error": "authentication required"})
            return
        try:
            content_len = int(self.headers.get("Content-Length", "0"))
            # Backup import + per-user data save legitimately run large (a full
            # server bundle carries users/history/every per-user blob); every
            # other endpoint stays under the tight default cap.
            if parsed.path in ("/manage/backup", "/userdata", "/userdata/games"):
                body_cap = _srv.MAX_BACKUP_BODY
            elif parsed.path == "/almanac/pdf":
                from zimi import almanacpdf as _apdf

                body_cap = _apdf.MAX_PRINT_BYTES
            else:
                body_cap = _srv.MAX_POST_BODY
            if content_len > body_cap:
                return self._json(
                    413,
                    {"error": f"Request body too large (max {body_cap} bytes)"},
                )
            body = self.rfile.read(content_len) if content_len > 0 else b"{}"
            try:
                data = json.loads(body)
            except json.JSONDecodeError:
                data = {}

            if parsed.path.startswith("/manage/"):
                return handle_manage_post(self, parsed, data)

            if parsed.path == "/debuglog":
                return self._handle_debuglog_post(data)

            if parsed.path == "/games/start-error":
                _log_games_start(data)
                return self._json(200, {"ok": True})

            if parsed.path == "/dictionary/voices/warm":
                # The Dictionary opening: load the voices its languages
                # use now, not on the first tap. Downloads nothing.
                if "dictionary" not in _srv.apps_shown():
                    return self._json(404, {"error": "not found"})
                from zimi import voices as _voices

                langs = data.get("langs") if isinstance(data, dict) else None
                if not isinstance(langs, list):
                    return self._json(400, {"error": "'langs' must be a list"})
                words = data.get("words") or []
                engine = data.get("engine")
                if engine is not None and engine not in _voices.ENGINES:
                    return self._json(400, {"error": "unknown engine"})
                return self._json(
                    200,
                    {
                        "warming": _voices.warm(langs, engine),
                        "saying": (
                            _voices.presay(words) if isinstance(words, list) else 0
                        ),
                    },
                )

            if parsed.path == "/login":
                retry_after = _check_rate_limit(
                    self._client_ip(),
                    limit=RATE_LIMIT_LOGIN,
                    buckets=_rate_buckets_login,
                )
                if retry_after > 0:
                    return self._json_rate_limited(retry_after)
                return self._handle_login(data)

            if parsed.path == "/logout":
                return self._handle_logout()

            if parsed.path == "/me/prefs":
                name = _users.resolve_request_user(self)
                if not name:
                    return self._json(401, {"error": "sign in required"})
                blob = _users.load_user_data(name)
                prefs = (
                    blob.get("preferences")
                    if isinstance(blob.get("preferences"), dict)
                    else {}
                )
                if "apps" in data:
                    # True, False, or the names of the apps to keep.
                    prefs["apps"] = _srv._apps_setting(
                        _srv._apps_value(data.get("apps"), _srv.APPS_ALL)
                        or frozenset(),
                        _srv.APPS_ALL,
                    )
                # Only the preferences go back: the rest of the blob (the saved
                # store another device may be syncing this moment) stays as kept.
                ok, err, _ = _users.sync_user_data(name, {"preferences": prefs})
                if not ok:
                    return self._json(400, {"error": err})
                return self._json(200, _prefs_reply(prefs))
            if parsed.path == "/userdata":
                return self._handle_userdata_post(data)
            if parsed.path == "/userdata/settings":
                return self._handle_settings_post(data)
            if parsed.path == "/userdata/games":
                return self._handle_games_post(data)
            if parsed.path == "/account/display":
                return self._handle_display_post(data)

            if parsed.path == "/resolve":
                retry_after = self._api_retry_after()
                if retry_after > 0:
                    return self._json_rate_limited(retry_after)
                # Batch cross-ZIM URL resolution: POST {"urls": [...]} → {"results": {...}}
                urls = data.get("urls", [])
                if not isinstance(urls, list) or len(urls) > 100:
                    return self._json(400, {"error": "'urls' must be a list (max 100)"})
                results = {}
                for url_str in urls:
                    if not isinstance(url_str, str):
                        continue
                    with _srv._zim_lock:
                        resolved = _srv._resolve_url_to_zim(url_str)
                    if resolved:
                        results[url_str] = {
                            "found": True,
                            "zim": resolved["zim"],
                            "path": resolved["path"],
                        }
                    else:
                        results[url_str] = {"found": False}
                return self._json(200, {"results": results})

            elif parsed.path == "/almanac-links":
                # Batch Q-ID resolution (closed set) — same public, rate-limited
                # read as /suggest; the almanac POSTs its full ~250-Q-ID set.
                retry_after = _check_rate_limit(
                    self._rate_subject()[0],
                    limit=RATE_LIMIT_ALMANAC,
                    buckets=_rate_buckets_almanac,
                )
                if retry_after > 0:
                    return self._json_rate_limited(retry_after)
                return _almanac_links_response(
                    self,
                    data.get("qids", []),
                    data.get("langs"),
                    data.get("titles"),
                )

            elif parsed.path == "/almanac/pdf":
                retry_after = self._api_retry_after()
                if retry_after > 0:
                    return self._json_rate_limited(retry_after)
                return _almanac_pdf_post(self, data)

            elif parsed.path == "/collections":
                # Auth: only enforce password when manage mode is on (collections are
                # user-facing features that work without manage mode enabled)
                challenge = _manage_auth_challenge(self) if _srv.ZIMI_MANAGE else None
                if challenge:
                    return self._json(*challenge)
                name = data.get("name", "").strip()[:64]
                label = data.get("label", "").strip()[:128]
                # Auto-generate name from label if not provided
                if not name and label:
                    name = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:64]
                if not name:
                    return self._json(400, {"error": "missing 'name' or 'label' field"})
                if not label:
                    label = name
                zim_list = data.get("zims", [])
                if not isinstance(zim_list, list) or len(zim_list) > 200:
                    return self._json(
                        400, {"error": "'zims' must be a list (max 200 items)"}
                    )
                with _srv._collections_lock:
                    cdata = _srv._load_collections()
                    cdata["collections"][name] = {
                        "label": label or name,
                        "zims": zim_list,
                    }
                    _srv._save_collections(cdata)
                return self._json(200, {"status": "ok", "collection": name})

            elif parsed.path == "/favorites":
                # Auth: same as collections — only when manage mode is on
                challenge = _manage_auth_challenge(self) if _srv.ZIMI_MANAGE else None
                if challenge:
                    return self._json(*challenge)
                zim_name = data.get("zim", "").strip()
                if not zim_name:
                    return self._json(400, {"error": "missing 'zim' field"})
                if zim_name not in _srv.get_zim_files():
                    return self._json(400, {"error": f"ZIM '{zim_name}' not found"})
                with _srv._collections_lock:
                    cdata = _srv._load_collections()
                    favs = cdata.get("favorites", [])
                    if zim_name in favs:
                        favs.remove(zim_name)
                        action = "removed"
                    elif len(favs) >= 100:
                        return self._json(
                            400, {"error": "Favorites list is full (max 100)"}
                        )
                    else:
                        favs.append(zim_name)
                        action = "added"
                    cdata["favorites"] = favs
                    _srv._save_collections(cdata)
                return self._json(
                    200,
                    {
                        "status": action,
                        "zim": zim_name,
                        "favorites": cdata["favorites"],
                    },
                )

            else:
                return self._json(404, {"error": "not found"})

        except Exception as e:
            return self._dispatch_error(e)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        _sso.clear_request_cache(self)
        if self._cross_site_block():
            return
        if self._sso_block():
            return
        if self._setup_gate_block(parsed):
            return
        # Rate limit write endpoints
        retry_after = self._api_retry_after()
        if retry_after > 0:
            return self._json_rate_limited(retry_after)
        try:
            if parsed.path == "/collections":
                name = params.get("name", [None])[0]
                if not name:
                    return self._json(400, {"error": "missing ?name= parameter"})
                challenge = _manage_auth_challenge(self) if _srv.ZIMI_MANAGE else None
                if challenge:
                    return self._json(*challenge)
                with _srv._collections_lock:
                    cdata = _srv._load_collections()
                    if name not in cdata.get("collections", {}):
                        return self._json(
                            404, {"error": f"Collection '{name}' not found"}
                        )
                    del cdata["collections"][name]
                    _srv._save_collections(cdata)
                return self._json(200, {"status": "deleted", "collection": name})
            else:
                return self._json(404, {"error": "not found"})
        except Exception as e:
            return self._dispatch_error(e)

    # The three pictures a ZIM serves out of its metadata, and how long a
    # browser may reuse one without asking again.
    #
    # These used to be `max-age=0, must-revalidate` with an ETag over the
    # CONTENT, which is correct and ruinously expensive: every render of the
    # library asked about every icon, and answering the ask meant opening the
    # archive and hashing the illustration — under the global libzim lock, which
    # is the same lock every search and every article read needs. Seventy-four
    # sources on the home screen is seventy-four locked reads, on every sort,
    # every view toggle, every time the page came back. Eric, 2026-09-11: "icons
    # disappear and redownload when i toggle compact or full", and "the whole
    # site is held up".
    #
    # So the tag is the FILE's identity rather than a digest of its bytes —
    # replacing a ZIM or re-capturing over the same name changes the mtime and
    # almost always the size — and it is computed from the list cache, so a
    # revalidation is answered before the lock is taken. The short freshness
    # window means a re-render does not ask at all. It is the reason this is
    # not `immutable`: a ZIM's bytes CAN change at the same URL, and a week of
    # the wrong picture is what the previous version of this cost.
    PICTURE_PATHS = ("-/icon", "-/shot-live", "-/shot-zim")
    PICTURE_MAX_AGE = 30

    def _picture_etag(self, zim_name, entry_path):
        """The tag for a metadata picture, or "" when the file is unknown."""
        sig = _srv.zim_signature(zim_name)
        if not sig:
            return ""
        return header_value(
            '"%s-%s-%s"' % (entry_path.rsplit("/", 1)[-1], int(sig[0]), sig[1])
        )

    def _picture_not_modified(self, etag):
        self.send_response(304)
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", self._picture_cache_control())
        self.end_headers()

    def _picture_cache_control(self):
        return "public, max-age=%d, must-revalidate" % self.PICTURE_MAX_AGE

    def _serve_zim_metadata_image(self, zim_name, archive, key, entry_path):
        """Serve a JPEG held under a metadata key.

        The same contract the illustration gets, and for the same reason: the
        tag is the CONTENT's digest and the response revalidates, so replacing
        a ZIM or re-running a capture cannot leave a stale picture on screen in
        the one browser that asked first."""
        # No lock here: the /w/ dispatcher holds _zim_lock across this call,
        # exactly as it does for _serve_zim_icon, and the lock is not
        # reentrant. Taking it again would block this thread on itself — the
        # first request for a picture would have hung the server.
        try:
            data = bytes(archive.get_metadata(key))
        except Exception:
            data = b""
        if not data:
            # A miss is never remembered: a ZIM re-captured with a browser
            # gains these, and must not stay pictureless in that browser.
            self.send_response(404)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        etag = self._picture_etag(zim_name, entry_path) or (
            '"shot-%s"' % hashlib.sha256(data).hexdigest()[:16]
        )
        if self.headers.get("If-None-Match") == etag:
            return self._picture_not_modified(etag)
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", self._picture_cache_control())
        self.end_headers()
        self.wfile.write(data)

    def _serve_zim_icon(self, zim_name, archive):
        """Serve the ZIM's icon as a PNG (server.illustration_png).

        A ZIM NAME is not a version. This used to tag the response
        ``"icon-<name>"`` and mark it ``immutable`` for a week — a promise that
        the bytes behind this URL can never change. They can: replacing a ZIM
        with a newer build, or re-running a capture that writes the same
        filename, puts different content at the same address. `immutable` tells
        the browser not even to ASK, so the old icon (or a remembered miss)
        stayed on screen for seven days, in that browser only. Eric made a ZIM
        and its icon was missing in the window he made it from and present in a
        private one — which is a cache report, not an icon report.

        So the tag is the CONTENT's, and the response is revalidated. The
        digest costs a hash of a couple of kilobytes on a cache miss; the
        revalidation costs a 304 with no body. Neither is worth a week of
        showing the wrong picture."""
        # The 48x48, or the nearest size the book has: the library's has_icon
        # is set for any illustration, so every book it promises an icon for
        # gets one here.
        icon_data = _srv.illustration_png(archive)
        if not icon_data:
            log.debug("no illustration in %s", loggable(zim_name))
            # And a MISS is never remembered. A ZIM that gains an illustration
            # — rebuilt, replaced, re-captured — must not stay iconless in the
            # one browser that happened to ask a moment too early.
            self.send_response(404)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        etag = self._picture_etag(zim_name, "-/icon") or (
            '"icon-%s"' % hashlib.sha256(icon_data).hexdigest()[:16]
        )
        if self.headers.get("If-None-Match") == etag:
            return self._picture_not_modified(etag)
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Cache-Control", self._picture_cache_control())
        self.send_header("ETag", etag)
        self.send_header("Content-Length", str(len(icon_data)))
        self.end_headers()
        self.wfile.write(icon_data)

    @staticmethod
    def _attachment(filename):
        """A Content-Disposition value for a file whose name is its own.

        A header is Latin-1. An EPUB inside an Arabic or Russian ZIM, or a
        ZIM `zimi create` named after a page that was not in English, has a
        name that is not, and writing it raised inside the stdlib: the
        download died as a server error (the same fault as the redirects in
        issue #86). RFC 6266 is how a name that is not Latin-1 is carried:
        an ASCII fallback for anything old, and filename* for everyone else.
        """
        ascii_name = (
            filename.encode("ascii", "replace").decode("ascii").replace('"', "_")
        )
        value = 'attachment; filename="%s"' % ascii_name
        if filename != ascii_name:
            value += "; filename*=UTF-8''%s" % quote(filename, safe="")
        return header_value(value)

    @staticmethod
    def _w_location(zim_name, entry_path, fragment=""):
        """The /w/ address a redirect sends the reader to.

        Percent-encoded, name, path and fragment alike: a header is Latin-1
        and a ZIM's paths and section names are whatever language the ZIM
        is in (issue #86).
        """
        location = "/w/%s/%s" % (_srv.url_quote(zim_name), quote(entry_path, safe="/"))
        if fragment:
            location += "#" + quote(fragment, safe="")
        return header_value(location)

    def _wants_html_document(self):
        """Whether THIS request is a page being opened, rather than a
        subresource being fetched by one.

        The distinction decides whether a miss may be answered with a human
        page: an HTML body handed to a `<script src>` is a syntax error and one
        handed to a `fetch()` is garbage, so only navigations get prose.

        ``Sec-Fetch-Dest`` names a subresource reliably and a NAVIGATION only
        sometimes, which is why Accept is consulted rather than ignored: when
        Zimi's service worker forwards the reader iframe's navigation, Chrome
        stamps the forwarded request ``Sec-Fetch-Dest: empty`` — measured, and
        the whole reason this is not a one-line header check. Accept survives
        that trip intact, and a navigation's Accept (``text/html,...``) is
        nothing like a script's (``*/*``) or an image's."""
        dest = (self.headers.get("Sec-Fetch-Dest") or "").lower()
        if dest in ("document", "iframe", "frame", "embed", "object"):
            return True
        # Anything else NAMED is a subresource and settles it. "empty" is the
        # one value that decides nothing: it covers both fetch()/XHR and a
        # service-worker-forwarded page load.
        if dest and dest != "empty":
            return False
        return "text/html" in (self.headers.get("Accept") or "").lower()

    def _send_uncaptured_page(self, zim_name, entry_path, url=None):
        """The page shown for a link into an entry this archive does not hold.

        A missing entry on a page the reader tried to OPEN is not a broken link
        — it is a page of a real website that this capture did not reach, and
        the reader knows both facts: which URL it was, and that the live one
        still exists. Saying that is strictly better than the JSON 404 a person
        used to get, which read like a server fault and named a path nobody
        recognised as an address (Eric hit exactly this clicking a link in a
        captured CNN page).

        ``url`` is the live address to offer. For a URL-mirror ZIM (warc2zim /
        alive) the entry path IS the URL minus its scheme, so it is derived here
        when the caller passes None. A single-page/site capture passes the URL
        it reconstructed from the ZIM's Source origin.

        Answered 200 because the interstitial IS the answer to the request —
        the entry is genuinely absent, and a browser handed a 4xx renders its
        own error chrome around the explanation or replaces it outright."""
        # https is the assumption, and the honest one: a site served over plain
        # http in 2026 redirects to https anyway, and the reader can see the
        # address it is being offered before choosing to follow it.
        if not url:
            url = "https://" + entry_path.lstrip("/")

        # Text is escaped as text and the one attribute as an attribute: an
        # entry path came off the web, and it is being shown to somebody.
        def _text(value):
            return escape(value, quote=False)

        body = _UNCAPTURED_PAGE.format(
            url_attr=escape(url, quote=True),
            url_text=_text(url),
            zim=_text(zim_name),
            lang_key=_UI_LANG_KEY,
            theme_key=_APP_THEME_KEY,
            title=_text(_UNCAPTURED_STRINGS["uncaptured_title"]),
            body=_text(_UNCAPTURED_STRINGS["uncaptured_body"]),
            url_label=_text(_UNCAPTURED_STRINGS["uncaptured_url_label"]),
            open_label=_text(_UNCAPTURED_STRINGS["uncaptured_open"]),
            back_label=_text(_UNCAPTURED_STRINGS["uncaptured_back"]),
            title_key="uncaptured_title",
            body_key="uncaptured_body",
            url_label_key="uncaptured_url_label",
            open_key="uncaptured_open",
        )
        return self._send(
            200,
            body.encode("utf-8"),
            "text/html; charset=utf-8",
            cache="no-store",
        )

    def _send_zim_gone_page(self, zim_name):
        """The page for a document request against a ZIM that is not
        installed. Reuses the uncaptured page's shell (same styles, same
        localStorage theme/language pickup) with its own three strings and a
        single action: back to the library, top-level so it escapes the
        reader iframe."""

        def _text(value):
            return escape(value, quote=False)

        body = _UNCAPTURED_PAGE.format(
            url_attr="/",
            url_text=_text(zim_name),
            zim=_text(zim_name),
            lang_key=_UI_LANG_KEY,
            theme_key=_APP_THEME_KEY,
            title=_text(_GONE_STRINGS["zim_gone_title"]),
            body=_text(_GONE_STRINGS["zim_gone_body"]),
            url_label=_text(_GONE_STRINGS["zim_gone_source"]),
            open_label=_text(_GONE_STRINGS["zim_gone_home"]),
            back_label=_text(_UNCAPTURED_STRINGS["uncaptured_back"]),
            # Its own keys: with the uncaptured page's, every language but
            # English replaced this page's words with "This page wasn't
            # captured".
            title_key="zim_gone_title",
            body_key="zim_gone_body",
            url_label_key="zim_gone_source",
            open_key="zim_gone_home",
        ).replace('target="_blank"', 'target="_top"')
        return self._send(
            200,
            body.encode("utf-8"),
            "text/html; charset=utf-8",
            cache="no-store",
        )

    def _send_entry_missing_page(self, zim_name, entry_path):
        """The page for a link, in an ordinary ZIM, to an article it does not
        hold: says so, names the article, and offers a search of the whole
        library for it (another installed ZIM may have it). Top-level, so the
        search opens in Zimi rather than inside the reader frame."""

        def _text(value):
            return escape(value, quote=False)

        title = (
            unquote(entry_path.rsplit("/", 1)[-1]).replace("_", " ").strip()
            or entry_path
        )
        body = _UNCAPTURED_PAGE.format(
            url_attr=escape("/?q=" + quote(title), quote=True),
            url_text=_text(title),
            zim=_text(zim_name),
            lang_key=_UI_LANG_KEY,
            theme_key=_APP_THEME_KEY,
            title=_text(_MISSING_ENTRY_STRINGS["entry_missing_title"]),
            body=_text(_MISSING_ENTRY_STRINGS["entry_missing_body"]),
            url_label=_text(_UNCAPTURED_STRINGS["uncaptured_url_label"]),
            open_label=_text(_MISSING_ENTRY_STRINGS["entry_missing_search"]),
            back_label=_text(_UNCAPTURED_STRINGS["uncaptured_back"]),
            title_key="entry_missing_title",
            body_key="entry_missing_body",
            url_label_key="uncaptured_url_label",
            open_key="entry_missing_search",
        ).replace('target="_blank"', 'target="_top"')
        return self._send(
            200, body.encode("utf-8"), "text/html; charset=utf-8", cache="no-store"
        )

    def _windows(self, total_size):
        """``(range_start, range_end, stream_whole, window)`` for an entry
        sent in pieces (a video, or a big uncompressed file).

        Every served window is capped at MAX_SERVE_BYTES, whether or not the
        client asked for one. An entry fetched without a Range (curl, <a
        download>, a chat app's link fetcher) used to be copied WHOLE into a
        bytes object under _zim_lock: an OOM kill on a small box. A
        satisfiable range is clamped to one window (bytes=0- is a request for
        the whole item through the ranged door). No Range, or one too
        malformed to honour, gets the whole item, written window by window
        (stream_whole): answering the first window as a 206 was right for a
        player and a silent truncation for curl -O, wget or <a download>,
        which saved 8 MB of a 30 MB video with no error anywhere."""
        window = min(_srv.STREAM_WINDOW_BYTES, _srv.MAX_SERVE_BYTES)
        start, end = self._parse_range(self.headers.get("Range"), total_size)
        if start is None or end is None:
            return None, None, total_size > window, window
        return start, min(end, start + window - 1), False, window

    def _run_or_refuse(self, zim_name, item, total_size):
        """``(path, offset)`` of an entry over the cap that is one
        uncompressed run in its book (zimblob), to send in pieces; else the
        413 is sent, with its true reason, and the offset is None."""
        path = _srv.get_zim_files().get(zim_name, "")
        at, why = _zimblob.find(path, getattr(item, "_index", None), total_size)
        if at is None:
            self._send_entry_too_large(total_size, why)
        return path, at

    def _send_entry_too_large(self, total_size, why=_zimblob.COMPRESSED):
        """413 for an entry over the cap Zimi will not load whole, said in
        words for a person opening it: stored compressed (libzim can only
        hand it over all at once), or not laid out as one run of bytes."""
        self.send_response(413)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        size, cap = total_size // (1024 * 1024), _srv.MAX_SERVE_BYTES // (1024 * 1024)
        if why == _zimblob.COMPRESSED:
            text = (
                f"This file is too large to send: {size} MB, stored compressed inside its ZIM. "
                f"Zimi would have to load all of it into memory first, so it sends compressed "
                f"files up to {cap} MB."
            )
        else:
            text = (
                f"This file is too large to send: {size} MB, and Zimi could not find it as one "
                f"run of bytes in its ZIM to send in pieces. It sends such files up to {cap} MB."
            )
        msg = text.encode()
        self.send_header("Content-Length", str(len(msg)))
        self.end_headers()
        self.wfile.write(msg)

    def _serve_epub_part(self, zim_name, entry_path):
        """``/w/<zim>/<book>.epub/`` (the book's chapters as one page, which
        the reader opens like any book) and ``/w/<zim>/<book>.epub/<file>``
        (a picture or a stylesheet inside it), from zimi.epub; and
        ``/w/<zim>/_zimi_book_/<root>``, a book whose chapters are pages of
        the ZIM, as one page (zimi.bookpages). False when the path is
        neither, for the ordinary lookup."""
        from zimi import epub as _epub

        got = _epub.respond(zim_name, entry_path)
        if got is None:
            got = _bookpages.respond(zim_name, entry_path)
        if got is None:
            return False
        mimetype, content = got
        if content is None:
            self._json(404, {"error": "not in this book"})
            return True
        self.send_response(200)
        self.send_header("Content-Type", mimetype)
        self.send_header("Cache-Control", f"private, max-age={ZIM_CONTENT_MAX_AGE}")
        self.send_header("Vary", "Sec-Fetch-Dest")
        # On every answer, not only the page: an SVG inside the book, opened
        # on its own, is a document too. No script of the book runs; the
        # reader drives the page from the shell.
        self.send_header("Content-Security-Policy", _epub.CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        content = self._maybe_gzip(content, mimetype)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)
        return True

    def _serve_zim_content(self, zim_name, entry_path, *, a11y=True):
        """Serve raw ZIM content with correct MIME type for the /w/ endpoint.

        Manages _zim_lock internally — holds lock only during libzim reads,
        releases before writing to the socket (important for large video streams).

        HTML responses pass through the accessibility rewriter (zimi.a11y):
        alt="" on images that have none, the title marked as the heading when
        there is no <h1>, and <html lang> from the ZIM's language metadata.
        None of it changes how the page looks, so it is always on.
        """
        # Before the lock: a picture whose file has not changed is answered
        # from the browser's own copy, without opening the archive at all. This
        # is the difference between a library re-render costing one empty reply
        # per source and costing one locked archive read per source.
        if entry_path in self.PICTURE_PATHS:
            etag = self._picture_etag(zim_name, entry_path)
            if etag and self.headers.get("If-None-Match") == etag:
                return self._picture_not_modified(etag)

        # Inside an EPUB: the book as one page to read, or a file of it. A
        # book whose chapters are pages (zimi.bookpages): them as one page.
        if (
            ".epub/" in entry_path.lower() or entry_path.startswith(_bookpages.PREFIX)
        ) and self._serve_epub_part(zim_name, entry_path):
            return

        # Phase 1: Read from ZIM under lock
        with _srv._zim_lock:
            archive = _srv.get_archive(zim_name)
            if archive is None:
                # A topic build's nopic/mini once had a name of its own
                # (wikipedia_en_medicine_nopic); since both flavors share one
                # name, a bookmark or link to the old one moves to the new.
                current = re.sub(r"_(?:nopic|mini)$", "", zim_name)
                if current != zim_name and current in _srv.get_zim_files():
                    moved = "/w/%s/%s" % (
                        _srv.url_quote(current),
                        quote(entry_path, safe="/"),
                    )
                    if self.path.find("?") >= 0:
                        moved += self.path[self.path.find("?") :]
                    self.send_response(301)
                    self.send_header("Location", header_value(moved))
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                # A page being OPENED gets prose — a deleted source's old
                # bookmarks and history entries land here, and raw JSON on a
                # phone reads as a server fault (Eric hit exactly that). A
                # script or image fetching keeps the JSON it can parse.
                if self._wants_html_document():
                    return self._send_zim_gone_page(zim_name)
                return self._json(404, {"error": f"ZIM '{zim_name}' not found"})

            # Serve ZIM icon from metadata
            if entry_path == "-/icon":
                return self._serve_zim_icon(zim_name, archive)

            # The capture's two pictures, stored as metadata for the same
            # reason the illustration is: they are about the content, not part
            # of it. Served here so nothing has to walk entries to find them.
            if entry_path in ("-/shot-live", "-/shot-zim"):
                from zimi import zimwriter as _zw

                key = (
                    _zw.SHOT_METADATA_KEY
                    if entry_path == "-/shot-live"
                    else _zw.SHOT_ZIM_METADATA_KEY
                )
                return self._serve_zim_metadata_image(
                    zim_name, archive, key, entry_path
                )

            try:
                entry = archive.get_entry_by_path(entry_path)
            except KeyError:
                entry = None
            if entry is None:
                # Old namespace fallback: try stripping or adding A/, I/, C/, -/ prefixes
                for alt in _srv._namespace_fallbacks(entry_path):
                    try:
                        entry = archive.get_entry_by_path(alt)
                        break
                    except KeyError:
                        continue
            if entry is None:
                # Single-page docs (devdocs): 'index#backslash' is entry 'index'
                # plus an in-page fragment. If the base entry exists, redirect so
                # the browser keeps the raw '#fragment' and scrolls to the section.
                base_path, fragment = _srv.split_entry_fragment(entry_path)
                if fragment:
                    try:
                        archive.get_entry_by_path(base_path)
                    except KeyError:
                        base_path = None
                    if base_path is not None:
                        self.send_response(302)
                        self.send_header(
                            "Location", self._w_location(zim_name, base_path, fragment)
                        )
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                # In a ZIM whose paths are web addresses, a miss is a page of a
                # real site that this capture did not reach — and a person who
                # clicked a link deserves to be told that in words, with the
                # address they were asking for. Only for something being OPENED:
                # a script or an image that misses still gets the JSON, because
                # an HTML body is not a thing either of them can use.
                if entry_path and self._wants_html_document():
                    if _mirrors_web_urls(zim_name, archive):
                        return self._send_uncaptured_page(zim_name, entry_path)
                    # A single-page or site capture (not a URL-mirror): the
                    # reader routes a same-site link into the ZIM, and when the
                    # target page was never captured a person deserves prose, not
                    # the raw JSON they used to get (Eric clicked a link in a
                    # captured CNN page). Only when the ZIM records a web Source
                    # can the site-relative path be turned back into the live
                    # address — an ordinary article ZIM (Wikipedia, Gutenberg)
                    # has no such mapping and keeps the JSON below.
                    live = _reconstruct_source_url(archive, entry_path)
                    if live:
                        return self._send_uncaptured_page(
                            zim_name, entry_path, url=live
                        )
                    # An ordinary ZIM (Wikipedia, Gutenberg): no live address to
                    # offer, but a person still deserves words, not JSON.
                    return self._send_entry_missing_page(zim_name, entry_path)
                return self._json(
                    404, {"error": f"Entry '{entry_path}' not found in {zim_name}"}
                )

            # ZIM redirects → HTTP 302 so browser URL updates to canonical path.
            # Percent-encoded, because a header is Latin-1 and an entry path is
            # not: every redirect in a ZIM whose titles are not Latin (Arabic
            # Wikipedia, Russian, Chinese) raised inside the stdlib as the
            # header was written, and the reader got a 500 with no clue
            # (issue #86; the same link opened in Kiwix, which encodes it).
            if entry.is_redirect:
                target = entry.get_redirect_entry()
                target_path = target.path
                self.send_response(302)
                self.send_header("Location", self._w_location(zim_name, target_path))
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

            item = entry.get_item()
            total_size = item.size
            mimetype = item.mimetype or ""

            ext = os.path.splitext(entry_path)[1].lower()
            if not mimetype:
                mimetype = _srv.MIME_FALLBACK.get(ext, "application/octet-stream")
            # Bare MIME fix: some ZIMs store "mp4" instead of "video/mp4"
            if mimetype and "/" not in mimetype:
                guessed = _srv.MIME_FALLBACK.get("." + mimetype.lower())
                mimetype = guessed if guessed else "application/octet-stream"
            # Fix ZIM packaging bugs: media files stored with wrong mimetype (e.g. text/html)
            # Trust the file extension for known media/binary types over the ZIM metadata
            ext_mime = _srv.MIME_FALLBACK.get(ext)
            if ext_mime and mimetype == "text/html" and ext not in (".html", ".htm"):
                mimetype = ext_mime
            # Force EPUB download (browsers can't render EPUB inline)
            is_epub = entry_path.lower().endswith(".epub") or mimetype in (
                "application/epub+zip",
                "application/epub",
            )
            epub_filename = None
            # Bound before the branch: the EPUB path returns without touching
            # them, and the response phase below reads them unconditionally.
            is_streamable = False
            # Set when a client that sent no Range asks for a media entry
            # bigger than one window: the whole item goes out in windows,
            # each read under the lock, none of them held in memory at once.
            stream_whole = False
            window = 0  # bound below, only ever read when stream_whole is set
            direct_at = None  # file offset of an uncompressed media entry
            direct_path = ""
            etag = ""
            range_start = range_end = None
            if is_epub:
                mimetype = "application/epub+zip"
                epub_filename = os.path.basename(entry_path)
                if not epub_filename.endswith(".epub"):
                    epub_filename += ".epub"
                # Size check BEFORE materializing: reading first and refusing
                # afterwards is the OOM this cap exists to prevent. Over it,
                # sent in pieces when it is one uncompressed run.
                if total_size > _srv.MAX_SERVE_BYTES:
                    direct_path, direct_at = self._run_or_refuse(
                        zim_name, item, total_size
                    )
                    if direct_at is None:
                        return
                    range_start, range_end, stream_whole, window = self._windows(
                        total_size
                    )
                    content = b""
                else:
                    content = bytes(item.content)
            else:
                # ETag check BEFORE reading content — avoids materializing large
                # blobs when client already has a cached copy
                is_streamable = any(
                    mimetype.startswith(t)
                    for t in ("video/", "audio/", "application/ogg")
                )
                # The validator is the FILE's identity (size + mtime), not the
                # registry generation: a generation bump on ANY library change
                # used to invalidate every cached asset of every ZIM at once,
                # while what actually matters is whether THIS archive is still
                # the same file. Delete-then-recreate under a reused name (or
                # an in-place update) changes the stat and every stale copy
                # fails validation immediately.
                try:
                    st = os.stat(_srv.get_zim_files().get(zim_name, ""))
                    file_id = f"{st.st_size}-{int(st.st_mtime)}"
                except OSError:
                    file_id = str(_srv._cache_generation)
                if _is_zimit1_loader(entry_path):
                    file_id += "/" + ZIMIT1_LOADER_MEND
                etag = (
                    '"'
                    + hashlib.md5(
                        f"{zim_name}/{entry_path}/{file_id}".encode()
                    ).hexdigest()[:16]
                    + '"'
                )
                if self.headers.get("If-None-Match") == etag:
                    self.send_response(304)
                    self.end_headers()
                    return

                if is_streamable:
                    # Windows, never the whole item at once (_windows says why).
                    range_start, range_end, stream_whole, window = self._windows(
                        total_size
                    )
                    # The bytes come straight from the file when they are one
                    # uncompressed run (zimblob): item.content maps the whole
                    # entry, every time, under this lock.
                    direct_path = _srv.get_zim_files().get(zim_name, "")
                    direct_at = _zimblob.locate(
                        direct_path, getattr(item, "_index", None), total_size
                    )
                    if direct_at is not None:
                        content = b""
                    elif range_start is not None and range_end is not None:
                        content = bytes(item.content[range_start : range_end + 1])
                    elif stream_whole:
                        content = b""
                    else:
                        content = bytes(item.content)
                elif total_size > _srv.MAX_SERVE_BYTES:
                    # A big PDF or zip: sent in pieces like a video when its
                    # bytes are one uncompressed run in the file. In a
                    # compressed cluster libzim can only hand over all of it
                    # at once, which is what the cap is there to prevent.
                    direct_path, direct_at = self._run_or_refuse(
                        zim_name, item, total_size
                    )
                    if direct_at is None:
                        return
                    range_start, range_end, stream_whole, window = self._windows(
                        total_size
                    )
                    content = b""
                else:
                    content = bytes(item.content)
        # Lock released — safe to do slow I/O
        if direct_at is not None and not stream_whole:
            start = range_start if range_start is not None else 0
            end = range_end if range_end is not None else total_size - 1
            content = _zimblob.read(direct_path, direct_at, start, end)

        # EPUB: write download response outside lock (one in pieces goes
        # out by the windowed path below, still as a download)
        if epub_filename and direct_at is None:
            self.send_response(200)
            self.send_header("Content-Type", mimetype)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Content-Disposition", self._attachment(epub_filename))
            self.end_headers()
            self.wfile.write(content)
            return

        # Strip <base> tags from HTML (a page, never a piece of one)
        if mimetype.startswith("text/html") and direct_at is None:
            text = content.decode("UTF-8", errors="replace")
            text = re.sub(r"<base\s[^>]*>", "", text, flags=re.IGNORECASE)
            if not self.headers.get("Sec-Fetch-Dest"):
                text = _with_reopen_in_shell(text)
            if "techOrder" in text or "<source" in text:
                from zimi import tube as _tube

                # A video ZIM's page names one container; the ZIM may carry
                # another (ted2zim's mp4 beside a webm it never downloaded).
                if _srv._zim_kind_of(zim_name) == "video":
                    text = _tube.mend_sources(text, zim_name, entry_path)
                text = _tube.decoder_first_on_ios(text)
            if a11y:
                from zimi import a11y as _a11y

                # Use the ZIM's language metadata as the lang hint when
                # the article doesn't carry its own <html lang>.
                lang_hint = ""
                try:
                    z_meta = next(
                        (
                            z
                            for z in (_srv._zim_list_cache or [])
                            if z.get("name") == zim_name
                        ),
                        None,
                    )
                    if z_meta:
                        lang_hint = (z_meta.get("language") or "")[:8]
                except Exception:
                    lang_hint = ""
                text = _a11y.rewrite_html(text, lang_hint=lang_hint)
            content = text.encode("UTF-8")
        elif _is_zimit1_loader(entry_path) and not is_streamable:
            mended = _mend_zimit1_loader(content.decode("UTF-8", errors="replace"))
            content = mended.encode("UTF-8")

        if range_start is not None and range_end is not None:
            self.send_response(206)
            self.send_header(
                "Content-Range", f"bytes {range_start}-{range_end}/{total_size}"
            )
        else:
            self.send_response(200)

        self.send_header("Content-Type", mimetype)
        if epub_filename:
            self.send_header("Content-Disposition", self._attachment(epub_filename))
        # A short window, not "ask every time" and not "immutable".
        #
        # `no-cache` means "store, but ASK before serving", and it was right
        # about the danger: ZIM content is only immutable while the archive is
        # the same file. Auto-update replaces files in place and
        # delete-then-recreate reuses names, and a 24h immutable cache once
        # left a deleted capture's unstyled pages on Eric's phone for an
        # afternoon.
        #
        # But asking is not free when a page IS four hundred files. Going Back
        # to a captured CNN front page revalidated 52 assets — 52 round trips
        # for bytes the browser was already holding — and took 8.4s against
        # 1.1s for the same page opened fresh.
        #
        # ZIM_CONTENT_MAX_AGE is the whole of the risk the old comment guarded
        # against, and it is a minute rather than a day. The ETag above already
        # carries the archive's size and mtime, so a replaced or recreated ZIM
        # invalidates every entry the moment the window closes — the exposure
        # is "up to a minute of stale", which is shorter than the afternoon
        # that caused this rule and shorter than a person's patience for Back.
        # Zimi's own ZIMs are code (a page, its scripts and its strings are one
        # version): always asked, answered with a cheap 304 while they are the
        # same file, never reused for a minute (or, behind a CDN that rewrites
        # max-age, for hours) across a deploy.
        own = zim_name in _OWN_ZIM_NAMES
        self.send_header(
            "Cache-Control",
            "private, no-cache" if own else f"private, max-age={ZIM_CONTENT_MAX_AGE}",
        )
        self.send_header("Vary", "Sec-Fetch-Dest")
        if etag:
            self.send_header("ETag", etag)

        if is_streamable or direct_at is not None:
            self.send_header("Accept-Ranges", "bytes")

        # Sandbox ZIM HTML (ZIM_HTML_CSP): inline styles and scripts run,
        # external requests are blocked, nothing outside Zimi frames it.
        if mimetype.startswith("text/html"):
            self.send_header("Content-Security-Policy", ZIM_HTML_CSP)

        if not stream_whole and range_start is None:
            # Never a piece: its Content-Range counts the bytes as they are.
            content = self._maybe_gzip(content, mimetype)

        if stream_whole:
            self.send_header("Content-Length", str(total_size))
            self.end_headers()
            if self._head_only:
                return
            # libzim is not thread-safe, so every window is read under the
            # lock — and the lock is released between windows, so a reader
            # of another article is never held behind a video download.
            sent = 0
            while sent < total_size:
                end = min(sent + window, total_size)
                if direct_at is not None:
                    chunk = _zimblob.read(direct_path, direct_at, sent, end - 1)
                else:
                    with _srv._zim_lock:
                        chunk = bytes(item.content[sent:end])
                if not chunk:
                    break
                self.wfile.write(chunk)
                sent = end
            return

        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _is_private_client(self):
        """True when _client_ip() is on a private-tier network (private/
        loopback/link-local, plus CGNAT/overlay per _is_trusted_net)."""
        try:
            ip = ipaddress.ip_address(self._client_ip())
        except ValueError:
            return False
        return _is_trusted_net(ip)

    # Headers that mean "somebody forwarded this request". Presence alone
    # disqualifies a claim of being ON the host, so the list is deliberately
    # broader than the ones _client_ip actually reads: an unknown proxy that
    # announces itself in any of these is still a proxy.
    # Any header a hop adds to say it passed a request along. Every
    # X-Forwarded-* counts too (_was_forwarded), whichever one a proxy sends.
    _FORWARDED_HEADERS = (
        "X-Forwarded-For",
        "X-Real-IP",
        "Forwarded",
        "Via",
        "CF-Connecting-IP",
        "CF-Connecting-IPv6",
        "CF-Ray",
        "True-Client-IP",
        "X-Client-IP",
        "X-Cluster-Client-IP",
        "X-Original-Forwarded-For",
        "Fastly-Client-IP",
        "X-Envoy-External-Address",
        "Tailscale-User-Login",
        "Tailscale-User-Name",
        "Tailscale-Funnel-Request",
    )

    def _was_forwarded(self):
        """True when something in front of Zimi passed this request along.

        Presence of the header is the whole test. Its VALUE cannot be trusted
        — that is why _client_ip refuses a forwarded claim of a trusted-tier
        address — but the fact that a hop announced itself is information the
        hop had no reason to fake, and it is enough to know this request did
        not come straight off the local network."""
        return any(self.headers.get(h) for h in self._FORWARDED_HEADERS) or any(
            k.lower().startswith("x-forwarded-") for k in self.headers.keys()
        )

    def _is_direct_private_client(self):
        """A private-network peer that reached Zimi directly.

        `_is_private_client` asks about the RESOLVED address, and behind a
        reverse proxy on the same host that resolution falls back to the
        proxy's own loopback address — so every client of that proxy, from
        anywhere on the internet, resolves as private. That is tolerable for
        the things the private tier gates (rate limits, peer sharing) and not
        tolerable for handing someone the admin of a passwordless instance,
        which is what `lan_admin` does.

        So `lan_admin` asks this instead: a private peer, and nothing in
        front. It is a narrower question, and it is the one the setting's own
        wording promises."""
        return not self._was_forwarded() and self._is_private_client()

    def _is_loopback_client(self):
        """True ONLY when the peer is the machine running Zimi (127.0.0.0/8,
        ::1). This is the bootstrap trust boundary — being ON the host is the
        one proof of ownership that needs no secret. A LAN or tailnet peer is
        'private' but not the host, and must present the setup key instead
        (GHSA-5mw2-53vv-9pw6: private-tier was too wide a door for claiming
        the first admin password).

        A forwarded request is never the host, whatever the socket says. This
        is the shape that reopened the advisory: a reverse proxy on the SAME
        machine — the standard NAS deployment — connects from 127.0.0.1, and
        _client_ip correctly refuses to let the forwarded header claim a
        trusted-tier address, so it falls back to the direct peer. That peer
        is loopback, and every remote client behind such a proxy read as being
        on the host and skipped the setup key entirely.

        So the question is asked of the SOCKET, not of the resolved client IP,
        and only when nothing forwarded the request. The host's own browser
        reaching Zimi through its own proxy is caught by this too, and that is
        correct: it is indistinguishable from any other client of that proxy,
        and whoever is on the host can read the setup key out of the log.

        What this does NOT close, because loopback-as-proof cannot: a same-host
        forwarder that sends no header at all — `socat`, or an nginx
        `proxy_pass` with no `proxy_set_header` — still presents a bare
        loopback peer, and there is nothing in the request to tell it apart
        from the owner at the keyboard. Every mainstream reverse proxy sets a
        forwarded header by default, so this covers the deployments people
        actually have; closing the rest means retiring loopback-as-proof and
        asking even the host for the setup key, which is a product decision
        rather than a fix."""
        if self._was_forwarded():
            return False
        try:
            ip = ipaddress.ip_address(self._socket_peer_ip())
        except ValueError:
            return False
        return ip.is_loopback

    def _socket_peer_ip(self):
        """The address on the other end of this TCP connection, forwarded
        headers ignored.

        A seam, and a small one on purpose: `client_address` is set per
        connection by socketserver, so a test cannot substitute it without
        fighting the instance attribute. Everything that asks "who is
        physically connected" goes through here, which is also what lets the
        bootstrap tests model a genuinely remote peer instead of stubbing the
        function whose answer they are checking."""
        try:
            return self.client_address[0]
        except (IndexError, TypeError):
            return ""

    def _peer_share_allowed(self):
        """True if this client may pull whole ZIMs from /dl/.

        Sharing must be enabled (ZIMI_PEER_SHARE) and the client must be
        on a private/loopback/link-local network — unless the operator
        opted into public sharing (ZIMI_PEER_SHARE_PUBLIC=1). Uses
        _client_ip() so it sees the real peer behind a trusted proxy
        rather than the proxy itself.
        """
        from zimi import p2p_discovery as _disc

        # An AUTHORIZED admin downloads any ZIM regardless of the sharing
        # switches: it is their server and their file, and right-click →
        # Download is the plainest way to carry a made-here ZIM elsewhere.
        # Authorized under exactly the manage rules (None = authorized —
        # the helper returns truthy REFUSALS): a credentialed admin from
        # anywhere, or a private client on a passwordless instance, which
        # is already this instance's whole trust boundary. A public client
        # on a passwordless instance stays locked here like everywhere.
        try:
            from zimi import manage as _manage

            if _manage._check_manage_auth(self) is None:
                return True
        except Exception:
            pass
        if not _disc.is_share_enabled():
            return False
        if _disc.is_public_share_enabled():
            return True
        return self._is_private_client()

    def _rate_subject(self):
        """(bucket key, per-minute API budget) for this request.

        A signed-in account is limited as itself, at the trusted tier, in one
        bucket across all its devices: behind a reverse proxy every request
        from one home (or one carrier NAT) arrives from the same address, so a
        phone and a desktop signed in to the same server shared the anonymous
        budget there and searches came back "Too many searches in a row". The
        account comes only from a credential the request carries (a session
        or a verified SSO identity), never from a forwarded header. Everyone
        else keeps the address and _rate_limit_for_request's budget."""
        if not RATE_LIMIT_EXPLICIT and self._is_direct_private_client():
            return self._client_ip(), 0
        account = _users.request_account(self)
        if account:
            return _ACCOUNT_RATE_KEY + account, RATE_LIMIT_TRUSTED
        return self._client_ip(), self._rate_limit_for_request()

    def _api_retry_after(self):
        """Seconds this request must wait on the API budget, or 0."""
        key, limit = self._rate_subject()
        return _check_rate_limit(key, limit=limit)

    def _rate_limit_for_request(self):
        """Per-minute budget for this request: none (0) for this machine or
        a private-network peer that reached Zimi directly, unless the
        operator set ZIMI_RATE_LIMIT; RATE_LIMIT_TRUSTED for a valid manage
        credential or a private-network client on a passwordless instance;
        RATE_LIMIT otherwise. Credential checks are cached by digest so
        PBKDF2 runs once per TTL, not per poll.

        "Directly" is _is_direct_private_client: a forwarded request never
        counts, since behind a same-host reverse proxy every internet client
        resolves to the proxy's private address. A LAN client behind a proxy
        keeps the trusted tier."""
        if not RATE_LIMIT_EXPLICIT and self._is_direct_private_client():
            return 0
        from zimi import manage as _manage

        stored_pw = _manage._get_manage_password_hash()
        if not stored_pw:
            return RATE_LIMIT_TRUSTED if self._is_private_client() else RATE_LIMIT
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return RATE_LIMIT
        digest = hashlib.sha256(auth[7:].encode()).hexdigest()
        now = time.time()
        with _rate_lock:
            exp = _authed_cache.get(digest)
            if exp and exp > now:
                return RATE_LIMIT_TRUSTED
        if _manage._check_manage_auth(self) is None:
            with _rate_lock:
                _authed_cache[digest] = now + _AUTHED_CACHE_TTL
                if len(_authed_cache) > 100:
                    for k in [k for k, v in _authed_cache.items() if v <= now]:
                        del _authed_cache[k]
            return RATE_LIMIT_TRUSTED
        return RATE_LIMIT

    def _keep_allowed(self):
        """True if this request may pull a whole ZIM to keep on a phone.

        Whole-file pulls are not what an anonymous visitor to a public
        instance needs, and they are the most bandwidth a request can ask for,
        so the door opens to: a signed-in user (an account, or the edge's
        verified identity, which resolves to one), an admin, a direct client
        on the private network, or whoever /dl/'s own sharing rules admit.
        The ZIM must also be in this request's allowlist (get_zim_files)."""
        if _users.resolve_request_user(self) or _users._request_is_admin(self):
            return True
        return self._is_direct_private_client() or self._peer_share_allowed()

    def _serve_nearby_catalog(self, query=""):
        """The OPDS feed of this library (zimi/nearbycatalog.py), paged by the
        `start` and `count` Kiwix's catalog takes."""
        from zimi import nearbycatalog

        params = parse_qs(query)

        def _int(name, default):
            try:
                return int(params[name][0])
            except (KeyError, IndexError, ValueError):
                return default

        start, count = _int("start", 0), _int("count", None)

        if not self._peer_share_allowed():
            return self._json(403, {"error": "peer sharing not available"})
        self._send(
            200,
            nearbycatalog.feed_xml(self.headers.get("Host"), start, count),
            nearbycatalog.FEED_MIME + "; charset=utf-8",
            cache="no-cache",
        )

    def _serve_nearby_torrent(self, name):
        """A held .torrent (``<file>.zim.torrent``); 404 when none is held."""
        from zimi import nearbycatalog

        if not self._peer_share_allowed():
            return self._json(403, {"error": "peer sharing not available"})
        stem = name[: -len(".torrent")] if name.endswith(".torrent") else ""
        data = nearbycatalog.read_torrent(stem)
        if not data:
            return self._json(404, {"error": "torrent not found"})
        self._send(200, data, nearbycatalog.TORRENT_MIME, cache="no-cache")

    def _serve_zim_file(self, name, ticket="", keep=False):
        """Stream a whole local .zim file to a LAN peer with Range support.

        Resolves `name` strictly against the known ZIM set (by ZIM name or
        file basename) so a request can never escape ZIM_DIR — there is no
        user-controlled path here. Streams from disk in chunks; never loads
        a multi-GB file into memory.

        ``ticket`` is a one-time token minted by POST /manage/dl-ticket: a
        browser NAVIGATION carries no auth headers, so right-click →
        Download hands the authorization over in the URL, once, for this
        file, for two minutes. No ticket → the normal sharing gates."""
        from zimi import manage as _manage

        if keep:
            if not self._keep_allowed():
                return self._json(403, {"error": "sign in to keep this on your phone"})
        elif (
            not (ticket and _manage.spend_dl_ticket(ticket, name))
            and not self._peer_share_allowed()
        ):
            return self._json(403, {"error": "peer sharing not available"})

        zims = _srv.get_zim_files()  # {name: path}
        path = zims.get(name)
        if path is None:
            for p in zims.values():
                if zimparts.book_filename(p) == name:
                    path = p
                    break
        if path is None or not os.path.isfile(path):
            return self._json(404, {"error": "ZIM not found"})
        if zimparts.is_split(path):
            # A split book is its chunks; a peer pulls one file. Refused, not
            # served as its first chunk (a half book that would look whole).
            return self._json(
                409,
                {"error": "split ZIMs are not shared", "error_key": "split_not_shared"},
            )

        try:
            total_size = os.path.getsize(path)
        except OSError:
            return self._json(404, {"error": "ZIM not found"})

        # The file's identity (size + mtime): a pull resumed after the ZIM
        # was replaced in place (auto-update) must start over, not append the
        # new file's tail to the old one's head. If-Range carries it back.
        try:
            etag = '"%d-%d"' % (total_size, int(os.path.getmtime(path)))
        except OSError:
            return self._json(404, {"error": "ZIM not found"})

        range_start = range_end = None
        range_header = self.headers.get("Range")
        if range_header and self.headers.get("If-Range", etag) == etag:
            range_start, range_end = self._parse_range(range_header, total_size)

        if range_start is not None and range_end is not None:
            send_len = range_end - range_start + 1
            self.send_response(206)
            self.send_header(
                "Content-Range", f"bytes {range_start}-{range_end}/{total_size}"
            )
        else:
            range_start, send_len = 0, total_size
            self.send_response(200)

        self.send_header("ETag", etag)
        if keep:
            self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(send_len))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header(
            "Content-Disposition", self._attachment(os.path.basename(path))
        )
        self.end_headers()

        # Stream in 1 MB chunks. A peer disconnecting mid-pull (BrokenPipe)
        # is normal — swallow it rather than logging a stack trace.
        chunk_size = 1024 * 1024
        remaining = send_len
        try:
            with open(path, "rb") as f:
                f.seek(range_start)
                while remaining > 0:
                    chunk = f.read(min(chunk_size, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except _DISCONNECT_ERRS:
            return
        except OSError as e:
            log.warning(
                "peer file stream failed for %s: %s", loggable(name), loggable(e)
            )

    def _dictionary_voice(self, sub, param):
        """The Dictionary's Say (voices.py). /dictionary/voices: what the
        server can say and the clearer voices it could fetch, with whether
        this viewer may fetch them (the admin rule every /manage write
        follows). /dictionary/speak?text=&lang=[&accent=][&engine=]
        [&kind=sentence]: the word (or a sentence, up to SENTENCE_MAX) as a WAV; 404 only when no engine here (or not the one named) can
        say the language; 503 with Retry-After when one can but is busy, so
        the page keeps it; 500 when it tried and could not. &check=1:
        nothing said, 404 or {"made", "failed"} (the page asking why its
        <audio> failed, which an <audio> element is not told). &sample=1:
        Settings' sample sentence, up to SAMPLE_MAX characters, not
        TEXT_MAX."""
        from zimi import voices as _voices

        if sub == "voices":
            # ?all=1: every voice and language, as Settings > Languages lists
            # them; anyone sees what is here, an admin alone changes it.
            picks = self._voice_picks(param)
            payload = (
                _voices.manage_payload(picks)
                if param("all")
                else _voices.page_payload(picks)
            )
            payload["can_change"] = bool(
                _srv.ZIMI_MANAGE and _users._request_is_admin(self)
            )
            if not payload["can_change"] and isinstance(
                payload.get("downloading"), dict
            ):
                # Why a set-up failed can quote pip or a path: the admin's to read, not every reader's.
                payload["downloading"] = {
                    k: v for k, v in payload["downloading"].items() if k != "reason"
                }
            return self._uncached(lambda: self._json(200, payload))
        text, lang, accent, engine = (
            param("text") or "",
            param("lang") or "",
            param("accent") or "",
            param("engine") or None,
        )
        kind = "sample" if param("sample") else (param("kind") or "word")
        limit = _voices.TEXT_LIMITS.get(kind)
        if (
            limit is None
            or _voices.clean_text(text, limit) is None
            or not _voices.valid_lang(lang, accent)
            or (engine is not None and engine not in _voices.ENGINES)
        ):
            return self._json(400, {"error": "bad request"})
        picks = self._voice_picks(param)
        if kind == "sample" and param("voice"):
            # Hear on a voice's row: that voice says the sample, whatever the person picked.
            tag = _voices.pick_tag(lang, param("voice"))
            if tag:
                picks = dict(picks, **{tag: param("voice")})
        if param("check"):
            got = _voices.said(text, lang, accent, engine, limit=limit, picks=picks)
            if got is None:
                return self._json(404, {"error": "no voice"})
            return self._uncached(lambda: self._json(200, got))
        try:
            body = _voices.speak(text, lang, accent, engine, limit=limit, picks=picks)
        except _voices.Busy:
            return self._uncached(
                lambda: self._json(
                    503, {"error": "busy"}, retry_after=_voices.RETRY_AFTER_S
                )
            )
        except _voices.Failed:
            return self._uncached(
                lambda: self._json(500, {"error": "could not say it"})
            )
        if body is None:
            return self._json(404, {"error": "no voice"})
        return self._send_media(
            body, "audio/wav", "private, max-age=%d" % VOICE_MAX_AGE_S
        )

    def _voice_picks(self, param):
        """{tag: voice id}: the voices this requester chose. A signed-in
        person's are kept with their settings (the password-off server's every
        browser is the admin's, as for the rest of /userdata). A window with
        no account keeps its own in the browser and sends them as ?picks=."""
        from zimi import voices as _voices

        name = _users.request_data_owner(self)
        if name:
            return _voices.person_picks(name)
        return _voices.parse_picks(param("picks"))

    def _voice_sample(self, voice_id):
        """/dictionary/voices/sample/<voice id>: the clip shipped inside Zimi
        for an offered voice (never fetched, so offline and Never need
        nothing); 404 for any other name."""
        from zimi import voices as _voices

        path = _voices.sample_file(voice_id)
        if path is None:
            return self._json(404, {"error": "not found"})
        try:
            with open(path, "rb") as f:
                body = f.read()
        except OSError:
            return self._json(404, {"error": "not found"})
        return self._send_media(
            body, "audio/mp4", "public, max-age=%d" % VOICE_SAMPLE_MAX_AGE_S
        )

    def _send_media(self, body, content_type, cache):
        """Bytes for an <audio> element, by range when asked: Safari asks for
        the first two bytes before it plays anything, and plays nothing from
        a server that does not answer a range."""
        start, end = self._parse_range(self.headers.get("Range"), len(body))
        if start is not None:
            self.send_response(206)
            self.send_header(
                "Content-Range", "bytes %d-%d/%d" % (start, end, len(body))
            )
            body = body[start : end + 1]
        else:
            self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except _DISCONNECT_ERRS:
            self.close_connection = True

    def _accepts_gzip(self):
        return "gzip" in self.headers.get("Accept-Encoding", "")

    def _maybe_gzip(self, body, content_type=None, memo=None):
        """``body`` gzipped, its Content-Encoding header sent, when the
        client takes gzip, it is over GZIP_MIN_BYTES and (given a
        ``content_type``) of a type that compresses; else as it is. Called
        after send_response, before the Content-Length of what it returns.
        ``memo`` names a body served again unchanged (a static file): its
        compressed bytes are kept for the next request."""
        if (
            len(body) > GZIP_MIN_BYTES
            and self._accepts_gzip()
            and (content_type is None or _compressible(content_type))
        ):
            self.send_header("Content-Encoding", "gzip")
            if memo is None:
                return gzip.compress(body, compresslevel=GZIP_LEVEL)
            return _gzip_memo(memo, body)
        return body

    @staticmethod
    def _parse_range(header, total_size):
        """Parse HTTP Range header. Returns (start, end) or (None, None)."""
        if not header or not header.startswith("bytes="):
            return None, None
        range_spec = header[6:].strip()
        if "," in range_spec:
            return None, None  # multi-range not supported
        # Malformed ranges (bytes=abc-, bytes=-, bytes=1-x) must degrade to
        # "no range" (200 full body), not raise ValueError up through the /dl/
        # and content-serving paths and 500 / drop the connection.
        try:
            if range_spec.startswith("-"):
                # Suffix range: last N bytes
                suffix = int(range_spec[1:])
                start = max(0, total_size - suffix)
                return start, total_size - 1
            parts = range_spec.split("-", 1)
            start = int(parts[0])
            end = int(parts[1]) if parts[1] else total_size - 1
        except ValueError:
            return None, None
        end = min(end, total_size - 1)
        if start > end or start >= total_size:
            return None, None
        return start, end

    # Set for the length of one request whose answer describes the person or
    # the server's current settings (/whoami, /me/prefs, /userdata): never
    # stored. Chrome's Back reuses stored answers without asking, so a kept
    # /whoami put back apps the admin had just turned off.
    _no_store = False

    def _send(
        self,
        code,
        body_bytes,
        content_type,
        vary=None,
        cache=None,
        etag=None,
        retry_after=None,
    ):
        if cache is None and self._no_store:
            cache = "no-store"
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        if retry_after is not None:
            self.send_header("Retry-After", str(retry_after))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        if cache:
            self.send_header("Cache-Control", cache)
        if etag:
            self.send_header("ETag", etag)
        if vary:
            self.send_header("Vary", vary)
        body_bytes = self._maybe_gzip(body_bytes)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.end_headers()
        self.wfile.write(body_bytes)

    # ── Static file serving ──
    # In-memory cache for static files (vendor files like pdf.js are immutable)
    _static_cache = {}
    _static_cache_lock = threading.Lock()

    @staticmethod
    def _static_base_dir():
        """Resolve the static/ directory, checking PyInstaller bundle first."""
        candidates = [
            (
                os.path.join(getattr(sys, "_MEIPASS", ""), "static")
                if getattr(sys, "_MEIPASS", None)
                else ""
            ),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "static"),
        ]
        for d in candidates:
            if d and os.path.isdir(d):
                return d
        return None

    def _serve_static(self, rel_path):
        """Serve a file from the static/ directory with caching and security."""
        # Path traversal protection
        if not rel_path or ".." in rel_path.split("/"):
            return self._json(400, {"error": "invalid path"})
        # Normalize and reject absolute paths
        rel_path = rel_path.lstrip("/")
        if os.path.isabs(rel_path):
            return self._json(400, {"error": "invalid path"})
        # The Field Guide's page, card, script and offline bundle: in the tree,
        # unreachable while ZIMI_FIELDGUIDE is off.
        if rel_path.startswith("fieldguide") and not _srv.fieldguide_enabled():
            return self._json(404, {"error": "not found"})

        # app.js gets the in-memory rewrite when present (auto-versioned ?v=
        # references inside the file). Avoids touching the read-only filesystem.
        if rel_path == "app.js" and APP_JS_REWRITTEN is not None:
            body = _app_js_bytes()
            content_type = "application/javascript"
        elif rel_path == FIELDGUIDE_OFFLINE:
            # Built from the guide's own data, not a file: what the page reads
            # when the server cannot be reached (zimi/fieldguide.py).
            from zimi import fieldguide as _fg

            body = _fg.offline_bundle_bytes()
            content_type = "application/json"
        else:
            # The cache is validated against the file's mtime: one stat per
            # request instead of one read. Without it, an edited JS/CSS file
            # stayed invisible until restart — harmless behind a deploy that
            # restarts the container, but a debug-cycle trap for development
            # and long-lived Playwright servers (same class as the
            # read-once-at-import template gotcha in CLAUDE.md).
            base = ZimHandler._static_base_dir()
            if not base:
                return self._json(404, {"error": "static directory not found"})
            probe_path = join_inside(base, rel_path)
            if probe_path is None:
                return self._json(403, {"error": "forbidden"})
            try:
                current_mtime = os.stat(probe_path).st_mtime
            except OSError:
                current_mtime = None
            with ZimHandler._static_cache_lock:
                cached = ZimHandler._static_cache.get(rel_path)
            if (
                cached
                and current_mtime is not None
                and cached[2] == current_mtime
                and rel_path not in _INLINED_PAGES
            ):
                body, content_type = cached[0], cached[1]
            else:
                file_path = probe_path
                if not os.path.isfile(file_path):
                    return self._json(404, {"error": "not found"})
                ext = os.path.splitext(file_path)[1].lower()
                content_type = _srv.MIME_FALLBACK.get(ext, "application/octet-stream")
                with open(file_path, "rb") as f:
                    body = f.read()
                # sw.js pins CACHE_VERSION to the running server version at
                # serve time — the hardcoded constant went stale for a whole
                # release cycle once and silently disabled the PWA.
                # The app pages share one stylesheet, inlined here so each
                # page stays one document and a change to the sheet reaches
                # every app without a second request or a stale cache.
                if rel_path in _INLINED_PAGES:
                    body = _inline_apps_assets(body, _INLINED_PAGES[rel_path])
                if rel_path == "sw.js":
                    # Key the cache on version + content hash so same-version
                    # deploys still produce new sw.js bytes → the browser
                    # installs a fresh SW that wipes the stale cache.
                    body = re.sub(
                        rb"const CACHE_VERSION = '[^']*'",
                        b"const CACHE_VERSION = '" + _asset_version().encode() + b"'",
                        body,
                    )
                    body = re.sub(
                        rb"const KEEP_V = '[^']*'",
                        b"const KEEP_V = '"
                        + hashlib.md5(_keep_scripts_version().encode())
                        .hexdigest()[:8]
                        .encode()
                        + b"'",
                        body,
                    )
                    body = re.sub(
                        rb"const SHELL_URLS = \[[^\]]*\];",
                        b"const SHELL_URLS = "
                        + json.dumps(_offline_shell_urls()).encode()
                        + b";",
                        body,
                    )
                    body = re.sub(
                        rb"const ALMANAC_URLS = \[[^\]]*\];",
                        b"const ALMANAC_URLS = "
                        + json.dumps(_almanac_pack_urls()).encode()
                        + b";",
                        body,
                    )
                # Cache in memory (vendor files are immutable, ~8MB total for pdf.js)
                with ZimHandler._static_cache_lock:
                    try:
                        stored_mtime = os.stat(file_path).st_mtime
                    except OSError:
                        stored_mtime = None
                    ZimHandler._static_cache[rel_path] = (
                        body,
                        content_type,
                        stored_mtime,
                    )

        self.send_response(200)
        self.send_header("Content-Type", content_type)
        # Text-based static files (viewer.mjs, viewer.css, etc.) go gzipped,
        # compressed once per body rather than once per request.
        body = self._maybe_gzip(body, content_type, memo=rel_path)
        self.send_header("Content-Length", str(len(body)))
        # Service worker needs scope override; i18n files change between versions
        if rel_path == "sw.js":
            self.send_header("Service-Worker-Allowed", "/")
            self.send_header("Cache-Control", "no-cache")
        elif rel_path == FIELDGUIDE_OFFLINE:
            # Public text that changes with a release, kept by the service
            # worker: asked each time, so the copy it holds is the latest seen.
            self.send_header("Cache-Control", "no-cache")
        elif rel_path in APP_PAGES:
            # The reader loads an app page at its bare address (no version
            # in the URL, the strings ride in the hash), so "immutable for a
            # year" kept the old page on a phone after every deploy. Small
            # and inlined at serve time: ask each time.
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Security-Policy", ZIM_HTML_CSP)
        elif rel_path == PDF_VIEWER:
            self.send_header("Cache-Control", "no-cache")
        elif rel_path.startswith("i18n/"):
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "public, max-age=31536000, immutable")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    _favicon_cache = {}

    def _serve_catalog_icon(self, name):
        """A catalog illustration from the shipped snapshot.

        Content-addressed, so the bytes for a name can never change and the
        response is immutable: a year of cache and no validator. Unknown names
        404 rather than falling through to anything, and the name is validated
        as a hex digest inside catalog_snapshot before any file is touched.
        """
        from zimi import catalog_snapshot

        data = catalog_snapshot.icon(name)
        if not data:
            return self._json(404, {"error": "not found"})
        self.send_response(200)
        self.send_header("Content-Type", "image/webp")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=31536000, immutable")
        self.end_headers()
        self.wfile.write(data)

    def _serve_favicon(self, path="/favicon.png"):
        filename = "favicon-64.png" if "64" in path else "favicon.png"
        if filename not in ZimHandler._favicon_cache:
            assets_dir = os.path.dirname(os.path.abspath(__file__))
            icon_paths = [
                os.path.join(assets_dir, "assets", filename),
                (
                    os.path.join(getattr(sys, "_MEIPASS", ""), "assets", filename)
                    if getattr(sys, "_MEIPASS", None)
                    else ""
                ),
                os.path.join(assets_dir, "assets", "icon.png"),
                (
                    os.path.join(getattr(sys, "_MEIPASS", ""), "assets", "icon.png")
                    if getattr(sys, "_MEIPASS", None)
                    else ""
                ),
            ]
            for p in icon_paths:
                if p and os.path.exists(p):
                    with open(p, "rb") as f:
                        ZimHandler._favicon_cache[filename] = f.read()
                    break
            if filename not in ZimHandler._favicon_cache:
                # Fallback: extract from HTML template's base64 data URI
                m = re.search(
                    r"data:image/png;base64,([A-Za-z0-9+/=]+)", SEARCH_UI_HTML
                )
                ZimHandler._favicon_cache[filename] = (
                    base64.b64decode(m.group(1)) if m else b""
                )
        data = ZimHandler._favicon_cache.get(filename, b"")
        if not data:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(data)

    _apple_touch_icon_data = None

    def _serve_apple_touch_icon(self):
        if ZimHandler._apple_touch_icon_data is None:
            icon_paths = [
                os.path.join(
                    os.path.dirname(os.path.abspath(__file__)),
                    "assets",
                    "apple-touch-icon.png",
                ),
                (
                    os.path.join(
                        getattr(sys, "_MEIPASS", ""), "assets", "apple-touch-icon.png"
                    )
                    if getattr(sys, "_MEIPASS", None)
                    else ""
                ),
            ]
            for p in icon_paths:
                if p and os.path.exists(p):
                    with open(p, "rb") as f:
                        ZimHandler._apple_touch_icon_data = f.read()
                    break
            if not ZimHandler._apple_touch_icon_data:
                return self._serve_favicon()  # fallback to regular favicon
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(ZimHandler._apple_touch_icon_data)))
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(ZimHandler._apple_touch_icon_data)

    # ETag for the HTML page — computed once at startup from content hash.
    # Changes on every deploy (new content = new hash = new ETag).
    _index_etag = '"z-' + hashlib.md5(SEARCH_UI_HTML.encode()).hexdigest()[:12] + '"'

    def _serve_index(self, vary=None):
        # The shell carries the apps this server offers (data-zimi-apps), so
        # its ETag does too, and a revalidation is answered against THAT one.
        # Comparing with the plain shell's ETag told a browser holding the
        # every-app shell "not modified" after the apps were turned off, and
        # a refresh brought them all back (#88).
        apps = _srv.apps_shown()
        stamp = _srv.apps_stamp(apps)
        etag = (
            ZimHandler._index_etag
            if stamp is None
            else ZimHandler._index_etag.replace(
                '"', '-apps-%s"' % stamp.replace(",", "-"), 1
            )
        )
        if _srv.fieldguide_enabled():
            etag = etag.replace('"', '-fg"', 1)
        if _manage_mod.setup_pending():
            etag = etag.replace('"', '-setup"', 1)
        # Cache strategy:
        #   max-age=0, must-revalidate — browser always revalidates (Safari-safe)
        #   s-maxage=60 — an edge (Cloudflare) may hold it a minute: the shell
        #     carries a setting now, and an hour kept a changed one stale
        #   ETag — efficient revalidation (304 = no body, instant response)
        cache = "public, max-age=0, must-revalidate, s-maxage=60"
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", cache)
            self.end_headers()
            return
        return self._html(200, _index_content(apps), vary=vary, cache=cache, etag=etag)

    def _html(self, code, content, vary=None, cache=None, etag=None):
        self._send(
            code,
            content.encode(),
            "text/html; charset=utf-8",
            vary=vary,
            cache=cache,
            etag=etag,
        )

    def _uncached(self, respond):
        self._no_store = True
        try:
            return respond()
        finally:
            self._no_store = False

    def _json(self, code, data, retry_after=None):
        self._send(
            code,
            json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode(),
            "application/json",
            retry_after=retry_after,
        )

    def _ndjson_stream(self):
        """Start a response of JSON lines, each sent the moment it is written:
        (send(obj), end()). Chunked, gzipped line by line when the client
        takes it, and marked for proxies (nginx, Cloudflare) not to hold it
        back until the end."""
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store, no-transform")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Transfer-Encoding", "chunked")
        gz = None
        if self._accepts_gzip():
            gz = zlib.compressobj(GZIP_LEVEL, zlib.DEFLATED, 31)
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()

        def chunk(data):
            if data:
                self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))
                self.wfile.flush()

        def send(obj):
            line = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
            line += b"\n"
            chunk(gz.compress(line) + gz.flush(zlib.Z_SYNC_FLUSH) if gz else line)

        def end():
            if gz:
                chunk(gz.flush())
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()

        return send, end

    def _search_stream(self, run, guide=None):
        """A search's two passes in one response, a line each as it is ready:
        the quick title matches, the snippets of the cards they put on the
        first screen, the full-text results, then the snippets those add.
        One request where a search took two and a /snippet per card; the
        full-text pass runs while the first snippets are read."""
        quick = run(True)
        if quick.get("error"):
            return self._json(404, quick)
        allow = _srv.current_allow()
        full = {}
        client_left = threading.Event()

        def full_pass():
            _srv.set_request_allow(allow)
            _srv.set_search_cancel(client_left)
            try:
                full["result"] = run(False)
            except Exception:
                log.exception("full-text search pass failed")
            finally:
                _srv.set_search_cancel(None)
                _srv.clear_request_allow()

        worker = threading.Thread(target=full_pass, daemon=True)
        worker.start()
        sent = set()

        def snippets(result):
            out = {}
            for zim, path in _srv.first_screen(result.get("results") or []):
                if (zim, path) not in sent:
                    sent.add((zim, path))
                    found = _srv.result_snippet(zim, path)
                    if found is not None:
                        out[zim + "\n" + path] = found
            return {"phase": "snippets", "snippets": out}

        send, end = self._ndjson_stream()
        try:
            send({"phase": "fast", "result": _with_fieldguide(quick, guide)})
            send(snippets(quick))
            # Waiting on the full pass: a client that closes meanwhile ends it, so its ZIMs
            # still queued for libzim never start (each holds the GIL while it reads).
            while worker.is_alive():
                worker.join(_SEARCH_PEER_POLL_S)
                if _peer_gone(self.connection):
                    client_left.set()
                    self.close_connection = True
                    return
            result = full.get("result") or dict(quick, partial=False)
            send({"phase": "full", "result": _with_fieldguide(result, guide)})
            send(snippets(result))
            end()
        except _DISCONNECT_ERRS:
            # The client moved on: a write it can no longer take ends the full pass too.
            client_left.set()
            self.close_connection = True

    def _json_rate_limited(self, retry_after):
        """429 body for the POST/DELETE write paths."""
        with _metrics_lock:
            _metrics["rate_limited"] += 1
        return self._json(429, {"error": "rate limited", "retry_after": retry_after})

    # ── Multi-user login / logout / whoami ──────────────────────────────────
    def _json_cookie(self, code, data, set_cookie):
        """Send a small JSON auth response carrying a Set-Cookie header. Kept
        separate from _send (no gzip, always no-store) so the ~200 _json call
        sites stay untouched. Auth responses must never be cached."""
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if set_cookie:
            self.send_header("Set-Cookie", set_cookie)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _session_cookie(self, token, remember):
        """Build the zimi_session cookie. HttpOnly + SameSite=Lax always;
        Secure only behind an HTTPS proxy (so plain-http LAN keeps working);
        Max-Age only when 'remember' (else a session cookie, cleared on close)."""
        parts = ["zimi_session=" + token, "Path=/", "HttpOnly", "SameSite=Lax"]
        if remember:
            parts.append("Max-Age=" + str(SESSION_COOKIE_MAX_AGE))
        if self.headers.get("X-Forwarded-Proto", "").lower() == "https":
            parts.append("Secure")
        return "; ".join(parts)

    def _expire_cookie(self):
        return "zimi_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"

    def _handle_login(self, data):
        """POST /login — username + password. A named user gets a session
        (cookie + Bearer token); admin credentials return role=admin (the
        client keeps using the header token). Failures are generic: the same
        401 whether the username or the password is wrong (no enumeration)."""
        username = (data.get("username") or "").strip()
        password = data.get("password") or ""
        remember = bool(data.get("remember"))
        if not username or not password:
            return self._json(400, {"error": "username and password required"})
        # Named user first.
        name = _users.authenticate(username, password)
        if name:
            _users.record_login(name)
            token = _users.create_session(name)
            rec = _users.get_user(name)
            allowlist = rec.get("allowlist") if rec else None
            # A SECONDARY admin (role=admin) logs in through the same modal but
            # gets the admin chrome + manage powers: their session token is what
            # _check_manage_auth accepts, so hand it back as role=admin so the
            # client uses it as the manage Bearer token (never hides the gear).
            if _users.is_admin_user(name):
                log.info("Secondary-admin login: %s", loggable(name))
                return self._json_cookie(
                    200,
                    {"role": "admin", "name": name, "token": token, "secondary": True},
                    self._session_cookie(token, remember),
                )
            log.info("User login: %s", loggable(name))
            return self._json_cookie(
                200,
                {
                    "role": "user",
                    "name": name,
                    "token": token,
                    "restricted": isinstance(allowlist, list),
                    "allowlist": allowlist if isinstance(allowlist, list) else [],
                    "can_create": _users.user_can_create(name),
                },
                self._session_cookie(token, remember),
            )
        # Admin account (the existing password account). Mint an HttpOnly admin
        # session cookie IN ADDITION to the client's password Bearer, so the
        # header-less transports (reader iframe, plain-fetch data endpoints) carry
        # admin identity — otherwise a private/limited-mode admin sees an empty
        # library and blank article iframes. The client still keeps using the
        # password as its manage Bearer token (unchanged).
        from zimi import manage as _manage

        # Settings kept inside the network: the admin password is not even
        # checked from outside it (a user account above still signs in), and
        # the answer says why rather than "wrong password".
        if _manage._get_manage_password_hash() and not _manage.settings_reachable(self):
            return self._json(403, {"error": _manage.OUTSIDE_LOCKED})
        if _manage.verify_admin_credentials(username, password):
            token = _users.create_admin_session()
            log.info("Admin login (password account)")
            # The session token, for the client to keep and send as its manage
            # Bearer. It used to keep the password itself, in plain text in
            # localStorage under "Remember me"; a password is kept nowhere now.
            return self._json_cookie(
                200,
                {"role": "admin", "token": token},
                self._session_cookie(token, remember),
            )
        return self._json(401, {"error": "invalid credentials"})

    def _handle_logout(self):
        """POST /logout — drop the current session(s) + expire the cookie. Drops
        BOTH the Bearer and cookie tokens: an admin's Bearer is the password (a
        no-op drop) while its session rides the cookie, so dropping only the
        first-present token could leave the admin session alive server-side."""
        _users.drop_session(_users._bearer_token(self))
        _users.drop_session(_users._cookie_token(self))
        return self._json_cookie(200, {"status": "ok"}, self._expire_cookie())

    def _handle_whoami(self):
        """GET /whoami — the current identity for the client to shape its UI.
        role ∈ {user, admin, anonymous}. Server-side filtering is independent
        of this — it keys off the cookie/token, not the client's belief.
        ``games``: whose games follow this browser (users.games_data_owner),
        None to keep them the browser's own (password off, anonymous).
        ``account``: whose /userdata this request has (users.request_data_owner),
        or None; the client follows an account only when this names one (with
        the password switched off, every browser is the admin's)."""
        from zimi import manage as _manage

        # The apps this server offers, as the shell stamps them. A browser can
        # show a shell it kept from before the setting changed (Chrome's Back
        # reuses it without asking), and every boot asks here before it draws,
        # so the client corrects its stamp from this (#98).
        apps = _srv.apps_stamp(_srv.apps_shown())
        name = _users.resolve_request_user(self)
        if name:
            # A SECONDARY admin keeps the admin chrome on reload (their session
            # token is restored from storage as the manage Bearer token).
            if _users.is_admin_user(name):
                return self._json(
                    200,
                    {
                        "role": "admin",
                        "name": name,
                        "secondary": True,
                        "account": name,
                        "games": name,
                        "display": _users.display_name(name),
                        "apps": apps,
                    },
                )
            rec = _users.get_user(name)
            allowlist = rec.get("allowlist") if rec else None
            return self._json(
                200,
                {
                    "role": "user",
                    "name": name,
                    "restricted": isinstance(allowlist, list),
                    # Per-user create permission — the client's + button and
                    # Create page consult this (the server gates regardless).
                    "can_create": _users.user_can_create(name),
                    "account": name,
                    "games": name,
                    "display": _users.display_name(name),
                    "apps": apps,
                },
            )

        if (
            _srv.ZIMI_MANAGE
            and _manage._get_manage_password_hash()
            and _manage._check_manage_auth(self) is None
        ):
            resp: dict[str, object] = {
                "role": "admin",
                "name": _manage._get_manage_user() or "admin",
                "account": _users.request_data_owner(self),
                "games": _users.games_data_owner(self),
                "display": _users.display_name(_users.games_data_owner(self)),
                "apps": apps,
            }
            # Ensure the header-less transports (reader iframe, plain-fetch data
            # endpoints) carry admin identity. If this admin was recognised by the
            # password Bearer but has no live admin session cookie yet — first boot
            # after a remembered login, or the cookie expired — mint one now. Boot
            # awaits /whoami before the first /list, so the cookie lands in time. A
            # session-scoped cookie (no Max-Age) keeps the "remember" contract: a
            # non-remembered admin loses it on tab close (its stored Bearer is gone
            # too), while a remembered admin re-mints from the Bearer each boot.
            if not _users.is_admin_session(_users._cookie_token(self)):
                token = _users.create_admin_session()
                return self._json_cookie(200, resp, self._session_cookie(token, False))
            return self._json(200, resp)
        # Anonymous. Expose a first-login hint ONLY when the default username
        # applies — no custom username AND no named users configured. This is
        # not an info leak: "the default username is admin" is in the docs.
        resp = {
            "role": "anonymous",
            "account": _users.request_data_owner(self),
            "games": None,
            "apps": apps,
        }
        if not _manage._get_manage_user() and not _users.list_users():
            resp["default_username"] = "admin"
        # Tell the SPA how the public-access policy shapes its view: ``private``
        # forces the login screen (login_required); ``limited`` just means the
        # library it receives is already filtered server-side (no client action
        # needed, but surfaced for messaging). ``open`` omits the field.
        mode, _ = _users.get_public_access()
        if mode != "open":
            resp["public_access"] = mode
            if mode == "private":
                resp["login_required"] = True
        return self._json(200, resp)

    def _data_owner(self, sent):
        """Whose /userdata this request reaches (users.request_data_owner), and
        the refusal when there is none (401) or it is not the account the
        browser says it follows (409: a tab still on an account another tab
        signed out of; it asks /whoami again rather than write into this one)."""
        name = _users.request_data_owner(self)
        if not name:
            return None, (401, {"error": "sign in required"})
        if sent is not None and str(sent).casefold() != name.casefold():
            return None, (409, {"error": "account_changed"})
        return name, None

    def _query_param(self, key):
        from urllib.parse import parse_qs, urlparse

        got = parse_qs(urlparse(self.path).query).get(key)
        return got[0] if got else None

    def _query_account(self):
        return self._query_param("account")

    def _handle_userdata_get(self):
        """GET /userdata — the signed-in user's own server-stored My-data blob
        (saved store, settings, bookmarks/history/preferences). Every signed-in
        account has one, the primary admin included (users.request_data_owner);
        an anonymous visitor gets 401 and keeps their data in the browser."""
        name, refused = self._data_owner(self._query_account())
        if refused:
            return self._json(*refused)
        return self._json(200, _users.load_user_data(name))

    def _handle_userdata_post(self, data):
        """POST /userdata — the signed-in user's own My-data blob. A user
        can only ever touch their OWN data: the target is the session identity,
        never a name from the body, so there is no cross-user write path.

        Each plain field sent replaces the kept one and a field not sent is
        left alone; ``saved`` (1.12) is merged with the kept store
        (users.sync_user_data), and the merged store comes back, so a device
        takes in what the others wrote in the same trip."""
        data = data if isinstance(data, dict) else {}
        name, refused = self._data_owner(data.pop("account", None))
        if refused:
            return self._json(*refused)
        ok, err, doc = _users.sync_user_data(name, data, by=data.pop("client", None))
        if not ok:
            # Too large is the account's to fix (the device says sync is paused).
            # A file that could not be read is the server's, and passes.
            status = (
                413
                if err.endswith("too large")
                else 503 if err == "read failed" else 400
            )
            return self._json(status, {"error": err})
        return self._json(200, {"status": "ok", "saved": doc["saved"]})

    def _handle_settings_get(self):
        """GET /userdata/settings — the signed-in account's settings, each
        with the revision the server gave it (users.load_settings)."""
        name, refused = self._data_owner(self._query_account())
        if refused:
            return self._json(*refused)
        return self._json(200, _users.load_settings(name))

    def _handle_settings_post(self, data):
        """POST /userdata/settings — {changes: {key: {v}}, fill: bool}: the
        account takes each change at its next revision; ``fill`` (a browser's
        first sync into an account that never held one) only fills what it
        lacks. Answers with the account's settings as kept."""
        data = data if isinstance(data, dict) else {}
        name, refused = self._data_owner(data.get("account"))
        if refused:
            return self._json(*refused)
        ok, err, doc = _users.change_settings(
            name,
            data.get("changes") or {},
            fill_only=bool(data.get("fill")),
            by=data.get("client"),
        )
        if not ok:
            return self._json(503 if err == "write failed" else 400, {"error": err})
        return self._json(200, doc)

    def _games_owner(self, sent):
        """Whose games this request reaches (users.games_data_owner): 401 when no
        one signed in (the browser keeps its own), 409 when not the account the
        browser follows."""
        name = _users.games_data_owner(self)
        if not name:
            return None, (401, {"error": "sign in required"})
        if sent is not None and str(sent).casefold() != name.casefold():
            return None, (409, {"error": "account_changed"})
        return name, None

    def _handle_games_get(self):
        """GET /userdata/games — the signed-in person's games (saves, stats,
        dailies, kept cities), each key with the revision the server gave it."""
        name, refused = self._games_owner(self._query_account())
        if refused:
            return self._json(*refused)
        return self._json(200, _users.GAMES.load(name))

    def _handle_games_post(self, data):
        """POST /userdata/games — {changes: {key: {v}}}, as /userdata/settings:
        each change at the account's next revision. No ``fill``: a browser's
        games adopted into an account go up as ordinary changes and are merged
        there (app.js _gamesFollow). The answer's ``refused`` names any key the
        account would not keep (over its caps), so the browser keeps it."""
        data = data if isinstance(data, dict) else {}
        name, refused = self._games_owner(data.get("account"))
        if refused:
            return self._json(*refused)
        ok, err, doc = _users.GAMES.change(
            name, data.get("changes") or {}, by=data.get("client")
        )
        if not ok:
            return self._json(503 if err == "write failed" else 400, {"error": err})
        return self._json(200, doc)

    def _handle_board_get(self):
        """GET /games/board?page=<game page>&day=<YYYY-MM-DD> — that game's
        boards (users.leaderboard); without ``page``, the day's dailies across
        the server (users.leaderboards_today). For people signed in only: the
        boards name the people on this server."""
        viewer = _users.games_data_owner(self)
        if not viewer:
            return self._json(401, {"error": "sign in required"})
        page, day = self._query_param("page"), self._query_param("day")
        got = (
            _users.leaderboard(page, day, viewer)
            if page
            else _users.leaderboards_today(day, viewer)
        )
        if got is None:
            return self._json(400, {"error": "invalid board"})
        got["you"] = {
            "name": _users.display_name(viewer),
            "on": _users.on_boards(_users.GAMES.load(viewer)["settings"]),
        }
        return self._json(200, got)

    def _handle_display_post(self, data):
        """POST /account/display — {display}: what the signed-in person is called
        on this server's games (users.set_display_name; empty: their account's
        name). 409 when someone else is called that already."""
        data = data if isinstance(data, dict) else {}
        name, refused = self._games_owner(data.get("account"))
        if refused:
            return self._json(*refused)
        ok, err, shown = _users.set_display_name(name, data.get("display"))
        if not ok:
            return self._json(
                409 if err == "name taken" else 503 if err == "write failed" else 400,
                {"error": err},
            )
        return self._json(200, {"display": shown})

    def _handle_debuglog_post(self, data):
        """POST /debuglog: {client, events: [...]} from a window while the server's
        debug log is on (debuglog.py). People signed in only; off, there is no such route.
        """
        if not _debuglog.enabled():
            return self._json(404, {"error": "not found"})
        name = _users.request_data_owner(self)
        if not name:
            return self._json(401, {"error": "sign in required"})
        retry_after = self._api_retry_after()
        if retry_after > 0:
            return self._json_rate_limited(retry_after)
        data = data if isinstance(data, dict) else {}
        kept = _debuglog.append(
            name, _asset_version(), data.get("client"), data.get("events")
        )
        return self._json(200, {"kept": kept})

    def _handle_events(self):
        """GET /events — what an open window should hear as server-sent
        events, one ``change`` event ({"topic", "by"}) per change, for as long
        as the window keeps it open (changes.py): every window hears the
        library change, a signed-in one its account's changes too (sent with
        ``account``, which must be the one signed in). A ``tick`` every
        _EVENTS_HEARTBEAT_S keeps proxies from closing a quiet stream and
        finds a window that went away; each says which build of the page this
        server serves (``build``), so a window still on an older one, after a
        deploy, knows to update. The stream ends after _EVENTS_MAX_S and the
        browser opens a new one (``retry``), so no thread waits forever on a
        client that vanished without a word. A private library refuses an
        anonymous window before it gets here (_private_access_block)."""
        account = self._query_account()
        if account is None:
            name = _users.request_data_owner(self)
        else:
            name, refused = self._data_owner(account)
            if refused:
                return self._json(*refused)
        ip = self._client_ip()
        if not _events_enter(
            ip, per_client=RATE_LIMIT_EXPLICIT or not self._is_direct_private_client()
        ):
            with _metrics_lock:
                _metrics["rate_limited"] += 1
            return self._json(
                429,
                {"error": "too many open streams", "retry_after": _EVENTS_FULL_RETRY_S},
                retry_after=_EVENTS_FULL_RETRY_S,
            )
        try:
            self._stream_events(name)
        finally:
            _events_leave(ip)

    def _stream_events(self, name):
        """The stream itself, for the account ``name`` (the caller counts it)."""
        after = _changes.resume_from(
            self._query_param("since") or self.headers.get("Last-Event-ID")
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store, no-transform")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.close_connection = True

        # Every write carries the stream's place (``id``), which the window
        # keeps and sends back on reopening; a ``tick`` says only that.
        def tick():
            # The build the page is, and whether the server keeps a debug log now.
            return json.dumps(
                {"build": _asset_version(), "debuglog": _debuglog.enabled()}
            ).encode()

        place = _changes.place(max(after, 0)).encode()
        self.wfile.write(
            b"retry: %d\nid: %s\nevent: tick\ndata: %s\n\n"
            % (_EVENTS_RETRY_MS, place, tick())
        )
        self.wfile.flush()
        ends = time.monotonic() + _EVENTS_MAX_S
        beat = time.monotonic() + _EVENTS_HEARTBEAT_S
        while time.monotonic() < ends:
            after, got = _changes.wait_marked(
                after, name, min(_EVENTS_PEER_CHECK_S, _EVENTS_HEARTBEAT_S)
            )
            if not got:
                if _peer_gone(self.connection):
                    return
                if time.monotonic() < beat:
                    continue
            beat = time.monotonic() + _EVENTS_HEARTBEAT_S
            place = _changes.place(after).encode()
            # Each change carries its own place, so a drop after one resumes just after it.
            out = b"".join(
                b"id: %s\nevent: change\ndata: %s\n\n"
                % (
                    _changes.place(seq).encode(),
                    json.dumps(c, separators=(",", ":")).encode(),
                )
                for seq, c in got
            )
            self.wfile.write(
                out or b"id: %s\nevent: tick\ndata: %s\n\n" % (place, tick())
            )
            self.wfile.flush()

    def log_message(self, format, *args):
        # Light logging: errors + slow requests. Suppress 200/304 noise.
        if len(args) >= 2 and str(args[1]) in ("200", "304"):
            return
        # Idle keep-alive reaping: stdlib logs "Request timed out: ..." at INFO
        # every time a parked HTTP/1.1 connection (reverse proxy, uptime
        # monitor) hits ZimHandler.timeout. Routine, not an error — drop to
        # debug so it doesn't spam the log every ~30s.
        if isinstance(format, str) and format.startswith("Request timed out"):
            log.debug(format, *args)
            return
        log.info(format, *args)
