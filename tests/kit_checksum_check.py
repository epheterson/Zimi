"""Shared by the modules that build on checksum check: what they take from it lives here, so no test module imports another."""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from libzim.writer import Creator, Hint, Item, StringProvider  # noqa: E402


def _flip(path, offset):
    with open(path, "r+b") as f:
        f.seek(offset)
        b = f.read(1)
        f.seek(offset)
        f.write(bytes([b[0] ^ 0xFF]))


class _Video(Item):
    def __init__(self, i, data):
        super().__init__()
        self.i, self.data = i, data

    def get_path(self):
        return f"v/{self.i}.webm"

    def get_title(self):
        return ""

    def get_mimetype(self):
        return "video/webm"

    def get_contentprovider(self):
        return StringProvider(self.data)

    def get_hints(self):
        return {Hint.FRONT_ARTICLE: False, Hint.COMPRESS: False}
