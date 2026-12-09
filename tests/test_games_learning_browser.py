"""The learning games in a browser, on a phone and on a desktop: each is played from its first screen to its end sheet the way a
person plays it (a drag across a word, taps on letters and answers, a finger along a letter's strokes, a drag through the dots),
with no page error and no sideways scroll. Word Search is also played right to left, where its marks must sit on the letters, and
Guess the Word with a tray of signs.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_learning_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from games_wait import becomes, shell_ready, visible  # noqa: E402
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401

VIEWS = [(390, 844), (1280, 800)]
RIGHT = "(function(n){var q=window[n].q;document.querySelectorAll('.kid-choice')[q.choices.indexOf(q.answer)].click();})"
WRONG = "(function(n){var q=window[n].q;document.querySelectorAll('.kid-choice')[q.choices.findIndex(function(v){return v!==q.answer})].click();})"


def until(page, expr, expected):
    """Wait for a page value; the shared wait compares it as the text JavaScript would print."""
    becomes(page, expr, str(expected).lower() if isinstance(expected, bool) else str(expected))


def center(page, selector):
    b = page.locator(selector).bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def drag(page, points, steps=6):
    page.mouse.move(*points[0])
    page.mouse.down()
    for a, b in zip(points, points[1:]):
        for t in range(1, steps + 1):
            page.mouse.move(a[0] + (b[0] - a[0]) * t / steps, a[1] + (b[1] - a[1]) * t / steps)
    page.mouse.up()


def play_wordsearch(page):
    ends = page.evaluate(
        "__wordsearch.g.placed.map(function(p){var g=__wordsearch.g,c=__wordsearch.cellsOf(p),a=c[0],b=c[c.length-1];return [a[1]*g.size+a[0],b[1]*g.size+b[0]];})"
    )
    for i, (a, b) in enumerate(ends):
        first, last = '.ws-cell[data-k="%d"]' % a, '.ws-cell[data-k="%d"]' % b
        if i % 2:
            page.locator(first).click()
            page.locator(last).click()
        else:
            drag(page, [center(page, first), center(page, last)])
        until(page, "__wordsearch.g.found.length", i + 1)
    # every band lies on its word: its two ends are the middles of the word's first and last cells
    off = page.evaluate(
        """(function(){var g=__wordsearch.g,box=document.getElementById('ws-marks').getBoundingClientRect(),worst=0;
        var bands=document.querySelectorAll('.ws-mark-band');
        function mid(c){var r=document.querySelector('.ws-cell[data-k="'+(c[1]*g.size+c[0])+'"]').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2];}
        function end(l,x,y){return [box.left+l.getAttribute(x)/g.size*box.width,box.top+l.getAttribute(y)/g.size*box.height];}
        function gap(p,q){return Math.hypot(p[0]-q[0],p[1]-q[1]);}
        g.found.forEach(function(i,n){var c=__wordsearch.cellsOf(g.placed[i]),a=mid(c[0]),b=mid(c[c.length-1]),p=end(bands[n],'x1','y1'),q=end(bands[n],'x2','y2');
          worst=Math.max(worst,Math.min(gap(a,p)+gap(b,q),gap(a,q)+gap(b,p)));});
        return worst;})()"""
    )
    assert off < 2, "a found word's band is %.1fpx off its letters" % off
    assert page.locator('.ws-word[data-found="true"]').count() == len(ends)


def play_guessword(page):
    need = page.evaluate("__guessword.g.need")
    keys = page.locator(".gw-key")
    wrong = next(i for i in range(keys.count()) if keys.nth(i).inner_text() not in need)
    keys.nth(wrong).click()
    assert keys.nth(wrong).get_attribute("data-s") == "miss"
    for u in need:
        page.locator(".gw-key", has_text=u).first.click()
    assert page.evaluate("__guessword.g.won")
    assert page.locator("#gw-rocket").get_attribute("data-built") == "7"


def play_numbers(page):
    for i in range(10):
        if i == 3:
            page.evaluate(WRONG + "('__numbers')")
            assert page.locator('.kid-choice[data-fate="wrong"]').count() == 1
        page.evaluate(RIGHT + "('__numbers')")
        until(page, "__numbers.results.length", i + 1)
        if i < 9:
            until(page, "document.querySelectorAll('.kid-choice[data-fate]').length", 0)
    assert page.evaluate("__numbers.results.filter(Boolean).length") == 9


def play_letters(page):
    page.locator(".kid-mode").nth(2).click()   # tracing: the first letter by finger, stroke by stroke, the rest from the keyboard
    visible(page, "#lt-pad")
    box = page.locator("#lt-ink").bounding_box()
    for stroke in page.evaluate("__letters.tr.strokes"):
        drag(page, [(box["x"] + x / 100 * box["width"], box["y"] + y / 100 * box["height"]) for x, y in stroke])
    until(page, "__letters.results.length", 1)
    for i in range(1, 5):
        until(page, "!!__letters.tr && !__letters.tr.finished", True)
        page.locator("#lt-pad").focus()
        for _ in range(page.evaluate("__letters.tr.parts.length")):
            page.keyboard.press("Enter")
        until(page, "__letters.results.length", i + 1)


def play_dots(page):
    n = page.evaluate("__dots.g.n")
    page.locator('.dt-hit[data-i="%d"]' % (n - 1)).click(force=True)
    assert page.evaluate("__dots.g.at") == 0
    for i in range(n // 2):
        page.locator('.dt-hit[data-i="%d"]' % i).click(force=True)
    drag(page, [center(page, '.dt-hit[data-i="%d"]' % i) for i in range(n // 2, n)], steps=8)
    assert page.evaluate("__dots.g.over")
    assert page.locator("#dt-pad").get_attribute("data-done") == "true"


GAMES = {"wordsearch": play_wordsearch, "guessword": play_guessword, "numbers": play_numbers, "letters": play_letters, "dots": play_dots}
CASES = [(g, "en", w, h) for g in GAMES for (w, h) in VIEWS] + [("wordsearch", "he", 390, 844), ("wordsearch", "hi", 390, 844), ("guessword", "zh", 390, 844), ("guessword", "ar", 390, 844), ("letters", "ru", 390, 844)]


@pytest.mark.parametrize("game,lang,width,height", CASES)
def test_played_to_the_end(served, browser, game, lang, width, height):  # noqa: F811
    ctx = browser.new_context(viewport={"width": width, "height": height}, has_touch=width < 600)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto("%s/%s.html#lang=%s" % (served, game, lang))
        shell_ready(page)
        until(page, "typeof window.__%s" % game, "object")
        GAMES[game](page)
        visible(page, ".gs-end")
        assert not page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"), "the page scrolls sideways"
        assert not errors, errors
    finally:
        ctx.close()


def test_letters_first_letter_round_teaches_the_word(served, browser):  # noqa: F811
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    page = ctx.new_page()
    try:
        page.goto("%s/letters.html#lang=en" % served)
        shell_ready(page)
        until(page, "typeof window.__letters", "object")
        assert page.locator(".lt-gap").inner_text() == ""   # the first letter is the question, so it is not written
        letter = page.evaluate("__letters.q.letter")
        page.evaluate(RIGHT + "('__letters')")
        assert page.locator(".lt-gap").inner_text() == letter
        for mode in (1,):
            page.locator(".kid-mode").nth(mode).click()
            until(page, "__letters.q.mode", "find")
            for i in range(10):
                page.evaluate(RIGHT + "('__letters')")
                until(page, "__letters.results.length", i + 1)
                if i < 9:
                    until(page, "document.querySelectorAll('.kid-choice[data-fate]').length", 0)
        visible(page, ".gs-end")
    finally:
        ctx.close()


def test_right_to_left_pages_read_right_to_left(served, browser):  # noqa: F811
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    page = ctx.new_page()
    try:
        page.goto("%s/wordsearch.html#lang=ar" % served)
        shell_ready(page)
        until(page, "typeof window.__wordsearch", "object")
        xs = page.evaluate("[0, 1].map(function (k) { return document.querySelector('.ws-cell[data-k=\"' + k + '\"]').getBoundingClientRect().left; })")
        assert xs[0] > xs[1], "the grid's first column is not at the right, so a word across reads backwards"
        page.goto("%s/guessword.html#lang=he" % served)
        shell_ready(page)
        until(page, "typeof window.__guessword", "object")
        xs = page.evaluate("Array.prototype.slice.call(document.querySelectorAll('.gw-key'), 0, 2).map(function (b) { return b.getBoundingClientRect().left; })")
        assert xs[0] > xs[1], "the alphabet does not start at the right"
    finally:
        ctx.close()


def test_every_dot_label_stands_clear(served, browser):  # noqa: F811
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
    page = ctx.new_page()
    try:
        page.goto("%s/dots.html#lang=en" % served)
        shell_ready(page)
        count, problems = page.evaluate("__dots.PICTURES.length"), {}
        for pic in range(count):
            page.evaluate("localStorage.setItem('zimi.games.dots.state', JSON.stringify({ kind: 'letters', next: %d, done: 0 }))" % pic)
            page.reload()
            shell_ready(page)
            until(page, "__dots.g.pic", pic)
            bad = page.evaluate(
                """(function(){var pad=document.getElementById('dt-pad').getBoundingClientRect(),out=[];
                var labels=Array.prototype.map.call(document.querySelectorAll('.dt-label'),function(t){return t.getBoundingClientRect();});
                var dots=Array.prototype.map.call(document.querySelectorAll('.dt-dot'),function(t){return t.getBoundingClientRect();});
                function hit(a,b){return a.left<b.right-0.5&&b.left<a.right-0.5&&a.top<b.bottom-0.5&&b.top<a.bottom-0.5;}
                labels.forEach(function(l,i){
                  if(l.left<pad.left||l.right>pad.right||l.top<pad.top||l.bottom>pad.bottom)out.push('label '+i+' leaves the pad');
                  labels.forEach(function(m,j){if(j>i&&hit(l,m))out.push('labels '+i+' and '+j+' overlap');});
                  dots.forEach(function(d,j){if(hit(l,d))out.push('label '+i+' covers dot '+j);});});
                return out;})()"""
            )
            if bad:
                problems[page.evaluate("__dots.PICTURES[__dots.g.pic].id")] = bad
        assert not problems, problems
    finally:
        ctx.close()
