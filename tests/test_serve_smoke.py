"""End-to-end smoke test: launch the server as a subprocess, wait for the
READY <port> line, hit a few endpoints, shut down.

This is the same contract the desktop-release CI workflow uses — by running
it as a regular pytest, we catch a missing READY emit (or a crash on cold
boot) on the PR rather than during the post-merge release pipeline.

The previous failure mode (caught against v1.6.4): server printed
"ZIM Reader API starting on port 0" but never emitted READY, so the
release smoke test timed out at 30s and no DMG/AppImage/Snap got attached
to the draft. Now this test fails loudly on the PR before merge.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

import pytest
from tests.kit_serve_smoke import REPO_ROOT, _wait_for_ready  # noqa: E402,F401





@pytest.fixture
def serve_subprocess(request):
    """Start `python -m zimi serve --port 0` with an empty ZIM dir, yield
    (port, log_path), and clean up on teardown. Indirect parametrization
    passes extra environment."""
    tmp_zim_dir = tempfile.mkdtemp(prefix="zimi-smoke-zims-")
    tmp_data_dir = tempfile.mkdtemp(prefix="zimi-smoke-data-")
    log_fd, log_path = tempfile.mkstemp(prefix="zimi-smoke-log-")
    os.close(log_fd)

    env = os.environ.copy()
    env["ZIM_DIR"] = tmp_zim_dir
    env["ZIMI_DATA_DIR"] = tmp_data_dir
    # Disable optional features that would pull network calls in CI.
    env["ZIMI_AUTO_UPDATE"] = "0"
    env["ZIMI_TORRENT"] = "0"
    env["ZIMI_PEER_DISCOVERY"] = "0"
    # PYTHONUNBUFFERED ensures the READY print isn't held in stdio buffers
    # — without flush=True or this env var, CI runners can stall.
    env["PYTHONUNBUFFERED"] = "1"
    env.update(getattr(request, "param", None) or {})

    with open(log_path, "w") as log_f:
        proc = subprocess.Popen(
            [sys.executable, "-m", "zimi", "serve", "--port", "0"],
            cwd=REPO_ROOT,
            env=env,
            stdout=log_f,
            stderr=subprocess.STDOUT,
        )

    try:
        port = _wait_for_ready(proc, log_path)
        yield port, log_path
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2)
        for p in (tmp_zim_dir, tmp_data_dir):
            shutil.rmtree(p, ignore_errors=True)
        try:
            os.remove(log_path)
        except OSError:
            pass


def _http_get_json(url: str, timeout: float = 5.0):
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def _http_status(url: str, timeout: float = 5.0) -> int:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code


def test_serve_emits_ready_with_port(serve_subprocess):
    """READY <port> must be printed to stdout once the server has bound a
    port. CI smoke + the desktop launcher both depend on this contract."""
    port, _log = serve_subprocess
    assert 1 <= port <= 65535


def test_serve_health_endpoint_responds(serve_subprocess):
    port, _ = serve_subprocess
    data = _http_get_json(f"http://127.0.0.1:{port}/health")
    assert data["status"] == "ok"
    assert "version" in data
    assert isinstance(data.get("zim_count"), int)


def test_serve_list_endpoint_responds(serve_subprocess):
    """Empty ZIM dir → empty list, but the endpoint must still 200."""
    port, _ = serve_subprocess
    data = _http_get_json(f"http://127.0.0.1:{port}/list")
    assert isinstance(data, list)


def test_serve_search_endpoint_responds(serve_subprocess):
    port, _ = serve_subprocess
    data = _http_get_json(f"http://127.0.0.1:{port}/search?q=test&limit=1&fast=1")
    assert "results" in data
    assert "total" in data


def _http_get_text(url: str, timeout: float = 5.0) -> str:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return resp.read().decode()


def test_sw_cache_version_matches_health_asset_version(serve_subprocess):
    """The service worker's CACHE_VERSION must equal /health's asset_version,
    and be content-hashed (not just the release string). This is what makes a
    same-version deploy bust the SW cache instead of serving stale JS."""
    port, _ = serve_subprocess
    health = _http_get_json(f"http://127.0.0.1:{port}/health")
    asset_version = health["asset_version"]
    # version + an 8-char content hash, e.g. zimi-v1.7.2-78bfc872
    assert asset_version.startswith(f"zimi-v{health['version']}-")
    assert len(asset_version.rsplit("-", 1)[1]) == 8

    sw = _http_get_text(f"http://127.0.0.1:{port}/static/sw.js")
    assert f"const CACHE_VERSION = '{asset_version}'" in sw


def test_serve_web_ui_responds(serve_subprocess):
    """The `/` SPA shell must serve a 200, otherwise users see a blank screen."""
    port, _ = serve_subprocess
    assert _http_status(f"http://127.0.0.1:{port}/") == 200


def test_sw_asset_version_is_content_hashed():
    """sw.js must advertise the content-hashed asset version, not a bare
    release string — otherwise same-version deploys never bust the SW cache
    (the hardcoded constant also once silently disabled the PWA for a
    release cycle). The on-disk source keeps the 'zimi-vdev' placeholder;
    the server substitutes the real token at serve time."""
    import zimi.http as h
    import zimi.server as srv

    token = h._asset_version()
    # zimi-v<version>-<8-char content hash>
    assert token.startswith(f"zimi-v{srv.ZIMI_VERSION}-")
    digest = token.rsplit("-", 1)[1]
    assert len(digest) == 8 and digest != "dev"

    # The unsubstituted on-disk placeholder must never reach a client.
    src = open("zimi/static/sw.js", encoding="utf-8").read()
    assert "zimi-vdev" in src  # placeholder present in source
    assert token not in src  # real token only injected at serve time


def test_serve_survives_a_console_that_cannot_encode_its_own_banner():
    """A boot banner must never be able to kill the server.

    Windows redirects stdout at the locale encoding, cp1252, which has no box
    drawing characters — and 1.9.0's first-run security banner (the setup key
    from GHSA-5mw2-53vv-9pw6) is drawn in them. So on Windows the very first
    `zimi serve > log.txt`, the run where no password is set yet, died with
    UnicodeEncodeError before READY. The whole Windows suite had never run, so
    nothing said so.

    PYTHONIOENCODING reproduces it on any platform: this test fails on Linux
    and macOS too when the fix is reverted, which is the point. A crash that
    only one runner can see is a crash nobody sees."""
    tmp_zim_dir = tempfile.mkdtemp(prefix="zimi-cp1252-zims-")
    tmp_data_dir = tempfile.mkdtemp(prefix="zimi-cp1252-data-")
    log_fd, log_path = tempfile.mkstemp(prefix="zimi-cp1252-log-")
    os.close(log_fd)

    env = os.environ.copy()
    env["ZIM_DIR"] = tmp_zim_dir
    env["ZIMI_DATA_DIR"] = tmp_data_dir
    env["ZIMI_AUTO_UPDATE"] = "0"
    env["ZIMI_TORRENT"] = "0"
    env["ZIMI_PEER_DISCOVERY"] = "0"
    env["PYTHONUNBUFFERED"] = "1"
    # The whole point: a stdout that cannot represent the banner.
    env["PYTHONIOENCODING"] = "cp1252"

    with open(log_path, "w") as log_f:
        proc = subprocess.Popen(
            [sys.executable, "-m", "zimi", "serve", "--port", "0"],
            cwd=REPO_ROOT,
            env=env,
            stdout=log_f,
            stderr=subprocess.STDOUT,
        )
    try:
        port = _wait_for_ready(proc, log_path)
        assert port > 0
        with open(log_path, "rb") as f:
            out = f.read().decode("utf-8", errors="replace")
        assert "UnicodeEncodeError" not in out
        # The setup key is the reason the banner exists; it is ASCII, so it
        # has to survive an encoding this narrow intact.
        assert "SETUP KEY:" in out
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2)
        for path in (tmp_zim_dir, tmp_data_dir):
            shutil.rmtree(path, ignore_errors=True)
        try:
            os.unlink(log_path)
        except OSError:
            pass


def test_health_counts_the_servers_zims_not_the_callers(tmp_path, monkeypatch):
    """/health is unauthenticated monitoring, so it must state a fact about the
    SERVER.

    get_zim_files() filters by the caller's allowlist, which is correct for
    every read path and wrong here. /health used it, so from 1.8.0 onward an
    anonymous health check against an instance that restricts anonymous access
    reported zim_count 0 while the library served dozens. Nothing noticed for
    three releases, because the endpoint kept answering 200."""
    import zimi.server as server

    monkeypatch.setattr(
        server, "_zim_files_cache", {"alpha": "/z/alpha.zim", "beta": "/z/beta.zim"}
    )
    # A caller who may see nothing at all.
    monkeypatch.setattr(server, "current_allow", lambda: set())
    assert server.get_zim_files() == {}, "the allowlist filter still applies to reads"
    assert server.server_zim_count() == 2, "the server's own count ignores the caller"

    # And a caller allowed one of them still does not change the server fact.
    monkeypatch.setattr(server, "current_allow", lambda: {"alpha"})
    assert len(server.get_zim_files()) == 1
    assert server.server_zim_count() == 2


@pytest.mark.parametrize("serve_subprocess", [{"ZIMI_MANAGE_EXTERNAL": "0"}], indirect=True)
def test_zimi_manage_external_says_it_is_deprecated(serve_subprocess):
    """The page stopped asking whether settings stay inside the network (a
    reverse proxy hides where a visitor is); the variable still applies, and
    whoever set it is told at startup to keep /manage/ off at their proxy."""
    _port, log_path = serve_subprocess
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with open(log_path, encoding="utf-8", errors="replace") as f:
            if "ZIMI_MANAGE_EXTERNAL (manage_external) is deprecated" in f.read():
                return
        time.sleep(0.2)
    pytest.fail("no deprecation warning for ZIMI_MANAGE_EXTERNAL")


# ---- from test_serve_daemon.py ----
# `zimi serve -d` (#137): the server goes to the background with its pid and log beside its data, and the command returns.
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.mark.skipif(not hasattr(os, "fork"), reason="-d is POSIX only")
def test_serve_d_detaches_and_leaves_a_pid_and_a_log(tmp_path):
    data, zims, port = tmp_path / "data", tmp_path / "zims", _free_port()
    zims.mkdir()
    env = dict(os.environ, ZIMI_TORRENT="0", ZIMI_OFFLINE="1", ZIMI_BUILTIN_ZIMS="0", PYTHONPATH=ROOT)
    started = time.monotonic()
    out = subprocess.run(
        [sys.executable, "-m", "zimi", "serve", "-d", "--host", "127.0.0.1", "--port", str(port),
         "--zim-dir", str(zims), "--data-dir", str(data)],
        env=env, capture_output=True, text=True, timeout=60, cwd=ROOT,
    )
    assert out.returncode == 0, out.stderr
    assert time.monotonic() - started < 30, "the command returns, the server stays"
    pid_path = data / "zimi.pid"
    assert pid_path.exists(), out.stdout
    pid = int(pid_path.read_text(encoding="utf-8"))
    try:
        assert "running in the background" in out.stdout, out.stdout
        health = None
        for _ in range(100):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                    health = json.load(r)
                break
            except OSError:
                time.sleep(0.3)
        assert health is not None, (data / "zimi.log").read_text(encoding="utf-8") if (data / "zimi.log").exists() else "no log"
        assert (data / "zimi.log").exists()
        # A second start while it runs says so and leaves the running one alone.
        again = subprocess.run(
            [sys.executable, "-m", "zimi", "serve", "-d", "--host", "127.0.0.1", "--port", str(port),
             "--zim-dir", str(zims), "--data-dir", str(data)],
            env=env, capture_output=True, text=True, timeout=60, cwd=ROOT,
        )
        assert again.returncode != 0 and "already running" in again.stderr, (again.stdout, again.stderr)
        assert int(pid_path.read_text(encoding="utf-8")) == pid
    finally:
        os.kill(pid, signal.SIGTERM)
        for _ in range(50):
            try:
                os.kill(pid, 0)
                time.sleep(0.1)
            except OSError:
                break
    time.sleep(0.5)
    assert not pid_path.exists(), "a stopped server takes its pid file with it"


@pytest.mark.skipif(not hasattr(os, "fork"), reason="-d is POSIX only")
def test_serve_d_with_relative_folders_keeps_them_where_they_were_given(tmp_path):
    """`zimi serve -d --zim-dir zims --data-dir data` from a folder (a USB disk): the pid and log land in that folder's
    data, and the server reads that folder's zims (it used to move to / first, so relative paths pointed there)."""
    (tmp_path / "zims").mkdir()
    port = _free_port()
    env = dict(os.environ, ZIMI_TORRENT="0", ZIMI_OFFLINE="1", ZIMI_BUILTIN_ZIMS="0", PYTHONPATH=ROOT)
    out = subprocess.run(
        [sys.executable, "-m", "zimi", "serve", "-d", "--host", "127.0.0.1", "--port", str(port),
         "--zim-dir", "zims", "--data-dir", "data"],
        env=env, capture_output=True, text=True, timeout=60, cwd=str(tmp_path),
    )
    assert out.returncode == 0, out.stderr
    pid_path = tmp_path / "data" / "zimi.pid"
    for _ in range(50):
        if pid_path.exists():
            break
        time.sleep(0.1)
    assert pid_path.exists(), (out.stdout, out.stderr)
    pid = int(pid_path.read_text(encoding="utf-8"))
    try:
        health = None
        for _ in range(100):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                    health = json.load(r)
                break
            except OSError:
                time.sleep(0.3)
        assert health is not None, (tmp_path / "data" / "zimi.log").read_text(encoding="utf-8")
        assert (tmp_path / "data" / "zimi.log").exists()
    finally:
        os.kill(pid, signal.SIGTERM)
