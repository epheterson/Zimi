"""Streaming a pinned download to disk.

Add-ons, voices and the Field Guide's manuals each fetch a file whose size (and
usually SHA-256) is fixed in the release. They differ in how they open the
address, what they say when it is wrong and what they report while it runs;
the loop that reads, caps and hashes is the same, so it is written here.
"""

import hashlib


def stream_to(resp, to, *, limit, chunk_size, too_big, before=None, after=None):
    """Read ``resp`` into the file ``to``. ``(bytes_written, sha256_hex)``.

    More than ``limit`` bytes raises ``ValueError(too_big)`` (the pin is the
    promise: a larger body is not the file). ``before()`` runs ahead of each
    read (a Cancel point); ``after(chunk, total)`` runs after each chunk is
    written (progress, and a Cancel point). The caller checks the size and
    digest against its pin, since what it says when they differ is its own."""
    digest, got = hashlib.sha256(), 0
    with resp, open(to, "wb") as f:
        while True:
            if before:
                before()
            chunk = resp.read(chunk_size)
            if not chunk:
                break
            got += len(chunk)
            if got > limit:
                raise ValueError(too_big)
            digest.update(chunk)
            f.write(chunk)
            if after:
                after(chunk, got)
    return got, digest.hexdigest()
