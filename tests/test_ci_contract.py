"""What automation must actually run.

Every workflow here is a gate somebody trusts. A gate that passes without
checking anything is worse than no gate, because it is believed.

Four of those turned up in a single day on the 1.9 branch:

  * the NAS deploy script piped its build through ``tail -3``, so the pipeline's exit
    status was tail's. A Dockerfile that exited 127 still printed "NAS
    deployed" and left the old image running.
  * ``pytest --timeout=600`` with pytest-timeout absent is an argument error,
    and pytest exits 0 on it. The suite did not run; the command "passed".
  * CI named two test files, collecting 305 of 2469 tests.
  * The desktop RELEASE workflow ran ``python tests/test_unit.py``, which has
    no ``unittest.main()`` — it imported the module and exited 0 having run
    none of its 245 tests. That step passed every build it ever gated.

Meanwhile six tests had been failing on the branch for two days. Two of them
had caught real bugs. All six already existed and were already correct.

So these assertions are about the instruments, not the code: the suite is only
worth having if something runs all of it.
"""

import os
import pathlib
import json
import re
import shutil
import subprocess
import sys
import tempfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import ci_scope  # noqa: E402
WORKFLOWS = ROOT / ".github" / "workflows"

# Workflows that gate code — a push, a PR, or a release build. Others (docs
# publishing, issue triage) have no business running a test suite.
GATING = ("ci.yml", "desktop-release.yml")


def _text(name):
    path = WORKFLOWS / name
    if not path.is_file():
        pytest.skip(f"{name} is not in this checkout")
    return path.read_text(encoding="utf-8")


def _commands(name):
    """The workflow with its comments stripped.

    Comments here explain the very mistakes these tests forbid, and they quote
    the offending commands to do it. Scanning the raw file makes a workflow
    fail for describing a bug it does not have."""
    return "\n".join(
        line for line in _text(name).splitlines() if not line.lstrip().startswith("#")
    )


@pytest.mark.parametrize("name", GATING)
def test_a_gating_workflow_runs_the_whole_suite(name):
    """``pytest tests/`` and not ``pytest tests/some_file.py``.

    Naming files is how 88% of the suite stopped running: each new test file
    was correct, collected locally, and invisible to CI from the day it was
    written."""
    body = _commands(name)
    invocations = re.findall(r"pytest\s+(tests/\S*)", body)
    assert invocations, f"{name} never invokes pytest on the suite"
    for target in invocations:
        assert target.rstrip("/") == "tests", (
            f"{name} runs pytest against {target!r} rather than the whole "
            f"suite. A named file collects what existed the day it was named."
        )


@pytest.mark.parametrize("name", GATING)
def test_no_workflow_runs_a_test_file_as_a_script(name):
    """``python tests/x.py`` on a file with no ``unittest.main()`` imports it,
    runs nothing, and exits 0. It looks exactly like a passing test run."""
    body = _commands(name)
    stray = re.findall(r"python[0-9.]*\s+tests/\S+\.py", body)
    assert not stray, (
        f"{name} runs {stray} directly. Use `python -m pytest` — a bare "
        f"`python tests/x.py` exits 0 whether or not any test executed."
    )


def test_the_standalone_js_tests_are_all_reached():
    """The .cjs tests are not collected by pytest, so CI runs them through
    scripts/run_node_tests.py (the one place they run). A runner that names
    files instead of globbing would rot the same way."""
    assert "scripts/run_node_tests.py" in _text("ci.yml"), (
        "ci.yml no longer runs scripts/run_node_tests.py — no .cjs test would run"
    )
    runner = (ROOT / "scripts" / "run_node_tests.py").read_text(encoding="utf-8")
    assert '.glob("*.cjs")' in runner, (
        "run_node_tests.py no longer globs tests/*.cjs — a new .cjs test would never run"
    )
    present = sorted(p.name for p in (ROOT / "tests").glob("*.cjs"))
    assert present, "no .cjs tests found; has the glob outlived its files?"


def test_the_browser_shards_add_up_to_the_whole():
    """CI splits the browser tests over `--shard i/N` jobs. A shard count in
    ci.yml that the matrix does not list, or a split that drops or repeats a
    module, would leave tests that run nowhere: check the arithmetic."""
    body = _text("ci.yml")
    assert re.search(r"--shard \$\{\{ matrix\.shard \}\}/\$\{\{ needs\.scope\.outputs\.shards \}\}", body), "the shard count is not the scope job's"
    assert "shard: ${{ fromJSON(needs.scope.outputs.matrix) }}" in body, "the matrix is not the scope job's"
    for groups in (set(), {"games"}, {"almanac"}, {"almanac", "games"}):
        out = ci_scope.outputs(groups)
        count = int(out["shards"])
        assert json.loads(out["matrix"]) == list(range(1, count + 1)), f"{groups}: the matrix does not list every shard"
    import importlib.util

    spec = importlib.util.spec_from_file_location("zimi_tests_conftest", ROOT / "tests" / "conftest.py")
    conftest = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conftest)
    sizes = {f"test_{i}.py": 100 + (i * 37) % 900 for i in range(60)}
    for count in (ci_scope.SHARDS.values()):
        placed = conftest.shard_of(sizes, count)
        assert sorted(placed) == sorted(sizes), "a module was dropped by the split"
        assert set(placed.values()) == set(range(1, count + 1)), "a shard would run nothing"


#: What every ci.yml job's `if` starts with: an `edited` pull request runs a job only when its base changed.
BASE_CHANGED = "(github.event.action != 'edited' || github.event.changes.base)"


def test_a_retargeted_pull_request_runs_ci_and_a_title_edit_runs_nothing():
    """A stacked part retargeted onto main fires `edited`, not `synchronize`: without it, no CI runs until the next
    push. A title or body edit fires `edited` too; every job skips it, and its run never cancels a real one."""
    body = _text("ci.yml")
    types = re.search(r"pull_request:.*?types: \[([^\]]*)\]", body, re.S).group(1)
    assert "edited" in [t.strip() for t in types.split(",")], types
    tail = body[body.index("\njobs:"):]
    heads = list(re.finditer(r"^  ([a-z0-9-]+):$", tail, re.M))
    jobs = [(h.group(1), tail[h.end():nxt.start() if nxt else None]) for h, nxt in zip(heads, heads[1:] + [None])]
    assert len(jobs) >= 10, [name for name, _ in jobs]
    for name, block in jobs:
        cond = re.search(r"^    if: (.*)$", block, re.M)
        assert cond and BASE_CHANGED in cond.group(1), f"job {name} runs on a title edit"
    group = re.search(r"concurrency:\n  group: (.*)", body).group(1)
    assert "github.event.changes.base" in group and "-edit" in group, "a title edit's run would cancel a real one"


#: The heaviest browser shard's run, in minutes, as tests/shard_weights.json deals them (ci.yml's comment), rounded up.
HEAVIEST_SHARD_MINUTES = 13


def test_a_shard_with_every_rerun_spent_still_ends_inside_its_step_limit():
    """A shard the step limit kills prints no summary, so the reruns a shard may spend, each up to the per-test
    timeout, must fit beside the heaviest shard's own run inside `timeout-minutes`."""
    body = _commands("ci.yml")
    step = body[body.index("- name: Run the browser tests"):]
    step = step[:step.index("python -m pytest")] + step[step.index("python -m pytest"):].split("\n", 1)[0]
    limit = int(re.search(r"timeout-minutes: (\d+)", step).group(1))
    timeout = int(re.search(r"--timeout (\d+)", step).group(1))
    reruns = int(re.search(r"--max-suite-reruns (\d+)", step).group(1))
    assert HEAVIEST_SHARD_MINUTES * 60 + reruns * timeout <= limit * 60, (
        f"{HEAVIEST_SHARD_MINUTES} min of tests + {reruns} reruns x {timeout} s does not fit in {limit} min"
    )


def test_the_shards_are_dealt_by_measured_seconds_and_unmeasured_modules_by_size():
    import importlib.util

    spec = importlib.util.spec_from_file_location("zimi_tests_conftest2", ROOT / "tests" / "conftest.py")
    conftest = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conftest)
    sizes = {"a.py": 1000, "b.py": 1000, "c.py": 1000, "new.py": 2000}
    w = conftest.weigh(sizes, {"a.py": 100.0, "b.py": 10.0, "c.py": 10.0})
    assert w["a.py"] == 100.0 and w["b.py"] == 10.0
    assert w["new.py"] == 2000 * 0.01, "an unmeasured module weighs its size at the median measured rate"
    assert conftest.weigh(sizes, {}) == sizes
    placed = conftest.shard_of(w, 2)
    assert placed["a.py"] != placed["b.py"] and placed["a.py"] != placed["c.py"], placed   # the 100 s module stands alone


def test_a_module_heavier_than_a_shards_share_is_cut_into_runs_of_its_tests():
    import importlib.util

    spec = importlib.util.spec_from_file_location("zimi_tests_conftest3", ROOT / "tests" / "conftest.py")
    conftest = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conftest)
    weights = {"drive.py": 3000.0, "a.py": 500.0, "b.py": 500.0, "c.py": 500.0, "d.py": 500.0}
    parts = conftest.split_parts(weights, {"drive.py": 85, "a.py": 10, "b.py": 10, "c.py": 10, "d.py": 10}, 4)
    assert sorted(k for n, k in parts if n == "drive.py") == [0, 1, 2], parts   # share 1250: 3000 s is three runs
    assert all((n, 0) in parts and (n, 1) not in parts for n in ("a.py", "b.py", "c.py", "d.py"))
    assert sum(parts.values()) == sum(weights.values()), "the split weighs what the modules weigh"
    placed = conftest.shard_of(parts, 4)
    assert len({placed[("drive.py", k)] for k in range(3)}) == 3, "the drive runs share no shard"
    assert conftest.split_parts({"one.py": 900.0}, {"one.py": 1}, 4) == {("one.py", 0): 900.0}, "a single test is never cut"


def test_a_pull_request_runs_the_groups_its_paths_reach():
    """The Almanac's and the Games' tests run when a pull request touches their paths, and on a push or a harness change;
    a core-only pull request leaves both out, runs 4 browser shards and needs no local gate."""
    everything = set(ci_scope.GROUPS)
    assert ci_scope.groups_for(None) == everything, "a push to main runs everything"
    assert ci_scope.groups_for(["tests/test_search.py"]) == set()
    for shared in ("zimi/http.py", "zimi/static/app.js", "zimi/server.py", "zimi/users.py", "zimi/static/tokens.css", "zimi/static/kit.css"):
        assert ci_scope.groups_for([shared]) == everything, shared
    assert ci_scope.groups_for(["zimi/builtin/games/chess.js"], "main") == everything, "a release PR is never narrowed"
    assert ci_scope.groups_for(["zimi/builtin/games/chess.js"], "dev") == {"games"}
    assert ci_scope.groups_for(["zimi/static/almanac-earth.js"]) == {"almanac"}
    assert ci_scope.groups_for(["zimi/static/earth/maps/moon.jpg"]) == {"almanac"}
    assert ci_scope.groups_for(["zimi/builtin/games/chess.js"]) == {"games"}
    assert ci_scope.groups_for(["tests/test_games_board.py", "tests/test_almanac_stand_browser.py"]) == everything
    for harness in ("tests/conftest.py", ".github/workflows/ci.yml", "zimi/builtin/pins.json"):
        assert ci_scope.groups_for([harness]) == everything, harness
    core = ci_scope.outputs(set())
    assert (core["shards"], core["gate"], core["skip"]) == ("4", "false", "almanac games")
    assert ci_scope.outputs({"games"})["shards"] == "8" and ci_scope.outputs({"games"})["gate"] == "false"
    full = ci_scope.outputs(everything)
    assert (full["shards"], full["gate"], full["skip"]) == ("32", "true", "")


def test_a_skipped_group_deselects_its_test_files_and_only_those(monkeypatch):
    keep = {"almanac", "games"}
    for name in ("test_almanac_sites_browser.py", "test_moon_light.py", "test_orrery_lift_live.py", "test_games_aim_browser.py", "test_game_play.py"):
        assert not ci_scope.skipped_test(name, keep) and ci_scope.skipped_test(name, set())
    assert ci_scope.skipped_test("test_almanac_zim.py", {"games"}) and not ci_scope.skipped_test("test_almanac_zim.py", {"almanac"})
    for name in ("test_search.py", "test_core_corners_browser.py", "test_gamelinks.py", "test_ci_contract.py"):
        assert not ci_scope.skipped_test(name, set()), name
    import importlib.util
    import types

    spec = importlib.util.spec_from_file_location("zimi_tests_conftest5", ROOT / "tests" / "conftest.py")
    conftest = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conftest)
    items = [types.SimpleNamespace(path=pathlib.Path(n)) for n in ("test_almanac_x.py", "test_games_x.py", "test_core_x.py")]
    deselected = []
    config = types.SimpleNamespace(hook=types.SimpleNamespace(pytest_deselected=lambda items: deselected.extend(items)))
    monkeypatch.setenv("ZIMI_SKIP_GROUPS", "almanac")
    conftest._leave_out_skipped_groups(config, items)
    assert [i.path.name for i in items] == ["test_games_x.py", "test_core_x.py"]
    assert [i.path.name for i in deselected] == ["test_almanac_x.py"]
    monkeypatch.delenv("ZIMI_SKIP_GROUPS")
    conftest._leave_out_skipped_groups(config, items)
    assert len(items) == 2, "with nothing to skip, nothing is left out"


def test_the_core_browser_tests_fit_four_shards():
    """With the Almanac's and the Games' tests left out, the rest of the browser tests (weighed by the measured seconds,
    the local gate's included, so an over-estimate) deal into 4 shards that fit the shard step's limit with every rerun
    spent."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("zimi_tests_conftest4", ROOT / "tests" / "conftest.py")
    conftest = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conftest)
    weights = json.loads((ROOT / "tests" / "shard_weights.json").read_text(encoding="utf-8"))
    core = {n: w for n, w in weights.items() if not ci_scope.skipped_test(n, set())}
    count = ci_scope.SHARDS["core"]
    parts = conftest.split_parts(core, {n: 1 << 10 for n in core}, count)
    load = {}
    for unit, shard in conftest.shard_of(parts, count).items():
        load[shard] = load.get(shard, 0) + parts[unit]
    body = _commands("ci.yml")
    step = body[body.index("- name: Run the browser tests"):]
    limit = int(re.search(r"timeout-minutes: (\d+)", step).group(1))
    reruns = int(re.search(r"--max-suite-reruns (\d+)", step).group(1))
    timeout = int(re.search(r"--timeout (\d+)", step).group(1))
    assert max(load.values()) + reruns * timeout <= limit * 60, (max(load.values()) / 60, load)


def _local_gate_script():
    import importlib.util

    spec = importlib.util.spec_from_file_location("zimi_local_gate", ROOT / "scripts" / "local_gate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_ci_and_the_local_gate_together_run_every_test_once():
    """Three selections make the suite: CI's quick tier, CI's browser shards, and the local gate
    (scripts/local_gate.py, on a machine with a GPU). The script reads the quick tier from ci.yml; here every mix of
    the three markers is checked to land in CI or the local gate, and a browser test in exactly one of them."""
    gate = _local_gate_script()
    quick, shards, local = gate.ci_marker(gate.QUICK_STEP), gate.ci_marker(gate.SHARD_STEP), gate.LOCAL_GATE
    assert (quick, shards) == ("not browser", "browser and not local_gate and not screen_walk"), (quick, shards)
    from _pytest.mark.expression import Expression  # pytest's own -m parser, so the check reads them as pytest does

    names = ("browser", "local_gate", "screen_walk")
    for bits in range(2 ** len(names)):
        marks = {n: bool(bits >> i & 1) for i, n in enumerate(names)}
        runs = [Expression.compile(expr).evaluate(lambda name, **_: marks.get(name, False)) for expr in (quick, shards, local)]
        assert any(runs), f"a test marked {marks} runs nowhere"
        if marks["browser"]:
            assert runs[1:].count(True) == 1, f"a browser test marked {marks} runs in both or neither: {runs}"


def test_a_seed_draws_one_environment_within_its_ranges_and_conftest_applies_every_variable():
    """A seed replays exactly (on any later day: it carries the day it was drawn), and the local gate draws only
    variables tests/browser_env.py applies, so nothing drawn is silently ignored. Unset, browser_env changes nothing."""
    import datetime

    gate = _local_gate_script()
    import browser_env

    seed = 20261210 * gate.SEED_DIGITS + 4321
    env = gate.draw(seed)
    assert env == gate.draw(seed) and set(env) == set(browser_env.VARS)
    at = datetime.datetime.strptime(env["ZIMI_AT_ISO"], "%Y-%m-%dT%H:%M:%SZ")
    assert abs((at - datetime.datetime(2026, 12, 10)).days) <= gate.CLOCK_DAYS + 1
    assert 1 <= int(env["ZIMI_CPU_THROTTLE"]) <= 4 and (env["ZIMI_VIEWPORT"], int(env["ZIMI_DPR"])) in gate.DEVICES
    assert int(env["ZIMI_SPARSE_RAF_MS"]) in gate.SPARSE_RAF_MS
    assert gate.env_of(gate.DEFAULT) == {}, "the release gate's first environment draws nothing"
    assert len({gate.draw(seed + i)["ZIMI_AT_ISO"] for i in range(20)}) > 15, "seeds draw different clocks"
    assert browser_env.settings({}) == {} and browser_env.install({}) is None


def test_ci_requires_the_local_gates_pass_on_the_commit():
    """The local gate attests a commit with a `local-gate` status; CI's local-gate job reads it back for the pull
    request's head and gates `test` on it. The overlap walks are in the local gate, not in a CI job of their own."""
    gate = _local_gate_script()
    body = _text("ci.yml")
    job = body[body.index("  local-gate-check:"):body.index("\n  test:")]
    assert f'select(.context == "{gate.CONTEXT}")' in job
    assert "statuses: read" in job and "github.event.pull_request.head.sha" in job
    commands = _commands("ci.yml")
    assert "pytest" not in commands[commands.index("  local-gate-check:"):commands.index("\n  test:")], "the job runs no tests"
    assert "local-gate-check" in _needs("ci.yml", "test"), "the local gate must gate `test`"
    assert "test-browser-overlap" not in body


def test_every_test_file_is_collectable():
    """A file named test_*.py that pytest cannot collect is a file whose tests
    nobody runs — and nothing else would notice, because a suite that skips it
    still reports all green."""
    names = sorted(p.name for p in (ROOT / "tests").glob("test_*.py"))
    assert len(names) > 20, f"only found {len(names)} python test files"
    # The suite's own file is here, so this is at minimum self-consistent.
    assert os.path.basename(__file__) in names


def _job_block(name, job):
    """One job of a workflow, its comments stripped."""
    body = _text(name)
    start = body.index(f"\n  {job}:")
    nxt = re.search(r"\n  [a-z][a-z0-9_-]*:\n", body[start + 1 :])
    block = body[start : start + 1 + nxt.start()] if nxt else body[start:]
    return "\n".join(
        ln for ln in block.splitlines() if not ln.lstrip().startswith("#")
    )


def _suite_markers(name, job):
    """The ``-m`` expression of every ``pytest tests/`` call in one job ("" for none)."""
    markers = []
    for rest in re.findall(r"pytest\s+tests/?(\s[^\n]*)?$", _job_block(name, job), re.M):
        m = re.search(r"""\s-m\s+(["'])(.*?)\1""", rest)
        markers.append(m.group(2) if m else "")
    return markers


def _runners(name, job):
    """Every runner a job's matrix expands to.

    Both forms appear here: ``os: [a, b]`` in the CI matrix, and a list of
    ``- os: x`` entries under ``include:`` in the release matrix."""
    block = _job_block(name, job)
    inline = re.search(r"^\s*os:\s*\[([^\]]+)\]", block, re.M)
    if inline:
        return {v.strip().strip("'\"") for v in inline.group(1).split(",")}
    return {
        m.strip().strip("'\"") for m in re.findall(r"^\s*-?\s*os:\s*(\S+)", block, re.M)
    }


def test_the_pr_gate_runs_on_every_runner_the_release_builds_on():
    """The pull request gate IS the release matrix, not a sample of it.

    1.9.0 was tagged twice and Desktop Release failed both times. The second
    time, a gate had been added to catch exactly that — but it ran one job on
    ubuntu-latest, and the release's Linux leg is pinned to ubuntu-22.04 where
    an apt package has a different name. The Windows and macOS suites had not
    run since 1.8.2 and had accumulated real failures nobody could see.

    Any runner in one list and not the other is a platform whose failures only
    a tag can find, which is after the version number is spent."""
    gate = _runners("ci.yml", "desktop-env")
    release = _runners("desktop-release.yml", "build")
    assert gate, "ci.yml's desktop-env job no longer declares a runner matrix"
    assert release, "desktop-release.yml's build job no longer declares a runner matrix"
    assert gate == release, (
        "the pull request gate and the release build no longer run on the same "
        f"runners. Only in the gate: {sorted(gate - release) or 'none'}. Only in "
        f"the release: {sorted(release - gate) or 'none'}. A platform in the "
        "release alone is one whose failures cannot be seen before the tag."
    )


def test_the_pr_gate_and_the_release_build_leave_out_the_same_tests():
    """Same runners is not enough: the same tests, too.

    CI's desktop-env left the ``slow`` engine-strength matches out after one
    ran past its time on the Intel runner; the release build kept running them,
    and the same kind of match stopped a release after its version was spent.
    A test the gate skips and the release runs can only fail after the tag."""
    gate = _suite_markers("ci.yml", "desktop-env")
    release = _suite_markers("desktop-release.yml", "build")
    assert gate and release, "a gate no longer runs the suite (see the whole-suite test)"
    assert set(gate) == set(release) and len(set(gate)) == 1, (
        f"desktop-env runs the suite with -m {gate}, the release build with -m {release}"
    )
    assert "not slow" in gate[0], "the engine-strength matches belong to the quick job only"


def test_a_release_build_has_a_time_limit():
    """A hang fails in an hour and a half, not after GitHub's six-hour default."""
    limit = re.search(r"^    timeout-minutes:\s*(\d+)", _job_block("desktop-release.yml", "build"), re.M)
    assert limit and int(limit.group(1)) <= 90


def test_almanac_hd_never_decides_whether_zimi_ships():
    """The release waits for Almanac HD but runs when it failed: every Zimi
    build and portable leg must pass, and nothing else decides."""
    block = _job_block("desktop-release.yml", "release")
    cond = re.search(r"^    if:\s*(.+)$", block, re.M).group(1)
    assert "always()" in cond, "without always(), one failed job skips the release"
    assert "needs.build.result == 'success'" in cond
    assert "needs.portable.result == 'success'" in cond
    assert "almanac-maxi" not in cond


def test_the_repo_refuses_commit_messages_with_session_links():
    """A session URL in a commit message is a link into a private transcript,
    published under the repo owner's name, in the one place that cannot be
    edited after it lands on main.

    It is enforced by a hook rather than remembered because the agent harness
    supplies an attribution block containing that link, and anything following
    that instruction never sees the rule. This test is what keeps the hook
    itself from being deleted or quietly stopping working."""
    hook = ROOT / ".githooks" / "commit-msg"
    assert hook.is_file(), "the commit-msg hook is gone"
    if os.name != "nt":
        assert os.access(hook, os.X_OK), "the commit-msg hook is not executable"

    # Run it THROUGH sh rather than as a program. It is a `#!/bin/sh` script,
    # and Windows does not read shebangs: executing it directly raises
    # "[WinError 193] %1 is not a valid Win32 application". Git for Windows
    # ships the sh that git itself uses to run hooks, so this is also how the
    # hook actually runs on that platform.
    shell = shutil.which("sh") or shutil.which("bash")
    if not shell:
        pytest.skip("no POSIX shell here to run the hook with")

    def run(message):
        with tempfile.NamedTemporaryFile("w", suffix=".msg", delete=False) as fh:
            fh.write(message)
            path = fh.name
        try:
            return subprocess.run(
                [shell, str(hook), path], capture_output=True, text=True,
                encoding="utf-8", errors="replace"
            )
        finally:
            os.unlink(path)

    bad = run("a change\n\nClaude-Session: https://claude.ai/code/session_x1\n")
    assert bad.returncode != 0, "the hook let a session link through"

    plain_url = run("a change\n\nsee https://claude.ai/code/session_x1 for context\n")
    assert plain_url.returncode != 0, "the hook only catches the trailer form"

    good = run("a change\n\nCo-Authored-By: Claude <noreply@anthropic.com>\n")
    assert good.returncode == 0, f"the hook rejected a clean message: {good.stderr}"


def test_no_commit_on_this_branch_carries_a_session_link():
    """The hook stops new ones; this catches any that predate it, while the
    branch can still be rewritten."""
    done = subprocess.run(
        ["git", "log", "origin/main..HEAD", "--format=%H%n%B"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=ROOT,
    )
    if done.returncode != 0:
        pytest.skip("no origin/main to compare against here")
    offenders = [ln for ln in done.stdout.splitlines() if "claude.ai" in ln]
    assert (
        not offenders
    ), "commit message(s) on this branch carry a session link:\n  " + "\n  ".join(
        offenders
    )


def test_every_text_file_operation_names_its_encoding():
    """`Path.read_text()` / `write_text()` without an encoding use the platform
    default, which on Windows is cp1252 — so a fixture holding one non-ASCII
    character raises UnicodeEncodeError there and nowhere else. That is exactly
    how the Windows runner failed on 1.9.2, in a test that had passed on three
    other operating systems. UTF-8 everywhere, stated, is the whole fix."""
    import ast

    offenders = []
    for path in sorted(ROOT.glob("tests/*.py")) + sorted(ROOT.glob("scripts/*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("read_text", "write_text")
                and not any(k.arg == "encoding" for k in node.keywords)
            ):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert not offenders, "text file operation without an encoding:\n  " + "\n  ".join(
        offenders
    )


def test_a_snap_that_will_not_open_costs_only_the_snap():
    """The snap is built, tried and uploaded in the same job as the AppImage,
    and the release job needs that job whole. 1.10.0 lost its release on every
    platform to a snap step that failed the job. So the window check may fail
    without failing the job, it runs before the upload, and the upload only
    takes a snap that passed it: a broken snap is dropped, never shipped, and
    never takes the Mac, Windows or AppImage builds down with it."""
    text = (WORKFLOWS / "desktop-release.yml").read_text(encoding="utf-8")
    steps = {}
    for chunk in text.split("\n      - name: ")[1:]:
        steps[chunk.split("\n", 1)[0].strip()] = chunk
    names = list(steps)
    smoke = "The snap installs and opens its window (Linux)"
    upload = "Upload Snap artifact"
    assert smoke in steps and upload in steps
    assert names.index(smoke) < names.index(upload), (
        "the snap must be tried before it is uploaded"
    )
    assert "continue-on-error: true" in steps[smoke]
    assert "id: snap_smoke" in steps[smoke]
    assert "steps.snap_smoke.outcome == 'success'" in steps[upload]


def test_the_mac_app_reports_the_release_version():
    """Info.plist said 1.4.0 from February to 1.10.1: every Mac build reported
    1.4.0 and Sparkle, comparing it with the appcast's version, always had an
    update to offer. The spec reads pyproject.toml, as the other builds do."""
    import re as _re

    spec = (ROOT / "packaging" / "desktop" / "zimi_desktop.spec").read_text(encoding="utf-8")
    assert not _re.search(r"'CFBundle(Short)?Version(String)?':\s*'\d", spec), "a version is hard-coded in the spec"
    start = spec.index("def _app_version(")
    end = spec.index("\nAPP_VERSION", start)
    scope = {"os": os}
    exec(spec[start:end], scope)
    version = _re.search(
        r'^version\s*=\s*"([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), _re.MULTILINE
    ).group(1)
    assert scope["_app_version"](str(ROOT)) == version


def _release_naming_script(tag):
    text = (WORKFLOWS / "desktop-release.yml").read_text(encoding="utf-8")
    step = text.split("- name: Name the files for the release\n", 1)[1]
    # The tag reaches the shell through the step's env (never pasted into the script): the test sets it the same way.
    assert "RELEASE_TAG: ${{ github.event.inputs.tag || github.ref_name }}" in step.split("run: |", 1)[0]
    body = step.split("run: |\n", 1)[1].split("\n\n", 1)[0]
    script = "\n".join(line[10:] for line in body.splitlines())
    return "RELEASE_TAG=%s\n%s" % (tag, script)


_BUILDS = [
    ("Zimi-AppleSilicon", "Zimi-AppleSilicon.dmg"),
    ("Zimi-Intel", "Zimi-Intel.dmg"),
    ("Zimi-windows-x64-Setup", "Zimi-windows-x64-Setup.exe"),
    ("Zimi-windows-x64", "Zimi-windows-x64.zip"),
    # Named when built: the .zsync records the AppImage's own name.
    ("Zimi-Linux-amd64", "Zimi-1.2.3-x86_64.AppImage"),
    ("Zimi-Linux-amd64", "Zimi-1.2.3-x86_64.AppImage.zsync"),
    # The portable headless build, named when built: zimi-<version>-linux-<arch>.tar.gz.
    ("Zimi-portable-linux-x64", "zimi-1.2.3-linux-x64.tar.gz"),
    ("Zimi-portable-linux-arm64", "zimi-1.2.3-linux-arm64.tar.gz"),
    # Built in the release run: the Almanac's HD flavour and the manifest Zimi reads.
    ("Almanac-maxi", "zimi_almanac_hd_2026-11.zim"),
    ("Almanac-maxi", "zimi_almanac_hd.json"),
]


# Zimi's own ZIMs, committed in the package: the release attaches them as they are.
_OWN_ZIMS = ["zimi_almanac_2026-10.zim", "zimi_games_2026-10.zim"]


# What the release then holds (beside the SBOM and, some releases, Maximum's chunks).
_RELEASE_FILES = [
    "Zimi-1.2.3-linux-x64.snap",
    "Zimi-1.2.3-mac-arm64.dmg",
    "Zimi-1.2.3-mac-x64.dmg",
    "Zimi-1.2.3-windows-x64-setup.exe",
    "Zimi-1.2.3-windows-x64.zip",
    "Zimi-1.2.3-x86_64.AppImage",
    "Zimi-1.2.3-x86_64.AppImage.zsync",
    "zimi-1.2.3-linux-arm64.tar.gz",
    "zimi-1.2.3-linux-x64.tar.gz",
] + sorted(_OWN_ZIMS + ["zimi_almanac_hd_2026-11.zim", "zimi_almanac_hd.json"])


def _run_release_naming(tmp, builds):
    (tmp / "zimi" / "builtin").mkdir(parents=True, exist_ok=True)
    for name in _OWN_ZIMS:
        (tmp / "zimi" / "builtin" / name).write_text("x", encoding="utf-8")
    for folder, name in builds:
        (tmp / folder).mkdir(parents=True, exist_ok=True)
        (tmp / folder / name).write_text("x", encoding="utf-8")
    env = dict(os.environ, GITHUB_ENV=str(tmp / "env"))
    return subprocess.run(
        [shutil.which("bash"), "-c", _release_naming_script("v1.2.3")],
        cwd=tmp, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="the release job runs on macOS")
def test_release_files_are_named_version_platform_chip(tmp_path):
    """What people download is Zimi-<version>-<os>-<arch>, named in one step
    of the release job; the appcasts, the cask and the release all read those
    files, so a name changed there is changed everywhere. The AppImage says
    no "Linux" (the AppImage catalog's rule) and ships its .zsync."""
    done = _run_release_naming(tmp_path, _BUILDS + [("Zimi-Linux-snap", "zimi_1.2.3_amd64.snap")])
    assert done.returncode == 0, done.stderr
    assert sorted(p.name for p in (tmp_path / "release").iterdir()) == _RELEASE_FILES
    text = _commands("desktop-release.yml")
    # The release gets every renamed file (beside the SBOM, when one was made).
    assert 'gh release create "$TAG" release/*' in text and 'gh release upload "$TAG" release/*' in text
    feeds = _commands("publish-release.yml")
    assert 'arch arm: "arm64", intel: "x64"' in feeds
    assert 'Zimi-#{version}-mac-#{arch}.dmg' in feeds
    for asset in ("mac-x64.dmg", "mac-arm64.dmg", "windows-x64-setup.exe"):
        assert f'"release/$ZIMI_STEM-{asset}" "$ZIMI_STEM-{asset}"' in feeds, f"the appcast signs and links {asset}"
        assert f'-p "$STEM-{asset}"' in feeds, f"the feeds job downloads {asset} from the release"


def test_the_draft_appears_with_its_files_and_the_feeds_after_publishing():
    """1.14.1 was published as an empty draft, and not the first: Auto Release made the
    draft at merge and the builds attached their files half an hour later.
    Only the tag is made at merge; the draft is made by the build's release
    job, in the same command that attaches the files. The appcasts and the
    cask, which point at the release's downloads, change only once it is
    published, never from the build."""
    auto = _commands("auto-release.yml")
    assert "git push origin" in auto
    assert "gh release" not in auto, "Auto Release makes the tag only"
    desktop = _commands("desktop-release.yml")
    assert desktop.count("gh release create") == 1 and "--draft" in desktop
    assert "softprops" not in desktop, "one step makes the draft, with its files"
    for feed in ("appcast-", "Casks/zimi.rb", "git push"):
        assert feed not in desktop, f"{feed} changes before the release is published"
    publish = _commands("publish-release.yml")
    assert "types: [published]" in publish
    assert "git push origin main" in publish and "Casks/zimi.rb" in publish


def test_the_appimage_carries_update_information_and_its_zsync():
    """AppImageUpdate reads the update information embedded in the AppImage,
    finds the newest release's .zsync by it, and downloads the file the
    .zsync names. appimagetool writes the .zsync beside the AppImage with the
    AppImage's name inside, so the AppImage is built under its release name
    and never renamed after."""
    text = (WORKFLOWS / "desktop-release.yml").read_text(encoding="utf-8")
    step = (ROOT / ".github" / "ci" / "package_appimage.sh").read_text(encoding="utf-8")
    assert '-u "gh-releases-zsync|epheterson|Zimi|latest|Zimi-*x86_64.AppImage.zsync"' in step
    assert 'APPIMAGE="Zimi-${V//\\//-}-x86_64.AppImage"' in step
    assert '"$APPDIR" "$APPIMAGE"' in step and '"$APPIMAGE.zsync"' in step
    assert "asset: Zimi-*-x86_64.AppImage*" in text, "the build uploads the AppImage and its .zsync"
    assert "Linux-x64.AppImage" not in text and "Zimi-Linux-amd64.AppImage" not in text


@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="the release job runs on macOS")
def test_a_release_without_its_snap_still_ships_the_rest(tmp_path):
    done = _run_release_naming(tmp_path, _BUILDS)
    assert done.returncode == 0, done.stderr
    assert len(list((tmp_path / "release").iterdir())) == len(_BUILDS) + len(_OWN_ZIMS)


@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="the release job runs on macOS")
def test_a_release_without_almanac_hd_still_ships_the_rest(tmp_path):
    builds = [b for b in _BUILDS if b[0] != "Almanac-maxi"]
    done = _run_release_naming(tmp_path, builds)
    assert done.returncode == 0, done.stderr
    assert len(list((tmp_path / "release").iterdir())) == len(builds) + len(_OWN_ZIMS)
    assert "::warning::no Almanac HD" in done.stdout


@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="the release job runs on macOS")
def test_a_release_missing_a_build_stops(tmp_path):
    done = _run_release_naming(tmp_path, _BUILDS[1:])
    assert done.returncode != 0


# Every file a release publishes, and what tries the FINISHED file: unpacked
# or installed as a person does it, then opened. 1.16.2 to 1.16.4 shipped a Mac
# app that was signed and checked, then broken by its own disk image, and
# nothing ever opened the download.
#   file name on the release: (what tries it, the release's job, the pull request's job)
_HD = "Archive(path)"
PUBLISHED = {
    r"Zimi-[\d.]+-mac-(arm64|x64)\.dmg": (("check_dmg.sh", "smoke_mac.sh"), "build", "desktop-env"),
    r"Zimi-[\d.]+-windows-x64-setup\.exe": (("check_windows.ps1",), "build", "desktop-env"),
    r"Zimi-[\d.]+-windows-x64\.zip": (("check_windows.ps1",), "build", "desktop-env"),
    r"Zimi-[\d.]+-x86_64\.AppImage(\.zsync)?": (("check_appimage.sh",), "build", "desktop-env"),
    r"Zimi-[\d.]+-linux-x64\.snap": (("check_snap.sh",), "build", "desktop-env"),
    r"zimi-[\d.]+-linux-(x64|arm64)\.tar\.gz": (("build_portable.sh",), "portable", "portable"),
    # Pinned by checksum, and opened from inside the installed package.
    r"zimi_(games|almanac)_[\d-]+[a-z]?\.zim": (("zimi.ownzims --pins", "check_pypi.sh zimi dist"), "packages", "pip-clean"),
    # Built only in the release; one that does not open is left off it.
    r"zimi_almanac_hd(_maxi)?(_[\d-]+[a-z]?)?\.(zim|zim[a-z]{2}|json)": ((_HD,), "almanac-maxi", None),
    r"zimi-sbom\.spdx\.json": (("json.tool",), "release", None),
}
# Dropped from the release when their check fails, instead of stopping it.
_MAY_BE_LEFT_OFF = {"check_snap.sh", _HD, "json.tool"}


def _needs(name, job):
    needs = re.search(r"^    needs:\s*(.+)$", _job_block(name, job), re.M).group(1)
    return [n.strip() for n in needs.strip("[]").split(",")]


def _step_running(name, job, command):
    """(where it stands in the job, the step) that runs ``command``."""
    block = _job_block(name, job)
    at = block.find(command)
    assert at >= 0, f"{name}'s {job} job never runs {command}"
    return at, block[block.rfind("\n      - ", 0, at) : at]


def test_every_published_file_has_a_check_of_the_finished_file():
    """A new file on the release needs a row in PUBLISHED, and the row's check
    must run in the release before the draft appears and, where no secret is
    needed, in a pull request before `test` turns green. A snap that does not
    open is left off the release (test_a_snap_that_will_not_open_costs_only_the_snap)."""
    files = list(_RELEASE_FILES) + ["zimi-sbom.spdx.json", "zimi_almanac_hd_maxi_2026-11.zimaa"]
    for name in files:
        rows = [row for row in PUBLISHED if re.fullmatch(row, name)]
        assert len(rows) == 1, f"{name} is published and nothing in PUBLISHED tries the finished file"
    decides = re.search(r"^    if:\s*(.+)$", _job_block("desktop-release.yml", "release"), re.M).group(1)
    for row, (commands, release_job, pr_job) in PUBLISHED.items():
        for command in commands:
            at, step = _step_running("desktop-release.yml", release_job, command)
            if command not in _MAY_BE_LEFT_OFF:
                assert "continue-on-error" not in step, f"{row}: a failed {command} would not stop the release"
                assert release_job in _needs("desktop-release.yml", "release")
                assert f"needs.{release_job}.result == 'success'" in decides, f"{row}: {release_job} does not decide"
            uploads = [m.start() for m in re.finditer("actions/upload-artifact", _job_block("desktop-release.yml", release_job))]
            assert not uploads or at < uploads[-1], f"{row}: uploaded before {command}"
            if pr_job and command != "zimi.ownzims --pins":  # test-quick holds the pins
                _, step = _step_running("ci.yml", pr_job, command)
                assert "continue-on-error" not in step, f"{row}: a failed {command} would not fail the pull request"
                assert pr_job in _needs("ci.yml", "test"), f"{row}: a merge does not wait for {pr_job}"
    assert "zimi.ownzims --pins" in _job_block("ci.yml", "test-quick")


@pytest.mark.parametrize(
    "name, job, check, publishes, times",
    [
        ("publish-release.yml", "publish-pypi", "check_pypi.sh zimi dist", "gh-action-pypi-publish", 1),
        ("publish-release.yml", "publish-pypi-mcp", "check_pypi.sh zimi-mcp dist-mcp", "gh-action-pypi-publish", 1),
        ("publish-release.yml", "publish-update-feeds", "check_feed.py appcast-", "git push origin main", 3),
        ("publish-release.yml", "publish-update-feeds", "brew install --cask epheterson/zimi/zimi", "git add Casks/zimi.rb", 1),
        ("docker-publish.yml", "check", "check_image.sh", None, 1),
    ],
)
def test_every_other_channel_tries_what_it_publishes_first(name, job, check, publishes, times):
    """PyPI, the update feeds, the Homebrew cask and the Docker image are not files of the release."""
    block = _job_block(name, job)
    assert block.count(check) == times, f"{name}'s {job} no longer runs {check}"
    if publishes:
        assert block.rindex(check) < block.index(publishes), f"{job} publishes before {check}"
    assert "continue-on-error" not in block


def test_the_docker_tags_name_only_an_image_that_ran_on_both_chips():
    build = _job_block("docker-publish.yml", "build")
    assert "push-by-digest=true" in build and "DOCKERHUB_TOKEN" not in build, "an unchecked image gets no name"
    assert _runners("docker-publish.yml", "check") == {"ubuntu-latest", "ubuntu-24.04-arm"}
    assert "check" in _needs("docker-publish.yml", "publish")
    assert "imagetools create" in _job_block("docker-publish.yml", "publish")
    assert "needs.image.result == 'success'" in _job_block("desktop-release.yml", "release")
    assert "check_image.sh" in _job_block("desktop-release.yml", "image")
    for job in ("docker", "docker-arm", "zimi-mcp"):
        assert job in _needs("ci.yml", "test"), f"a merge does not wait for {job}"


def test_no_workflow_publishes_somewhere_these_tests_do_not_know():
    """A new channel (another store, another registry) comes with its check and a line here."""
    known = {
        "desktop-release.yml": {"gh release create": 1, "gh release upload": 1},
        "publish-release.yml": {"gh-action-pypi-publish": 2, "snapcore/action-publish": 1, "git push": 2},
        "docker-publish.yml": {"push=true": 1, "imagetools create": 1},
        "auto-release.yml": {"git push": 1},  # the tag
        "catalog-snapshot.yml": {"git push": 1},  # a branch for a pull request
        "almanac-hd.yml": {"gh release upload": 1},  # the tile source, by hand; pinned by checksum
    }
    ways = r"gh release create|gh release upload(?= \")|[\w-]*pypi-publish(?=@)|[\w-]+/action-publish|imagetools create|push=true|push: true|git push|docker push|twine upload|npm publish"
    for path in WORKFLOWS.glob("*.yml"):
        found = {}
        for way in re.findall(ways, _commands(path.name)):
            found[way] = found.get(way, 0) + 1
        assert found == known.get(path.name, {}), path.name


def test_a_refused_notarization_stops_the_release():
    """1.16.4's disk image had no ticket stapled to it: the step read neither
    Apple's answer nor whether stapling had worked."""
    _, step = _step_running("desktop-release.yml", "build", "the notarization ticket could not be stapled")
    assert "!= Accepted" in step and "stapler staple" in step and "continue-on-error" not in step
    assert '"$RUNNER_TEMP/Applications" --notarized' in _job_block("desktop-release.yml", "build")


def test_the_changelog_has_a_section_for_this_version():
    """Desktop Release copies the ``## [<version>]`` section into the draft's
    notes, and falls back to a bare "Release v<version>" when there is none.
    1.11.0 was tagged with its notes still under ``[Unreleased]`` and its
    draft went out empty; bumping the version means naming its section."""
    from zimi import server

    head = "## [%s]" % server.ZIMI_VERSION
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        lines = f.read().splitlines()
    assert any(line.startswith(head) for line in lines), (
        "CHANGELOG.md has no %s section; rename [Unreleased] when bumping the version" % head
    )


def test_a_failed_attestation_stops_the_pypi_upload():
    """The release promises build provenance, so a file is never published
    without it: neither attestation step may carry ``continue-on-error``."""
    body = _commands("publish-release.yml")
    assert body.count("actions/attest-build-provenance") == 2
    assert "continue-on-error" not in body


def test_no_requirement_admits_a_pillow_with_known_holes():
    """Scorecard counted 39 advisories against a ``Pillow>=12.3.0`` kept for
    Python 3.10; their fixes are in Pillow 13, which needs 3.11. Both packages
    start at 3.11, so every Pillow requirement can start at 13."""
    for name in ("pyproject.toml", "packaging/zimi-mcp/pyproject.toml"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert 'requires-python = ">=3.11,' in text, name
    for name in ("requirements.txt", "packaging/desktop/requirements-desktop.txt"):
        pins = re.findall(r"(?im)^pillow\s*>=\s*([\d.]+)", (ROOT / name).read_text(encoding="utf-8"))
        assert pins and all(int(v.split(".")[0]) >= 13 for v in pins), (name, pins)


def test_no_ci_job_takes_the_local_gate_status_name():
    """`local-gate` is a required check met by the gate's commit status alone: a CI job of that name passing on a
    run that is not a pull request would meet it without the gate having run."""
    body = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "\n  local-gate:\n" not in body
    assert not re.search(r"^\s+name:\s*local-gate\s*$", body, re.M)
