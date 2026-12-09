"""The release build's pinned downloads: what the check asks for and what it calls broken (no network)."""

import io
import json
import os
import sys
import urllib.error

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import data_release as pins  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Resp:
    def __init__(self, length):
        self.headers = {"Content-Length": str(length)}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _opener(answers):
    def open_(req, timeout=None):
        assert req.get_method() == "HEAD"
        a = answers[req.full_url]
        if isinstance(a, int) and a >= 400:
            raise urllib.error.HTTPError(req.full_url, a, "x", {}, io.BytesIO())
        return _Resp(a)
    return open_


def test_a_single_file_pin_and_a_chunked_pin_name_every_download():
    one = {"tag": "v1", "file": "a.tar.gz", "size": 5}
    assert pins.pinned_files(one) == [("https://github.com/epheterson/Zimi/releases/download/v1/a.tar.gz", 5)]
    chunked = {"tag": "v2", "file": "t.zim", "chunks": [{"file": "t.zimaa", "size": 1}, {"file": "t.zimab"}]}
    assert [u.rsplit("/", 2)[1:] for u, _ in pins.pinned_files(chunked)] == [["v2", "t.zimaa"], ["v2", "t.zimab"]]
    assert [s for _, s in pins.pinned_files(chunked)] == [1, None]


@pytest.mark.parametrize("answer,size,ok", [(5, 5, True), (6, 5, False), (404, 5, False), (7, None, True)])
def test_a_pin_is_good_only_when_its_file_answers_with_its_size(answer, size, ok):
    url = "https://example.invalid/f"
    problem = pins.check(url, size, _opener({url: answer}))
    assert (problem is None) == ok, problem


def test_a_draft_release_pin_fails_the_check(tmp_path, capsys):
    pin = tmp_path / "almanac-craft.json"
    pin.write_text(json.dumps({"tag": "v9.9.9", "file": "c.tar.gz", "size": 3, "sha256": "x"}), encoding="utf-8")
    url = pins.pinned_files(json.loads(pin.read_text(encoding="utf-8")))[0][0]
    assert pins.verify([str(pin)], _opener({url: 404})) == 1
    assert "published release" in capsys.readouterr().out
    assert pins.verify([str(pin)], _opener({url: 3})) == 0


def test_the_shipped_pins_name_released_tags_not_the_version_being_made():
    """A pin to this checkout's own version is a draft while its build runs: the build gets a 404."""
    with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as f:
        version = next(line.split('"')[1] for line in f if line.startswith("version"))
    for path in pins.all_pin_files():
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                assert json.load(f)["tag"] != "v" + version, path
