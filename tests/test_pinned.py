"""The one loop add-ons, voices and the Field Guide's manuals stream a pinned download with."""

import hashlib
import io

import pytest

from zimi import pinned


class _Resp(io.BytesIO):
    pass


def test_the_bytes_land_on_disk_with_their_digest(tmp_path):
    body = b"x" * 1000
    dest = tmp_path / "f"
    got, digest = pinned.stream_to(
        _Resp(body), str(dest), limit=1000, chunk_size=64, too_big="big"
    )
    assert got == 1000 and dest.read_bytes() == body
    assert digest == hashlib.sha256(body).hexdigest()


def test_a_body_past_the_limit_is_refused(tmp_path):
    with pytest.raises(ValueError, match="big"):
        pinned.stream_to(
            _Resp(b"y" * 100), str(tmp_path / "f"), limit=99, chunk_size=10, too_big="big"
        )


def test_the_hooks_run_around_each_chunk_and_can_stop_it(tmp_path):
    seen = []

    def after(chunk, total):
        seen.append(total)
        if total >= 30:
            raise KeyboardInterrupt

    calls = []
    with pytest.raises(KeyboardInterrupt):
        pinned.stream_to(
            _Resp(b"z" * 100),
            str(tmp_path / "f"),
            limit=100,
            chunk_size=10,
            too_big="big",
            before=lambda: calls.append(1),
            after=after,
        )
    assert seen == [10, 20, 30] and len(calls) == 3
