#!/usr/bin/env python3
"""Word Shake's word list (zimi/builtin/games/wordshake-words.js) from ENABLE.

ENABLE (Enhanced North American Benchmark Lexicon) is a public domain word list; the copy the games cite is
https://norvig.com/ngrams/enable1.txt. Download it once and pass its path:

  curl -sSL -o /tmp/enable1.txt https://norvig.com/ngrams/enable1.txt
  python3 scripts/build_wordshake_words.py /tmp/enable1.txt

Kept: words of MIN_LEN to MAX_LEN letters a to z that a grid can hold (every q followed by u, since the grid's q tile is "Qu"),
less a short list of slurs and obscenities that should never be shown as a missed word. Written front-coded: the words in
sorted order, each as one digit (how many leading letters it shares with the word before, at most 9) and the letters after
that. The page decodes it once into a sorted array.
"""

import os
import re
import sys

MIN_LEN, MAX_LEN = 3, 9
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zimi", "builtin", "games", "wordshake-words.js")
# Words left out, spelled out in full: a stem would also take innocent words (spic- takes spice, tit- takes title).
OFFENSIVE = set("""
bitch bitched bitches bitchier bitchiest bitchily bitching bitchy bollocks boner boners bullshit bullshits chink chinks
coon coons cunt cunts dago dagoes dagos dick dicks dildo dildoe dildoes dildos dyke dykes dykey fag fags faggot faggots faggoty
faggy fuck fucked fucker fuckers fucking fucks fuckup fuckups gook gooks gooky honkie honkies honky jism jisms kike kikes
nigger niggers piss pissed pisser pissers pisses pissing pissant pissants poon poons pussy rape raped raper rapers rapes rapist
rapists retard retarded retards shit shithead shitheads shits shitted shittier shittiest shitting shitty slut sluts sluttier
sluttiest sluttish slutty spic spics spick spicks titty turd turds twat twats wetback wetbacks whore whored whores whoreson
whoresons wog wogs
""".split())
HEADER = """/* Word Shake: the word list. Plain data, no logic.
   Every word of {min} to {max} letters of ENABLE (Enhanced North American Benchmark Lexicon, the public domain word list used by
   many word games; 172,820 words in all, from https://norvig.com/ngrams/enable1.txt) that a grid can hold (q always before u,
   as the grid's Qu tile has it), less a short list of offensive words. {n} words, built by scripts/build_wordshake_words.py.
   Front-coded: in sorted order, each word is a digit (the letters it shares with the word before, at most 9) and the rest. */
var WORDSHAKE_WORDS = "{data}";
"""


def keep(word):
    return MIN_LEN <= len(word) <= MAX_LEN and re.fullmatch(r"[a-z]+", word) and not re.search(r"q(?!u)", word) and word not in OFFENSIVE


def front_code(words):
    out, prev = [], ""
    for w in words:
        k = 0
        while k < min(len(prev), len(w), 9) and prev[k] == w[k]:
            k += 1
        out.append(str(k) + w[k:])
        prev = w
    return "".join(out)


def main(path):
    words = sorted({w.strip().lower() for w in open(path) if keep(w.strip().lower())})
    with open(OUT, "w") as f:
        f.write(HEADER.format(min=MIN_LEN, max=MAX_LEN, n="{:,}".format(len(words)), data=front_code(words)))
    print("%d words, %d bytes -> %s" % (len(words), os.path.getsize(OUT), OUT))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
