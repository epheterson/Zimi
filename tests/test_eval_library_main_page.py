"""The evaluation library's Stack Exchange ZIM has a main page that resolves,
so the library lists it with a main_path and Home's Apps row offers
ZimiExchange for it."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import best_answer_eval as ev  # noqa: E402


def test_stack_exchange_zim_has_a_resolving_main_page(tmp_path):
    from libzim.reader import Archive

    ev.build_library(str(tmp_path))
    archive = Archive(str(tmp_path / "stackoverflow.com_en_eval.zim"))
    assert archive.has_main_entry
    assert archive.main_entry.get_item().content
