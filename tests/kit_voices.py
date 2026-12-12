"""Shared by the modules that build on voices: what they take from it lives here, so no test module imports another."""

import io
import os
import stat
import sys
import pytest
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import zimi.server as server  # noqa: E402
from zimi import outbound, voices  # noqa: E402
RATE = 16000
FAKE_PIPER = """#!%s
import sys, wave
args = sys.argv[1:]
out = args[args.index("-f") + 1]
text = sys.stdin.read()
with open(out + ".said", "w") as f:
    f.write(text)
w = wave.open(out, "wb")
w.setnchannels(1); w.setsampwidth(2); w.setframerate(%d)
w.writeframes(b"\\x10\\x00" * (%d // 4))
w.close()
"""


def fake_piper(folder):
    """A ``piper`` that writes a quarter second of WAV at RATE, and leaves
    the text it was given beside it."""
    if sys.platform == "win32":
        # A script run by its #! line: Windows runs the desktop helper's
        # zimi-voice.exe instead, which these stand-ins can't be.
        pytest.skip("the stand-in engines are POSIX scripts")
    path = os.path.join(str(folder), "piper")
    with open(path, "w") as f:
        f.write(FAKE_PIPER % (sys.executable, RATE, RATE))
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


def install(tag, model=None):
    """A pinned voice on disk, as a download would leave it: the tag's
    default voice, or the one whose model id is ``model``."""
    pin = next(p for p in voices.VOICES[tag] if model in (None, p.id))
    folder = voices._engine_dir(pin.engine)
    os.makedirs(folder, exist_ok=True)
    names = [name for name, _url, _size in pin.files]
    for name in names:
        open(os.path.join(folder, name), "wb").close()
    voices._set_installed(
        pin.engine,
        pin.id,
        {
            "id": pin.id,
            "tag": tag,
            "revision": pin.revision,
            "bytes": 1,
            "files": names,
            "voice": pin.voice,
        },
    )


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ZIMI_DATA_DIR", str(tmp_path / "data"))
    os.makedirs(str(tmp_path / "data"))
    for name in ("ZIMI_OFFLINE", voices.DOWNLOADS_ENV, voices.PIPER_CMD_ENV):
        monkeypatch.delenv(name, raising=False)
    voices._reset_for_tests()
    yield tmp_path
    voices._reset_for_tests()


@pytest.fixture
def bare(data, monkeypatch):
    """A Python install with no engine: none in Zimi's Python, no piper on
    PATH, no say, no espeak-ng; a small Piper voice to fetch."""
    monkeypatch.setattr(voices, "_has_modules", lambda *names: False)
    monkeypatch.setattr(voices.shutil, "which", lambda name: None)
    monkeypatch.setattr(voices, "_kokoro_python", lambda: "/a/python3.13")
    monkeypatch.setattr(voices, "_say_voices", lambda: {})
    monkeypatch.setattr(voices, "_espeak_voices", lambda: {})
    monkeypatch.setitem(
        voices.VOICES,
        "fr",
        (voices._piper("fr_FR-siwis-medium", 10, 4, "CC BY 4.0", "SIWIS"),),
    )
    bodies = {".onnx": b"0123456789", ".onnx.json": b"{}{}"}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_open(req, timeout, context=None):
        return Resp(bodies[".onnx.json" if req.full_url.endswith(".json") else ".onnx"])

    monkeypatch.setattr(voices.urllib.request, "urlopen", fake_open)
    return data


def _fake_build(calls, ok=True):
    def build(venv, python, requirements, ready, say, run=None, uv=None):
        calls.append(list(requirements))
        build.uv, build.python = uv, python
        if not ok:
            return False
        os.makedirs(os.path.dirname(ready), exist_ok=True)
        os.symlink(sys.executable, ready)
        return True

    return build
