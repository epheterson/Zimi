"""A title a ZIM stored HTML-escaped reads as the characters it stands for."""

import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zimi.search import entry_title  # noqa: E402


def test_escaped_quotes_become_quotes():
    entry = SimpleNamespace(title="What does the &quot;yield&quot; keyword do in Python?")
    assert entry_title(entry) == 'What does the "yield" keyword do in Python?'


def test_plain_and_empty_titles_are_untouched():
    assert entry_title(SimpleNamespace(title="Water purification")) == "Water purification"
    assert entry_title(SimpleNamespace(title="Q&A")) == "Q&A"
    assert entry_title(SimpleNamespace(title=None)) == ""
