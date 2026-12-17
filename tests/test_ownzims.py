"""Zimi's own ZIMs (zimi/ownzims.py): real ZIM files committed in the package,
built from source by ``python -m zimi.ownzims``, served as the library's last
tier and downloadable for any reader.

Eric, 2026-10-16: "When we do arcade I want that and almanac quietly converted
to zim files in the repo that we load ... Other readers can open and use
them." And 2026-10-24: "Why have Zimi build the game zim instead of it
coming with the repo (ie a file others can download easily for their own
viewers)"

Run: pytest tests/test_ownzims.py -v
"""

import datetime
import os
import shutil

import pytest
from libzim.reader import Archive

from zimi import ownzims, server

GAMES = os.path.join(ownzims.SOURCE_ROOT, "games")

# The ZIMs' source folders are in a repo checkout, not in an installed package (ownzims.main() says the same and returns 2).
pytestmark = pytest.mark.skipif(not os.path.isdir(GAMES), reason="no ZIM source folders here: not a repo checkout")


# What the build-logic tests need of the source: a build of all 386 files is 13 seconds (libzim indexing them), of these six
# under 5. One test builds the whole source (`full_home`); the rest are about when a build happens and what it replaces,
# which a small source shows the same.
_SMALL = ("index.html", "zimi.txt", "games.css", "icon.png", "about.html", "games.json")


def _home(tmp_path, monkeypatch, ignore):
    zims, data, src = tmp_path / "zims", tmp_path / "data", tmp_path / "src"
    zims.mkdir()
    shutil.copytree(GAMES, src / "games", ignore=ignore)
    monkeypatch.setattr(server, "ZIM_DIR", str(zims))
    monkeypatch.setattr(ownzims, "SOURCE_ROOT", str(src))
    monkeypatch.setattr(ownzims, "OUT_DIR", str(data))
    monkeypatch.delenv("ZIMI_BUILTIN_ZIMS", raising=False)
    return {"zims": zims, "data": data, "src": src / "games", "own": ownzims.OWN[0]}


@pytest.fixture
def home(tmp_path, monkeypatch):
    """An empty library, an empty place to build into, and a copy of the ZimiGames' source (six of its files) to
    change freely."""
    return _home(tmp_path, monkeypatch, lambda d, names: [n for n in names if d == GAMES and n not in _SMALL])


@pytest.fixture
def full_home(tmp_path, monkeypatch):
    """The same with the whole source."""
    return _home(tmp_path, monkeypatch, None)


def test_zimigames_is_a_real_zim_any_reader_opens(full_home):
    home = full_home
    path = ownzims.build(home["own"])
    month = datetime.date.today().strftime("%Y-%m")
    assert path == os.path.join(str(home["data"]), "zimi_games_%s.zim" % month)
    assert server._zim_base_name(os.path.basename(path)) == "zimi_games", "served without the month"
    a = Archive(path)
    assert a.main_entry.get_item().path == "index.html"
    assert a.get_metadata("Title").decode() == "Zimi Games"
    assert a.get_metadata("Language").decode() == "eng"
    assert a.get_metadata("Creator").decode() == "Zimi"
    tags = a.get_metadata("Tags").decode().split(";")
    assert tags[0] == "_category:games" and "_category:other" not in tags
    assert a.has_illustration(48)
    assert not a.has_entry_by_path(
        "zimi.txt"
    ), "the sidecar describes the ZIM, it is not in it"


def test_built_once_then_skipped_until_the_folder_changes(home):
    own = home["own"]
    first = ownzims.build(own)
    stamp = open(first + ".source").read()
    assert ownzims.build(own) is None, "same folder: nothing is built"
    (home["src"] / "index.html").write_text(
        "<!doctype html><title>Changed</title><p>changed</p>", encoding="utf-8"
    )
    assert not ownzims.fresh(own), "a changed source makes the built file stale"
    assert ownzims.build(own) == first, "a changed file builds it again"
    assert ownzims.fresh(own)
    assert open(first + ".source").read() != stamp
    assert not [
        n
        for n in os.listdir(os.path.dirname(first))
        if ".new" in n or n.endswith(".tmp")
    ]


def test_a_new_month_replaces_last_months_file(home):
    """The month is when the content changed: last month's build is current
    until the source changes, then the new build takes this month's name and
    the old file goes, so one file per ZIM is ever committed."""
    own = home["own"]
    first = ownzims.build(own)
    old = os.path.join(str(home["data"]), "zimi_games_2000-01.zim")
    os.rename(first, old)
    os.rename(first + ".source", old + ".source")
    assert ownzims.zim_path(own) == old and ownzims.fresh(own)
    assert ownzims.build(own) is None, "an old month with the same source is current"
    assert ownzims.category_of(old) == "Zimi"
    (home["src"] / "index.html").write_text("<!doctype html><title>New</title><p>new</p>", encoding="utf-8")
    assert ownzims.build(own) == first
    assert sorted(os.listdir(str(home["data"]))) == sorted(
        [os.path.basename(p) for p in (first, first + ".source")] + [ownzims.PINS_FILE]
    )
    assert ownzims.pins()["zimi_games"]["file"] == os.path.basename(first), "the pin follows the new file"


def test_a_second_release_in_one_month_takes_the_next_letter(home, monkeypatch):
    """Within a month the name holds while unreleased (dev rebuilds), and the
    first change after a release takes Kiwix's next letter: 2026-10, 2026-10a."""
    own = home["own"]
    first = ownzims.build(own)
    src = home["src"] / "index.html"
    src.write_text("<!doctype html><title>Two</title><p>two</p>", encoding="utf-8")
    monkeypatch.setattr(ownzims, "_released", lambda path: False)
    assert ownzims.build(own) == first, "unreleased: same name, new bytes"
    monkeypatch.setattr(ownzims, "_released", lambda path: True)
    src.write_text("<!doctype html><title>Three</title><p>three</p>", encoding="utf-8")
    second = ownzims.build(own)
    assert second == first[: -len(".zim")] + "a.zim"
    assert ownzims.zim_path(own) == second and ownzims.category_of(second) == "Zimi"
    assert not os.path.exists(first), "one file per ZIM"
    assert server._zim_base_name(os.path.basename(second)) == "zimi_games"


def test_the_hash_is_the_same_everywhere_and_sees_names_and_bytes(home):
    h = ownzims.source_hash(str(home["src"]))
    assert h == ownzims.source_hash(str(home["src"]))
    (home["src"] / "games.css").rename(home["src"] / "games2.css")
    assert ownzims.source_hash(str(home["src"])) != h, "a renamed file is a change"


def test_a_failed_build_leaves_the_last_good_one_serving(home, monkeypatch):
    path = ownzims.build(home["own"])
    good = os.path.getsize(path)
    (home["src"] / "index.html").write_text("<p>new</p>", encoding="utf-8")

    def boom(*a, **k):
        raise RuntimeError("disk full")

    from zimi import creator

    monkeypatch.setattr(creator, "create_folder_zim", boom)
    with pytest.raises(RuntimeError):
        ownzims.build(home["own"])
    assert os.path.getsize(path) == good


def test_a_copy_in_the_library_only_wins_as_a_newer_edition(home):
    """The package's file is Zimi's own; a same-name file in the library is an ordinary ZIM,
    served only when it is a strictly newer edition (the package's links and strings go
    with its own build). tests/test_own_zim_copy.py covers delete and removal."""
    ownzims.build(home["own"])
    zims = server._scan_zim_files()
    assert zims["zimi_games"].startswith(str(home["data"]))
    src = ownzims.zim_path(home["own"])
    for name in ("zimi_games.zim", "zimi_games_2020-01.zim"):  # no date, an older one
        mine = home["zims"] / name
        shutil.copy(src, mine)
        assert server._scan_zim_files()["zimi_games"] == src, name
        mine.unlink()
    newer = home["zims"] / "zimi_games_2099-01.zim"
    shutil.copy(src, newer)
    assert server._scan_zim_files()["zimi_games"] == str(newer)


def test_off_serves_none(home, monkeypatch):
    ownzims.build(home["own"])
    monkeypatch.setenv("ZIMI_BUILTIN_ZIMS", "0")
    assert ownzims.zim_paths() == []
    assert "zimi_games" not in server._scan_zim_files()


def test_every_own_zim_is_committed_in_the_package():
    for own in ownzims.OWN:
        folder = os.path.join(os.path.dirname(ownzims.__file__), "builtin", own.folder)
        assert os.path.isfile(os.path.join(folder, "index.html")), own
        assert os.path.isfile(os.path.join(folder, "zimi.txt")), own
        assert os.path.isfile(ownzims.zim_path(own)), own
        Archive(ownzims.zim_path(own))  # opens: a real ZIM, not an LFS pointer
    with open(
        os.path.join(os.path.dirname(server.__file__), "..", "pyproject.toml")
    ) as f:
        assert '"builtin/*.zim"' in f.read(), "pip installs must carry the built ZIMs"


def test_on_home_under_its_own_section_never_as_something_you_made(home):
    """ZimiGames (then the Arcade) sat under Created with a Folder badge, as if the person had
    packed it: its section comes from OWN, and its tag tells provenance it
    ships with Zimi."""
    from zimi import http as zhttp

    path = ownzims.build(home["own"])
    assert ownzims.category_of(path) == "Zimi"
    assert server._effective_category("zimi_games", path) == "Zimi"
    assert ownzims.category_of(str(home["zims"] / "zimi_games.zim")) is None, "only Zimi's own copy"
    a = Archive(path)
    meta = {k: a.get_metadata(k).decode() for k in ("Tags", "Scraper") if k in a.metadata_keys}
    assert ownzims.OWN_TAG in meta["Tags"].split(";")
    assert zhttp._zimi_kind(meta) is None


def test_the_committed_zims_are_the_pinned_bytes():
    """A download, Kiwix and Zimi all get these bytes: pins.json names each file and its sha256, and every install
    kind ships the committed file. Their source may be ahead of them; that is checked only on a ZIM release."""
    assert ownzims.pin_problems() == []


def _git(cwd, *args):
    import subprocess

    subprocess.run(
        ("git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null") + args,
        cwd=cwd, check=True, capture_output=True, timeout=60,
    )


@pytest.fixture
def pinned(home, monkeypatch):
    """``home`` with the Games built, pinned and committed in a git repo of its own (the base a pull request is
    compared with); OWN is the Games alone, so main() needs no Almanac source."""
    monkeypatch.setattr(ownzims, "OWN", (home["own"],))
    home["path"] = ownzims.build(home["own"])
    data = str(home["data"])
    _git(data, "init", "-q")
    _git(data, "add", "-A")
    _git(data, "commit", "-q", "-m", "base")
    return home


def _change_source(home, text):
    (home["src"] / "index.html").write_text("<!doctype html><title>%s</title><p>%s</p>" % (text, text), encoding="utf-8")


def test_a_build_pins_the_file_it_wrote(pinned):
    pin = ownzims.pins()["zimi_games"]
    assert pin["file"] == os.path.basename(pinned["path"])
    import hashlib

    with open(pinned["path"], "rb") as f:
        assert pin["sha256"] == hashlib.sha256(f.read()).hexdigest()
    assert ownzims.pin_problems() == []
    assert ownzims.main(["--pins"]) == 0


def test_bytes_that_are_not_the_pinned_ones_fail(pinned, capsys):
    with open(pinned["path"], "ab") as f:
        f.write(b"\0")
    assert ownzims.pin_problems() == ["zimi_games: %s's bytes are not the pinned ones" % os.path.basename(pinned["path"])]
    assert ownzims.main(["--pins", "--since", "HEAD"]) == 1
    assert "not the pinned ones" in capsys.readouterr().out


def test_a_committed_file_the_pin_does_not_name_fails(pinned):
    os.rename(pinned["path"], pinned["path"].replace(".zim", "z.zim"))
    assert "the pin names" in ownzims.pin_problems()[0]
    os.remove(ownzims.pins_path())
    assert ownzims.pin_problems() == ["zimi_games has no pin in pins.json"]


def test_source_ahead_of_the_file_passes_while_the_pin_is_unchanged(pinned):
    """A pull request that edits the source and commits no ZIM: the pinned file still ships, and passes."""
    _change_source(pinned, "ahead")
    assert not ownzims.fresh(pinned["own"]), "the source is ahead of the committed file"
    assert ownzims.main(["--check"]) == 1
    assert not ownzims.pin_changed("HEAD")
    assert ownzims.main(["--pins", "--since", "HEAD"]) == 0


def test_a_changed_pin_checks_the_file_against_its_source(pinned, capsys):
    """A ZIM release: the rebuild rewrites the pin, and then the file must be the source's as it is now."""
    _change_source(pinned, "release")
    assert ownzims.build(pinned["own"]) == pinned["path"], "same month and unreleased: same name, new bytes"
    assert ownzims.pin_changed("HEAD")
    assert ownzims.main(["--pins", "--since", "HEAD"]) == 0
    assert "checking the files against their source" in capsys.readouterr().out
    _change_source(pinned, "after the build")
    assert ownzims.main(["--pins", "--since", "HEAD"]) == 1, "a changed pin whose file is older than its source"
    assert "older than its source" in capsys.readouterr().out


def test_display_title_drops_the_brand_suffix():
    from zimi import ownzims
    from zimi.server import _own_display_title
    assert ownzims.display_title("Zimi Games") == "Games"
    assert ownzims.display_title("Wikipedia") == "Wikipedia"
    assert _own_display_title("Zimi Almanac", "a;zimi:own") == "Almanac"
    assert _own_display_title("Zimi Foo", "a;b") == "Zimi Foo"


def test_articles_line_decides_what_random_and_search_can_land_on():
    # Kiwix's Random landed on puzzle docs, licences and ZimCity's engine notes:
    # zimi.txt's Articles line now names the pages that are articles.
    from zimi.folderfiles import article_rule

    games = article_rule("index.html *.html puzzles/*.html !about.html !puzzles.html")
    assert games("chess.html") and games("puzzles/loopy.html") and games("index.html")
    for not_one in ("about.html", "puzzles.html", "puzzles/doc/loopy.html", "OFL-Barlow.txt", "zimcity/ENGINE.md"):
        assert not games(not_one), not_one
    assert article_rule(None)("anything/at/all.html")


def test_exclusions_alone_leave_every_other_page_an_article():
    from zimi.folderfiles import article_rule, parse_sidecar

    rule = article_rule("!private/*")
    assert rule("page.html") and not rule("private/a")
    listed = parse_sidecar('{"articles": ["*.html", "!about.html"], "tags": ["a", "b"]}', ("articles", "tags"), as_json=True)
    assert listed == {"articles": "*.html !about.html", "tags": "a, b"}


def test_the_built_own_zims_offer_only_real_pages_as_articles():
    for own in ownzims.OWN:
        a = Archive(ownzims.zim_path(own))
        seen = {a.get_random_entry().path for _ in range(600)}
        assert all(p.endswith(".html") and "/doc/" not in p for p in seen), (own.name, sorted(seen))


def test_build_file_carries_zimis_version_and_the_year(monkeypatch):
    from zimi import ownzims, zimwriter
    from zimi.server import ZIMI_VERSION

    seen = {}
    monkeypatch.setattr(zimwriter, "make_asset_item", lambda path, mime, data: seen.update({path: data}) or path)

    class Creator:
        def add_item(self, item):
            pass

    ownzims.with_build_year()(Creator())
    body = seen[ownzims.BUILD_FILE].decode()
    assert "ZIMI_BUILT_VERSION = '%s'" % ZIMI_VERSION in body and "ZIMI_BUILT_YEAR" in body


# A library knows a newer copy of the same book by its Name (ownzims.family_of, Kiwix's own library), so the committed
# files keep the Names their first editions shipped with.
SHIPPED_NAMES = {"zimi_games": "zimi_eng_games", "zimi_almanac": "zimi_eng_zimi_almanac"}


@pytest.mark.parametrize("own", ownzims.OWN, ids=lambda o: o.name)
def test_each_own_zim_keeps_the_name_it_first_shipped_with(own):
    path = ownzims.zim_path(own)
    assert path, "no committed %s" % own.name
    assert Archive(path).get_metadata("Name").decode("utf-8") == SHIPPED_NAMES[own.name]
