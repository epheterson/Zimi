"""Shared by the modules that build on create routes: what they take from it lives here, so no test module imports another."""

import os
import sys
import time
from urllib.parse import urlparse
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import zimi.manage as manage  # noqa: E402
import zimi.server as server  # noqa: E402


class _Handler:
    """Minimal ZimHandler stand-in: privacy + captured JSON response."""

    def __init__(self, private=True, headers=None):
        self.status = None
        # A dict from the start, not None: every assertion below reads it as
        # one, and a route that answered nothing should fail on a missing key
        # rather than on the shape of the recorder.
        self.body: dict = {}
        self.headers = headers or {}
        self._private = private

    def _json(self, status, body):
        self.status = status
        self.body = body

    def _is_private_client(self):
        return self._private


def _post(path, data, private=True):
    h = _Handler(private=private)
    manage.handle_manage_post(h, urlparse(path), data)
    return h


def _get(path, private=True, params=None):
    """``params`` is written here as plain strings and wrapped the way
    ``urllib.parse.parse_qs`` delivers a real query string. The route reads
    ``params[key][0]``, so a bare string would hand it the first CHARACTER —
    a cursor of "10" would arrive as 1 and quietly replay nine events."""
    h = _Handler(private=private)
    query = {
        key: (value if isinstance(value, list) else [value])
        for key, value in (params or {}).items()
    }
    manage.handle_manage_get(h, urlparse(path), query)
    return h


# A deadline, not a poll count. 400 polls at 10ms looks like four seconds and
# is not: each turn of the loop also makes an HTTP request, so the real ceiling
# is however fast the runner happens to be. On a contended macOS runner the
# 550-line buffer test ran out of turns and failed as "job never finished" —
# the same commit passed on the next run, which is the signature of a limit
# that measures the machine rather than the job.
#
# Time-based instead, and generous: a passing test still returns the moment the
# job is done, so the only thing that waits 30 seconds is a job that genuinely
# hung, which is worth 30 seconds to report honestly.
_WAIT_DONE_SECONDS = 30


def _wait_done(timeout=_WAIT_DONE_SECONDS):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = _get("/manage/create/status").body
        if body.get("done") or not body.get("active"):
            return body
        time.sleep(0.01)
    raise AssertionError(f"creation job never finished within {timeout}s")


@pytest.fixture(autouse=True)
def clean_job(tmp_path, monkeypatch):
    """Every test starts with no job, no queue and an empty journal, and leaves
    none behind. The journal is redirected into the test's own tmp dir: it is
    the one piece of job state that outlives the process, and a test suite that
    wrote it to the real data dir would be scribbling on a running server's."""
    monkeypatch.setattr(server, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "data").mkdir()
    manage._create_job = None
    manage._create_queue.clear()
    manage._create_journal = None
    yield
    manage._create_queue.clear()
    job = manage._create_job
    if job is not None and not job.done:
        job.cancel_requested = True
        for _ in range(200):
            if job.done:
                break
            time.sleep(0.01)
    manage._create_job = None
    manage._create_journal = None


@pytest.fixture
def stub_engine(monkeypatch):
    """Replace the engine dispatch with something scriptable. Returns a dict
    the test fills in: ``lines`` to emit, ``result`` to return, ``raise_``."""
    script = {"lines": [], "result": {"path": "/zims/made.zim", "registered": True}}

    def fake_run(job, opts):
        script["opts"] = opts
        for line in script["lines"]:
            job.note(line)
            time.sleep(0.005)
        if script.get("raise_"):
            raise script["raise_"]
        return script["result"]

    monkeypatch.setattr(manage, "_create_run", fake_run)
    return script
