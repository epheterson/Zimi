"""scripts/local_gate.py: a seed stands for one environment, the release gate passes the default one and the pinned
one, a test green on its lone retry is a flake, a failure becomes a record, and a record is verified fixed only when
it was red at its commit and is green at HEAD."""

import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture
def gate():
    spec = importlib.util.spec_from_file_location("zimi_local_gate_unit", ROOT / "scripts" / "local_gate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_seed_is_the_same_environment_every_time_and_on_any_day(gate):
    seed = 20261210 * gate.SEED_DIGITS + 777
    assert gate.draw(seed) == gate.draw(seed), "the draw depends on the seed alone, not on today"
    assert gate.draw(seed) != gate.draw(seed + 1)


def test_the_clock_is_drawn_round_the_day_the_seed_carries(gate):
    for day, low, high in ((20261210, "2025-12-10", "2027-12-11"), (20300101, "2029-01-01", "2031-01-02")):
        for k in range(50):
            at = gate.draw(day * gate.SEED_DIGITS + k)["ZIMI_AT_ISO"]
            assert low <= at[:10] <= high, (day, at)
    assert gate.draw(42)["ZIMI_AT_ISO"][:4] in ("2026", "2027", "2028"), "a short seed anchors on a fixed day"


def test_every_value_is_drawn_from_its_range_and_every_value_comes_up(gate):
    seen = {name: set() for name in ("ZIMI_CPU_THROTTLE", "ZIMI_SPARSE_RAF_MS")}
    devices, hours = set(), set()
    for k in range(400):
        env = gate.draw(20261210 * gate.SEED_DIGITS + k)
        for name in seen:
            seen[name].add(env[name])
        devices.add((env["ZIMI_VIEWPORT"], int(env["ZIMI_DPR"])))
        hours.add(env["ZIMI_AT_ISO"][11:13])
    assert seen["ZIMI_CPU_THROTTLE"] == {str(r) for r in gate.CPU_RATES}
    assert seen["ZIMI_SPARSE_RAF_MS"] == {str(m) for m in gate.SPARSE_RAF_MS}
    assert devices == set(gate.DEVICES), "a screen comes with its own device's pixel ratio, never another's"
    assert len(hours) == 24, "every hour of the day comes up"


def test_the_bounds_stay_where_users_are(gate):
    assert max(gate.CPU_RATES) <= 4, "beyond Lighthouse's mobile 4x is the slow-device work, not the gate's"
    assert all(ms == 0 or 1000 / ms >= 15 for ms in gate.SPARSE_RAF_MS), "sparse frames still come at 15 fps or more"
    for viewport, dpr in gate.DEVICES:
        w, h = (int(n) for n in viewport.split("x"))
        assert min(w, h) >= 360 and dpr in (1, 2, 3), (viewport, dpr)
        if max(w, h) < 1000:   # a phone
            assert dpr >= 2, viewport


def test_the_default_environment_sets_nothing(gate):
    assert gate.env_of(gate.DEFAULT) == {} and gate.describe({}) == "nothing drawn"
    assert gate.parse_seed("default") == gate.DEFAULT and gate.parse_seed("42") == 42
    assert gate.env_of(42) == gate.draw(42)
    assert 2 <= gate.WORKERS <= max(2, __import__("os").cpu_count())


def test_a_new_seed_carries_today(gate):
    import time

    assert gate.new_seed() // gate.SEED_DIGITS == int(time.strftime("%Y%m%d", time.gmtime()))


JUNIT = """<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest" tests="4">
<testcase classname="tests.test_local_gate" name="test_a_new_seed_carries_today" time="0.1"/>
<testcase classname="tests.test_local_gate" name="test_every_value_is_drawn_from_its_range_and_every_value_comes_up" time="0.1"><failure message="AssertionError: hours&#10;second line">tb</failure></testcase>
<testcase classname="tests.test_unit.TestDownloadValidation" name="test_x[a-b]" time="0.1"><error message="RuntimeError: boom">tb</error></testcase>
<testcase classname="tests.test_local_gate" name="test_skip" time="0"><skipped message="no"/></testcase>
</testsuite></testsuites>"""


def test_junit_results_name_each_failure_by_its_node_id_and_first_error_line(gate, tmp_path):
    junit = tmp_path / "junit.xml"
    junit.write_text(JUNIT, encoding="utf-8")
    passed, skipped, failed = gate._results(str(junit))
    assert (passed, skipped) == (1, [("tests/test_local_gate.py::test_skip", "no")])
    assert failed == [
        ("tests/test_local_gate.py::test_every_value_is_drawn_from_its_range_and_every_value_comes_up", "AssertionError: hours"),
        ("tests/test_unit.py::TestDownloadValidation::test_x[a-b]", "RuntimeError: boom"),
    ]
    assert gate._results(str(tmp_path / "missing.xml")) == (0, [], [])


def test_a_module_skipped_as_it_is_collected_gives_its_own_reason(gate, tmp_path):
    junit = tmp_path / "junit.xml"
    junit.write_text(
        '<testsuites><testsuite><testcase classname="" name="tests.test_x" time="0">'
        '<skipped message="collection skipped">(\'/r/tests/test_x.py\', 18, "Skipped: opt-in: the tools are not installed")'
        "</skipped></testcase></testsuite></testsuites>",
        encoding="utf-8",
    )
    _passed, skipped, _failed = gate._results(str(junit))
    assert [why for _t, why in skipped] == ["opt-in: the tools are not installed"]
    # ...and, being no collected test, it is not counted against the ones that were.
    assert gate.hollow(10, 10, skipped) == []
    assert gate.hollow(10, 9, skipped + [("t::a", "opt-in: x")]) == []
    assert gate.hollow(10, 9, skipped) != []


def test_a_run_attests_only_when_every_collected_test_passed_or_skipped_for_an_allowed_reason(gate):
    assert gate.hollow(10, 10, []) == []
    assert gate.hollow(10, 9, [("t::a", "platform: macOS only")]) == []
    assert gate.hollow(10, 9, [("t::a", "opt-in: UFO_SHOTS names no folder")]) == []
    no_browser = gate.hollow(10, 2, [(f"t::{i}", "playwright + chromium are not usable here") for i in range(8)])
    assert any("Chromium" in r for r in no_browser), no_browser
    state = gate.hollow(10, 9, [("t::drive", "the vehicle is off the picture")])
    assert any("t::drive" in r for r in state) and any("10 collected" in r for r in state), state
    assert gate.hollow(12, 10, []), "tests that never reported (a crashed worker, a slice) attest nothing"


def test_the_attested_run_drops_what_would_narrow_it(gate, monkeypatch):
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k drive")
    monkeypatch.setenv("PYTEST_PLUGINS", "x")
    monkeypatch.setenv("ZIMI_HUD_SCREENS", "phone")
    env = gate._env(gate.draw(42))
    assert not {"PYTEST_ADDOPTS", "PYTEST_PLUGINS", "ZIMI_HUD_SCREENS"} & set(env)
    assert env["ZIMI_OFFLINE"] == "1" and env["ZIMI_AT_ISO"] == gate.draw(42)["ZIMI_AT_ISO"]


SHA = "a" * 40


@pytest.fixture
def run(gate, tmp_path, monkeypatch):
    """main() with git, pytest and collection stood in for: returns (exit code, printed text). `results` and `code`
    are what each pytest call reports and exits with, in turn (the last one repeats); `calls` collects each pytest
    call's (environment, selection, extra arguments)."""
    for name in ("FAILURES", "FIXED", "PASSES"):
        monkeypatch.setattr(gate, name, str(tmp_path / name.lower()))
    monkeypatch.setattr(gate, "LOCAL", str(tmp_path))
    monkeypatch.setattr(gate, "PIN", str(tmp_path / "pin.json"))
    monkeypatch.setattr(gate, "FLAKES_LOG", str(tmp_path / "flakes.log"))
    monkeypatch.setattr(gate, "_git", lambda *a: SHA)
    monkeypatch.setattr(gate, "_dirty", lambda: "")
    monkeypatch.setattr(gate, "_repo", lambda: "o/r")
    monkeypatch.setattr(gate, "_is_ancestor", lambda old, new: old == SHA)
    gate.pin(7, "test")
    calls = []

    def go(capsys, argv=(), collected=3, results=((3, [], []),), code=0):
        queue = list(results)
        monkeypatch.setattr(gate, "_collected", lambda env: collected)
        monkeypatch.setattr(gate, "_results", lambda junit: queue.pop(0) if len(queue) > 1 else queue[0])

        codes = list(code) if isinstance(code, tuple) else [code]

        def pytest_(where, env, selection, junit, extra=()):
            calls.append(({k: env[k] for k in gate.browser_env.VARS if k in env}, list(selection), list(extra)))
            return codes.pop(0) if len(codes) > 1 else codes[0]
        monkeypatch.setattr(gate, "_pytest", pytest_)
        calls.clear()
        got = gate.main(list(argv))
        return got, capsys.readouterr().out

    go.calls = calls
    return go


def test_the_release_gate_runs_the_default_environment_then_the_pin_and_attests_both(gate, run, capsys, tmp_path):
    code, out = run(capsys)
    assert code == 0, out
    assert [c[0] for c in run.calls] == [{}, gate.draw(7)], "default first (nothing set), then the pinned seed"
    assert all(c[1][c[1].index("-n") + 1] == str(gate.WORKERS) for c in run.calls)
    assert out.count("gh api") == 1 and f"gh api repos/o/r/statuses/{SHA}" in out
    assert "default + seed 7: 3 passed, 0 skipped in 0 min" in out
    record = json.loads((tmp_path / "passes" / f"{SHA}.json").read_text(encoding="utf-8"))
    assert [r["seed"] for r in record["runs"]] == ["default", 7] and record["runs"][0]["env"] == {}
    assert gate.pass_words(record) == "default + seed 7: 3 passed, 0 skipped in 0 min"


def test_the_release_gate_draws_and_writes_a_pin_when_there_is_none(gate, run, capsys, tmp_path):
    (tmp_path / "pin.json").unlink()
    code, out = run(capsys)
    seed = json.loads((tmp_path / "pin.json").read_text(encoding="utf-8"))["seed"]
    assert code == 0 and f"default + seed {seed}:" in out and run.calls[1][0] == gate.draw(seed)


def test_the_release_gate_stops_at_the_first_environment_that_fails(gate, run, capsys, tmp_path):
    code, out = run(capsys, results=((2, [], [("tests/t.py::x", "AssertionError")]), (0, [], [("tests/t.py::x", "again")])),
                    code=1)
    assert code == 1 and "gh api" not in out
    assert [c[0] for c in run.calls] == [{}, {}], "the run and its one retry, both in the default environment; no pin run"
    record = json.loads((tmp_path / "failures" / "tests_t.py_x.json").read_text(encoding="utf-8"))
    assert record["seed"] == "default" and record["env"] == {} and record["error"] == "AssertionError"
    assert "--seed default --test tests/t.py::x" in out


def test_a_test_green_on_its_retry_is_a_flake_logged_and_not_a_failure(gate, run, capsys, tmp_path):
    first = (2, [], [("tests/t.py::x", "Timeout 240000ms")])
    # pytest says 1 (tests failed) for the run, 0 for the retry: the flake clears the run's 1.
    code, out = run(capsys, results=(first, (1, [], []), first, (1, [], [])), code=(1, 0, 1, 0))
    assert code == 0, out
    assert run.calls[1] == ({}, ["tests/t.py::x"], ["-n", "0"]), "retried alone, without workers, same environment"
    assert run.calls[3] == (gate.draw(7), ["tests/t.py::x"], ["-n", "0"])
    lines = [json.loads(line) for line in (tmp_path / "flakes.log").read_text(encoding="utf-8").splitlines()]
    assert [line["seed"] for line in lines] == ["default", 7]
    assert lines[0]["test"] == "tests/t.py::x" and lines[0]["error"] == "Timeout 240000ms" and lines[0]["commit"] == SHA
    assert not (tmp_path / "failures").exists()
    assert "FLAKY tests/t.py::x" in out and "default + seed 7: 3 passed" in out
    record = json.loads((tmp_path / "passes" / f"{SHA}.json").read_text(encoding="utf-8"))
    assert record["runs"][0]["flaky"] == ["tests/t.py::x"]


def test_a_retry_does_not_clear_a_code_that_is_not_tests_failed(gate, run, capsys):
    first = (2, [], [("tests/t.py::x", "e")])
    code, out = run(capsys, results=(first, (1, [], [])), code=(3, 0))   # 3: pytest's internal error
    assert code == 3 and "gh api" not in out


def test_more_failures_than_the_cap_are_all_recorded_without_retries(gate, run, capsys, tmp_path):
    many = [(f"tests/t.py::x{i}", "e") for i in range(gate.MAX_RETRIES + 1)]
    code, out = run(capsys, results=((0, [], many),), code=1)
    assert code == 1 and len(run.calls) == 1 and len(list((tmp_path / "failures").iterdir())) == len(many)


def test_explore_draws_a_fresh_seed_and_pins_it_only_on_a_failure(gate, run, capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "new_seed", lambda: 99)
    code, out = run(capsys, ["--explore"])
    assert code == 0 and "gh api" not in out and run.calls[0][0] == gate.draw(99)
    assert json.loads((tmp_path / "pin.json").read_text(encoding="utf-8"))["seed"] == 7, "a pass leaves the pin"
    code, out = run(capsys, ["--explore"], results=((2, [], [("tests/t.py::x", "e")]),), code=1)
    assert code == 1 and "gh api" not in out
    assert json.loads((tmp_path / "pin.json").read_text(encoding="utf-8"))["seed"] == 99
    assert not (tmp_path / "passes").exists()


@pytest.mark.parametrize("argv, env", [
    (["--seed", "7"], "drawn"),
    (["--seed", "default"], {}),
    (["--seed", "7", "--test", "tests/t.py::t"], "drawn"),
    (["--", "-k", "drive"], {}),
])
def test_one_environment_runs_and_attests_nothing(gate, run, capsys, argv, env):
    code, out = run(capsys, argv)
    assert code == 0 and "gh api" not in out and "attests nothing" in out, out
    assert run.calls[0][0] == (gate.draw(7) if env == "drawn" else env)


def test_a_replay_is_not_retried(gate, run, capsys):
    code, out = run(capsys, ["--seed", "7", "--test", "tests/t.py::t"], results=((0, [], [("tests/t.py::t", "e")]),), code=1)
    assert code == 1 and len(run.calls) == 1


@pytest.mark.parametrize("kwargs", [
    {"results": ((1, [(f"t::{i}", "playwright + chromium are not usable here") for i in range(2)], []),)},
    {"results": ((2, [("t::d", "the vehicle is off the picture")], []),)},
    {"collected": 5},
    {"results": ((2, [], [("t::x", "AssertionError")]),), "code": 1},
])
def test_a_hollow_or_failed_release_run_never_prints_the_attest_command(gate, run, capsys, kwargs):
    code, out = run(capsys, **kwargs)
    assert "gh api" not in out and code != 0, out


def test_bad_arguments_print_the_usage(gate, run, capsys):
    assert run(capsys, ["--explore", "--seed", "3"])[0] == 2
    assert run(capsys, ["--seed", "x"])[0] == 2
    assert run.calls == []


def test_an_open_failure_at_this_commit_or_earlier_holds_up_the_gate(gate, run, capsys, tmp_path):
    gate._record(1, SHA, {}, "tests/t.py::t", "e")
    code, out = run(capsys)
    assert code == 2 and "gh api" not in out and "--verify" in out and "--forget" in out, out
    (tmp_path / "failures" / "tests_t.py_t.json").unlink()
    gate._record(1, "b" * 40, {}, "tests/t.py::u", "e")   # another line of history: not this commit's
    gate._record(1, SHA, {}, "tests/t.py::v", "e", dirty=True)   # seen with changes on disk: not HEAD's
    assert run(capsys)[0] == 0


def test_a_run_whose_tree_moved_keeps_its_failures_but_attests_nothing(gate, run, capsys, tmp_path, monkeypatch):
    heads = iter([SHA, "b" * 40])   # a commit landed while the run was going
    monkeypatch.setattr(gate, "_git", lambda *a: next(heads, "b" * 40))
    code, out = run(capsys, results=((2, [], [("tests/t.py::x", "AssertionError")]),), code=1)
    assert code == 2 and "gh api" not in out and "nothing to attest" in out, out
    record = json.loads((tmp_path / "failures" / "tests_t.py_x.json").read_text(encoding="utf-8"))
    assert record["commit"] == SHA and record["dirty"] is True and record["seed"] == "default"
    assert len(run.calls) == 2, "the run and its retry; the pinned environment never starts on a moved tree"


def test_verify_closes_a_fixed_record_only_on_a_clean_tree(gate, tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "FIXED", str(tmp_path / "fixed"))
    monkeypatch.setattr(gate, "_checkout", lambda commit, dest: None)
    monkeypatch.setattr(gate, "_git", lambda *a: SHA)
    record = tmp_path / "r.json"
    record.write_text(json.dumps({"seed": 1, "commit": "c" * 40, "env": {}, "test": "tests/t.py::t", "error": "e"}),
                      encoding="utf-8")
    monkeypatch.setattr(gate, "_dirty", lambda: " M x.py")
    results = iter(["red", "green"])
    monkeypatch.setattr(gate, "_replay", lambda where, rec: next(results))
    assert gate.verify(str(record)) == 0 and record.exists(), "an uncommitted fix closes nothing"
    monkeypatch.setattr(gate, "_dirty", lambda: "")
    results = iter(["green"])
    assert gate.verify(str(record)) == 1 and record.exists(), "a failure that does not reproduce stays open"
    results = iter(["red", "green"])
    assert gate.verify(str(record)) == 0 and not record.exists()
    assert json.loads((tmp_path / "fixed" / "r.json").read_text(encoding="utf-8"))["fixed_at"] == SHA


def test_forget_needs_a_reason_and_logs_it(gate, tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "LOCAL", str(tmp_path))
    monkeypatch.setattr(gate, "FORGOTTEN_LOG", str(tmp_path / "forgotten.log"))
    record = tmp_path / "r.json"
    record.write_text(json.dumps({"seed": 1, "commit": SHA, "test": "tests/t.py::t"}), encoding="utf-8")
    assert gate.main(["--forget", str(record)]) == 2 and record.exists()
    assert gate.main(["--forget", str(record), "--reason", "the test waited on a fixed sleep"]) == 0
    assert not record.exists()
    line = json.loads((tmp_path / "forgotten.log").read_text(encoding="utf-8"))
    assert line["reason"] == "the test waited on a fixed sleep" and line["record"]["test"] == "tests/t.py::t"


def test_attest_to_stretches_a_recorded_pass_to_ancestors_only(gate, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(gate, "PASSES", str(tmp_path))
    monkeypatch.setattr(gate, "FAILURES", str(tmp_path / "none"))
    monkeypatch.setattr(gate, "_repo", lambda: "o/r")
    monkeypatch.setattr(gate, "_git", lambda *a: a[2].split("^")[0].ljust(40, "0"))
    head = "f" * 40
    monkeypatch.setattr(gate, "_is_ancestor", lambda old, new: new == head and old[0] in "1f")
    assert gate.attest_to(["1"], head) == 2, "no recorded pass for the head"
    (tmp_path / f"{head}.json").write_text(json.dumps({"seed": 9, "passed": 5, "skipped": 1, "minutes": 40}),
                                           encoding="utf-8")
    capsys.readouterr()
    assert gate.main(["--attest-to", "1", "2", "--from", head]) == 2
    assert "gh api" not in capsys.readouterr().out, "a sha off the head's line refuses the whole call"
    assert gate.main(["--attest-to", "1", "--from", head]) == 0
    out = capsys.readouterr().out
    assert f"statuses/{'1'.ljust(40, '0')}" in out
    assert "via ffffffffffff: seed 9: 5 passed, 1 skipped in 40 min" in out, "a pass from one environment still reads"
    two = {"runs": [{"seed": "default", "passed": 5, "skipped": 1, "minutes": 30},
                    {"seed": 9, "passed": 5, "skipped": 1, "minutes": 35}]}
    (tmp_path / f"{head}.json").write_text(json.dumps(two), encoding="utf-8")
    assert gate.main(["--attest-to", "1", "--from", head]) == 0
    assert "via ffffffffffff: default + seed 9: 5 passed, 1 skipped in 65 min" in capsys.readouterr().out


def test_a_failure_record_holds_what_replays_it(gate, tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "FAILURES", str(tmp_path / "failures"))
    env = gate.draw(20261210 * gate.SEED_DIGITS + 5)
    path = gate._record(20261210000005, "abc123", env, "tests/test_x.py::test_y[1/2]", "AssertionError: no")
    record = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    assert record == {"seed": 20261210000005, "commit": "abc123", "env": env, "test": "tests/test_x.py::test_y[1/2]",
                      "error": "AssertionError: no"}
    assert pathlib.Path(path).parent == tmp_path / "failures" and "/" not in pathlib.Path(path).name


@pytest.mark.parametrize("old, new, code, word", [
    ("red", "green", 0, "FIXED"),
    ("green", "not run", 1, "did not reproduce"),
    ("nothing ran", "not run", 1, "did not reproduce"),
    ("red", "red", 1, "not fixed"),
    ("red", "nothing ran", 1, "not fixed"),
])
def test_fixed_only_when_red_at_its_commit_and_green_at_head(gate, old, new, code, word):
    got_code, words = gate.verdict(old, new)
    assert got_code == code and words.startswith(word), words


def test_verify_replays_the_recorded_environment_at_the_commit_then_at_head(gate, tmp_path, monkeypatch):
    env = gate.draw(20261210 * gate.SEED_DIGITS + 9)
    record = tmp_path / "r.json"
    record.write_text(json.dumps({"seed": 1, "commit": "deadbeef", "env": env, "test": "tests/t.py::t", "error": "e"}),
                      encoding="utf-8")
    calls = []
    monkeypatch.setattr(gate, "FIXED", str(tmp_path / "fixed"))
    monkeypatch.setattr(gate, "_git", lambda *a: SHA)
    monkeypatch.setattr(gate, "_dirty", lambda: " M x.py")   # a dirty tree closes nothing, so the record stays for the second call
    monkeypatch.setattr(gate, "_checkout", lambda commit, dest: calls.append(("checkout", commit)))
    results = iter(["red", "green"])
    monkeypatch.setattr(gate, "_replay", lambda where, rec: calls.append(("replay", where == gate.ROOT, rec["env"])) or next(results))
    assert gate.verify(str(record)) == 0
    assert calls == [("checkout", "deadbeef"), ("replay", False, env), ("replay", True, env)]

    calls.clear()
    monkeypatch.setattr(gate, "_replay", lambda where, rec: calls.append(where == gate.ROOT) or "green")
    assert gate.verify(str(record)) == 1
    assert calls == [("checkout", "deadbeef"), False], "a record that does not reproduce is never run at HEAD"


def test_a_satellite_tests_clock_keeps_the_drawn_time_of_day_within_its_days_of_today():
    import datetime

    import browser_env

    now = datetime.datetime(2026, 12, 10, 8, 0, tzinfo=datetime.timezone.utc)
    assert browser_env.near("2027-11-02T03:04:05Z", now) == "2027-01-09T03:04:05Z"
    assert browser_env.near("2025-12-20T23:59:00Z", now) == "2026-11-10T23:59:00Z"
    assert browser_env.near("2026-12-01T12:00:00Z", now) == "2026-12-01T12:00:00Z", "inside the window: untouched"
    s = {"ZIMI_AT_ISO": "2027-11-02T03:04:05Z"}
    assert "2027-11-02" in browser_env.scripts(s)[0] and "2027-11-02" not in browser_env.scripts(s, True)[0]


#: The shims run in node against a stand-in window whose animation frames come on demand.
SHIM_CHECK = r"""
const timers = [], frames = [];
global.window = { requestAnimationFrame: (cb) => { frames.push(cb); return 999; } };
global.setTimeout = (f) => { timers.push(f); };
global.performance = { now: () => 0 };
const tick = () => { while (timers.length) timers.shift()(); while (frames.length) frames.shift()(16); };
eval(process.argv[1]); eval(process.argv[2]);
const out = {}, D = window.Date;
out.call = typeof D(); out.callYear = D().indexOf('2030') >= 0;
out.newYear = new D().getUTCFullYear(); out.given = new D(0).getTime();
out.inst = new D() instanceof Date && new D() instanceof D; out.now = Math.abs(D.now() - Date.parse('2030-01-02T03:04:05Z')) < 60000;
out.utc = D.UTC(2000, 0, 1) === Date.UTC(2000, 0, 1);
class Sub extends D {} ; out.sub = new Sub(5) instanceof Sub && new Sub(5).getTime() === 5;
const ran = [], raf = window.requestAnimationFrame;
const a = raf(() => ran.push('a')), b = raf(() => ran.push('b')), c = raf(() => { ran.push('c'); window.cancelAnimationFrame(d); }),
      d = raf(() => ran.push('d'));
window.cancelAnimationFrame(b);
out.ids = new Set([a, b, c, d]).size === 4;
tick(); out.ran = ran.join('');
const again = []; raf(() => { throw new Error('x'); }); raf(() => again.push(1)); try { tick(); tick(); } catch (e) { again.push('thrown later'); }
out.afterThrow = again.join(',');
console.log(JSON.stringify(out));
"""


def test_the_clock_and_frame_shims_behave_as_the_browsers_own():
    """`Date()` without new returns a string, statics and subclasses still work; each frame request has its own
    id, cancelAnimationFrame takes back exactly that one (even inside the running batch), and a callback that
    throws does not drop the rest."""
    import shutil
    import subprocess

    import browser_env

    node = shutil.which("node")
    if not node:
        pytest.skip("platform: node is not installed here")
    s = {"ZIMI_AT_ISO": "2030-01-02T03:04:05Z", "ZIMI_SPARSE_RAF_MS": "500"}
    clock, frames = browser_env.scripts(s)
    done = subprocess.run([node, "-e", SHIM_CHECK, clock, frames], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    assert got == {"call": "string", "callYear": True, "newYear": 2030, "given": 0, "inst": True, "now": True,
                   "utc": True, "sub": True, "ids": True, "ran": "ac", "afterThrow": "1,thrown later"}, got
