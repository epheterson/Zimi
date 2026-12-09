"""Shared by the modules that build on capture round2: what they take from it lives here, so no test module imports another."""

import os
import sys
import pytest
pytest.importorskip("libzim.writer")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from libzim.reader import Archive  # noqa: E402
from tests.kit_creator_site import (  # noqa: E402,F401
    BASE,
    COOKIES,
    HOSTED,
    PORT,
    REQUESTS,
    ROUTES,
    _clean,
    _page,
    _paths,
    _site,
    _text,
    fixture_server,
    zimit_docker,
)
SESSION = "sessionid-4f9c1e7a6b"
HEADER = f"theme=dark; sid={SESSION}"
OTHER = f"http://localhost:{PORT}"
# A page and the files it carries, of every kind a capture may be told to leave
# out, on this host and on another (the remote reader's road).
MEDIA = "/r2/media.html"
ROUTES.update(
    {
        MEDIA: (
            "text/html; charset=utf-8",
            _page(
                '<img src="/r2/small.png"><img src="/r2/big.png">'
                '<img src="/r2/photo"><img src="/r2/clip.mp4">'
                '<video><source src="/r2/movie.mp4"></video>'
                '<audio><source src="/r2/tune.mp3"></audio>'
                f'<img src="{OTHER}/r2/remote.png"><img src="{OTHER}/r2/remote.jpg">',
                css=False,
            ),
        ),
        "/r2/small.png": ("image/png", b"S" * 100),
        "/r2/big.png": ("image/png", b"B" * 200_000),
        "/r2/photo": ("image/jpeg", b"J" * 300),
        "/r2/clip.mp4": ("video/mp4", b"V" * 400),
        "/r2/movie.mp4": ("video/mp4", b"M" * 400),
        "/r2/tune.mp3": ("audio/mpeg", b"A" * 400),
        "/r2/remote.png": ("image/png", b"R" * 100),
        "/r2/remote.jpg": ("image/jpeg", b"R" * 150_000),
    }
)


def _carried(info):
    return {p for p in _paths(Archive(info["path"])) if p.startswith("_assets/")}


def _kept(info, *needles):
    """Which of the named files the ZIM carries. ``remote.png`` is the picture
    of that type that came from the other host (the fast engine stores those
    under a hash of their address, the rendered one under the host's name)."""
    carried = _carried(info)

    def has(needle):
        if needle.startswith("remote."):
            ext = needle.rsplit(".", 1)[1]
            return any(
                ("_remote/" in p or "localhost" in p) and p.endswith("." + ext)
                for p in carried
            )
        return any(needle in p for p in carried if "_remote/" not in p and "localhost" not in p)

    return {n for n in needles if has(n)}


needs_browser = pytest.mark.skipif(
    not __import__("zimi.renderer", fromlist=["x"]).browser_available(),
    reason="needs a headless Chromium",
)
