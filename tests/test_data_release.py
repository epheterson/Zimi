"""scripts/data_release.py: how a data pack is named, refused, published and pinned (no network: gh and the downloader are fakes).

Run: pytest tests/test_data_release.py -v
"""

import hashlib
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts")]

import data_release as dr  # noqa: E402

PACK = b"craft pack bytes " * 100
SHA = hashlib.sha256(PACK).hexdigest()
OLD_PIN = {"file": "almanac_craft_2026-11.tar.gz", "size": 5, "sha256": "ab" * 32, "tag": "v1.16.1"}


class World:
    """A fake GitHub: releases and their assets, plus what the fake gh was asked to do."""

    def __init__(self, assets=()):
        self.assets = [dict(a) for a in assets]   # {tag, name, size, digest}
        self.releases = {a["tag"] for a in self.assets}
        self.calls = []
        self.public = {}                           # url -> bytes served
        self.workflow = "if: startsWith(tag, 'v') && " + dr.PUBLISH_GATE   # the default branch's publish workflow

    def gh(self, *args, check=True):
        self.calls.append(args)
        out, rc = "", 0
        if args[:2] == ("release", "view"):
            rc = 0 if args[2] in self.releases else 1
        elif args[:2] == ("release", "create"):
            self.releases.add(args[2])
        elif args[:2] == ("release", "upload"):
            for path in args[args.index("--repo") + 2:]:
                data = open(path, "rb").read()
                self.assets.append({"tag": args[2], "name": os.path.basename(path), "size": len(data),
                                    "digest": "sha256:" + hashlib.sha256(data).hexdigest()})
                self.public[dr.maxi.RELEASE_URL.format(tag=args[2], file=os.path.basename(path))] = data
        elif args[0] == "api" and args[1].endswith(dr.PUBLISH_WORKFLOW):
            out = self.workflow
        elif args[0] == "api":
            out = "\n".join("\t".join([a["tag"], a["name"], str(a["size"]), a["digest"]]) for a in self.assets)
        return subprocess.CompletedProcess(args, rc, out, "")

    def fetch(self, url):
        data = self.public[url]
        return len(data), hashlib.sha256(data).hexdigest()

    def writes(self):
        return [c for c in self.calls if c[:2] in (("release", "create"), ("release", "upload"))]


@pytest.fixture
def env(tmp_path, monkeypatch):
    pin = tmp_path / "almanac-craft.json"
    pin.write_text(json.dumps(OLD_PIN), encoding="utf-8")
    monkeypatch.setitem(dr.PACKS, "craft", str(pin))
    pack = tmp_path / "built.tar.gz"
    pack.write_bytes(PACK)
    world = World([{"tag": "v1.16.1", "name": OLD_PIN["file"], "size": 5, "digest": "sha256:" + OLD_PIN["sha256"]}])
    monkeypatch.setattr(dr, "gh", world.gh)
    return world, pin, pack, tmp_path


def plan_of(env, **kw):
    world, pin, pack, tmp = env
    return dr.build_plan("craft", str(pack), dr.release_assets(), str(tmp / "out"), **kw)


def test_a_new_pack_takes_the_next_letter_of_the_month_and_a_tag_without_v(env):
    plan = plan_of(env)
    shipped = {OLD_PIN["file"]}   # the bare month is the first name; once shipped, the next is "a"
    assert dr.maxi.unshipped_month(("almanac_craft",), shipped, today="2026-11") == "2026-11a"
    assert dr.maxi.unshipped_month(("almanac_craft",), set(), today="2026-11") == "2026-11"
    assert plan["files"][0]["name"] == "almanac_craft_%s.tar.gz" % plan["label"]
    assert plan["tag"] == "data-almanac-craft-" + plan["label"]
    assert not plan["tag"].startswith("v")


def test_the_letter_follows_what_releases_hold():
    held = [{"name": "almanac_craft_2026-11.tar.gz"}, {"name": "almanac_craft_2026-11a.tar.gz"}, {"name": "other_2026-11b.tar.gz"}]
    assert dr.maxi.unshipped_month(("almanac_craft",), {a["name"] for a in held}, today="2026-11") == "2026-11b"
    assert dr.choose_label("almanac_craft", held, month="2026-12x") == "2026-12x"
    with pytest.raises(SystemExit):
        dr.choose_label("almanac_craft", held, month="Nov 2026")


def test_a_name_held_with_other_contents_is_refused(env):
    world = env[0]
    plan = plan_of(env, month="2026-11")      # the name the old pack already holds
    assert plan["files"][0]["name"] == OLD_PIN["file"]
    assert any("never replaced" in p for p in plan["problems"])
    assert dr.publish(plan, yes=True, fetch=world.fetch) == 1
    assert world.writes() == []
    # an asset GitHub reports no digest for is never taken for a match
    world.assets[0]["digest"] = ""
    assert plan_of(env, month="2026-11")["problems"]


def test_a_dry_run_prints_the_commands_and_changes_nothing(env, capsys):
    world, pin, pack, tmp = env
    before = pin.read_text(encoding="utf-8")
    plan = plan_of(env)
    assert dr.publish(plan, yes=False, fetch=world.fetch) == 0
    text = capsys.readouterr().out
    assert "gh release create %s" % plan["tag"] in text and "gh release upload %s" % plan["tag"] in text
    assert "Dry run" in text and plan["files"][0]["name"] in text
    assert world.writes() == [] and pin.read_text(encoding="utf-8") == before


def test_publish_uploads_checks_the_public_copy_and_writes_a_pin_that_matches_the_file(env):
    world, pin, pack, tmp = env
    plan = plan_of(env)
    assert dr.publish(plan, yes=True, fetch=world.fetch) == 0
    written = json.loads(pin.read_text(encoding="utf-8"))
    assert written == {"file": plan["files"][0]["name"], "size": len(PACK), "sha256": SHA, "tag": plan["tag"]}
    assert not written["tag"].startswith("v") and written["file"] != OLD_PIN["file"]
    assert dr.pinned_files(written)[0][0] in world.public


def test_no_release_is_created_while_the_default_branchs_publish_workflow_would_run_for_it(env, capsys):
    world, pin, pack, tmp = env
    world.workflow = "on:\n  release:\n    types: [published]\n"   # no gate: a pre-release would start the publish jobs
    assert dr.publish(plan_of(env), yes=True, fetch=world.fetch) == 1
    assert "refused" in capsys.readouterr().out
    assert not world.writes() and json.loads(pin.read_text(encoding="utf-8")) == OLD_PIN


def test_a_copy_that_is_not_whole_at_the_public_url_leaves_the_old_pin(env, capsys):
    world, pin, pack, tmp = env
    before = pin.read_text(encoding="utf-8")
    plan = plan_of(env)
    assert dr.publish(plan, yes=True, fetch=lambda url: (len(PACK) - 1, "0" * 64)) == 1
    assert pin.read_text(encoding="utf-8") == before and "not written" in capsys.readouterr().out


def test_running_it_again_resumes_without_a_second_upload_or_a_new_name(env):
    world, pin, pack, tmp = env
    first = plan_of(env)
    assert dr.publish(first, yes=True, fetch=world.fetch) == 0
    writes = len(world.writes())
    pin.write_text(json.dumps(OLD_PIN), encoding="utf-8")       # the pin was lost: resume from the release
    second = plan_of(env)
    assert (second["label"], second["tag"]) == (first["label"], first["tag"])
    assert second["files"][0]["held"] and not second["problems"]
    assert dr.publish(second, yes=True, fetch=world.fetch) == 0
    assert len(world.writes()) == writes
    assert json.loads(pin.read_text(encoding="utf-8"))["sha256"] == SHA
    # a half-done publish (release created, nothing uploaded) is finished, not recreated
    world2 = World()
    world2.releases.add(first["tag"])
    dr.gh = world2.gh
    third = dr.build_plan("craft", str(pack), dr.release_assets(), str(tmp / "out2"), month=first["label"])
    assert dr.publish(third, yes=True, fetch=world2.fetch) == 0
    assert [c[:2] for c in world2.writes()] == [("release", "upload")]


def last_two_released_pins():
    """(tag, pin) for each pin file in the last two version tags (a tag without that pin, or no tags at all, is skipped)."""
    tags = subprocess.run(["git", "tag", "--list", "v*", "--sort=-v:refname"], cwd=ROOT, capture_output=True, text=True).stdout.split()[:2]
    pins = []
    for tag in tags:
        for name in ("almanac-craft.json", "almanac-tiles.json"):
            shown = subprocess.run(["git", "show", "%s:zimi/assets/%s" % (tag, name)], cwd=ROOT, capture_output=True, text=True)
            if shown.returncode == 0:
                pins.append((tag, name, json.loads(shown.stdout)))
    return pins


def test_the_pins_of_the_last_two_releases_are_never_touched_by_a_publish(env):
    old = last_two_released_pins()
    if not old:
        pytest.skip("no release tags in this checkout")
    world, pin, pack, tmp = env
    for _, name, p in old:
        for f, size, sha in dr.pin_parts(p):
            world.assets.append({"tag": p["tag"], "name": f, "size": size or 0, "digest": "sha256:" + sha})
    plan = plan_of(env)
    assert not plan["problems"]
    for tag, name, p in old:
        assert plan["pin"]["file"] != p["file"] and plan["tag"] != p["tag"], (tag, name)
        assert plan["pin"]["sha256"] != p["sha256"]
    assert dr.publish(plan, yes=True, fetch=world.fetch) == 0
    old_names = {f for _, _, p in old for f, _, _ in dr.pin_parts(p)}
    old_tags = {p["tag"] for _, _, p in old}
    for call in world.writes():
        assert call[2] not in old_tags and not (old_names & {os.path.basename(a) for a in call[3:]})
    assert not any(a[0] == "release" and a[1] in ("delete", "edit", "delete-asset") for a in world.calls)


def test_verify_reads_every_pin_and_deep_checks_the_contents(tmp_path, capsys):
    pin = tmp_path / "p.json"
    pin.write_text(json.dumps(dict(OLD_PIN, size=len(PACK), sha256=SHA)), encoding="utf-8")
    url = dr.pinned_files(json.loads(pin.read_text(encoding="utf-8")))[0][0]

    class Resp:
        headers = {"Content-Length": str(len(PACK))}
        def __enter__(self): return self
        def __exit__(self, *a): return False

    opener = lambda req, timeout=None: Resp()
    assert dr.verify([str(pin)], opener) == 0
    assert dr.verify([str(pin)], opener, deep=True, fetch=lambda u: (len(PACK), SHA)) == 0
    assert dr.verify([str(pin)], opener, deep=True, fetch=lambda u: (len(PACK), "0" * 64)) == 1
    assert url in capsys.readouterr().out


def test_every_shipped_pin_is_a_pin_and_names_a_dated_file():
    pins = dr.all_pin_files()
    assert {os.path.basename(p) for p in pins} >= {"almanac-craft.json", "almanac-tiles.json"}
    for p in pins:
        dr.split_name(dr.read_pin(p)["file"])
