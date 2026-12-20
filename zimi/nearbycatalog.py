"""This library as a Kiwix-shaped OPDS catalog, for the Zimis nearby.

A Zimi pointed at ``http://<this>/catalog/search`` reads it with the parser it
already has for Kiwix's feed: one entry per shared ZIM, an acquisition link to
this server's ``/dl/<file>`` (length = bytes) and, when the file's .torrent is
held (Mirror keeps them), a second link to ``/torrent/<file>.torrent``.

Nothing here reads the disk beyond one ``stat`` and one ``listdir`` of the
torrent folder: the entries come from the library listing the server already
holds, and the feed is built once per library change.
"""

import os
import re
import string
import threading
import time
from urllib.parse import quote
from xml.sax.saxutils import escape, quoteattr

from zimi import server as _srv
from zimi.safety import join_inside

OPDS_ACQUISITION = "http://opds-spec.org/acquisition/open-access"
TORRENT_MIME = "application/x-bittorrent"
ZIM_MIME = "application/x-zim"
FEED_MIME = "application/atom+xml;profile=opds-catalog;kind=acquisition"

# The Kiwix flavour words: the last part of a file's base name.
_FLAVOURS = {"maxi", "mini", "nopic", "nodet", "novid", "noimages", "nosurvey"}
# A Host header worth echoing into a link: host (or [v6]) and a port.
_HOST_RE = re.compile(r"^(?:[A-Za-z0-9.\-]+|\[[0-9A-Fa-f:.]+\])(?::\d{1,5})?$")
_ZIM_NAME_CHARS_RE = re.compile(r"[\w.\-]+")

_lock = threading.Lock()
_built = {"key": None, "entries": []}


def validate_zim_filename(filename):
    """Validate a .zim filename for safe use as a download destination or a
    torrent name. Returns (clean_basename, None) or (None, error). Strips any
    directory component so a crafted name can never escape its folder."""
    filename = os.path.basename(filename or "")
    if not filename or ".." in filename:
        return None, "Invalid filename in URL"
    if not filename.endswith(".zim"):
        return None, "Only .zim files can be downloaded"
    if not _ZIM_NAME_CHARS_RE.fullmatch(filename):
        return None, "Invalid characters in filename"
    return filename, None


def torrent_file_path(filename):
    """Where the .torrent of ``filename`` is held (whether or not it is)."""
    return join_inside(_srv.torrents_dir(), os.path.basename(filename) + ".torrent")


def torrent_path(filename):
    """The held .torrent of ``filename`` (a ZIM file name), or None. The name
    is checked as a plain file name before it is joined to anything."""
    clean, err = validate_zim_filename(filename)
    if err or clean != filename:
        return None
    path = torrent_file_path(filename)
    return path if os.path.isfile(path) else None


def read_torrent_file(path):
    """The bytes of a .torrent at ``path``; empty when it cannot be read or is
    larger than a torrent may be."""
    try:
        with open(path, "rb") as f:
            data = f.read(_srv.TORRENT_MAX_BYTES + 1)
    except OSError:
        return b""
    return b"" if len(data) > _srv.TORRENT_MAX_BYTES else data


def read_torrent(filename):
    """The held .torrent of ``filename`` as bytes; empty when none is held,
    the name is not a plain ZIM file name, or the file is oversize."""
    path = torrent_path(filename)
    return read_torrent_file(path) if path else b""


def _day(date):
    """``2024-01`` or ``2024-01-05`` as a full day; epoch when there is none."""
    if not date:
        return "1970-01-01"
    date = date.rstrip(string.ascii_lowercase)  # a reissue letter is no part of the day
    return date + "-01" if len(date) == 7 else date[:10]


def split_name(filename):
    """(name, flavour, date) of ``wikipedia_en_all_maxi_2024-01.zim``."""
    base, date = _srv._extract_zim_date(filename)
    head, _, tail = base.rpartition("_")
    if head and tail in _FLAVOURS:
        return head, tail, date or ""
    return base, "", date or ""


def base_url(host_header):
    """``http://host:port`` from the request's Host header; empty (relative
    links) when the header is missing or not a plain host."""
    host = (host_header or "").strip()
    return "http://" + host if _HOST_RE.match(host) else ""


def _shared(listing):
    for z in listing or []:
        if z.get("name") in _srv.DATA_PACKS or z.get("parts") or not z.get("file"):
            continue
        yield z


def _link(href, mime, length=None):
    attrs = "rel=%s type=%s href=%s" % (
        quoteattr(OPDS_ACQUISITION),
        quoteattr(mime),
        quoteattr(href),
    )
    if length is not None:
        attrs += " length=%s" % quoteattr(str(length))
    return "<link %s/>" % attrs


# What an entry shows: a change to any of it rebuilds the cached feed.
_FEED_FIELDS = (
    "file", "size_bytes", "title", "description", "language", "category",
    "article_count", "zimi_export",
)


def _entry(z, base, held):
    filename = z["file"]
    name, flavour, date = split_name(filename)
    out = [
        "<entry>",
        "<id>urn:zimi:%s</id>" % escape(filename),
        "<title>%s</title>" % escape(str(z.get("title") or name)),
        "<updated>%sT00:00:00Z</updated>" % _day(date),
        "<name>%s</name>" % escape(name),
        "<summary>%s</summary>" % escape(str(z.get("description") or "")),
        "<language>%s</language>" % escape(str(z.get("language") or "")),
        "<flavour>%s</flavour>" % escape(flavour),
    ]
    if z.get("category"):
        out.append("<category>%s</category>" % escape(str(z["category"])))
    if z.get("article_count") is not None:
        out.append("<articleCount>%d</articleCount>" % int(z["article_count"]))
    if z.get("zimi_export"):
        out.append("<zimiExport>true</zimiExport>")
    if date:
        out.append("<dc:issued>%s</dc:issued>" % _day(date))
    out.append(_link(base + "/dl/" + quote(filename), ZIM_MIME, int(z.get("size_bytes") or 0)))
    if filename + ".torrent" in held:
        out.append(_link(base + "/torrent/" + quote(filename + ".torrent"), TORRENT_MIME))
    out.append("</entry>")
    return "".join(out)


def _entries(host_header):
    """Every shared entry as Atom text, rebuilt only when the library, the
    torrent folder or the address it is read at changed."""
    base = base_url(host_header)
    listing = _srv.list_zims()
    try:
        tstamp = os.stat(_srv.torrents_dir()).st_mtime_ns
    except OSError:
        tstamp = 0
    key = (
        base,
        tstamp,
        tuple(tuple(z.get(k) for k in _FEED_FIELDS) for z in listing),
    )
    with _lock:
        if _built["key"] == key:
            return _built["entries"]
    try:
        held = set(os.listdir(_srv.torrents_dir())) if tstamp else set()
    except OSError:
        held = set()
    entries = [_entry(z, base, held) for z in _shared(listing)]
    with _lock:
        _built["key"] = key
        _built["entries"] = entries
    return entries


def feed_xml(host_header="", start=0, count=None):
    """The catalog as OPDS (Atom) bytes, paged the way Kiwix's catalog is:
    `start` entries skipped, at most `count` returned (no count, or a negative
    one, means all). totalResults is the whole library, itemsPerPage what this
    page holds."""
    entries = _entries(host_header)
    start = max(0, start)
    page = entries[start:] if count is None or count < 0 else entries[start : start + count]
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<feed xmlns="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/terms/"'
        ' xmlns:opds="http://opds-spec.org/2010/catalog">',
        "<id>urn:zimi:catalog</id>",
        "<title>Zimi library</title>",
        "<updated>%s</updated>" % time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "<totalResults>%d</totalResults>" % len(entries),
        "<startIndex>%d</startIndex>" % start,
        "<itemsPerPage>%d</itemsPerPage>" % len(page),
    ]
    parts += page
    parts.append("</feed>")
    return "".join(parts).encode("utf-8")
