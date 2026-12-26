"""Zimi's own ZIMs: real ZIM files committed in the package
(``zimi/builtin/<name>_<YYYY-MM>.zim``), served as the library's last tier, and attached
to each release so anyone can download them for Kiwix or any other reader.

Each is built from source by ``python -m zimi.ownzims``: a folder under
``zimi/builtin/<folder>/``, or a folder staged from files that live elsewhere
in the package (the Almanac's pages are the ones Zimi serves, see
almanacstage.py). A build is skipped when the source has not changed since
the committed file was made: the source's hash is committed beside it
(``<name>_<YYYY-MM>.zim.source``), so a ZIM's bytes change only when its source did.
The month in the name is when the content last changed, Kiwix style, so a
release that leaves a ZIM alone ships the same file under the same name, and
the library serves it under its name without the month (/w/zimi_games/...).

The pin (``zimi/builtin/pins.json``) names the file and sha256 each install
ships; ``build()`` rewrites it with every new file, so a ZIM release changes
its pin in the same commit. Source may run ahead of the committed file: CI
always checks the bytes against the pin (``--pins``), and checks the file
against its source (``--check``) only when a pull request changes the pin.

Nothing is built while Zimi runs: the scan finds the committed files, so
every install kind (Docker, desktop, pip, zimi-mcp) serves the same bytes a
download gets. ``ZIMI_BUILTIN_ZIMS=0`` serves none.
"""

import collections
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from zimi.libzimcompat import entry_by_id
from zimi.zimdate import ZIM_DATE

#: ``folder``: its source under zimi/builtin/; ``name``: the file it becomes;
#: ``category``: its Home section (both are "Zimi": one place for what Zimi makes, a name in
#: every language, never "Gaming & Fandom" or "Education"); ``stage``: None for a plain folder, else a
#: function writing the folder to build into an empty directory. The source's
#: zimi.txt names it (title, description, language, tags, icon) and tags it
#: OWN_TAG, so the library never mistakes it for something the person made.
Own = collections.namedtuple("Own", "folder name category stage", defaults=(None,))


def _stage_almanac(dest):
    from zimi import almanacstage

    almanacstage.stage(dest)


def _stage_games(dest):
    """The Games' folder as it is, plus Zimi's footer and the kit's stylesheets from static/ (one definition for Home, the Games and the Almanac)."""
    from zimi import almanacstage

    shutil.copytree(os.path.join(SOURCE_ROOT, "games"), dest, dirs_exist_ok=True)
    almanacstage.copy_shared(dest)


OWN = (
    Own("games", "zimi_games", "Zimi", _stage_games),
    Own("almanac", "zimi_almanac", "Zimi", _stage_almanac),
)
#: The folder a staged source is built in, when it is not the served name: the folder becomes the ZIM's Name
#: (zimi_eng_<folder>), and a library knows a newer copy of the same book by its Name, so it never changes. The
#: Games were built straight from builtin/games before they were staged.
STAGED_FOLDER = {"zimi_games": "games"}
OWN_TAG = "zimi:own"
# The ZIM's Title is "Zimi <thing>" (zimi.txt in each source folder is its one definition; the Almanac's flavours and
# the HD tile builds read it from there); inside Zimi it is just the thing.
_BRAND_PREFIX = "Zimi "


def display_title(title):
    """The name Zimi shows for one of its own ZIMs ("Zimi Games" -> "Games")."""
    return title[len(_BRAND_PREFIX):] if title.startswith(_BRAND_PREFIX) else title



SOURCE_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "builtin")
#: Where the built files are committed. A module global so tests build elsewhere.
OUT_DIR = SOURCE_ROOT
_STAMP_EXT = ".source"  # beside the ZIM: the hash of the source it was built from
_HASH_CHUNK = 1 << 16
PINS_FILE = "pins.json"  # in OUT_DIR: {name: {"file", "sha256"}}, what every install ships


def enabled():
    return os.environ.get("ZIMI_BUILTIN_ZIMS", "1").strip().lower() not in (
        "0",
        "false",
        "no",
        "off",
    )


def zim_path(own):
    """The committed file for ``own`` (the newest month, should two be
    around), or None when none is built."""
    pat = re.compile(re.escape(own.name) + _DATED)
    try:
        names = sorted(n for n in os.listdir(OUT_DIR) if pat.match(n))
    except OSError:
        return None
    return os.path.join(OUT_DIR, names[-1]) if names else None


#: ``_2026-10.zim``, then ``_2026-10a.zim`` for a second release that month (Kiwix's letter)
_DATED = r"_" + ZIM_DATE + r"\.zim$"


def _released(path):
    """Whether a release tag already carries this file, so its name is spent."""
    try:
        rel = os.path.relpath(path, SOURCE_ROOT)
        run = lambda *a: subprocess.run(
            ("git",) + a, cwd=SOURCE_ROOT, capture_output=True, text=True, timeout=30
        ).stdout.strip()
        # Any tag's history that adds this path: a release merged by squash added it in its own commit, not this branch's.
        return bool(
            run("log", "--tags", "--diff-filter=A", "--format=%H", "-1", "--", rel)
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        # ValueError: on Windows a path on another drive has no relpath; it is no file of this repo's tags
        return False


def _new_path(own, old):
    """This month's name. Within one month the name holds until a release
    has shipped it; the next change after that takes the next letter."""
    month = datetime.date.today().strftime("%Y-%m")
    tag = month
    m = old and re.search(r"_(\d{4}-\d{2})([a-z]?)\.zim$", old)
    if m and m.group(1) == month:
        letter = m.group(2)
        if not _released(old):
            tag = month + letter
        else:
            tag = month + chr(min(ord(letter or "`") + 1, ord("z")))
    return os.path.join(OUT_DIR, "%s_%s.zim" % (own.name, tag))


#: The prefs key (manage._read_app_update_prefs) holding the names an admin
#: removed from this server. The file stays in the package; the scan skips it.
#: Not the apps switch: that hides an app's tile and leaves the ZIM in search,
#: Discover and Random, and ZIMI_APPS can lock it; this takes the ZIM out of
#: the library entirely, and only the admin's own click puts it back.
REMOVED_KEY = "own_removed"


def removed():
    """The names (``zimi_games``) an admin removed from this server."""
    try:
        from zimi import manage

        saved = manage._read_app_update_prefs().get(REMOVED_KEY)
    except ImportError:  # zimi-mcp ships no Manage
        return frozenset()
    names = {o.name for o in OWN}
    return (
        frozenset(n for n in saved if isinstance(n, str) and n in names)
        if isinstance(saved, list)
        else frozenset()
    )  # a hand-edited file may hold anything


_removed_lock = threading.Lock()  # one read-then-write of the list at a time


def set_removed(name, gone):
    """Remove (``gone``) or add back one of these ZIMs. False for a name that
    is not one of them."""
    if name not in {o.name for o in OWN}:
        return False
    from zimi import manage

    with _removed_lock:
        now = set(removed())
        (now.add if gone else now.discard)(name)
        manage._write_app_update_prefs(
            **{REMOVED_KEY: [o.name for o in OWN if o.name in now]}
        )
    return True


def is_own_path(path):
    """Whether ``path`` is one of the package's own files: it lives in the
    package's builtin folder. A file of the same name anywhere else (a copy
    someone put in their library) is an ordinary ZIM."""
    return bool(path) and os.path.dirname(os.path.abspath(path)) == os.path.abspath(
        OUT_DIR
    )


#: Folders of an own ZIM the phone does not keep ahead of time. None: the games' puzzle files and thumbnails are kept with
#: the rest (a game opens with no signal whether or not it was played before); the worker decides whether this device keeps
#: anything ahead (sw.js keepOwnAhead).
OFFLINE_SKIP = ()
_offline_cache = {}  # name -> (file identity, manifest)
_offline_lock = threading.Lock()
_OFFLINE_RUN = 64  # entries read per hold of the library lock
#: A file's content key in the list: the first hex digits of its sha256. The phone checks a copy it holds the same way
#: (sw.js contentKey), so a file a deploy did not change is never fetched again.
OFFLINE_HASH_HEX = 16
#: Folders kept with the first things (a game needs them the moment it starts: the board engines, the chess and go
#: data, ZimCity's engine) and the strings every page falls back to.
_OFFLINE_EARLY_DIRS = ("engines", "data", "zimcity")
_OFFLINE_EARLY_FILES = ("text/en.json",)
#: Kept last: the shelf's pictures (the shelf draws without them).
_OFFLINE_LATE_DIRS = ("thumbs",)
_PAGE_REF = re.compile(rb"""<(?:script|link)\b[^>]*?\b(?:src|href)=["']([^"':?#]+)""", re.I)
_EMPTY_MANIFEST = {"version": "", "paths": [], "hashes": [], "gone": False}


def _offline_rank(rel, front):
    """Where a file comes in the keeping order: the front page and what it names first, then what every game shares
    and the pages (a page after the scripts it runs, so a page that is here is a page that starts), then the other
    strings and the puzzles, then the pictures."""
    top = rel.split("/", 1)[0] if "/" in rel else ""
    if rel in front:
        rank = 0
    elif top == "" or top in _OFFLINE_EARLY_DIRS or rel in _OFFLINE_EARLY_FILES:
        rank = 1
    elif top in _OFFLINE_LATE_DIRS:
        rank = 3
    else:
        rank = 2
    return (rank, rel.endswith(".html"), rel)


def offline_manifest(name):
    """What the phone keeps so an own ZIM opens with no signal (``GET /own-offline``): ``paths``, the address of each
    page, script, style, engine, puzzle and picture (less OFFLINE_SKIP) in the order to keep them; ``hashes``, each
    one's content key beside it; ``version``, one key for the whole list. A phone keeps a new version file by file,
    fetching only the files whose key changed. Empty when the ZIM is not in this request's library; ``gone`` says
    whether that is because the server has it for no one (removed, deleted), the one case a phone drops what it kept: a
    request that may not see it (signed out, another account) leaves the phone's copy alone. Read once per file, then
    from memory.
    """
    from zimi import server as _srv

    path = _srv.get_zim_files().get(name)
    if not path or not any(o.name == name for o in OWN):
        own = any(o.name == name for o in OWN)
        return dict(_EMPTY_MANIFEST, gone=own and name not in _srv.all_zim_files())
    st = os.stat(path)
    ident = (path, st.st_size, st.st_mtime_ns)
    with _offline_lock:
        hit = _offline_cache.get(name)
        if hit and hit[0] == ident:
            return hit[1]
    keys, front = {}, set()
    with _srv._zim_lock:
        archive = _srv.get_archive(name) or _srv.open_archive(path)
        total = archive.all_entry_count
    # The walk takes the library lock a run at a time, so a search or an article read is never kept waiting for the whole ZIM.
    for start in range(0, total, _OFFLINE_RUN):
        with _srv._zim_lock:
            for i in range(start, min(start + _OFFLINE_RUN, total)):
                entry = entry_by_id(archive, i)
                # The ZIM's own metadata (Counter, Title, Illustration_48x48@1) has no extension and is no page.
                if (
                    entry.is_redirect
                    or "." not in entry.path
                    or entry.path.startswith(OFFLINE_SKIP + ("_", "-/", "Illustration"))
                ):
                    continue
                body = bytes(entry.get_item().content)
                keys[entry.path] = hashlib.sha256(body).hexdigest()[:OFFLINE_HASH_HEX]
                if entry.path == "index.html":
                    front = {m.decode("utf-8", "replace") for m in _PAGE_REF.findall(body)}
    front.add("index.html")
    order = sorted(keys, key=lambda rel: _offline_rank(rel, front))
    whole = hashlib.sha256("".join("%s\0%s\n" % (rel, keys[rel]) for rel in sorted(keys)).encode())
    manifest = {
        "gone": False,
        "version": whole.hexdigest()[:OFFLINE_HASH_HEX],
        "paths": ["/w/%s/%s" % (name, rel) for rel in order],
        "hashes": [keys[rel] for rel in order],
    }
    with _offline_lock:
        _offline_cache[name] = (ident, manifest)
    return manifest


def offline_paths(name):
    """The addresses ``offline_manifest`` lists, in keeping order."""
    return offline_manifest(name)["paths"]


def offline_version(name):
    """Which content ``offline_paths`` describes, so a phone that kept an earlier one knows what to replace: a key of
    every file's content, the same whenever the files are the same (a deploy that writes the same ZIM again changes
    nothing). "" when the ZIM is not in this request's library."""
    return offline_manifest(name)["version"]


def name_of_file(filename):
    """The own ZIM a file name (``zimi_games_2026-10.zim``) is, or None."""
    name = re.sub(_DATED, "", os.path.basename(filename))
    return name if any(o.name == name for o in OWN) else None


_ident_cache = {}  # path -> ((size, mtime), (Name, Date))
_ident_lock = threading.Lock()
def identity(path):
    """``(Name, Date)`` metadata of a ZIM file, "" for what it lacks, None when it cannot be read. From the library's
    metadata cache when it holds this file version (no archive opened); else read once per file version, and the cache
    keeps it from then on (server.load_cache)."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (st.st_size, st.st_mtime_ns)
    with _ident_lock:
        hit = _ident_cache.get(path)
        if hit and hit[0] == key:
            return hit[1]
    from zimi import server as _srv

    cached = _srv.cached_identity(path)
    if cached is not None:
        with _ident_lock:
            _ident_cache[path] = (key, cached)
        return cached
    from libzim.reader import Archive

    try:
        a = Archive(path)
        vals = tuple(bytes(a.get_metadata(k)).decode("utf-8", "replace").strip() if k in a.metadata_keys else "" for k in ("Name", "Date"))
    except Exception:
        return None
    with _ident_lock:
        _ident_cache[path] = (key, vals)
    return vals


def _date_key(date):
    """A ZIM's Date metadata (2026-11 or 2026-11-08) as a sortable string, a missing day or month counting as 0."""
    parts = (date or "").split("-")[:3]
    return "-".join((parts + ["00", "00"])[i].zfill(4 if i == 0 else 2) for i in range(3))


def family_of(path):
    """The own ZIM's served name (``zimi_almanac``) whose Name metadata this file carries, and whether the file is
    strictly newer than the package's, or None. A different ZIM, whatever its file name, is None."""
    if is_own_path(path):
        return None
    mine = identity(path)
    if not mine or not mine[0]:
        return None
    for o in OWN:
        theirs = identity(zim_path(o)) if zim_path(o) else None
        if theirs and theirs[0] == mine[0]:
            return o.name, _date_key(mine[1]) > _date_key(theirs[1])
    return None


def zim_paths():
    """The committed ZIMs, for the library scan (empty while off), less the
    ones an admin removed."""
    if not enabled():
        return []
    gone = removed()
    return [p for p in (zim_path(o) for o in OWN if o.name not in gone) if p]


_rows_cache = {}  # path -> ((size, mtime), row without "installed")
_rows_lock = threading.Lock()


def _file_row(path):
    """What the package's file says of itself: title, description, icon (a
    data: URI), entries. Read once per file version, on a private handle (the
    file changes only when Zimi is upgraded), never per request."""
    import base64

    from libzim.reader import Archive

    st = os.stat(path)
    key = (st.st_size, st.st_mtime_ns)
    with _rows_lock:
        hit = _rows_cache.get(path)
        if hit and hit[0] == key:
            return hit[1]
    fname = os.path.basename(path)
    row = {
        "file": fname,
        "title": re.sub(_DATED, "", fname),
        "description": "",
        "icon": "",
        "size_bytes": st.st_size,
        "entries": 0,
        "date": (re.search(r"_(\d{4}-\d{2})", fname) or [""] * 2)[1],
    }
    try:
        a = Archive(path)
        row["title"] = display_title(a.get_metadata("Title").decode("utf-8", "replace"))
        row["entries"] = a.article_count
        row["description"] = a.get_metadata("Description").decode("utf-8", "replace")
        if a.has_illustration(48):
            png = bytes(a.get_illustration_item(48).content)
            row["icon"] = "data:image/png;base64," + base64.b64encode(png).decode(
                "ascii"
            )
    except Exception:
        pass
    with _rows_lock:
        _rows_cache[path] = (key, row)
    return row


def catalog():
    """Each of these ZIMs as a catalog row, from the package itself (so an
    offline or air-gapped install lists them too): name, file, title,
    description, icon (a data: URI) and whether the library serves it now."""
    if not enabled():
        return []
    gone = removed()
    rows = []
    for o in OWN:
        path = zim_path(o)
        if not path:
            continue
        try:
            rows.append(
                dict(_file_row(path), name=o.name, installed=o.name not in gone)
            )
        except OSError:
            continue
    return rows


def category_of(path):
    """The Home section of one of these ZIMs, by its path; None for any other."""
    if not is_own_path(path):
        return None
    name = re.sub(_DATED, "", os.path.basename(path))
    return next((o.category for o in OWN if o.name == name), None)


def source_hash(folder):
    """One hash of every file's path and bytes, in a fixed order, so the same
    folder gives the same hash on every machine."""
    h = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames.sort()
        for fn in sorted(filenames):
            fs = os.path.join(dirpath, fn)
            h.update(os.path.relpath(fs, folder).replace(os.sep, "/").encode() + b"\0")
            _hash_file(h, fs)
            h.update(b"\0")
    return h.hexdigest()


def _hash_file(h, path):
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(_HASH_CHUNK), b""):
            h.update(chunk)
    return h


def pins_path():
    return os.path.join(OUT_DIR, PINS_FILE)


def pins():
    """The pin: ``{name: {"file": ..., "sha256": ...}}``; {} when there is none or it is not a JSON object."""
    try:
        with open(pins_path(), encoding="utf-8") as f:
            got = json.load(f)
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _pin(own, path):
    """Record ``path`` as the file ``own`` ships."""
    from zimi import server as _srv

    now = pins()
    now[own.name] = {"file": os.path.basename(path), "sha256": _hash_file(hashlib.sha256(), path).hexdigest()}
    ordered = {o.name: now[o.name] for o in OWN if o.name in now}
    if not _srv._atomic_write_json(pins_path(), ordered, indent=2):
        raise OSError("could not write %s" % pins_path())


def pin_problems():
    """What is wrong between the pin and the committed files, one line each; [] when every own ZIM is the file its pin
    names, byte for byte."""
    pinned, out = pins(), []
    for own in OWN:
        pin, path = pinned.get(own.name), zim_path(own)
        if not isinstance(pin, dict) or not pin.get("file") or not pin.get("sha256"):
            out.append("%s has no pin in %s" % (own.name, PINS_FILE))
        elif not path:
            out.append("%s: %s is pinned but not committed" % (own.name, pin["file"]))
        elif os.path.basename(path) != pin["file"]:
            out.append("%s: %s is committed, the pin names %s" % (own.name, os.path.basename(path), pin["file"]))
        elif _hash_file(hashlib.sha256(), path).hexdigest() != pin["sha256"]:
            out.append("%s: %s's bytes are not the pinned ones" % (own.name, pin["file"]))
    return out


def pin_changed(ref):
    """Whether the pin differs from the one at git ``ref`` (the base of a pull request)."""
    done = subprocess.run(
        ("git", "diff", "--quiet", ref, "--", PINS_FILE), cwd=OUT_DIR, capture_output=True, timeout=60
    )
    if done.returncode not in (0, 1):
        raise RuntimeError("git diff against %s failed: %s" % (ref, done.stderr.decode("utf-8", "replace").strip()))
    return done.returncode == 1


def _stamp(path):
    try:
        with open(path + _STAMP_EXT, encoding="ascii") as f:
            return f.read().strip()
    except OSError:
        return ""


def _with_source(own, fn):
    """``fn(folder)`` on ``own``'s source folder, staged first if it is."""
    if not own.stage:
        return fn(os.path.join(SOURCE_ROOT, own.folder))
    with tempfile.TemporaryDirectory(prefix="zimi-own-") as tmp:
        # The folder's name becomes the ZIM's Name and its source: a fixed one, so every edition (and every
        # flavour, write_zim) carries the same Name instead of one with the temp folder's random suffix.
        dest = os.path.join(tmp, STAGED_FOLDER.get(own.name, own.name))
        os.mkdir(dest)
        own.stage(dest)
        return fn(dest)


#: Written into each own ZIM at build time, never into its source: the build's year and Zimi's version, for the credit line the pages
#: draw outside Zimi (games/shell.js, almanac/index.html). The same day as the ZIM's Date metadata, not the reader's clock;
#: kept out of the source so the source hash, and with it --check, stays the source's alone.
BUILD_FILE = "zimibuild.js"


def with_build_year(extra_items=None):
    from zimi.zimwriter import make_asset_item

    from zimi.server import ZIMI_VERSION

    body = (
        "window.ZIMI_BUILT_YEAR = %d;\nwindow.ZIMI_BUILT_VERSION = %r;\n" % (datetime.date.today().year, ZIMI_VERSION)
    ).encode("ascii")

    def add(creator):
        creator.add_item(make_asset_item(BUILD_FILE, "text/javascript", body))
        if extra_items:
            extra_items(creator)

    return add


#: libzim compresses an entry only when its type is a text one, and stores octet-stream as it is. The Almanac's data files
#: (.bin: heights, spacecraft models, tracks) shrink by a third to a half that way; the reader takes the bytes, not the type.
COMPRESSED_BINARY_TYPES = {".bin": "text/plain"}


#: The sentence of the Almanac's LongDescription that says which edition a file is; a flavour swaps it (FLAVOUR_TEXT).
STANDARD_EDITION = "This is the standard edition, without the high-resolution map tiles."
TILES_PIN = os.path.join(os.path.dirname(SOURCE_ROOT), "assets", "almanac-tiles.json")


def _flavour_size(template, key):
    """``template`` with the flavour file's size in gigabytes (the tile pin's ``hd_size`` / ``max_size``, written when the
    files are built), or "" when the pin has none: a description says how big the file is only when that is known."""
    try:
        with open(TILES_PIN, encoding="utf-8") as f:
            size = json.load(f).get(key)
    except (OSError, ValueError, AttributeError):
        return ""
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        return ""
    return template % ("%s GB" % ("%.1f" % (size / 1e9)).removesuffix(".0"))


#: ``(own name, Flavour)`` -> the Description (80 characters at most, the openZIM limit) and the edition sentence a flavour
#: carries. Title stays the standard edition's, so a reader lists the files side by side; the Description tells them apart.
FLAVOUR_TEXT = {
    ("zimi_almanac", "maxi"): (
        "The Almanac with high-resolution maps of Earth, Moon and planets" + _flavour_size(", about %s", "hd_size"),
        "This is the maxi edition. It carries the high-resolution maps of the Earth, Moon and planets, the sharp tiles the smaller edition leaves out"
        + _flavour_size(", about %s in all", "hd_size")
        + ".",
    ),
    ("zimi_almanac", "ultra"): (
        "The Almanac with maximum-resolution maps of Earth, Moon and planets",
        "This is the maximum edition. It carries the maps of the Earth, Moon and planets with every tile at its source's full resolution"
        + _flavour_size(", about %s in all", "max_size")
        + ".",
    ),
}


def flavour_text(folder, own, flavour, texts=None):
    """``{"description", "long_description"}`` a flavour of ``own`` says about itself, built from the folder's zimi.txt;
    {} for the standard edition (no flavour) and for a flavour with nothing of its own. ``texts`` (default FLAVOUR_TEXT)
    is the table to read: the openZIM catalog names its editions differently (build_almanac_kiwix.CATALOG_TEXT)."""
    texts = FLAVOUR_TEXT if texts is None else texts
    if (own.name, flavour) not in texts:
        return {}
    from zimi import folderfiles

    description, edition = texts[(own.name, flavour)]
    long_description = folderfiles.read_sidecar(os.path.join(folder, "zimi.txt"), {"longdescription"}).get("longdescription", "")
    if STANDARD_EDITION not in long_description:
        raise RuntimeError("%s's zimi.txt LongDescription no longer holds the standard edition's sentence" % own.name)
    return {"description": description, "long_description": long_description.replace(STANDARD_EDITION, edition)}


def write_zim(own, path, flavour=None, extra_items=None, edition=None):
    """``own`` built into ``path``, from its source as it is now: another flavour of the same Name
    (``flavour``, ``extra_items``: see creator.create_folder_zim). Nothing is committed or stamped.
    ``edition`` is the FLAVOUR_TEXT key to say about itself when that is not the Flavour (HD has none).
    """

    def _write(folder):
        from zimi import creator

        creator.create_folder_zim(
            folder,
            out_path=path,
            register=False,
            flavour=flavour,
            **flavour_text(folder, own, edition or flavour),
            extra_items=with_build_year(extra_items),
            mime_overrides=COMPRESSED_BINARY_TYPES,
        )
        return path

    return _with_source(own, _write)


def fresh(own):
    """Whether the committed ZIM was built from the source as it is now."""
    path = zim_path(own)
    return bool(path) and _with_source(own, source_hash) == _stamp(path)


def build(own):
    """Build ``own`` when its source changed since the committed file was
    made. Returns the ZIM's path when a new file was written, else None."""

    def _build(folder):
        from zimi import creator

        old = zim_path(own)
        want = source_hash(folder)
        if old and _stamp(old) == want:
            return None
        os.makedirs(OUT_DIR, exist_ok=True)
        path = _new_path(own, old)
        # Built beside the old one, then swapped in: never half a file.
        new = path + ".new.zim"
        for stale in (new, new + ".tmp"):
            if os.path.exists(stale):
                os.remove(stale)
        creator.create_folder_zim(folder, out_path=new, register=False, extra_items=with_build_year(), mime_overrides=COMPRESSED_BINARY_TYPES)
        os.replace(new, path)
        with open(path + _STAMP_EXT, "w", encoding="ascii") as f:
            f.write(want + "\n")
        if old and old != path:  # the last build's file: one file per ZIM
            for gone in (old, old + _STAMP_EXT):
                if os.path.exists(gone):
                    os.remove(gone)
        _pin(own, path)
        return path

    return _with_source(own, _build)


def _stale():
    stale = [o.name for o in OWN if not fresh(o)]
    for name in stale:
        print("%s is older than its source: run python -m zimi.ownzims" % name)
    return stale


def main(argv=None):
    """``python -m zimi.ownzims``: build what changed (and pin it).
    ``--check``: list what is older than its source, exit 1.
    ``--pins [--since REF]``: exit 1 unless every committed file is its pin, byte for byte; with ``--since``, also
    ``--check`` when the pin differs from REF's (a ZIM release proves its file is built from the source)."""
    argv = sys.argv[1:] if argv is None else argv
    if not all(os.path.isdir(os.path.join(SOURCE_ROOT, o.folder)) for o in OWN):
        print(
            "the ZIMs' source folders are in a repo checkout, not an installed package"
        )
        return 2
    if "--check" in argv:
        return 1 if _stale() else 0
    if "--pins" in argv:
        wrong = pin_problems()
        for line in wrong:
            print(line)
        ref = argv[argv.index("--since") + 1] if "--since" in argv[:-1] else None
        if ref and pin_changed(ref):
            print("the pin changed since %s: checking the files against their source" % ref)
            wrong += _stale()
        if not wrong:
            print("the own ZIMs are the pinned files")
        return 1 if wrong else 0
    for own in OWN:
        path = build(own)
        print(
            "built %s (%d KB)" % (path, os.path.getsize(path) // 1024)
            if path
            else "%s is current" % os.path.basename(zim_path(own))
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
