"""zimblob's descriptors: a read opens only the chunks of a split book it
touches, and a RunFile keeps one handle across reads and lets it go on close."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest  # noqa: E402

from zimi import zimblob, zimparts  # noqa: E402

CHUNK = 1000
CHUNKS = 12


@pytest.fixture
def book(tmp_path, monkeypatch):
    data = bytes(i % 251 for i in range(CHUNK * CHUNKS))
    names = zimparts._chunk_names(str(tmp_path / "b.zimaa"))
    for i in range(CHUNKS):
        with open(names[i], "wb") as f:
            f.write(data[i * CHUNK : (i + 1) * CHUNK])
    opened, closed = [], []
    real_open, real_close = os.open, os.close

    def counting_open(path, *a, **kw):
        fd = real_open(path, *a, **kw)
        if str(path).startswith(str(tmp_path)):
            opened.append(fd)
        return fd

    def counting_close(fd):
        if fd in opened:
            closed.append(fd)
        return real_close(fd)

    monkeypatch.setattr(os, "open", counting_open)
    monkeypatch.setattr(os, "close", counting_close)
    return str(tmp_path / "b.zimaa"), data, opened, closed


def test_a_read_opens_only_the_chunks_it_touches(book):
    path, data, opened, closed = book
    assert zimblob.read(path, 0, 2500, 2599) == data[2500:2600]
    assert len(opened) == 1
    assert sorted(opened) == sorted(closed)


def test_a_read_across_a_boundary_opens_both_chunks(book):
    path, data, opened, closed = book
    assert zimblob.read(path, 0, 990, 1009) == data[990:1010]
    assert len(opened) == 2
    assert sorted(opened) == sorted(closed)


def test_a_runfile_reuses_its_handle_and_closes_it(book):
    path, data, opened, closed = book
    rf = zimblob.RunFile(path, 0, len(data))
    for at in (0, 10, 20, 500, 900):
        rf.seek(at)
        assert rf.read(50) == data[at : at + 50]
    assert len(opened) == 1  # one chunk touched, opened once
    rf.seek(5 * CHUNK)
    assert rf.read(10) == data[5 * CHUNK : 5 * CHUNK + 10]
    assert len(opened) == 2
    assert closed == []
    rf.close()
    assert sorted(opened) == sorted(closed)
    rf.close()  # closing twice is harmless
