#!/usr/bin/env python3
"""The local gate: the tests CI leaves to a machine with a GPU, run against HEAD, and the line that attests them.

    python3 scripts/local_gate.py                   # the local gate on a clean HEAD, in a freshly drawn environment
    python3 scripts/local_gate.py --seed 812345     # the same, in the environment that seed draws
    python3 scripts/local_gate.py --seed N --test tests/x.py::test_y   # one test at a seed (a replay)
    python3 scripts/local_gate.py --verify .local-gate/failures/<test>.json   # fixed: red at its commit, green at HEAD
    python3 scripts/local_gate.py --forget .local-gate/failures/<test>.json --reason "the test's own wait was wrong"
    python3 scripts/local_gate.py --attest-to <sha> [<sha>...] [--from <sha>]  # a pass stretched to earlier commits
    python3 scripts/local_gate.py --quick           # CI's quick tier exactly as ci.yml runs it, plus the node tests
    python3 scripts/local_gate.py -- -k drive       # extra pytest arguments: a partial run, which attests nothing

CI's browser shards leave out the tests that move the 3D view (`local_gate`, `screen_walk`): software GL on a shared
runner can't draw their frames in time. They run here instead. A full pass prints one line (seed, commit, counts,
time) and the `gh api` command that attaches it to the commit as a `local-gate` status; CI's local-gate job fails a
pull request whose head commit has none.

A full pass means every collected test passed, or skipped for a reason that starts with one of ALLOWED_SKIPS. A run
where Chromium did not start, or any other test skipped, attests nothing, and so does a run while a failure record
from this commit or an earlier one is open: a failure is fixed (--verify says FIXED) or judged the harness's
(--forget, with a reason, logged), never outrun with a new seed. --attest-to stretches HEAD's recorded pass to its
ancestors only (the lower parts of a stack); the status says which commit ran.

Each run draws its environment from a seed, so repeated runs walk the edges: the clock (any time of day, a year
either way), the CPU (1x to 6x slower), the frame pacing (normal or sparse), and the screen of a test that does not
choose one (a small phone to a 1920 desktop, pixel ratio 1 to 3). tests/browser_env.py applies them. A failure is
written to .local-gate/failures/ with its seed, commit and environment, and the command that replays it.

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

#: The ranges a run draws from.
CLOCK_DAYS = 365
CPU_RATES = (1, 2, 3, 4, 5, 6)
SPARSE_RAF_MS = (0, 0, 125, 250)  # normal frames as often as sparse ones; never under 4 fps: below 10 fps the app
# clamps a frame's step (100 ms input clamp, 70 ms stall guard), so slower frames test the floor, not the test
SCREENS = ("320x568", "375x667", "390x844", "430x932", "844x390", "820x1180", "1366x768", "1920x1080")
DPRS = (1, 2, 3)
SEED_DIGITS = 10 ** 6


def new_seed():
    """The day it was drawn (YYYYMMDD) and six random digits: the clock is drawn round that day, so a seed replays
    the same instant on any later day."""
    return int(time.strftime("%Y%m%d", time.gmtime())) * SEED_DIGITS + random.SystemRandom().randrange(SEED_DIGITS)


def draw(seed):
    """The environment a seed stands for: {variable: value}, every variable tests/browser_env.py reads."""
    rng = random.Random(seed)
    try:
        day = datetime.datetime.strptime(str(seed // SEED_DIGITS), "%Y%m%d").replace(tzinfo=datetime.timezone.utc)
    except ValueError:  # a short seed carries no day: the 1st of January 2027
        day = datetime.datetime(2027, 1, 1, tzinfo=datetime.timezone.utc)
    at = day + datetime.timedelta(days=rng.randint(-CLOCK_DAYS, CLOCK_DAYS), seconds=rng.randrange(86400))
    return {
        "ZIMI_AT_ISO": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ZIMI_CPU_THROTTLE": str(rng.choice(CPU_RATES)),
        "ZIMI_SPARSE_RAF_MS": str(rng.choice(SPARSE_RAF_MS)),
        "ZIMI_VIEWPORT": rng.choice(SCREENS),
        "ZIMI_DPR": str(rng.choice(DPRS)),
    }


def describe(env):
    return " ".join(f"{k}={env[k]}" for k in browser_env.VARS if k in env)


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
            skipped.append((_test_id(case), (skip.get("message") or "").strip()))
        else:
            passed += 1
    return passed, skipped, failed


def hollow(collected, passed, skipped):
    """Why a run with no failure still attests nothing; empty when every collected test passed or skipped for an
    allowed reason."""
    no_browser = [t for t, why in skipped if NO_BROWSER in why]
    other = [(t, why) for t, why in skipped if NO_BROWSER not in why and not why.startswith(ALLOWED_SKIPS)]
    allowed = len(skipped) - len(no_browser) - len(other)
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


def gate(seed, test, extra):
    partial = bool(test or extra)  # a replay or a slice, run on whatever is on disk; it attests nothing
    if not partial and _dirty():
        print("The tree is not clean: commit first. The local gate attests a commit, and changes on disk are not one.")
        print(_dirty())
        return 2
    sha, drawn = _git("rev-parse", "HEAD"), draw(seed)
    held = [] if partial else open_failures(sha)
    if held:
        _print_open(held)
        return 2
    env = _env(drawn)
    collected = None if partial else _collected(env)
    if not partial and not collected:
        print("pytest could not collect the local gate; nothing to run")
        return 2
    print(f"local-gate seed {seed}: {describe(drawn)}", flush=True)
    selection = [test] if test else [*FULL, "-n", "auto", "--dist", "loadgroup"]
    with tempfile.TemporaryDirectory(prefix="zimi-local-gate-") as tmp:
        junit = os.path.join(tmp, "junit.xml")
        print("on " + sha[:12] + ": pytest " + " ".join(shlex.quote(c) for c in [*selection, *extra]), flush=True)
        started = time.monotonic()
        code = _pytest(ROOT, env, selection, junit, extra)
        minutes = round((time.monotonic() - started) / 60)
        passed, skipped, failed = _results(junit)
    summary = f"seed {seed}: {passed} passed, {len(failed)} failed, {len(skipped)} skipped in {minutes} min"
    moved = not partial and (_git("rev-parse", "HEAD") != sha or bool(_dirty()))
    # A failure is kept even when the tree moved under the run: it is a finding, marked as seen on a changed tree.
    dirty = (partial and bool(_dirty())) or moved
    for name, error in failed:
        path = _record(seed, sha, drawn, name, error, dirty)
        print(f"FAILED {name}\n  {error}\n  record: {_rel(path)}\n"
              f"  replay: python3 scripts/local_gate.py --seed {seed} --test {shlex.quote(name)}")
    if moved:
        print(f"local-gate {sha} {summary}: HEAD or the tree changed during the run, nothing to attest")
        return 2
    if code != 0 or failed or not passed:
        print(f"local-gate {sha} FAILED {summary}")
        return code or 1
    print(f"local-gate {sha} {summary}")
    if partial:
        print("A partial run attests nothing.")
        return 0
    reasons = hollow(collected, passed, skipped)
    if reasons:
        print("Nothing to attest: not every test ran.")
        for reason in reasons:
            print("  " + reason)
        return 1
    os.makedirs(PASSES, exist_ok=True)
    with open(os.path.join(PASSES, sha + ".json"), "w", encoding="utf-8") as f:
        json.dump({"seed": seed, "commit": sha, "env": drawn, "collected": collected, "passed": passed,
                   "skipped": len(skipped), "minutes": minutes}, f, indent=2)
    print("Attach it to the commit:")
    print(_status_command(sha, f"seed {seed}: {_counts(passed, len(skipped), minutes)}"))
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
    description = f"via {head[:12]}: seed {record['seed']}, " + _counts(record["passed"], record["skipped"],
                                                                         record["minutes"])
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
    print(f"verify {record['test']} at seed {record['seed']}: {describe(record['env'])}", flush=True)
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
        f.write(json.dumps({"at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "file": os.path.basename(path), "reason": reason.strip(), "record": record}) + "\n")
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
    seed = int(opts["--seed"]) if "--seed" in opts else new_seed()
    return gate(seed, opts.get("--test"), extra)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
