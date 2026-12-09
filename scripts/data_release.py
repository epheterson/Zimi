#!/usr/bin/env python3
"""The one way a data pack (the Almanac's HD craft models, its HD tiles) reaches a GitHub release and a pin.

    python3 scripts/data_release.py plan    <pack> --file PATH [--month 2026-11b]
    python3 scripts/data_release.py publish <pack> --file PATH [--yes] [--measure]
    python3 scripts/data_release.py verify  [--deep] [PIN.json ...]

<pack> is ``craft``, ``tiles``, or any pin file under zimi/assets with file, size, sha256 and tag. A pin's ``file``
names the pack's kind: its stem (almanac_craft, zimi_almanac_tiles) and extension. A pack with ``chunks`` in its pin
(the tiles) is a ZIM cut into zimsplit chunks under GitHub's 2 GiB a file; --file is then the whole book.

Naming. A pack's file carries the month its content changed, and a letter when that month already shipped one: the
convention zimi/ownzims.py and build_almanac_maxi.unshipped_month use (``almanac_craft_2026-11.tar.gz``, then
``almanac_craft_2026-11a.tar.gz``, ``...11b``). The release is ``data-<pin name>-<month><letter>`` (for example
``data-almanac-craft-2026-11a``): never a ``v`` tag, so the workflows that key on version tags skip it, and one release
per pack. A published pack is never replaced or renamed, so every older Zimi keeps downloading the pack it pinned.

``plan`` prints what would be published and exits 1 when it must not be (a release already holds that file name with
other contents). ``publish`` without --yes prints the exact ``gh`` commands and changes nothing; with --yes it creates
the release, uploads what is missing, downloads every file back from its public URL checking size and sha256, and only
then writes the pin (to be committed in the release PR). Running it again resumes: the same contents are found under
the name they already have. ``verify`` is what CI runs: every pin answers at its public URL with its size (--deep:
downloads it and checks sha256).
"""

import argparse
import glob
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts")]

import build_almanac_maxi as maxi  # noqa: E402

REPO = "epheterson/Zimi"
TAG_PREFIX = "data-"
PUBLISH_WORKFLOW = ".github/workflows/publish-release.yml"
PUBLISH_GATE = "!github.event.release.prerelease"  # the condition that keeps a data pack out of the publish jobs
LIMIT = 2**31  # GitHub's limit for a release file
TIMEOUT_S = 30
PACKS = {"craft": maxi.CRAFT_PIN, "tiles": maxi.PIN}
ASSETS_DIR = os.path.join(ROOT, "zimi", "assets")
PIN_KEYS = ("file", "size", "sha256", "tag")
_NAME = re.compile(r"^(?P<stem>.+?)_(?P<label>\d{4}-\d{2}[a-z]?)(?P<ext>\..+)$")
_LABEL = re.compile(r"^\d{4}-\d{2}[a-z]?$")
_PENDING = "pending"   # a chunked pack is cut under this label, then renamed once its label is known


# --- gh and the network: the two seams the tests replace -------------------------------------------------------

def gh(*args, check=True):
    return subprocess.run(("gh",) + args, capture_output=True, text=True, timeout=600, check=check)


def release_assets(repo=REPO):
    """Every asset of every release of ``repo``: dicts with tag, name, size, digest ("sha256:..." or "")."""
    out = gh("api", "repos/%s/releases" % repo, "--paginate", "--jq",
             '.[] | .tag_name as $t | .assets[] | [$t, .name, (.size|tostring), (.digest // "")] | @tsv').stdout
    rows = [line.split("\t") for line in out.splitlines() if line.strip()]
    return [{"tag": t, "name": n, "size": int(s), "digest": d} for t, n, s, d in rows]


def fetch_digest(url):
    """(size, sha256) of what ``url`` serves, streamed (nothing is kept)."""
    h, n = hashlib.sha256(), 0
    with urllib.request.urlopen(url, timeout=60) as r:
        for block in iter(lambda: r.read(maxi.HASH_CHUNK), b""):
            h.update(block)
            n += len(block)
    return n, h.hexdigest()


# --- names, tags, pins -----------------------------------------------------------------------------------------

def pin_path_of(pack):
    """The pin file for ``craft``, ``tiles``, a name under zimi/assets, or a path."""
    if pack in PACKS:
        return PACKS[pack]
    for cand in (pack, os.path.join(ASSETS_DIR, pack), os.path.join(ASSETS_DIR, pack + ".json")):
        if os.path.isfile(cand):
            return os.path.abspath(cand)
    raise SystemExit("no pack %r: craft, tiles, or a pin file with file, size, sha256 and tag" % pack)


def read_pin(path):
    with open(path, encoding="utf-8") as f:
        pin = json.load(f)
    if not isinstance(pin, dict) or not all(k in pin for k in PIN_KEYS):
        raise SystemExit("%s is not a pin (needs %s)" % (path, ", ".join(PIN_KEYS)))
    return pin


def split_name(file):
    """(stem, label, extension) of a dated pack name, or SystemExit."""
    m = _NAME.match(file)
    if not m:
        raise SystemExit("%s does not look like <name>_<YYYY-MM>[letter].<ext>" % file)
    return m.group("stem"), m.group("label"), m.group("ext")


def data_tag(pin_path, label):
    """``data-<pin name>-<month><letter>``: never a v tag."""
    tag = "%s%s-%s" % (TAG_PREFIX, os.path.splitext(os.path.basename(pin_path))[0], label)
    assert not tag.startswith("v")
    return tag


def pin_parts(pin):
    """(file, size, sha256) for each file the pin makes a build download: its chunks, or the file itself."""
    return [(p["file"], p.get("size"), p.get("sha256")) for p in (pin.get("chunks") or [pin])]


def pinned_files(pin):
    """(url, size or None) for each file the pin makes a build download."""
    return [(maxi.RELEASE_URL.format(tag=pin["tag"], file=f), s) for f, s, _ in pin_parts(pin)]


def choose_label(stem, held, taken_names=(), month=None):
    """The <month><letter> for a new pack: ``month`` when given, else this month after the last letter any release shipped."""
    if month:
        if not _LABEL.match(month):
            raise SystemExit("--month is <YYYY-MM> and an optional letter, like 2026-11b")
        return month
    return maxi.unshipped_month((stem,), {a["name"] for a in held} | set(taken_names))


def _link(src, dest):
    """``dest`` as another name for ``src`` (a hard link, else a symlink): a pack is uploaded under its dated name."""
    if os.path.lexists(dest):
        os.remove(dest)
    try:
        os.link(src, dest)
    except OSError:
        os.symlink(os.path.abspath(src), dest)


def describe(path, name=None):
    return {"name": name or os.path.basename(path), "path": path, "size": os.path.getsize(path), "sha256": maxi.sha256_file(path)}


def check_book(chunks):
    """What a chunked tile source must pass before it is published (no problems: publish)."""
    from libzim.reader import Archive

    problems = ["%s is over GitHub's 2 GiB a file" % os.path.basename(c) for c in chunks if os.path.getsize(c) >= LIMIT]
    try:
        a = Archive(chunks[0])
        if not a.check():
            problems.append("the chunks do not read as one whole book (libzim's checksum fails)")
        if not a.has_entry_by_path("hd.json"):
            problems.append("the book has no hd.json")
    except Exception as e:  # noqa: BLE001 (any reason libzim refuses it is a reason not to publish)
        problems.append("libzim cannot open the chunks as one book: %s" % e)
    return problems


def pin_for(book, chunks, tag, sizes=None):
    pin = {
        "file": os.path.basename(book),
        "size": sum(os.path.getsize(c) for c in chunks),
        "sha256": maxi._sha256_files(chunks),
        "tag": tag,
        "chunks": [{"file": os.path.basename(c), "size": os.path.getsize(c), "sha256": maxi.sha256_file(c)} for c in chunks],
    }
    pin.update(sizes or {})
    return pin


# --- plan ------------------------------------------------------------------------------------------------------

def build_plan(pack, file, held, out, month=None, measure=False):
    """What publishing ``file`` as ``pack`` would do: {pack, pin_path, tag, label, files, pin, problems}.

    ``held`` is every asset of every release (release_assets). A file whose contents a release already holds under
    its dated name is the same publication resumed; a name held with other contents is a problem, never overwritten."""
    pin_path = pin_path_of(pack)
    old = read_pin(pin_path)
    stem, _, ext = split_name(old["file"])
    chunked = bool(old.get("chunks"))
    if not os.path.isfile(file):
        raise SystemExit("no such file: %s" % file)
    os.makedirs(out, exist_ok=True)
    problems = []
    if chunked:
        # cut under a neutral name; the chunks are renamed once the label is known (a resume finds them by contents)
        book = os.path.join(out, "%s_%s%s" % (stem, _PENDING, ext))
        _link(file, book)
        parts = [describe(c) for c in maxi.split_book(book, os.path.join(out, "chunks"))]
        problems += check_book([p["path"] for p in parts])
    else:
        parts = [describe(file)]
        problems += ["%s is over GitHub's 2 GiB a file" % parts[0]["name"]] if parts[0]["size"] >= LIMIT else []
    first = "sha256:" + parts[0]["sha256"]
    same = [a for a in held if a["digest"] == first and a["name"].startswith(stem + "_")]
    if month:
        label = choose_label(stem, held, month=month)
    elif same:
        label = split_name(same[0]["name"])[1]
    else:
        label = choose_label(stem, held, [f for f, _, _ in pin_parts(old)])
    tag = data_tag(pin_path, label)
    if chunked:
        book_name = "%s_%s%s" % (stem, label, ext)
        for p in parts:
            suffix = p["name"][len("%s_%s%s" % (stem, _PENDING, ext)):]
            final = os.path.join(os.path.dirname(p["path"]), book_name + suffix)
            os.replace(p["path"], final)
            p["path"], p["name"] = final, os.path.basename(final)
        book_file = book_name
    else:
        parts[0]["name"] = book_file = "%s_%s%s" % (stem, label, ext)
        staged = os.path.join(out, book_file)   # uploaded under its dated name, whatever the built file is called
        if os.path.abspath(staged) != os.path.abspath(file):
            _link(file, staged)
        parts[0]["path"] = staged
    for p in parts:
        for a in held:
            if a["name"] == p["name"] and (a["digest"] != "sha256:" + p["sha256"] or a["tag"] != tag):
                problems.append("%s already holds %s with other contents or under another tag: a published pack is never replaced (pick a new --month letter)"
                                % (a["tag"], p["name"]))
        p["held"] = any(a["name"] == p["name"] and a["tag"] == tag and a["digest"] == "sha256:" + p["sha256"] for a in held)
    if chunked:
        sizes = {}
        if measure:
            hd_file, max_chunks, _manifest = maxi.build_release(parts[0]["path"], os.path.join(out, "flavours"), tag, label)
            sizes = {"hd_size": os.path.getsize(hd_file), "max_size": sum(os.path.getsize(c) for c in max_chunks)}
        pin = pin_for(book_file, [p["path"] for p in parts], tag, sizes)
    else:
        pin = {"file": book_file, "size": parts[0]["size"], "sha256": parts[0]["sha256"], "tag": tag}
    return {"pack": pack, "pin_path": pin_path, "tag": tag, "label": label, "files": parts, "pin": pin,
            "old_pin": old, "problems": problems}


def relpath_or_abs(path, start=None):
    """``path`` relative to the repo, or as it is when it sits on another drive (Windows has no relative path across drives)."""
    try:
        return os.path.relpath(path, start or ROOT)
    except ValueError:
        return path


def show_plan(plan, rel=relpath_or_abs):
    print("pack      %s (%s)" % (plan["pack"], rel(plan["pin_path"], ROOT)))
    print("release   %s (a pre-release, not a Zimi version; %s)" % (plan["tag"], "in " + REPO))
    for p in plan["files"]:
        print("file      %s  %d bytes  sha256 %s  %s" % (p["name"], p["size"], p["sha256"], "(already uploaded)" if p["held"] else "(new)"))
    print("old pin   %s on %s stays as it is: older Zimi versions keep downloading it" % (plan["old_pin"]["file"], plan["old_pin"]["tag"]))
    print("new pin   %s" % json.dumps({k: v for k, v in plan["pin"].items() if k != "chunks"}))
    for problem in plan["problems"]:
        print("REFUSED   %s" % problem)


# --- publish ---------------------------------------------------------------------------------------------------

def commands(plan, repo=REPO, release_exists=False):
    """The gh commands that publish ``plan``, as argument lists."""
    tag = plan["tag"]
    cmds = []
    if not release_exists:
        cmds.append(["gh", "release", "create", tag, "--repo", repo, "--prerelease", "--latest=false",
                     "--title", "Data pack %s" % tag,
                     "--notes", "A data pack Zimi's releases build from, pinned by tag, size and sha256. Not a Zimi release."])
    missing = [p["path"] for p in plan["files"] if not p["held"]]
    if missing:
        cmds.append(["gh", "release", "upload", tag, "--repo", repo] + missing)
    return cmds


def publish_workflow_skips_data(repo=REPO):
    """Whether the publish workflow on the repository's default branch skips a pre-release. A release event runs the
    workflow file as the default branch has it, not as this checkout does: one without the gate would start the PyPI,
    snap and update-feed jobs for a data pack."""
    r = gh("api", "repos/%s/contents/%s" % (repo, PUBLISH_WORKFLOW), "-H", "Accept: application/vnd.github.raw", check=False)
    return r.returncode == 0 and PUBLISH_GATE in r.stdout


def publish(plan, yes=False, repo=REPO, fetch=fetch_digest):
    if plan["problems"]:
        show_plan(plan)
        return 1
    exists = gh("release", "view", plan["tag"], "--repo", repo, check=False).returncode == 0
    cmds = commands(plan, repo, exists)
    if yes and not exists and not publish_workflow_skips_data(repo):
        print("refused: %s on %s's default branch does not skip pre-releases (%s), so creating this release would "
              "start the publish jobs. Merge the gated workflow first." % (PUBLISH_WORKFLOW, repo, PUBLISH_GATE))
        return 1
    if not yes:
        show_plan(plan)
        print("\nDry run: nothing is created. With --yes this runs:")
        for c in cmds:
            print("  " + " ".join(shlex.quote(a) for a in c))
        print("  then downloads each file from %s and checks size and sha256" % maxi.RELEASE_URL.format(tag=plan["tag"], file="<file>"))
        print("  then writes %s" % relpath_or_abs(plan["pin_path"]))
        return 0
    for c in cmds:
        gh(*c[1:])
    bad = []
    for p in plan["files"]:
        size, sha = fetch(maxi.RELEASE_URL.format(tag=plan["tag"], file=p["name"]))
        if (size, sha) != (p["size"], p["sha256"]):
            bad.append(p["name"])
    if bad:
        print("uploaded, but not whole at the public URL: %s; the pin is not written" % ", ".join(bad))
        return 1
    with open(plan["pin_path"], "w", encoding="utf-8") as f:
        json.dump(plan["pin"], f, indent=2)
        f.write("\n")
    print("published %d file(s) to %s, checked at the public URL; commit %s" % (len(plan["files"]), plan["tag"], relpath_or_abs(plan["pin_path"])))
    return 0


# --- verify ----------------------------------------------------------------------------------------------------

def all_pin_files():
    """Every pin under zimi/assets: a JSON object with file, size, sha256 and tag."""
    found = []
    for path in sorted(glob.glob(os.path.join(ASSETS_DIR, "*.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                pin = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(pin, dict) and all(k in pin for k in PIN_KEYS):
            found.append(path)
    return found


def check(url, size, opener=urllib.request.urlopen):
    """None when ``url`` answers 200 with ``size`` bytes (when known), else what is wrong."""
    try:
        with opener(urllib.request.Request(url, method="HEAD"), timeout=TIMEOUT_S) as r:
            got = r.headers.get("Content-Length")
    except urllib.error.HTTPError as e:
        return "HTTP %d (a draft release's files are not public: pin a published release)" % e.code
    except OSError as e:
        return "unreachable (%s)" % e.__class__.__name__
    if size is not None and got is not None and int(got) != int(size):
        return "%s bytes, pinned %s" % (got, size)
    return None


def verify(paths=None, opener=urllib.request.urlopen, deep=False, fetch=fetch_digest):
    """Print one line per pinned file; 1 when any does not answer (with its size, and with --deep its sha256)."""
    bad = 0
    for path in paths if paths is not None else all_pin_files():
        if not os.path.exists(path):
            continue
        pin = read_pin(path)
        for (url, size), (_, _, sha) in zip(pinned_files(pin), pin_parts(pin)):
            problem = check(url, size, opener)
            if not problem and deep and sha:
                got = fetch(url)
                if got[1] != sha or (size is not None and got[0] != size):
                    problem = "downloads, but its size or sha256 differs from the pin"
            if problem:
                bad += 1
                print("::error::%s pins %s: %s" % (os.path.basename(path), url, problem))
            else:
                print("ok %s" % url)
    return 1 if bad else 0


# --- command line ----------------------------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "publish"):
        p = sub.add_parser(name)
        p.add_argument("pack")
        p.add_argument("--file", required=True, help="the built pack (for the tiles, the whole .zim book)")
        p.add_argument("--month", help="force the <YYYY-MM><letter> (default: this month, after the last letter shipped)")
        p.add_argument("--out", help="where chunks and staged names go (default: a new temp folder)")
        p.add_argument("--measure", action="store_true", help="tiles: build both flavours for their sizes (the pin carries them)")
        if name == "publish":
            p.add_argument("--yes", action="store_true", help="really publish (without it: print the commands only)")
    v = sub.add_parser("verify")
    v.add_argument("--deep", action="store_true", help="download every file and check its sha256")
    v.add_argument("pins", nargs="*")
    a = ap.parse_args(argv)
    if a.cmd == "verify":
        return verify(a.pins or None, deep=a.deep)
    try:
        held = release_assets()
    except (OSError, subprocess.SubprocessError) as e:
        raise SystemExit("cannot list what releases hold (gh): %s" % e)
    out = a.out or tempfile.mkdtemp(prefix="data-release-")
    plan = build_plan(a.pack, a.file, held, out, a.month, a.measure)
    if a.cmd == "plan":
        show_plan(plan)
        return 1 if plan["problems"] else 0
    return publish(plan, a.yes)


if __name__ == "__main__":
    sys.exit(main())
