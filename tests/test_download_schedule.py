"""Tests for scheduled / night-window downloads.

When scheduling is enabled, downloads started outside the local-time window
are held in the queue as ``scheduled`` and released when the window opens
(by the watcher tick or a config change). Window logic is in the zone of
whoever set it (server-local time when none was saved), supports
overnight-spanning ranges, and never traps downloads on bad config.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zimi.library as library  # noqa: E402
import zimi.server as server  # noqa: E402


@pytest.fixture(autouse=True)
def _reset(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ZIM_DIR", str(tmp_path))
    monkeypatch.setattr(server, "ZIMI_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("ZIMI_DL_WINDOW", raising=False)
    with library._download_lock:
        library._active_downloads.clear()
        library._download_queue.clear()
        library._download_counter = 0
    yield
    with library._download_lock:
        library._active_downloads.clear()
        library._download_queue.clear()


@pytest.fixture
def _no_real_threads(monkeypatch):
    class _FakeThread:
        def __init__(self, target=None, args=(), kwargs=None, daemon=None, name=None):
            self.target, self.args, self.kwargs = target, args, kwargs or {}

        def start(self):
            pass

    monkeypatch.setattr(library.threading, "Thread", _FakeThread)


def _kiwix_url(name):
    return f"https://download.kiwix.org/zim/{name}.zim"


# ────────────────────────────────────────────────────────────────────────────
# Pure window math
# ────────────────────────────────────────────────────────────────────────────


def test_parse_hhmm():
    assert library._parse_hhmm("01:00") == 60
    assert library._parse_hhmm("07:30") == 450
    assert library._parse_hhmm("23:59") == 1439
    assert library._parse_hhmm("00:00") == 0


def test_parse_hhmm_rejects_garbage():
    for bad in ("", "24:00", "1:60", "aa:bb", "7", "07-00", None, "25:10"):
        assert library._parse_hhmm(bad) is None


def test_fmt_hhmm():
    assert library._fmt_hhmm(60) == "01:00"
    assert library._fmt_hhmm(450) == "07:30"
    assert library._fmt_hhmm(1440) == "00:00"  # wraps


def test_in_window_daytime_range():
    # 01:00–07:00
    s, e = 60, 420
    assert not library._in_window(0, s, e)  # 00:00 before
    assert library._in_window(60, s, e)  # 01:00 start inclusive
    assert library._in_window(300, s, e)  # 05:00 inside
    assert not library._in_window(420, s, e)  # 07:00 end exclusive
    assert not library._in_window(600, s, e)  # 10:00 after


def test_in_window_spans_midnight():
    # 22:00–06:00
    s, e = 1320, 360
    assert library._in_window(1380, s, e)  # 23:00
    assert library._in_window(0, s, e)  # 00:00
    assert library._in_window(300, s, e)  # 05:00
    assert not library._in_window(360, s, e)  # 06:00 end exclusive
    assert not library._in_window(720, s, e)  # 12:00 outside
    assert library._in_window(1320, s, e)  # 22:00 start inclusive


def test_in_window_equal_bounds_is_always_open():
    assert library._in_window(0, 120, 120)
    assert library._in_window(1000, 120, 120)


# ────────────────────────────────────────────────────────────────────────────
# Config load / save
# ────────────────────────────────────────────────────────────────────────────


def test_default_schedule_disabled():
    sched = library._load_download_schedule()
    assert sched["enabled"] is False
    assert sched["start"] == "01:00"
    assert sched["end"] == "07:00"
    assert sched["locked"] is False


def test_save_and_reload():
    assert library._save_download_schedule(True, "23:00", "05:00")
    sched = library._load_download_schedule()
    assert sched == {
        "enabled": True,
        "start": "23:00",
        "end": "05:00",
        "locked": False,
        "upload_restrict": False,
        "upload_trickle_kb": library._DEFAULT_UPLOAD_TRICKLE_KB,
        "tz": None,
    }


# ────────────────────────────────────────────────────────────────────────────
# Upload-window restrictor (restrict seeding to the window)
# ────────────────────────────────────────────────────────────────────────────


def test_upload_fields_persist():
    assert library._save_download_schedule(True, "01:00", "07:00", True, 25)
    sched = library._load_download_schedule()
    assert sched["upload_restrict"] is True
    assert sched["upload_trickle_kb"] == 25


def test_upload_fields_preserved_on_window_edit():
    # Set the upload policy, then edit only the window — policy must survive.
    library._save_download_schedule(True, "01:00", "07:00", True, 40)
    library._save_download_schedule(True, "02:00", "06:00")
    sched = library._load_download_schedule()
    assert sched["start"] == "02:00"
    assert sched["upload_restrict"] is True
    assert sched["upload_trickle_kb"] == 40


def test_upload_trickle_floored_positive():
    # 0 would mean "unlimited" downstream — a trickle must stay positive.
    library._save_download_schedule(True, "01:00", "07:00", True, 0)
    assert library._load_download_schedule()["upload_trickle_kb"] >= 1


def test_in_window_now_ignores_enabled(monkeypatch):
    # Scheduling OFF but the upload restrictor uses raw window membership.
    library._save_download_schedule(False, "01:00", "07:00", True, 30)
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 180)  # 03:00 inside
    assert library._in_window_now() is True
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 720)  # noon outside
    assert library._in_window_now() is False


def test_upload_window_transition_calls_rate_setter(monkeypatch):
    from zimi import p2p

    calls = []
    monkeypatch.setattr(p2p, "set_upload_window_cap", lambda kb: calls.append(kb))
    library._save_download_schedule(True, "01:00", "07:00", True, 30)
    library._upload_window_applied = None  # reset transition memory
    # Outside the window → trickle to 30.
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 720)
    library._apply_upload_window()
    assert calls[-1] == 30
    # Inside the window → release (None).
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 180)
    library._apply_upload_window()
    assert calls[-1] is None


def test_upload_window_idempotent_no_transition(monkeypatch):
    from zimi import p2p

    calls = []
    monkeypatch.setattr(p2p, "set_upload_window_cap", lambda kb: calls.append(kb))
    library._save_download_schedule(True, "01:00", "07:00", True, 30)
    library._upload_window_applied = None
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 720)
    library._apply_upload_window()
    n = len(calls)
    library._apply_upload_window()  # same state — must not touch the session again
    assert len(calls) == n


def test_malformed_persisted_times_fall_back():
    cfg = library._download_schedule_config_path()
    with open(cfg, "w") as f:
        f.write('{"enabled": true, "start": "nope", "end": "99:99"}')
    sched = library._load_download_schedule()
    assert sched["start"] == "01:00"
    assert sched["end"] == "07:00"


def test_env_var_locks_window(monkeypatch):
    monkeypatch.setenv("ZIMI_DL_WINDOW", "02:00-04:00")
    sched = library._load_download_schedule()
    assert sched["enabled"] is True
    assert sched["start"] == "02:00"
    assert sched["end"] == "04:00"
    assert sched["locked"] is True
    # A locked window refuses persistence.
    assert library._save_download_schedule(False, "10:00", "12:00") is False


def test_env_var_malformed_ignored(monkeypatch):
    monkeypatch.setenv("ZIMI_DL_WINDOW", "notatime")
    assert library._load_download_schedule()["locked"] is False


# ────────────────────────────────────────────────────────────────────────────
# _within_download_window / _schedule_defers_now
# ────────────────────────────────────────────────────────────────────────────


def test_disabled_schedule_always_in_window():
    library._save_download_schedule(False, "01:00", "07:00")
    assert library._within_download_window(now_min=720) is True
    assert library._schedule_defers_now() is False


def test_enabled_outside_window_defers(monkeypatch):
    library._save_download_schedule(True, "01:00", "07:00")
    # Pin "now" to noon — outside the window.
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 720)
    assert library._within_download_window() is False
    assert library._schedule_defers_now() is True


def test_enabled_inside_window_does_not_defer(monkeypatch):
    library._save_download_schedule(True, "01:00", "07:00")
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 180)  # 03:00
    assert library._within_download_window() is True
    assert library._schedule_defers_now() is False


# ────────────────────────────────────────────────────────────────────────────
# Queue transitions
# ────────────────────────────────────────────────────────────────────────────


def test_outside_window_queues_as_scheduled(_no_real_threads, monkeypatch):
    monkeypatch.setattr(library, "_fetch_mirrors", lambda url: [])
    library._save_download_schedule(True, "01:00", "07:00")
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 720)  # noon
    dl_id, err = library._start_download(_kiwix_url("a"), size_bytes=100)
    assert err is None
    assert dl_id not in library._active_downloads
    assert len(library._download_queue) == 1
    assert library._download_queue[0]["scheduled"] is True


def test_inside_window_starts_immediately(_no_real_threads, monkeypatch):
    monkeypatch.setattr(library, "_fetch_mirrors", lambda url: [])
    library._save_download_schedule(True, "01:00", "07:00")
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 180)  # 03:00
    dl_id, err = library._start_download(_kiwix_url("a"), size_bytes=100)
    assert err is None
    assert dl_id in library._active_downloads
    assert len(library._download_queue) == 0


def test_scheduled_not_drained_outside_window(_no_real_threads, monkeypatch):
    monkeypatch.setattr(library, "_fetch_mirrors", lambda url: [])
    library._save_download_schedule(True, "01:00", "07:00")
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 720)
    library._start_download(_kiwix_url("a"), size_bytes=100)
    with library._download_lock:
        library._drain_queue()
    # Still parked — window is closed.
    assert len(library._download_queue) == 1
    assert len(library._active_downloads) == 0


def test_window_open_releases_scheduled(_no_real_threads, monkeypatch):
    monkeypatch.setattr(library, "_fetch_mirrors", lambda url: [])
    library._save_download_schedule(True, "01:00", "07:00")
    # Queue it while the window is closed…
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 720)
    library._start_download(_kiwix_url("a"), size_bytes=100)
    assert len(library._download_queue) == 1
    # …then the window opens and the watcher tick releases it.
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 180)
    library._download_schedule_tick()
    assert len(library._download_queue) == 0
    assert len(library._active_downloads) == 1


def test_tick_noop_outside_window(_no_real_threads, monkeypatch):
    monkeypatch.setattr(library, "_fetch_mirrors", lambda url: [])
    library._save_download_schedule(True, "01:00", "07:00")
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 720)
    library._start_download(_kiwix_url("a"), size_bytes=100)
    library._download_schedule_tick()  # still outside window
    assert len(library._download_queue) == 1


def test_scheduled_status_serialization(monkeypatch):
    library._save_download_schedule(True, "01:00", "07:00")
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 180)
    from zimi import p2p

    monkeypatch.setattr(p2p, "get_download_limit_kb", lambda: 300)
    monkeypatch.setattr(p2p, "is_bt_down_env_locked", lambda: False)
    st = library._download_schedule_status()
    assert st["enabled"] is True
    assert st["start"] == "01:00"
    assert st["in_window"] is True
    assert st["download_kb"] == 300
    assert st["download_kb_locked"] is False


def test_get_downloads_reports_scheduled(_no_real_threads, monkeypatch):
    monkeypatch.setattr(library, "_fetch_mirrors", lambda url: [])
    library._save_download_schedule(True, "01:00", "07:00")
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 720)
    library._start_download(_kiwix_url("a"), size_bytes=100)
    rows = library._get_downloads()
    queued = [r for r in rows if r.get("queued")]
    assert len(queued) == 1
    assert queued[0]["scheduled"] is True


# ────────────────────────────────────────────────────────────────────────────
# Start-now override (_start_scheduled_now)
# ────────────────────────────────────────────────────────────────────────────


def test_start_now_launches_scheduled_item(_no_real_threads, monkeypatch):
    monkeypatch.setattr(library, "_fetch_mirrors", lambda url: [])
    library._save_download_schedule(True, "01:00", "07:00")
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 720)  # outside
    dl_id, _ = library._start_download(_kiwix_url("a"), size_bytes=100)
    assert library._download_queue[0]["scheduled"] is True
    # Override the window for this one — still outside it.
    status, code = library._start_scheduled_now(dl_id)
    assert (status, code) == ("started", 200)
    assert dl_id in library._active_downloads
    assert len(library._download_queue) == 0


def test_start_now_at_cap_promotes_to_normal_queue(_no_real_threads, monkeypatch):
    monkeypatch.setattr(library, "_fetch_mirrors", lambda url: [])
    monkeypatch.setenv("ZIMI_MAX_CONCURRENT_DOWNLOADS", "1")
    library._save_download_schedule(True, "01:00", "07:00")
    # One active (in-window start), one scheduled (outside window).
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 180)  # inside
    library._start_download(_kiwix_url("active"), size_bytes=100)
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 720)  # outside
    sid, _ = library._start_download(_kiwix_url("later"), size_bytes=200)
    assert library._download_queue[0]["scheduled"] is True
    # No free slot: start-now clears the scheduled flag but can't launch yet.
    status, code = library._start_scheduled_now(sid)
    assert (status, code) == ("queued", 200)
    assert "scheduled" not in library._download_queue[0]
    # It now drains on the next slot regardless of the window (not gated).
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 720)
    with library._download_lock:
        library._active_downloads.clear()  # free the slot
        library._drain_queue()
    assert sid in library._active_downloads


def test_start_now_unknown_id_not_found():
    assert library._start_scheduled_now("nope") == ("not_found", 404)


def test_start_now_on_active_item_reports_already_active(_no_real_threads, monkeypatch):
    monkeypatch.setattr(library, "_fetch_mirrors", lambda url: [])
    library._save_download_schedule(False, "01:00", "07:00")  # off → starts active
    dl_id, _ = library._start_download(_kiwix_url("a"), size_bytes=100)
    assert dl_id in library._active_downloads
    assert library._start_scheduled_now(dl_id) == ("already_active", 200)


# ---- from test_download_resume.py ----
# HTTP downloads resume from the partial via Range, and restart clean when the
# remote file's size no longer matches the partial.
#
# Field report: relaunching mid-download surfaced "Download failed / Retry" and a
# "clean up" offer for a partial that was still wanted. Retry must resume from the
# staged .zim.tmp using a Range request when the total still matches, and discard
# the partial + restart from zero when it doesn't (a spliced file would be a
# corrupt ZIM). These tests drive _download_from_url with a fake urlopen that
# records the Range headers it receives.
import os
import sys
import urllib.request

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zimi.library as lib  # noqa: E402
import zimi.server as server  # noqa: E402


class _FakeResp:
    def __init__(self, status, headers, body):
        self.status = status
        self.headers = headers
        self._body = body
        self._pos = 0

    def read(self, n=-1):
        if n is None or n < 0:
            chunk = self._body[self._pos :]
            self._pos = len(self._body)
            return chunk
        chunk = self._body[self._pos : self._pos + n]
        self._pos += len(chunk)
        return chunk

    def close(self):
        pass


_FULL = bytes(range(256)) * 4  # 1024-byte "complete file"


def _install_fake(monkeypatch, responder):
    """responder(range_header) -> _FakeResp. Records every Range header seen."""
    seen = []

    def fake_urlopen(req, *a, **k):
        rng = req.get_header("Range")
        seen.append(rng)
        return responder(rng)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return seen


def test_resume_sends_range_and_appends(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "SSL_CTX", None, raising=False)
    tmp_dest = str(tmp_path / "x_2026-01.zim.tmp")
    with open(tmp_dest, "wb") as f:
        f.write(_FULL[:400])  # 400 bytes already downloaded

    def responder(rng):
        assert rng == "bytes=400-", f"expected resume Range, got {rng!r}"
        return _FakeResp(
            206,
            {
                "Content-Range": f"bytes 400-{len(_FULL) - 1}/{len(_FULL)}",
                "Content-Length": str(len(_FULL) - 400),
            },
            _FULL[400:],
        )

    seen = _install_fake(monkeypatch, responder)
    dl = {"filename": "x_2026-01.zim", "size_bytes": len(_FULL)}

    ok, err = lib._download_from_url(dl, "https://download.kiwix.org/x.zim", tmp_dest)

    assert ok and err is None
    assert seen == ["bytes=400-"]  # exactly one request, with the resume Range
    assert os.path.getsize(tmp_dest) == len(_FULL)
    with open(tmp_dest, "rb") as f:
        assert f.read() == _FULL  # partial + remainder reassembled correctly


def test_size_mismatch_discards_partial_and_restarts_clean(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "SSL_CTX", None, raising=False)
    tmp_dest = str(tmp_path / "x_2026-01.zim.tmp")
    with open(tmp_dest, "wb") as f:
        f.write(b"\xaa" * 400)  # partial from an OLD build of a different size

    def responder(rng):
        if rng == "bytes=400-":
            # Mirror reports a DIFFERENT total than the partial expects (1024):
            # resuming would splice two files. Code must discard + restart.
            return _FakeResp(
                206,
                {
                    "Content-Range": "bytes 400-899/900",
                    "Content-Length": "500",
                },
                b"\xbb" * 500,
            )
        # Clean restart: no Range → full file from zero.
        assert rng is None
        return _FakeResp(200, {"Content-Length": str(len(_FULL))}, _FULL)

    seen = _install_fake(monkeypatch, responder)
    dl = {"filename": "x_2026-01.zim", "size_bytes": len(_FULL)}

    ok, err = lib._download_from_url(dl, "https://download.kiwix.org/x.zim", tmp_dest)

    assert ok and err is None
    # First a resume attempt (Range), then a clean restart (no Range).
    assert seen == ["bytes=400-", None]
    assert os.path.getsize(tmp_dest) == len(_FULL)
    with open(tmp_dest, "rb") as f:
        assert f.read() == _FULL  # the old 0xAA partial was NOT spliced in


# ────────────────────────────────────────────────────────────────────────────
# Time zones: a container runs on UTC unless it was given one
# ────────────────────────────────────────────────────────────────────────────


class _FixedClock(library.datetime.datetime):
    """02:30 UTC on a winter day: 18:30 the evening before in Los Angeles."""

    @classmethod
    def now(cls, tz=None):
        base = library.datetime.datetime(
            2026, 12, 7, 2, 30, tzinfo=library.datetime.timezone.utc
        )
        return base.astimezone(tz) if tz else base


@pytest.fixture
def _utc_server_at_0230(monkeypatch):
    monkeypatch.setattr(library.datetime, "datetime", _FixedClock)
    monkeypatch.setattr(library, "_now_local_minutes", lambda: 2 * 60 + 30)


def test_window_is_read_in_the_zone_it_was_set_in(_utc_server_at_0230):
    # 01:00-07:00 set from a browser in Los Angeles: closed at 18:30 there,
    # though the UTC server's own clock says 02:30.
    library._save_download_schedule(True, "01:00", "07:00", tz="America/Los_Angeles")
    assert library._load_download_schedule()["tz"] == "America/Los_Angeles"
    assert library._within_download_window() is False
    # The same window set from London is open (02:30 there).
    library._save_download_schedule(True, "01:00", "07:00", tz="Europe/London")
    assert library._within_download_window() is True


def test_window_without_a_zone_keeps_server_time(_utc_server_at_0230):
    library._save_download_schedule(True, "01:00", "07:00")
    assert library._load_download_schedule()["tz"] is None
    assert library._within_download_window() is True


def test_unknown_zone_is_ignored_and_a_saved_one_kept(_utc_server_at_0230):
    library._save_download_schedule(True, "01:00", "07:00", tz="Asia/Tokyo")
    for bad in ("Not/AZone", "../../etc/passwd", "", 42, "x" * 200):
        library._save_download_schedule(True, "01:00", "07:00", tz=bad)
        assert library._load_download_schedule()["tz"] == "Asia/Tokyo"


def test_status_names_the_zone(monkeypatch):
    monkeypatch.setattr(library, "_server_tz_name", lambda: "UTC")
    # A window saved without a zone is read in the server's, and says so.
    library._save_download_schedule(True, "01:00", "07:00")
    assert library._download_schedule_status()["tz"] == "UTC"
    library._save_download_schedule(True, "01:00", "07:00", tz="Europe/Paris")
    assert library._download_schedule_status()["tz"] == "Europe/Paris"


def test_a_zone_set_on_the_server_wins(_utc_server_at_0230, monkeypatch):
    # TZ=Europe/London on the container: 02:30 there, so 01:00-07:00 is open
    # even though the window was saved from Los Angeles (18:30).
    monkeypatch.setenv("TZ", "Europe/London")
    library._save_download_schedule(True, "01:00", "07:00", tz="America/Los_Angeles")
    assert library._within_download_window() is True
    status = library._download_schedule_status()
    assert (status["tz"], status["tz_now"]) == ("Europe/London", "02:30")
    monkeypatch.delenv("TZ")
    status = library._download_schedule_status()
    assert (status["tz"], status["tz_now"]) == ("America/Los_Angeles", "18:30")
    assert library._within_download_window() is False


def test_server_zone_name_follows_tz(monkeypatch):
    monkeypatch.setenv("TZ", "America/Chicago")
    assert library._server_tz_name() == "America/Chicago"
