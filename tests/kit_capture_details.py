"""Shared by the modules that build on capture details: what they take from it lives here, so no test module imports another."""

import os
import sys
import pytest
pytest.importorskip("libzim.writer")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from libzim.reader import Archive  # noqa: E402
MANY_TAGS = ";".join(f"t{i}" for i in range(31))
SITE = {"mode": "site", "source": "https://www.example.org/docs/"}


def _meta(path, key):
    return bytes(Archive(path).get_metadata(key)).decode("utf-8")
