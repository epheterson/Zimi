"""Shared test isolation.

Tests never touch the network around them: a test server that starts
BitTorrent must not ask the router to open a port (one did, 2026-09-28,
and left a 24-hour UPnP mapping on the developer's router). UPnP and
NAT-PMP are off for every test except the ones about them.

Zimi keeps open archives in pools keyed by a ZIM's short name. The running
server clears them whenever the library changes (a download, an update, a
refresh); a test that points the server at a new library directly does
not, so a later test whose fixture ZIM has the same short name as an
earlier one's read the earlier file. Each passed alone and failed in the
full suite. Every test starts with empty pools.

The rate limiter's buckets are process-wide too, keyed by client IP, and
every in-process test server is 127.0.0.1. A fast run (the CI runner)
spent the minute's budget in earlier tests, and a later test's search or
catalog came back 429: "no results", a missing app. Every test starts
with a full budget.

Search answers are cached for fifteen minutes by query, and title indexes
held open by ZIM name: the same short names again. Every test starts with
neither (cleared in memory only; the server's own clear also writes the
suggest cache to whatever data dir the last test left behind).
"""

import inspect
import json
import math
import os
import re
import shutil
import socketserver
from pathlib import Path

import pytest

# The best answer card is off unless the operator turns it on; its tests are
# about the card, so the suite runs with it on (set before zimi.http reads it).
os.environ.setdefault("ZIMI_BEST_ANSWER", "1")
# Zimi's own ZIMs (ZimiGames, the Almanac) would join every test library, a single-ZIM
# library among them; tests/test_ownzims.py turns them on for its own.
os.environ.setdefault("ZIMI_BUILTIN_ZIMS", "0")
# The suite's premise is the defaults: BitTorrent on, the network reachable.
# A shell that exports ZIMI_TORRENT=0, ZIMI_BT or ZIMI_OFFLINE=1 (the release gate, a
# developer who runs a server) would flip ~60 tests, so they are dropped here,
# before any test module reads them, in every pytest-xdist worker too. A test
# that needs either one sets it itself (monkeypatch.setenv).
for _var in ("ZIMI_TORRENT", "ZIMI_BT", "ZIMI_OFFLINE"):
    os.environ.pop(_var, None)

# A test's static file server is a stock socketserver: its listen backlog of 5 overflows when a page asks for dozens
# of scripts at once on a busy machine, and the overflow is a connection reset on a script the page needed (the
# game's Watch never registered, the splash offered only "New game"). Zimi's own server listens with a backlog of
# 128 (server.LISTEN_BACKLOG); every test server gets the same.
socketserver.TCPServer.request_queue_size = 128


def _register_shard(config):
    spec = config.getoption("--shard")
    if spec:
        try:
            index, count = (int(part) for part in spec.split("/"))
        except ValueError:
            index = count = 0
        if not 1 <= index <= count:
            raise pytest.UsageError(f"--shard {spec}: want I/N with 1 <= I <= N")
        config.pluginmanager.register(_Shard(index, count), "zimi-shard")
    if os.environ.get("ZIMI_CI_LOG"):
        config.pluginmanager.register(_CiLog(config), "zimi-ci-log")


class _CiLog:
    """ZIMI_CI_LOG=1 (CI's browser shards): each test's start on a line of its own, and each failure's traceback the
    moment it fails, reruns too. A shard the step limit kills prints no summary, and -v holds a test's line open
    until it ends, so without this the log names neither the test a shard died in nor why the ones before it
    failed."""

    TAIL = 40  # lines of each traceback

    def __init__(self, config):
        self.config = config

    def _say(self, text):
        tr = self.config.pluginmanager.get_plugin("terminalreporter")
        if tr is not None:
            tr.write_line(text)

    def pytest_runtest_logstart(self, nodeid, location):
        self._say("START " + nodeid)

    def pytest_runtest_logreport(self, report):
        if report.outcome in ("failed", "rerun"):
            lines = (report.longreprtext or "").splitlines()[-self.TAIL:]
            self._say("%s %s (%s, %.0f s)\n    %s" % (report.outcome.upper(), report.nodeid, report.when,
                                                   report.duration, "\n    ".join(lines)))


def pytest_configure(config):
    """Each pytest run gets a base temp directory of its own. The default,
    <tmp>/pytest-of-<user>/pytest-N, is shared by every run on the machine,
    and pytest deletes all but the newest few: a second run (another
    terminal, another agent) removed a running run's directories out from
    under it (FileNotFoundError .../popen-gwN). Workers inherit the
    controller's directory from xdist."""
    _register_shard(config)
    import sys

    if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import browser_slots

    browser_slots.install()  # at most ZIMI_TEST_BROWSERS Chromiums at once on this machine, whatever -n says
    import browser_env

    browser_env.install()  # the local gate's drawn clock, CPU, frames and screen (ZIMI_AT_ISO...); nothing when unset
    if getattr(config, "workerinput", None) is not None or config.option.basetemp:
        return
    import tempfile

    config.option.basetemp = Path(tempfile.mkdtemp(prefix="zimi-pytest-"))
    config._zimi_basetemp = config.option.basetemp


# A module drives a real browser when it imports Playwright or asks the
# renderer / PDF engine whether a Chromium is there. Those are the slow tests
# (most of a full run's time): `pytest -m "not browser" -n auto` is the quick
# tier, `pytest -n auto` the full one. Marked here, from the module's source,
# so a new browser test is in the slow tier without anyone remembering to tag it.
_BROWSER_SOURCE = re.compile(
    r"sync_playwright|async_playwright|^\s*(?:from|import)\s+playwright"
    r"|importorskip\(\s*[\"']playwright|\.(?:chromium|webkit|firefox)\.launch"
    r"|browser_available\(|_needs_chromium|_need_browser|apdf\.available\(",
    re.M,
)
_browser_sources = {}


def _drives_a_browser(path):
    path = str(path)
    if os.path.basename(path) == "conftest.py":
        return False  # this file names the patterns it looks for
    if path not in _browser_sources:
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        _browser_sources[path] = bool(_BROWSER_SOURCE.search(text))
    return _browser_sources[path]


def _skips_without_a_browser(item):
    """A test that asks to be skipped when no Chromium is here (`needs_browser`, imported into a module that does not itself
    name the browser) is a browser test."""
    return any("hromium" in str(m.kwargs.get("reason", "")) for m in item.iter_markers("skipif"))


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    """A `satellites` test's pages get the local gate's drawn time of day near today (tests/browser_env.py). First,
    so a module fixture that opens the page during this setup already sees it."""
    import browser_env

    browser_env.near_clock = item.get_closest_marker("satellites") is not None


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config, items):
    """Mark a test `browser` when its module, or the module of any fixture it
    uses (a `browser` fixture imported from another test file counts), drives
    a browser."""
    for item in items:
        sources = [item.path]
        for defs in item._fixtureinfo.name2fixturedefs.values():
            for fixturedef in defs:
                try:
                    sources.append(inspect.getsourcefile(fixturedef.func))
                except (TypeError, OSError):
                    pass
        if any(src and _drives_a_browser(src) for src in sources) or _skips_without_a_browser(item):
            item.add_marker(pytest.mark.browser)
    _leave_out_skipped_groups(config, items)
    _group_for_xdist(items)


def _leave_out_skipped_groups(config, items):
    """ZIMI_SKIP_GROUPS="almanac games" (CI's scope job, scripts/ci_scope.py): a pull request whose diff reaches none of a
    group's paths leaves that group's test files out. Unset, as on main and locally, nothing is left out."""
    skip = set(os.environ.get("ZIMI_SKIP_GROUPS", "").split())
    if not skip:
        return
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import ci_scope

    keep = set(ci_scope.GROUPS) - skip
    kept, dropped = [], []
    for item in items:
        (dropped if ci_scope.skipped_test(item.path.name, keep) else kept).append(item)
    if dropped:
        config.hook.pytest_deselected(items=dropped)
        items[:] = kept


def _group_for_xdist(items):
    """`--dist loadgroup`: every module is one group, so a module's tests (and its module-scoped fixtures) stay on one worker,
    exactly as `--dist loadfile` places them. A module that says `XDIST_SPLIT = n` has parametrized cases that are independent
    of one another behind cheap fixtures (one recorded game per case): those cases are dealt into n groups, so one long module
    is not the last worker standing. Its other tests stay together, unless it also says `XDIST_SPLIT_ALL = True`: every test
    of the module is then dealt (a module of independent tests, each opening its own page, with only cheap module fixtures).
    A module's wall time is the floor of a whole run: one 14-minute module was a 14-minute run however many cores there were.
    Without xdist, or under `--dist loadfile`, nothing changes."""
    dealt = {}
    for item in items:
        if item.get_closest_marker("xdist_group"):
            continue
        name = item.path.name
        module = getattr(item, "module", None)
        n = getattr(module, "XDIST_SPLIT", 1)
        if n > 1 and (hasattr(item, "callspec") or getattr(module, "XDIST_SPLIT_ALL", False)):
            k = dealt[name] = dealt.get(name, -1) + 1
            name = "%s#%d" % (name, k % n)
        item.add_marker(pytest.mark.xdist_group(name))


def pytest_addoption(parser):
    parser.addoption(
        "--shard", metavar="I/N", default=None,
        help="run only shard I of N (1-based) of the selected tests: every test "
             "lands in exactly one shard, a module whole unless it outweighs a "
             "shard's share, balanced by measured time (CI splits the browser "
             "tests over parallel jobs with this)",
    )


def shard_of(modules, count):
    """module name -> shard number (1..count). Largest files first, each to the
    lightest shard so far: a stable split that every machine computes alike."""
    load = {n: 0 for n in range(1, count + 1)}
    out = {}
    for name, weight in sorted(modules.items(), key=lambda kv: (-kv[1], kv[0])):
        lightest = min(load, key=lambda n: (load[n], n))
        out[name] = lightest
        load[lightest] += weight
    return out


def split_parts(weights, counts, count):
    """{(module, part): weight}, the units the shards are dealt. A module heavier than one shard's fair share is cut
    into that many runs of its tests, in their order (its module fixtures then run once per part), each weighing its
    share; every other module is one part. So no single module fills a shard's hour (the drive tests alone would)."""
    share = sum(weights.values()) / count if count else 0
    out = {}
    for name, w in weights.items():
        n = max(1, min(counts.get(name, 1), math.ceil(w / share))) if share > 0 else 1
        for k in range(n):
            out[(name, k)] = w / n
    return out


#: module name -> seconds it took in a measured run (scripts/shard_weights.py writes it from CI's junit files).
SHARD_WEIGHTS = Path(__file__).with_name("shard_weights.json")


def weigh(sizes, measured):
    """Each module's weight for the split: its measured seconds, or, for a module nobody has timed yet, its size at
    the measured modules' median seconds per byte (a new module lands near where its size says until the
    next measurement). With nothing measured, size alone."""
    rates = sorted(measured[n] / sizes[n] for n in sizes if n in measured and sizes[n])
    rate = rates[len(rates) // 2] if rates else 1
    return {n: measured.get(n, sizes[n] * rate) for n in sizes}


class _Shard:
    """--shard I/N, applied after -m has chosen the tests. The split is balanced by measured duration."""

    def __init__(self, index, count):
        self.index, self.count = index, count

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, config, items):
        sizes = {item.path.name: item.path.stat().st_size for item in items}
        try:
            measured = json.loads(SHARD_WEIGHTS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            measured = {}
        counts = {}
        for item in items:
            counts[item.path.name] = counts.get(item.path.name, 0) + 1
        parts = split_parts(weigh(sizes, measured), counts, self.count)
        pieces = {}
        for name, _k in parts:
            pieces[name] = pieces.get(name, 0) + 1
        mine = {unit for unit, k in shard_of(parts, self.count).items() if k == self.index}
        kept, dropped, seen = [], [], {}
        for item in items:
            name = item.path.name
            at = seen[name] = seen.get(name, -1) + 1
            (kept if (name, at * pieces[name] // counts[name]) in mine else dropped).append(item)
        config.hook.pytest_deselected(items=dropped)
        items[:] = kept


def pytest_unconfigure(config):
    own = getattr(config, "_zimi_basetemp", None)
    if own is not None:
        shutil.rmtree(own, ignore_errors=True)


@pytest.fixture
def free_port():
    """A port the OS says is free (tests bind this, never a fixed number, so
    workers running in parallel cannot collide)."""
    from tests.ports import free_port as _free_port

    return _free_port


@pytest.fixture(autouse=True, scope="session")
def _kit_beside_the_games_source():
    """The Games' pages import the kit's stylesheets from beside games.css, where the ZIM's staging puts them
    (almanacstage.KIT). A test that serves the source folder as it stands finds them there too: copied in once per
    session (atomically, so a worker reading never sees half a file), untracked (.gitignore)."""
    try:
        from zimi import almanacstage
    except Exception:
        yield
        return
    for name in almanacstage.KIT:
        dest = os.path.join(almanacstage.GAMES, name)
        with open(os.path.join(almanacstage.STATIC, name), "rb") as f:
            want = f.read()
        try:
            with open(dest, "rb") as f:
                if f.read() == want:
                    continue  # another worker (or an earlier run) already put these bytes there
        except OSError:
            pass
        tmp = "%s.%d.tmp" % (dest, os.getpid())
        try:
            with open(tmp, "wb") as f:
                f.write(want)
            os.replace(tmp, dest)
        except OSError:
            # Another worker holds or has just replaced the file (Windows refuses a replace onto an open file).
            try:
                os.unlink(tmp)
            except OSError:
                pass
    yield


@pytest.fixture(autouse=True, scope="session")
def _cheap_password_hashing():
    """Every password set or checked costs 600,000 PBKDF2 rounds, a fraction
    of a second by design, and the access tests do it hundreds of times. In
    this process a hash is made and checked with the same count, so the
    tests lose nothing at 1,000. Servers a test starts as `zimi serve` keep
    the real count; none of them reads a password this process wrote."""
    try:
        from zimi import manage
    except Exception:
        yield
        return
    real = manage._PW_ITERATIONS
    manage._PW_ITERATIONS = 1_000
    yield
    manage._PW_ITERATIONS = real


@pytest.fixture(autouse=True)
def _fresh_archive_pools():
    try:
        from zimi import server as _srv
    except Exception:
        yield
        return
    for pool_name, lock_name, locks_name in (
        ("_archive_pool", "_archive_lock", None),
        ("_fts_pool", "_fts_pool_lock", "_fts_zim_locks"),
        ("_suggest_pool", "_suggest_pool_lock", "_suggest_zim_locks"),
    ):
        pool = getattr(_srv, pool_name, None)
        lock = getattr(_srv, lock_name, None)
        if pool is None or lock is None:
            continue
        with lock:
            pool.clear()
            if locks_name and getattr(_srv, locks_name, None) is not None:
                getattr(_srv, locks_name).clear()
    yield


@pytest.fixture(autouse=True)
def _fresh_rate_budget():
    try:
        from zimi import http as _http
    except Exception:
        yield
        return
    with _http._rate_lock:
        for buckets in (
            _http._rate_buckets,
            _http._rate_buckets_content,
            _http._rate_buckets_keep,
            _http._rate_buckets_login,
            _http._authed_cache,
        ):
            buckets.clear()
    yield


@pytest.fixture(autouse=True)
def _fresh_search_state():
    try:
        from zimi import search as _search
    except Exception:
        yield
        return
    with _search._search_cache_lock:
        _search._search_cache.clear()
    with _search._suggest_cache_lock:
        _search._suggest_cache.clear()
    for name in list(_search._title_db_pool):
        _search._close_title_db(name)
    yield


@pytest.fixture(autouse=True)
def _no_community_catalog(monkeypatch):
    """The community catalog (Kiwix's second OPDS feed) joins every /manage/catalog
    answer: no test reaches for it. tests/test_catalog_community.py supplies its own."""
    try:
        from zimi import library as _library
    except Exception:
        yield
        return
    monkeypatch.setattr(_library, "community_items", lambda query="", lang="": [])
    yield


@pytest.fixture(autouse=True)
def _fieldguide_switch(request, monkeypatch):
    """The Field Guide is off by default (ZIMI_FIELDGUIDE); a test whose
    premise is the guide opts in with @pytest.mark.fieldguide_on (or a
    module-level pytestmark). Every other test runs with it off."""
    if request.node.get_closest_marker("fieldguide_on"):
        monkeypatch.setenv("ZIMI_FIELDGUIDE", "1")
    else:
        monkeypatch.delenv("ZIMI_FIELDGUIDE", raising=False)
    yield


_NO_BROWSERS = os.path.join(os.path.abspath(os.sep), "zimi-tests-no-browsers-here")   # (Playwright's own variable; "0" would mean something)


@pytest.fixture(autouse=True)
def _quick_tier_sees_no_browser(request, monkeypatch):
    """A test that is not in the browser tier sees what CI's quick job sees: no browser. A page capture (`zimi create`) takes two
    pictures when a Chromium is installed, which is a Playwright start, a launch and a close per capture, about 8 seconds each
    and a minute under load: the capture tests that are not about pictures spent most of their time there, on machines that
    have a browser, while CI's quick job (none installed) never paid it. A module that asks whether a browser is here
    (`browser_available(`, `_needs_chromium`, ...) is a `browser` test and gets the real answer. In this process the answer is
    patched (it is cached, and a browser test may have filled it); a child process (`zimi create ...`) is pointed at a folder
    with no browsers in it."""
    if request.node.get_closest_marker("browser"):
        yield
        return
    try:
        from zimi import renderer
    except Exception:
        yield
        return
    monkeypatch.setattr(renderer, "browser_status", lambda refresh=False: (False, "no-chromium"))
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", _NO_BROWSERS)
    yield


_UPNP_TEST_MODULES = ("test_p2p_nat", "test_offline_switch")


@pytest.fixture(autouse=True)
def _no_router_changes(request, monkeypatch):
    if request.module.__name__.rsplit(".", 1)[-1] in _UPNP_TEST_MODULES:
        yield
        return
    try:
        from zimi import p2p, p2p_nat
    except Exception:
        yield
        return
    monkeypatch.setattr(p2p, "is_upnp_enabled", lambda: False)
    monkeypatch.setattr(p2p_nat, "add_port_mapping", lambda port: False)
    yield


@pytest.fixture(autouse=True)
def _p2p_prefs_path_is_put_back(monkeypatch):
    """A test that points the BT prefs at its own temp file (p2p.set_prefs_path) leaves them there for the next test of the
    worker, whose "seeding is on by default" then reads a stranger's file."""
    try:
        from zimi import p2p
    except Exception:
        yield
        return
    monkeypatch.setattr(p2p, "_prefs_path", p2p._prefs_path)
    yield
