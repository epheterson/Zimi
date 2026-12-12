"""A big EPUB read straight from its ZIM keeps a file open; releasing the
ZIM's handles (delete, replace) must let it go."""

import io
import os
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest  # noqa: E402

from zimi import epub, server, zimblob  # noqa: E402


def _fds():
    return len(os.listdir("/dev/fd"))


def _epub_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "META-INF/container.xml",
            '<container><rootfiles><rootfile full-path="c.opf"/></rootfiles></container>',
        )
        z.writestr(
            "c.opf",
            '<package xmlns="http://www.idpf.org/2007/opf"><metadata/><manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="a"/></spine></package>',
        )
        z.writestr("a.xhtml", "<html><body><p>x</p></body></html>")
    return buf.getvalue()


@pytest.mark.skipif(not os.path.isdir("/dev/fd"), reason="needs /dev/fd")
def test_release_zim_handles_closes_a_big_epubs_run_file(tmp_path, monkeypatch):
    path = tmp_path / "z.zim"
    data = _epub_bytes()
    path.write_bytes(data)
    epub._reset_for_tests()
    monkeypatch.setattr(server, "zim_allowed", lambda z: True)
    monkeypatch.setattr(server, "get_zim_files", lambda: {"z": str(path)})
    monkeypatch.setattr(
        epub, "_load", lambda zim, p: zimblob.RunFile(str(path), 0, len(data))
    )
    base = _fds()
    book = epub.book_in_zim("z", "b.epub")
    assert book is not None
    book.read("c.opf")
    assert _fds() > base
    server.release_zim_handles(["z"])
    assert _fds() == base
    epub._reset_for_tests()
