#!/usr/bin/env python3
"""The local gate: the tests CI leaves to a machine with a GPU, run against HEAD, and the line that attests them.

    python3 scripts/local_gate.py                   # the release gate on a clean HEAD: the default environment, then the pin
    python3 scripts/local_gate.py --explore         # a freshly drawn environment; a failure becomes the pin
    python3 scripts/local_gate.py --seed 812345     # the full selection in the environment that seed draws (attests nothing)
    python3 scripts/local_gate.py --seed N --test tests/x.py::test_y   # one test at a seed (a replay; N may be "default")
    python3 scripts/local_gate.py --verify .local-gate/failures/<test>.json   # fixed: red at its commit, green at HEAD
    python3 scripts/local_gate.py --forget .local-gate/failures/<test>.json --reason "the test's own wait was wrong"
    python3 scripts/local_gate.py --attest-to <sha> [<sha>...] [--from <sha>]  # a pass stretched to earlier commits
    python3 scripts/local_gate.py --quick           # CI's quick tier exactly as ci.yml runs it, plus the node tests
    python3 scripts/local_gate.py -- -k drive       # extra pytest arguments: a partial run (default environment
                                                    # unless --seed), which attests nothing

CI's browser shards leave out the tests that move the 3D view (`local_gate`, `screen_walk`): software GL on a shared
runner can't draw their frames in time. They run here instead.

The release gate runs the whole selection twice on HEAD: first in the default environment (nothing drawn), then in
the pinned one (the seed in .local-gate/pin.json, drawn and written there when there is none). It stops at the first
environment that fails. Only when both pass does it record the pass and print one line and the `gh api` command that
attaches it to the commit as a `local-gate` status ("default + seed N: ..."); CI's local-gate job fails a pull
request whose head commit has none. The pin stays until --explore finds a seed that fails, so the gate keeps asking
the same question until it is answered: fix, rerun the same, then explore again.

A full pass means every collected test passed, or skipped for a reason that starts with one of ALLOWED_SKIPS. A run
where Chromium did not start, or any other test skipped, attests nothing, and so does a run while a failure record
from this commit or an earlier one is open: a failure is fixed (--verify says FIXED) or judged the harness's
(--forget, with a reason, logged), never outrun with a new seed. --attest-to stretches HEAD's recorded pass to its
ancestors only (the lower parts of a stack); the status says which commit ran.

A seed draws an environment, so explored seeds walk the edges where users are: the clock (any time of day, a year
either way), the CPU (1x, 2x or 4x slower: 4x is Lighthouse's mobile), the frame pacing (normal, 30 or 15 fps), and
the device of a test that does not choose its screen (common phones, a landscape phone, a tablet, a laptop, a
desktop, each at its own pixel ratio). tests/browser_env.py applies them. A failed test is run once more, alone, in
the same environment: green then is a flake, logged in .local-gate/flakes.log and not counted; red again is a
failure, written to .local-gate/failures/ with its seed ("default" for the default environment), commit and
environment, and the command that replays it.

--quick runs the selection CI's test-quick job runs, read from .github/workflows/ci.yml (not copied), so a test whose
checked behaviour changed fails here before a push, not 15 minutes into CI.
"""

import datetime
import json
import os
import random
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CI_YML = os.path.join(ROOT, ".github", "workflows", "ci.yml")
LOCAL = os.path.join(ROOT, ".local-gate")
FAILURES = os.path.join(LOCAL, "failures")
FIXED = os.path.join(LOCAL, "fixed")
PASSES = os.path.join(LOCAL, "passes")
FORGOTTEN_LOG = os.path.join(LOCAL, "forgotten.log")
sys.path.insert(0, os.path.join(ROOT, "tests"))
import browser_env  # noqa: E402

#: The tests CI does not run. tests/test_ci_contract.py checks that this and ci.yml's two selections cover every test.
LOCAL_GATE = "local_gate or screen_walk"
#: The commit status CI's local-gate job reads back.
CONTEXT = "local-gate"
#: ci.yml's steps that select the quick tier and the browser shards.
QUICK_STEP = "Run the tests that need no browser"
SHARD_STEP = "Run the browser tests"
DEFAULT_REPO = "epheterson/zimi"
#: The whole local gate, as pytest selects it.
FULL = ["tests/", "-m", LOCAL_GATE]
#: Skip reasons a full pass accepts: the test does not belong on this machine, or runs only when asked for.
ALLOWED_SKIPS = ("platform: ", "opt-in: ")
#: The skip a module gives when Playwright's Chromium won't start: the run drew nothing.
NO_BROWSER = "chromium are not usable"
#: Variables that narrow or reshape what pytest runs; the gate runs without them.
DROPPED_VARS = ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "ZIMI_HUD_SCREENS")

PIN = os.path.join(LOCAL, "pin.json")
FLAKES_LOG = os.path.join(LOCAL, "flakes.log")

#: The ranges a seed draws from: where users are, not the far edges.
CLOCK_DAYS = 365
CPU_RATES = (1, 2, 4)  # 4x is Lighthouse's mobile throttle; beyond it the slow device is its own work, not this gate's
SPARSE_RAF_MS = (0, 0, 33, 66)  # normal frames as often as sparse ones, and sparse means 30 or 15 fps: a busy phone,
# not a stalled one (below 10 fps the app clamps a frame's step, so slower frames would test the clamp, not the test)
#: Devices as (viewport, pixel ratio), drawn together: StatCounter's most common phones, a landscape phone, an iPad,
#: a laptop and a desktop, each at its own class's ratio.
DEVICES = (
    ("390x844", 3), ("393x852", 3), ("360x800", 3), ("414x896", 3), ("375x812", 3), ("375x667", 2),
    ("844x390", 3),
    ("820x1180", 2),
    ("1440x900", 2), ("1920x1080", 1),
)
SEED_DIGITS = 10 ** 6
#: The seed of the default environment: nothing drawn, every variable left unset.
DEFAULT = "default"
#: pytest workers: software GL draws on the CPU, under a CPU throttle, so one worker per core starves every page.
WORKERS = max(2, (os.cpu_count() or 2) // 3)
#: More failures than this in one run is something systemic (a server down, a broken build): no retries then.
MAX_RETRIES = 20


def new_seed():
    """The day it was drawn (YYYYMMDD) and six random digits: the clock is drawn round that day, so a seed replays
    the same instant on any later day."""
    return int(time.strftime("%Y%m%d", time.gmtime())) * SEED_DIGITS + random.SystemRandom().randrange(SEED_DIGITS)


def parse_seed(text):
    """A seed as given on the command line: a number, or "default"."""
    return DEFAULT if str(text) == DEFAULT else int(text)


def env_of(seed):
    """The variables a seed sets: none for the default environment."""
    return {} if seed == DEFAULT else draw(seed)


def draw(seed):
    """The environment a seed stands for: {variable: value}, every variable tests/browser_env.py reads."""
    rng = random.Random(seed)
    try:
        day = datetime.datetime.strptime(str(seed // SEED_DIGITS), "%Y%m%d").replace(tzinfo=datetime.timezone.utc)
    except ValueError:  # a short seed carries no day: the 1st of January 2027
        day = datetime.datetime(2027, 1, 1, tzinfo=datetime.timezone.utc)
    at = day + datetime.timedelta(days=rng.randint(-CLOCK_DAYS, CLOCK_DAYS), seconds=rng.randrange(86400))
    viewport, dpr = rng.choice(DEVICES)
    return {
        "ZIMI_AT_ISO": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ZIMI_CPU_THROTTLE": str(rng.choice(CPU_RATES)),
        "ZIMI_SPARSE_RAF_MS": str(rng.choice(SPARSE_RAF_MS)),
        "ZIMI_VIEWPORT": viewport,
        "ZIMI_DPR": str(dpr),
    }


def describe(env):
    return " ".join(f"{k}={env[k]}" for k in browser_env.VARS if k in env) or "nothing drawn"


def _label(seed):
    return DEFAULT if seed == DEFAULT else f"seed {seed}"


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def pinned():
    """The release gate's second environment: the seed in .local-gate/pin.json, drawn and written there if absent."""
    try:
        return int(json.load(open(PIN, encoding="utf-8"))["seed"])
    except (OSError, ValueError, KeyError, TypeError):
        seed = new_seed()
        pin(seed, "drawn for the release gate")
        return seed


def pin(seed, why):
    os.makedirs(LOCAL, exist_ok=True)
    with open(PIN, "w", encoding="utf-8") as f:
        json.dump({"seed": seed, "at": _now(), "why": why}, f, indent=2)


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def _rel(path):
    """`path` as shown to the user: relative to the repo, or as it is when it sits on another drive."""
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return path


def ci_pytest_args(step):
    """The arguments ci.yml passes to `python -m pytest` in the step whose name starts with `step`."""
    lines = open(CI_YML, encoding="utf-8").read().splitlines()
    for i, line in enumerate(lines):
        if re.match(r"\s*- name: " + re.escape(step), line):
            for run in lines[i + 1:]:
                if re.match(r"\s*- name: ", run):
                    break
                found = re.search(r"python -m pytest (.*)$", run)
                if found:
                    return shlex.split(found.group(1))
    raise SystemExit(f"ci.yml has no step '{step}' that runs pytest")


def ci_marker(step):
    """The -m expression of that step."""
    args = ci_pytest_args(step)
    return args[args.index("-m") + 1]


def _repo():
    try:
        url = _git("remote", "get-url", "origin")
    except subprocess.CalledProcessError:
        url = ""
    found = re.search(r"github\.com[:/]([^/]+/[^/.]+?)(?:\.git)?$", url)
    return found.group(1) if found else DEFAULT_REPO


def _skip_reason(skip):
    """A skip's reason. A module skipped as it is collected says only "collection skipped" in the message; its
    reason sits in the text, as ('path', line, 'Skipped: <reason>')."""
    message = (skip.get("message") or "").strip()
    if message == "collection skipped":
        found = re.search(r"Skipped: (.*?)['\"]\)\s*$", skip.text or "", re.S)
        if found:
            return found.group(1).strip()
    return message


def _results(junit):
    """(passed, [(test id, skip reason)], [(test id, first error line)]) from pytest's junit file."""
    if not os.path.exists(junit):
        return 0, [], []
    passed = 0
    skipped, failed = [], []
    for case in ET.parse(junit).getroot().iter("testcase"):
        bad = case.find("failure") if case.find("failure") is not None else case.find("error")
        skip = case.find("skipped")
        if bad is not None:
            message = (bad.get("message") or bad.text or "").strip().splitlines()
            failed.append((_test_id(case), message[0][:300] if message else ""))
        elif skip is not None:
            skipped.append((_test_id(case), _skip_reason(skip)))
        else:
            passed += 1
    return passed, skipped, failed


def hollow(collected, passed, skipped):
    """Why a run with no failure still attests nothing; empty when every collected test passed or skipped for an
    allowed reason."""
    no_browser = [t for t, why in skipped if NO_BROWSER in why]
    other = [(t, why) for t, why in skipped if NO_BROWSER not in why and not why.startswith(ALLOWED_SKIPS)]
    # A module skipped as it is collected is no collected test: it counts toward nothing below.
    modules = [t for t, why in skipped if t.startswith("::") and (t, why) not in other and NO_BROWSER not in why]
    allowed = len(skipped) - len(no_browser) - len(other) - len(modules)
    reasons = []
    if no_browser:
        reasons.append(f"{len(no_browser)} tests skipped because Chromium would not start: nothing was drawn")
    reasons += [f"skipped, and not for a reason in ALLOWED_SKIPS: {t} ({why})" for t, why in other]
    if collected != passed + allowed:
        reasons.append(f"{collected} collected, {passed} passed and {allowed} skipped as allowed")
    return reasons


def _test_id(case):
    """pytest's node id from a junit testcase (classname tests.test_x[.TestClass], name test_y[param])."""
    parts = case.get("classname", "").split(".")
    for cut in range(len(parts), 0, -1):
        path = "/".join(parts[:cut]) + ".py"
        if os.path.exists(os.path.join(ROOT, path)):
            return "::".join([path, *parts[cut:], case.get("name", "")])
    return case.get("classname", "") + "::" + case.get("name", "")


def _dirty():
    return _git("status", "--porcelain")


def _pytest(where, env, selection, junit, extra=()):
    cmd = [sys.executable, "-m", "pytest", *selection, "-q", f"--junitxml={junit}", *extra]
    return subprocess.call(cmd, cwd=where, env=env)


def _env(drawn):
    """The environment pytest runs in: the drawn variables, offline, and nothing that narrows the selection
    (PYTEST_ADDOPTS="-k x" would make a slice look whole; ZIMI_HUD_SCREENS unset walks every screen)."""
    env = dict(os.environ, ZIMI_TORRENT="0", ZIMI_OFFLINE="1", **drawn)
    for name in DROPPED_VARS:
        env.pop(name, None)
    return env


def _collected(env):
    """How many tests the full local gate selects, or None when collection fails."""
    done = subprocess.run([sys.executable, "-m", "pytest", *FULL, "--collect-only", "-q"], cwd=ROOT, env=env,
                          capture_output=True, text=True)
    found = re.search(r"(\d+)(?:/\d+)? tests? collected", done.stdout)
    return int(found.group(1)) if done.returncode == 0 and found else None


def quick():
    started = time.monotonic()
    args = ci_pytest_args(QUICK_STEP)
    print("quick tier, as ci.yml runs it: pytest " + " ".join(shlex.quote(a) for a in args), flush=True)
    code = subprocess.call([sys.executable, "-m", "pytest", *args], cwd=ROOT)
    if code == 0:
        code = subprocess.call([sys.executable, os.path.join(ROOT, "scripts", "run_node_tests.py")], cwd=ROOT)
    print(f"quick tier {'passed' if code == 0 else 'FAILED'} in {time.monotonic() - started:.0f} s")
    return code


def _record(seed, sha, drawn, test, error, dirty=False):
    """A failure, written so it replays. `dirty`: the run had changes on disk, so the failure is not HEAD's and
    does not hold up the gate."""
    os.makedirs(FAILURES, exist_ok=True)
    path = os.path.join(FAILURES, re.sub(r"[^\w.-]+", "_", test)[:180] + ".json")
    record = {"seed": seed, "commit": sha, "env": drawn, "test": test, "error": error}
    if dirty:
        record["dirty"] = True
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)
    return path


def _is_ancestor(old, new):
    """True when `old` is `new` or one of its ancestors (False for a commit this repo does not have)."""
    return subprocess.run(["git", "merge-base", "--is-ancestor", old, new], cwd=ROOT, capture_output=True).returncode == 0


def open_failures(head):
    """The failure records from `head` or an earlier commit that no --verify has shown fixed and no --forget has
    set aside. Each holds up the gate: a new seed that happens to pass does not make the old failure go away."""
    if not os.path.isdir(FAILURES):
        return []
    found = []
    for name in sorted(os.listdir(FAILURES)):
        path = os.path.join(FAILURES, name)
        try:
            record = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            found.append(path)  # unreadable: nobody can say it is not this commit's
            continue
        if not record.get("dirty") and _is_ancestor(record.get("commit", ""), head):
            found.append(path)
    return found


def _print_open(paths):
    print(f"{len(paths)} failure records from this commit or an earlier one are open; nothing attests until each is "
          "fixed or set aside:")
    for path in paths:
        rel = shlex.quote(_rel(path))
        print(f"  {rel}\n    python3 scripts/local_gate.py --verify {rel}\n"
              f"    python3 scripts/local_gate.py --forget {rel} --reason '<why it is the harness or the test>'")


def _counts(passed, skipped, minutes):
    return f"{passed} passed, {skipped} skipped in {minutes} min"


def _status_command(sha, description):
    return (f"gh api repos/{_repo()}/statuses/{sha} -f state=success -f context={CONTEXT} "
            f"-f description={shlex.quote(description)}")


def pass_words(record):
    """What a recorded pass says in its status: "default + seed N: X passed, Y skipped in Z min"."""
    if "runs" not in record:  # a pass recorded when the gate ran one environment
        return f"seed {record['seed']}: " + _counts(record["passed"], record["skipped"], record["minutes"])
    runs = record["runs"]
    return (" + ".join(_label(r["seed"]) for r in runs) + ": "
            + _counts(runs[-1]["passed"], runs[-1]["skipped"], sum(r["minutes"] for r in runs)))


def _selection(test=None):
    return [test] if test else [*FULL, "-n", str(WORKERS), "--dist", "loadgroup"]


def _log_flake(seed, sha, test, error):
    os.makedirs(LOCAL, exist_ok=True)
    with open(FLAKES_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": _now(), "commit": sha, "seed": seed, "test": test, "error": error}) + "\n")


def _green_alone(env, test, junit):
    """True when `test`, run again by itself (no workers) in the same environment, passes."""
    _pytest(ROOT, env, [test], junit, ["-n", "0"])
    passed, _skipped, failed = _results(junit)
    return bool(passed) and not failed


def _run(seed, sha, selection, extra=(), retry=True, on_disk=False):
    """One environment on the tree as it is: pytest, then (with `retry`) each failed test once more, alone. A test
    green the second time is a flake, logged and not counted; one red twice is written as a failure record.
    `on_disk`: the run started with changes on disk, so its failures are not HEAD's."""
    drawn = env_of(seed)
    env = _env(drawn)
    print(f"local-gate {_label(seed)}: {describe(drawn)}", flush=True)
    flakes = []
    with tempfile.TemporaryDirectory(prefix="zimi-local-gate-") as tmp:
        junit = os.path.join(tmp, "junit.xml")
        print("on " + sha[:12] + ": pytest " + " ".join(shlex.quote(c) for c in [*selection, *extra]), flush=True)
        started = time.monotonic()
        code = _pytest(ROOT, env, selection, junit, extra)
        passed, skipped, failed = _results(junit)
        if retry and len(failed) > MAX_RETRIES:
            print(f"{len(failed)} failures, more than {MAX_RETRIES}: something systemic, so none is retried")
        elif retry and failed:
            print(f"retrying {len(failed)} failed tests, each alone", flush=True)
            still = []
            for i, (name, error) in enumerate(failed):
                again = _green_alone(env, name, os.path.join(tmp, f"retry-{i}.xml"))
                (flakes if again else still).append((name, error))
            failed, passed = still, passed + len(flakes)
            if flakes and not failed and code == 1:  # 1 is pytest's "tests failed"; anything else still stands
                code = 0
        minutes = round((time.monotonic() - started) / 60)
    moved = _git("rev-parse", "HEAD") != sha or (not on_disk and bool(_dirty()))
    for name, error in flakes:
        _log_flake(seed, sha, name, error)
        print(f"FLAKY {name}: red in the run, green alone; logged in {_rel(FLAKES_LOG)}")
    # A failure is kept even when the tree moved under the run: it is a finding, marked as seen on a changed tree.
    for name, error in failed:
        path = _record(seed, sha, drawn, name, error, on_disk or moved)
        print(f"FAILED {name}\n  {error}\n  record: {_rel(path)}\n"
              f"  replay: python3 scripts/local_gate.py --seed {seed} --test {shlex.quote(name)}")
    return {"code": code, "passed": passed, "skipped": skipped, "failed": failed, "flakes": flakes,
            "minutes": minutes, "moved": moved}


def _done(sha, seed, run):
    """Print the run's line; its exit code, 0 for a pass."""
    flaky = f", {len(run['flakes'])} flaky" if run["flakes"] else ""
    summary = (f"{_label(seed)}: {run['passed']} passed, {len(run['failed'])} failed, {len(run['skipped'])} skipped"
               f"{flaky} in {run['minutes']} min")
    if run["moved"]:
        print(f"local-gate {sha} {summary}: HEAD or the tree changed during the run, nothing to attest")
        return 2
    if run["code"] != 0 or run["failed"] or not run["passed"]:
        print(f"local-gate {sha} FAILED {summary}")
        return run["code"] or 1
    print(f"local-gate {sha} {summary}")
    return 0


def gate(seed, test, extra):
    """One environment on whatever is on disk: a replay (--test), a slice (extra arguments) or a whole seed. It
    attests nothing; a replay or a slice is not retried."""
    sha = _git("rev-parse", "HEAD")
    run = _run(seed, sha, _selection(test), extra, retry=not (test or extra), on_disk=bool(_dirty()))
    code = _done(sha, seed, run)
    print("One environment attests nothing: the release gate is `python3 scripts/local_gate.py`.")
    return code


def explore():
    """A freshly drawn seed, once. A failure makes it the pin, so the release gate runs it until it passes; a pass
    leaves the pin as it was. Attests nothing."""
    seed, sha = new_seed(), _git("rev-parse", "HEAD")
    run = _run(seed, sha, _selection(), on_disk=bool(_dirty()))
    code = _done(sha, seed, run)
    if run["failed"]:
        pin(seed, f"explore: {len(run['failed'])} failed on {sha[:12]}")
        print(f"pinned {_label(seed)} in {_rel(PIN)}: the release gate runs it until it passes")
    print("Explore attests nothing.")
    return code


def release():
    """The release gate: the default environment, then the pinned seed, on a clean HEAD. Stops at the first that
    fails; both passing records the pass and prints the one status command."""
    if _dirty():
        print("The tree is not clean: commit first. The local gate attests a commit, and changes on disk are not one.")
        print(_dirty())
        return 2
    sha = _git("rev-parse", "HEAD")
    held = open_failures(sha)
    if held:
        _print_open(held)
        return 2
    collected = _collected(_env({}))
    if not collected:
        print("pytest could not collect the local gate; nothing to run")
        return 2
    runs = []
    for seed in (DEFAULT, pinned()):
        run = _run(seed, sha, _selection())
        code = _done(sha, seed, run)
        if code:
            return code
        reasons = hollow(collected, run["passed"], run["skipped"])
        if reasons:
            print("Nothing to attest: not every test ran.")
            for reason in reasons:
                print("  " + reason)
            return 1
        runs.append({"seed": seed, "env": env_of(seed), "passed": run["passed"], "skipped": len(run["skipped"]),
                     "flaky": [name for name, _error in run["flakes"]], "minutes": run["minutes"]})
    record = {"commit": sha, "collected": collected, "runs": runs}
    os.makedirs(PASSES, exist_ok=True)
    with open(os.path.join(PASSES, sha + ".json"), "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)
    print(f"local-gate {sha} passed {pass_words(record)}")
    print("Attach it to the commit:")
    print(_status_command(sha, pass_words(record)))
    return 0


def attest_to(targets, source="HEAD"):
    """The status commands that stretch `source`'s recorded full pass to `targets`, each of which must be `source`
    or an ancestor of it (the lower parts of a stack that `source` sits on). All or nothing."""
    try:
        head = _git("rev-parse", "--verify", source + "^{commit}")
    except subprocess.CalledProcessError:
        print(f"{source} is not a commit here")
        return 2
    path = os.path.join(PASSES, head + ".json")
    if not os.path.exists(path):
        print(f"No full pass is recorded for {head[:12]}: run the local gate on it first.")
        return 2
    record = json.load(open(path, encoding="utf-8"))
    held = open_failures(head)
    if held:
        _print_open(held)
        return 2
    shas = []
    for target in targets:
        try:
            sha = _git("rev-parse", "--verify", target + "^{commit}")
        except subprocess.CalledProcessError:
            print(f"{target} is not a commit here; nothing attested")
            return 2
        if not _is_ancestor(sha, head):
            print(f"{target} is not an ancestor of {head[:12]}: its pass says nothing about it; nothing attested")
            return 2
        shas.append(sha)
    description = f"via {head[:12]}: " + pass_words(record)
    print(f"Attach {head[:12]}'s pass to {len(shas)} earlier commits:")
    for sha in shas:
        print(_status_command(sha, description))
    return 0


def _replay(where, record):
    with tempfile.TemporaryDirectory(prefix="zimi-verify-") as tmp:
        junit = os.path.join(tmp, "junit.xml")
        _pytest(where, _env(record["env"]), [record["test"]], junit)
        passed, _skipped, failed = _results(junit)
    return "red" if failed else "green" if passed else "nothing ran"


def _checkout(commit, dest):
    """The tree of `commit`, written into `dest` (git archive: no worktree, nothing in .git changes)."""
    archive = os.path.join(dest, "tree.tar")
    subprocess.run(["git", "archive", "-o", archive, commit], cwd=ROOT, check=True)
    with tarfile.open(archive) as tar:
        tar.extractall(dest, filter="data")


def verdict(old, new):
    """(exit code, words) for a replay that was `old` at the record's commit and `new` at HEAD."""
    if old != "red":
        return 1, f"did not reproduce ({old}): not verified"
    if new == "green":
        return 0, "FIXED: red at its commit, green at HEAD"
    return 1, f"not fixed ({new})"


def verify(path):
    """Fixed means: the recorded test fails at its commit and passes at HEAD, in the recorded environment. A FIXED
    record on a clean tree moves to .local-gate/fixed/, and no longer holds up the gate."""
    record = json.load(open(path, encoding="utf-8"))
    print(f"verify {record['test']} at {_label(record['seed'])}: {describe(record['env'])}", flush=True)
    with tempfile.TemporaryDirectory(prefix="zimi-verify-old-") as tree:
        _checkout(record["commit"], tree)
        old = _replay(tree, record)
    new = _replay(ROOT, record) if old == "red" else "not run"
    code, words = verdict(old, new)
    head, dirty = _git("rev-parse", "HEAD"), bool(_dirty())
    print(f"{words} (record {record['commit'][:12]}, HEAD {head[:12]}{' with uncommitted changes' if dirty else ''})")
    if code == 0 and dirty:
        print("The fix is not committed: commit it and verify again to close the record.")
    elif code == 0:
        os.makedirs(FIXED, exist_ok=True)
        with open(os.path.join(FIXED, os.path.basename(path)), "w", encoding="utf-8") as f:
            json.dump(dict(record, fixed_at=head), f, indent=2)
        os.remove(path)
        print(f"closed: {_rel(os.path.join(FIXED, os.path.basename(path)))}")
    return code


def forget(path, reason):
    """Set a record aside as the harness's or the test's own fault, not the code's: logged with the reason, then
    removed, so it no longer holds up the gate."""
    if not reason.strip():
        print("--forget needs --reason: why the failure is the harness or the test, not the code")
        return 2
    record = json.load(open(path, encoding="utf-8"))
    os.makedirs(LOCAL, exist_ok=True)
    with open(FORGOTTEN_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": _now(), "file": os.path.basename(path), "reason": reason.strip(), "record": record}) + "\n")
    os.remove(path)
    print(f"forgotten: {_rel(path)} ({reason.strip()}); logged in .local-gate/forgotten.log")
    return 0


#: Flags that take one value.
_VALUED = ("--seed", "--test", "--verify", "--forget", "--reason", "--from")


def main(argv):
    split = argv.index("--") if "--" in argv else len(argv)
    extra, ours = argv[split + 1:], argv[:split]
    opts, targets = {}, []
    while ours:
        flag = ours.pop(0)
        if flag == "--quick":
            return quick()
        if flag == "--explore":
            opts[flag] = True
            continue
        if flag == "--attest-to":
            while ours and not ours[0].startswith("--"):
                targets.append(ours.pop(0))
            opts[flag] = True
        elif flag in _VALUED and ours:
            opts[flag] = ours.pop(0)
        else:
            print(__doc__)
            return 2
    if "--attest-to" in opts:
        if not targets:
            print(__doc__)
            return 2
        return attest_to(targets, opts.get("--from", "HEAD"))
    if "--forget" in opts:
        return forget(opts["--forget"], opts.get("--reason", ""))
    if "--verify" in opts:
        return verify(opts["--verify"])
    if "--explore" in opts:
        if "--seed" in opts or "--test" in opts or extra:
            print("--explore draws its own seed and runs the whole selection: it takes no --seed, --test or slice")
            return 2
        return explore()
    if "--seed" in opts or "--test" in opts or extra:
        try:
            seed = parse_seed(opts.get("--seed", DEFAULT))
        except ValueError:
            print(f"--seed takes a number or {DEFAULT!r}")
            return 2
        return gate(seed, opts.get("--test"), extra)
    return release()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
