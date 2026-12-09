"""Every box the 3D view's layer draws, in every state it can reach, and which of them collide.

The walk enters each state from the orbit view, reads every visible thing that is not the picture itself (buttons,
cards, bars, strips, chips, words, sheets) with its box, and goes home again. `collisions` then names every pair that
shares pixels, everything in the device's unsafe edges and every line of words said twice.

Shared by the overlap gate (tests/test_almanac_hud_overlap_browser.py); also a tool:

    python tests/kit_almanac_hud_boxes_browser.py [out-dir]     # the whole matrix, a report per screen
"""

import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from tests.kit_almanac_go_sheet_browser import _open  # noqa: E402
from tests.kit_almanac_places_browser import GL_ARGS  # noqa: E402,F401

STEP_MS = 120_000


class AtOnce(str):
    """A step's `do` taken as reduced motion takes it: a way down, a hop or a site's descent eases a short step each frame,
    and at a second a frame (software GL on a CI runner) one outlasts STEP_MS. The walk reads where a move ends, not the
    move; the state is read with motion back on."""
SETTLE_MS = 900
OVERLAP_PX = 2  # two boxes share more than this each way: they collide

# Each screen with the edges its hardware keeps (a notch, a home indicator): top, right, bottom, left.
SCREENS = {
    "phone": ({"width": 390, "height": 844}, (47, 0, 34, 0)),
    "phone-max": ({"width": 430, "height": 932}, (59, 0, 34, 0)),
    "phone-small": ({"width": 360, "height": 780}, (24, 0, 16, 0)),
    "phone-wide": ({"width": 844, "height": 390}, (0, 47, 21, 47)),
    "tablet": ({"width": 820, "height": 1180}, (24, 0, 20, 0)),
}

# The picture's own names and marks: they move with the scene and may cross each other, never the layer.
SCENE = '#ae-labels,#ae-lms,#ae-spin,.ae-stand-crafts,#af-refs,.am-mark,.as-feats,.as-dots,[id^="ae-lbl-"],.ae-bm'
# A sheet stands over the layer: what it covers is put away, and nothing else may cross it.
SHEETS = "#af-keys,#ae-go,#ae-info,#ae-card,#ae-set,.as-menu,.as-dirlist,.ap"
# One instrument, laid out by its own rules and held to them by its own tests: its parts are not checked against each other.
WIDGETS = "#ae-pin,#am-strip,#am-track,#ae-views"
# What stands on another by design: (the one on top, what it stands on).
ON_PURPOSE = (
    ("#ae-back", "#ae-pin"),  # the open time capsule holds the two top circles in its ends
    ("#ae-fly-btn", "#ae-pin"),
    ("#ae-find", "#ae-go"),  # with the Go sheet up, search's circle is the sheet's own way to shut it:
    ("#ae-find", "#ae-drawer"),  # a solid disc its list scrolls under, and the settings that hang from that sheet too
    ("#ae-find", "#ae-set"),
)
# A menu opens over what is there for as long as a choice takes, and goes: what it covers is not a collision.
MENUS = ("#as-menu", "#as-dirlist")
TIGHT_PX = 4  # two things a finger can take stand at least this far apart

BOXES = r"""([SCENE, SHEETS, WIDGETS]) => {
  var view = _ae.el, V = view.getBoundingClientRect(), out = [], els = [], n = 0, pars = new Map();
  function par(el) { if (!pars.has(el)) pars.set(el, pars.size + 1); return pars.get(el); }
  var TAPS = 'button,a[href],input,select,[role="button"],[role="slider"],[role="tab"]';
  function alpha(c) { var m = /rgba?\(([^)]+)\)/.exec(c || ''), p = m ? m[1].split(',') : []; return !m ? 0 : p.length > 3 ? parseFloat(p[3]) : 1; }
  function name(el) {
    var s = el.id ? '#' + el.id : '';
    if (!s) { var c = (el.getAttribute('class') || '').split(' ').filter(Boolean)[0]; s = c ? '.' + c : el.tagName.toLowerCase(); }
    return s;
  }
  function path(el) { var p = []; for (var e = el; e && e !== view && p.length < 3; e = e.parentElement) { p.unshift(name(e)); if (e.id) break; } return p.join(' '); }
  function ink(el) {   // where its own words are, not the box they are set in
    var r = null;
    Array.prototype.forEach.call(el.childNodes, function (t) {
      if (t.nodeType !== 3 || !t.textContent.trim()) return;
      var g = document.createRange(); g.selectNodeContents(t);
      Array.prototype.forEach.call(g.getClientRects(), function (q) {
        if (q.width < 1 || q.height < 1) return;
        r = r ? { l: Math.min(r.l, q.left), t: Math.min(r.t, q.top), r: Math.max(r.r, q.right), b: Math.max(r.b, q.bottom) } : { l: q.left, t: q.top, r: q.right, b: q.bottom };
      });
    });
    return r;
  }
  function walk(el, clip, fade, hidden, chain, scene, sheet) {
    Array.prototype.forEach.call(el.children, function (c) {
      var tag = c.tagName;
      if (tag === 'CANVAS' || tag === 'SCRIPT' || tag === 'STYLE') return;
      var cs = getComputedStyle(c);
      if (cs.display === 'none') return;
      var op = fade * parseFloat(cs.opacity);
      if (op < 0.05) return;
      var hid = cs.visibility === 'hidden' || cs.visibility === 'collapse', r = c.getBoundingClientRect();
      var box = { l: Math.max(r.left, clip.l), t: Math.max(r.top, clip.t), r: Math.min(r.right, clip.r), b: Math.min(r.bottom, clip.b) };
      var isScene = scene || c.matches(SCENE), inSheet = sheet || (c.matches(SHEETS) ? path(c) : '');
      var tap = c.matches(TAPS) && cs.pointerEvents !== 'none';
      var line = ['Top', 'Right', 'Bottom', 'Left'].some(function (s) { return parseFloat(cs['border' + s + 'Width']) > 0 && alpha(cs['border' + s + 'Color']) > 0.05; });
      var plate = alpha(cs.backgroundColor) > 0.05 || cs.backgroundImage.indexOf('url(') >= 0 || line || tag === 'IMG' || tag === 'svg';   // (a gradient alone is a shade under things, not a thing)
      var words = ink(c), mine = chain;
      if (!hid && (tap || plate || words || c.matches(SHEETS))) {
        var b = !tap && !plate && words ? { l: Math.max(words.l, box.l), t: Math.max(words.t, box.t), r: Math.min(words.r, box.r), b: Math.min(words.b, box.b) } : box;
        var w = b.r - b.l, h = b.b - b.t, whole = w * h > 0.7 * V.width * V.height && !c.matches(SHEETS);   // (a layer over the whole view is where things stand, not a thing)
        if (w >= 1 && h >= 1 && !whole) {
          var id = ++n; els.push(c);
          out.push({ n: id, up: chain, at: path(c), kind: c.matches(SHEETS) ? 'sheet' : tap ? 'tap' : plate ? 'plate' : 'words', scene: isScene, sheet: inSheet, par: par(c.parentElement), widget: (function (w) { return w ? path(w) : ''; })(c.closest(WIDGETS)),
            box: [b.l, b.t, w, h].map(function (v) { return Math.round(v * 10) / 10; }), text: (tap || words ? (c.textContent || c.getAttribute('aria-label') || '') : '').trim().replace(/\s+/g, ' ').slice(0, 60) });
          mine = chain.concat(id);
        }
      }
      if (tag === 'svg' || (tap && !hid)) return;   // a button is one thing, whatever is drawn in it
      walk(c, cs.overflow !== 'visible' || cs.overflowX !== 'visible' ? box : clip, op, hid, mine, isScene, inSheet);
    });
  }
  walk(view, { l: V.left, t: V.top, r: V.right, b: V.bottom }, 1, false, [], false, '');
  // What a sheet hides: a thing whose middle the sheet is drawn over (asked of the page's own paint order).
  out.forEach(function (it, i) {
    it.under = '';
    if (it.sheet || it.scene) return;
    var cx = it.box[0] + it.box[2] / 2, cy = it.box[1] + it.box[3] / 2;
    out.forEach(function (sh, j) {
      if (sh.kind !== 'sheet' || it.under || cx < sh.box[0] || cx > sh.box[0] + sh.box[2] || cy < sh.box[1] || cy > sh.box[1] + sh.box[3]) return;
      var a = els[i], b = els[j], was = [a.style.pointerEvents, b.style.pointerEvents];
      a.style.pointerEvents = b.style.pointerEvents = 'auto';
      var order = document.elementsFromPoint(cx, cy), ia = order.findIndex(function (e) { return a === e || a.contains(e); }), ib = order.findIndex(function (e) { return b === e || b.contains(e); });
      a.style.pointerEvents = was[0]; b.style.pointerEvents = was[1];
      if (ib >= 0 && (ia < 0 || ib < ia)) it.under = sh.at;
    });
  });
  return { mode: _aeMode(), w: innerWidth, h: innerHeight, boxes: out };
}"""

HOME = "() => !_ae.fly && !_ae.spin && !_ae.ship && !_ae.stand && !_ae.standPending && !_ae.site && !_ae.mission && !_ae.hand && _ae.target === 'earth' && _ae.preset !== 'planets' && !_ae.el.classList.contains('ae-pad') && !_ae.el.classList.contains('ae-plan')"
SITE_READY = "() => { var s = typeof _aeSiteState === 'function' && _aeSiteState(); return !!(s && s.phase === 'stand' && s.ready) && !!document.querySelector('#as-strip .as-item'); }"
SITE_LEAVE = "() => { _aeSiteLeave(); _aePreset('earth'); }"
STAND_LEAVE = [("() => _aeStandLeave()", "() => !_ae.stand && !_ae.standPending && !_ae.fly"), ("() => _aePreset('earth')", "() => true")]
ON_FOOT = "() => _aeHostFootOn(_ae.site)"
OVER = "() => !!(_ae.site.eye && _ae.site.eye.on && _ae.site.eye.drone)"  # the first tap holds at the drone's height


def _visit(site):
    return AtOnce(
        """() => new Promise((done) => { (function go() {
             if (typeof _aeSiteVisit === 'function' && typeof _asData !== 'undefined' && _asData && _aeLm.moon) {
               _aeSiteVisit('moon', _aeLm.moon.filter((r) => r[0] === %r)[0], false); done(); } else setTimeout(go, 200); })();
             if (typeof _aeSitesLoad === 'function') _aeSitesLoad(); })"""
        % site
    )


# The far thing of a site's strip, chosen the way a finger does (the last one: the name that is longest away).
PICK_FAR = "() => { var it = document.querySelectorAll('#as-strip .as-item'); it[it.length - 1].click(); }"
PICKED = "() => !!(_ae.site.tapped || _ae.site.pickName)"
CAN_WALK = ("() => {}", "() => !document.getElementById('as-eye').hidden")  # the ground is built
WALK = "() => document.getElementById('as-eye').click()"
DOWN = AtOnce("() => { if (_ae.site.eye.drone) document.getElementById('as-eye').click(); }")  # the next walks on down

SAY = "() => _aeShowHint('The line of words that says what a tap just did, as long as it gets')"
# A round switch's word under the time (the longest English one), held for the read; and put away again.
SAY_SWITCH = "() => { aeSaySwitch('alm_stand_motion', true); clearTimeout(_aeSaidTimer); }"
UNSAY_SWITCH = "document.getElementById('ae-said').classList.remove('ae-show')"
# A mouse's label over the row's last disc (the one nearest the screen's edge).
ROW_TIP = "() => { var d = document.querySelectorAll('#ae-views .ae-disc[data-ae-view]'); _aeRowTipShow(d[d.length - 1]); }"
# A Moment (a launch seen from a city), set the way the Moments sheet sets it, then the clock running.
MOMENT_SET = """async () => {
  await _almLoadEarth(); openAlmanacGo('moments');
  await new Promise((ok) => { var n = 0, w = setInterval(() => { if (typeof _momSet === 'function' || ++n > 600) { clearInterval(w); ok(); } }, 100); });
  _momClose();
  _momSet({ name: 'Starlink L2 train', place: 'Mexico City', lat: 19.43, lon: -99.13, t: 1578363561000 + 86400000, launch: 'sl-l2' });
}"""
MARS = ("() => _aePreset('mars')", "() => !_ae.fly && _ae.target === 'mars'")
MOON = ("() => _aePreset('moon')", "() => !_ae.fly && _ae.target === 'moon' && !!_aeLm.moon")
CARD_UP = "() => { var c = document.getElementById('ae-card'); return !!c && !c.hidden; }"
TO_EARTH = "() => { _aeCardClear(); _aePreset('earth'); }"
DRIVING = "() => { var b = document.getElementById('as-menu-btn'); return !!(_ae.site && _ae.site.drive && _ae.site.host && b && b.offsetParent); }"
ON_GROUND = "() => !!(_ae.stand && _ae.stand.mode === 'ground')"
# Gravity in the info corner: its short item opens the rest, whose weight opens the person's own.
GRAVITY_OPEN = "() => document.querySelector('#ae-weight .ae-weight-short').click()"
WEIGHT_EDIT = "() => document.querySelector('#ae-weight .ae-weight-you').click()"
# Search on the ground: a city typed and picked, then one jump to stand there.
TYPE_PARIS = "() => { var q = document.getElementById('ae-go-q'); q.value = 'Paris'; q.dispatchEvent(new Event('input')); }"
PICK_PLACE = AtOnce("() => _aePlacePick(_ae.placeFound[0])")
AT_PARIS = "() => !!(_ae.stand && _ae.stand.mode === 'ground' && Math.abs(_ae.stand.lat - 48.86) < 0.1)"
# Every walk out from the orbit view and home again: its steps, each (do, then-true) or (do, then-true, the state read
# there), and the way home. The walk's own name is the state read at its end.
WALKS = {
    "orbit-clock": ([("() => {}", "() => !_ae.fly && _ae.target === 'earth'", "orbit"), (SAY, "() => true", "said"), ("() => _aePinSet(true)", "() => !!_ae.pinOpen")], "() => _aePinSet(false)"),
    "switch-said": (
        [
            (SAY_SWITCH, "() => !_ae.fly && _ae.target === 'earth'", "orbit-switch"),
            ("() => _aePreset('planets')", "() => !_ae.fly && _ae.preset === 'planets'"),
            (SAY_SWITCH, "() => true", "planets-switch"),
            ("() => _aeGoPick(AE_SPIN_KEY)", "() => !!_ae.spin"),
            (SAY_SWITCH, "() => true"),
        ],
        "() => { " + UNSAY_SWITCH + "; _aePreset('earth'); _almClockSetRate(1); _aeNow(); }",
    ),
    "landmark-switch": ([MOON, ("() => _aeLmOpen('moon', _aeLm.moon.filter((r) => r[0] === 'Apollo 15')[0])", CARD_UP), (SAY_SWITCH, "() => true")], "() => { " + UNSAY_SWITCH + "; _aeCardClear(); _aePreset('earth'); }"),
    "stand-switch": ([("() => _aeStandAt('earth', 34.05, -118.24)", ON_GROUND), (SAY_SWITCH, "() => true")], "() => { " + UNSAY_SWITCH + "; _aeStandLeave(); }"),
    "facts": ([MARS + ("world",), ("() => _aeOpenInfo('mars')", "() => { var e = document.getElementById('ae-info'); return !!e && !e.hidden; }")], "() => { _aeCloseInfo(); _aePreset('earth'); }"),
    "landmark-said": ([MOON + ("moon",), ("() => _aeLmOpen('moon', _aeLm.moon.filter((r) => r[0] === 'Apollo 15')[0])", CARD_UP, "landmark"), (SAY, "() => true")], TO_EARTH),
    "planets-tip": (
        [
            ("() => _aePreset('planets')", "() => !_ae.fly && _ae.preset === 'planets'", "planets"),
            (ROW_TIP, "() => { var t = document.getElementById('ae-tip'); return !!t && !t.hidden; }"),  # a mouse's label over the row's last disc
        ],
        "() => { _aeRowTipHide(); _aePreset('earth'); }",
    ),
    "moment-playing": (
        [(MOMENT_SET, "() => !!(_mom.active && _mom.lib && _mom.launches)"), ("() => { _aePinSet(true); _almClockSetRate(1); }", "() => !!_ae.pinOpen && !!document.querySelector('.alm-ck-moment:not([hidden])')")],
        "() => { _almClockSetRate(1); _momReset(true); _aePinSet(false); }",
    ),
    "satellite-card": (
        [("() => _aeSatsAllSet(true)", "() => typeof _as !== 'undefined' && _as.on && !!_as.data"), ("() => _asSelect(5)", "() => { var c = document.getElementById('ae-card'); return !!c && !c.hidden && _as.sel >= 0; }")],
        "() => { _asSelect(-1); _aeSatsAllSet(false); }",
    ),
    "plan": ([("() => _aeMissionStart('plan')", "() => !!document.getElementById('ap') && !!_ap && !!_ap.grid")], "() => _apClose()"),
    "side-by-side": ([("() => _aeGoPick(AE_SPIN_KEY)", "() => !!_ae.spin")], "() => { _aePreset('earth'); _almClockSetRate(1); _aeNow(); }"),
    "settings": (
        [("() => _aeShowGo(true)", "() => _aeGoUp() && !!document.querySelector('#ae-go-groups [data-ae-go]')", "go"), ("() => _aeShowSettings(true)", "() => !!_ae.setOpen")],
        "() => { _aeShowSettings(false); _aeShowGo(false); }",
    ),
    "ufo-keys": ([("() => _aeFlyToggle()", "() => !!_ae.ship", "ufo"), ("() => _afKeysSheet(true)", "() => !!document.getElementById('af-keys')")], "() => _afStop()"),
    "stand": ([("() => _aeStandAt('earth', 34.05, -118.24)", ON_GROUND)], "() => _aeStandLeave()"),
    "drone": ([("() => _aeStandAt('earth', 34.05, -118.24, null, true)", "() => !!(_ae.stand && _ae.stand.mode !== 'descend')")], "() => _aeStandLeave()"),
    "stand-weight-edit": (
        [("() => _aeStandAt('earth', 34.05, -118.24)", ON_GROUND), (GRAVITY_OPEN, "() => !!document.querySelector('#ae-weight .ae-weight-you')", "stand-gravity"), (WEIGHT_EDIT, "() => !!document.getElementById('ae-weight-kg')")],
        "() => _aeStandLeave()",
    ),
    "land-hop": (
        [(AtOnce("() => _aeStandAt('earth', 34.05, -118.24)"), ON_GROUND), ("() => document.getElementById('ae-find').click()", "() => _aeGoUp()", "land-go"), (TYPE_PARIS, "() => !!(_ae.placeFound || []).length"), (PICK_PLACE, AT_PARIS)],
        STAND_LEAVE,
    ),
    "stand-moon-gravity": ([("() => _aeStandAt('moon', 8, 30)", ON_GROUND, "stand-moon"), (GRAVITY_OPEN, "() => !!document.querySelector('#ae-weight .ae-weight-you')")], STAND_LEAVE),
    "stand-mars": ([("() => _aeStandAt('mars', 10, 20)", ON_GROUND)], STAND_LEAVE),
    "drive-menu": ([("() => _aeDriveHere('mars', 10, 20)", DRIVING, "drive"), ("() => document.getElementById('as-menu-btn').click()", "() => !document.getElementById('as-menu').hidden")], SITE_LEAVE),
    "site-foot-directions": (
        [
            (_visit("Apollo 15"), SITE_READY, "site"),
            CAN_WALK,
            (WALK, OVER, "site-drone"),
            (DOWN, ON_FOOT, "site-foot"),
            (PICK_FAR, PICKED, "site-foot-thing"),
            ("() => document.getElementById('as-dirbtn').click()", "() => { var l = document.getElementById('as-dirlist'); return !!l && !l.hidden; }"),
        ],
        SITE_LEAVE,
    ),
    "site-thing-foot": ([(_visit("Apollo 15"), SITE_READY), (PICK_FAR, PICKED, "site-thing"), CAN_WALK, (WALK, OVER, "site-drone-thing"), (DOWN, ON_FOOT)], SITE_LEAVE),
    "mission": ([("() => _aeMissionStart('apollo11')", "() => !!_ae.mission && !!document.getElementById('am-hud')")], "() => { _amStop(false); _aePreset('earth'); }"),
    "pad-follow": (
        [
            ("() => _aePadOpen('apollo11')", "() => typeof _pv !== 'undefined' && !!_pv && !!_pv.ready", "pad"),
            ("() => _aeGoTo(_pv.zeroMs + (_pv.P.tLift + PV_FOLLOW_AFTER_S + 2) * 1000)", "() => { var f = document.getElementById('pv-follow'); return !!f && !f.hidden; }"),
        ],
        "() => { _pvBack(); if (_ae.mission) _amStop(false); _aePreset('earth'); }",
    ),
}
# The states that change with the app's look, not its layout: a few walks again in each (name: how the page is opened).
VARIANTS = {"light": {"scheme": "light", "theme": "light"}, "rtl": {"lang": "ar"}, "red": {"theme": "red"}}
VARIANT_WALKS = ["orbit-clock", "planets-tip", "settings", "mission", "ufo-keys"]
# Every state the walks read, in the order they are reached.
def _states(names=None):
    return list(dict.fromkeys(n for walk, (steps, _) in WALKS.items() if not names or walk in names for n in [st[2] for st in steps if len(st) > 2] + [walk]))


STATES = _states()
VARIANT_STATES = ["%s:%s" % (v, n) for v in VARIANTS for n in _states(VARIANT_WALKS)]
SHOWN = "() => parseFloat(getComputedStyle(document.getElementById('ae-back')).opacity) > 0.99 && !_ae.el.classList.contains('ae-bare')"


def _safe_area(ctx, pg, insets):
    """The hardware's edges, as the stylesheet's env() reads them."""
    top, right, bottom, left = insets
    try:
        ctx.new_cdp_session(pg).send("Emulation.setSafeAreaInsetsOverride", {"insets": {"top": top, "right": right, "bottom": bottom, "left": left}})
        return True
    except Exception as e:
        print("no safe-area emulation in this browser: %s" % str(e).splitlines()[0])
        return False


def read(pg, shots=None, screen="", name=""):
    try:
        pg.wait_for_function(SHOWN, timeout=6_000, polling=100)
    except Exception:
        pass  # (a sheet over the view has put the controls away)
    pg.wait_for_timeout(SETTLE_MS)
    if shots:
        os.makedirs(shots, exist_ok=True)
        try:
            pg.screenshot(path=os.path.join(shots, "%s-%s.png" % (screen, name)), timeout=120_000, animations="disabled")
        except Exception:
            pass  # (a picture for a person: a renderer too slow to hand one over costs the picture only)
    return pg.evaluate(BOXES, [SCENE, SHEETS, WIDGETS])


def walk(browser, base, screen, names=None, shots=None, scheme="dark", lang=None, theme=None, tag=""):
    """{state: reading} for one screen; a state that cannot be reached reads as {"error": why}."""
    view, insets = SCREENS[screen]
    label = screen + ("-" + tag if tag else "")
    try:
        ctx, pg, errors = _open(browser, base, view, scheme, lang=lang, theme=theme)
    except Exception as e:  # a loaded machine now and then never finishes the first open: once more
        print("%s: opened again after %s" % (screen, str(e).splitlines()[0]))
        ctx, pg, errors = _open(browser, base, view, scheme, lang=lang, theme=theme)
    out = {"_safe": _safe_area(ctx, pg, insets), "_insets": insets}
    try:
        pg.wait_for_timeout(SETTLE_MS)
        for name in [w for w in WALKS if not names or w in names]:
            steps, leave = WALKS[name]
            step, began = 0, time.time()
            reads = [st[2] for st in steps if len(st) > 2] + [name]
            try:
                for at, st in enumerate(steps):
                    step = at
                    if isinstance(st[0], AtOnce):
                        pg.emulate_media(reduced_motion="reduce")
                    try:
                        pg.evaluate(st[0])
                        pg.wait_for_function(st[1], timeout=STEP_MS, polling=250)
                    finally:
                        if isinstance(st[0], AtOnce):
                            pg.emulate_media(reduced_motion="no-preference")
                    pg.wait_for_timeout(300)
                    if len(st) > 2:
                        out[st[2]] = read(pg, shots, label, st[2])
                out[name] = read(pg, shots, label, name)
            except Exception as e:
                for n in reads:
                    out.setdefault(n, {"error": "%s, step %d: %s" % (name, step, str(e).splitlines()[0])})
            if leave:
                try:
                    pg.emulate_media(reduced_motion="reduce")  # (the way home is not read: at once, as AtOnce)
                    for do, then in [(leave, "() => true")] if isinstance(leave, str) else leave:
                        pg.evaluate(do)
                        pg.wait_for_function(then, timeout=STEP_MS, polling=250)
                    pg.wait_for_function(HOME, timeout=STEP_MS, polling=250)
                    pg.emulate_media(reduced_motion="no-preference")
                except Exception as e:  # the page is lost in a mode: a fresh one for the states that follow
                    print("%s/%s never came home: %s" % (label, name, str(e).splitlines()[0]))
                    ctx.close()
                    ctx, pg, more = _open(browser, base, view, scheme, lang=lang, theme=theme)
                    _safe_area(ctx, pg, insets)
                    errors = list(errors) + list(more)
                pg.wait_for_timeout(SETTLE_MS)
            print("%s/%s %s %.0fs" % (label, name, "NOT REACHED" if "error" in out[name] else "read", time.time() - began), flush=True)
        out["_errors"] = list(errors)
    finally:
        ctx.close()
    return {(tag + ":" + k if tag and not k.startswith("_") else k): v for k, v in out.items()}


def walk_all(browser, base, screen, shots=None):
    """The whole screen: every walk, then the few that change with the look (light, right to left, Red) again in each."""
    got = walk(browser, base, screen, shots=shots)
    for tag, how in VARIANTS.items():
        more = walk(browser, base, screen, VARIANT_WALKS, shots, tag=tag, **how)
        got["_errors"] = list(got["_errors"]) + list(more.pop("_errors"))
        got.update({k: v for k, v in more.items() if not k.startswith("_")})
    return got


def _shared(a, b):
    """How far two boxes run into each other each way (negative: the gap between them)."""
    return (min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]), min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))


def _hidden(a, b, boxes):
    """`a` is put away under the sheet `b` stands in: the sheet is drawn over it and none of it shows past the sheet's edge."""
    if not b["sheet"] or a["under"] != b["sheet"]:
        return False
    x, y, w, h = a["box"]
    return any(s["at"] == b["sheet"] and s["kind"] == "sheet" and s["box"][0] <= x + 1 and s["box"][1] <= y + 1 and x + w <= s["box"][0] + s["box"][2] + 1 and y + h <= s["box"][1] + s["box"][3] + 1 for s in boxes)


def _meant(a, b):
    def on(x, y):
        return any(x["at"] == top and under in (y["at"].split(" ")[0], y["widget"], y["sheet"]) for top, under in ON_PURPOSE)

    return on(a, b) or on(b, a)


def collisions(snap, insets=(0, 0, 0, 0), safe=False):
    """What is wrong in one reading: [(kind, a, b)].

    over: two things share pixels. sheet: something crosses a sheet that is up. tight: two things a finger takes stand
    nearer than a finger can tell apart. edge: something read or tapped in the screen's unsafe edge. twice: the same
    words said in two places. scene: a name in the picture under a control (listed, never failed: the picture moves)."""
    hits, bx = [], snap["boxes"]
    for i, a in enumerate(bx):
        for b in bx[i + 1 :]:
            if a["n"] in b["up"] or b["n"] in a["up"]:
                continue  # one stands in the other: a card and its own button
            if (a["scene"] and b["scene"]) or (a["widget"] and a["widget"] == b["widget"]) or _meant(a, b):
                continue
            w, h = _shared(a["box"], b["box"])
            if w > OVERLAP_PX and h > OVERLAP_PX:
                if a["scene"] or b["scene"]:
                    kind = "scene"
                elif a["sheet"] != b["sheet"]:
                    if a["sheet"].startswith(MENUS) or b["sheet"].startswith(MENUS) or _hidden(a, b, bx) or _hidden(b, a, bx):
                        continue
                    kind = "sheet"
                else:
                    kind = "over"
                hits.append((kind, a["at"], b["at"]))
            elif (
                a["kind"] == b["kind"] == "tap"
                and not (a["scene"] or b["scene"] or a["sheet"] or b["sheet"])
                and a["par"] != b["par"]
                and ((h > OVERLAP_PX and -TIGHT_PX < w <= OVERLAP_PX) or (w > OVERLAP_PX and -TIGHT_PX < h <= OVERLAP_PX))
            ):
                hits.append(("tight", a["at"], b["at"]))
    top, right, bottom, left = insets if safe else (0, 0, 0, 0)
    for a in bx:
        if a["scene"] or a["sheet"] or a["kind"] == "plate":
            continue  # (glass may run to the screen's edge, and a sheet scrolls under it; what is read or tapped may not stand there)
        x, y, w, h = a["box"]
        if x < left - 1 or y < top - 1 or x + w > snap["w"] - right + 1 or y + h > snap["h"] - bottom + 1:
            hits.append(("edge", a["at"], "%d,%d %dx%d" % (x, y, w, h)))
    said = {}
    for a in bx:
        if a["kind"] != "tap" and not a["scene"] and len(a["text"]) > 3 and not a["sheet"]:
            said.setdefault(a["text"], []).append(a["at"])
    for text, where in said.items():
        if len(set(where)) > 1:
            hits.append(("twice", text, " + ".join(sorted(set(where)))))
    return sorted(set(hits))


def report(screen, snaps):
    lines, total = [], 0
    for name, snap in snaps.items():
        if name.startswith("_"):
            continue
        if "error" in snap:
            lines.append("%s/%s: NOT REACHED %s" % (screen, name, snap["error"]))
            continue
        hits = collisions(snap, snaps["_insets"], snaps["_safe"])
        total += len(hits)
        for h in hits:
            lines.append("%s/%s: %s: %s | %s" % (screen, name, h[0], h[1], h[2]))
    return total, lines


def main(out_dir, screens, names):
    from concurrent.futures import ThreadPoolExecutor
    import tempfile
    import threading
    from http.server import ThreadingHTTPServer
    from pathlib import Path

    os.environ.setdefault("ZIMI_TORRENT", "0")
    os.environ.setdefault("ZIMI_OFFLINE", "1")
    from tests.kit_almanac_places_browser import _serve

    os.makedirs(out_dir, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="hud-boxes-"))
    httpd = _serve(root, True)
    if isinstance(httpd, tuple):
        httpd = httpd[0]
    assert isinstance(httpd, ThreadingHTTPServer) or httpd
    base = "http://127.0.0.1:%d" % httpd.server_address[1]

    def one(screen):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            br = pw.chromium.launch(args=GL_ARGS)
            try:
                snaps = walk(br, base, screen, names, os.path.join(out_dir, "shots")) if names else walk_all(br, base, screen, os.path.join(out_dir, "shots"))
            finally:
                br.close()
        with open(os.path.join(out_dir, screen + ".json"), "w") as fh:
            json.dump(snaps, fh, indent=1)
        total, lines = report(screen, snaps)
        with open(os.path.join(out_dir, screen + ".txt"), "w") as fh:
            fh.write("\n".join(lines) + "\n")
        return screen, total

    with ThreadPoolExecutor(len(screens)) as ex:
        for screen, total in ex.map(one, screens):
            print("%s: %d" % (screen, total))
    threading.Thread(target=httpd.shutdown, daemon=True).start()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:]]
    out = args[0] if args else os.path.join(ROOT, "test-results", "hud-boxes")
    main(out, (args[1].split(",") if len(args) > 1 else list(SCREENS)), (args[2].split(",") if len(args) > 2 else None))
