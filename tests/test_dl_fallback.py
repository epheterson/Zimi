"""A download says which way it came and, when BitTorrent gave way to HTTP, why.

The reason is a short code on the download record (library._bt_fallback), in
the status payload as `fallback`, and one info line in the server log. The
download row maps each code to a line in manage.js; the render check below runs
the row's helpers under node.
"""

import json
import logging
import os
import shutil
import subprocess
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zimi.library as library  # noqa: E402
import zimi.p2p as p2p  # noqa: E402
from tests.engine_fakes import engine_mock  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://download.kiwix.org/zim/foo.zim.torrent"


def _mk_dl(tmp_path, name="wiki.zim"):
    return {
        "id": "1",
        "url": "https://download.kiwix.org/zim/" + name,
        "filename": name,
        "dest": str(tmp_path / name),
        "started": time.time(),
        "done": False,
        "error": None,
        "is_update": False,
    }


def _status(peers=0, completed=0):
    return {
        "state": "downloading",
        "completed_bytes": completed,
        "total_bytes": 1000,
        "down_speed": 0,
        "up_speed": 0,
        "peers": peers,
        "info_hash": "",
    }


def _attempt(tmp_path, dl, backend, **kw):
    kw.setdefault("poll_interval", 0.001)
    kw.setdefault("no_peers_timeout", 10.0)
    return library._try_bt_download(
        backend, dl, torrent_url=URL, staging_dir=str(tmp_path / "staging"), **kw
    )


def _backend(statuses):
    backend = engine_mock()
    backend.add_torrent.return_value = "gid-001"
    it = iter(statuses)
    backend.status.side_effect = lambda tid: next(it)
    return backend


def test_no_peers_is_recorded_and_logged(tmp_path, caplog):
    dl = _mk_dl(tmp_path)
    with caplog.at_level(logging.INFO, logger=library.log.name):
        out = _attempt(
            tmp_path, dl, _backend([_status()] * 100), no_peers_timeout=0.05
        )
    assert out == "fallback" and dl["fallback"] == "no_peers"
    assert any("no_peers" in r.getMessage() for r in caplog.records)


def test_a_stalled_swarm_is_recorded(tmp_path):
    dl = _mk_dl(tmp_path)
    out = _attempt(
        tmp_path,
        dl,
        _backend([_status(peers=8)] * 500),
        no_peers_timeout=100.0,
        no_progress_timeout=0.05,
    )
    assert out == "fallback" and dl["fallback"] == "stalled"


def test_an_engine_that_refuses_the_torrent_is_an_engine_error(tmp_path):
    dl = _mk_dl(tmp_path)
    backend = engine_mock()
    backend.add_torrent.side_effect = RuntimeError("no")
    assert _attempt(tmp_path, dl, backend) == "fallback"
    assert dl["fallback"] == "engine_error"


def test_an_engine_error_state_is_an_engine_error(tmp_path):
    dl = _mk_dl(tmp_path)
    err = dict(_status(), state="error", error_message="tracker timeout")
    assert _attempt(tmp_path, dl, _backend([err])) == "fallback"
    assert dl["fallback"] == "engine_error"


def test_switching_to_direct_is_recorded_as_the_persons_choice(tmp_path):
    dl = _mk_dl(tmp_path)
    dl["switch_direct"] = True
    assert _attempt(tmp_path, dl, _backend([_status()])) == "fallback"
    assert dl["fallback"] == "switched"


def test_every_code_has_a_line_and_a_tip_in_every_language():
    i18n = os.path.join(ROOT, "zimi", "static", "i18n")
    spoken = [f for f in os.listdir(i18n) if f.endswith(".json")]
    assert len(spoken) == 10
    for f in spoken:
        d = json.load(open(os.path.join(i18n, f), encoding="utf-8"))
        for code in library.BT_FALLBACK_CODES:
            if code in ("switched", "off"):
                continue
            for k in ("dl_fb_" + code, "dl_fb_" + code + "_tip"):
                assert d.get(k), (f, k)
        for k in ("dl_via_bt", "dl_via_http", "dl_via_http_tip"):
            assert d.get(k), (f, k)


# ── the loop that chooses BitTorrent or HTTP ─────────────────────────────


@pytest.fixture
def loop(tmp_path, monkeypatch):
    lib = tmp_path / "library"
    data = tmp_path / "data"
    lib.mkdir()
    data.mkdir()
    monkeypatch.setattr(library._srv, "ZIM_DIR", str(lib))
    monkeypatch.setattr(library._srv, "ZIMI_DATA_DIR", str(data))
    monkeypatch.setattr(
        library, "_download_from_url", lambda dl, url, tmp: (False, "offline here")
    )
    monkeypatch.setattr(library, "_record_download_activity", lambda *a, **k: None)
    monkeypatch.setattr(library._srv, "_append_history", lambda *a, **k: None)
    monkeypatch.setattr(library, "_wait_before_next_round", lambda dl: False)
    return lib


def _run(lib, caplog):
    dl = {
        "id": "1",
        "filename": "wiki.zim",
        "url": "https://x/wiki.zim",
        "dest": str(lib / "wiki.zim"),
        "started": time.time(),
    }
    with caplog.at_level(logging.INFO, logger=library.log.name):
        library._download_thread(dl)
    return dl


def test_no_engine(loop, monkeypatch, caplog):
    monkeypatch.setattr(p2p, "get_backend", lambda data_dir: None)
    monkeypatch.setattr(p2p, "is_torrent_enabled", lambda: True)
    dl = _run(loop, caplog)
    assert dl["fallback"] == "no_engine"
    assert any("no_engine" in r.getMessage() for r in caplog.records)


def test_bittorrent_turned_off_is_the_persons_choice_and_not_an_engine_fault(loop, monkeypatch, caplog):
    monkeypatch.setattr(p2p, "get_backend", lambda data_dir: None)
    monkeypatch.setattr(p2p, "is_torrent_enabled", lambda: False)
    dl = _run(loop, caplog)
    assert dl["fallback"] == "off"


def test_no_torrent_companion(loop, monkeypatch, caplog):
    monkeypatch.setattr(p2p, "get_backend", lambda data_dir: engine_mock())
    monkeypatch.setattr(library, "_resolve_torrent_url", lambda url: None)
    assert _run(loop, caplog)["fallback"] == "no_torrent"


def test_an_engine_that_cannot_take_the_file(loop, monkeypatch, caplog):
    monkeypatch.setattr(p2p, "get_backend", lambda data_dir: engine_mock())
    monkeypatch.setattr(library, "_resolve_torrent_url", lambda url: URL)
    monkeypatch.setattr(library, "_engine_can_carry", lambda b, f: False)
    assert _run(loop, caplog)["fallback"] == "cant_carry"


def test_an_attempt_that_raises_is_an_engine_error(loop, monkeypatch, caplog):
    monkeypatch.setattr(p2p, "get_backend", lambda data_dir: engine_mock())
    monkeypatch.setattr(library, "_resolve_torrent_url", lambda url: URL)

    def boom(*a, **k):
        raise RuntimeError("x")

    monkeypatch.setattr(library, "_try_bt_download", boom)
    assert _run(loop, caplog)["fallback"] == "engine_error"


def test_engine_restarts_used_up(loop, monkeypatch, caplog):
    monkeypatch.setattr(p2p, "get_backend", lambda data_dir: engine_mock())
    monkeypatch.setattr(library, "_resolve_torrent_url", lambda url: URL)
    monkeypatch.setattr(library, "_try_bt_download", lambda *a, **k: "restart")
    assert _run(loop, caplog)["fallback"] == "restarts"


def test_status_payload_carries_the_code():
    with library._download_lock:
        library._active_downloads["z"] = dict(
            _mk_dl(__import__("pathlib").Path("/tmp")),
            started=0.0,
            mirrors=[],
            fallback="no_peers",
        )
    try:
        [d] = [x for x in library._get_downloads() if x["id"] == "z"]
        assert d["fallback"] == "no_peers" and d["mirror_host"]
        assert d["fallback_key"] == "dl_fb_no_peers"
    finally:
        with library._download_lock:
            library._active_downloads.pop("z", None)


def _row_key(code, source="http"):
    return library.fallback_row_key({"fallback": code, "_source": source})


def test_every_shown_code_reaches_the_row_and_the_two_choices_stay_silent():
    for code in library.BT_FALLBACK_CODES:
        if code in ("switched", "off"):
            assert _row_key(code) == ""
        else:
            assert _row_key(code) == "dl_fb_" + code
    assert _row_key("no_peers", "bt") == ""
    assert _row_key("") == ""


def test_a_new_code_shows_without_touching_the_row_script(monkeypatch):
    monkeypatch.setattr(library, "BT_FALLBACK_CODES", library.BT_FALLBACK_CODES + ("brand_new",))
    assert _row_key("brand_new") == "dl_fb_brand_new"


@pytest.mark.parametrize(
    "backend,url,enabled,code",
    [
        (None, "u", False, "off"),
        (None, "u", True, "no_engine"),
        (object(), "", True, "no_torrent"),
        (object(), "u", True, "cant_carry"),
    ],
)
def test_why_not_bt(backend, url, enabled, code):
    assert library._why_not_bt(backend, url, enabled) == code


# ── the row, rendered under node ─────────────────────────────────────────

_HARNESS = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
const a = src.indexOf('// Why a download came over HTTP');
const b = src.indexOf('// "4m", "1h 12m"');
if (a < 0 || b < a) throw new Error('markers moved');
const en = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const t = (k, p) => (en[k] || k).replace(/\{(\w+)\}/g, (m, n) => p[n]);
const tH = t, esc = s => s, escAttr = s => s;
const fmtBytes = n => (n / 1e9).toFixed(1) + ' GB';
// our own repo source, evaluated only here to call its pure helpers
eval(src.slice(a, b) + `
globalThis.out = {
  bt: _dlSourceHtml({source: 'bt', bt_peers: 12}, 4.1),
  http: _dlSourceHtml({source: 'http', mirror_host: 'archive.org', mirror_count: 1}, 3.2),
  fb: _dlFallbackHtml({source: 'http', fallback_key: 'dl_fb_no_peers'}),
  fbSwitched: _dlFallbackHtml({source: 'http', fallback: 'switched', fallback_key: ''}),
  fbNone: _dlFallbackHtml({source: 'http'}),
  doneBt: _dlViaHtml({source: 'bt', total_bytes: 2e9}),
  doneHttp: _dlViaHtml({source: 'http', total_bytes: 2e9}),
  doneOther: _dlViaHtml({source: 'peer', total_bytes: 2e9}),
};`);
console.log(JSON.stringify(globalThis.out));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_the_row_names_its_source_its_reason_and_keeps_the_way_when_done(tmp_path):
    h = tmp_path / "h.js"
    h.write_text(_HARNESS, encoding="utf-8")
    r = subprocess.run(
        [
            "node",
            str(h),
            os.path.join(ROOT, "zimi", "static", "manage.js"),
            os.path.join(ROOT, "zimi", "static", "i18n", "en.json"),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",  # node writes UTF-8; Windows would read it in the ANSI code page
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert "BitTorrent · 12 peers · 4.1 MB/s" in o["bt"]
    assert "archive.org · 3.2 MB/s" in o["http"]
    assert "Torrent found no peers" in o["fb"] and 'class="dl-fallback"' in o["fb"]
    assert o["fbSwitched"] == o["fbNone"] == ""
    assert "2.0 GB · BitTorrent" in o["doneBt"]
    assert "2.0 GB · HTTP" in o["doneHttp"]
    assert o["doneOther"] == ""
