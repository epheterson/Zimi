"""scripts/local_gate.py: a seed stands for one environment, a failure becomes a record, and a record is verified
fixed only when it was red at its commit and is green at HEAD."""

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
    seen = {name: set() for name in ("ZIMI_CPU_THROTTLE", "ZIMI_SPARSE_RAF_MS", "ZIMI_VIEWPORT", "ZIMI_DPR")}
    hours = set()
    for k in range(400):
        env = gate.draw(20261210 * gate.SEED_DIGITS + k)
        for name in seen:
            seen[name].add(env[name])
        hours.add(env["ZIMI_AT_ISO"][11:13])
    assert seen["ZIMI_CPU_THROTTLE"] == {str(r) for r in gate.CPU_RATES}
    assert seen["ZIMI_SPARSE_RAF_MS"] == {str(m) for m in gate.SPARSE_RAF_MS}
    assert seen["ZIMI_VIEWPORT"] == set(gate.SCREENS)
    assert seen["ZIMI_DPR"] == {str(d) for d in gate.DPRS}
    assert len(hours) == 24, "every hour of the day comes up"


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
    """gate() with git, pytest and collection stood in for: returns (exit code, printed text)."""
    for name in ("FAILURES", "FIXED", "PASSES"):
        monkeypatch.setattr(gate, name, str(tmp_path / name.lower()))
    monkeypatch.setattr(gate, "_git", lambda *a: SHA)
    monkeypatch.setattr(gate, "_dirty", lambda: "")
    monkeypatch.setattr(gate, "_repo", lambda: "o/r")
    monkeypatch.setattr(gate, "_pytest", lambda *a, **k: 0)
    monkeypatch.setattr(gate, "_is_ancestor", lambda old, new: old == SHA)

    def go(capsys, test=None, extra=(), collected=3, results=(3, [], [])):
        monkeypatch.setattr(gate, "_collected", lambda env: collected)
        monkeypatch.setattr(gate, "_results", lambda junit: results)
        code = gate.gate(7, test, list(extra))
        return code, capsys.readouterr().out

    return go


def test_a_full_pass_prints_the_attest_command_and_records_the_pass(gate, run, capsys, tmp_path):
    code, out = run(capsys)
    assert code == 0 and f"gh api repos/o/r/statuses/{SHA}" in out and "seed 7: 3 passed, 0 skipped" in out
    assert json.loads((tmp_path / "passes" / f"{SHA}.json").read_text(encoding="utf-8"))["passed"] == 3


@pytest.mark.parametrize("kwargs", [
    {"test": "tests/t.py::t"},
    {"extra": ["-k", "drive"]},
    {"results": (1, [(f"t::{i}", "playwright + chromium are not usable here") for i in range(2)], [])},
    {"results": (2, [("t::d", "the vehicle is off the picture")], [])},
    {"collected": 5},
    {"results": (2, [], [("t::x", "AssertionError")])},
])
def test_a_partial_hollow_or_failed_run_never_prints_the_attest_command(gate, run, capsys, kwargs):
    code, out = run(capsys, **kwargs)
    assert "gh api" not in out, out
    if not kwargs.get("test") and not kwargs.get("extra"):
        assert code != 0, out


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
    code, out = run(capsys, results=(2, [], [("tests/t.py::x", "AssertionError")]))
    assert code == 2 and "gh api" not in out and "nothing to attest" in out, out
    record = json.loads((tmp_path / "failures" / "tests_t.py_x.json").read_text(encoding="utf-8"))
    assert record["commit"] == SHA and record["dirty"] is True and record["seed"] == 7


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
    assert "via ffffffffffff: seed 9, 5 passed, 1 skipped in 40 min" in out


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
