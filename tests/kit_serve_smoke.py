"""Shared by the modules that build on serve smoke: what they take from it lives here, so no test module imports another."""

import os
import re
import subprocess
import time
import pytest
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
READY_RE = re.compile(rb"^READY (\d+)\s*$", re.MULTILINE)
READY_TIMEOUT_SEC = 30


def _wait_for_ready(proc: subprocess.Popen, log_path: str) -> int:
    """Poll the server's stdout file for `READY <port>`. Return the port
    or raise pytest.fail() with the captured stdout for debugging."""
    deadline = time.time() + READY_TIMEOUT_SEC
    while time.time() < deadline:
        if proc.poll() is not None:
            with open(log_path, "rb") as f:
                output = f.read().decode(errors="replace")
            pytest.fail(
                f"server exited early with code {proc.returncode}\n--- output ---\n{output}"
            )
        try:
            with open(log_path, "rb") as f:
                contents = f.read()
        except OSError:
            time.sleep(0.2)
            continue
        m = READY_RE.search(contents)
        if m:
            return int(m.group(1))
        time.sleep(0.2)
    proc.kill()
    with open(log_path, "rb") as f:
        output = f.read().decode(errors="replace")
    pytest.fail(
        f"server did not emit `READY <port>` within {READY_TIMEOUT_SEC}s\n"
        f"--- output ---\n{output}"
    )
