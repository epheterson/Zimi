"""An open window hears its account's changes as they happen (Eric,
2026-10-19: "I'd in general want the site to expect server-side changes to
anything at any time and update live"): changes.py's log, the writes that
announce into it, and where a reopened stream picks up.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zimi import changes, users  # noqa: E402
from tests.kit_settings_sync import data  # noqa: E402,F401  (the fixture)


def _heard(after, owner):
    return changes.wait(after, owner, 0)[1]


def test_a_change_is_heard_by_its_account_only():
    start = changes.resume_from(None)
    changes.announce("settings", "alice", "tab-1")
    assert _heard(start, "alice") == [{"topic": "settings", "by": "tab-1"}]
    assert _heard(start, "bob") == []


def test_a_quiet_stream_waits_then_says_nothing():
    start = changes.resume_from(None)
    assert changes.wait(start, "alice", 0.05) == (start, [])


def test_a_setting_that_changed_is_announced_with_the_window_that_sent_it(data):
    start = changes.resume_from(None)
    users.change_settings("alice", {"zimi_reader_theme": {"v": "sepia"}}, by="tab-1")
    assert _heard(start, "alice") == [{"topic": "settings", "by": "tab-1"}]
    # The same value again changes nothing, and nobody is told.
    again = changes.resume_from(None)
    users.change_settings("alice", {"zimi_reader_theme": {"v": "sepia"}}, by="tab-2")
    assert _heard(again, "alice") == []


def test_the_saved_store_is_announced_only_when_it_changed(data):
    start = changes.resume_from(None)
    users.sync_user_data("alice", {"history": []}, by="tab-1")
    assert _heard(start, "alice") == []
    saved = {"lists": {"trips": {"name": "Trips", "order": 1, "ts": 1000}}}
    users.sync_user_data("alice", {"saved": saved}, now_ms=2000, by="tab-1")
    assert _heard(start, "alice") == [{"topic": "saved", "by": "tab-1"}]
    # The same store again: nothing new to hear.
    again = changes.resume_from(None)
    users.sync_user_data("alice", {"saved": saved}, now_ms=3000, by="tab-2")
    assert _heard(again, "alice") == []


def test_a_reopened_stream_picks_up_where_it_left_off():
    place = changes.place(changes.resume_from(None))
    changes.announce("saved", "alice")
    after = changes.resume_from(place)
    assert _heard(after, "alice") == [{"topic": "saved", "by": None}]


def test_a_place_from_before_a_restart_hears_everything_once():
    after = changes.resume_from("feedface.3")
    assert after == -1
    topics = {c["topic"] for c in _heard(after, "alice")}
    assert topics == {"settings", "saved", "library", "debuglog", "voices"}
    assert {c["topic"] for c in _heard(after, None)} == {"library", "voices"}, "a signed-out window has no account to read, only the server's topics"


def test_a_stream_further_behind_than_the_log_hears_everything():
    start = changes.resume_from(None)
    for _ in range(changes._LOG_MAX + 5):
        changes.announce("settings", "bob")
    assert {c["topic"] for c in _heard(start, "alice")} == {"settings", "saved", "library", "debuglog", "voices"}


def test_one_change_said_once_however_often_it_was_announced():
    start = changes.resume_from(None)
    for _ in range(3):
        changes.announce("settings", "alice", "tab-1")
    assert _heard(start, "alice") == [{"topic": "settings", "by": "tab-1"}]


def test_the_library_is_everyone_s_to_hear():
    start = changes.resume_from(None)
    changes.announce("library", None)
    assert _heard(start, "alice") == [{"topic": "library", "by": None}]
    assert _heard(start, None) == [{"topic": "library", "by": None}]


def test_the_voices_are_everyone_s_to_hear_and_a_pick_is_one_account_s():
    start = changes.resume_from(None)
    changes.announce("voices", None)
    assert _heard(start, None) == [{"topic": "voices", "by": None}]
    assert _heard(start, "alice") == [{"topic": "voices", "by": None}]
    mid = changes.resume_from(None)
    changes.announce("voices", "alice", "tab-1")
    assert _heard(mid, "alice") == [{"topic": "voices", "by": "tab-1"}]
    assert _heard(mid, "bob") == [] and _heard(mid, None) == []


def test_a_signed_out_window_never_hears_an_account_s_changes():
    start = changes.resume_from(None)
    changes.announce("saved", "alice")
    assert _heard(start, None) == []


def test_the_library_is_announced_only_when_what_it_holds_changed(monkeypatch):
    from zimi import server

    monkeypatch.setattr(server, "_listing_seen", None)
    monkeypatch.setattr(server, "_zim_list_cache", None)
    one = [{"name": "a", "file": "a.zim", "size_bytes": 1, "entries": 5, "title": "A"}]
    start = changes.resume_from(None)
    server._set_listing(one)
    assert _heard(start, None) == [], "the first listing at startup is no change"
    server._set_listing([dict(one[0], title="A, retitled")])
    assert _heard(start, None) == [], "a rescan that found the same files"
    server._set_listing(one + [{"name": "b", "file": "b.zim", "size_bytes": 2, "entries": 9}])
    assert _heard(start, None) == [{"topic": "library", "by": None}]
    again = changes.resume_from(None)
    server._set_listing(one)
    assert _heard(again, None) == [{"topic": "library", "by": None}], "a ZIM removed"


def test_a_zim_replaced_by_one_of_the_same_name_and_size_is_announced(monkeypatch):
    """A replacement under the same file name can come out the same size with the same entry count (one word of an
    article changed, compressed). The scan stamps updated_at when the file changed on disk, and the windows compare that
    (app.js _zimIdentity): the announcement has to follow the same fact, or no window hears it."""
    from zimi import server

    monkeypatch.setattr(server, "_listing_seen", None)
    monkeypatch.setattr(server, "_zim_list_cache", None)
    one = {"name": "a", "file": "a_2026-10.zim", "size_bytes": 61062, "entries": 1, "updated_at": None}
    server._set_listing([one])
    start = changes.resume_from(None)
    server._set_listing([dict(one, updated_at=1781000000.5)])
    assert _heard(start, None) == [{"topic": "library", "by": None}]


def test_each_change_has_its_own_place_so_a_drop_after_one_loses_none():
    start = changes.resume_from(None)
    changes.announce("settings", "alice", "tab-1")
    changes.announce("saved", "alice", "tab-1")
    latest, marked = changes.wait_marked(start, "alice", 0)
    assert [c["topic"] for _, c in marked] == ["settings", "saved"]
    first, last = marked[0][0], marked[-1][0]
    assert start < first < last == latest
    # a stream that heard the first and dropped resumes right after it, and still hears the second
    assert [c["topic"] for c in changes.wait(first, "alice", 0)[1]] == ["saved"]
