"""Quest's Watch and learn gets past the Warden: from the doorway of the throne room the demo's hero strikes between volleys, steps aside
from the shots and takes the treasure, on a fixed clock so the run is the same every time. A demo never saves.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_quest_demo_boss_browser.py -v
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.kit_games_persist_browser import VIEW, browser, served  # noqa: E402,F401

THRONE = """x => {
  const st = __quest.st;
  Object.assign(st, QuestEngine.createState({ v: 1, screen: 'G', x: x, y: 114, hp: 3, maxHp: 3, sword: true, keys: 0,
    flags: { 'A:6,3': true, 'F:2,6': true, 'C:5,0': true }, bossDead: false, won: false }, 7));
  ZimiShell.isWatching = () => true;   // ArcadePlay.demo reads the shell's watching: the test stands in for the shell's Watch and learn
  setInterval(() => __quest.think(), 50);
}"""
SECONDS = 90   # of the game's own time, run at once on a fake clock
STARTS = [81, 82, 83, 84, 85]


@pytest.mark.parametrize("x", STARTS)
def test_the_demo_beats_the_warden_and_takes_the_treasure(served, browser, x):
    ctx = browser.new_context(viewport=VIEW)
    page = ctx.new_page()
    page.clock.install()
    page.goto("%s/quest.html?intro=0" % served)
    page.wait_for_function("window.__quest && __quest.st")
    page.clock.run_for(1500)
    page.mouse.click(195, 400)
    page.keyboard.press("Enter")
    page.clock.run_for(500)
    page.wait_for_function("__quest.mode === 'playing'")
    page.evaluate(THRONE, x)
    for _ in range(SECONDS * 2):
        page.clock.run_for(500)
        if page.evaluate("__quest.st.won"):
            break
    assert page.evaluate("__quest.st.won"), "the demo's hero took the treasure after beating the Warden"
    assert page.evaluate("localStorage.getItem('zimi.games.quest')") is None, "a demo's finds are never kept"
    ctx.close()
