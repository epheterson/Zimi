"""Is the newest version out everywhere it goes? Asked by hand after a merge to main, and whenever a release is called done.

  python3 scripts/release_status.py [version]

A merge tags the version and pushes Docker; the desktop builds, the release page and what publishing it starts (PyPI, the update
feeds, Homebrew, the snap) come after, and each can stop on its own. One line for each place, the version it has; the exit code is 1
while any is behind. Public pages only, no token: a draft reads as not published, because nobody else can see it either.
(GitHub's own image registry gets each version too, and is not listed: its copy is private.)
"""

import http.client
import json
import re
import sys
import urllib.error
import urllib.request

REPO = "epheterson/Zimi"
RAW = "https://raw.githubusercontent.com/"
TIMEOUT_S = 20


def fetch(url, headers=None):
    """The page's text, or None when there is none (404)."""
    ask = urllib.request.Request(url, headers={"User-Agent": "release-status", **(headers or {})})
    for last in (False, False, True):
        try:
            with urllib.request.urlopen(ask, timeout=TIMEOUT_S) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise
        except http.client.IncompleteRead:   # (a page cut off on the way: read again)
            if last:
                raise


def _found(pattern, text):
    m = re.search(pattern, text or "")
    return m.group(1) if m else None


def _pypi(name):
    # (the version's own page: the package's summary is served from a cache for a while after a release)
    return lambda v: v if fetch("https://pypi.org/pypi/%s/%s/json" % (name, v)) else None


def _release(v):
    page = fetch("https://api.github.com/repos/%s/releases/tags/v%s" % (REPO, v))
    return json.loads(page)["tag_name"].lstrip("v") if page else None


def _docker(v):
    return v if fetch("https://hub.docker.com/v2/repositories/epheterson/zimi/tags/%s" % v) else None


def _feed(name):
    return lambda v: _found(r"<sparkle:shortVersionString>([\d.]+)<", fetch(RAW + "%s/main/appcast-%s.xml" % (REPO, name)))


def _brew(v):
    return _found(r'version "([\d.]+)"', fetch(RAW + "epheterson/homebrew-zimi/main/Casks/zimi.rb"))


def _snap(v):
    page = fetch("https://api.snapcraft.io/v2/snaps/info/zimi?fields=version", {"Snap-Device-Series": "16"})
    stable = [c["version"] for c in json.loads(page or "{}").get("channel-map", []) if c["channel"]["name"] == "stable"]
    return stable[0] if stable else None


PLACES = (
    ("Docker Hub", _docker),
    ("GitHub release", _release),
    ("PyPI zimi", _pypi("zimi")),
    ("PyPI zimi-mcp", _pypi("zimi-mcp")),
    ("Mac feed, Apple", _feed("arm64")),
    ("Mac feed, Intel", _feed("intel")),
    ("Windows feed", _feed("windows")),
    ("Homebrew", _brew),
    ("Snap", _snap),
)


def main_version():
    """The version main has: the one everybody should be able to get."""
    return _found(r'version = "([\d.]+)"', fetch(RAW + REPO + "/main/pyproject.toml"))


def status(version, places):
    """[(place, the version it has or None, whether that is `version`)]; a page that cannot be read counts as behind and says so."""
    rows = []
    for name, ask in places:
        try:
            has = ask(version)
        except (OSError, ValueError, KeyError, http.client.HTTPException) as e:
            has = "could not be read (%s)" % type(e).__name__
        rows.append((name, has, has == version))
    return rows


def main(argv, places=PLACES):
    version = argv[0].lstrip("v") if argv else main_version()
    if not version:
        print("NOT known: main's version could not be read. Say which: release_status.py 1.2.3")
        return 1
    rows = status(version, places)
    print("Zimi %s" % version)
    for name, has, ok in rows:
        print("  %s %-16s %s" % ("ok " if ok else "NOT", name, has or "nothing"))
    behind = [name for name, _, ok in rows if not ok]
    print("Out everywhere." if not behind else "NOT released: %d of %d places are behind." % (len(behind), len(rows)))
    return 1 if behind else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
