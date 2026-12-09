"""Shared games UI tweaks: where Snake's status sits, Five Letters' one How to play, clocks that wait for Menu and sheets, a short last
Menu row centred, the daily tag as a label, and end sheets that leave a desktop board's controls alone.

Run: ZIMI_TORRENT=0 ZIMI_OFFLINE=1 pytest tests/test_games_shell_tweaks_browser.py -p no:randomly -v
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.kit_games_persist_browser import browser, served  # noqa: E402,F401

PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1100, "height": 800}
DAY = "2026-11-06"


def _open(browser, served, url, view):
    ctx = browser.new_context(viewport=view)
    page = ctx.new_page()
    page.goto("%s/%s" % (served, url))
    return ctx, page


def test_snake_status_sits_under_the_title_at_phone_and_desktop_widths(browser, served):
    seen = []
    for view in (PHONE, DESKTOP):
        ctx, page = _open(browser, served, "snake.html#lang=en&dir=ltr", view)
        page.wait_for_selector(".gs-ready .gs-menu-btn")
        seen.append(page.evaluate("""() => {
            const h = document.querySelector('.ar-bar h1').getBoundingClientRect(), s = document.getElementById('sn-stat').getBoundingClientRect();
            return { under: s.top >= h.bottom - 1, sameLeft: Math.abs(s.left - h.left) < 2, text: document.getElementById('sn-stat').textContent };
        }"""))
        ctx.close()
    assert all(s["under"] and s["sameLeft"] and s["text"] for s in seen), seen


def test_snake_pause_waits_for_a_game(browser, served):
    ctx, page = _open(browser, served, "snake.html#lang=en&dir=ltr", PHONE)
    page.wait_for_selector(".gs-sp-play")
    assert page.locator("#sn-pause").is_disabled()
    page.click(".gs-sp-play")
    page.wait_for_function("__snake.mode === 'playing'")
    assert page.locator("#sn-pause").is_enabled()
    ctx.close()


def test_five_letters_has_one_how_to_play_and_it_is_the_menus(browser, served):
    ctx, page = _open(browser, served, "fiveletters.html#lang=en&dir=ltr", PHONE)
    page.wait_for_selector(".gs-ready .gs-menu-btn")
    assert page.locator("#fl-help, .ar-bar [data-gs-help]").count() == 0
    page.keyboard.press("Escape")
    page.click(".gs-menu-btn")
    page.locator(".gs-card button", has_text="How to play").first.click()
    page.wait_for_selector(".gs-sheet:not([hidden]) .fl-how")
    ctx.close()


def _clock_seconds(page, sel):
    text = page.locator(sel).inner_text()
    mins, _, secs = text.partition(":")
    return int(mins) * 60 + int(secs)


def test_sudoku_clock_waits_while_menu_or_a_sheet_is_open(browser, served):
    ctx, page = _open(browser, served, "sudoku.html#lang=en&dir=ltr", PHONE)
    page.wait_for_function("() => window.__sudoku && __sudoku.s")
    page.keyboard.press("Escape")
    page.wait_for_function("() => document.getElementById('su-clock').textContent !== '0:00'", timeout=5000)
    page.click(".gs-menu-btn")
    page.wait_for_timeout(300)
    held = _clock_seconds(page, "#su-clock")
    page.wait_for_timeout(2600)
    assert _clock_seconds(page, "#su-clock") == held, "the clock ran under Menu"
    page.keyboard.press("Escape")
    page.wait_for_timeout(2600)
    running = _clock_seconds(page, "#su-clock")
    assert running >= held + 2, (held, running)
    # any other sheet holds it too, and a Menu sheet over the Menu does not release it early
    page.evaluate("window.__sheet = ZimiShell.sheet({ title: 'Sheet', body: [], actions: [{ label: 'Close' }] })")
    page.wait_for_timeout(300)
    held = _clock_seconds(page, "#su-clock")
    page.wait_for_timeout(2600)
    assert _clock_seconds(page, "#su-clock") == held, "the clock ran under a sheet"
    page.evaluate("window.__sheet.close()")
    page.wait_for_timeout(2600)
    assert _clock_seconds(page, "#su-clock") >= held + 2
    ctx.close()


def test_hold_hook_counts_sheets_and_fires_once_per_stretch(browser, served):
    ctx, page = _open(browser, served, "pet.html#lang=en&dir=ltr", PHONE)
    page.wait_for_selector(".gs-ready .gs-menu-btn")
    out = page.evaluate("""() => {
        const calls = [];
        ZimiShell.onHold((on) => calls.push(on));
        const a = ZimiShell.sheet({ title: 'A', body: [], actions: [{ label: 'Close' }] });
        const b = ZimiShell.sheet({ title: 'B', body: [], actions: [{ label: 'Close' }] });
        a.close(); const mid = calls.slice(); b.close(); b.close();
        return { mid, calls };
    }""")
    assert out["mid"] == [True] and out["calls"] == [True, False], out
    ctx.close()


def test_minesweeper_clock_waits_while_a_sheet_is_open(browser, served):
    ctx, page = _open(browser, served, "minesweeper.html#lang=en&dir=ltr", PHONE)
    page.wait_for_selector(".gs-ready .gs-menu-btn")
    page.keyboard.press("Escape")
    page.locator("#ms-board button, #ms-board [role=gridcell], #ms-board .ms-cell").first.click()
    page.wait_for_timeout(2300)
    page.click(".gs-menu-btn")
    page.wait_for_timeout(300)
    held = _clock_seconds(page, "#ms-time") if ":" in page.locator("#ms-time").inner_text() else int(page.locator("#ms-time").inner_text())
    page.wait_for_timeout(2600)
    now = int(page.locator("#ms-time").inner_text()) if ":" not in page.locator("#ms-time").inner_text() else _clock_seconds(page, "#ms-time")
    assert now == held, (held, now)
    ctx.close()


def test_a_short_last_menu_row_is_centred(browser, served):
    ctx, page = _open(browser, served, "pet.html#lang=en&dir=ltr", PHONE)
    page.wait_for_selector(".gs-ready .gs-menu-btn")
    page.keyboard.press("Escape")
    page.click(".gs-menu-btn")
    page.wait_for_selector(".gs-card .gs-grid .gs-tile")
    got = page.evaluate("""() => {
        const card = document.querySelector('.gs-card').getBoundingClientRect(), mid = card.left + card.width / 2;
        const tiles = [...document.querySelectorAll('.gs-card .gs-grid .gs-tile')].map((t) => t.getBoundingClientRect());
        const rows = {}; tiles.forEach((r) => { (rows[Math.round(r.top)] = rows[Math.round(r.top)] || []).push(r); });
        const last = rows[Math.max(...Object.keys(rows).map(Number))];
        const left = Math.min(...last.map((r) => r.left)), right = Math.max(...last.map((r) => r.right));
        return { n: tiles.length, rows: Object.keys(rows).length, lastCount: last.length, off: Math.abs((left + right) / 2 - mid) };
    }""")
    assert got["n"] % 3 != 0 and got["lastCount"] == got["n"] % 3 and got["off"] < 2, got
    ctx.close()


def test_the_daily_tag_in_an_end_sheet_is_a_label_not_an_accent_link(browser, served):
    ctx, page = _open(browser, served, "minicrossword.html?daily=%s" % DAY, PHONE)
    page.wait_for_function("() => window.ZimiShell")
    page.wait_for_timeout(500)
    page.evaluate("ZimiShell.endSheet({ result: 'win', after: 0, stats: [['Time', '1:00']] })")
    page.wait_for_selector(".gs-share-row .gs-daily-tag")
    got = page.evaluate("""() => {
        const tag = getComputedStyle(document.querySelector('.gs-share-row .gs-daily-tag')).color;
        const probe = document.createElement('i'); probe.style.color = 'var(--accent)'; document.body.appendChild(probe);
        const accent = getComputedStyle(probe).color; probe.remove(); return { tag, accent };
    }""")
    assert got["tag"] != got["accent"], got
    ctx.close()


def test_a_desktop_end_sheet_leaves_the_boards_controls_uncovered(browser, served):
    ctx, page = _open(browser, served, "snake.html#lang=en&dir=ltr", DESKTOP)
    page.wait_for_selector(".gs-sp-play")
    page.evaluate("ZimiShell.endSheet({ result: 'lose', after: 0, stats: [['Apples', '3']] })")
    page.wait_for_selector(".ar-sheet.gs-end .ar-sheet-card")
    box = page.evaluate("""() => { const r = document.querySelector('.ar-sheet.gs-end .ar-sheet-card').getBoundingClientRect(); return { top: r.top, bottom: r.bottom, h: innerHeight }; }""")
    assert box["bottom"] < box["h"] - 40, box  # not pinned to the bottom edge, where the controls under the board are
    ctx.close()
    ctx, page = _open(browser, served, "snake.html#lang=en&dir=ltr", PHONE)
    page.wait_for_selector(".gs-sp-play")
    page.evaluate("ZimiShell.endSheet({ result: 'lose', after: 0, stats: [['Apples', '3']] })")
    page.wait_for_selector(".ar-sheet.gs-end .ar-sheet-card")
    box = page.evaluate("""() => { const r = document.querySelector('.ar-sheet.gs-end .ar-sheet-card').getBoundingClientRect(); return { bottom: r.bottom, h: innerHeight }; }""")
    assert box["bottom"] > box["h"] - 40, box  # a phone keeps the bottom sheet
    ctx.close()


def test_a_real_win_after_its_beat_has_a_solid_title_and_a_sheet_on_top(browser, served):
    ctx, page = _open(browser, served, "fiveletters.html#lang=en&dir=ltr", PHONE)
    page.wait_for_function("() => window.__five && window.__five.game")
    page.keyboard.press("Escape")
    page.keyboard.type(page.evaluate("__five.game.answer"))
    page.keyboard.press("Enter")
    page.wait_for_selector(".ar-sheet.gs-end .ar-sheet-card", timeout=15000)
    page.wait_for_timeout(1500)
    got = page.evaluate("""() => {
        const card = document.querySelector('.ar-sheet.gs-end .ar-sheet-card'), h = card.querySelector('h2'), cs = getComputedStyle(h);
        const r = card.getBoundingClientRect(), top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
        const ink = (() => { const p = document.createElement('i'); p.style.color = 'var(--ink)'; document.body.appendChild(p); const c = getComputedStyle(p).color; p.remove(); return c; })();
        return { colour: cs.color, ink, opacity: cs.opacity, onTop: card.contains(top) };
    }""")
    assert got["colour"] == got["ink"] and got["opacity"] == "1" and got["onTop"], got
    ctx.close()
