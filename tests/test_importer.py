"""`zimi import <archive>` — the warc2zim sidecar contract.

Everything subprocess-shaped is mocked at the module seams
(``_run_stream`` / ``_run_capture`` / ``_probe_python``): no real venvs,
no pip installs, no network. What IS real: path resolution, the marker
protocol, staging + atomic finish, non-clobber naming, and the CLI wiring
(one end-to-end ``--status`` subprocess, which never touches the network).
"""

import argparse
import json
import os
import subprocess
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

import zimi.importer as importer  # noqa: E402
import zimi.server as _srv  # noqa: E402


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    d = tmp_path / "data"
    d.mkdir()
    monkeypatch.setattr(_srv, "ZIMI_DATA_DIR", str(d))
    monkeypatch.delenv("ZIMI_OFFLINE", raising=False)
    return d


def _args(**kw):
    base = dict(
        file=None,
        name=None,
        title=None,
        description=None,
        out=None,
        status=False,
        setup=False,
    )
    base.update(kw)
    return argparse.Namespace(**base)


def _fake_sidecar(data_dir):
    """A pre-seeded sidecar: console script + install marker, no real venv."""
    venv = str(data_dir / "tools" / "warc2zim")
    exe = importer._venv_bin(venv, "warc2zim")
    os.makedirs(os.path.dirname(exe))
    with open(exe, "w") as f:
        f.write("#!/bin/sh\n")
    open(importer._venv_bin(venv, "python"), "w").close()
    with open(os.path.join(venv, ".zimi-sidecar.json"), "w") as f:
        json.dump({"warc2zim": "2.3.1", "python": "3.14"}, f)
    return venv, exe


def _fake_convert_ok(payload=b"ZIM\x04fake"):
    """A _run_stream stand-in that behaves like a successful warc2zim run:
    writes the staged ZIM exactly where --output/--zim-file point."""

    def run(cmd, sink):
        outdir = cmd[cmd.index("--output") + 1]
        zim_file = cmd[cmd.index("--zim-file") + 1]
        with open(os.path.join(outdir, zim_file), "wb") as f:
            f.write(payload)
        sink("[INFO] converting")
        return 0

    return run


# ── sidecar status ──────────────────────────────────────────────────────────


def test_status_reports_absent_with_preseed_pointer(data_dir, capsys):
    st = importer.sidecar_status()
    assert st["installed"] is False and st["version"] is None
    importer.cli_import(_args(status=True))
    out = capsys.readouterr().out
    assert "not installed" in out
    assert str(data_dir) in out
    assert "--setup" in out  # the pre-seed story is spelled out


def test_status_reports_version_when_installed(data_dir, monkeypatch, capsys):
    _fake_sidecar(data_dir)
    monkeypatch.setattr(
        importer, "_run_capture", lambda cmd, timeout=60: (0, "warc2zim 2.3.1")
    )
    st = importer.sidecar_status()
    assert st["installed"] is True
    assert st["version"] == "2.3.1"
    assert st["python"] == "3.14"
    importer.cli_import(_args(status=True))
    out = capsys.readouterr().out
    assert "installed" in out and "2.3.1" in out


def test_status_falls_back_to_marker_version(data_dir, monkeypatch):
    _fake_sidecar(data_dir)
    monkeypatch.setattr(importer, "_run_capture", lambda cmd, timeout=60: (1, ""))
    assert importer.sidecar_status()["version"] == "2.3.1"


def test_partial_install_reads_as_not_installed(data_dir):
    venv = str(data_dir / "tools" / "warc2zim")
    exe = importer._venv_bin(venv, "warc2zim")
    os.makedirs(os.path.dirname(exe))
    open(exe, "w").close()  # script present, marker missing → half-install
    assert importer.sidecar_status()["installed"] is False


@pytest.mark.skipif(os.name == "nt", reason="a venv's python is a symlink on POSIX")
def test_a_sidecar_whose_python_is_gone_reads_as_not_installed(data_dir, tmp_path):
    """A container replaced on update loses the Python uv fetched into its home; the venv in the data folder
    survives with its python link dangling, and running warc2zim fails with "No such file or directory"."""
    venv, _exe = _fake_sidecar(data_dir)
    py = importer._venv_bin(venv, "python")
    os.remove(py)
    os.symlink(str(tmp_path / "gone" / "python3.14"), py)
    assert importer.sidecar_status()["installed"] is False


def test_uv_keeps_the_python_it_fetches_in_the_data_folder(data_dir):
    venv = importer.sidecar_dir()
    envs = []

    def run(cmd, sink, env=None):
        envs.append(env)
        return 0

    importer.build_venv(venv, "3.14", ["warc2zim"], venv + "/never", lambda _l: None, run=run, uv="/x/uv")
    want = os.path.join(os.path.dirname(venv), importer.UV_PYTHON_DIRNAME)
    assert [e["UV_PYTHON_INSTALL_DIR"] for e in envs] == [want, want]
    assert want.startswith(str(data_dir))
    # uv's cache is not left to a home a container may not let it write (Docker's is /), and goes with the build.
    caches = {e["UV_CACHE_DIR"] for e in envs}
    assert len(caches) == 1 and not os.path.exists(caches.pop())


# ── venv management ─────────────────────────────────────────────────────────


def test_offline_refuses_venv_creation_with_preseed_story(data_dir, monkeypatch):
    monkeypatch.setenv("ZIMI_OFFLINE", "1")
    with pytest.raises(importer.CreateError) as ei:
        importer.ensure_sidecar()
    msg = str(ei.value)
    assert "ZIMI_OFFLINE" in msg
    assert "zimi import --setup" in msg  # how to pre-seed
    assert "pip install warc2zim" in msg  # the manual path too


def test_no_suitable_python_names_the_requirement(data_dir, monkeypatch):
    monkeypatch.setattr(importer, "_probe_python", lambda cand: (3, 12))
    with pytest.raises(importer.CreateError, match=r">=3\.14,<3\.15"):
        importer.ensure_sidecar()


def test_venv_creation_sequence_and_marker(data_dir, monkeypatch):
    venv = importer.sidecar_dir()
    calls = []

    def fake_probe(cand):
        return (3, 14) if cand == "python3.14" else (3, 12)

    def fake_stream(cmd, sink):
        calls.append(list(cmd))
        if cmd[1:3] == ["-m", "venv"]:
            py = importer._venv_bin(venv, "python")
            os.makedirs(os.path.dirname(py), exist_ok=True)
            open(py, "w").close()
        elif "install" in cmd:
            open(importer._venv_bin(venv, "warc2zim"), "w").close()
        return 0

    monkeypatch.setattr(importer, "_probe_python", fake_probe)
    monkeypatch.setattr(importer, "_run_stream", fake_stream)
    monkeypatch.setattr(
        importer, "_run_capture", lambda cmd, timeout=60: (0, "warc2zim 2.3.1")
    )
    exe = importer.ensure_sidecar()
    assert exe == importer._venv_bin(venv, "warc2zim")
    # Contract: venv with the 3.14 interpreter, then pip install warc2zim
    # THROUGH the venv's own python.
    assert calls[0] == ["python3.14", "-m", "venv", venv]
    assert calls[1][0] == importer._venv_bin(venv, "python")
    assert calls[1][1:4] == ["-m", "pip", "install"]
    assert "warc2zim" in calls[1]
    with open(os.path.join(venv, ".zimi-sidecar.json")) as f:
        marker = json.load(f)
    assert marker["warc2zim"] == "2.3.1"
    assert marker["python"] == "3.14"
    # The marker also records whether zimscraperlib's srcset splitter needed
    # Zimi's patch, so an operator can tell what their sidecar is running.
    # "not found" here because these tests never build a real venv.
    assert marker["srcset_patch"] in {"applied", "not needed", "not found"}
    # Second call is a no-op: already installed.
    calls.clear()
    assert importer.ensure_sidecar() == exe
    assert calls == []


def test_install_failure_leaves_nothing_behind(data_dir, monkeypatch):
    venv = importer.sidecar_dir()

    def fake_stream(cmd, sink):
        if cmd[1:3] == ["-m", "venv"]:
            py = importer._venv_bin(venv, "python")
            os.makedirs(os.path.dirname(py), exist_ok=True)
            open(py, "w").close()
            return 0
        return 1  # pip fails

    monkeypatch.setattr(importer, "_probe_python", lambda cand: (3, 14))
    monkeypatch.setattr(importer, "_run_stream", fake_stream)
    with pytest.raises(importer.CreateError, match="install failed"):
        importer.ensure_sidecar()
    assert not os.path.exists(venv)


# ── the import itself ───────────────────────────────────────────────────────


def test_import_subprocess_contract(data_dir, tmp_path, monkeypatch):
    _venv, exe = _fake_sidecar(data_dir)
    archive = tmp_path / "My Crawl.wacz"
    archive.write_bytes(b"PK fake wacz")
    seen = {}

    def fake_stream(cmd, sink):
        seen["cmd"] = list(cmd)
        return _fake_convert_ok()(cmd, sink)

    registered = []
    monkeypatch.setattr(importer, "_run_stream", fake_stream)
    monkeypatch.setattr(
        importer, "_try_register", lambda p: registered.append(p) or True
    )
    info = importer.import_archive(
        str(archive),
        title="My Crawl",
        description="a crawl",
        out_dir=str(tmp_path / "zims"),
        register=True,
    )
    cmd = seen["cmd"]
    assert cmd[0] == exe and cmd[1] == str(archive)
    assert cmd[cmd.index("--name") + 1] == "My_Crawl"
    assert cmd[cmd.index("--title") + 1] == "My Crawl"
    assert cmd[cmd.index("--description") + 1] == "a crawl"
    assert info["path"] == str(tmp_path / "zims" / "My_Crawl.zim")
    with open(info["path"], "rb") as f:
        assert f.read() == b"ZIM\x04fake"
    assert info["registered"] is True and registered == [info["path"]]
    # Staging is gone; only the finished ZIM remains.
    assert sorted(os.listdir(tmp_path / "zims")) == ["My_Crawl.zim"]


def _import_recording_cmd(data_dir, tmp_path, monkeypatch, help_text):
    """Run an import against a warc2zim whose --help says ``help_text``, and
    return the argv it was invoked with."""
    _fake_sidecar(data_dir)
    archive = tmp_path / "site.warc"
    archive.write_bytes(b"WARC/1.1")
    seen = {}

    def fake_stream(cmd, sink):
        seen["cmd"] = list(cmd)
        return _fake_convert_ok()(cmd, sink)

    monkeypatch.setattr(
        importer, "_run_capture", lambda cmd, timeout=60: (0, help_text)
    )
    monkeypatch.setattr(importer, "_run_stream", fake_stream)
    importer.import_archive(str(archive), out_dir=str(tmp_path / "zims"))
    return seen["cmd"]


def test_import_stamps_zimi_into_the_scraper_string(data_dir, tmp_path, monkeypatch):
    # warc2zim writes the ZIM, so Zimi cannot add metadata of its own — the
    # Scraper suffix is the one field it can reach, and it asks for it by name.
    cmd = _import_recording_cmd(
        data_dir, tmp_path, monkeypatch, "usage: warc2zim\n  --scraper-suffix TEXT\n"
    )
    assert cmd[cmd.index("--scraper-suffix") + 1] == f"Zimi {_srv.ZIMI_VERSION}"


def test_import_survives_a_warc2zim_without_the_flag(data_dir, tmp_path, monkeypatch):
    # The sidecar is whatever pip had the day it was built. An older one loses
    # the stamp; it must not lose the import.
    cmd = _import_recording_cmd(
        data_dir, tmp_path, monkeypatch, "usage: warc2zim\n  --title TEXT\n"
    )
    assert "--scraper-suffix" not in cmd


def test_import_output_does_not_clobber(data_dir, tmp_path, monkeypatch):
    _fake_sidecar(data_dir)
    archive = tmp_path / "site.warc"
    archive.write_bytes(b"WARC/1.1")
    monkeypatch.setattr(importer, "_run_stream", _fake_convert_ok())
    first = importer.import_archive(str(archive), out_dir=str(tmp_path / "zims"))
    second = importer.import_archive(str(archive), out_dir=str(tmp_path / "zims"))
    assert first["path"].endswith("site.zim")
    assert second["path"].endswith("site-2.zim")


def test_offline_import_runs_with_preseeded_sidecar(data_dir, tmp_path, monkeypatch):
    # Once the sidecar exists, conversion is fully local — ZIMI_OFFLINE
    # must NOT block it.
    monkeypatch.setenv("ZIMI_OFFLINE", "1")
    _fake_sidecar(data_dir)
    archive = tmp_path / "site.warc.gz"
    archive.write_bytes(b"WARC fake")
    monkeypatch.setattr(importer, "_run_stream", _fake_convert_ok())
    info = importer.import_archive(str(archive), out_dir=str(tmp_path / "zims"))
    assert os.path.exists(info["path"])
    assert info["name"] == "site"  # .warc.gz stripped as one extension


def test_warc2zim_failure_cleans_staging(data_dir, tmp_path, monkeypatch):
    _fake_sidecar(data_dir)
    archive = tmp_path / "bad.warc"
    archive.write_bytes(b"WARC")
    monkeypatch.setattr(importer, "_run_stream", lambda cmd, sink: 1)
    with pytest.raises(importer.CreateError, match="exit 1"):
        importer.import_archive(str(archive), out_dir=str(tmp_path / "zims"))
    assert os.listdir(tmp_path / "zims") == []  # no ZIM, no staging leftovers


def test_rejects_non_archive_and_missing_file(data_dir, tmp_path):
    txt = tmp_path / "notes.txt"
    txt.write_text("not an archive", encoding="utf-8")
    with pytest.raises(importer.CreateError, match=r"\.warc"):
        importer.import_archive(str(txt))
    with pytest.raises(importer.CreateError, match="not found"):
        importer.import_archive(str(tmp_path / "gone.wacz"))


# ── CLI ─────────────────────────────────────────────────────────────────────


def test_cli_no_file_exits_2(data_dir, capsys):
    with pytest.raises(SystemExit) as ei:
        importer.cli_import(_args())
    assert ei.value.code == 2
    assert "nothing to import" in capsys.readouterr().err


def test_cli_offline_import_exits_2_with_preseed(
    data_dir, tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("ZIMI_OFFLINE", "1")
    archive = tmp_path / "a.warc"
    archive.write_bytes(b"WARC")
    with pytest.raises(SystemExit) as ei:
        importer.cli_import(_args(file=str(archive)))
    assert ei.value.code == 2
    assert "zimi import --setup" in capsys.readouterr().err


def test_cli_status_subprocess(tmp_path):
    """Real `python -m zimi import --status` — wiring only, no network."""
    env = dict(os.environ)
    env["PYTHONPATH"] = REPO_ROOT
    env["ZIM_DIR"] = str(tmp_path / "zims")
    env["ZIMI_DATA_DIR"] = str(tmp_path / "data")
    env.pop("ZIMI_OFFLINE", None)
    r = subprocess.run(
        [sys.executable, "-m", "zimi", "import", "--status"],
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=env,
        cwd=REPO_ROOT,
        timeout=120,
    )
    assert r.returncode == 0, r.stderr
    assert "not installed" in r.stdout
    assert "--setup" in r.stdout


def test_a_cancel_stops_a_silent_command_without_waiting_for_its_next_line():
    """pip can download for minutes without a word; a Cancel used to wait for
    the next line. The heartbeat's checkpoint now stops the command itself."""
    import sys
    import time

    from zimi import importer

    def sink(line):
        if line.startswith("still"):
            raise RuntimeError("cancelled")  # what a job's note() does on Cancel

    started = time.monotonic()
    # The cancel itself reaches the job thread, so the job ends cancelled,
    # not failed.
    with pytest.raises(RuntimeError, match="cancelled"):
        importer._run_stream([sys.executable, "-c", "import time; time.sleep(30)"], sink, heartbeat_s=0.4)
    assert time.monotonic() - started < 10


def test_cairosvg_is_imported_lazily_so_a_machine_without_libcairo_still_runs_warc2zim(tmp_path):
    """macOS without Homebrew's cairo and Windows without GTK died at the sidecar's first import (found on an Apple
    silicon Mac): the import moves to the first SVG conversion, and the patch is idempotent."""
    conv = tmp_path / "venv" / "lib" / "python3.14" / "site-packages" / "zimscraperlib" / "image"
    conv.mkdir(parents=True)
    (conv / "conversion.py").write_text(
        "import io\n" + importer._CAIRO_IMPORT + "\n\ndef convert_svg2png():\n    cairosvg.svg2png()\n", encoding="utf-8"
    )
    say = []
    assert importer._patch_lazy_cairosvg(str(tmp_path / "venv"), say.append) == "applied"
    text = (conv / "conversion.py").read_text(encoding="utf-8")
    assert importer._CAIRO_IMPORT not in text and "_LazyCairoSvg" in text
    compile(text, "conversion.py", "exec")  # still a valid module
    assert importer._patch_lazy_cairosvg(str(tmp_path / "venv"), say.append) == "applied" and say == [say[0]]
    assert importer._patch_lazy_cairosvg(str(tmp_path / "nothing"), say.append) == "not found"


def test_the_libmagic_stand_in_answers_what_warc2zim_asks():
    ns = {}
    exec(compile(importer._MAGIC_SHIM, "magic-shim", "exec"), ns)
    ask = lambda data: ns["from_buffer"](data, mime=True)  # noqa: E731
    assert ask(b"<!doctype html><html><body>x</body></html>") == "text/html"
    assert ask(b"\x89PNG\r\n\x1a\n....") == "image/png"
    assert ask(b"%PDF-1.7 ...") == "application/pdf"
    assert ask(b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"/>') == "image/svg+xml"
    assert ask(b"plain words") == "text/plain"
    assert ask(b"\x00\x01\xff\xfe") == "application/octet-stream"


def test_a_sidecar_that_cannot_import_magic_gets_the_stand_in(tmp_path):
    """python-magic dies at import without libmagic (Mac without Homebrew, Windows): the patch swaps in the shim,
    leaves a working install alone, and is idempotent."""
    import subprocess
    import sys

    venv = tmp_path / "venv"
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    # Windows lays a venv out as Lib/site-packages (and its file system matches "lib" to it too).
    site = venv / "Lib" / "site-packages" if os.name == "nt" else next((venv / "lib").glob("python*/site-packages"))
    (site / "magic").mkdir()
    init = site / "magic" / "__init__.py"
    init.write_text("raise ImportError('failed to find libmagic.  Check your installation')\n", encoding="utf-8")
    say = []
    assert importer._patch_magic_shim(str(venv), say.append) == "applied"
    out = subprocess.run([importer._venv_bin(str(venv), "python"), "-c", "import magic; print(magic.from_buffer(b'%PDF-1', mime=True))"],
                         capture_output=True, text=True)
    assert out.stdout.strip() == "application/pdf", out.stderr
    assert importer._patch_magic_shim(str(venv), say.append) == "applied" and len(say) == 1
    init.write_text("def from_buffer(b, mime=False):\n    return 'real'\n", encoding="utf-8")  # libmagic present: left alone
    assert importer._patch_magic_shim(str(venv), say.append) == "not needed"
    assert "real" in init.read_text(encoding="utf-8")
