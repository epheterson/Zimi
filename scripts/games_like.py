#!/usr/bin/env python3
"""Writes ZimiGames' known-as names into text/<lang>.json from scripts/games_like.tsv.

    python3 scripts/games_like.py             write game.<stem>.aka in every language
    python3 scripts/games_like.py --resolve   look up the Q-ID of each concept's English Wikipedia article (needs the network)
    python3 scripts/games_like.py --check     exit 1 if a language file is not what the table says

A name rides with its article's Q-ID as "Name|Q123", so the card and Help can link it to the article in the installed library
and say it as plain text where the library has none. Search reads the names without the Q-ID.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GAMES = os.path.join(HERE, "..", "zimi", "builtin", "games")
TABLE = os.path.join(HERE, "games_like.tsv")
LANGS = ["en", "es", "fr", "de", "pt", "ru", "zh", "ar", "he", "hi"]


def read_table(path=TABLE):
    """({concept: [title, qid]}, {stem: {lang: [(name, concept or "")]}})."""
    concepts, games = {}, {}
    with open(path, encoding="utf-8") as f:
        for line in f.read().split("\n"):
            if not line.strip() or line.startswith("#"):
                continue
            cells = line.split("\t")
            if cells[0].startswith("@"):
                concepts[cells[0][1:]] = [cells[1], cells[2] if len(cells) > 2 else ""]
                continue
            if len(cells) != 1 + len(LANGS):
                raise SystemExit("%s: %d cells, want %d" % (cells[0], len(cells) - 1, len(LANGS)))
            en = parse_cell(cells[1])
            games[cells[0]] = {
                lang: en if cell == "=" else [] if cell == "-" else parse_cell(cell)
                for lang, cell in zip(LANGS, cells[1:])
            }
    return concepts, games


def parse_cell(cell):
    out = []
    for part in cell.split(", "):
        name, _, concept = part.partition("@")
        out.append((name.strip(), concept.strip()))
    return out


def value(names, concepts, english):
    """The text a table cell becomes: names, each with its Q-ID when its concept has one. Only the English cell's concepts
    link: the server reads the Q-IDs to resolve from the English file alone."""
    allowed = {c for _, c in english}
    parts = []
    for name, concept in names:
        qid = concepts.get(concept, ["", ""])[1] if concept in allowed else ""
        parts.append(name + ("|" + qid if qid else ""))
    return ", ".join(parts)


def text_path(lang):
    return os.path.join(GAMES, "text", lang + ".json")


def render(lang, concepts, games):
    """The language file as it should be, as text."""
    with open(text_path(lang), encoding="utf-8") as f:
        table = json.load(f)
    for stem in games:
        if "game." + stem + ".title" not in table:
            raise SystemExit("no game %s in %s" % (stem, lang))
    out = {}
    for key, text in table.items():
        if key.startswith("game.") and key.endswith(".aka"):
            continue
        out[key] = text
        stem = key[len("game.") : -len(".title")] if key.startswith("game.") and key.endswith(".title") else ""
        if stem in games and games[stem][lang]:
            out["game." + stem + ".aka"] = value(games[stem][lang], concepts, games[stem]["en"])
    return json.dumps(out, ensure_ascii=False, indent=2) + "\n"


def resolve(concepts):
    from verify_almanac_qids import lookup

    got = lookup([v[0] for v in concepts.values() if not v[1]])
    for key, v in concepts.items():
        if v[1]:
            continue
        hit = got.get(v[0], {})
        if hit.get("q") and not hit.get("disambig") and not hit.get("missing"):
            v[1] = hit["q"]
        else:
            print("no article:", key, v[0], file=sys.stderr)
    lines = []
    with open(TABLE, encoding="utf-8") as f:
        for line in f.read().split("\n"):
            if line.startswith("@"):
                key = line.split("\t")[0][1:]
                line = "@%s\t%s\t%s" % (key, concepts[key][0], concepts[key][1])
                line = line.rstrip("\t")
            lines.append(line)
    with open(TABLE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main(argv):
    sys.path.insert(0, HERE)
    concepts, games = read_table()
    if "--resolve" in argv:
        resolve(concepts)
        return 0
    bad = 0
    for lang in LANGS:
        want = render(lang, concepts, games)
        with open(text_path(lang), encoding="utf-8") as f:
            have = f.read()
        if "--check" in argv:
            if have != want:
                print("games_like: text/%s.json is not what the table says" % lang)
                bad = 1
        elif have != want:
            with open(text_path(lang), "w", encoding="utf-8") as f:
                f.write(want)
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
