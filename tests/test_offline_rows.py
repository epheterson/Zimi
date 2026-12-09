"""Offline Readiness rows: why a piece failed, what can be cancelled or removed, and the satellite setting on its row.

Pieces are stubbed (no network, no server). Run: pytest tests/test_offline_rows.py -v
"""

from zimi import addons, offline


def test_an_install_failure_is_worded_as_a_short_code():
    cases = {
        "RuntimeError: the browser would not start (no libnss)": "browser",
        "ValueError: checksum mismatch": "verify",
        "OSError: [Errno 28] No space left on device": "space",
        "RuntimeError: single-file did not answer --version": "start",
        "URLError: <urlopen error [Errno 8] nodename nor servname provided>": "net",
        "RuntimeError: node failed": "install",
        "KeyError: 'x'": "other",
        None: "other",
    }
    for text, code in cases.items():
        assert addons.failure_code(text) == code, text
    assert offline._error_code("cancelled") is None and offline._error_code(None) is None
    assert offline._error_code("ValueError: checksum mismatch") == "verify"


def _addon_status(**row):
    base = {"key": "singlefile", "size": 5, "ready": False, "own": False, "requires": ["browser"]}
    base.update(row)
    return {"mode": "ask", "locked": False, "supported": True, "addons": [base]}


def test_only_an_installed_row_can_be_removed_and_every_add_on_can_be_cancelled(monkeypatch):
    monkeypatch.setattr(addons, "status", lambda: _addon_status())
    missing = offline._addon_rows()[0]
    assert "remove" not in missing and missing["cancel"]["body"] == {"cancel": True}
    monkeypatch.setattr(addons, "status", lambda: _addon_status(ready=True, own=True))
    here = offline._addon_rows()[0]
    assert here["remove"] == {"path": "/manage/addons", "body": {"remove": "singlefile"}}
    # a tool the host provides is ready but not Zimi's to remove
    monkeypatch.setattr(addons, "status", lambda: _addon_status(ready=True, own=False))
    assert "remove" not in offline._addon_rows()[0]


def test_a_failed_row_carries_the_reason_not_the_exception(monkeypatch):
    prog = {"active": False, "error": "RuntimeError: the browser would not start (x)"}
    monkeypatch.setattr(addons, "status", lambda: _addon_status(progress=prog))
    assert offline._addon_rows()[0]["error"] == "browser"
    monkeypatch.setattr(addons, "status", lambda: _addon_status(progress=dict(prog, error="cancelled")))
    assert offline._addon_rows()[0]["error"] is None


def test_almanac_hd_is_removable_only_once_installed(monkeypatch):
    from zimi import almanachd

    st = {"installed": False, "offers": {"hd": {"size": 9}}, "mode": "ask", "locked": None}
    monkeypatch.setattr(almanachd, "status", lambda: dict(st))
    assert "remove" not in offline._almanac_hd_row()
    st["installed"] = True
    assert offline._almanac_hd_row()["remove"]["body"] == {"remove": True}


def test_the_satellite_row_carries_the_keep_up_to_date_setting(monkeypatch):
    from zimi import satellites

    monkeypatch.setattr(
        satellites, "get", lambda allow_refresh=True: {"stale": True, "mode": "auto", "locked": None}
    )
    row = offline._satellites_row()
    assert row["keep"] == {"path": "/manage/satellites", "mode": "auto", "locked": None}
    assert "remove" not in row
    monkeypatch.setattr(
        satellites, "get", lambda allow_refresh=True: {"stale": False, "mode": "never", "locked": "offline"}
    )
    assert offline._satellites_row()["keep"]["locked"] == "offline"


def test_singlefile_has_a_pinned_download_for_every_platform_add_ons_run_on():
    sf = addons.BY_KEY["singlefile"]
    node = [p for p in sf.parts if isinstance(p, addons.Archive)][0]
    assert set(addons.TARGETS) <= set(node.files)
    assert tuple(sf.requires) == ("browser",)
