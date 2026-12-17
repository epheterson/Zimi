"""WARC/WACZ → library ZIM — `zimi import <file.warc|.warc.gz|.wacz>`.

Conversion is done by openZIM's warc2zim, which can never be a direct Zimi
dependency: it pins ``requires-python >=3.14,<3.15`` plus a stack of exact
native-dep versions, and it is GPL-3 — the dependency boundary and the
license boundary are the same boundary. So warc2zim runs as a SIDECAR: a
dedicated venv under ``<data_dir>/tools/warc2zim/``, created on first use
with the best suitable interpreter on the machine and invoked strictly as a
subprocess.

Sidecar contract:

* Location: ``<data_dir>/tools/warc2zim/`` (a normal venv; its console
  script at ``bin/warc2zim`` — ``Scripts\\warc2zim.exe`` on Windows — is
  what Zimi runs). The venv is built in place and stamped with a marker
  file (``.zimi-sidecar.json``) only after ``pip install warc2zim``
  succeeds; a dir without the marker is a broken half-install and gets
  rebuilt. Venvs bake absolute paths into their scripts, so the build
  cannot use tmp-then-rename — the marker is the atomicity substitute.
* Interpreter: warc2zim requires Python >=3.14,<3.15. Zimi probes, in
  order, its own interpreter, ``python3.14``, and ``python3``, and takes
  the first whose version fits. None suitable → a clear error naming the
  requirement.
* Network: creating the venv runs ``pip install`` — a network operation.
  Under ``ZIMI_OFFLINE`` it is refused with a message pointing at the
  pre-seed path: run ``zimi import --setup`` once while the machine is
  connected (or install manually:
  ``python3.14 -m venv <data_dir>/tools/warc2zim`` then
  ``<venv>/bin/pip install warc2zim``, then run ``--setup`` to stamp it —
  or simply run one import). The conversion itself is fully local, so an
  air-gapped box with a pre-seeded sidecar imports archives forever.

The archive itself is deliberately uncapped — multi-GB WARCs are the
point. warc2zim's output streams through line by line, the finished ZIM is
staged next to its final path and ``os.replace``d into place (a partial
ZIM never appears under its final name), and the result registers into the
library through the same incremental path ``zimi create`` uses.
"""

import collections
import json
import os
import shutil
import subprocess
import time
import sys
import tempfile

import zimi.server as _srv
from zimi.creator import CreateError, _finish_output, _try_register
from zimi import subproc
from zimi.p2p import is_offline
from zimi.zimwriter import _slug, scraper_string

# warc2zim's own pin:
# a single Python minor version. Bump both bounds together when upstream moves.
WARC2ZIM_PY_MIN = (3, 14)
WARC2ZIM_PY_MAX_EXCL = (3, 15)
WARC2ZIM_REQUIREMENT = "warc2zim"
# The Python uv is asked for when it makes the sidecar (the add-on has no 3.14 of its own).
WARC2ZIM_PYTHON = "%d.%d" % WARC2ZIM_PY_MIN
PY_REQUIREMENT_TEXT = "Python >=3.14,<3.15"

_SIDECAR_MARKER = ".zimi-sidecar.json"
ARCHIVE_EXTS = (".warc", ".warc.gz", ".wacz")
# warc2zim's flag for appending to the Scraper metadata it writes.
SCRAPER_SUFFIX_FLAG = "--scraper-suffix"
# The shelf icon, for the ZIMs warc2zim writes rather than zimwriter. Probed
# like every other flag: an older sidecar simply is not asked.
ILLUSTRATION_FLAG = "--illustration"

OFFLINE_PRESEED_MSG = (
    "ZIMI_OFFLINE is set — installing the warc2zim sidecar needs the network "
    "(pip install into {dir}). Pre-seed it while connected: run "
    "`zimi import --setup` once, or manually create the venv with "
    "`python3.14 -m venv {dir}` and `{dir}/bin/pip install warc2zim`. "
    "Conversion itself is fully local once the sidecar exists."
)


# ── subprocess seams (monkeypatched in tests — no real pip runs there) ──────


def _run_capture(cmd, timeout=60):
    """Run a short command, return ``(returncode, stripped stdout)``. Any
    launch failure reads as a nonzero exit — probes treat both the same."""
    try:
        p = subproc.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    return p.returncode, (p.stdout or "").strip()


HEARTBEAT_SECONDS = 15.0


def _read_some(stream, exited):
    """The next bytes of ``stream``, or b"" at its end, or once the command
    has exited and nothing more arrives within a moment. A tool that starts
    a helper process (ArcticZim's build leaves a multiprocessing forkserver
    behind) hands it the pipe, and that helper can outlive the tool with the
    pipe open: a reader that waits for end-of-file then waits forever."""
    if os.name != "nt":
        import select

        while True:
            ready, _, _ = select.select([stream], [], [], 0.5)
            if ready:
                break
            if exited():
                return b""
    return stream.read1(65536) if hasattr(stream, "read1") else stream.read(4096)


def _stream_lines(stream, exited=lambda: False):
    """The lines of a byte stream, ended by a newline OR a carriage return.
    A progress bar (tqdm, pip) redraws with ``\r`` and never writes a
    newline until it is done, so a reader that splits on newlines alone sees
    an hour of progress as one line, at the end."""
    buf = b""
    while True:
        chunk = _read_some(stream, exited)
        if not chunk:
            break
        buf += chunk
        while True:
            i = min((k for k in (buf.find(b"\n"), buf.find(b"\r")) if k >= 0), default=-1)
            if i < 0:
                break
            line, buf = buf[:i], buf[i + 1:]
            if line:
                yield line.decode("utf-8", "replace")
    if buf:
        yield buf.decode("utf-8", "replace")


def _run_stream(cmd, sink, heartbeat_s=HEARTBEAT_SECONDS, watch=None, env=None):
    """Run a command, streaming every combined-output line through ``sink``.
    No timeout — warc2zim over a multi-GB WARC legitimately runs for hours.

    ``watch(line)``, when given, sees every line too and may end the command
    early: True for a success (a tool that has finished its work and does
    not know it), the string "fail" for a failure (a tool whose helper has
    died and that would wait for it forever).

    When the command prints nothing for ``heartbeat_s``, a line saying it is
    still running goes through ``sink`` instead: warc2zim converted cnn.com's
    recording for 86 s without a word, and a run pane that says nothing for
    that long reads as stuck (survey finding O3).

    ``env``, when given, is the child's whole environment (None inherits)."""
    import threading

    try:
        proc = subproc.popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
        )
    except OSError as e:
        sink(f"cannot run {cmd[0]}: {e}")
        return 1
    started = time.monotonic()
    last = [started]
    done = threading.Event()
    stopped = []  # the cancel the heartbeat met, for the job thread to raise

    def beat():
        while not done.wait(heartbeat_s / 4):
            if time.monotonic() - last[0] >= heartbeat_s:
                # The sink is the job's note(), which is also the cancellation
                # checkpoint: it RAISES when a cancel is pending. On the job
                # thread that unwinds the capture, which is the point; on this
                # thread it would be an unhandled exception in a daemon and a
                # traceback in the log for a cancel that worked. Stop beating
                # instead — the job thread is about to notice on its own.
                try:
                    sink(f"still converting… {int(time.monotonic() - started)}s")
                except Exception as e:
                    # A cancel: stop the command now rather than at its next
                    # line, which a silent pip download may not print for
                    # minutes; the job thread raises it once the command ends.
                    stopped.append(e)
                    subproc.terminate(proc)
                    return
                last[0] = time.monotonic()

    threading.Thread(target=beat, daemon=True).start()
    try:
        for line in _stream_lines(proc.stdout, lambda: proc.poll() is not None) if proc.stdout else ():
            last[0] = time.monotonic()
            sink(line)
            hit = watch(line) if watch is not None else False
            if hit:
                return 1 if hit == "fail" else 0
        rc = proc.wait()
        if stopped:
            raise stopped[0]
        return rc
    finally:
        done.set()
        # In the finally, not after it. `sink` is the job's note(), which is
        # the cancellation checkpoint and RAISES when a cancel is pending — the
        # designed path, taken every time somebody stops a capture. The reap
        # used to sit on the line below this block, so that path skipped both
        # killing the converter and collecting it, and warc2zim's Chrome tree
        # kept reading from disk for a capture already thrown away.
        subproc.stop(proc)


# ── sidecar venv management ─────────────────────────────────────────────────


# Where an image that carries its own sidecar keeps it (the Docker image: the
# data folder is a volume the venv must not live in, or every volume would need
# a 230 MB copy). A sidecar of the same name in the data folder wins, so an
# operator who ran `zimi import --setup` or updated one keeps theirs.
BUNDLED_SIDECARS_DIR = "/opt/zimi-sidecars"


def own_sidecar_dir():
    """The venv Zimi builds in its data folder (never the one an install ships)."""
    return os.path.join(_srv.ZIMI_DATA_DIR, "tools", "warc2zim")


#: Where uv keeps the Pythons it fetches for sidecars, beside them in the data folder.
UV_PYTHON_DIRNAME = "python"


def sidecar_dir():
    own = own_sidecar_dir()
    bundled = os.path.join(BUNDLED_SIDECARS_DIR, "warc2zim")
    if not _installed(own) and _installed(bundled):
        return bundled
    return own


def _venv_bin(venv, name):
    if os.name == "nt":
        return os.path.join(venv, "Scripts", name + ".exe")
    return os.path.join(venv, "bin", name)


def build_venv(venv, python, requirements, ready, say, run=None, uv=None):
    """A sidecar from nothing: ``python -m venv`` then pip-installs
    ``requirements`` into it; with ``uv`` (its path), uv makes the venv with
    the Python ``python`` names (a version, fetched by uv when it has none)
    and installs into it. True when ``ready`` (a file the install puts in
    it) exists afterwards; otherwise the venv is removed, so a half-built one
    is never taken for an install. Whatever is at ``venv`` goes first: call it
    only where there is no working install to keep. ``run`` streams each command's output to
    ``say`` (a caller passes its own, for its tests); ``say`` raising stops
    the install and removes what it built."""
    run = run or _run_stream
    if os.path.isdir(venv):
        # A venv can't be repaired in place with any confidence.
        shutil.rmtree(venv)
    os.makedirs(os.path.dirname(venv), exist_ok=True)
    own = _venv_bin(venv, "python")
    extra = {}
    cache = None
    if uv:
        create = [uv, "venv", "--python", python, venv]
        install = [uv, "pip", "install", "--python", own, *requirements]
        # The venv links to the Python uv fetches, and uv keeps both it and its cache under the user's home by
        # default. A container's home may be unwritable (Docker's is /) and is not kept when an update replaces the
        # container, so the Python goes beside the venv in the data folder, and the cache is this build's alone.
        cache = tempfile.mkdtemp(prefix="zimi-uv-")
        extra["env"] = {
            **os.environ,
            "UV_PYTHON_INSTALL_DIR": os.path.join(os.path.dirname(venv), UV_PYTHON_DIRNAME),
            "UV_CACHE_DIR": cache,
            "UV_LINK_MODE": "copy",  # the cache is removed when the build ends
        }
    else:
        create = [python, "-m", "venv", venv]
        install = [own, "-m", "pip", "install", "--upgrade", *requirements]
    try:
        rc = run(create, say, **extra)
        if rc == 0:
            rc = run(install, say, **extra)
    except BaseException:
        # ``say`` may raise to stop the install (a cancel); the runner has
        # already stopped the command, and a half-built venv must not stay.
        shutil.rmtree(venv, ignore_errors=True)
        raise
    finally:
        if cache:
            shutil.rmtree(cache, ignore_errors=True)
    if rc == 0 and os.path.exists(ready):
        return True
    shutil.rmtree(venv, ignore_errors=True)
    return False


def _marker_path(venv):
    return os.path.join(venv, _SIDECAR_MARKER)


def _read_marker(venv):
    return _srv._read_json_dict(_marker_path(venv))


def _write_marker(venv, **fields):
    with open(_marker_path(venv), "w", encoding="utf-8") as f:
        json.dump(fields, f, indent=2)


def _installed(venv):
    """Installed = console script present, the post-install marker exists, and the venv's Python is still there.
    A dir missing any of them is broken and gets rebuilt."""
    return venv_runs(venv) and os.path.exists(_venv_bin(venv, "warc2zim")) and os.path.exists(_marker_path(venv))


def venv_runs(venv):
    """Whether the venv's interpreter exists. A venv links to the Python that made it; when that Python is gone (one
    uv fetched into a container's home, lost on update), every script in it fails with "No such file or directory"."""
    return os.path.exists(_venv_bin(venv, "python"))


def _python_candidates():
    cands = [sys.executable, "python3.14", "python3"]
    seen = set()
    out = []
    for c in cands:
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out


def _probe_python(cand):
    """``(major, minor)`` reported by the candidate interpreter, or None."""
    rc, out = _run_capture(
        [cand, "-c", "import sys; print('%d %d' % sys.version_info[:2])"]
    )
    if rc != 0:
        return None
    try:
        major, minor = (int(x) for x in out.split())
    except ValueError:
        return None
    return major, minor


def _find_python():
    """First interpreter satisfying warc2zim's pin; CreateError names the
    requirement (and what WAS found) when nothing fits."""
    found = []
    for cand in _python_candidates():
        ver = _probe_python(cand)
        if ver is None:
            continue
        if WARC2ZIM_PY_MIN <= ver < WARC2ZIM_PY_MAX_EXCL:
            return cand, ver
        found.append(f"{cand} is {ver[0]}.{ver[1]}")
    detail = f" (checked: {'; '.join(found)})" if found else ""
    raise CreateError(
        f"warc2zim requires {PY_REQUIREMENT_TEXT} and no suitable interpreter "
        f"was found{detail}. Install Python 3.14 and re-run."
    )


def _supports_flag(exe, flag):
    """Whether this warc2zim knows ``flag``. The sidecar is whatever pip had
    on the day it was built, so a stamp Zimi wants must never be the reason an
    import fails — an older warc2zim simply doesn't get asked for it."""
    rc, out = _run_capture([exe, "--help"])
    return rc == 0 and flag in out


def _tool_version(exe):
    rc, out = _run_capture([exe, "--version"])
    if rc != 0 or not out:
        return None
    return out.split()[-1]


def ensure_sidecar(sink=None):
    """Return the warc2zim console-script path, installing the sidecar venv
    on first use. Raises CreateError when offline (with the pre-seed story),
    when no suitable Python exists, or when the install fails."""
    say = sink or (lambda _line: None)
    venv = sidecar_dir()
    exe = _venv_bin(venv, "warc2zim")
    if _installed(venv):
        # An ALREADY-installed sidecar gets the patch check too, not just a
        # freshly built one. Hooking only the install path meant every machine
        # that had run an import before the fix kept the shredding
        # zimscraperlib forever — prod's sidecar lives in a persistent volume,
        # so it survived every deploy and every alive capture there came out
        # with its images pointing at fragments of a query string while the
        # same capture ran clean locally.
        #
        # Cheap and idempotent: reads one file, and returns "not needed" the
        # moment upstream ships the fix. Recorded in the marker either way, so
        # `zimi import --status` can say what this machine is actually running.
        state = _patch_srcset_comma_bug(venv, say)
        _patch_block_scoped_globals(venv, say)
        make_portable(venv, say)
        if state == "applied":
            marker = _read_marker(venv)
            marker["srcset_patch"] = state
            _write_marker(venv, **marker)
        return exe
    if is_offline():
        raise CreateError(OFFLINE_PRESEED_MSG.format(dir=venv))
    # No marker but a directory: a previous install died mid-flight, and
    # build_venv starts it again from nothing.
    try:
        py, ver = _find_python()
    except CreateError as no_python:
        # No Python 3.14 here (a desktop app has none): the add-on fetches uv, which fetches its own.
        return _ensure_via_addon(exe, say, no_python)
    say(f"creating warc2zim sidecar (Python {ver[0]}.{ver[1]} via {py}) at {venv}")
    if not build_venv(venv, py, [WARC2ZIM_REQUIREMENT], exe, say):
        # Never "see the output above": by the time anyone reads this in a
        # journal or an activity row, the stream it pointed at is gone.
        raise CreateError(
            "warc2zim sidecar install failed (the job log has the tool's "
            "output). Nothing was left behind; re-run to try again."
        )
    finish_sidecar(venv, say, python=f"{ver[0]}.{ver[1]}")
    return exe


def _ensure_via_addon(exe, say, no_python):
    """The sidecar from the warc2zim add-on (uv and its own Python): installed here under Automatically, otherwise
    the job is told where to add it. Raises CreateError when that is not possible."""
    from zimi import addons

    if addons.supported() and addons.ensure("warc2zim", say):
        return exe
    if not addons.supported():
        raise no_python
    raise CreateError(addons.refusal("warc2zim", str(no_python).rstrip(". ")))


def finish_sidecar(venv, say, python=WARC2ZIM_PYTHON):
    """A freshly built sidecar: the one-time script patches, and the marker that makes Zimi treat it as installed."""
    version = _tool_version(_venv_bin(venv, "warc2zim"))
    patched = _patch_srcset_comma_bug(venv, say)
    _patch_block_scoped_globals(venv, say)
    make_portable(venv, say)
    _write_marker(venv, warc2zim=version, python=python, srcset_patch=patched)
    say(f"warc2zim {version or '(unknown version)'} ready")


# ── one upstream bug, held open until upstream closes it ────────────────────
#
# zimscraperlib's srcset rewriter splits the attribute on a bare comma:
#
#     value_list = attr_value.split(",")          # rewriting/html.py
#
# A srcset candidate URL may itself CONTAIN commas — every Cloudinary- or
# imgix-style image API puts them in the transform segment, and CNN's does:
# `?c=16x9&q=h_720,w_1280,c_fill/f_webp`. Split on the bare comma and one
# candidate becomes three: a URL truncated at the first comma, then `w_1280`,
# then `c_fill/f_webp`. All three are rewritten into the ZIM as image
# addresses, and the page renders with almost no pictures.
#
# Measured on a warc2zim 2.3.1 capture of cnn.com: 289 fragment candidates
# across 163 srcset attributes, 2 of 68 images rendering. It affects warc2zim,
# zimit and every openZIM scraper that rewrites HTML, so it is being reported
# upstream rather than only worked around — but the alive engine is unusable on
# a large slice of the web until that lands, and a shipped engine that produces
# archives with no pictures is not a thing to ship.
#
# So: a surgical, idempotent, self-removing patch. It matches the exact buggy
# body, refuses to touch anything else, and does nothing at all once the
# installed version no longer contains it. The marker records whether it
# applied, so an operator can tell what their sidecar is running.
_SRCSET_BUG = 'value_list = attr_value.split(",")'

_SRCSET_FIX = """value_list = _zimi_split_srcset(attr_value)"""

_SRCSET_HELPER = '''

def _zimi_split_srcset(value):
    """Split a srcset into candidate strings per the HTML spec.

    Patched in by Zimi. A candidate URL may contain commas, so splitting the
    attribute on one shreds it. The spec's rule is positional: skip leading
    whitespace and commas, take the run of non-whitespace as the URL, and
    everything to the next comma is the descriptor. Returns the candidates in
    the shape the caller already expects — "<url> <descriptor>" strings.
    """
    out = []
    i, n = 0, len(value)
    while i < n:
        while i < n and (value[i].isspace() or value[i] == ","):
            i += 1
        if i >= n:
            break
        start = i
        while i < n and not value[i].isspace():
            i += 1
        url = value[start:i]
        desc_start = i
        while i < n and value[i] != ",":
            i += 1
        descriptor = value[desc_start:i].strip()
        out.append(url + " " + descriptor if descriptor else url)
    return out
'''


def _patch_srcset_comma_bug(venv, say):
    """Fix zimscraperlib's srcset splitter in this venv. Returns what happened.

    Idempotent and self-removing: a version that no longer carries the bug is
    left untouched and reports "not needed", so the day upstream ships the fix
    this quietly stops doing anything."""
    import glob

    hits = glob.glob(
        os.path.join(
            venv, "lib", "*", "site-packages", "zimscraperlib", "rewriting", "html.py"
        )
    )
    if not hits:
        return "not found"
    path = hits[0]
    try:
        with open(path, encoding="utf-8") as f:
            source = f.read()
    except OSError:
        return "unreadable"
    if _SRCSET_BUG not in source:
        return "not needed"
    patched = source.replace(_SRCSET_BUG, _SRCSET_FIX, 1) + _SRCSET_HELPER
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(patched)
    except OSError as e:
        say(f"could not patch zimscraperlib's srcset splitter: {e}")
        return "failed"
    say("patched zimscraperlib's srcset splitter (upstream comma bug)")
    return "applied"


# zimscraperlib wraps any inline script that touches a global (window, self,
# location...) in a bare block, so wombat can shadow those names with `let`
# declarations. Upstream knows the block is wrong for globals — the code says
# so and points at python-scraperlib#329 — because `const`, `let` and `class`
# declared inside a bare block are block-scoped and never reach the page. A
# page that defines its data in one inline script and reads it from another
# therefore breaks with "X is not defined", with every byte of X sitting right
# there in the ZIM. nerdfonts.com/cheat-sheet (issue #64) is exactly that:
# `const glyphs = {...}` in the page, `glyphs` used by cheat-sheet.js, search
# finds nothing.
#
# `var` would have leaked to global scope the way the page expects. This does
# what `var` would have done: before the block closes, each name declared at
# its top level is assigned onto the global the page is running under. The
# declaring script is unchanged; the reading script finds what it was always
# meant to find.
_BLOCK_GLOBALS_BUG = (
    "            new_text = self.first_buff + new_text + self.last_buff"
)
_BLOCK_GLOBALS_FIX = (
    "            new_text = self.first_buff + new_text "
    "+ _zimi_hoist_block_globals(text) + self.last_buff"
)
_BLOCK_GLOBALS_HELPER = '# ── Zimi patch: hoist block-scoped globals (python-scraperlib#329) ──────────\nimport re as _zimi_re\n\n_ZIMI_DECL_RX = _zimi_re.compile(r"\\b(?:const|let|class)\\s+([A-Za-z_$][\\w$]*)")\n_ZIMI_QUOTES = (\'"\', "\'", "`")\n# Never hoisted. These are the names wombat shadows with `let` inside the\n# block, plus `arguments`: a page that writes `const location = ...` gets\n# its own binding, and `self.location = location` would NAVIGATE the page.\n_ZIMI_NEVER = frozenset(\n    ("window", "globalThis", "self", "document", "location", "top",\n     "parent", "frames", "opener", "arguments")\n)\n\n\ndef _zimi_top_level_names(text):\n    """Names declared with const/let/class at brace depth 0 of `text`.\n\n    A small scanner, not a parser: it tracks {}, () and [] depth and skips\n    string, template and comment bodies so a brace inside a string does not\n    count. Regex literals are the one construct it does not model, and a\n    `{` inside one can only make it miss a declaration, never invent one."""\n    names, depth, i, n = [], 0, 0, len(text)\n    while i < n:\n        c = text[i]\n        if c in _ZIMI_QUOTES:\n            q, i = c, i + 1\n            while i < n and text[i] != q:\n                i += 2 if text[i] == "\\\\" else 1\n            i += 1\n            continue\n        if c == "/" and i + 1 < n and text[i + 1] == "/":\n            i = text.find("\\n", i)\n            if i < 0:\n                break\n            continue\n        if c == "/" and i + 1 < n and text[i + 1] == "*":\n            i = text.find("*/", i + 2)\n            if i < 0:\n                break\n            i += 2\n            continue\n        if c in "{([":\n            depth += 1\n        elif c in "})]":\n            depth = max(0, depth - 1)\n        elif depth == 0 and c in "clC":\n            m = _ZIMI_DECL_RX.match(text, i)\n            boundary = i == 0 or not (text[i - 1].isalnum() or text[i - 1] in "_$.")\n            if m and boundary:\n                names.append(m.group(1))\n                i = m.end()\n                continue\n        i += 1\n    seen, out = set(), []\n    for name in names:\n        if name in _ZIMI_NEVER:\n            continue\n        if name not in seen:\n            seen.add(name)\n            out.append(name)\n    return out\n\n\ndef _zimi_hoist_block_globals(text):\n    """The assignments that give block-scoped declarations global reach.\n\n    Appended inside wombat\'s block, before it closes, so each name is assigned\n    onto the global the page runs under — what `var` would have done."""\n    names = _zimi_top_level_names(text)\n    if not names:\n        return ""\n    return "\\n" + "".join(\n        "try{self." + n + "=" + n + ";}catch(_zimi_e){}\\n" for n in names\n    )\n'


def _patch_block_scoped_globals(venv, say):
    """Give wombat's block-wrapped inline scripts their globals back.

    Same contract as the srcset patch: idempotent, and self-removing the day
    upstream stops emitting the line this replaces."""
    import glob

    hits = glob.glob(
        os.path.join(
            venv, "lib", "*", "site-packages", "zimscraperlib", "rewriting", "js.py"
        )
    )
    if not hits:
        return "not found"
    path = hits[0]
    try:
        with open(path, encoding="utf-8") as f:
            source = f.read()
    except OSError:
        return "unreadable"
    header = _BLOCK_GLOBALS_HELPER.strip().splitlines()[0]
    if _BLOCK_GLOBALS_FIX in source:
        if _BLOCK_GLOBALS_HELPER.strip() in source:
            return "applied"
        # An older helper is installed. Replace it from its header on.
        cut = source.find(header)
        base = source[:cut].rstrip() + "\n" if cut >= 0 else source
        patched = base + _BLOCK_GLOBALS_HELPER
    elif _BLOCK_GLOBALS_BUG not in source:
        return "not needed"
    else:
        patched = source.replace(_BLOCK_GLOBALS_BUG, _BLOCK_GLOBALS_FIX, 1)
        patched += _BLOCK_GLOBALS_HELPER
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(patched)
    except OSError as e:
        say(f"could not patch zimscraperlib's script wrapper: {e}")
        return "failed"
    say("patched zimscraperlib's script wrapper (block-scoped globals, #329)")
    return "applied"


# zimscraperlib imports cairosvg at the top of its image module, and cairosvg loads libcairo when it is imported: on a
# Mac without Homebrew's cairo or a Windows without GTK the whole sidecar dies at start ("no library called
# libcairo-2.dll"), over a feature (turning an SVG icon into a PNG) warc2zim already survives losing. So it is imported
# on first use instead; warc2zim catches the failure per icon and falls back to its default illustration.
_CAIRO_IMPORT = "import cairosvg  # pyright: ignore[reportMissingTypeStubs]"
_CAIRO_LAZY = """class _LazyCairoSvg:  # zimi: libcairo loads when an SVG is converted, not when the module is imported
    def __getattr__(self, name):
        import cairosvg

        return getattr(cairosvg, name)


cairosvg = _LazyCairoSvg()"""


def _patch_lazy_cairosvg(venv, say):
    """Idempotent, and self-removing the day upstream stops importing cairosvg at the top."""
    import glob

    hits = glob.glob(os.path.join(venv, "lib", "*", "site-packages", "zimscraperlib", "image", "conversion.py"))
    hits += glob.glob(os.path.join(venv, "Lib", "site-packages", "zimscraperlib", "image", "conversion.py"))
    if not hits:
        return "not found"
    try:
        with open(hits[0], encoding="utf-8") as f:
            source = f.read()
    except OSError:
        return "unreadable"
    if _CAIRO_LAZY in source:
        return "applied"
    if _CAIRO_IMPORT not in source:
        return "not needed"
    try:
        with open(hits[0], "w", encoding="utf-8") as f:
            f.write(source.replace(_CAIRO_IMPORT, _CAIRO_LAZY, 1))
    except OSError as e:
        say(f"could not patch zimscraperlib's image module: {e}")
        return "failed"
    say("patched zimscraperlib's image module (libcairo loaded when an SVG is converted)")
    return "applied"


# python-magic needs the libmagic C library, which a Mac without Homebrew and a Windows machine do not have, and
# zimscraperlib imports it at the top of its filesystem module: the sidecar died on `import magic` (found on an Apple
# silicon Mac). warc2zim uses it for one call, magic.from_buffer(content, mime=True); where the library is missing, a
# module of the same name answers it from puremagic's signatures and the standard library instead.
_MAGIC_SHIM = '''"""zimi shim: python-magic needs libmagic, which this machine does not have. The two calls the sidecar's
libraries make, answered from puremagic's signatures when it is installed and from a few well-known ones otherwise."""
import mimetypes

try:
    import puremagic
except Exception:  # pragma: no cover
    puremagic = None

_SIGNATURES = (
    (b"\\x89PNG\\r\\n\\x1a\\n", "image/png"), (b"\\xff\\xd8\\xff", "image/jpeg"), (b"GIF8", "image/gif"),
    (b"%PDF-", "application/pdf"), (b"PK\\x03\\x04", "application/zip"), (b"\\x1f\\x8b", "application/gzip"),
    (b"RIFF", "image/webp"), (b"\\x00\\x00\\x01\\x00", "image/vnd.microsoft.icon"),
)


def _kind(data, name=None):
    head = bytes(data[:4096])
    if puremagic is not None:
        try:
            got = puremagic.from_string(head, mime=True)
            got = got[0] if isinstance(got, (list, tuple)) else got
            if got:
                return got
        except Exception:
            pass
    for sig, mime in _SIGNATURES:
        if head.startswith(sig):
            return "image/webp" if sig == b"RIFF" and head[8:12] != b"WEBP" else mime
    try:
        text = head.decode("utf-8")
    except UnicodeDecodeError:
        return "application/octet-stream"
    low = text.lstrip().lower()
    if low.startswith("<svg") or ("<svg" in low[:600] and low.startswith("<?xml")):
        return "image/svg+xml"
    if low.startswith("<?xml"):
        return "application/xml"
    if low.startswith("<!doctype html") or "<html" in low[:1024] or "<body" in low[:1024]:
        return "text/html"
    guess = mimetypes.guess_type(name or "")[0]
    return guess if guess and guess.startswith("text/") else "text/plain"


def from_buffer(buffer, mime=False):
    data = buffer.encode("utf-8") if isinstance(buffer, str) else bytes(buffer)
    return _kind(data)


def from_file(filename, mime=False):
    with open(filename, "rb") as f:
        return _kind(f.read(4096), str(filename))


class Magic:
    def __init__(self, mime=False, **_kw):
        self.mime = mime

    def from_buffer(self, buffer):
        return from_buffer(buffer)

    def from_file(self, filename):
        return from_file(filename)
'''


def _patch_magic_shim(venv, say):
    """Where ``import magic`` fails in the sidecar's own Python (no libmagic), a module of that name that answers
    without it. Idempotent; a machine that has libmagic is left alone."""
    import glob

    probe = _venv_bin(venv, "python")
    if not os.path.exists(probe):
        return "not found"
    rc, _out = _run_capture([probe, "-c", "import magic"])
    hits = glob.glob(os.path.join(venv, "lib", "*", "site-packages", "magic", "__init__.py")) + glob.glob(
        os.path.join(venv, "Lib", "site-packages", "magic", "__init__.py")
    )
    if not hits:
        return "not found"
    try:
        with open(hits[0], encoding="utf-8") as f:
            current = f.read()
    except OSError:
        return "unreadable"
    if current.startswith(_MAGIC_SHIM.splitlines()[0]):
        return "applied"
    if rc == 0:
        return "not needed"
    try:
        with open(hits[0], "w", encoding="utf-8") as f:
            f.write(_MAGIC_SHIM)
    except OSError as e:
        say(f"could not give the sidecar a libmagic stand-in: {e}")
        return "failed"
    say("this machine has no libmagic: the sidecar uses a stand-in for python-magic")
    return "applied"


def make_portable(venv, say):
    """What a sidecar built on a machine without the system libraries (macOS without Homebrew, Windows) needs to start."""
    _patch_lazy_cairosvg(venv, say)
    _patch_magic_shim(venv, say)


def sidecar_status():
    """``{"dir", "installed", "version", "python"}`` — version live from the
    tool when possible, else from the install marker."""
    venv = sidecar_dir()
    installed = _installed(venv)
    marker = _read_marker(venv) if installed else {}
    version = None
    if installed:
        version = _tool_version(_venv_bin(venv, "warc2zim")) or marker.get("warc2zim")
    return {
        "dir": venv,
        "installed": installed,
        "version": version,
        "python": marker.get("python"),
    }


# ── the import itself ───────────────────────────────────────────────────────


def _archive_stem(filename):
    low = filename.lower()
    for ext in (".warc.gz",) + ARCHIVE_EXTS:
        if low.endswith(ext):
            return filename[: -len(ext)]
    return os.path.splitext(filename)[0]


def convert_archive(
    archive,
    out,
    *,
    zim_name,
    title=None,
    description=None,
    main_url=None,
    language=None,
    tags=None,
    creator_name=None,
    publisher=None,
    source=None,
    illustration=None,
    sink=None,
):
    """Run the sidecar over one archive and land the ZIM at ``out``.

    The conversion, alone: no path derivation, no library registration, no
    argument validation beyond what warc2zim itself will do. ``zimi import``
    reaches this through ``import_archive`` and the alive engine reaches it
    directly, which is the whole reason it is its own function — the alive
    engine already knows its output path, its title and which URL is the main
    page, and none of that should have to be reverse-engineered from a
    filename.

    Every optional field is omitted from the command line when it is not
    given, so the flags ``zimi import`` sends are exactly the flags it has
    always sent. Raises CreateError on any failure."""
    say = sink or (lambda _line: None)
    exe = ensure_sidecar(sink=sink)
    # warc2zim writes into a staging dir BESIDE the final path (same
    # filesystem, so the finishing os.replace is atomic — a partial ZIM
    # never appears under its final name).
    staging = tempfile.mkdtemp(prefix=".zimi-import-", dir=os.path.dirname(out))
    cmd = [
        exe,
        archive,
        "--name",
        zim_name,
        "--output",
        staging,
        "--zim-file",
        os.path.basename(out),
    ]
    if title:
        cmd += ["--title", title]
    if description:
        cmd += ["--description", description]
    # Which URL the ZIM opens on. Without it warc2zim takes the first text/html
    # record it meets, which for a site crawl is the seed only by luck.
    if main_url:
        cmd += ["--url", main_url]
    if language:
        cmd += ["--lang", language]
    if tags:
        cmd += ["--tags", tags]
    if creator_name:
        cmd += ["--creator", creator_name]
    if publisher and _supports_flag(exe, "--publisher"):
        cmd += ["--publisher", publisher]
    if source:
        cmd += ["--source", source]
    # warc2zim writes the ZIM, so Zimi has no Creator to add its own metadata
    # to. The Scraper string is the one field it can reach: warc2zim appends
    # this suffix to its own, so the ZIM still says which Zimi made it.
    if _supports_flag(exe, SCRAPER_SUFFIX_FLAG):
        cmd += [SCRAPER_SUFFIX_FLAG, scraper_string()]
    # The shelf icon. Every ZIM zimwriter builds gets one — the site's favicon,
    # or a generated identicon — but these are written by warc2zim, which was
    # never handed anything, so an alive or zimit capture arrived in the library
    # as a blank tile among named neighbours. Same illustration the other
    # engines use, handed over as a file because that is what the flag takes.
    illo_dir = None
    if illustration and _supports_flag(exe, ILLUSTRATION_FLAG):
        illo_dir = tempfile.mkdtemp(prefix=".zimi-illo-")
        illo_path = os.path.join(illo_dir, "illustration.png")
        with open(illo_path, "wb") as f:
            f.write(illustration)
        cmd += [ILLUSTRATION_FLAG, illo_path]
    try:
        say(f"converting {os.path.basename(archive)} with warc2zim…")
        # Keep the last few output lines riding along with the failure. The
        # live log is a stream: by the time anyone reads a failed job's journal
        # record, "the output above" no longer exists anywhere. A prod
        # conversion failure was undiagnosable for exactly this reason (the
        # real error — a missing libmagic — lived only in the vanished stream).
        tail = collections.deque(maxlen=6)

        def _say_and_keep(line):
            tail.append(line)
            say(line)

        rc = _run_stream(cmd, _say_and_keep)
        if rc != 0:
            detail = "; ".join(t.strip() for t in tail if t.strip())[-400:]
            suffix = f": {detail}" if detail else " and printed nothing"
            raise CreateError(f"warc2zim failed (exit {rc}){suffix}")
        staged = os.path.join(staging, os.path.basename(out))
        if not os.path.exists(staged):
            raise CreateError("warc2zim reported success but produced no ZIM file")
        _require_front_door(staged)
        os.replace(staged, out)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        if illo_dir:
            shutil.rmtree(illo_dir, ignore_errors=True)
    return out


def _require_front_door(path):
    """Refuse a ZIM with no main entry.

    warc2zim picks its main page by matching ``--url`` against a URL it
    recorded. When nothing matches it does not fail — it writes a complete ZIM
    with no front door, and exits 0. Opening one shows nothing at all, and the
    job that produced it reported success: a capture of cnn.com landed in the
    library that way while apple.com, whose URL did match, was fine.

    Checked before the staged file is moved into place, so a ZIM nobody can
    open is never registered."""
    try:
        from libzim.reader import Archive
    except ImportError:
        return
    try:
        has_main = Archive(path).has_main_entry
    except Exception:
        # Only the stated invariant is enforced here. A file this cannot open
        # at all is a different failure with its own reporting, and claiming it
        # under this message would send the reader after the wrong cause.
        return
    if not has_main:
        raise CreateError(
            "the conversion produced a ZIM with no main page, so it would open "
            "on nothing. This happens when the address asked for is not one the "
            "recording holds — try the address the site actually settles on."
        )


def import_archive(
    archive,
    *,
    name=None,
    title=None,
    description=None,
    creator_name=None,
    publisher=None,
    tags=None,
    out_dir=None,
    out_path=None,
    register=False,
    sink=None,
):
    """Convert one WARC/WARC.GZ/WACZ into a ZIM via the sidecar. Returns
    ``{"path", "name", "registered"}``; raises CreateError with a user-facing
    message on refusal. The archive size is deliberately uncapped.

    Provenance is thinner than in Zimi's own engines because warc2zim writes
    the ZIM: there is no Creator to add ``X-Zimi-History`` to. Zimi stamps what
    it can reach — its name and version, appended to warc2zim's Scraper."""
    archive = os.path.abspath(archive)
    if not os.path.isfile(archive):
        raise CreateError(f"archive not found: {archive}")
    if not archive.lower().endswith(ARCHIVE_EXTS):
        raise CreateError(
            "not a web archive — expected .warc, .warc.gz or .wacz, got "
            + os.path.basename(archive)
        )
    # Before the output path is resolved, which creates a directory: a machine
    # with no sidecar and no network refuses this import, and it must refuse it
    # without having made anything first. convert_archive asks again, and the
    # second ask is two stat calls.
    ensure_sidecar(sink=sink)
    stem = _archive_stem(os.path.basename(archive))
    zim_name = name or _slug(stem, "archive")
    out = _finish_output(out_dir or _srv.ZIM_DIR, out_path, zim_name)
    convert_archive(
        archive,
        out,
        zim_name=zim_name,
        title=title,
        description=description,
        creator_name=creator_name,
        publisher=publisher,
        tags=";".join(tags) if tags else None,
        sink=sink,
    )
    registered = _try_register(out) if register else False
    return {"path": out, "name": zim_name, "registered": registered}


# ── CLI ─────────────────────────────────────────────────────────────────────


def cli_import(args):
    """`zimi import` — convert an archive, or report/prepare the sidecar.
    Exit 2 with a one-line message on any user-fixable failure, matching the
    create/backup CLI convention."""
    if args.status:
        st = sidecar_status()
        if st["installed"]:
            ver = st["version"] or "unknown version"
            py = f", Python {st['python']}" if st["python"] else ""
            print(f"warc2zim sidecar: installed (warc2zim {ver}{py})")
            print(f"  venv: {st['dir']}")
        else:
            print("warc2zim sidecar: not installed")
            print(f"  would live at: {st['dir']}")
            print(
                "  it is created automatically on the first `zimi import "
                "<archive>` (network needed once);"
            )
            print(
                "  pre-seed offline machines with `zimi import --setup` "
                "while connected."
            )
        return
    try:
        if args.setup:
            ensure_sidecar(sink=print)
            st = sidecar_status()
            print(f"sidecar ready: warc2zim {st['version'] or '?'} at {st['dir']}")
            if not args.file:
                return
        if not args.file:
            print(
                "zimi: nothing to import — pass a .warc/.warc.gz/.wacz file "
                "(or use --status / --setup)",
                file=sys.stderr,
            )
            sys.exit(2)
        from zimi.crawler import DETAIL_KEYS, detail_kwargs, zim_details

        details = zim_details({k: getattr(args, k, None) for k in DETAIL_KEYS})
        info = import_archive(
            args.file,
            name=args.name,
            title=args.title,
            **detail_kwargs(details),
            out_path=args.out,
            register=not args.out,
            sink=print,
        )
    except CreateError as e:
        print(f"zimi: {e}", file=sys.stderr)
        sys.exit(2)
    print(f"ZIM written: {info['path']}")
    if info["registered"]:
        print("  registered in the library — no rescan needed")
    elif not args.out:
        print(
            "  note: library registration failed; the file is in place and "
            "will appear on the next library scan"
        )
