"""StreetZim's regions, from where StreetZim publishes them.

StreetZim (https://streetzim.web.app) builds offline OpenStreetMap ZIMs with
vector tiles, and on many regions satellite imagery, terrain and routing
data. It is not in the Kiwix catalog; each region is an item on the Internet
Archive named ``streetzim-<region>``, holding one or more dated
``osm-<region>-YYYY-MM-DD.zim`` files. This module turns those items into
catalog entries shaped like Kiwix's, so the Maps category can list them
behind a toggle and the ordinary download path can fetch them.

The listing is cached on disk and served stale while a refresh runs, the
same rule the Kiwix catalog follows: a machine that was online once keeps
what it saw, and a machine that never was sees an honest nothing rather
than an error.
"""

import json
import logging
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from zimi import server as _srv
from zimi import snapcache

log = logging.getLogger("zimi")

IA_SEARCH_URL = (
    "https://archive.org/advancedsearch.php?q=identifier%3Astreetzim*"
    "&fl%5B%5D=identifier&fl%5B%5D=title&fl%5B%5D=description"
    "&fl%5B%5D=publicdate&rows=500&output=json"
)
IA_METADATA_URL = "https://archive.org/metadata/{identifier}"
IA_DOWNLOAD_URL = "https://archive.org/download/{identifier}/{filename}"
CACHE_FILENAME = "streetzim_catalog.json"
SNAPSHOT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "streetzim-snapshot.json.gz")
CACHE_TTL_S = 24 * 3600
# The cache's shape. 2: items carry StreetZim's group, which "download the world" reads. A cache of another shape is
# read as no cache, so the shipped listing answers while a refresh runs.
CACHE_FORMAT = 2
FETCH_TIMEOUT_S = 20
JSON_MAX_BYTES = 8 * 1024 * 1024  # one Archive search or item-metadata answer; a larger one is refused
_WORKERS = 8
# A second build on the same day carries a letter: osm-canada-2026-10-24b.zim.
_ZIM_RE = re.compile(r"^osm-(?P<region>.+?)-(?P<date>\d{4}-\d{2}-\d{2}[a-z]?)\.zim$")
# The badges StreetZim shows on its download page, in its order: (badge id,
# the item's metadata key, a plain label for the summary). Each is a yes/no
# flag on the Archive item.
_BADGES = (
    ("routing", "streetzim_routing", "routing"),
    ("overture", "streetzim_overture", "place info"),
    ("terrain", "streetzim_terrain", "terrain"),
    ("satellite", "streetzim_satellite", "satellite imagery"),
    ("wikidata", "streetzim_wikidata", "Wikipedia links"),
    ("photo_search", "streetzim_photo_search", "photo search"),
)
# StreetZim's own page sorts its maps into five groups. The Archive items
# say nothing of them, so they are read from that page (best effort).
SITE_URL = "https://streetzim.web.app/"
SITE_MAX_BYTES = 4 * 1024 * 1024  # the listing page read for its groups
GROUP_COUNT = 5
_TIER_SPLIT = '<h3 class="maps-tier-header">'
_SITE_ITEM_RE = re.compile(r"archive\.org/download/(streetzim-[A-Za-z0-9._-]+)/")
_DOWNLOAD_RE = re.compile(
    r"^https://archive\.org/download/(?P<identifier>streetzim-[A-Za-z0-9._-]+)/"
    r"(?P<file>osm-.+?-\d{4}-\d{2}-\d{2}[a-z]?\.zim)$"
)
IA_TORRENT_URL = "https://archive.org/download/{identifier}/{identifier}_archive.torrent"

_lock = threading.Lock()
_refreshing = False


def _cache_path():
    return os.path.join(_srv.ZIMI_DATA_DIR, CACHE_FILENAME)


def _user_agent():
    return f"Zimi/{_srv.ZIMI_VERSION} (+https://github.com/epheterson/Zimi)"


def _get_json(url, timeout=FETCH_TIMEOUT_S):
    return json.loads(snapcache.fetch_bytes(url, JSON_MAX_BYTES, timeout).decode("utf-8", "replace"))


def _truthy(value):
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def humanize_region(region):
    """``silicon-valley`` -> ``Silicon Valley``; ``washington-dc`` -> ``Washington DC``."""
    words = []
    for w in region.replace("_", "-").split("-"):
        if not w:
            continue
        words.append(
            w.upper() if w in ("dc", "nyc", "uk", "usa", "uae", "nz", "us") else w.capitalize()
        )
    return " ".join(words)


def parse_site_groups(html):
    """``{identifier: group}`` from StreetZim's download page, group 0..4 in
    the order the page lists them (continents first, then multi-country
    regions, countries, US sub-regions, states and cities). Empty when the
    page is not what it was."""
    groups = {}
    for tier, chunk in enumerate(html.split(_TIER_SPLIT)[1:]):
        if tier >= GROUP_COUNT:
            break
        for identifier in _SITE_ITEM_RE.findall(chunk):
            groups.setdefault(identifier, tier)
    return groups


def fetch_site_groups(timeout=FETCH_TIMEOUT_S):
    """The groups, or ``{}`` when the page cannot be read: a listing without
    groups is still a listing."""
    try:
        req = urllib.request.Request(SITE_URL, headers={"User-Agent": _user_agent()})
        with urllib.request.urlopen(req, timeout=timeout, context=_srv.SSL_CTX) as resp:
            return parse_site_groups(resp.read(SITE_MAX_BYTES).decode("utf-8", "replace"))
    except Exception as e:
        log.debug("streetzim: site groups unavailable: %s", e)
        return {}


def is_map_file(filename):
    """A StreetZim build's file name (osm-<region>-YYYY-MM-DD.zim)."""
    return bool(_ZIM_RE.match(filename or ""))


def torrent_for_url(url):
    """``(torrent_url, filename)`` for a StreetZim download URL on the
    Archive, else None. The Archive's torrent for the item lists every dated
    build in it and the Archive itself as a web seed; the caller selects the
    one file."""
    m = _DOWNLOAD_RE.match(url or "")
    if not m:
        return None
    return (
        IA_TORRENT_URL.format(identifier=m.group("identifier")),
        urllib.parse.unquote(m.group("file")),
    )


def torrent_url_for_file(filename):
    """The Archive torrent that holds an installed map's file, found by the
    map's name in the listing already on hand (never a fetch), else by the
    naming rule (osm-<region> is item streetzim-<region>)."""
    m = _ZIM_RE.match(filename or "")
    if not m:
        return None
    name = "osm-" + m.group("region")
    items, _source, _as_of, _refreshing = get(allow_refresh=False)
    identifier = next(
        (i.get("identifier") for i in items if i.get("name") == name and i.get("identifier")),
        None,
    )
    return IA_TORRENT_URL.format(identifier=identifier or "streetzim-" + m.group("region"))


def item_from_metadata(identifier, meta, search_row=None, group=None):
    """One catalog entry from an Internet Archive item's metadata, or None
    when the item holds no StreetZim map. Picks the newest dated file."""
    files = meta.get("files") or []
    best = None
    for f in files:
        name = f.get("name") or ""
        m = _ZIM_RE.match(name)
        if not m:
            continue
        if best is None or m.group("date") > best[0]:
            best = (m.group("date"), m.group("region"), name, int(f.get("size") or 0))
    if best is None:
        return None
    date, region, filename, size = best
    md = meta.get("metadata") or {}
    on = [(bid, label) for bid, key, label in _BADGES if _truthy(md.get(key, ""))]
    badges = [bid for bid, _ in on]
    features = [label for _, label in on]
    title = humanize_region(region)
    described = ""
    if search_row and search_row.get("description"):
        described = str(search_row["description"])
    elif md.get("description"):
        described = str(md["description"])
    described = re.sub(r"<[^>]+>", " ", described)
    described = re.sub(r"\s+", " ", described).strip()
    summary = "OpenStreetMap, vector tiles rendered on the device"
    if features:
        summary += ", with " + ", ".join(features)
    summary += ". Built by StreetZim."
    if described and len(described) < 300:
        summary = described
    entry = {
        "name": "osm-" + region,
        "title": title,
        "summary": summary,
        "category": "maps",
        "language": "eng",
        "size_bytes": size,
        "file": filename,
        "date": date,
        "download_url": IA_DOWNLOAD_URL.format(
            identifier=identifier, filename=urllib.parse.quote(filename)
        ),
        "source": "streetzim",
        "features": features,
        "badges": badges,
        "identifier": identifier,
    }
    if group is not None:
        entry["group"] = group
    return entry


def fetch_live():
    """Every StreetZim region on the Internet Archive, newest file each.
    Raises on a failed listing; a single item that fails is skipped."""
    listing = _get_json(IA_SEARCH_URL)
    rows = (listing.get("response") or {}).get("docs") or []
    ids = [r.get("identifier") for r in rows if r.get("identifier")]
    by_id = {r.get("identifier"): r for r in rows}
    groups = fetch_site_groups()
    offered = [i for i in ids if i in groups]
    if offered and len(offered) * 2 >= len(ids):
        # The page is StreetZim's own list of maps it offers: an Archive item it leaves out is a test or a mirror.
        # A page that names under half of the listing only partly parsed: it filters nothing.
        ids = offered

    def one(identifier):
        try:
            meta = _get_json(IA_METADATA_URL.format(identifier=identifier))
            return item_from_metadata(identifier, meta, by_id.get(identifier), groups.get(identifier))
        except Exception as e:
            log.debug("streetzim: %s skipped: %s", identifier, e)
            return None

    items = []
    with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
        for item in pool.map(one, ids):
            if item:
                items.append(item)
    items.sort(key=lambda i: i["title"])
    return items


def _read_cache():
    try:
        with open(_cache_path(), encoding="utf-8") as f:
            payload = json.load(f)
        items = payload.get("items")
        if isinstance(items, list) and payload.get("format") == CACHE_FORMAT:
            return items, float(payload.get("fetched_at") or 0)
    except (OSError, ValueError, AttributeError):
        pass
    return None, 0.0


def _write_cache(items):
    _srv._atomic_write_json(_cache_path(), {"format": CACHE_FORMAT, "fetched_at": time.time(), "items": items})


def refresh():
    """Fetch live and replace the cache wholesale. Returns the items, or
    None when the fetch failed (the cache is left as it was)."""
    global _refreshing
    with _lock:
        if _refreshing:
            return None
        _refreshing = True
    try:
        items = fetch_live()
        if items:
            _write_cache(items)
            log.info("StreetZim catalog: %d regions", len(items))
        return items
    except Exception as e:
        log.info("StreetZim catalog not refreshed: %s", e)
        return None
    finally:
        with _lock:
            _refreshing = False


def _offline():
    """The operator's promise that nothing reaches out, read where the rest
    of Zimi reads it."""
    from zimi import p2p

    return bool(p2p.is_offline())


def _read_snapshot():
    """The listing shipped in the package, for a machine that has never
    reached the Archive. ``(items, built_at)`` or ``(None, "")``."""
    import gzip

    try:
        with gzip.open(SNAPSHOT_PATH, "rt", encoding="utf-8") as f:
            payload = json.load(f)
        items = payload.get("items")
        if isinstance(items, list):
            return items, str(payload.get("built_at") or "")
    except (OSError, ValueError):
        pass
    return None, ""


def write_snapshot(path, items, built_at):
    """Reproducible bytes: no filename or mtime in the gzip header, so an
    unchanged listing rebuilds byte for byte (the file is committed)."""
    import gzip

    payload = json.dumps({"built_at": built_at, "items": items}, ensure_ascii=False, sort_keys=True)
    with open(path, "wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
            gz.write(payload.encode("utf-8"))


def get(allow_refresh=True):
    """``(items, source, as_of, refreshing)``. Cached items at once; a
    stale or missing cache kicks a background refresh when allowed."""
    items, fetched_at = _read_cache()
    stale = items is None or (time.time() - fetched_at) > CACHE_TTL_S
    if stale and allow_refresh and not _offline():
        with _lock:
            busy = _refreshing
        if not busy:
            threading.Thread(
                target=refresh, name="streetzim-catalog", daemon=True
            ).start()
    if items is None:
        shipped, built_at = _read_snapshot()
        if shipped:
            return shipped, "snapshot", built_at, _refreshing
        return [], "none", "", _refreshing
    as_of = time.strftime("%Y-%m-%d", time.gmtime(fetched_at)) if fetched_at else ""
    return items, "cache", as_of, _refreshing


# The tier StreetZim lists its continent-sized builds in.
CONTINENT_GROUP = 0
# A name suffix that marks a build as a smaller edition of the same area: a
# Light build drops imagery, and the Antarctica Polar build is the south pole
# drawn in its own projection (a 1 GB cut without place info or Wikipedia
# links) beside the full Antarctica map. When the full build is in the same
# tier it already covers that ground, so the variant is not queued; a variant
# with no full sibling stays.
_EDITION_SUFFIXES = ("-light", "-polar")


def _installed_current(item, installed):
    """Whether the installed copy of this region is at least this item's build.
    ``installed`` maps an installed map's short name (osm-<region>) to its
    build date ('' when unknown, which counts as current)."""
    key = item.get("name") or ""
    if key not in installed:
        return False
    have = installed[key] or ""
    return not have or have[:10] >= (item.get("date") or "")[:10]


def _inside(box, lng, lat):
    w, so, e, n = box
    return so <= lat <= n and ((w <= lng <= e) if w <= e else (lng >= w or lng <= e))


def _overlapping(item, installed):
    """Names of installed maps whose centre lies inside this map's box (a country
    inside a continent), the map itself excluded."""
    from zimi import mapregions

    box = mapregions.bounds_for(item.get("name") or "")
    if not box or mapregions.is_world(box):
        return []
    out = []
    for name in installed:
        other = mapregions.bounds_for(name)
        if name == item.get("name") or not other:
            continue
        w, so, e, n = other
        lng = (w + e) / 2 if w <= e else ((w + e + 360) / 2 + 180) % 360 - 180
        if _inside(box, lng, (so + n) / 2):
            out.append(name)
    return out


def world_selection(items, installed=None):
    """The maps one "download the world" action queues: every continent-tier
    region, less a Light or Polar edition whose full build is also in the
    tier, less a region already installed at the current build. Returns
    ``{"items": [...], "count", "bytes", "skipped_installed"}``."""
    tier = [i for i in items if i.get("group") == CONTINENT_GROUP]
    names = {i.get("name") for i in tier}
    installed = installed or {}
    chosen, have, have_titles = [], 0, []
    for item in tier:
        name = item.get("name") or ""
        if any(name.endswith(s) and name[: -len(s)] in names for s in _EDITION_SUFFIXES):
            continue
        if _installed_current(item, installed):
            have += 1
            have_titles.append(item.get("title") or name)
            continue
        chosen.append(item)
    chosen.sort(key=lambda i: i.get("title") or "")
    titles = {i.get("name"): i.get("title") or i.get("name") for i in items}
    chosen = [
        dict(i, overlaps=sorted(titles.get(n, n) for n in _overlapping(i, installed)))
        for i in chosen
    ]
    return {
        "items": chosen,
        "count": len(chosen),
        "bytes": sum(int(i.get("size_bytes") or 0) for i in chosen),
        "skipped_installed": have,
        "installed_titles": sorted(have_titles),
    }


def _reset_for_tests():
    global _refreshing
    _refreshing = False
