"""Shared by the modules that build on capture defaults: what they take from it lives here, so no test module imports another."""

import json
import os
import subprocess
import sys
import pytest
pytest.importorskip("libzim.writer")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import zimi.server as _srv  # noqa: E402
from tests.kit_creator_site import (  # noqa: E402,F401
    AGENTS,
    BASE,
    REPO_ROOT,
    REQUESTS,
    _clean,
    fixture_server,
    zimit_docker,
)


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    path = tmp_path / "data"
    path.mkdir(exist_ok=True)
    monkeypatch.setattr(_srv, "ZIMI_DATA_DIR", str(path))
    return path


def _store(data_dir, **values):
    (data_dir / "create_defaults.json").write_text(json.dumps(values), encoding="utf-8")


def _cli(tmp_path, *args, extra_env=None, offline=False, out="x.zim"):
    env = {
        **os.environ,
        "ZIMI_TORRENT": "0",
        "ZIMI_DATA_DIR": str(tmp_path / "cli-data"),
        **(extra_env or {}),
    }
    if offline:
        env["ZIMI_OFFLINE"] = "1"
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "zimi",
            "create",
            *args,
            "--out",
            str(tmp_path / out),
        ],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=180,
        env=env,
    )
