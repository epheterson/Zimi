"""The apps row can be turned off for everyone (ZIMI_APPS, or the switch in
Server settings) or for one signed-in person (their account's preferences).
Never per browser. On by default, every one of them: Zimipedia was a preview,
on only when named, until its reader (1.12). Eric, 2026-09-19: "If folks don't want
apps we might want some way to like limit them entirely and/or per user
probably on by default is okay" and "Not per browser only per user or server".

Run: pytest tests/test_apps_switch.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import zimi.manage as manage  # noqa: E402
import zimi.server as srv  # noqa: E402
from zimi import http, users  # noqa: E402


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "ZIMI_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("ZIMI_APPS", raising=False)
    yield tmp_path


@pytest.mark.parametrize("value,expected", [("1", True), ("yes", True), ("0", False), ("false", False), ("OFF", False), (" no ", False)])
def test_the_env_var_has_the_last_word(data_dir, monkeypatch, value, expected):
    monkeypatch.setenv("ZIMI_APPS", value)
    assert srv.apps_enabled() is expected
    assert srv.set_apps_enabled(not expected) == (None, "env_locked")
    assert srv.apps_enabled() is expected


def test_on_by_default_and_the_server_switch_sticks(data_dir):
    assert srv.apps_enabled() is True
    assert srv.set_apps_enabled(False) == (False, None)
    assert srv.apps_enabled() is False
    assert manage._read_app_update_prefs()["apps"] is False
    assert srv.set_apps_enabled(True) == (True, None)
    assert srv.apps_enabled() is True


def test_the_shell_is_stamped_only_when_off():
    on = http._index_content(True)
    off = http._index_content(False)
    assert "data-zimi-apps" not in on
    assert off.count('<body data-zimi-apps="0">') == 1
    assert off.replace('<body data-zimi-apps="0">', "<body>", 1) == on
    some = http._index_content(frozenset(["reddot", "maps"]))
    assert some.count('<body data-zimi-apps="maps,reddot">') == 1
    assert http._index_content(srv.APPS_DEFAULT) == on
    # Every app is the default again (Reddot is on since 1.14.0): no stamp.
    assert http._index_content(frozenset(srv.APP_NAMES)) == on


# Zimipedia, with its reader, is on by default like the others (1.12);
# Reddot was opt-in from 1.13.1 and is on again from 1.14.0 (home shows an
# app only when a ZIM gives it something).
DEFAULT = set(srv.APP_NAMES)


def test_every_app_is_on_by_default_reddot_included():
    assert srv.APPS_OPT_IN == frozenset()
    assert srv.APPS_DEFAULT == frozenset(DEFAULT)


@pytest.mark.parametrize("value", [None, "", "1", "on", "all", "true"])
def test_the_default_and_all_offer_zimipedia(data_dir, monkeypatch, value):
    if value is not None:
        monkeypatch.setenv("ZIMI_APPS", value)
    assert srv.apps_shown() == frozenset(DEFAULT)
    assert "wiki" in srv.apps_shown()
    assert srv.apps_stamp(srv.apps_shown()) is None


def test_a_saved_all_offers_zimipedia_and_a_saved_list_without_it_does_not(data_dir):
    assert srv.set_apps_enabled(True) == (True, None)
    assert manage._read_app_update_prefs()["apps"] is True
    assert "wiki" in srv.apps_shown()
    assert srv.set_apps_enabled(["maps", "books"]) == (True, None)
    assert "wiki" not in srv.apps_shown()
    assert srv.apps_stamp(srv.apps_shown()) == "maps,books"


def test_a_list_naming_wiki_offers_it(data_dir, monkeypatch):
    monkeypatch.setenv("ZIMI_APPS", "maps,wiki")
    assert srv.apps_shown() == frozenset({"maps", "wiki"})
    assert srv.apps_stamp(srv.apps_shown()) == "maps,wiki"
    # An account's "all" is everything the server offers.
    assert srv.user_apps_shown(True) == frozenset({"maps", "wiki"})
    assert http._prefs_reply({"apps": True}) == {"apps": True, "shown": ["maps", "wiki"]}


def test_the_default_shell_carries_no_stamp(data_dir):
    """No stamp is what the client reads as the default apps, Zimipedia
    among them (the client half is tests/test_apps_optin.cjs)."""
    assert http._index_content(srv.apps_shown()) == http._index_content(True)
    assert "data-zimi-apps" not in http._index_content(srv.apps_shown())


@pytest.mark.parametrize(
    "value,shown",
    [
        ("maps,tube", {"maps", "tube"}),
        (" Reddot , maps ", {"maps", "reddot"}),
        ("maps,bogus", {"maps"}),
        ("maps,earth", {"maps"}),  # a dev build retired app id is ignored
        ("all", DEFAULT),
        ("maps,tube,exchange,reddot,wiki,books,dictionary,games,almanac", set(srv.APP_NAMES)),
        ("none", set()),
        (["exchange"], {"exchange"}),
        (True, DEFAULT),
        (False, set()),
    ],
)
def test_each_app_can_be_offered_or_not(data_dir, monkeypatch, value, shown):
    if isinstance(value, str):
        monkeypatch.setenv("ZIMI_APPS", value)
        assert srv.apps_shown() == frozenset(shown)
        assert srv.apps_enabled() is bool(shown)
        assert srv.set_apps_enabled(True) == (None, "env_locked")
    else:
        assert srv.set_apps_enabled(value) == (bool(shown), None)
        assert srv.apps_shown() == frozenset(shown)
        saved = manage._read_app_update_prefs()["apps"]
        assert saved is (True if shown == DEFAULT else False) if isinstance(saved, bool) else saved == sorted(shown, key=srv.APP_NAMES.index)


def test_a_saved_list_is_in_the_apps_order(data_dir):
    assert srv.set_apps_enabled(["reddot", "maps"]) == (True, None)
    assert manage._read_app_update_prefs()["apps"] == ["maps", "reddot"]
    assert srv.apps_stamp(srv.apps_shown()) == "maps,reddot"
    assert srv.apps_stamp(frozenset()) == "0"
    assert srv.apps_stamp(True) is None


def test_an_account_keeps_only_what_the_server_offers(data_dir, monkeypatch):
    assert srv.user_apps_shown(None) == srv.APPS_DEFAULT
    assert srv.user_apps_shown(["tube", "maps"]) == frozenset(["tube", "maps"])
    assert srv.user_apps_shown(False) == frozenset()
    monkeypatch.setenv("ZIMI_APPS", "maps")
    assert srv.user_apps_shown(["tube", "maps"]) == frozenset(["maps"])
    assert http._prefs_reply({"apps": ["tube"]}) == {"apps": False, "shown": []}
    assert http._prefs_reply({}) == {"apps": True, "shown": ["maps"]}


def test_a_users_preference_lives_with_their_account(data_dir, monkeypatch):
    monkeypatch.setattr(users, "_userdata_dir", lambda: str(data_dir / "users"))
    os.makedirs(str(data_dir / "users"), exist_ok=True)
    blob = users.load_user_data("eric")
    assert blob["preferences"] == {}
    blob["preferences"]["apps"] = False
    assert users.save_user_data("eric", blob) == (True, None)
    assert users.load_user_data("eric")["preferences"]["apps"] is False
    assert users.load_user_data("someone-else")["preferences"] == {}


def test_the_variable_is_tabled_for_the_environment_panel():
    from zimi import envinfo

    assert "ZIMI_APPS" in envinfo.VARS


# ---- from test_apps_setting_sticks.py ----
# Turning apps off holds across a refresh (#88).
#
# The shell carries the apps the server offers, and its ETag carries them too,
# but a revalidation was checked against the plain shell's ETag: a browser
# holding the every-app shell was told "304 Not Modified" after the apps were
# turned off, and a refresh brought them all back.
import json
import os
import sys
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tests.kit_nonlatin_redirect import TestNonLatinRedirect  # noqa: E402


class TestAppsSettingSticks(TestNonLatinRedirect):
    def _get(self, path, headers=None):
        req = urllib.request.Request(self._base + path, headers=headers or {})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.headers, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.headers, ""

    def _set_apps(self, shown):
        req = urllib.request.Request(
            self._base + "/manage/apps", data=json.dumps({"shown": shown}).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(req) as r:
            return json.load(r)

    def test_a_refresh_after_turning_apps_off_gets_the_new_shell(self):
        from zimi import server as srv
        from zimi import manage

        saved = manage._read_app_update_prefs().get("apps")
        try:
            # Every app a server offers by default (Zimipedia only when named).
            every = [n for n in srv.APP_NAMES if n in srv.APPS_DEFAULT]
            self._set_apps(every)
            status, headers, body = self._get("/")
            every_app = headers["ETag"]
            self.assertNotIn("data-zimi-apps", body)
            self._set_apps([])
            status, headers, body = self._get("/", {"If-None-Match": every_app})
            self.assertEqual(status, 200)
            self.assertIn('data-zimi-apps="0"', body)
            # and the new shell is itself revalidated as unchanged
            status, _, _ = self._get("/", {"If-None-Match": headers["ETag"]})
            self.assertEqual(status, 304)
        finally:
            self._set_apps(every if saved is None or saved is True else saved)

    def test_whoami_carries_the_apps_the_shell_does(self):
        """Chrome's Back shows a shell it kept, stamped before the setting
        changed; every boot asks /whoami before it draws and takes the apps
        from there (#98)."""
        from zimi import server as srv
        from zimi import manage

        saved = manage._read_app_update_prefs().get("apps")
        every = [n for n in srv.APP_NAMES if n in srv.APPS_DEFAULT]
        try:
            self._set_apps(["books"])
            _, _, shell = self._get("/")
            self.assertIn('data-zimi-apps="books"', shell)
            self.assertEqual(json.loads(self._get("/whoami")[2])["apps"], "books")
            self._set_apps([])
            self.assertEqual(json.loads(self._get("/whoami")[2])["apps"], "0")
            self._set_apps(every)
            self.assertIsNone(json.loads(self._get("/whoami")[2])["apps"])
        finally:
            self._set_apps(every if saved is None or saved is True else saved)

    test_an_arabic_redirect_names_its_target = None
    test_a_cyrillic_redirect_names_its_target = None
    test_a_section_of_a_non_latin_page_is_a_redirect_too = None
    test_the_target_is_reachable_at_the_address_given = None


if __name__ == "__main__":
    unittest.main()
