"""FreeCell's Hint tooltip is read from the games text, so it is translated in every language.

Run: pytest tests/test_games_freecell_hint_title.py -v
"""

import json
import os

GAMES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games")
LANGS = ["en", "de", "es", "fr", "pt", "ru", "zh", "ar", "he", "hi"]


def test_hint_title_is_translated_in_every_language():
    en = json.load(open(os.path.join(GAMES, "text", "en.json"), encoding="utf-8"))["fc.hintTitle"]
    for lang in LANGS:
        text = json.load(open(os.path.join(GAMES, "text", lang + ".json"), encoding="utf-8"))
        assert text.get("fc.hintTitle"), lang
        if lang != "en":
            assert text["fc.hintTitle"] != en, lang


def test_freecell_sets_the_tooltip_from_the_text():
    src = open(os.path.join(GAMES, "freecell.js"), encoding="utf-8").read()
    assert "hintEl.title = TX('fc.hintTitle')" in src
