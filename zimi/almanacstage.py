"""The Almanac staged as a folder, for ownzims to build into ``zimi_almanac.zim``.

The Almanac is Zimi's own pages (``static/almanac*.js`` and their data), and
they lean on the app shell in two ways: they call a few dozen of app.js's
top-level functions and variables (the Moon's renderer, the saved-settings
keys, the escaping helpers), and they fetch things by absolute ``/static/``
paths. A ZIM has no shell and no server root, so the stage:

1. copies the Almanac's files and data from ``static/`` (the same files Zimi
   serves, so the two never drift), with every absolute ``/static/`` path made
   relative to the ZIM's root;
2. pulls the app.js pieces the Almanac calls out BY NAME into ``shell.js``
   (``function name(`` to the line that is exactly ``}``, or a variable's
   declaration statement), so no refactor of app.js is needed;
3. adds ``index.html`` (``builtin/almanac/``): the page the Almanac draws into
   and the few stand-ins for what needs a Zimi server (strings, toasts, links
   into a library, satellites, tides).

A name app.js no longer has fails the build with that name: a half-built page
never ships. ``missing_dependencies`` is the test's check that the list is
complete.
"""

import gzip
import json
import os
import re
import shutil

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
HOST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "builtin", "almanac")
GAMES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "builtin", "games")
#: Zimi's footer, taken from static/ by name into each own ZIM (the Games' staging in ownzims too): the one definition Home
#: also inlines (http.py), so the address and the wordmark are written only there.
FOOTER = ("zimifooter.js", "zimifooter.css")
#: The kit's two stylesheets, taken from static/ the same way into the Games ZIM (games.css imports them), so a token or a
#: shared rule is written once for the site and for it. The Almanac takes only the kit's scroller rule (hscroll_rules);
#: the rest of kit.css is for pages built on it.
TOKENS = ("tokens.css",)
KIT = TOKENS + ("kit.css",)
SHARED = FOOTER + KIT


def _copy_static(names, dest):
    for fn in names:
        shutil.copyfile(os.path.join(STATIC, fn), os.path.join(dest, fn))


def copy_shared(dest):
    """Everything an own ZIM takes from static/ by name: the footer and the kit."""
    _copy_static(SHARED, dest)


#: The Golden Record's pictures and their table (file, caption, credit, public domain or not).
GOLDEN_RECORD = "golden-record"
GOLDEN_CREDITS = os.path.join(GOLDEN_RECORD, "credits.json")
#: zimi.txt's line about the pictures, and what it says in the community edition.
GOLDEN_LINE_FULL = "all 49 shown, each with its credit; 8 are NASA photographs (public domain) and the other 41 are copyright their owners"
GOLDEN_LINE_COMMUNITY = "the 8 public-domain NASA pictures are shown, and the other 41 are named in a list (number, title, credit), not shown. Their owners"


#: The page's languages, Zimi's ten: each one's strings are packed in (i18n/<code>.json), English standing under the rest.
LANGUAGES = ("ar", "de", "en", "es", "fr", "he", "hi", "pt", "ru", "zh")

#: What the Almanac loads, in order (they share one global scope). app.js's
#: _ALMANAC_MODULES (index.html's head), then what it adds on open and on use.
SCRIPTS = (
    "capability.js",
    "almanac-links.js",
    "almanac-orrery.js",
    "almanac-sky.js",
    "almanac-skygl.js",
    "almanac-onesky.js",
    "zone-places.js",
    "almanac-skyfacts.js",
    "almanac-skyscene.js",
    "almanac.js",
    "almanac-vsop87.js",
    "almanac-ephem.js",
    "almanac-earth.js",
)
#: Loaded later, on first use, by the Almanac itself (by relative URL).
LAZY = (
    "almanac-sun.js",
    "almanac-staticglobe.js",
    "almanac-look.js",
    "almanac-oneland.js",
    "almanac-skyland.js",
    "almanac-skyfind.js",
    "almanac-terrain.js",
    "almanac-terrainshade.js",
    "almanac-standlook.js",
    "almanac-standhost.js",
    "almanac-standgl.js",
    "almanac-stand.js",
    "almanac-oneair.js",
    "almanac-sites.js",
    "almanac-sites-ground.js",
    "almanac-sites-drive.js",
    "almanac-sites-launch.js",
    "almanac-sites-trail.js",
    "almanac-missions.js",
    "almanac-missions-plan.js",
    "almanac-sent.js",
    "almanac-padview.js",
    "almanac-sats.js",
    "almanac-orrery3d.js",
    "almanac-fly.js",
    "almanac-debug3d.js",
    "almanac-tides.js",
    "almanac-tides.css",
    "almanac-reference.css",
    "almanac-reference.js",
    "almanac-navdata.js",
    "almanac-tables.js",
)
STYLES = ("almanac.css",)
#: Data and assets the pages fetch (files or whole folders under static/).
DATA = (
    *(os.path.join("i18n", "%s.json" % lang) for lang in LANGUAGES),
    *(os.path.join("i18n", "almanac", "%s.json" % lang) for lang in LANGUAGES),
    "tz-borders.json",
    "world-map.svg",
    "earth",
    "rosetta",
    GOLDEN_RECORD,
    "temml",
)

#: The app.js pieces the Almanac's code calls directly, pulled into shell.js
#: with everything they in turn use (``shell_names``). What the host page
#: defines itself (index.html) is never pulled.
SHELL_SEEDS = (
    "SK",
    "_copyText",
    "_rawGet",
    "_sheetAboveKeyboard",
    "_MOON_ALBEDO_GAIN",
    "_MOON_ALBEDO_LIFT",
    "_MOON_DISPLAY_GAMMA",
    "_MOON_EQUATOR_TILT_DEG",
    "_MOON_LAT_TERMS",
    "_MOON_LON_TERMS",
    "_MOON_LUNAR_L",
    "_MOON_MAP_HI_URL",
    "_MOON_MAP_URL",
    "_MOON_PLAIN_GREY",
    "_MOON_ROUGH_MU",
    "_MOON_TINT_B",
    "_MOON_TINT_R",
    "ALM_PAINT_WAIT_MS",
    "_afterPaint",
    "_almFirstFrame",
    "_almFirstFrameOff",
    "_almHeadCard",
    "_localMoonName",
    "_moonAnimDurMs",
    "_moonAnimPhaseAt",
    "_moonAnimViewAt",
    "_moonEarthshine",
    "_moonEcliptic",
    "_moonEqCoords",
    "_moonLimbAngles",
    "_moonLitPct",
    "_moonLoadHiMap",
    "_moonPhase",
    "_moonSpriteCanvas",
    "_moonSpriteKey",
    "_moonTexReady",
    "_moonTexThen",
    "_moonView",
    "_renderMoonHTML",
    "_repaintMoons",
    "_scrollBehavior",
    "_setMoonSprite",
    "_smoothstep",
    "_weekFirstDay",
    "openAlmanacFind",
    "openAlmanacLook",
)

#: app.js names the Almanac only calls behind a ``typeof x === 'function'``
#: guard (or after one): in the ZIM they are absent and the feature steps
#: aside (no library to open, no PDF reader, no account).
GUARDED = frozenset(
    (
        "_MAPS_SVG",
        "_mapHere",
        "_armTapRelay",
        "_chromeImmersive",
        "_chromeReset",
        "_getPrefLanguages",
        "_gearSvg",
        "_nightSet",
        "_pdfViewerUrl",
        "_zimiVersion",
        "authedFetch",
        "closeReader",
        "fmtBytes",
        "openArticle",
        "openReader",
        "updateTopbar",
    )
)
#: Classes the Almanac's markup uses that only app.css styles.
SHELL_CLASSES = ("pill", "pills-row")
#: Names the Almanac's code uses as locals or object keys that app.js also
#: happens to declare at top level.
LOCALS = frozenset(("init", "mode", "q"))

_LINE_COMMENT = re.compile(r"(?m)^\s*//.*$")
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_TOP_DECL = re.compile(
    r"^(?:async\s+)?(?:function\s+|var\s+|let\s+|const\s+)([A-Za-z_$][\w$]*)", re.M
)
_MORE_DECL = re.compile(r",\s*([A-Za-z_$][\w$]*)\s*=(?!=)")
_WIRING = re.compile(r"^([A-Za-z_$][\w$]*)\s*(?:\.|\[|=[^=])")
_IDENT = re.compile(r"(?<![\w$.])[A-Za-z_$][\w$]*")
_ABS_STATIC = re.compile(r"""(['"(=])/static/""")
#: kit.css's one rule for every sideways scroller's bar, between these marks.
HSCROLL_MARKS = ("/* hscroll:start", "/* hscroll:end */")


def hscroll_rules():
    """The scrollers' bar rule from kit.css (hidden to a finger, shown on hover
    to a mouse), which the Almanac's rows and pills read as they do in Zimi."""
    with open(os.path.join(STATIC, "kit.css"), encoding="utf-8") as f:
        css = f.read().replace("\r\n", "\n")
    start, end = (css.find(m) for m in HSCROLL_MARKS)
    if start < 0 or end < start:
        raise StageError("kit.css has no hscroll block")
    return "\n" + css[start : end + len(HSCROLL_MARKS[1])] + "\n"


_REWRITTEN = (".js", ".css", ".html")


class StageError(Exception):
    """The stage could not be made whole; the message names what is missing."""


def strip_comments(text):
    """Whole-line and block comments removed (so a name in a comment is not a use)."""
    return _LINE_COMMENT.sub("", _BLOCK_COMMENT.sub("", text))


def _declarations(src):
    """(name, offset) for every top-level function and variable ``src``
    declares, each name of a ``var A = 1, B = 2`` line included (the quiet
    queue's priorities are declared that way, and missing them broke the
    Almanac ZIM in 1.15.3)."""
    for m in _TOP_DECL.finditer(src):
        yield m.group(1), m.start()
        if not m.group(0).startswith(("var", "let", "const")):
            continue
        line = src[m.start() : src.find("\n", m.start()) % (len(src) + 1)]
        for more in _MORE_DECL.finditer(line, m.end() - m.start()):
            yield more.group(1), m.start() + more.start()


def app_names(src):
    """Every top-level function and variable app.js declares."""
    return {n for n, _ in _declarations(src)}


def _statement_end(lines, i):
    """Index of the line a ``var`` statement starting at ``i`` ends on: the first
    line ending in ``;`` with its brackets closed (strings skipped)."""
    depth, quote = 0, None
    for j in range(i, len(lines)):
        line = lines[j]
        k = 0
        while k < len(line):
            c = line[k]
            if quote:
                if c == "\\":
                    k += 1
                elif c == quote:
                    quote = None
            elif c in "'\"`":
                quote = c
            elif c == "/" and line[k + 1 : k + 2] == "/":
                break
            elif c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
            k += 1
        if quote in ("'", '"'):
            quote = None  # a plain string ends with its line
        if depth <= 0 and quote is None and line.rstrip().endswith(";"):
            return j
    raise StageError("unterminated statement")


def extract(src, name):
    """The source of top-level ``name`` in ``src``: a function from its
    ``function name(`` line to the next line that is exactly ``}``, a variable
    from its declaration to the end of the statement. Raises StageError naming
    ``name`` when it is not there."""
    lines = src.split("\n")
    fn = re.compile(r"(?:async\s+)?function\s+%s\s*\(" % re.escape(name))
    var = re.compile(r"(?:var|let|const)\s+(?:[^;]*,\s*)?%s\s*=(?!=)" % re.escape(name))
    for i, line in enumerate(lines):
        if fn.match(line):
            if line.count("{") == line.count("}") and line.rstrip().endswith("}"):
                return line  # a function written on one line
            for j in range(i, len(lines)):
                if lines[j] == "}":
                    return "\n".join(lines[i : j + 1])
            break
        if var.match(line):
            return "\n".join(lines[i : _statement_end(lines, i) + 1])
    raise StageError("app.js has no top-level %s" % name)


def host_defines(host_html, name):
    """Whether the host page declares ``name`` (a function, a variable, or a window property)."""
    n = re.escape(name)
    return bool(
        re.search(
            r"(?:function\s+%s\s*\(|(?:var|let|const)\s+%s\b|window\.%s\s*=)"
            % (n, n, n),
            host_html,
        )
    )


def _uses(text):
    return set(_IDENT.findall(strip_comments(text)))


def shell_names(app_src, host_html, seeds=None):
    """``seeds`` and everything they use that app.js declares, except what the
    host page defines, in the order app.js declares them (a variable is
    initialised before the code that reads it runs). A seed app.js lacks raises."""
    declared = app_names(app_src)
    want, todo = set(), list(seeds or SHELL_SEEDS)
    while todo:
        n = todo.pop()
        if n in want:
            continue
        want.add(n)
        todo.extend(
            u
            for u in _uses(extract(app_src, n))
            if u in declared
            and u not in want
            and u not in LOCALS
            and not host_defines(host_html, u)
        )
    order = {}
    for n, at in _declarations(app_src):
        order.setdefault(n, at)
    return sorted(want, key=order.__getitem__)


def wiring(app_src, names):
    """The top-level statements app.js runs on what was pulled (``_MOON_TEX.src =
    ...``): a declaration alone would leave the Moon's map never loading."""
    lines, out, i = app_src.split("\n"), [], 0
    while i < len(lines):
        m = _WIRING.match(lines[i])
        if m and m.group(1) in names:
            end = _statement_end(lines, i)
            out.append("\n".join(lines[i : end + 1]))
            i = end
        i += 1
    return out


def shell_source(app_src, host_html):
    """shell.js: the pulled pieces of app.js, each once, then their wiring."""
    names = shell_names(app_src, host_html)
    parts = [
        "// Pieces of Zimi's app.js the Almanac calls, pulled out by name at build time."
    ]
    for n in names:
        piece = extract(app_src, n)
        if piece not in parts:  # two names declared in one statement
            parts.append(piece)
    parts.extend(wiring(app_src, set(names)))
    return "\n\n".join(parts) + "\n"


def missing_dependencies(app_src, scripts, host_html, shell_src):
    """Names app.js declares that ``scripts`` or shell.js use but nothing in the
    ZIM provides: each would be a ReferenceError there. Empty when whole."""
    used, own = set(), set()
    for text in list(scripts) + [shell_src]:
        used |= _uses(text)
        own |= app_names(text)  # the Almanac's own files declare some of the same names
    return sorted(
        n
        for n in app_names(app_src) & used
        if n not in GUARDED
        and n not in LOCALS
        and n not in own
        and not host_defines(host_html, n)
    )


def css_rules(css, classes=SHELL_CLASSES):
    """The top-level rules of app.css whose selector starts with one of
    ``classes`` (the Almanac's pills), as written. Raises when a class has none."""
    lines, out, found = css.split("\n"), [], set()
    pat = re.compile(r"^  \.(%s)(?![\w-])" % "|".join(map(re.escape, classes)))
    i = 0
    while i < len(lines):
        m = pat.match(lines[i])
        if m:
            j = i
            while "}" not in lines[j]:
                j += 1
            out.append("\n".join(l[2:] for l in lines[i : j + 1]))
            found.add(m.group(1))
            i = j
        i += 1
    for c in classes:
        if c not in found:
            raise StageError("app.css has no rule for .%s" % c)
    return "\n".join(out) + "\n"


def _relative(text):
    """Absolute /static/ paths made relative to the ZIM's root. Every page and
    stylesheet sits at the root, and a script's URLs resolve against its page."""
    return _ABS_STATIC.sub(lambda m: m.group(1), text)


def _copy(rel, dest):
    src = os.path.join(STATIC, rel)
    if not os.path.exists(src):
        raise StageError("static/%s is missing" % rel)
    out = os.path.join(dest, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if os.path.isdir(src):
        shutil.copytree(src, out)
        return
    if rel.endswith(_REWRITTEN):
        with open(src, encoding="utf-8") as f:
            text = _relative(f.read())
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    else:
        shutil.copyfile(src, out)


def _snapshots(dest):
    """The two shipped snapshots a server would answer from, for local.js: the satellites' elements and the tide
    stations (Zimi keeps them as assets, the tides gzipped)."""
    assets = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
    out = os.path.join(dest, "data")
    os.makedirs(out, exist_ok=True)
    for name in (
        "satellites-snapshot.json",
        "satellites-all-snapshot.json.gz",
        "tides-snapshot.json.gz",
    ):
        if not os.path.exists(os.path.join(assets, name)):
            raise StageError("assets/%s is missing" % name)
    shutil.copyfile(
        os.path.join(assets, "satellites-snapshot.json"),
        os.path.join(out, "satellites-snapshot.json"),
    )
    with gzip.open(os.path.join(assets, "satellites-all-snapshot.json.gz"), "rb") as f:
        everything = f.read()
    with open(os.path.join(out, "satellites-all-snapshot.json"), "wb") as f:
        f.write(everything)
    with gzip.open(os.path.join(assets, "tides-snapshot.json.gz"), "rb") as f:
        raw = f.read()
    with open(os.path.join(out, "tides-snapshot.json"), "wb") as f:
        f.write(raw)


def golden_record_images():
    """The Golden Record table (static/golden-record/credits.json), in the record's order."""
    with open(os.path.join(STATIC, GOLDEN_CREDITS), encoding="utf-8") as f:
        return json.load(f)["images"]


def _community_golden_record(dest):
    """The community edition (openZIM/Kiwix take only free content): the copyrighted
    Golden Record pictures left out, each marked ``omitted`` in the staged table so the
    gallery names it in its list (number, title, credit) instead of showing it, and zimi.txt says so.
    """
    path = os.path.join(dest, GOLDEN_CREDITS)
    with open(path, encoding="utf-8") as f:
        table = json.load(f)
    for im in table["images"]:
        if not im["pd"]:
            os.remove(os.path.join(dest, GOLDEN_RECORD, im["file"]))
            im["omitted"] = True
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(table, f, ensure_ascii=False, indent=1)
        f.write("\n")
    meta = os.path.join(dest, "zimi.txt")
    with open(meta, encoding="utf-8") as f:
        text = f.read()
    if GOLDEN_LINE_FULL not in text:
        raise StageError("zimi.txt no longer says %r" % GOLDEN_LINE_FULL)
    with open(meta, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace(GOLDEN_LINE_FULL, GOLDEN_LINE_COMMUNITY))


def stage(dest, community=False):
    """Write the folder to build into ``dest`` (empty). ``community``: the edition for
    openZIM/Kiwix, without the Golden Record pictures that are not public domain."""
    with open(os.path.join(STATIC, "app.js"), encoding="utf-8") as f:
        app_src = f.read().replace("\r\n", "\n")
    with open(os.path.join(HOST, "index.html"), encoding="utf-8") as f:
        shell = shell_source(app_src, f.read())
    for rel in SCRIPTS + LAZY + STYLES + DATA:
        _copy(rel, dest)
    with open(os.path.join(dest, "shell.js"), "w", encoding="utf-8", newline="\n") as f:
        f.write(_relative(shell))
    with open(os.path.join(STATIC, "app.css"), encoding="utf-8") as f:
        shell_css = css_rules(f.read().replace("\r\n", "\n"))
    shell_css += hscroll_rules()
    with open(
        os.path.join(dest, "shell.css"), "w", encoding="utf-8", newline="\n"
    ) as f:
        f.write(shell_css)
    for fn in os.listdir(HOST):
        shutil.copyfile(os.path.join(HOST, fn), os.path.join(dest, fn))
    _copy_static(FOOTER, dest)
    _snapshots(dest)
    if community:
        _community_golden_record(dest)
