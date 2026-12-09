"""The Jigsaw caption: the picture's credit and the note that its picture was drawn stand on two lines, in every language, because the credit ends with no full stop and a space between them ran the sentences together.

Run: pytest tests/test_games_jigsaw_caption.py -v
"""

import json
import os
import re

GAMES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games")


def _read(name):
    with open(os.path.join(GAMES, name), encoding="utf-8") as f:
        return f.read()


def test_the_note_stands_on_its_own_line():
    js = _read("jigsaw.js")
    assert re.search(r"textContent = T\('jigsaw\.picture'.*\(pic\.note \? '\\n' \+ pic\.note : ''\)", js), "the note joins by a line break"
    assert not re.search(r"pic\.note \? ' ' \+ pic\.note", js)
    css = _read("jigsaw.css")
    assert re.search(r"\.jg-credit \{[^}]*white-space: pre-line", css), "the line break shows"


def test_every_language_has_both_caption_lines_and_none_ends_run_on():
    langs = sorted(f for f in os.listdir(os.path.join(GAMES, "text")) if f.endswith(".json"))
    assert len(langs) >= 10, langs
    for f in langs:
        d = json.loads(_read(os.path.join("text", f)))
        assert "{credit}" in d["jigsaw.picture"], f
        assert d["jigsaw.noPictures"].strip() and d["jigsaw.drawn"].strip(), f
