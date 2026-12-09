// ── Almanac — astronomy & calendar mini-app ──
// Lazy-loaded when user clicks the Today card in Discover.
// _almanacOpen is declared in index.html (shared state).

var JD_UNIX_EPOCH = 2440587.5;
var JD_J2000 = 2451545.0;
var MS_PER_DAY = 86400000;
var JULIAN_CENTURY = 36525;
var DEG_TO_RAD = Math.PI / 180;

function _dateToJD(ms) { return JD_UNIX_EPOCH + ms / MS_PER_DAY; }
function _jdToJulianCentury(JD) { return (JD - JD_J2000) / JULIAN_CENTURY; }

// The place chosen for the Almanac (a map pick, a city, a station, the 3D
// view's crosshair) stays chosen for the person (and follows them when signed in): tides, the sky and the
// times follow it on every visit. It lives under its own key; the key the
// session-only builds used is read once, as a fallback, and carried over.
// Under that old key localStorage may still hold the corrupted longitude the
// v1.7 hero-time bug could write, so that copy is never read, only removed.
// The sky's way in to pointing the phone at it (almanac-look.js, loaded on its first tap).
var ALM_GEAR_SVG = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>';
// A phone tilted up, with a star over it: hold your phone up to the sky. The gear's weight and size.
var ALM_STAND_SVG ='<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="5.5" r="2.3"/><path d="M12 8.5v6M8.5 11.5l3.5-1 3.5 1M12 14.5l-2.5 5.5M12 14.5l2.5 5.5"/></svg>';   // Stand here (almanac-onesky.js _osStandHere)
// The rim glyph (approved): the edge of a world across the diagonal and a dot, both amber: on the ground side going in, on the space side going out.
// The 3D view's rim button and the sky sheet's "Open in 3D" row draw this one.
var ALM_RIM_ARC = 'M6 20A14 14 0 0 1 20 6';
// The glyph: the lit arc, a dim dot in space (6,6) and a dim dot on the ground (16,16), always both drawn,
// and one lit dot that is where you are: in space at (6,6), on the ground at (16,16); the lit one moves between them (almanac-earth.js).
function _almRimSvg(onGround) { return '<svg class="ae-tool-svg ae-rim-glyph' + (onGround ? ' ae-rim-ground' : '') + '" viewBox="0 0 24 24" aria-hidden="true"><path d="' + ALM_RIM_ARC + '"/><circle class="ae-rim-dim" cx="6" cy="6" r="2"/><circle class="ae-rim-dim" cx="16" cy="16" r="2"/><circle class="ae-rim-lit" cx="6" cy="6" r="2"/></svg>'; }
var ALM_RIM_SVG = _almRimSvg(false);   // you are in space: the lit dot is the space one
var ALM_LOOK_SVG = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><g transform="rotate(-20 11.5 15)"><rect x="7" y="8.5" width="9" height="13" rx="2"/><path d="M10.5 18.5h2"/></g><path d="M18.5 2.5l.9 2.1 2.1.9-2.1.9-.9 2.1-.9-2.1-2.1-.9 2.1-.9z" fill="currentColor" stroke-width="1.2"/></svg>';
var _ALM_PLACE_KEY = SK.ALMANAC_PLACE;
var _ALM_LOC_KEY = SK.ALMANAC_LOC;
try { localStorage.removeItem(_ALM_LOC_KEY); } catch (e) {}

// A finite lat/lon inside its real range. A click-math slip or a legacy
// corrupted value is rejected so it can never drive the sun/moon/timezone math.
function _almValidLatLon(lat, lon) {
  return typeof lat === 'number' && isFinite(lat) && lat >= -90 && lat <= 90 &&
    typeof lon === 'number' && isFinite(lon) && lon >= -180 && lon <= 180;
}

function _getLocation() {
  if (_almLinkPlace) return { lat: _almLinkPlace.lat, lon: _almLinkPlace.lon, name: '', stored: true, known: true };
  var stored = null;
  try { stored = localStorage.getItem(_ALM_PLACE_KEY); } catch (e) {}
  if (!stored) {
    try { stored = sessionStorage.getItem(_ALM_LOC_KEY); } catch (e) {}
    if (stored) _prefWrite(_ALM_PLACE_KEY, stored);
  }
  if (stored) {
    try {
      var loc = JSON.parse(stored);
      if (_almValidLatLon(loc.lat, loc.lon)) {
        return { lat: loc.lat, lon: loc.lon, name: loc.name || '', stored: true, known: true };
      }
    } catch(e) {}
  }
  // Synthetic default: mid-northern latitude at the device offset's rough
  // meridian. Good enough for sun/moon shapes — but callers formatting TIMES
  // must check `stored`: resolving this made-up point to a timezone showed a
  // fresh browser Denver's clock instead of its own (the device already
  // KNOWS its zone; deriving one from invented coordinates loses that).
  var zone = typeof _skyZonePlace === 'function' ? _skyZonePlace(_almDeviceTz()) : null;   // the zone's own city (almanac-skyfacts.js)
  if (zone) return { lat: zone[0], lon: zone[1], name: '', stored: false, known: true };
  // A zone the table does not have: a middle latitude to draw with, and `known: false`
  // so nothing is said that depends on the hemisphere (north, the season).
  return { lat: 34, lon: -new Date().getTimezoneOffset() / 60 * 15, name: '', stored: false, known: false };
}

// The device's IANA zone, resolved once. It cannot change within a page
// lifetime, but Intl.DateTimeFormat().resolvedOptions() builds a full
// formatter every call — far too heavy for the per-frame travel path that
// reads this (measured ~1ms per construction).
var _almDeviceTzCache;
function _almDeviceTz() {
  if (_almDeviceTzCache === undefined) {
    try { _almDeviceTzCache = Intl.DateTimeFormat().resolvedOptions().timeZone || null; }
    catch (e) { _almDeviceTzCache = null; }
  }
  return _almDeviceTzCache;
}

// Timezone used to DISPLAY times for the almanac's home location: the chosen
// location's zone, or the device's own zone when nothing was ever chosen.
function _almDisplayTz(loc) {
  loc = loc || _getLocation();
  return loc.stored ? _almTzForLocation(loc.lat, loc.lon) : _almDeviceTz();
}

// The Sun's rise, set and golden hour (or its polar word) for the day of an instant at a place, in the place's own zone.
function _almSunTimesAt(date, loc) {
  var off;
  try { off = _tzUtcOffsetMin(_almDisplayTz(loc), date); } catch (e) { off = -date.getTimezoneOffset(); }
  return _computeSunTimes(date, loc.lat, loc.lon, off);
}

function _saveLocation(lat, lon, name) {
  if (!_almValidLatLon(lat, lon)) return; // reject a bad click/geolocate outright
  _almLinkPlace = null;   // a place chosen here replaces the one a link brought
  var data = { lat: lat, lon: lon };
  if (name) data.name = name;
  // Kept with the person (see _ALM_PLACE_KEY); the session copy goes, so an
  // older value can never come back through the fallback.
  _prefWrite(_ALM_PLACE_KEY, JSON.stringify(data));
  try { sessionStorage.removeItem(_ALM_LOC_KEY); } catch (e) {}
  // Keep the timezone city list in sync with the new location — otherwise a
  // map click changes the sun/moon math while a stale city stays highlighted.
  _almSelectedTz = _almTzForLocation(lat, lon);
}

// A choice of the person's changed underneath the page (their account's, from another browser, or another tab):
// what shows it is drawn again, from storage, where the values already are. app.js calls this when it takes the
// account's settings; the ZIM's page calls it on the storage event (it has no app.js around it).
var _ALM_PREF_PAGE = [SK.ALMANAC_PLACE, SK.ALM_CLOCKS, SK.ALM_CLOCKS_VIEW, SK.ALM_UNITS, SK.ALM_SKY];
function _almPrefsApplied(keys) {
  var has = function (k) { return keys.indexOf(k) >= 0; };
  if (has(SK.ALM_SKY)) _skySettings = null;
  if (has(SK.ALM_ORRERY_TRIED)) _orreryTriedCache = null;
  if (has(SK.ALMANAC_PLACE)) { _almSelectedTz = null; _almLinkPlace = null; }
  if (_almanacOpen && keys.some(function (k) { return _ALM_PREF_PAGE.indexOf(k) >= 0; })) _renderAlmanacContent();
  if (typeof _aePrefsApplied === 'function') _aePrefsApplied(keys);
}

// Holiday scope — 'region' (default: the one national pack for the chosen or
// detected location) or 'worldwide' (all national packs layered at once, each
// entry tagged with its country). Session-scoped like the location itself: the
// almanac is ephemeral, so a refresh returns to the location-following default.
var _ALM_HOLIDAY_SCOPE_KEY = 'zimi_almanac_holiday_scope';
function _almHolidayScope() {
  try { return sessionStorage.getItem(_ALM_HOLIDAY_SCOPE_KEY) === 'worldwide' ? 'worldwide' : 'region'; }
  catch (e) { return 'region'; }
}
function _almSetHolidayScope(scope) {
  if (scope === _almHolidayScope()) return;
  try { sessionStorage.setItem(_ALM_HOLIDAY_SCOPE_KEY, scope); } catch (e) {}
  if (typeof _drawAlmanacGrid === 'function') _drawAlmanacGrid();
}

function _signalDelay(au) {
  var sec = _lightDelaySeconds(au);
  return { h: Math.floor(sec / 3600), m: Math.floor((sec % 3600) / 60) };
}

function _fmtDuration(h, m) {
  return h + t('alm_h_abbr') + ' ' + m + t('alm_m_abbr');
}

// Translation helpers — t() returns the key itself for missing translations,
// so we must check result !== key to detect misses and fall back to English name.
function _tLookup(k, fallback) { var v = t(k); return v !== k ? v : fallback; }
function _tp(name) { return _tLookup('alm_planet_' + name.toLowerCase(), name); }
function _th(name) {
  if (!name) return '';
  var k = 'alm_hol_' + name.toLowerCase().replace(/[^a-z0-9]/g, '_').replace(/__+/g, '_').replace(/^_|_$/g, '');
  return _tLookup(k, name);
}
function _showerName(s) {
  if (!s) return '';
  return _tLookup('alm_shower_' + s.key, s.key.replace(/_/g, ' '));
}
var _CONST_KEYS = {'Pisces':'pisces','Aries':'aries','Taurus':'taurus','Gemini':'gemini','Cancer':'cancer','Leo':'leo','Virgo':'virgo','Libra':'libra','Scorpius':'scorpius','Ophiuchus':'ophiuchus','Sagittarius':'sagittarius','Capricornus':'capricornus','Aquarius':'aquarius','Bo\u00f6tes':'bootes','Lyra':'lyra','Perseus':'perseus','Draco':'draco','Orion':'orion','Ursa Minor':'ursa_minor'};
// The Sun's ecliptic longitude (degrees) where it enters each constellation
// on the IAU boundaries, ascending. Pisces spans 0 degrees.
var SUN_CONSTELLATION_STARTS = [
  ['Aries', 28.7], ['Taurus', 53.4], ['Gemini', 90.4], ['Cancer', 118.1],
  ['Leo', 138.2], ['Virgo', 174.2], ['Libra', 217.8], ['Scorpius', 241.1],
  ['Ophiuchus', 247.7], ['Sagittarius', 266.3], ['Capricornus', 300.0],
  ['Aquarius', 327.9], ['Pisces', 351.6]
];
function _sunConstellation(sunLon) {
  var rows = SUN_CONSTELLATION_STARTS;
  for (var i = rows.length - 1; i >= 0; i--) if (sunLon >= rows[i][1]) return rows[i][0];
  return rows[rows.length - 1][0];
}

function _tc(name) { var k = _CONST_KEYS[name]; return k ? _tLookup('alm_const_' + k, name) : name; }

// Deep-link wrappers \u2014 turn a localized label into a tappable encyclopedia
// link when the library has a matching ZIM (fail-soft: plain text otherwise).
// Only call these at DOM (innerHTML) render sites, never inside canvas draws.
function _alLink(key, html) {
  return window.AlmanacLinks ? window.AlmanacLinks.wrap(key, html) : html;
}
function _lp(name) { var s = _tp(name); return _alLink('planet:' + name.toLowerCase(), s); }
function _lc(name) { var s = _tc(name); var k = _CONST_KEYS[name]; return k ? _alLink('const:' + k, s) : s; }
// Link an astronomy/timekeeping TERM by its map suffix (key = 'term:<suffix>').
// `html` is the already-localized, already-escaped display text.
function _lterm(suffix, html) { return _alLink('term:' + suffix, html); }
// Link a season by its article key ('winter'|'spring'|'summer'|'autumn').
function _lseason(key, html) { return key ? _alLink('season:' + key, html) : html; }
// A star by its proper name (the sky's, or the Nautical Almanac's): its key is the
// name lowercased, each run of other characters one underscore ("Al Na'ir" is
// star:al_na_ir). Plain text where the name has no entry.
function _almStarKey(name) { return 'star:' + String(name).toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, ''); }
function _lstar(name, html) { return _alLink(_almStarKey(name), html == null ? _almEsc(name) : html); }

function _dayOfYear(date) {
  // setFullYear, not new Date(year,…): the constructor folds years 0–99 into
  // 1900–1999, which turns Jan 1 of an ancient/typed year into a date ~2000
  // years off and makes day-of-year wildly negative. Reachable now that the
  // time machine travels to arbitrary years.
  // Counted between the two calendar days as UTC midnights, so a day that is 23 or 25 hours long (the clocks changing) is still one day
  // (the local midnights' difference read the first hour after midnight as the day before, all summer).
  var start = new Date(0), day = new Date(0);
  start.setUTCFullYear(date.getFullYear(), 0, 1);
  day.setUTCFullYear(date.getFullYear(), date.getMonth(), date.getDate());
  return Math.round((day - start) / MS_PER_DAY) + 1;
}

// The day of the year with the hours in it (local noon = the whole day), so the Sun's declination drifts and does not step at midnight.
function _dayOfYearFraction(date) {
  var h = date.getHours() + date.getMinutes() / 60 + date.getSeconds() / 3600;
  return _dayOfYear(date) + h / 24 - 0.5;
}
function _solarB(dayOfYear) { return (dayOfYear - 1) * 2 * Math.PI / 365; }

function _solarDeclination(B) {
  return 0.006918 - 0.399912 * Math.cos(B) + 0.070257 * Math.sin(B) - 0.006758 * Math.cos(2 * B) + 0.000907 * Math.sin(2 * B) - 0.002697 * Math.cos(3 * B) + 0.00148 * Math.sin(3 * B);
}

function _eqOfTime(B) {
  return 229.18 * (0.000075 + 0.001868 * Math.cos(B) - 0.032077 * Math.sin(B) - 0.014615 * Math.cos(2 * B) - 0.04089 * Math.sin(2 * B));
}

function _almEsc(s) { return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }


function _cancelAllRAF() {
  _almanacLoopsHeld = true;
  if (_almanacOrreryRAF) { cancelAnimationFrame(_almanacOrreryRAF); _almanacOrreryRAF = null; }
  _skyPause();
  _tzClockHalt();
}
function _resumeAllRAF() {
  _almanacLoopsHeld = false;
  _orreryLastFrame = performance.now();  // prevent time-jump after tab was hidden
  if (typeof _orreryAnimate === 'function') _orreryAnimate();
  _skyResume();
  if (typeof _startTzClock === 'function') _startTzClock();
}
// Pause all animation loops when tab is backgrounded
document.addEventListener('visibilitychange', function() {
  if (!_almanacOpen) return;
  if (document.hidden) {
    _cancelAllRAF();
  } else {
    _resumeAllRAF();
  }
});

// When an in-almanac deep link opens an article, we suspend the almanac (hide
// it so the reader shows) but KEEP its #almanac history entry, and stash the
// scroll offset here so Back — browser or in-app — returns to the same spot.
// null means "the open reader did not originate in the almanac".
var _almReturnScroll = null;

// ── First sight ──
// No veil, no spinner: the page is the page from the tap. app.js draws its first frame (_almFirstFrame: the date, the time, the
// phase, the tiles with their labels, the sky's place) before this file has been read, and the open here draws the same
// head over it in the same places. What would be seen being built is held where it is made, not behind a cover: the Moon's
// disc is clear until its map is in and then fades in (body.alm-moon-wait), the sky keeps its size and the hour's colour
// (_almSkyPreStyle) and is painted once, when it is the picture that stays (_almSkyHold; it fades in), the tiles are
// worked out with the draw (_skyFactsPrimeHtml), the panels below come after the page is shown (the frame after the head).
var ALM_REVEAL_MAX_MS = 5000;
var ALM_PANELS_SETTLE_MS = 3200;      // after the page is shown, the panels under the calendar wait this long (or for a hand on the page)
var ALM_EARTH_IDLE_MS = 6000;         // and the 3D view's files this long, then for a quiet moment
var _almRevealing = false, _almRevealTimer = 0, _almShownAt = 0;   // _almShownAt: when the page was shown (0: not yet)
var _almShownJobs = [];               // run when the page is shown: [fn]
function _almFirstOpenBegin() {
  _almRevealing = true;
  _almShownAt = 0;
  _almSkyHoldUntil = performance.now() + ALM_SKY_HOLD_MS;
  clearTimeout(_almRevealTimer);
  _almRevealTimer = setTimeout(_almReveal, ALM_REVEAL_MAX_MS);
}
// The first sky is not painted until it is the picture that stays (almanac-sky.js _skyFirstSight): the GPU's, with its
// stars and the Milky Way, or the Canvas 2D sky where there is no GPU. Until then the canvas shows the hour's colour in its
// place. Held at most ALM_SKY_HOLD_MS: a sky that is slow is painted as it can be.
var ALM_SKY_HOLD_MS = 5000, _almSkyHoldUntil = 0;
function _almSkyHold() { return _almSkyHoldUntil > performance.now(); }
// The sky is the picture that stays: it comes in over its place (almanac.css .alm-sky-in).
function _almSkySettled() {
  _almSkyHoldUntil = 0;
  var cv = typeof _skyState !== 'undefined' && _skyState && _skyState.canvas, wrap = cv && cv.parentElement;
  if (wrap && cv.style) {   // the hour's colour that stood in its place fades off the picture (almanac.css .alm-sky-in)
    wrap.style.setProperty('--sky-pre', cv.style.getPropertyValue('--sky-pre') || 'none');
    wrap.classList.add('alm-sky-in');
    setTimeout(function () { wrap.classList.remove('alm-sky-in'); }, 600);
  }
}
var ALM_MOON_WAIT_MS = 3000;   // the page is drawn without the Moon's map when it has not come by then (the disc is drawn again when it does)
var ALM_FONT_WAIT_MS = 300;    // the fonts the page asked for are waited for this long (the page is drawn in the system's until they come)
// The head is on the page: the next frame shows it. (The sky settling used to be the signal; it is the GPU's, seconds on a phone.)
function _almHeadDrawn() {
  if (!_almRevealing) return;
  var show = function () { requestAnimationFrame(_almReveal); };   // the frame after the one that drew the sky
  if (!(document.fonts && document.fonts.ready)) { show(); return; }
  var late = setTimeout(show, ALM_FONT_WAIT_MS);
  document.fonts.ready.then(function () { clearTimeout(late); show(); }, show);
}
function _almReveal() {
  clearTimeout(_almRevealTimer);
  if (!_almRevealing) return;
  _almRevealing = false;
  _almSeaPending = false;
  _almShownAt = performance.now();
  if (typeof _skyKickDirty === 'function' && typeof _skyState !== 'undefined' && _skyState && !_skyState.settled) _skyKickDirty();   // shown at the cap with no picture yet: painted as it can be, now
  var jobs = _almShownJobs;
  _almShownJobs = [];
  jobs.forEach(function (fn) { if (_almanacOpen) fn(); });
}
// fn once the page is shown (at once when it is, or was never veiled).
function _almWhenShown(fn) {
  if (_almRevealing) _almShownJobs.push(fn); else fn();
}
// fn once the page is shown AND a frame of it has been painted: what is heavy (the GPU's shaders, the sky's first
// picture) must not stand between the person and the page that is ready (at once, in the next task, when it already is).
function _almAfterShown(fn) {
  _almWhenShown(function () {
    requestAnimationFrame(function () { setTimeout(function () { if (_almanacOpen) fn(); }, 0); });
  });
}
function _almFirstOpenCancel() {
  clearTimeout(_almRevealTimer);
  _almRevealing = false;
  _almShownJobs = [];
  _almSkyHoldUntil = 0;
  if (typeof _almFirstFrameOff === 'function') _almFirstFrameOff();
  if (document.body) document.body.classList.remove('alm-moon-wait');
}

// ── The Almanac's files, fetched when first needed ──
// Every later file of the Almanac comes through here, at the address this page's build gave it (_almAsset). A file that does
// not come is asked for once more a moment later (a server restarting under the page answers again within a second). One
// that still does not come is either refused (the server is a newer build than this page: the page reloads into it, since
// what was asked for can never come) or out of reach, and then the page says so instead of doing nothing.
var ALM_SCRIPT_RETRY_MS = 800;             // long enough for a restart, short enough that a tap still feels answered
var ALM_PART_FAILED_GAP_MS = 30000;        // one notice for a burst of files that failed together
var _almPartFailedAt = -Infinity;
function _almScriptTag(src) {
  return new Promise(function (resolve) {
    var el = document.createElement('script');
    el.src = src;
    el.onload = function () { resolve(true); };
    el.onerror = function () { el.remove(); resolve(false); };
    document.head.appendChild(el);
  });
}
function _almLater(ms) { return new Promise(function (resolve) { setTimeout(resolve, ms); }); }
function _almPartFailed() {
  var say = function () {
    var now = performance.now();
    if (now - _almPartFailedAt < ALM_PART_FAILED_GAP_MS || typeof _showToast !== 'function') return;
    _almPartFailedAt = now;
    _showToast(t('alm_part_failed'));
  };
  if (typeof _buildBrokenReload !== 'function') { say(); return; }
  _buildBrokenReload().then(function (reloading) { if (!reloading) say(); });
}
// One file: true once it ran, false when it could not be had (and the next ask tries again).
function _almScript(src) {
  return _almScriptTag(src).then(function (ok) {
    return ok || _almLater(ALM_SCRIPT_RETRY_MS).then(function () { return _almScriptTag(src); });
  }).then(function (ok) { if (!ok) _almPartFailed(); return ok; });
}
// Several files that run in order, as one scope: resolves once all ran, rejects when one could not be had. All are fetched
// at once (preloaded), but each runs only after the one before it ran: a file that fails is asked for again before anything
// after it runs, and when it still does not come nothing after it runs at all (a later file run without the names an
// earlier one declares breaks half way, and leaves its own names declared as if it had worked).
function _almScriptsInOrder(srcs) {
  srcs.forEach(_almPreload);
  return srcs.reduce(function (before, src) {
    return before.then(function () { return _almScript(src).then(function (ok) { if (!ok) throw new Error(src); }); });
  }, Promise.resolve());
}
// A file asked for ahead of its turn to run (its script tag then takes the answer instead of asking again).
function _almPreload(src) {
  var l = document.createElement('link');
  l.rel = 'preload'; l.as = 'script'; l.href = src;
  l.onerror = function () { l.remove(); };   // (kept once in: the tag that runs it takes the preloaded answer)
  document.head.appendChild(l);
}

// ── The 3D view's files ──
// The ephemeris and the Earth view are not on the page's way in: they load once the page is shown and the person has
// been quiet a while, or at the first thing that needs them (a touch on the Moon, a lift, the way in from the sky or the
// orrery). three.js, its maps and the space tracks come later still, with the view (almanac-earth.js _aePrepare).
var _almEarthLoading = null;
function _almLoadEarth() {
  if (typeof window.openAlmanacEarth === 'function') return Promise.resolve();
  if (_almEarthLoading) return _almEarthLoading;
  var loading = _almEarthLoading = _almScriptsInOrder(typeof _ALM_EARTH_SRCS !== 'undefined' ? _ALM_EARTH_SRCS : []);
  loading.then(function () {   // the sky's ISS waits on these files' satellite elements (_skyPollSatsTick)
    if (typeof _skyState !== 'undefined' && _skyState && !_skyTimers.sats) _skyPollSats(0);
  }, function () { if (_almEarthLoading === loading) _almEarthLoading = null; });
  return loading;
}
// The same asked ahead of any need: nothing waits on it, so nothing hears whether it came.
function _almWarmEarth() { _almLoadEarth().catch(function () {}); }
// A device that asks to save data, or has little memory or few cores, does not fetch the 3D view's files ahead of the
// tap: they come at the first thing that needs them.
var ALM_LOW_MEMORY_GB = 2;
var ALM_LOW_CORES = 2;
function _almLowPower() {
  if (typeof ZimiCap !== 'undefined') return ZimiCap.lowPower();   // the one decision (capability.js); the test below is for its absence
  var n = navigator, c = n.connection;
  return !!((c && c.saveData) || (n.deviceMemory && n.deviceMemory <= ALM_LOW_MEMORY_GB) || (n.hardwareConcurrency && n.hardwareConcurrency <= ALM_LOW_CORES));
}
function _almEarthLater() {
  if (_almLowPower()) return;
  _almWhenShown(function () {
    setTimeout(function () {
      if (_almanacOpen) whenQuiet(function () { if (_almanacOpen) _almWarmEarth(); }, { key: 'alm-earth', priority: QUIET_PRI_PREPARE, maxWaitMs: ALM_PANELS_SETTLE_MS * 4 });
    }, ALM_EARTH_IDLE_MS);
  });
}

function _openAlmanacInner(replaceState) {
  _almanacOpen = true;
  // A reload or a shared link: the moment, rate and place are in place before the first draw (the address, below).
  var link = replaceState && !_almReturning && !_almLinkSeen && _almIsLinkHash(location.hash) ? _almLinkParse(location.hash) : null;
  _almLinkSeen = true;
  if (link) _almLinkApplyClock(link);
  _almanacLoopsHeld = false; // the last close (_cancelAllRAF) held them
  document.body.classList.add('almanac-mode');
  // The reload-into-almanac boot gate (stamped by the head bootstrap before
  // first paint) has done its job once the real almanac chrome is up.
  document.documentElement.classList.remove('almanac-boot', 'alm-first');
  setTimeout(function () { document.documentElement.classList.remove('alm-3d-boot'); }, 8000);   // never held longer than this, whatever the link did
  var url = location.pathname + location.search + (_almIsLinkHash(location.hash) ? location.hash : '#almanac');
  if (replaceState) history.replaceState({ mode: 'almanac' }, '', url);
  else history.pushState({ mode: 'almanac' }, '', url);
  var el = document.getElementById('almanac-view');
  el.classList.add('open');
  // Deep-links: fresh library check per open, and one delegated tap handler.
  if (window.AlmanacLinks) { window.AlmanacLinks.reset(); window.AlmanacLinks.bind(el); }
  var mv = document.getElementById('main-view');
  if (mv) mv.classList.add('hidden');
  _almPrevTitle = document.title;
  document.title = ALM_DOC_TITLE;   // the tab, the window and the print-out are called Zimi Almanac
  _setWindowTitle(ALM_DOC_TITLE);
  // Integrate with topbar like manage view
  if (typeof updateTopbar === 'function') updateTopbar();
  var qEl = document.getElementById('q');
  if (qEl) qEl.placeholder = t('almanac');
  // Opened afresh it is at the top, on the Moon: the page keeps its element, and with it where it was last scrolled
  // to. (Back from a page opened out of it puts the offset back after this: _reopenAlmanacFromLink.) Before the
  // draw, so a fresh open is not taken for a redraw in place, which draws every panel before the first paint.
  var scroller = document.getElementById('almanac-content');
  if (scroller && !_almReturning) scroller.scrollTop = 0;
  // A page opened afresh is veiled until it is drawn; one come back to (an article read and left) is drawn in place.
  var veiled = !_almReturning;
  if (veiled) _almFirstOpenBegin();
  if (veiled && typeof _sgInit === 'function') {
    // The GPU sky starts compiling, and its data coming, once the head is shown: beside the page, not before it.
    _almAfterShown(function () {
      _sgInit();
      if (typeof _sgPrefetch === 'function') { var loc0 = _getLocation(); _sgPrefetch(_sgWantsMilkyWay(_sunPosition(_almFocusInstant(), loc0.lat, loc0.lon).altitude)); }
    });
  }
  // Drawn at once; the disc waits for the Moon's map under body.alm-moon-wait (clear, so it holds its place) and comes in
  // over it, so the head is not held for a picture (app.js _moonTexThen).
  var draw = function () {
    if (!_almanacOpen) return;
    if (veiled && typeof _moonTexReady !== 'undefined' && !_moonTexReady) {
      document.body.classList.add('alm-moon-wait');
      var clear = function () { document.body.classList.remove('alm-moon-wait'); };
      _moonTexThen(clear);
      setTimeout(clear, ALM_MOON_WAIT_MS);
    }
    _renderAlmanacContent();
    var sc = document.getElementById('almanac-content');
    if (sc) sc.scrollTop = 0;
    if (link) _almLinkRestoreView(link); else _almLinkStart();
    var disc = veiled && document.querySelector('#almanac-head .almanac-moon-sprite');
    if (disc) { disc.classList.add('alm-in'); var glow = document.querySelector('#almanac-head .almanac-moon-glow'); if (glow) glow.classList.add('alm-in'); }   // the first frame's disc was clear: this one comes in over its place
    _almHeadDrawn();
  };
  draw();
  // Zimi's header is in place under the Almanac: nothing in it slides the
  // header, so one left away by the page before (an article scrolled on a
  // phone) would keep the Almanac's own header, its date, behind the bar.
  if (typeof _chromeReset === 'function') _chromeReset();
  if (typeof _armTapRelay === 'function') _armTapRelay(true);
}

// Shared visual/animation teardown for leaving the almanac. Does NOT touch
// history — the caller decides whether to strip the #almanac entry (a real
// close) or preserve it (a deep-link suspend that Back should return to).
function _almanacTeardown() {
  if (typeof _almPrevTitle === 'string' && _almPrevTitle && typeof document !== 'undefined' && document.title === ALM_DOC_TITLE) { document.title = _almPrevTitle; if (typeof _setWindowTitle === 'function') _setWindowTitle(_almPrevTitle); }
  _almanacOpen = false;
  _almLinkStop();
  _almFirstOpenCancel();
  if (typeof _chromeReset === 'function') _chromeReset();
  // Pointing the phone (almanac-look.js) lives on the Almanac and goes with it.
  if (typeof closeAlmanacLook === 'function') closeAlmanacLook(true);
  _almHeroLiveStop();
  document.body.classList.remove('almanac-mode');
  if (typeof _armTapRelay === 'function') _armTapRelay(false);
  if (typeof _almTravelUnfreeze === 'function') _almTravelUnfreeze();
  // The 3D Earth (almanac-earth.js, loaded after this file) gives its GPU
  // memory back: a phone keeps a tab that holds less.
  if (typeof _aeRelease === 'function') _aeRelease();
  _cancelAllRAF();
  if (typeof _skyStop === 'function') _skyStop();
  _almSelectedTz = null;
  // The clock stops, and the next open starts at real time; the orrery's state goes with it.
  _almEdEnd();
  _almRunToStop();
  _almClockHaltRaf();
  _almRate = 1;
  _almClockStale = false;
  if (typeof _orreryClockReset === 'function') _orreryClockReset(true);
  document.getElementById('almanac-view').classList.remove('open');
  var mv = document.getElementById('main-view');
  if (mv) mv.classList.remove('hidden');
  _setWindowTitle('Zimi');
  if (typeof updateTopbar === 'function') updateTopbar();
  var qEl = document.getElementById('q');
  if (qEl) qEl.placeholder = t('search_placeholder');
}

function closeAlmanac() {
  if (!_almanacOpen) return;
  _almReturnScroll = null; // an explicit close cancels any pending return
  _almanacTeardown();
  if (typeof _momReset === 'function') _momReset(false);
  _almFocus = null;   // the next open is at real time, now
  _almSelectedJDN = _almTodayJDN;
  // Remove #almanac hash without adding history entry
  if (_almIsLinkHash(location.hash)) {
    history.replaceState(history.state, '', location.pathname + location.search);
  }
  if (typeof _earthAlmanacClosed === 'function') _earthAlmanacClosed();
}

// -- The address ---------------------------------------------------------------------------------------------------------
// The URL always says where the person is, so a reload (iOS discards background tabs), a bookmark or a shared link comes back to
// the same moment: #almanac?t=<epoch seconds>&r=<rate>&p=<lat>,<lon>&s=<scroll px>&v=<3D view>&c=<dist>,<az>,<el>&n=<x>,<y>,<z>&f=1.
// Only what differs from a fresh open is written: real time at now writes no t or r, so a plain reload shows now. Written with
// replaceState (one history entry, however far the person goes), read once, at the open that follows a load. The 3D view's part
// is almanac-earth.js (_aeLinkParts, _aeLinkOpen), which also holds the table of what a link can open (m=<mode>&k=<its values>).
var ALM_LINK_MS = 500;                  // how often the address is brought up to date
var ALM_LINK_SCROLL_TRIES = 30, ALM_LINK_SCROLL_MS = 150;   // the page may still be growing when the scroll is put back
var ALM_LINK_PLACE_SAME = 0.006;        // degrees: a link's place within this of the saved one is the saved one
var _almLinkPlace = null;               // { lat, lon }: a place that came with a link; never stored, gone when one is chosen
function _almIsLinkHash(h) { return /^#almanac(\?|$)/.test(h || ''); }
var _almLinkTimer = 0, _almLinkLast = '', _almLinkSeen = false;
function _almLinkNums(str, n) {
  var a = String(str == null ? '' : str).split(',').map(function (x) { return x === '' ? NaN : Number(x); });
  return a.length === n && a.every(isFinite) ? a : null;
}
function _almLinkParse(hash) {
  var q = hash.indexOf('?'), P = new URLSearchParams(q < 0 ? '' : hash.slice(q + 1));
  var num = function (k) { var v = P.get(k); return v !== null && v !== '' && isFinite(Number(v)) ? Number(v) : null; };
  return { t: num('t'), r: num('r'), p: _almLinkNums(P.get('p'), 2), s: Math.max(0, num('s') || 0),
    v: P.get('v') || '', c: _almLinkNums(P.get('c'), 3), n: _almLinkNums(P.get('n'), 3), f: P.get('f') === '1', m: P.get('m') || '', k: P.get('k') || '', x: P.get('x') || '' };
}
function _almLinkApplyClock(link) {
  if (link.p && _almValidLatLon(link.p[0], link.p[1])) {
    var own = _getLocation();
    _almLinkPlace = own.stored && Math.abs(own.lat - link.p[0]) < ALM_LINK_PLACE_SAME && Math.abs(own.lon - link.p[1]) < ALM_LINK_PLACE_SAME ? null : { lat: link.p[0], lon: link.p[1] };
  }
  var at = link.t === null ? null : new Date(link.t * 1000);
  if (at && !isNaN(at.getTime())) _almFocus = _almClampInstant(at);
  if (link.r !== null) {
    var top = ALM_RATE_SECS[0], r = Math.max(-top, Math.min(top, link.r));
    _almRate = _almRateIsReal(r) ? 1 : Math.abs(r) < 0.05 ? 0 : r;
    if (_almRate === 0 && !_almFocus) _almFocus = new Date();
  }
}
// The part of the address that is the page's own: the scroll put back, and the 3D view opened where it was. The address
// is not written until both are done, or the first write would replace what is yet to be read.
var _almScrollWanted = false;          // the address's scroll is yet to be put back: the panels it scrolls to are not held back
function _almLinkRestoreView(link) {
  var left = 1, done = function () { if (--left === 0 && _almanacOpen) _almLinkStart(); };
  var sc = document.getElementById('almanac-content');
  _almClockSync();
  if (sc && link.s > 0) {
    left++;
    var tries = 0, stopped = false, kinds = ['wheel', 'touchstart', 'pointerdown', 'keydown'];
    _almScrollWanted = true;
    var stop = function () { stopped = true; _almScrollWanted = false; kinds.forEach(function (k) { sc.removeEventListener(k, stop); }); };
    kinds.forEach(function (k) { sc.addEventListener(k, stop, { passive: true }); });
    (function put() {
      if (stopped || !_almanacOpen) { stop(); done(); return; }
      sc.scrollTop = link.s;
      if (Math.abs(sc.scrollTop - link.s) <= 2 || ++tries >= ALM_LINK_SCROLL_TRIES) { stop(); done(); return; }
      setTimeout(put, ALM_LINK_SCROLL_MS);
    })();
  }
  if (link.v) {
    left++;
    _almLoadEarth().then(function () {
      if (_almanacOpen && typeof _aeLinkOpen === 'function') _aeLinkOpen(link);
    }).catch(function () {}).then(function () { document.documentElement.classList.remove('alm-3d-boot'); done(); });   // (the view is up, or could not be: the page is shown)
  }
  done();
}
function _almLinkHash() {
  var parts = [], sc = document.getElementById('almanac-content');
  if (_almFocus && (_almRate !== 1 || !_almIsLiveNow(_almFocus))) parts.push('t=' + Math.round(_almFocus.getTime() / 1000));
  if (_almRate !== 1) parts.push('r=' + Number(_almRate.toPrecision(3)));
  // The saved place is not written (a link passed on would carry where someone lives); one that came with a link stays in it.
  if (_almLinkPlace) parts.push('p=' + Number(_almLinkPlace.lat.toFixed(2)) + ',' + Number(_almLinkPlace.lon.toFixed(2)));
  if (sc && sc.scrollTop >= 1) parts.push('s=' + Math.round(sc.scrollTop));
  if (typeof _aeLinkParts === 'function') parts = parts.concat(_aeLinkParts());
  return '#almanac' + (parts.length ? '?' + parts.join('&') : '');
}
function _almLinkWrite() {
  if (!_almanacOpen || !_almIsLinkHash(location.hash)) return;
  var h = _almLinkHash();
  if (h === _almLinkLast && h === location.hash) return;   // (the address can be put back by a history step, e.g. the view's close: it is then written again)
  _almLinkLast = h;
  try { history.replaceState(history.state, '', location.pathname + location.search + h); } catch (e) {}
}
function _almLinkStart() {
  clearInterval(_almLinkTimer);
  _almLinkTimer = setInterval(_almLinkWrite, ALM_LINK_MS);
  _almLinkWrite();
}
function _almLinkStop() { clearInterval(_almLinkTimer); _almLinkTimer = 0; _almLinkLast = ''; }
// A discarded tab keeps the last thing written: the latest is written as the page goes out of sight.
document.addEventListener('visibilitychange', function () { if (document.hidden && _almLinkTimer) _almLinkWrite(); });
window.addEventListener('pagehide', function () { if (_almLinkTimer) _almLinkWrite(); });

// Suspend the almanac to open a deep-linked article: tear down the visuals but
// leave the #almanac history entry intact so a Back returns here. Returns the
// scroll offset to restore on return (the caller stamps it into _almReturnScroll
// AFTER openArticle, since openArticle clears the flag for normal opens).
function _suspendAlmanacForLink() {
  var content = document.getElementById('almanac-content');
  var sc = content ? content.scrollTop : 0;
  if (_almanacOpen) _almanacTeardown();
  return sc;
}

// Reopen the almanac after a Back from a deep-linked article and restore the
// scroll offset. The current history entry is already the #almanac one, so we
// reuse it (replaceState) rather than pushing a new one.
var _almReturning = false;   // _reopenAlmanacFromLink is opening it, back to where the reader was
function _reopenAlmanacFromLink() {
  var target = _almReturnScroll;
  _almReturnScroll = null;
  // Back to a place: the page is drawn whole at once (a redraw in place), so the offset has its full height to land in.
  _almReturning = !!target;
  try { _openAlmanacInner(true); } finally { _almReturning = false; }
  if (!target) return;
  var content = document.getElementById('almanac-content');
  if (!content) return;
  // The drift bug: a fixed-delay restore could fire while the content was still
  // short (canvases sizing, images decoding), so scrollTop clamped to a smaller
  // maxScroll and landed a few pixels above the saved spot — and each round trip
  // re-saved that drifted value. Instead, re-assert the offset every frame the
  // content height is still changing, then once more when it settles. Bounded to
  // ~1s so it never fights a later user scroll.
  //
  // The late sections (the place's tides, the Rosetta) arrive after that and
  // may first stand at a guessed height. The offset was taken with them in
  // place, so until they have arrived the restore holds it (_almKeepStill
  // defers to content._almRestoreTo rather than adding their growth on top),
  // and a hand on the page ends it at once.
  content.scrollTop = target;
  content._almRestoreTo = target;
  var lastH = -1, stableFrames = 0, frames = 0, dropped = false;
  var drop = function () {
    if (dropped) return;
    dropped = true;
    content._almRestoreTo = null;
    _ALM_HAND_EVENTS.forEach(function (ev) { content.removeEventListener(ev, drop); });
  };
  _ALM_HAND_EVENTS.forEach(function (ev) { content.addEventListener(ev, drop, { passive: true }); });
  (function settle() {
    if (dropped) return;
    var h = content.scrollHeight;
    if (h !== lastH) { lastH = h; stableFrames = 0; content.scrollTop = target; }
    else { stableFrames++; }
    var settled = stableFrames >= 4 && !_almLateArriving();
    if (++frames < _ALM_RESTORE_MAX_FRAMES && !settled) { requestAnimationFrame(settle); return; }
    content.scrollTop = target; // final assert once the height has settled
    drop();
  })();
}
// A scroll the reader makes (not one the page makes) ends a restore.
var _ALM_HAND_EVENTS = ['wheel', 'touchstart', 'pointerdown', 'keydown'];
// Frames a restore may wait for the late sections (~3s): bounded, so a
// section that never arrives cannot hold the page.
var _ALM_RESTORE_MAX_FRAMES = 180;

// ── Timezone formatting ──
// Cached per lang|tz: the travel clock reads this every frame, and the name
// was always computed from NOW (not the focused instant), so within a session
// it is constant. (A session running across a live DST switch would keep the
// pre-switch abbreviation until reload — an acceptable trade for dropping a
// formatter construction + formatToParts from the per-frame path.)
var _formatTzCache = {};
// The zone's short name (e.g. "PST") at instant `at` (default now), for the
// shown location's zone when tz is given. At the instant, not now: travelled
// to January from September, the header read PDT. The formatter is cached;
// the name depends on the date, so it is not.
function _formatTimezone(lang, tz, at) {
  var loc = lang || ((typeof _currentLang !== 'undefined') ? _currentLang : 'en');
  var key = loc + '|' + (tz || '');
  try {
    var fmt = _formatTzCache[key];
    if (!fmt) {
      var opts = { timeZoneName: 'short' };
      if (tz) opts.timeZone = tz;
      fmt = _formatTzCache[key] = new Intl.DateTimeFormat(loc, opts);
    }
    var parts = fmt.formatToParts(at || new Date());
    for (var i = 0; i < parts.length; i++) {
      if (parts[i].type === 'timeZoneName') return parts[i].value;
    }
  } catch (e) {}
  return '';
}

// Curated offline "on this day" feed — space & science milestones, keyed by
// "MM-DD" (1-based month, zero-padded). Purely static data so it works forever
// with no network. Kept deliberately tight: iconic, verifiable events only.
var _ON_THIS_DAY = {
  '01-01': [{ y: 1801, t: 'Giuseppe Piazzi discovers Ceres from Palermo — the first asteroid, now a dwarf planet.', w: 'ev:ceres' }],
  '01-02': [{ y: 1959, t: 'The Soviet Luna 1 becomes the first spacecraft to escape Earth’s gravity.', w: 'ev:luna1' }],
  '01-03': [{ y: 2019, t: 'China’s Chang’e 4 makes the first-ever soft landing on the Moon’s far side.', w: 'ev:change4' }],
  '01-04': [{ y: 1643, t: 'Isaac Newton is born in Lincolnshire (New Style calendar).', w: 'ev:newton' }],
  '01-05': [{ y: 2005, t: 'Eris is discovered — the find that got Pluto reclassified as a dwarf planet.', w: 'ev:eris' }],
  '01-07': [{ y: 1610, t: 'Galileo sees four points of light beside Jupiter — the first moons found around another planet.', w: 'ev:jupiter' }],
  '01-14': [{ y: 2005, t: 'ESA’s Huygens probe lands on Titan, the most distant landing ever made.', w: 'ev:titan' }],
  '01-23': [{ y: 1907, t: 'Hideki Yukawa is born in Tokyo; he predicted the meson and won Japan’s first Nobel Prize.', w: 'ev:yukawa' }],
  '01-28': [{ y: 1986, t: 'Space Shuttle Challenger breaks apart 73 seconds after launch, killing all seven crew.', w: 'ev:challenger' }],
  '01-31': [{ y: 1958, t: 'Explorer 1 launches and discovers the Van Allen radiation belts.', w: 'ev:explorer1' }],
  '02-07': [{ y: 1984, t: 'Bruce McCandless makes the first untethered spacewalk, flying free on a jetpack.', w: 'ev:mccandless' }],
  '02-08': [{ y: 1834, t: 'Dmitri Mendeleev is born; his periodic table predicted elements nobody had found yet.', w: 'ev:mendeleev' },
             { y: 1865, t: 'Gregor Mendel presents his pea-plant experiments, founding genetics.', w: 'ev:mendel' }],
  '02-11': [{ y: 2016, t: 'LIGO announces the first direct detection of gravitational waves, from two merging black holes.', w: 'ev:ligo' }],
  '02-12': [{ y: 1809, t: 'Charles Darwin is born.', w: 'ev:darwin' }],
  '02-14': [{ y: 1990, t: 'Voyager 1 turns around and photographs Earth as a pale blue dot, 6 billion km away.', w: 'ev:voyager1' }],
  '02-15': [{ y: 1564, t: 'Galileo Galilei is born in Pisa.', w: 'ev:galileogalilei' }],
  '02-18': [{ y: 1930, t: 'Clyde Tombaugh discovers Pluto.', w: 'ev:pluto' }],
  '02-19': [{ y: 1473, t: 'Nicolaus Copernicus is born in Toruń — he moved the Sun to the centre.', w: 'ev:copernicus' }],
  '02-20': [{ y: 1986, t: 'The Soviet Union launches the core of Mir, humanity’s home in orbit for 15 years.', w: 'ev:mir' }],
  '02-24': [{ y: 1968, t: 'Jocelyn Bell Burnell’s discovery of pulsars is announced.', w: 'ev:bellburnell' }],
  '03-13': [{ y: 1781, t: 'William Herschel discovers Uranus — the first planet found with a telescope.', w: 'ev:uranus' }],
  '03-14': [{ y: 1879, t: 'Albert Einstein is born in Ulm.', w: 'ev:einstein' }, { y: 2018, t: 'Stephen Hawking dies.', w: 'ev:hawking' }],
  '03-16': [{ y: 1926, t: 'Robert Goddard launches the first liquid-fuelled rocket.', w: 'ev:goddard' }],
  '03-18': [{ y: 1965, t: 'Alexei Leonov leaves his capsule for 12 minutes — the first spacewalk.', w: 'ev:leonov' }],
  '03-23': [{ y: 1882, t: 'Emmy Noether is born; her theorem ties every symmetry in physics to a conservation law.', w: 'ev:noether' },
             { y: 2001, t: 'Mir is guided to a controlled fiery end over the Pacific.', w: 'ev:mir' }],
  '04-12': [{ y: 1961, t: 'Yuri Gagarin orbits the Earth — the first human in space.', w: 'ev:gagarin' },
             { y: 1981, t: 'The first Space Shuttle, Columbia, launches.', w: 'ev:columbia' }],
  '04-13': [{ y: 1970, t: 'An oxygen tank explodes aboard Apollo 13; the crew improvise their way home.', w: 'ev:apollo13' }],
  '04-19': [{ y: 1971, t: 'The Soviet Union launches Salyut 1, the first space station.', w: 'ev:salyut1' }],
  '04-24': [{ y: 1990, t: 'The Hubble Space Telescope launches aboard Discovery.', w: 'ev:hubble' }],
  '04-25': [{ y: 1953, t: 'Watson and Crick publish DNA’s double helix, built on Rosalind Franklin’s X-ray images.', w: 'ev:franklin' }],
  '05-05': [{ y: 1961, t: 'Alan Shepard makes a 15-minute suborbital hop, the first American in space.', w: 'ev:shepard' }],
  '05-08': [{ y: 1980, t: 'The WHO declares smallpox eradicated — the only human disease ever wiped out.', w: 'ev:smallpox' }],
  '05-12': [{ y: 1910, t: 'Dorothy Hodgkin is born; she mapped penicillin, vitamin B12 and insulin by X-ray.', w: 'ev:hodgkin' }],
  '05-14': [{ y: 1796, t: 'Edward Jenner performs the first vaccination, against smallpox.', w: 'ev:jenner' },
             { y: 2021, t: 'China’s Zhurong rover lands on Mars.', w: 'ev:zhurong' }],
  '05-25': [{ y: 1961, t: 'JFK challenges the U.S. to land a man on the Moon before the decade is out.', w: 'ev:jfk' }],
  '05-30': [{ y: 1975, t: 'The European Space Agency is founded, pooling the continent’s space programmes.', w: 'ev:esa' }],
  '06-13': [{ y: 2010, t: 'Japan’s Hayabusa returns the first samples ever collected from an asteroid.', w: 'ev:hayabusa' }],
  '06-16': [{ y: 1963, t: 'Valentina Tereshkova becomes the first woman in space, alone for three days.', w: 'ev:tereshkova' }],
  '06-18': [{ y: 1983, t: 'Sally Ride becomes the first American woman in space.', w: 'ev:sallyride' }],
  '06-23': [{ y: 1912, t: 'Alan Turing is born; he defined what a computer is before one existed.', w: 'ev:turing' }],
  '06-26': [{ y: 2000, t: 'The first draft of the human genome is announced.', w: 'ev:genome' }],
  '06-30': [{ y: 1908, t: 'A meteor explodes over Tunguska, Siberia, flattening 2,000 km² of forest.', w: 'ev:tunguska' }],
  '07-04': [{ y: 1997, t: 'Mars Pathfinder lands, delivering Sojourner — the first rover on another planet.', w: 'ev:pathfinder' },
             { y: 2012, t: 'CERN announces the discovery of the Higgs boson.', w: 'ev:higgs' }],
  '07-14': [{ y: 2015, t: 'New Horizons flies past Pluto, revealing its heart-shaped plain.', w: 'ev:newhorizons' }],
  '07-15': [{ y: 1965, t: 'Mariner 4 sends back the first close-up photographs of Mars.', w: 'ev:mariner4' }],
  '07-16': [{ y: 1969, t: 'Apollo 11 launches from Kennedy Space Center.', w: 'ev:apollo11' }],
  '07-17': [{ y: 1894, t: 'Georges Lemaître is born in Belgium; the priest-physicist who proposed the expanding universe.', w: 'ev:lemaitre' },
             { y: 1975, t: 'Apollo and Soyuz dock in orbit — Cold War rivals shaking hands in space.', w: 'ev:astp' }],
  '07-18': [{ y: 1921, t: 'John Glenn, first American to orbit Earth, is born.', w: 'ev:glenn' }],
  '07-20': [{ y: 1969, t: 'Apollo 11 lands on the Moon; Armstrong and Aldrin walk its surface.', w: 'ev:apollo11' },
             { y: 1976, t: 'Viking 1 makes the first successful landing on Mars.', w: 'ev:viking1' }],
  '07-23': [{ y: 1995, t: 'Comet Hale–Bopp is discovered; it would dazzle the sky for 18 months.', w: 'ev:halebopp' }],
  '08-06': [{ y: 2012, t: 'NASA’s Curiosity rover lands in Gale Crater on Mars.', w: 'ev:curiosity' },
             { y: 2014, t: 'ESA’s Rosetta arrives at comet 67P after a ten-year chase.', w: 'ev:rosetta' }],
  '08-12': [{ y: 1877, t: 'Asaph Hall discovers Mars’ moon Deimos; Phobos follows six days later.', w: 'ev:deimos' }],
  '08-23': [{ y: 2023, t: 'India’s Chandrayaan-3 lands near the lunar south pole, a first for any nation.', w: 'ev:chandrayaan3' }],
  '08-25': [{ y: 1989, t: 'Voyager 2 flies past Neptune — humanity’s first and only close visit.', w: 'ev:voyager2' },
             { y: 2012, t: 'Voyager 1 becomes the first spacecraft to enter interstellar space.', w: 'ev:voyager1' }],
  '09-05': [{ y: 1977, t: 'Voyager 1 launches, carrying the Golden Record.', w: 'ev:goldenrecord' }],
  '09-10': [{ y: 2008, t: 'The Large Hadron Collider circulates its first beam beneath the Swiss–French border.', w: 'ev:lhc' }],
  '09-12': [{ y: 1959, t: 'Luna 2 launches; two days later it becomes the first craft to reach the Moon’s surface.', w: 'ev:luna2' }],
  '09-21': [{ y: 2003, t: 'Galileo is deliberately crashed into Jupiter, ending a 14-year mission.', w: 'ev:galileoprobe' }],
  '09-23': [{ y: 1846, t: 'Neptune is found within a degree of where Le Verrier’s maths said it would be.', w: 'ev:neptune' }],
  '09-24': [{ y: 2014, t: 'India’s Mangalyaan reaches Mars orbit on its first attempt, for under $75 million.', w: 'ev:mangalyaan' }],
  '09-28': [{ y: 1928, t: 'Alexander Fleming notices mould killing bacteria on a forgotten dish — penicillin.', w: 'ev:fleming' }],
  '10-04': [{ y: 1957, t: 'The Soviet Union launches Sputnik 1; the Space Age begins with a beep.', w: 'ev:sputnik1' }],
  '10-06': [{ y: 1995, t: 'Michel Mayor and Didier Queloz announce 51 Pegasi b, the first exoplanet at a Sun-like star.', w: 'ev:pegasi' }],
  '10-07': [{ y: 1959, t: 'Luna 3 sends back the first photographs of the Moon’s far side.', w: 'ev:luna3' }],
  '10-15': [{ y: 1997, t: 'Cassini launches on its journey to Saturn.', w: 'ev:cassini' },
             { y: 2003, t: 'Yang Liwei orbits Earth aboard Shenzhou 5 — China’s first human spaceflight.', w: 'ev:shenzhou5' }],
  '10-19': [{ y: 1910, t: 'Subrahmanyan Chandrasekhar is born in Lahore; he found the mass limit that makes black holes.', w: 'ev:chandrasekhar' }],
  '11-02': [{ y: 2000, t: 'The first crew moves into the ISS; humans have lived off Earth ever since.', w: 'ev:iss' }],
  '11-03': [{ y: 1957, t: 'Laika launches aboard Sputnik 2, the first living creature to orbit Earth.', w: 'ev:laika' }],
  '11-07': [{ y: 1867, t: 'Marie Skłodowska-Curie is born in Warsaw; still the only person to win Nobels in two sciences.', w: 'ev:curie_pl' }],
  '11-08': [{ y: 1656, t: 'Edmond Halley is born; he predicted a comet’s return and it kept the appointment.', w: 'ev:halley' },
             { y: 1895, t: 'Wilhelm Röntgen discovers X-rays and photographs his wife’s hand.', w: 'ev:rontgen' }],
  '11-09': [{ y: 1934, t: 'Carl Sagan is born.', w: 'ev:sagan' }],
  '11-12': [{ y: 2014, t: 'ESA’s Philae makes the first-ever soft landing on a comet.', w: 'ev:philae' }],
  '11-20': [{ y: 1998, t: 'Zarya, the first module of the International Space Station, launches from Kazakhstan.', w: 'ev:iss_full' }],
  '11-26': [{ y: 2011, t: 'The Curiosity rover launches toward Mars.', w: 'ev:curiosity' }],
  '12-06': [{ y: 2020, t: 'Japan’s Hayabusa2 drops a capsule of asteroid Ryugu into the Australian outback.', w: 'ev:hayabusa2' }],
  '12-10': [{ y: 1903, t: 'Marie Curie shares the Nobel Prize in Physics — the first awarded to a woman.', w: 'ev:curie' }],
  '12-14': [{ y: 1972, t: 'Apollo 17’s crew leave the Moon — the last humans to walk there, so far.', w: 'ev:apollo17' }],
  '12-15': [{ y: 1970, t: 'Venera 7 transmits from the surface of Venus, the first data from another planet.', w: 'ev:venera7' }],
  '12-17': [{ y: 1903, t: 'The Wright brothers fly for 12 seconds at Kitty Hawk.', w: 'ev:wright' }],
  '12-21': [{ y: 1968, t: 'Apollo 8 launches, carrying the first humans to orbit the Moon.', w: 'ev:apollo8' }],
  '12-22': [{ y: 1887, t: 'Srinivasa Ramanujan is born in Erode, India — self-taught, and still ahead of us.', w: 'ev:ramanujan' }],
  '12-24': [{ y: 1979, t: 'Europe’s first Ariane rocket lifts off from French Guiana.', w: 'ev:ariane1' }],
  '12-25': [{ y: 1642, t: 'Isaac Newton is born (Old Style calendar).', w: 'ev:newton' },
             { y: 2021, t: 'The James Webb Space Telescope launches from French Guiana.', w: 'ev:jwst' }],
  '12-27': [{ y: 1571, t: 'Johannes Kepler is born; he replaced circles with ellipses.', w: 'ev:kepler' },
             { y: 1831, t: 'Darwin sets sail on HMS Beagle.', w: 'ev:beagle' }]
};

// Return today's curated space/science events (array of {y, t}), or [] if none.
function _onThisDay(date) {
  var mm = ('0' + (date.getMonth() + 1)).slice(-2);
  var dd = ('0' + date.getDate()).slice(-2);
  return _ON_THIS_DAY[mm + '-' + dd] || [];
}

// Which principal phase (if any) falls on a given calendar day, or null.
// Marking only the four turning points keeps the month readable: a glyph on
// every day is visual noise, since consecutive days differ by only ~12°.
var _PRINCIPAL_PHASES = [
  { p: 0,    name: 'New Moon' },
  { p: 0.25, name: 'First Quarter' },
  { p: 0.5,  name: 'Full Moon' },
  { p: 0.75, name: 'Last Quarter' }
];

// The principal phase that falls on calendar day cellJDN as it is lived in
// zone tz: local midnight to local midnight. Noon-to-noon UTC put a Tokyo full
// moon at 02:00 on the day before (tests/test_almanac_phase_marks.cjs).
function _principalPhaseOnDay(cellJDN, tz) {
  var utcMidnight = (cellJDN - 2440588) * 86400000;
  var localMidnight = function(ms) {
    var off;
    try { off = _tzUtcOffsetMin(tz || 'UTC', new Date(ms)); } catch (e) { off = 0; }
    return ms - off * 60000;
  };
  var p0 = _moonPhase(new Date(localMidnight(utcMidnight))).phase; // day start
  var p1 = _moonPhase(new Date(localMidnight(utcMidnight + 86400000))).phase; // day end
  for (var i = 0; i < _PRINCIPAL_PHASES.length; i++) {
    var tg = _PRINCIPAL_PHASES[i].p;
    // The cycle wraps 1 -> 0, so a new moon shows up as p0 > p1.
    var hit = (p0 <= p1) ? (p0 <= tg && tg < p1) : (tg >= p0 || tg < p1);
    if (hit) return _PRINCIPAL_PHASES[i];
  }
  return null;
}

// The moment the header describes. null = live "now"; set by picking a day on
// the calendar. It's a full instant (not just a date) so a time-of-day picker
// can drive the same path later.
var _almFocus = null;
// The focus instant the hero moon last rendered at, so a jump can sweep from
// it. Seeded to "now" when the almanac first renders.
var _almPrevFocusTime = null;
function _almFocusInstant() { return _almFocus || new Date(); }
function _almIsToday(d) {
  var n = new Date();
  return d.getFullYear() === n.getFullYear() && d.getMonth() === n.getMonth() && d.getDate() === n.getDate();
}

// Date, time and timezone strings for the hero header at a given instant,
// plus the resolved location/zone the moon and sun cards reuse. One source of
// truth so the full header render and the lightweight scrub updater
// (_almScrubClock) read time identically.
//
// The header clock reads the chosen place's local time, with a hint naming it
// ("3:09 PM · GMT+5:30 · Mumbai"), and the device's own time when no place is
// chosen or the place keeps the device's zone. The hint is the guard against
// a place resolving to a wrong zone going unnoticed: it says which place's
// clock this is. The rest of the instrument (the time machine's readout, the
// calendar grid, the destination chooser) still reads the focus instant in
// device-local fields, so within a zone-offset of midnight the header's day
// can differ from the grid's; the header's hint is what explains it.
// Date options with the era added for a year before 1: Intl leaves the era
// out unless asked, so -270000 read "January 1, 270001", the far future.
// Asked only then, so an ordinary date does not gain an "AD".
function _almEraOpts(d, opts) {
  if (!(d && d.getFullYear && d.getFullYear() <= 0)) return opts;
  return Object.assign({}, opts, { era: 'short' });
}

function _almClockParts(focus) {
  var loc = _getLocation();
  var locTz = null;
  try { locTz = _almDisplayTz(loc); } catch (e) {}
  var live = _almIsToday(focus);
  var deviceTz = _almDeviceTz();
  // A chosen place whose zone is not the device's: its time, and its name.
  var placeTz = loc.stored && locTz && locTz !== deviceTz ? locTz : null;
  var displayTz = placeTz || deviceTz || locTz;
  var lang = (typeof _currentLang !== 'undefined') ? _currentLang : 'en';
  // Cached formatters (_tzFmt), not toLocale*String: this runs on every travel
  // frame, and each toLocale* call builds a fresh Intl.DateTimeFormat.
  return {
    loc: loc, locTz: locTz, lang: lang, live: live, tzId: displayTz,
    date: _tzFmt(displayTz, _almEraOpts(focus, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })).format(focus),
    time: _tzFmt(displayTz, { hour: 'numeric', minute: '2-digit' }).format(focus),
    tz: _formatTimezone(lang, displayTz, focus),
    place: placeTz ? (loc.name || '').split(',')[0].trim() : ''
  };
}

// Header, hero moon and the eight pills for a given instant. Re-rendered in
// place when a calendar day is picked, so there's one set of numbers on the
// page rather than a duplicate panel lower down.
function _almHeadHtml(focus) {
  var m = _moonPhase(focus);
  var dist = _moonDistance(focus);
  var age = (m.phase * 29.53).toFixed(1);

  var cp = _almClockParts(focus);
  var loc = cp.loc, locTz = cp.locTz, lang = cp.lang;

  var html = '';
  // Hero moon — the Moon as the observer sees it (_heroMoonView).
  html += '<div class="almanac-hero">';
  html += _renderAlmanacMoon(m, _heroMoonView(focus, loc));
  // The name sits in its own span inside the deep-link wrapper so travel can
  // rewrite the text without tearing out the encyclopedia link around it.
  html += '<div class="almanac-moon-name">' + _lterm('lunar_phase', '<span id="alm-hc-phase">' + _localMoonName(m.name) + '</span>') + '</div>';
  html += _heroMoonOrientNote(loc);
  html += '</div>';

  var _nfm = _nextFullMoon(focus);

  html += '<div class="alm-cards">';
  html += _almHeadCard(t('alm_illuminated'), _moonLitPct(m.illumination), 'alm-hc-illum', { cardId: 'alm-hc-illum-card' });
  html += _almHeadCard(t('alm_next_full'), _almNextFullHtml(_nfm, lang, focus), 'alm-hc-nextfull',
    { cardId: 'alm-hc-nextfull-card', hidden: !_nfm, valClass: _nfm && _nfm.isSuper ? 'alm-card-super' : '' });
  // The sky's Moon card and its three Sun cards (almanac-skyfacts.js) live in this same grid, ordered among these by almanac.css.
  html += '<div id="almanac-sky-facts" class="alm-sky-facts">' + (typeof _skyFactsPrimeHtml === 'function' ? _skyFactsPrimeHtml(focus, loc, m) : '') + '</div>';
  html += '</div>';
  return html;
}

// Value markup for the next-full-moon card, shared by the full render and the
// throttled travel refresh so the two can never disagree on format. The year
// shows only when the full moon falls outside the focused year: a bare "Aug 27"
// is unambiguous beside a header reading 2026 and meaningless beside one
// reading 2183, and the card is a quarter of the grid wide.
function _almNextFullHtml(nfm, lang, focus) {
  if (!nfm) return '';
  var opts = { month: 'short', day: 'numeric' };
  if (nfm.date.getFullYear() !== focus.getFullYear()) opts.year = 'numeric';
  return nfm.date.toLocaleDateString(lang, opts);
}

// Render one panel resiliently. Travel now reaches arbitrary epochs, where a
// given panel's math can go non-finite or throw (a lunisolar conversion, the
// sun-map terminator, a meteor table). Catch it, drop a quiet "beyond range"
// note into that panel's container, and let the rest — crucially the sky,
// orrery and deep-time — carry on. One panel must never abort the repaint.
function _almBeyondHtml(tag) {
  tag = tag || 'div';
  return '<' + tag + ' class="alm-beyond">' + _tLookup('alm_tm_beyond_range', "Beyond this calendar's range") + '</' + tag + '>';
}
function _almSafePanel(fn, containerId) {
  try { fn(); }
  catch (e) {
    if (window.console && console.warn) console.warn('almanac: panel skipped at this epoch —', e && e.message);
    if (containerId) {
      var el = document.getElementById(containerId);
      if (el) el.innerHTML = _almBeyondHtml();
    }
  }
}

// Repaint every panel that describes a moment, in place, for the focused
// instant, the world clock with them. The orrery follows the focus too:
// its local speed/date controls only own the clock while the almanac is at
// now — _orrerySyncToFocus below settles that precedence.
function _almRepaintFocus() {
  var focus = _almFocusInstant();
  var loc = _getLocation();
  // Every settle path lands here, so this is where live travel ends: drop the
  // scrub overlay before the header is rebuilt, leaving _almHeroMoonSweep free
  // to open a fresh one for the arrival sweep.
  _heroMoonTravelEnd();
  var m;
  try { m = _moonPhase(focus); } catch (e) { m = null; }
  var head = document.getElementById('almanac-head'), body = document.getElementById('alm-head-body');
  if (head && body) {
    // Sweep the hero moon from the previous focus to this one (real phases +
    // continuous rotation) after the header rebuilds to the destination.
    var fromTime = (_almPrevFocusTime != null) ? _almPrevFocusTime : focus.getTime();
    _almSafePanel(function () { body.innerHTML = _almHeadHtml(focus); }, 'alm-head-body');
    // The rebuilt grid holds an empty slot for the sky's cards: fill it now, not on the sky's next tick.
    if (typeof _skyState !== 'undefined' && _skyState && _skyState.eph && typeof _skyFacts === 'function') _skyFacts(_skyState);
    if (!_almReduceMotion()) _almHeroMoonSweep(head, fromTime, focus.getTime(), loc);
  }
  _almPrevFocusTime = focus.getTime();
  _almSafePanel(function () { _renderSunMap(focus); }, 'almanac-sunmap');
  // _renderSunMap re-seeds the world-clock grid off the date it's handed; the clocks read the focused instant too.
  _initTzClock(focus);
  _almSafePanel(function () { _renderOnThisDay(focus); }, 'almanac-onthisday');
  _almSafePanel(function () { _renderTonightSky(focus); }, 'almanac-tonight');
  _almSafePanel(function () { _renderStarChart(focus); }, null);
  _almSafePanel(function () { _renderAnalemma(focus); }, null);
  _almSafePanel(function () { _renderAstroPanel(focus); }, 'almanac-astro');
  _almSafePanel(function () { _renderMeteorShowers(focus, m); }, 'almanac-meteors');
  _almSafePanel(function () { _renderCelestialEvents(focus); }, 'almanac-events');
  _almSafePanel(function () { _renderDeepTime(focus); }, 'almanac-deeptime');
  // Orrery: one exact frame + control state for the settled focus (or the
  // handover back to its local clock when the focus returns to now).
  _almSafePanel(function () { if (typeof _orrerySyncToFocus === 'function') _orrerySyncToFocus(); }, null);
  // Re-seeding the sky scene cancels the previous RAF, so loops don't stack.
  // animateMoon=true: this repaint always follows a focus-time change (scrub
  // settle, wheel/key step, "Go", Back to Now) -- let the moon glide onward
  // from wherever it currently is rather than snapping to the settled value.
  _almSafePanel(function () { _initSkyScene(focus, loc.lat, loc.lon, !_almReduceMotion()); }, null);
  if (typeof _aeFollowClock === 'function') _aeFollowClock();
  if (typeof _atRepaint === 'function') _almSafePanel(_atRepaint, 'almanac-place');
  // Every settle path lands here: the clock's words and slider show the moment, and the loop runs on (or stops) with it.
  _almClockPaint(focus);
  _almClockSync();
}

function _momExit() { if (typeof _momReset === 'function') _momReset(true); }   // the pill is only there once the file is
function _almBackToToday() {
  if (typeof _momReset === 'function') _momReset(false);   // back to now is back to the person's own place too
  // Real time at now: the loop stops, the pins go, and every panel lands on the present. Reachable mid-run.
  _almRunToStop();
  _almClockHaltRaf();
  _almTravelUnfreeze();
  _almRate = 1;
  _almFocus = null;
  _almClockOpen = false;
  _almClockNote('');
  _almSelectedJDN = _almTodayJDN;
  // Snap the browsed month back to the present too — otherwise the grid is
  // left stranded on whatever month you'd wandered to while the rest of the
  // panel returns to now.
  var cal = _jdnToCalendar(_almSystem, _almTodayJDN);
  _almYear = cal.year;
  _almMonth = cal.month;
  _drawAlmanacGrid();
  _almRepaintFocus();
}

// == The one clock ===========================================================
// One moment and one rate. The page (the header, the Moon, the sky, every panel), the orrery and the 3D view all read
// _almFocus (null is now) and _almRate, and one control sets them: the date, whose parts are typed where they stand, and
// the speed slider under it. The same component stands in the header, pinned to the top once the page scrolls (in one
// strip with the section bar) and at the foot of the 3D view. Nothing else owns a clock.
//
// The slider's middle is real time and carries the play/pause button; left of it time runs backwards (a minute, an hour,
// a day, a year a second), right of it forwards. The stops are detents on one continuous scale (ALM_RATE_STOPS), and the
// fill grows from real time to the thumb. A moment other than now, or a rate other than real, is amber, and says so with
// the rate and the Now pill. The date is in the displayed place's zone (_almClockParts), its parts edited in that zone.

// Year range. The astronomy stays finite across an enormous span (Julian-day polynomials for the sky/sun/moon/
// deep-time, integer-JDN calendar conversions), so travel is clamped only where JS Date itself fails: getTime()
// saturates near +-8.64e15 ms (~+-273,785 yr). We stay well inside.
var _ALM_YEAR_MIN = -270000;
var _ALM_YEAR_MAX = 270000;
var _SCRUB_LIVE_EPS = 60000;           // within 1 min of now at real time -> snap back to live

// The slider's stops, in simulated seconds per second: a year, a day, an hour and a minute a second backwards, real
// time, then the same four forwards. The year is the Julian year, as the Constants list it.
var ALM_RATE_UNITS = ['year', 'day', 'hour', 'minute'];            // Intl unit names, largest first
var ALM_RATE_SECS = [31557600, 86400, 3600, 60];
var ALM_RATE_STOPS = ALM_RATE_SECS.map(function (s) { return -s; }).concat([1], ALM_RATE_SECS.slice().reverse());
var ALM_RATE_REAL = 4;                 // the real-time stop's index: the slider's middle
var ALM_RATE_SNAP = 0.2;               // a drag within this of a stop lands on it
var ALM_RATE_REAL_SNAP_PX = 20;        // real time's detent is a fingertip wide, either side, whatever the slider's width
var ALM_RATE_REAL_SNAP_MAX = 0.45;     // ...but never past halfway to the next stop
var ALM_RATE_STEP = 0.01;              // the slider's resolution, in stops
var ALM_RATE_REAL_EPS = 0.1;           // a rate this close to 1 is real time
var ALM_RATE_FAST = 120;               // from here the page is pinned and repainted by tiers; slower, a tick a quarter second keeps up
var ALM_CLOCK_SLOW_MS = 250;
var ALM_CLOCK_MAX_DT = 50;             // longest real gap one fast frame advances by (a switched tab must not leap)
var ALM_CLOCK_SLOW_MAX_DT = 1000;
var ALM_CLOCK_NOTE_MS = 5000;          // how long a line like "that time does not exist" stays
var ALM_CLOCK_TAP_SMALL = 0.05;          // how much a part's width counts against it when two are equally near the finger
var ALM_CLOCK_FLIP_MS = 900;          // AM/PM: the twelve hours run through, forward or back, in this long
var ALM_SPD_FADE_MS = 180;            // the slider's ease in and out
var ALM_SPD_LINGER_MS = 4000;         // the slider stays this long after the clock is back at now, at 1x, then rests
var ALM_CLOCK_TAP_SLOP = 16;           // px: how far from a date part a tap still means it (the nearest part wins; 16 each side makes even a 13px part a 44px target)
var ALM_CLOCK_MONTH_LEN = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];

var _almRate = 1;                      // simulated seconds per real second; 1 is real time, 0 paused, negative backwards
var _almPausedRate = 1;                // what the play button resumes
// The 3D view's vehicles and the one time bar. A vehicle never has a speed in it: the bar is the date, the time and the slider, in
// every mode. While a hand steers, a vehicle may cap how far the slider's ends reach (_almStripCap: the ends are dimmed, not
// removed), and a mission may put its own clock in the date's place (_almStripLead). _almStripRate reads the one rate.
var _almStripCapRate = 0, _almStripLeadText = '', _almStripLeadSub = '';
function _almStripCap(cap) { cap = cap > 0 ? cap : 0; if (cap === _almStripCapRate) return; _almStripCapRate = cap; _almClockPaint(); }
// a mission's T+ in place of the date, and `sub` (the real instant it stands for, in UTC) in place of the time
function _almStripLead(text, sub) { text = text || ''; sub = text ? sub || '' : ''; if (text === _almStripLeadText && sub === _almStripLeadSub) return; _almStripLeadText = text; _almStripLeadSub = sub; _almClockPaint(); }
function _almStripRate() { return _almRate; }
function _almStripClamp(r) { return _almStripCapRate && Math.abs(r) > _almStripCapRate ? (r < 0 ? -_almStripCapRate : _almStripCapRate) : r; }
var _almClockRAF = 0, _almClockLast = 0, _almClockRunning = false, _almClockHeld = false, _almClockStale = false;

function _almReduceMotion() {
  try { return window.matchMedia('(prefers-reduced-motion: reduce)').matches; }
  catch (e) { return false; }
}
// Motion nobody asked for (the sky's breeze, planes and meteors, the orrery spinning as scenery) waits for a tap where
// motion is reduced, on a machine capability.js calls low, and once that motion's own paints proved slow (ZimiCap.still): a still picture costs a slow machine nothing while it is
// looked at. Motion the person starts (a flight, a time-travel sweep) is reduced motion's call alone.
function _almStill() {
  return _almReduceMotion() || (typeof ZimiCap !== 'undefined' && ZimiCap.still());
}

// Build an instant from explicit parts. setFullYear (not the Date constructor) so years 0-99 and negative (BCE) years
// land on the real proleptic-Gregorian year instead of folding into 1900-1999.
function _almMakeInstant(y, mo, d, h, mi) {
  var dt = new Date(0);
  dt.setFullYear(y, mo - 1, d);
  dt.setHours(h, mi, 0, 0);
  return dt;
}

// Keep an instant inside the range where JS Date is valid; never return NaN.
function _almClampInstant(dt) {
  if (isNaN(dt.getTime())) return new Date();
  var y = dt.getFullYear();
  if (y < _ALM_YEAR_MIN) return _almMakeInstant(_ALM_YEAR_MIN, 1, 1, 0, 0);
  if (y > _ALM_YEAR_MAX) return _almMakeInstant(_ALM_YEAR_MAX, 12, 31, 23, 59);
  return dt;
}

// -- The scale ---------------------------------------------------------------
// Position (0 .. stops-1, fractional) <-> rate. Between two stops of one sign the scale is logarithmic (a year a second
// is not twice a day a second); across real time it is linear, so the thumb passes through the slow rates there.
function _almRateAt(pos) {
  var S = ALM_RATE_STOPS, f = Math.max(0, Math.min(S.length - 1, pos)), i = Math.min(S.length - 2, Math.floor(f)), u = f - i, a = S[i], b = S[i + 1];
  if (u === 0) return a;   // a stop is exactly its rate
  if (a * b > 0) return (a < 0 ? -1 : 1) * Math.exp(Math.log(Math.abs(a)) * (1 - u) + Math.log(Math.abs(b)) * u);
  return a + (b - a) * u;
}
function _almPosOfRate(r) {
  var S = ALM_RATE_STOPS, last = S.length - 1;
  if (r === 0) return ALM_RATE_REAL;   // paused sits on the button
  if (r <= S[0]) return 0;
  if (r >= S[last]) return last;
  var i = 0;
  while (r > S[i + 1]) i++;
  var a = S[i], b = S[i + 1];
  return i + (a * b > 0 ? Math.log(Math.abs(r / a)) / Math.log(Math.abs(b / a)) : (r - a) / (b - a));
}
function _almRateIsReal(r) { return Math.abs(r - 1) < ALM_RATE_REAL_EPS; }

// The language's own shortest word for a unit ('y', 'd', 'h', 'm', 's' in English): Intl has them, so no string of
// ours is translated.
var _almRateUnitCache = {};
function _almRateUnit(unit) {
  var lang = (typeof _currentLang !== 'undefined') ? _currentLang : 'en', key = lang + '|' + unit;
  if (!(key in _almRateUnitCache)) {
    var w = '';
    try {
      new Intl.NumberFormat(lang, { style: 'unit', unit: unit, unitDisplay: 'narrow' }).formatToParts(1).forEach(function (p) { if (p.type === 'unit') w = p.value; });
    } catch (e) {}
    _almRateUnitCache[key] = w || unit.charAt(0);
  }
  return _almRateUnitCache[key];
}
// "1.1 h/s", "-1 d/s", "0.5x": the readout, shown only away from real time.
function _almRateText(r) {
  var a = Math.abs(r), neg = r < 0 ? '−' : '', i = 0;
  while (i < ALM_RATE_SECS.length && a < ALM_RATE_SECS[i] * 0.95) i++;
  var nf = _almNumFmt1();
  if (i === ALM_RATE_SECS.length) return neg + nf.format(a) + '×';
  var v = a / ALM_RATE_SECS[i];
  v = v >= 10 ? Math.round(v) : Math.round(v * 10) / 10;
  return neg + nf.format(v) + ' ' + _almRateUnit(ALM_RATE_UNITS[i]) + '/' + _almRateUnit('second');
}
var _almNumFmt1Cache = null, _almNumFmt1Lang = null;
function _almNumFmt1() {
  var lang = (typeof _currentLang !== 'undefined') ? _currentLang : undefined;
  if (!_almNumFmt1Cache || _almNumFmt1Lang !== lang) {
    _almNumFmt1Lang = lang;
    try { _almNumFmt1Cache = new Intl.NumberFormat(lang, { maximumFractionDigits: 1, useGrouping: false }); }
    catch (e) { _almNumFmt1Cache = { format: String }; }
  }
  return _almNumFmt1Cache;
}

// -- Wall-clock time in a zone ------------------------------------------------
// The editor reads and writes in the zone the header shows (the chosen place's), not the browser's: picking Tokyo while
// sitting in California must not show one clock and edit another. Years are astronomical (1 BC is 0), as Date's are.
var _ALM_TZ_PARTS_OPTS = { era: 'short', year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric', second: 'numeric', hourCycle: 'h23' };
function _almTzParts(dt, tz) {
  var p = { y: 0, mo: 1, d: 1, h: 0, mi: 0, s: 0 }, bc = false;
  _tzFmt(tz, _ALM_TZ_PARTS_OPTS, 'en-US').formatToParts(dt).forEach(function (x) {
    if (x.type === 'year') p.y = +x.value;
    else if (x.type === 'month') p.mo = +x.value;
    else if (x.type === 'day') p.d = +x.value;
    else if (x.type === 'hour') p.h = (+x.value) % 24;
    else if (x.type === 'minute') p.mi = +x.value;
    else if (x.type === 'second') p.s = +x.value;
    else if (x.type === 'era') bc = /^B/i.test(x.value);
  });
  if (bc) p.y = 1 - p.y;
  return p;
}
// Milliseconds since the epoch of a wall time read as UTC (setUTCFullYear: years 0-99 must stay themselves).
function _almWallMs(y, mo, d, h, mi, s) {
  var dt = new Date(0);
  dt.setUTCFullYear(y, mo - 1, d);
  dt.setUTCHours(h, mi, s || 0, 0);
  return dt.getTime();
}
function _almTzOffsetMs(ms, tz) {
  var p = _almTzParts(new Date(ms), tz);
  return _almWallMs(p.y, p.mo, p.d, p.h, p.mi, p.s) - Math.floor(ms / 1000) * 1000;
}
// The instant whose wall clock in `tz` reads y/mo/d h:mi. A time the clocks skipped (the spring-forward hour) does not
// exist: it lands as the same reading an hour on (2:30 becomes 3:30) and says so (snapped). A time that happens
// twice (the fall-back hour) is its first.
function _almInstantFromTz(y, mo, d, h, mi, tz) {
  var wall = _almWallMs(y, mo, d, h, mi, 0);
  var reads = function (ms) { var p = _almTzParts(new Date(ms), tz); return p.y === y && p.mo === mo && p.d === d && p.h === h && p.mi === mi; };
  var off = _almTzOffsetMs(wall, tz), a = wall - off;
  if (reads(a)) return { date: new Date(a), snapped: false };
  var b = wall - _almTzOffsetMs(a, tz);
  if (reads(b)) return { date: new Date(b), snapped: false };
  return { date: new Date(Math.max(a, b)), snapped: true };
}
function _almDaysInMonth(y, mo) {
  var leap = y % 4 === 0 && (y % 100 !== 0 || y % 400 === 0);
  return mo === 2 && leap ? 29 : ALM_CLOCK_MONTH_LEN[mo - 1];
}

// -- Month names (the popover) and the era's words, from Intl ---------------------
var _almMonNames = null, _almEraNames = null;
function _almMonthNames() {
  var lang = (typeof _currentLang !== 'undefined') ? _currentLang : 'en';
  if (!_almMonNames || _almMonNames.lang !== lang) {
    var list = [];
    for (var m = 1; m <= 12; m++) list.push(_tzFmt('UTC', { month: 'short' }).format(new Date(Date.UTC(2000, m - 1, 15))));
    _almMonNames = { lang: lang, list: list };
  }
  return _almMonNames.list;
}
function _almEraWords() {
  var lang = (typeof _currentLang !== 'undefined') ? _currentLang : 'en';
  if (!_almEraNames || _almEraNames.lang !== lang) {
    var word = function (y) {
      var dt = new Date(0), w = '';
      dt.setUTCFullYear(y, 5, 15);
      _tzFmt('UTC', { era: 'short', year: 'numeric' }).formatToParts(dt).forEach(function (p) { if (p.type === 'era') w = p.value; });
      return w;
    };
    _almEraNames = { lang: lang, ad: word(2000) || 'AD', bc: word(-100) || 'BC' };
  }
  return _almEraNames;
}

// The month's abbreviations as the tables' date fields type them (almanac-tables.js), in capitals.
var _almTmMonCache = null;
function _almTmMonAbbrs() {
  var lang = (typeof _currentLang !== 'undefined') ? _currentLang : 'en';
  if (_almTmMonCache && _almTmMonCache.lang === lang) return _almTmMonCache.list;
  var out = _almMonthNames().map(function (n) { return n.toUpperCase().replace(/\./g, ''); });
  _almTmMonCache = { lang: lang, list: out };
  return out;
}
// A month typed as the localized abbreviation (as shown), a prefix of one, or a plain 1-12.
function _almTmMonParse(v, dflt) {
  v = (v == null ? '' : String(v)).trim();
  if (!v) return dflt;
  var n = parseInt(v, 10);
  if (!isNaN(n)) return Math.min(12, Math.max(1, n));
  var abbrs = _almTmMonAbbrs();
  var up = v.toUpperCase();
  for (var i = 0; i < 12; i++) {
    if (abbrs[i].indexOf(up) === 0 || up.indexOf(abbrs[i]) === 0) return i + 1;
  }
  return dflt;
}

// -- The slider and the clock's markup -------------------------------------------
var ALM_CK_PLAY = '<svg viewBox="0 0 10 10" aria-hidden="true"><path d="M2.5 1.2l6.3 3.8-6.3 3.8z" fill="currentColor"/></svg>';
var ALM_CK_PAUSE = '<svg viewBox="0 0 10 10" aria-hidden="true"><path d="M2.4 1.4h2v7.2h-2zM5.6 1.4h2v7.2h-2z" fill="currentColor"/></svg>';

// The slider: the range, the unit marks under it (or, tight, ticks on it) and the play/pause button on its middle stop.
// The button is the thumb's own face while the thumb is there (a tap on it pauses), and the stop's marker when it is not.
function _almSpdHtml(ticks) {
  var S = ALM_RATE_STOPS, marks = '', tk = '';
  for (var i = 0; i < S.length; i++) {
    if (i === ALM_RATE_REAL) continue;
    var at = ' style="--at:' + (i / (S.length - 1)).toFixed(4) + '"';
    if (ticks) tk += '<i' + at + '></i>';
    else marks += '<button type="button" class="alm-spd-mark" data-stop="' + i + '"' + at + ' tabindex="-1">' + _almEsc(_almRateUnit(ALM_RATE_UNITS[i < ALM_RATE_REAL ? i : S.length - 1 - i])) + '</button>';
  }
  return '<div class="alm-spd' + (ticks ? ' alm-spd-tight' : '') + '">' +
    '<input type="range" class="alm-spd-range" min="0" max="' + (S.length - 1) + '" step="' + ALM_RATE_STEP + '" value="' + ALM_RATE_REAL + '" aria-label="' + _almEsc(t('alm_speed')) + '">' +
    '<button type="button" class="alm-spd-play"></button>' +
    (ticks ? '<div class="alm-spd-ticks" aria-hidden="true">' + tk + '</div>' : '<div class="alm-spd-marks">' + marks + '</div>') + '</div>';
}

// One clock. `v` is where it stands: 'head' (the page's header, two lines), 'pin' (the strip pinned to the top) or 'foot'
// (the 3D view's, its time in a pill beside the date), the last two on one line. Slots only: _almClockPaint writes them,
// and again at every tick.
function _almClockHtml(v, labels) {
  var head = v === 'head';
  var now = '<button type="button" class="alm-ck-now" hidden title="' + _almEsc(t('alm_back_to_now')) + '" aria-label="' + _almEsc(t('alm_back_to_now')) + '">' + _almEsc(t('alm_now')) + '</button>';
  var time = '<span class="alm-ck-t"' + (head ? ' id="almanac-head-time"' : '') + '></span><span class="alm-ck-z"></span>';
  // A Moment (almanac-moments.js) puts its pill in the slot above the clock. Moments are chosen in the 3D view's Go to sheet.
  return '<div class="alm-clock" data-v="' + v + '"><div class="alm-ck-moment" hidden></div>' +
    (head ? '<div class="alm-ck-d" id="almanac-head-date"></div>' : '') +
    '<div class="alm-ck-l">' + (head ? '' : '<span class="alm-ck-d"></span>') + (v === 'foot' ? '<span class="alm-ck-pill">' + time + '</span>' : time) +
    '<span class="alm-ck-r" dir="ltr"></span>' + now + '</div>' +
    '<div class="alm-ck-note" role="status"></div>' + _almSpdHtml(v === 'pin' && !labels) + '</div>';
}

// Each field Intl names is a part the person can tap; the words and punctuation between stay as the language writes them.
// The weekday is a part too: a tap on it opens the day (Eric 2026-11-08: "tapping the day name doesn't seem to take you in").
var ALM_CK_PART = { weekday: 'wd', month: 'month', day: 'day', year: 'year', hour: 'hour', minute: 'min', dayPeriod: 'ap', era: 'era' };
var ALM_CK_PART_LBL = { month: 'alm_tm_month', day: 'alm_tm_day', year: 'alm_tm_year', hour: 'alm_tm_hour', min: 'alm_tm_min' };
function _almClockSegs(tz, focus, opts) {
  var html = '';
  _tzFmt(tz, opts).formatToParts(focus).forEach(function (p) {
    var k = ALM_CK_PART[p.type];
    if (!k) { html += _almEsc(p.value); return; }
    var lbl = ALM_CK_PART_LBL[k] ? ' aria-label="' + _almEsc(t(ALM_CK_PART_LBL[k])) + '"' : '';
    html += '<span class="ep" data-p="' + k + '" role="button" tabindex="0"' + lbl + '>' + _almEsc(p.value) + '</span>';
  });
  return html;
}
var ALM_CK_DATE_LONG = { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' };
var ALM_CK_DATE_SHORT = { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' };
var ALM_CK_DATE_RUNNING = { month: 'short', day: 'numeric', year: 'numeric' };   // ALM_CK_DATE_SHORT without the weekday, while the time runs
var ALM_CK_TIME = { hour: 'numeric', minute: '2-digit' };
// The 3D view's collapsed time chip (almanac-earth.js, .ae-pin without .ae-pin-open): the date as long as the chip has room for it, then the
// time; off now or running, the rate with its direction (a pause mark when stopped) and Now. The date steps down to fit
// (ALM_CK_CHIP_FITS, longest first: weekday, day, month and year; without the year; the day and month), the year coming back whenever it is not
// this year; live, the last step is the time alone. At a day a second or faster the clock means nothing and is dropped, so the chip stays one line.
var ALM_CK_CHIP_FITS = [{ weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' }, { weekday: 'short', month: 'short', day: 'numeric' }, { month: 'short', day: 'numeric' }, null];
var ALM_CK_FAST_RATE = 86400, ALM_CK_LINE_SLOP_PX = 4;
var ALM_CK_ARROW = '<svg class="alm-ck-ar" width="10" height="10" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true">';
function _almChipRateHtml(rate) {
  if (rate === 0) return '<svg class="alm-ck-ar" width="11" height="11" viewBox="0 0 12 12" fill="currentColor" role="img" aria-label="' + _almEsc(t('alm_chip_paused')) + '"><rect x="2" y="1.5" width="3" height="9" rx="1"/><rect x="7" y="1.5" width="3" height="9" rx="1"/></svg>';
  return ALM_CK_ARROW + (rate > 0 ? '<path d="M3 1.5v9l7-4.5z"/>' : '<path d="M9 1.5v9L2 6z"/>') + '</svg>' + _almEsc(_almRateText(Math.abs(rate)));
}
// A wide screen has the room to say it all: the chip's first step there is the whole date, and the time stays beside it at any rate.
var ALM_CK_WIDE_PX = 700, ALM_CK_WIDE_MQ = '(min-width:' + ALM_CK_WIDE_PX + 'px) and (min-height:461px)';
var ALM_CK_WIDE_FIT = { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' };
function _almChipWide() { return typeof matchMedia === 'function' && matchMedia(ALM_CK_WIDE_MQ).matches; }
function _almChipFits() { return _almChipWide() ? [ALM_CK_WIDE_FIT].concat(ALM_CK_CHIP_FITS) : ALM_CK_CHIP_FITS; }
function _almChipDateHtml(tzId, focus, step, noWeekday) {
  var o = _almChipFits()[step];
  if (!o) return '';
  o = Object.assign({}, o);
  if (noWeekday) delete o.weekday;
  if (!o.year) { var fy = _tzFmt(tzId, { year: 'numeric' }); if (fy.format(focus) !== fy.format(new Date())) o.year = 'numeric'; }
  return _almClockSegs(tzId, focus, _almEraOpts(focus, o));
}
// Whether the chip's line is one line: every part shown has the same middle (the line wraps when the chip runs out of room).
function _almChipOneLine(root) {
  var kids = root.querySelector('.alm-ck-l').children, mid = null;
  for (var i = 0; i < kids.length; i++) {
    if (!kids[i].getClientRects().length) continue;
    var m = kids[i].offsetTop + kids[i].offsetHeight / 2;
    if (mid === null) mid = m; else if (Math.abs(m - mid) > ALM_CK_LINE_SLOP_PX) return false;
  }
  return true;
}
// The chip's date at the longest step that keeps it one line. It is measured only when something that changes its width changed (the
// window, the state, the rate, the length of the date or the time); every other tick writes the step it already has.
function _almChipFit(root, st, set, tzId, focus, hot, fast, noWd) {
  var step = st.step || 0, html = _almChipDateHtml(tzId, focus, step, noWd);
  var zone = !!(root.closest && root.closest('.ae-tz-other'));   // the 3D view names the chip's zone while standing in another (almanac-stand.js)
  var key = [window.innerWidth, hot, fast, noWd, st.r, (st.t || '').length, html.length, zone].join('|');
  if (st.fitKey === key) { set('.alm-ck-d', html, 'd'); return; }
  var last = _almChipFits().length - (hot ? 2 : 1);   // away from now the date always shows
  for (step = 0; step <= last; step++) {
    html = _almChipDateHtml(tzId, focus, step, noWd);
    set('.alm-ck-d', html, 'd');
    if (step === last || _almChipOneLine(root)) break;
  }
  st.step = step;
  st.fitKey = [window.innerWidth, hot, fast, noWd, st.r, (st.t || '').length, html.length, zone].join('|');
}

function _almIsChip(root) {
  var pin = root.closest && root.closest('.ae-pin');
  return !!pin && !pin.classList.contains('ae-pin-open');
}
function _almClockAway() { return !!_almFocus && !_almIsLiveNow(_almFocus); }

// Write the clock's slots, in every place it stands, for `focus` (default: the moment now shown). A slot is written only
// when its text changed, and not at all in the clock being typed into.
function _almClockPaint(focus) {
  var roots = document.querySelectorAll('.alm-clock');
  if (!roots.length) return;
  focus = focus || _almFocusInstant();
  var cp = _almClockParts(focus), rate = _almRate, real = _almRateIsReal(rate), away = _almClockAway(), hot = !real || away;
  var text = rate === 0 || real ? '' : _almRateText(rate), rest = _almSpdRests(hot);
  var noWd = rate !== 0 && !real;   // the weekday shows at real time (and stopped); while the time runs at any other rate it is dropped
  for (var i = 0; i < roots.length; i++) {
    var root = roots[i], head = root.getAttribute('data-v') === 'head', st = root._ck || (root._ck = {});
    var chip = _almIsChip(root);   // the 3D view's collapsed chip
    var set = function (sel, html, key) {
      var el = root.querySelector(sel);
      if (el && st[key] !== html) { el.innerHTML = html; st[key] = html; }
    };
    if (_almStripLeadText && root.getAttribute('data-v') === 'pin') {
      set('.alm-ck-d', _almEsc(_almStripLeadText), 'd');
      set('.alm-ck-t', _almEsc(_almStripLeadSub), 't');
    } else if (!(_almEd && _almEd.root === root)) {
      if (!chip) set('.alm-ck-d', _almClockSegs(cp.tzId, focus, _almEraOpts(focus, head ? ALM_CK_DATE_LONG : noWd ? ALM_CK_DATE_RUNNING : ALM_CK_DATE_SHORT)), 'd');   // (the chip's is fitted below, once the rest of it is written)
      set('.alm-ck-t', _almClockSegs(cp.tzId, focus, ALM_CK_TIME), 't');
    }
    // The zone, and for the header the place whose clock this is, with the crosshair that chooses it.
    // The zone keeps its room; the place is the part that gives way (ellipsis) in a strip too narrow for both.
    set('.alm-ck-z', _almStripLeadText && root.getAttribute('data-v') === 'pin' ? '' : (cp.tz ? '<span class="alm-ck-zn">' + (root.getAttribute('data-v') === 'foot' ? ' ' : ' &middot; ') + _almEsc(cp.tz) + '</span>' : '') +
      (cp.place ? '<span class="alm-ck-pl"> &middot; ' + (head ? '<span id="almanac-head-place">' + _almEsc(cp.place) + '</span> ' + _almHereBtnHtml('alm-here-icon') + _almMapBtnHtml(cp.loc) : _almEsc(cp.place)) + '</span>' : ''), 'z');
    var r = root.querySelector('.alm-ck-r');
    if (r) {
      var rh = chip ? (hot && !real ? _almChipRateHtml(rate) : '') : _almEsc(text);   // the rate, away from real time; paused says so in the button (play, to resume)
      if (st.r !== rh) { r.innerHTML = rh; st.r = rh; }
    }
    var nowBtn = root.querySelector('.alm-ck-now');
    if (nowBtn && nowBtn.hidden === hot) nowBtn.hidden = !hot;
    if (typeof _momPaintRoot === 'function') _momPaintRoot(root);   // the Moment pill, while one is set (almanac-moments.js)
    root.classList.toggle('alm-ck-hot', hot);
    root.classList.toggle('alm-ck-chip', chip);
    root.classList.toggle('alm-ck-live', chip && !hot);
    var fast = chip && hot && rate !== 0 && Math.abs(rate) >= ALM_CK_FAST_RATE;
    root.classList.toggle('alm-ck-fast', fast);
    root.classList.toggle('alm-ck-run', !(rate === 0 || real));   // its parts are typed only while it stands or runs at 1x
    var spd = root.querySelector('.alm-spd');
    root.classList.toggle('alm-ck-rest', rest);
    root.classList.toggle('alm-ck-open', !!_almClockOpen);
    // The slider eases in and out (opacity and transform only): at rest it is gone from the layout, so on its way out it is kept, fading, for a moment.
    var wasRest = root._restSeen;
    root._restSeen = rest;
    if (wasRest === false && rest === true && !_almReduceMotion()) {
      root.classList.add('alm-spd-fade');
      clearTimeout(root._fadeT);
      root._fadeT = setTimeout(function () { root.classList.remove('alm-spd-fade'); }, ALM_SPD_FADE_MS);
    }
    if (root.getAttribute('data-v') === 'pin' && root._rest !== rest) { root._rest = rest; if (typeof _almPinPaint === 'function') _almPinPaint(); }
    if (spd) _almSpdPaint(spd, rate, hot);
    if (chip && !(_almStripLeadText && root.getAttribute('data-v') === 'pin') && !(_almEd && _almEd.root === root)) _almChipFit(root, st, set, cp.tzId, focus, hot, fast, noWd);
  }
}
// At now and 1x the clock rests, as the plain date and time it always was: no slider, nothing underlined. A tap on the
// date or the time opens it (and a tap elsewhere shuts it again); it is open while the clock is away from now and a
// little after it returns.
var _almSpdHotAt = 0, _almSpdWasHot = false, _almSpdRestTimer = 0, _almClockOpen = false;
function _almSpdRests(hot) {
  var now = Date.now(), held = hot || _almClockOpen;
  if (held || _almSpdWasHot) _almSpdHotAt = now;   // the linger runs from the moment it came back, however long ago the last paint was
  _almSpdWasHot = held;
  var left = _almSpdHotAt + ALM_SPD_LINGER_MS - now;
  if (left > 0 && !_almSpdRestTimer) _almSpdRestTimer = setTimeout(function () { _almSpdRestTimer = 0; _almClockPaint(); }, left);
  return left <= 0;
}
function _almSpdPaint(spd, rate, hot) {
  var last = ALM_RATE_STOPS.length - 1, pos = _almPosOfRate(rate), real = ALM_RATE_REAL;
  var lo = hot ? Math.min(pos, real) : real, hi = hot ? Math.max(pos, real) : real;
  if (getComputedStyle(spd).direction === 'rtl') { var l2 = last - hi; hi = last - lo; lo = l2; }
  spd.style.setProperty('--lo', (lo / last).toFixed(4));
  spd.style.setProperty('--hi', (hi / last).toFixed(4));
  spd.classList.toggle('alm-spd-hot', hot);
  var capped = !!_almStripCapRate, dimL = 0, dimR = 0;   // the far ends a hand cannot reach: the fractions of the track they cover
  if (capped) { dimL = Math.max(0, _almPosOfRate(-_almStripCapRate)) / last; dimR = 1 - _almPosOfRate(_almStripCapRate) / last; if (getComputedStyle(spd).direction === 'rtl') { var d0 = dimL; dimL = dimR; dimR = d0; } }
  spd.classList.toggle('alm-spd-capped', capped);
  spd.style.setProperty('--dim-l', dimL.toFixed(4));
  spd.style.setProperty('--dim-r', dimR.toFixed(4));
  var rng = spd.querySelector('.alm-spd-range');
  if (!spd.classList.contains('alm-spd-drag')) rng.value = pos.toFixed(2);
  rng.setAttribute('aria-valuetext', rate === 0 ? t('pause') : _almRateIsReal(rate) ? '1×' : _almRateText(rate));
  var play = spd.querySelector('.alm-spd-play');
  if (play) {
    // The button shows what the clock is doing (paused, or running), and is a pressed Pause while it stands.
    var paused = rate === 0, want = paused ? ALM_CK_PAUSE : ALM_CK_PLAY;
    if (play._ic !== want) { play.innerHTML = want; play._ic = want; play.setAttribute('aria-label', t('pause')); play.setAttribute('aria-pressed', paused ? 'true' : 'false'); }
    play.classList.toggle('alm-spd-on', Math.abs(pos - real) < 0.02);
  }
  spd.querySelectorAll('.alm-spd-mark').forEach(function (b) {
    var on = Math.abs(pos - (+b.getAttribute('data-stop'))) < 0.02;
    if (on) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current');
  });
}

// -- The engine ----------------------------------------------------------------------
// The clock runs (a frame loop advances _almFocus by rate x time) while the rate is not real, or is real from a moment
// that is not now, and neither paused nor held (a part being typed stands the clock still until it lands).
function _almClockWants() { return !_almClockHeld && _almRate !== 0 && (_almRate !== 1 || !!_almFocus); }
function _almClockFast() { return Math.abs(_almRate) >= ALM_RATE_FAST; }
function _almClockHaltRaf() {
  if (_almClockRAF) cancelAnimationFrame(_almClockRAF);
  _almClockRAF = 0;
  _almClockRunning = false;
}
// Start or stop the loop to match the state. Stopping (paused, back to real at now) lands the page on the moment, once,
// exactly; a hold only stands the loop aside.
function _almClockSync() {
  if (_almClockWants()) {
    if (!_almClockRunning) { _almClockRunning = true; _almClockLast = 0; }
    if (_almClockFast() && !_almTravelFrozen) _almTravelFreeze();
    else if (!_almClockFast() && _almTravelFrozen) _almScrubSettle(_almFocusInstant());   // slowed down: settle exactly, unpin
    if (!_almClockRAF && _almClockWants()) { _almClockLast = 0; _almClockRAF = requestAnimationFrame(_almClockFrame); }
  } else if (_almClockRunning && !_almClockHeld) {
    _almClockHaltRaf();
    _almScrubSettle(_almFocusInstant());
  } else if (_almClockRAF) {
    cancelAnimationFrame(_almClockRAF);
    _almClockRAF = 0;
  }
}
function _almClockFrame(ts) {
  _almClockRAF = 0;
  if (!_almClockWants()) { _almClockSync(); return; }
  var fast = _almClockFast();
  if (!_almClockLast) _almClockLast = ts;
  var span = ts - _almClockLast;
  if (!fast && span < ALM_CLOCK_SLOW_MS) { _almClockRAF = requestAnimationFrame(_almClockFrame); return; }
  _almClockLast = ts;
  if (typeof _orreryRideTick === 'function') _orreryRideTick();   // a flight sets its own pace
  var dt = Math.min(span, fast ? ALM_CLOCK_MAX_DT : ALM_CLOCK_SLOW_MAX_DT);
  var next = _almClampInstant(new Date((_almFocus || new Date()).getTime() + _almRate * dt));
  _almFocus = next;
  if (typeof _aeIsOpen !== 'undefined' && _aeIsOpen) {
    // The 3D view covers the page: it draws the moment, the clock text follows, and the page lands when it is back.
    _almClockStale = true;
    if (typeof _aeFollowClock === 'function') _aeFollowClock();
    _almTravelThrottled('clock', _ALM_TRAVEL_DOM_MS, _almClockPaint);
  } else {
    _almTravelLive(next);
    if (!_almReduceMotion() && typeof _skySetInstant === 'function') _skySetInstant(next);
  }
  _almClockRAF = requestAnimationFrame(_almClockFrame);
}
// The 3D view closed (or the tab came back): a page that was covered while the clock ran lands on its moment.
function _almClockUncover() {
  if (!_almClockStale) return;
  _almClockStale = false;
  if (_almClockRunning && _almClockFast()) return;   // the live tiers take over on the next frame
  _almScrubSettle(_almFocusInstant());
}

// The rate, from the slider, a stop, the play button or a flight. Real time at a moment of now is just the live clock.
function _almClockSetRate(r) {
  if (_almRateIsReal(r)) r = 1;
  else if (Math.abs(r) < 0.05) r = 0;
  if (r === _almRate) return;
  if (_almRate !== 0 && r === 0) _almPausedRate = _almRate;
  _almRate = r;
  if (typeof _orreryClockTouched === 'function') _orreryClockTouched();
  if (r === 0 && !_almFocus) _almFocus = new Date();   // paused: this very moment, held
  _almClockSync();
  _almClockPaint();
}
// The middle of the slider: running at another pace, back to 1x (Eric 2026-11-08: "tap center reset to 1x instead of
// pausing"); at 1x, pause; paused, play at the pace it had.
function _almClockTogglePause() { _almClockSetRate(_almRate === 0 ? (_almPausedRate || 1) : _almRateIsReal(_almRate) ? 0 : 1); }
// A moment moved to while something drags it (the ride's progress slider): the cheap tiers draw at once, and the page
// lands exactly a moment after the last nudge.
var ALM_NUDGE_SETTLE_MS = 220;
var _almNudgeTimer = 0;
function _almClockNudge(next) {
  _almFocus = _almClampInstant(next);
  _almTravelFreeze();
  _almTravelLive(_almFocus);
  if (!_almReduceMotion() && typeof _skySetInstant === 'function') _skySetInstant(_almFocus);
  _almClockPaint(_almFocus);
  clearTimeout(_almNudgeTimer);
  _almNudgeTimer = setTimeout(function () { _almScrubSettle(_almFocusInstant()); }, ALM_NUDGE_SETTLE_MS);
}
// A moment chosen (typed, picked on the calendar, or a stop in a game or the 3D view): the page lands on it.
function _almClockGoTo(date, keep) {   // keep: a jump that stays where it lands even within a minute of now (a Moment picked: Back to Today would drop it)
  if (typeof _orreryClockTouched === 'function') _orreryClockTouched();
  _almScrubSettle(date, keep);
}

// -- Typing a part in place ------------------------------------------------------------
// Tap the month, day, year, hour or minute and it becomes a field where it stands (a numeric pad on a phone; the month a
// twelve-cell popover). Enter, a tap away or another part lands it; Escape puts it back. AM/PM and the era flip on a tap.
// While a part is typed the clock stands still. The nearest part to the finger wins, so a one-digit day is as easy as the year.
var _almEd = null;          // { root, part, tz, P, input, pop }
var _almSpdTap = null;      // a press on the slider's thumb, to tell a tap on it from a drag
// A tap this near the middle button counts as the button, wherever the thumb is: running fast, a tap a little off it
// landed on the track and kept the clock going (Eric 2026-11-08: "it needs a forgiving tap area around").
var ALM_SPD_MID_HIT_PX = 24;
var _almCkTap = null;       // the part a pointer went down on, decided on the layout it went down on
var _almCkNoteTimer = 0;

function _almClockTz() { return _almClockParts(_almFocusInstant()).tzId; }
function _almClock12h() { return _tzFmt(null, ALM_CK_TIME).formatToParts(new Date(0)).some(function (p) { return p.type === 'dayPeriod'; }); }
// The year as typed and shown: historical, with a minus for BC (-44 is 44 BC; astronomical -43).
function _almYearShown(y) { return y > 0 ? String(y) : '−' + (1 - y); }
function _almYearTyped(text) {
  var neg = /^[\s]*[-−]/.test(text), n = parseInt(text.replace(/[^0-9]/g, ''), 10);
  if (isNaN(n)) return null;
  return Math.max(_ALM_YEAR_MIN, Math.min(_ALM_YEAR_MAX, neg ? 1 - n : n));
}
function _almDigits(s) {
  return String(s).replace(/[٠-٩]/g, function (c) { return c.charCodeAt(0) - 0x660; }).replace(/[۰-۹]/g, function (c) { return c.charCodeAt(0) - 0x6f0; });
}

function _almClockNote(text) {
  clearTimeout(_almCkNoteTimer);
  document.querySelectorAll('.alm-ck-note').forEach(function (n) { n.textContent = text; });
  if (text) _almCkNoteTimer = setTimeout(function () { _almClockNote(''); }, ALM_CLOCK_NOTE_MS);
}

// The part nearest a point, within the slop, among every part of a clock.
function _almClockNearest(root, x, y) {
  if (root.classList.contains('alm-ck-run')) return null;
  var best = null, bs = Infinity;
  root.querySelectorAll('.ep, .ef').forEach(function (el) {
    var r = el.getBoundingClientRect();
    var dx = x < r.left ? r.left - x : x > r.right ? x - r.right : 0, dy = y < r.top ? r.top - y : y > r.bottom ? y - r.bottom : 0;
    var d = Math.sqrt(dx * dx + dy * dy);
    // The nearest wins, and where two are as near the smaller one does: a one-digit day beside a long month name.
    var score = d + r.width * ALM_CLOCK_TAP_SMALL;
    if (d <= ALM_CLOCK_TAP_SLOP && score < bs) { bs = score; best = el; }
  });
  return best ? { part: best.getAttribute('data-p'), el: best } : null;
}

function _almEdEnd() {
  var ed = _almEd;
  _almEd = null;
  if (ed) {
    if (ed.pop) ed.pop.remove();
    ed.root.classList.remove('alm-ck-editing', 'alm-ck-ed-year');
    ed.root._ck = {};   // what was written there is not what is there now
  }
  _almClockHeld = false;
}
function _almEdCancel() {
  if (!_almEd) return;
  _almEdEnd();
  _almClockSync();
  _almClockPaint();
}
// Land what was typed. `over` replaces one field (the month popover's pick).
function _almEdCommit(over) {
  var ed = _almEd;
  if (!ed) return;
  var P = Object.assign({}, ed.P), text = ed.input ? _almDigits(ed.input.value) : '';
  _almEdEnd();
  var apply = over || function () {
    var n = parseInt(text.replace(/[^0-9]/g, ''), 10);
    if (ed.part === 'year') { var y = _almYearTyped(text); if (y != null) P.y = y; }
    else if (isNaN(n)) return;
    else if (ed.part === 'day') P.d = n;
    else if (ed.part === 'min') P.mi = Math.min(59, n);
    else if (ed.part === 'hour') {
      if (ed.twelve && n <= 12) P.h = (n % 12) + (P.h >= 12 ? 12 : 0);
      else P.h = Math.min(23, n);
    }
  };
  apply(P);
  P.d = Math.max(1, Math.min(_almDaysInMonth(P.y, P.mo), P.d));
  var r = _almInstantFromTz(P.y, P.mo, P.d, P.h, P.mi, ed.tz);
  _almClockLand(r, P, ed.tz);
}
function _almClockLand(r, P, tz) {
  var fmt = _tzFmt('UTC', ALM_CK_TIME);
  var note = r.snapped ? t('alm_clock_gap', { from: fmt.format(new Date(_almWallMs(P.y, P.mo, P.d, P.h, P.mi, 0))), to: _tzFmt(tz, ALM_CK_TIME).format(r.date) }) : '';
  _almClockHeld = false;
  _almClockGoTo(_almClampInstant(r.date));
  _almClockNote(note);
}
function _almClockFlip(kind) {
  if (_almRunToRAF) return;   // the hours are still running through
  var focus = _almFocusInstant(), tz = _almClockTz(), P = _almTzParts(focus, tz);
  if (kind === 'ap') P.h = (P.h + 12) % 24; else P.y = 1 - P.y;
  P.y = Math.max(_ALM_YEAR_MIN, Math.min(_ALM_YEAR_MAX, P.y));
  P.d = Math.min(P.d, _almDaysInMonth(P.y, P.mo));
  var r = _almInstantFromTz(P.y, P.mo, P.d, P.h, P.mi, tz);
  if (kind === 'ap') _almClockRunTo(r.date, function (at) { _almClockLand({ date: at, snapped: r.snapped }, P, tz); });
  else _almClockLand(r, P, tz);
}
// Run the page through every moment from here to `to` (forward or back) in `ms` (ALM_CLOCK_FLIP_MS), eased, then
// `land(at)`. The sky, the Moon, the orrery and the 3D view pass through the hours between; reduced motion lands at once.
// A running clock keeps its pace meanwhile: `to` moves on with it, so the moment landed on is in step.
var _almRunToRAF = 0;
function _almRunToStop() {
  if (!_almRunToRAF) return;
  cancelAnimationFrame(_almRunToRAF);
  _almRunToRAF = 0;
  _almClockHeld = false;
}
function _almClockRunTo(to, land, ms) {
  var from = _almFocusInstant().getTime(), pace = _almClockHeld ? 0 : _almRate, start = Date.now();
  ms = ms || ALM_CLOCK_FLIP_MS;
  if (_almReduceMotion() || to.getTime() === from) { land(to); return; }
  _almClockHeld = true;
  _almClockSync();
  _almTravelFreeze();
  var step = function () {
    var gone = Date.now() - start, k = Math.min(1, gone / ms), e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
    var at = to.getTime() + pace * gone;
    if (k >= 1) { _almRunToRAF = 0; land(new Date(at)); return; }
    _almFocus = new Date(from + (at - from) * e);
    _almTravelLive(_almFocus);
    if (typeof _skySetInstant === 'function') _skySetInstant(_almFocus);
    _almClockPaint(_almFocus);
    _almRunToRAF = requestAnimationFrame(step);
  };
  _almRunToRAF = requestAnimationFrame(step);
}

function _almClockOpenUp(open) {
  if (_almClockOpen === open) return;
  _almClockOpen = open;
  if (!open) { _almSpdHotAt = 0; _almSpdWasHot = false; }   // shut by hand: at once, no linger
  _almClockPaint();
}
function _almClockEdit(root, part) {
  if (part === 'wd') part = 'day';
  if (root.classList.contains('alm-ck-run')) return;
  if (root.classList.contains('alm-ck-rest')) { _almClockOpenUp(true); return; }   // the first tap opens it
  if (part === 'ap' || part === 'era') { _almEdCommit(); _almClockFlip(part); return; }
  if (_almEd && _almEd.root === root && _almEd.part === part) return;
  if (_almEd) _almEdCommit();
  var el = root.querySelector('.ep[data-p="' + part + '"]');
  if (!el) return;
  var focus = _almFocusInstant(), tz = _almClockTz(), P = _almTzParts(focus, tz), twelve = _almClock12h();
  _almEd = { root: root, part: part, tz: tz, P: P, twelve: twelve, input: null, pop: null };
  _almClockHeld = true;
  if (_almTravelFrozen) _almScrubSettle(_almFocusInstant());   // unpinned, so the month popover is not clipped
  _almClockSync();
  root.classList.add('alm-ck-editing');
  _almClockNote('');
  if (part === 'month') {
    el.classList.add('on');
    var pop = document.createElement('div');
    pop.className = 'alm-ck-pop';
    pop.setAttribute('role', 'menu');
    pop.innerHTML = _almMonthNames().map(function (n, i) {
      return '<button type="button" role="menuitem" data-m="' + (i + 1) + '"' + (i + 1 === P.mo ? ' class="cur" aria-current="true"' : '') + '>' + _almEsc(n) + '</button>';
    }).join('');
    root.appendChild(pop);
    _almEd.pop = pop;
    var cur = pop.querySelector('.cur');
    if (cur) cur.focus({ preventScroll: true });
    return;
  }
  var val = part === 'day' ? P.d : part === 'year' ? _almYearShown(P.y) : part === 'hour' ? (twelve ? ((P.h + 11) % 12) + 1 : P.h) : ('0' + P.mi).slice(-2);
  var input = document.createElement('input');
  input.className = 'ef';
  input.type = 'text';
  input.setAttribute('inputmode', 'numeric');
  input.setAttribute('autocomplete', 'off');
  input.setAttribute('spellcheck', 'false');
  input.setAttribute('aria-label', t(ALM_CK_PART_LBL[part]));
  input.setAttribute('data-p', part);
  input.value = String(val);
  input.style.width = 'calc(' + Math.max(2, String(val).length + (part === 'year' ? 1 : 0)) + 'ch + 12px)';
  _almEd.input = input;
  el.replaceWith(input);
  if (part === 'year') {
    // BC is a minus, and a phone's number pad has none: the era beside the field says it and flips it.
    root.classList.add('alm-ck-ed-year');
    var era = document.createElement('button'), words = _almEraWords();
    era.type = 'button';
    era.className = 'alm-ck-era';
    era.addEventListener('mousedown', function (e) { e.preventDefault(); });
    era.addEventListener('click', function () {
      input.value = /^[-\u2212]/.test(input.value) ? input.value.replace(/^[-\u2212]/, '') : '\u2212' + input.value;
      input.dispatchEvent(new Event('input'));
      input.focus({ preventScroll: true });
    });
    input.after(era);
    _almEd.era = era;
    input.addEventListener('input', function () { era.textContent = /^[-\u2212]/.test(input.value) ? words.bc : words.ad; });
    era.textContent = /^[-\u2212]/.test(input.value) ? words.bc : words.ad;
  }
  input.addEventListener('input', function () {
    var v = _almDigits(input.value).replace(part === 'year' ? /(?!^)[^0-9]|^[^0-9\-−]/g : /[^0-9]/g, '');
    if (part !== 'year') v = v.slice(0, 2); else v = v.slice(0, 7);
    if (v !== input.value) input.value = v;
  });
  input.addEventListener('blur', function () { if (_almEd && _almEd.input === input) _almEdCommit(); });
  // The clock is fixed over the page (and over the 3D view): a plain focus
  // scrolled the Almanac page under it, which on a phone threw the page about.
  input.focus({ preventScroll: true });
  input.select();
}

function _almClockKey(e) {
  var tgt = e.target;
  if (_almEd && (e.key === 'Escape')) { e.preventDefault(); e.stopPropagation(); _almEdCancel(); return; }
  if (tgt && tgt.classList && tgt.classList.contains('ef')) {
    var part = tgt.getAttribute('data-p');
    if (e.key === 'Enter') { e.preventDefault(); _almEdCommit(); }
    else if (e.key === 'Tab') {
      var root = _almEd.root;
      var parts = Array.prototype.map.call(root.querySelectorAll('.ep, .ef'), function (n) { return n.getAttribute('data-p'); }).filter(function (p) { return p !== 'ap' && p !== 'era'; });
      var to = parts[parts.indexOf(part) + (e.shiftKey ? -1 : 1)];
      if (to) { e.preventDefault(); _almEdCommit(); _almClockEdit(root, to); }
    } else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      e.preventDefault();
      var dir = e.key === 'ArrowUp' ? 1 : -1, n = parseInt(_almDigits(tgt.value).replace(/[^0-9\-]/g, ''), 10) || 0;
      tgt.value = part === 'year' ? String(_almYearShown(_almYearTyped(String(n + dir)) || 0)) : String(Math.max(0, n + dir));
    }
    return;
  }
  if (tgt && tgt.classList && tgt.classList.contains('ep') && (e.key === 'Enter' || e.key === ' ')) {
    e.preventDefault();
    _almClockEdit(tgt.closest('.alm-clock'), tgt.getAttribute('data-p'));
  }
}

// How far a drag still lands on a stop: real time's band is measured in pixels, so a thumb let go a finger's width short
// of the middle is back at 1x (at 0.2 of a stop, 8 px on a phone, travel left it at 3x).
function _almSpdSnap(spd, rng, n) {
  if (n !== ALM_RATE_REAL) return ALM_RATE_SNAP;
  var th = parseFloat(getComputedStyle(spd).getPropertyValue('--spd-thumb')) || 0, perStop = (rng.clientWidth - th) / (ALM_RATE_STOPS.length - 1);
  return perStop > 0 ? Math.max(ALM_RATE_SNAP, Math.min(ALM_RATE_REAL_SNAP_MAX, ALM_RATE_REAL_SNAP_PX / perStop)) : ALM_RATE_SNAP;
}
function _almSpdInput(rng) {
  var spd = rng.closest('.alm-spd'), v = parseFloat(rng.value), n = Math.round(v);
  if (spd.classList.contains('alm-spd-drag') && Math.abs(v - n) < _almSpdSnap(spd, rng, n)) { v = n; rng.value = n; }
  var r = v === ALM_RATE_REAL ? 1 : _almStripClamp(_almRateAt(v));
  if (r !== _almRateAt(v) && v !== ALM_RATE_REAL) rng.value = _almPosOfRate(r).toFixed(2);   // the thumb stops at the dimmed end
  _almClockSetRate(r);
}

function _almClockPointerDown(e) {
  var tgt = e.target, root = tgt && tgt.closest ? tgt.closest('.alm-clock') : null;
  _almCkTap = null;
  if (_almEd && _almEd.part === 'month' && !(tgt.closest && tgt.closest('.alm-ck-pop')) && !(root && _almClockNearest(root, e.clientX, e.clientY))) _almEdCancel();
  if (!root) return;
  var rng = tgt.closest('.alm-spd-range');
  if (rng) {
    rng.closest('.alm-spd').classList.add('alm-spd-drag');
    var play = rng.closest('.alm-spd').querySelector('.alm-spd-play'), pr = play && play.getBoundingClientRect();
    _almSpdTap = { x: e.clientX, atReal: Math.abs(parseFloat(rng.value) - ALM_RATE_REAL) < 0.05,   // a tap on the thumb where it stands on the button
      nearMid: !!pr && Math.abs(e.clientX - (pr.left + pr.width / 2)) <= ALM_SPD_MID_HIT_PX };
    return;
  }
  var hit = _almClockNearest(root, e.clientX, e.clientY);
  if (hit) _almCkTap = { root: root, part: hit.part, el: hit.el };
}
function _almClockPointerUp(e) {
  var tap = _almSpdTap;
  _almSpdTap = null;
  // A part that went with the repaint its own press caused (landing the part being typed): the click has nowhere to go, so it starts here.
  if (_almCkTap && e.type === 'pointerup' && !_almCkTap.el.isConnected) {
    var gone = _almCkTap;
    _almCkTap = null;
    _almClockEdit(gone.root, gone.part);
  }
  if (tap && e.type === 'pointerup' && Math.abs(e.clientX - tap.x) < ALM_CLOCK_TAP_SLOP / 2) {
    if (tap.atReal) _almClockTogglePause();
    else if (tap.nearMid) _almClockSetRate(1);   // the track jumped the thumb near the middle: the button's 1x
  }
  document.querySelectorAll('.alm-spd-drag').forEach(function (s) { s.classList.remove('alm-spd-drag'); });
}
function _almClockClick(e) {
  var tgt = e.target;
  if (!tgt || !tgt.closest) return;
  var root = tgt.closest('.alm-clock'), b;
  if (root && root.classList.contains('alm-ck-rest') && !root.classList.contains('alm-ck-run') && !tgt.closest('button, a, .alm-spd, .alm-ck-pop')) { _almClockOpenUp(true); return; }   // at rest the date and time are one tap area: it opens the slider
  // A tap away shuts an idle clock: on the click, once the tap has done its own work (on the press, the slider going
  // would move what the finger is on).
  if (!root) { if (_almClockOpen && !_almEd && !_almClockAway() && _almRate === 1) _almClockOpenUp(false); return; }
  if ((b = tgt.closest('.alm-ck-now'))) { if (typeof _orreryClockReset === 'function') _orreryClockReset(); _almBackToToday(); return; }
  if (tgt.closest('.alm-ck-moment-x')) { _momExit(); return; }
  if ((b = tgt.closest('.alm-spd-play'))) { _almClockTogglePause(); return; }
  if ((b = tgt.closest('.alm-spd-mark'))) { _almClockSetRate(_almStripClamp(ALM_RATE_STOPS[+b.getAttribute('data-stop')])); return; }
  if ((b = tgt.closest('.alm-ck-pop button'))) {
    var m = +b.getAttribute('data-m');
    _almEdCommit(function (P) { P.mo = m; });
    return;
  }
  if (_almCkTap && _almCkTap.root === root) {
    var part = _almCkTap.part;
    _almCkTap = null;
    _almClockEdit(root, part);
  }
}
document.addEventListener('input', function (e) { if (e.target && e.target.classList && e.target.classList.contains('alm-spd-range')) _almSpdInput(e.target); });
document.addEventListener('pointerdown', _almClockPointerDown);
document.addEventListener('pointerup', _almClockPointerUp);
document.addEventListener('pointercancel', _almClockPointerUp);
document.addEventListener('click', _almClockClick);
document.addEventListener('keydown', _almClockKey, true);


// Travel updates run in two tiers (the visuals-first rule, see _almTravelLive):
// canvases every frame, DOM text/layout at this cadence. 100ms nominal: the
// throttle fires on the first rAF after the interval elapses, so with frame
// quantization the worst observed gap stays under the ~150ms bound where a
// lagging readout still reads as "with" the visuals (measured max 152ms at
// 120ms nominal — the bound exactly, so one notch tighter). The settle repaint
// makes everything exact the moment motion stops. Leading-edge (first call in
// a quiet period fires immediately), so a single wheel notch or arrow key
// updates the text with no perceptible delay.
var _ALM_TRAVEL_DOM_MS = 100;
// The calendar grid gets its own, coarser cadence: _almSyncSelectedToFocus is
// a full month-grid innerHTML rebuild + style/layout/paint pass, and at full
// lever speed the day moves every DOM tick, so at 100ms it fired 10x/s.
// Measured in Playwright WebKit (warm, fast throw): grid on the 100ms tick =
// p95 52ms frames; grid disabled = p95 31ms. At 300ms the rebuild still flips
// months faster than the eye tracks them, and the settle repaint is exact.
var _ALM_TRAVEL_GRID_MS = 300;
// The sun map and the star chart redraw while travel runs, but a big canvas costs the frame after it as much again on a slow
// device: the gap between draws is what the last draw cost the frame, times DUTY (so they take about a fifth of the time),
// between a few frames and a second. A fast device draws every few frames; a slow one at a few a second, never frozen.
var _ALM_TRAVEL_CANVAS_MIN_MS = 400, _ALM_TRAVEL_CANVAS_MAX_MS = 1000, _ALM_TRAVEL_CANVAS_DUTY = 4, _ALM_TRAVEL_CALM_EMA = 0.8, _ALM_TRAVEL_CALM_FRAMES = 3;
var _almCanvasPace = { gap: _ALM_TRAVEL_CANVAS_MIN_MS, drewAt: 0, drew: false, last: 0, calm: 0, seen: 0 };
var _almTravelThrottleAt = {};
// How much of the page follows a moving clock, by the machine's level (capability.js ZimiCap.level(), which also steps
// down when frames run slow): high draws what moves smoothly every frame; standard paces the big canvases by what they
// cost; low keeps the clock, the hero Moon and the day's text, and the rest lands exactly on settle (
// "toned down on lower performing systems and fully capable where possible").
//   dom    the clock and cards' text (ms)        grid  the calendar, world clocks and tide day (ms)
//   smooth the star chart and analemma every frame while their motion reads    map  the sun map's night every frame
//   charts the star chart and analemma at all (paced)                           tide the tide's day redrawn as days pass
var ALM_TRAVEL_TIERS = {
  high: { dom: _ALM_TRAVEL_DOM_MS, grid: _ALM_TRAVEL_GRID_MS, smooth: true, map: true, charts: true, tide: true },
  standard: { dom: _ALM_TRAVEL_DOM_MS, grid: _ALM_TRAVEL_GRID_MS, smooth: false, map: true, charts: true, tide: true },
  low: { dom: 250, grid: 1000, smooth: false, map: false, charts: false, tide: false }
};
function _almTravelTier() {
  var l = typeof ZimiCap !== 'undefined' ? ZimiCap.level() : 'standard';
  return ALM_TRAVEL_TIERS[l] || ALM_TRAVEL_TIERS.standard;
}
// The paces at which a chart's motion reads as motion: the star chart turning up to a quarter-turn a second, the analemma's
// Sun walking its figure in about four seconds. Faster, each is a blur and paced steps read better.
var ALM_STARCHART_SMOOTH_RATE = 6 * 3600;
var ALM_ANALEMMA_SMOOTH_RATE = 90 * 86400;
var ALM_ANALEMMA_PACE_MS = 250;   // paced: about four times a second
var _almAnalemmaAt = 0;

// The clock's text, in every place it stands, for a moment (the hero's live tick and the 3D view call this too).
function _almScrubClock(focus) { _almClockPaint(focus); }

function _almTravelThrottled(key, ms, fn) {
  var now = performance.now();
  if (now - (_almTravelThrottleAt[key] || 0) < ms) return;
  _almTravelThrottleAt[key] = now;
  fn();
}

// Refresh the next-full-moon card. _nextFullMoon walks up to 45 days an hour at
// a time (~0.3ms), several times the per-frame budget the sky redraw lives
// inside, so it rides the throttle.
function _almLiveNextFull(focus) {
  var card = document.getElementById('alm-hc-nextfull-card');
  var val = document.getElementById('alm-hc-nextfull');
  if (!card || !val) return;
  var nfm = null;
  try { nfm = _nextFullMoon(focus); } catch (e) {}
  card.hidden = !nfm;
  if (!nfm) return;
  var lang = (typeof _currentLang !== 'undefined') ? _currentLang : 'en';
  val.innerHTML = _almNextFullHtml(nfm, lang, focus);
  val.classList.toggle('alm-card-super', !!nfm.isSuper);
}

// Update the moon/sun readout cards in place (text nodes and `hidden` flags, no
// header rebuild). DOM tier only — the hero disc itself is drawn by
// _almTravelLive's visual tier, every frame, from its own _moonPhase call.
//
// Within this tier nothing may contradict anything else in it: the phase NAME
// and the illumination figure come from the one _moonPhase call below, and the
// sun row swaps between its polar and its sunrise/sunset face rather than
// leaving yesterday's face standing. The next-full-moon card updates here too —
// at this cadence its own throttle is redundant.
// _almRepaintFocus recomputes everything exactly on settle.
function _almLiveHeadCards(focus) {
  var set = function (id, val) { var e = document.getElementById(id); if (e) e.textContent = val; };
  var show = function (id, on) { var e = document.getElementById(id); if (e) e.hidden = !on; };
  var m;
  try { m = _moonPhase(focus); } catch (e) { return; }
  set('alm-hc-illum', _moonLitPct(m.illumination));
  set('alm-hc-phase', _localMoonName(m.name));
  _almLiveNextFull(focus);
}

// The live update run during time travel — the single hook both the lever loop
// (_almTravelFrame) and the wheel/key stepper (_almScrubStep) share.
//
// Two tiers, by decree (visuals first): what makes travel FEEL fast is the
// picture moving, so the canvases — the hero moon disc here, the sky scene via
// the caller's _skySetInstant — redraw every frame; they cost no style, layout
// or reflow work. DOM text and anything that can move layout (the head clock,
// the readout cards' text and hidden flags, the calendar grid rebuild) update
// together on the _ALM_TRAVEL_DOM_MS cadence instead: per-frame innerHTML
// rebuilds bought per-frame style/layout passes, which is exactly the jank a
// fast throw exposed. The anti-contradiction rule survives in relaxed form —
// every DOM value in the throttled tier updates in the same tick, so text
// always agrees with text, may trail the visuals by at most ~150ms while the
// lever is held, and _almScrubSettle recomputes everything exactly the moment
// motion stops.
//
// Panels below the fold stay deferred to _almScrubSettle: the meteor
// countdowns, deep-time and tonight's-sky planet ephemeris are each a
// full innerHTML rebuild and/or resolve Q-ID deep-links — and none of them
// shares a screen with the instrument. The orrery, the sun map's night, the
// star chart and the analemma are the exceptions: each is a canvas, so they ride
// the visual tier while they are on the screen (how smoothly: ALM_TRAVEL_TIERS).
function _almTravelLive(focus) {
  // Visual tier — every frame.
  var m = null;
  try { m = _moonPhase(focus); } catch (e) {}
  if (m) _heroMoonTravelDraw(focus, m);
  // DOM tier — one throttle key for the text, so the clock and cards always
  // move as one and can never disagree with each other mid-scrub. The
  // calendar grid rides its own coarser cadence (see _ALM_TRAVEL_GRID_MS):
  // it is the tier's one full innerHTML rebuild, and in WebKit its layout
  // pass was most of the remaining scrub jank. A month trailing the clock by
  // up to ~300ms at multi-month-per-second speeds is imperceptible, and
  // _almScrubSettle redraws it exactly the moment motion stops.
  // The orrery is a canvas too: its own rAF loop already repaints with
  // the moving focus every frame, so this tick only paints when that loop is
  // parked at 1× speed. Its date readout is DOM text — it rides the DOM tier.
  if (typeof _orreryTravelTick === 'function') _orreryTravelTick();
  var tier = _almTravelTier();
  _almTravelThrottled('dom', tier.dom, function () {
    _almScrubClock(focus);
    _almLiveHeadCards(focus);
    _almTravelRaiseFloors();
  });
  _almTravelThrottled('grid', tier.grid, function () { _almSyncSelectedToFocus(); _almTravelRaiseFloors(); });
  _almTravelThrottled('tz', tier.grid, function () { _tzClockTick(focus); });
  // The sun map's night, the star chart and the analemma are canvases too: they follow the moment while they are on the screen.
  _almTravelCanvases(focus, tier);
  // The 3D view reads the same clock: its Sun and Moon move in this frame.
  if (typeof _aeFollowClock === 'function') _aeFollowClock();
  // So does the tide: its Moon, its bulges, its harbour and the day's line; and a new day's curve as the days pass.
  if (typeof _atTravel === 'function' && _atTravel(focus) === false && tier.tide && typeof _atRepaint === 'function') {
    _almTravelThrottled('tide', tier.grid, function () { _atRepaint(); _almTravelRaiseFloors(); });
  }
}

// Which of the panels' canvases are on the screen, by observer (asking a rect would force a layout in every frame of the throw): a panel
// that is not is left for the exact repaint on settle.
var _almCanvasSeen = { io: null, els: {}, on: {} };
function _almCanvasOnScreen(id) {
  var S = _almCanvasSeen, el = document.getElementById(id);
  if (!('IntersectionObserver' in window)) return !!el;
  if (!S.io) S.io = new IntersectionObserver(function (list) {
    list.forEach(function (e) { S.on[e.target.id] = e.isIntersecting; });
  });
  if (el && S.els[id] !== el) { if (S.els[id]) S.io.unobserve(S.els[id]); S.els[id] = el; S.io.observe(el); }
  return !!S.on[id];
}
// One call a frame of travel: draw the canvases that are showing, when their gap has passed. The frame after a draw is timed against
// the ordinary ones (the draw's cost lands in it); nothing is drawn until a few ordinary frames have been seen.
function _almTravelCanvases(focus, tier) {
  tier = tier || _almTravelTier();
  var P = _almCanvasPace, now = performance.now(), dt = P.last ? now - P.last : 0, rate = Math.abs(_almRate);
  P.last = now;
  if (!dt) return;
  // The night's edge is cheap and the eye follows it: it is drawn in every frame, so it glides and does not step (on a
  // low machine at the calendar's pace).
  if (_almCanvasOnScreen('almanac-sunmap')) {
    if (tier.map) _sunMapTravelDraw(focus);
    else _almTravelThrottled('map', tier.grid, function () { _sunMapTravelDraw(focus); });
  }
  if (!tier.charts) return;
  // The analemma's dot: every frame while its walk reads as one, else about four times a second.
  if (typeof _renderAnalemma === 'function' && _almCanvasOnScreen('almanac-analemma') &&
      ((tier.smooth && rate <= ALM_ANALEMMA_SMOOTH_RATE) || now - _almAnalemmaAt >= ALM_ANALEMMA_PACE_MS)) {
    _almAnalemmaAt = now;
    _renderAnalemma(focus);
  }
  // The star chart: every frame while its turning reads as turning; faster, or on a machine below high, paced by its cost.
  if (tier.smooth && rate <= ALM_STARCHART_SMOOTH_RATE && _almCanvasOnScreen('almanac-starchart')) {
    _starChartTravelDraw(focus);
    return;
  }
  if (P.drew) {
    P.gap = Math.max(_ALM_TRAVEL_CANVAS_MIN_MS, Math.min(_ALM_TRAVEL_CANVAS_MAX_MS, (dt - P.calm) * _ALM_TRAVEL_CANVAS_DUTY));
    P.drew = false;
    return;
  }
  P.calm = P.seen ? _ALM_TRAVEL_CALM_EMA * P.calm + (1 - _ALM_TRAVEL_CALM_EMA) * dt : dt;
  if (P.seen < _ALM_TRAVEL_CALM_FRAMES) { P.seen++; return; }
  if (now - P.drewAt < P.gap) return;
  if (!_almCanvasOnScreen('almanac-starchart')) return;
  P.drewAt = now; P.drew = true;
  _starChartTravelDraw(focus);
}

function _almIsLiveNow(d) { return Math.abs(d.getTime() - Date.now()) < _SCRUB_LIVE_EPS; }

// -- Scrub-time layout freeze ------------------------------------------------
// The header card grid and the calendar panel change height as travel crosses
// months (a five- vs six-week grid, a day-detail holiday list growing and
// shrinking, polar sun cards swapping in). Mid-scrub that reflowed the whole
// page every DOM tick — visible jank, and the sticky dock under the lever
// shifted under the user's finger. So travel gives each variable-height section
// its current height as a floor (it may grow, never shrink) and releases the
// floors on settle, when the exact repaint lands.
var _ALM_TRAVEL_FREEZE_IDS = ['almanac-head', 'almanac-calendar', 'almanac-place'];   // the place: its tide's day is drawn again as days pass
var _almTravelFrozen = false;

function _almTravelFreeze() {
  if (_almTravelFrozen) return;
  _almTravelFrozen = true;
  // Record where each pinned section and its next sibling sit BEFORE pinning:
  // the pin itself moves them (below), and these are the positions to restore.
  var marks = [];
  for (var i = 0; i < _ALM_TRAVEL_FREEZE_IDS.length; i++) {
    var el = document.getElementById(_ALM_TRAVEL_FREEZE_IDS[i]);
    if (!el || !el.offsetHeight) continue;
    marks.push({
      el: el, next: el.nextElementSibling,
      top: el.getBoundingClientRect().top,
      nextTop: el.nextElementSibling ? el.nextElementSibling.getBoundingClientRect().top : null
    });
  }
  // A floor, not a fixed height: a section never shrinks mid-throw (the page breathing under the finger) but grows
  // when a six-week month or a longer list needs it, rather than clipping its foot (the calendar's
  // list was cut off while dragging). Nothing else about the box changes (no clip, no new formatting context), so the
  // sticky clock inside stays where it is.
  for (i = 0; i < marks.length; i++) marks[i].el.style.minHeight = marks[i].el.offsetHeight + 'px';
  // Should a floor change how margins collapse out of a section (the hero card grid's 20px bottom margin, the
  // calendar nav's 16px top margin), the gaps those margins formed would vanish and the sky scene slide up into the
  // hero cards for the throw. Give each pinned section explicit margins that put itself and its neighbour back exactly
  // where they were; the extra passes absorb adjacent-sibling margin collapse, which can eat part of a first correction.
  for (var pass = 0; pass < 3; pass++) {
    var moved = false;
    for (i = 0; i < marks.length; i++) {
      var mk = marks[i];
      var dTop = mk.top - mk.el.getBoundingClientRect().top;
      if (Math.abs(dTop) > 0.5) {
        mk.el.style.marginTop = ((parseFloat(getComputedStyle(mk.el).marginTop) || 0) + dTop) + 'px';
        moved = true;
      }
      if (mk.next) {
        var dNext = mk.nextTop - mk.next.getBoundingClientRect().top;
        if (Math.abs(dNext) > 0.5) {
          mk.el.style.marginBottom = ((parseFloat(getComputedStyle(mk.el).marginBottom) || 0) + dNext) + 'px';
          moved = true;
        }
      }
    }
    if (!moved) break;
  }
}

// A held section that has grown keeps its tallest height until the clock stops ("if it ever grows,
// don't let it shrink so that the page doesn't bounce"): after each redraw of what can change its height, the floor
// rises to it. Read on the text's and the calendar's cadences, never per frame.
function _almTravelRaiseFloors() {
  if (!_almTravelFrozen) return;
  for (var i = 0; i < _ALM_TRAVEL_FREEZE_IDS.length; i++) {
    var el = document.getElementById(_ALM_TRAVEL_FREEZE_IDS[i]);
    if (!el || !el.style.minHeight) continue;
    var h = el.offsetHeight;
    if (h > parseFloat(el.style.minHeight)) el.style.minHeight = h + 'px';
  }
}

function _almTravelUnfreeze() {
  if (!_almTravelFrozen) return;
  _almTravelFrozen = false;
  for (var i = 0; i < _ALM_TRAVEL_FREEZE_IDS.length; i++) {
    var el = document.getElementById(_ALM_TRAVEL_FREEZE_IDS[i]);
    if (!el) continue;
    el.style.minHeight = '';
    el.style.marginTop = '';
    el.style.marginBottom = '';
  }
}

// Move the calendar selection + browsed month onto the focused instant's day,
// reading the instant in device-local fields — the same zone the header clock
// and the time machine's readout use, so the three never disagree on the date.
// Redraws only when the day actually moved: the grid is a full innerHTML
// rebuild (~1.5ms), and scrubbing within a single day changes nothing in it.
function _almSyncSelectedToFocus() {
  var f = _almFocusInstant();
  var jdn = _gregorianToJDN(f.getFullYear(), f.getMonth() + 1, f.getDate());
  var cal = _jdnToCalendar(_almSystem, jdn);
  if (jdn === _almSelectedJDN && cal.year === _almYear && cal.month === _almMonth) return;
  _almSelectedJDN = jdn;
  _almYear = cal.year;
  _almMonth = cal.month;
  _drawAlmanacGrid();
}

// Settle the almanac on `target`: snap back to live if within a minute of now at real time, otherwise recompute every
// panel once for the new instant. Called when motion stops, a moment is typed or picked, and a rate changes pace.
function _almScrubSettle(target, keep) {
  // Release the height pins before the exact repaint below so the landed layout is the true one, and reset the DOM-tier
  // throttle so the next gesture's first frame updates the text immediately.
  _almTravelUnfreeze();
  _almTravelThrottleAt = {};
  _almCanvasPace.last = 0; _almCanvasPace.drew = false; _almCanvasPace.seen = 0;   // the next throw measures its own frames
  if (!keep && _almRate === 1 && _almIsLiveNow(target)) {
    _almBackToToday();
  } else {
    _almFocus = _almClampInstant(target);
    _almClockSync();   // a jump keeps the pace: at 1x the clock runs on from the moment landed on
    _almSyncSelectedToFocus();
    _almRepaintFocus();
  }
}

// -- Dismissal, shared by the almanac's two pop-over grids -------------------
// Outside pointerdown or Escape closes the pop, and the handlers detach
// themselves the moment it is gone, however it went (picked, redrawn, tapped
// away). Used by the calendar's month grid and by the dock's month plate; they
// differ only in the options, which is the whole reason this is one function.
//   keep       selector for the control that opened the pop — a tap there
//              belongs to that control's own handler, which toggles.
//   swallowEsc the pop is open over a live field: the Escape that shuts the
//              pop must not reach the field and cancel the edit behind it.
//              (A second Escape finds no pop, so it does reach the field.)
//   alsoClose  extra keys that end the pop's usefulness — for the dock, Enter
//              (commits and travels) and Tab (moves to another field). These
//              are NOT swallowed: the key still does its job.
function _almPopDismissOn(id, opts) {
  opts = opts || {};
  var detach = function () {
    document.removeEventListener('pointerdown', dismiss, true);
    document.removeEventListener('keydown', dismiss, true);
  };
  var dismiss = function (ev) {
    var p = document.getElementById(id);
    if (!p) { detach(); return; }
    if (ev.type === 'keydown') {
      if (ev.key === 'Escape') {
        if (opts.swallowEsc) { ev.preventDefault(); ev.stopPropagation(); }
      } else if (!opts.alsoClose || opts.alsoClose.indexOf(ev.key) < 0) return;
    } else if (ev.target && ev.target.closest &&
               (p.contains(ev.target) || (opts.keep && ev.target.closest(opts.keep)))) return;
    p.remove();
    detach();
  };
  document.addEventListener('pointerdown', dismiss, true);
  document.addEventListener('keydown', dismiss, true);
}


// "About this data": that it is all offline, and how close each figure is,
// where the answer is a limit worth knowing. The methods are each table's
// "How this is made" ("is about this data really needed maybe so but reread
// and think", Eric, 2026-10-03); the sources' ages are the sheet one tap in.
var _ALM_ABOUT_ROWS = ['moon', 'seasons', 'sun', 'eclipses', 'tides', 'planets', 'islamic', 'chinese',
  'deeptime', 'timezones'];
// The data's sources and ages, folded away at the page's end, with what stops
// being true without updates (a reference sheet) one tap inside it.
function _almAboutDataHtml() {
  return '<details class="almanac-section alm-about">' +
    '<summary class="almanac-section-title">' + _almEsc(t('alm_about_data')) + '</summary>' +
    '<p class="alm-about-intro">' + _almEsc(t('alm_about_intro')) + '</p><ul class="alm-about-list">' +
    _ALM_ABOUT_ROWS.map(function(k) { return '<li>' + _almEsc(t('alm_about_' + k)) + '</li>'; }).join('') +
    '</ul><button type="button" class="alm-ref-decay-link" onclick="_almRefOpen(\'decay\')">' + _almEsc(t('ref_decay_link')) + '</button>' +
    // The picture credit the sky's panorama is owed (CC BY 4.0): here, not under the sky (Eric, 2026-10-16).
    '<p class="alm-about-credit">' + _almEsc(t('alm_sky_credit')) + '</p></details>';
}

// The back matter's group under one heading (the tables and calculations),
// and a titled section of the page; end, when given, sits at the title's right.
function _almGroupOpen(key, end) {
  var h = '<h2 class="alm-group-title" id="alm-group-' + key + '-t">' + _almEsc(t('alm_group_' + key)) + '</h2>';
  return '<section class="alm-group" id="alm-group-' + key + '" aria-labelledby="alm-group-' + key + '-t">' +
    (end ? '<div class="alm-group-head">' + h + end + '</div>' : h);
}
function _almSec(titleHtml, bodyHtml) {
  return '<div class="almanac-section"><div class="almanac-section-title">' + titleHtml + '</div>' + bodyHtml + '</div>';
}

// ── The section bar ──
// Pinned under the top bar once the page scrolls past its first section (the
// hero), and gone again at the top: a row of pills, one per section, the
// current one lit, and a dropdown at the end that lists them all (Eric,
// 2026-10-16: "like my row selector but for sections ... it becomes the
// header for that section"). It reuses the .pills-row/.pill look of the
// other selectors. The current section is read by an IntersectionObserver on
// a one-pixel line just under the bar, never by a scroll handler. A section
// that has its own title scrolls to the top so the bar covers that title:
// the bar is its header, and it is not written twice.
var ALM_SECBAR_H = 44;                       // px; .alm-secbar's height in almanac.css
var ALM_PIN_SHOW_PX = 8;                     // the header's clock is gone when its foot is this far under the page's top
var ALM_PIN_CLOCK_H = 60;                    // px; the pinned clock's height (.alm-pin-clock): the strip is both, one under the other
var ALM_PIN_CLOCK_REST_H = 36;               // px; the pinned clock at rest (no slider): the date and time alone
var ALM_SECBAR_LINE = ALM_PIN_CLOCK_H + ALM_SECBAR_H + 4;   // px from the scroller's top: where a section counts as current, the clock open
// The strip always carries the clock once the page's own has scrolled away, so time travel starts from anywhere: at rest the clock is the
// date and time alone (a tap opens its slider), and the strip is shorter by the slider's height. The line where a section counts as
// current, and where a jump lands, follow the strip's height.
function _almPinAtRest() {
  var c = document.querySelector('#alm-pin .alm-clock');
  return !c || c.classList.contains('alm-ck-rest');
}
// A Moment's pill (almanac-moments.js) is a line of its own above the date in the strip: the strip grows by it, so the slider stays inside.
var ALM_PIN_MOMENT_H = 36;                   // px; the pill's 32 and its 4 of margin (.alm-ck-moment)
function _almPinMomentOn() { return typeof _mom !== 'undefined' && !!_mom.active; }
function _almSecBarLine() { return ALM_SECBAR_LINE - (_almPinAtRest() ? ALM_PIN_CLOCK_H - ALM_PIN_CLOCK_REST_H : 0) + (_almPinMomentOn() ? ALM_PIN_MOMENT_H : 0); }
// A section is named once it fills most of the page below the bar, not when its top reaches the bar ("move the
// selector pill when the section is nearly all in view ... weird seeing none of the previous section but labeled still"): it is
// the current one once it begins in the upper part of that room, this fraction of it down from the bar.
var ALM_SECBAR_SWITCH = 0.4;
var ALM_SECBAR_LANDED_PX = 2;   // a section's top this close to the page's top edge: the reader was sent to it, so it is the one named
var ALM_SECBAR_HERO = 'today';
var ALM_SECBAR_LOCK_MS = 3000;               // the longest a tap's scroll holds the bar
// [key, the selectors of its parts (the first is where a tap lands), heading string]
// A part inside a titled section stands for the whole section.
// On a phone the Moon's block and the live sky are each a screen of their own, so the sky is a section of its own
// there and the bar names it (Eric, 2026-11-05: "On a mobile phone, it's easy to have those be separate sections");
// a wider page shows them together, as one (the hero).
var ALM_SECBAR_SPLIT_MQ = '(max-width: 600px)';
var ALM_SECTIONS = [
  [ALM_SECBAR_HERO, ['#almanac-head', '.almanac-sky-wrap', '#almanac-sky-invite'], 'alm_today'],
  ['sky', ['.alm-sky-info', '.almanac-sky-wrap'], 'alm_subj_sky', ALM_SECBAR_SPLIT_MQ],
  ['calendar', ['#almanac-calendar'], 'alm_subj_calendars'],
  ['place', ['#almanac-sunmap'], 'alm_pill_time'],
  ['tides', ['#almanac-place .almanac-section'], 'alm_tide_title'],
  ['onthisday', ['#almanac-onthisday'], 'alm_on_this_day'],
  ['solar', ['#almanac-orrery'], 'alm_solar_system'],
  ['tonight', ['#almanac-tonight'], 'alm_tonights_sky'],
  ['starchart', ['#almanac-starchart'], 'alm_star_chart'],
  ['analemma', ['#almanac-analemma'], 'alm_analemma'],
  ['meteors', ['#almanac-meteors'], 'alm_meteor_showers'],
  ['events', ['#almanac-events'], 'alm_celestial_events'],
  ['astro', ['#almanac-astro'], 'alm_astro_data'],
  ['deeptime', ['#almanac-deeptime'], 'alm_deep_time'],
  ['rosetta', ['#almanac-rosetta'], 'alm_messages_across_time'],
  ['tables', ['#alm-group-tables'], 'alm_group_tables']
];
var ALM_SECBAR_CHEVRON = '<svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>';
var _almSecBar = null;   // { io, ro, sections: [{key, name, els}], cur }

// The pinned strip: the clock (date and slider) over the section bar, one strip, standing from the page's top once the
// header's clock has scrolled away. The clock is built once; the bar under it is rebuilt when the sections change.
function _almSecBarHostHtml() {
  return '<div class="alm-secbar-host" id="alm-secbar-host">' + _almPinHtml('', ' id="alm-pin" hidden', '', '<div id="alm-secbar-slot"></div>') + '</div>';
}
// The strip's markup, one piece for every place it stands (the page, the 3D view): the pinned clock, then a line under it.
// `cls`, `attrs` and `clockAttrs` are the host's and the clock box's own (an id, hidden); `line` is the second line's html.
function _almPinHtml(cls, attrs, clockAttrs, line, labels) {   // labels: the slider's units named under it, as the page's own slider has them (the 3D view's, which has room)
  return '<div class="alm-pin' + cls + '"' + attrs + '><div class="alm-pin-clock"' + clockAttrs + '>' + _almClockHtml('pin', labels) + '</div>' + line + '</div>';
}
function _almSecBarScroller() { return document.getElementById('almanac-content'); }
function _almSecBarTeardown() {
  if (!_almSecBar) return;
  if (_almSecBar.io) _almSecBar.io.disconnect();
  if (_almSecBar.ro) _almSecBar.ro.disconnect();
  if (_almSecBar.roFrame) clearTimeout(_almSecBar.roFrame);
  if (_almSecBar.root) _almSecBar.root.removeEventListener('scroll', _almSecBarSync);
  _almSecBar = null;
}
// The sections that are on the page now (a late or empty one is left out).
function _almSecBarFind() {
  var out = [], split = !!(window.matchMedia && window.matchMedia(ALM_SECBAR_SPLIT_MQ).matches);
  ALM_SECTIONS.forEach(function (d) {
    if (d[3] && !split) return;   // the phone's own section
    // Split, the hero is the Moon's block alone: the sky's parts are the next section's.
    var sels = split && d[0] === ALM_SECBAR_HERO ? ['#almanac-head'] : d[1];
    var els = [];
    sels.forEach(function (sel) {
      var el = document.querySelector('#almanac-content ' + sel);
      if (!el) return;
      els.push(el.closest('.almanac-section, .alm-group') || el);
    });
    if (!els.length || !els.some(function (e) { return e.offsetHeight > 0; })) return;
    out.push({ key: d[0], name: t(d[2]), els: els.filter(function (e, i) { return els.indexOf(e) === i; }) });
  });
  return out;
}
var ALM_DOC_TITLE = 'Zimi Almanac', _almPrevTitle = '';   // what the page is called while it is the Almanac (the browser's tab, a print's title, a saved PDF's name)
// The pill row is the page's own order. The top of the page (Today) has no pill: the bar shows only once it has
// scrolled away. The place's map, clock and world clocks are one section, Time ("Lump the timezone
// thing and times and map into "Time""), and the sections with a shorter pill name take it.
var ALM_PILL_NAMES = { calendar: 'alm_pill_calendar', place: 'alm_pill_time', tides: 'alm_pill_tides' };
function _almSecBarPillOrder(sections) {
  return sections.filter(function (s) { return s.key !== ALM_SECBAR_HERO; }).map(function (s) {
    return ALM_PILL_NAMES[s.key] ? { key: s.key, name: t(ALM_PILL_NAMES[s.key]), els: s.els } : s;
  });
}
function _almSecBarMarkup(sections) {
  var pills = '', items = '';
  _almSecBarPillOrder(sections).forEach(function (s) {
    var n = _almEsc(s.name);
    pills += '<button type="button" class="pill" data-sec="' + s.key + '" onclick="_almSecGo(\'' + s.key + '\')">' + n + '</button>';
    items += '<li><button type="button" data-sec="' + s.key + '" onclick="_almSecGo(\'' + s.key + '\')">' + n + '</button></li>';
  });
  var label = _almEsc(t('alm_nav_sections'));
  return '<div class="alm-secbar" id="alm-secbar" hidden>' +
    '<nav class="alm-secbar-nav" aria-label="' + label + '"><div class="pills-row" id="alm-secbar-pills">' + pills + '</div></nav>' +
    '<button type="button" class="pill alm-secbar-more" id="alm-secbar-more" aria-expanded="false" aria-controls="alm-secbar-list"' +
      ' aria-label="' + _almEsc(t('alm_nav_all')) + '" onclick="_almSecListToggle()">' + ALM_SECBAR_CHEVRON + '</button>' +
    '<ul class="alm-secbar-list" id="alm-secbar-list" aria-label="' + _almEsc(t('alm_nav_all')) + '" hidden>' + items + '</ul></div>';
}
// Build (or rebuild, when a late section arrives) the bar and its observer.
function _almSecBarInit() {
  var host = document.getElementById('alm-secbar-slot'), root = _almSecBarScroller();
  var keep = _almSecBar && _almSecBar.cur;
  _almSecBarTeardown();
  if (!host || !root || !('IntersectionObserver' in window)) return;
  var sections = _almSecBarFind();
  host.innerHTML = _almSecBarMarkup(sections);
  var st = _almSecBar = { io: null, ro: null, sections: sections, cur: keep || ALM_SECBAR_HERO, h: root.clientHeight };
  // One line, a pixel high, under the bar: crossing it wakes the sync, which names the section.
  var line = ALM_SECBAR_LINE, rest = Math.max(0, root.clientHeight - line - 1);
  st.io = new IntersectionObserver(_almSecBarSync, { root: root, rootMargin: '-' + line + 'px 0px -' + rest + 'px 0px', threshold: 0 });
  sections.forEach(function (s) { s.els.forEach(function (e) { st.io.observe(e); }); });
  // The line only reports a section crossing it: a jump from one gap between sections to another crosses none (the
  // page's top can itself sit in a gap), so a scroll asks too (the browser sends it at most once a frame, and only
  // while the page moves: a still page asks nothing).
  st.root = root;
  root.addEventListener('scroll', _almSecBarSync, { passive: true });
  // A late section (the tide) or an empty one filling in changes the set. The
  // observer already runs once per laid-out frame, so it asks for none: a
  // parked page stays without frames.
  if ('ResizeObserver' in window) {
    var keys = function (list) { return list.map(function (s) { return s.key; }).join(); };
    // The bar is rebuilt after the observer's delivery, not inside it (which changes what is being observed in the
    // same frame, reported as a loop error in the console): by a timer, since a parked page asks for no frames.
    st.ro = new ResizeObserver(function () {
      if (st.roFrame) return;
      st.roFrame = setTimeout(function () {
        st.roFrame = 0;
        if (_almSecBar === st && (root.clientHeight !== st.h || keys(_almSecBarFind()) !== keys(st.sections))) _almSecBarInit();
      });
    });
    ['#almanac-place', '#almanac-onthisday'].forEach(function (sel) {
      var el = document.querySelector('#almanac-content ' + sel);
      if (el) st.ro.observe(el);
    });
    st.ro.observe(root);   // a turned phone changes where the line sits
  }
  _almSecBarPaint();
}
// The strip stands once the header's clock has scrolled out of sight, or a section past the first is the current one.
// How far the pinned clock has come in, 0 to 1: the header's clock leaving the top of the page is the clock in the strip
// arriving (opacity, and the date's size, 22 px to 14), one motion tied to the scroll, not a swap at a line. Where motion
// is reduced it is the swap.
var ALM_PIN_REST_TOP_PX = 12;                // the header's clock top, in the page, where it starts to leave
function _almPinProgress(clock, root) {
  var gone = root.getBoundingClientRect().top + ALM_PIN_REST_TOP_PX - clock.getBoundingClientRect().top;
  var p = Math.max(0, Math.min(1, gone / Math.max(1, clock.offsetHeight)));
  return window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches ? (p >= 1 ? 1 : 0) : p;
}
function _almPinPaint() {
  var pin = document.getElementById('alm-pin'), root = _almSecBarScroller(), clock = document.querySelector('#almanac-head .alm-clock');
  if (!pin || !root || !clock) return;
  var p = _almPinProgress(clock, root);
  var bar = !!(_almSecBar && _almSecBar.cur !== ALM_SECBAR_HERO);
  var on = p > 0 || bar;
  if (pin.hidden === on) pin.hidden = !on;
  pin.classList.toggle('alm-pin-rest', _almPinAtRest());
  pin.classList.toggle('alm-pin-moment', _almPinMomentOn());
  pin.classList.toggle('alm-pin-arriving', !bar && p < 1);
  pin.style.setProperty('--alm-pin-p', p.toFixed(3));
  clock.style.opacity = p > 0 && p < 1 ? (1 - p).toFixed(3) : '';
  root.style.setProperty('--alm-pin-h', (_almSecBarLine() - 2) + 'px');   // where a section's jump lands (almanac.css)
}
function _almSecBarSync() {
  var st = _almSecBar, root = _almSecBarScroller();
  _almPinPaint();
  if (!st || !root || st.lock) return;   // a tap's scroll is on its way: the bar already names where it ends
  // The section is the last one that has begun above the line: where it ends is no matter, or a jump that lands
  // between two sections (their gap) would name none, and the bar would wait for the next scroll to appear.
  // The line sits ALM_SECBAR_SWITCH of the room under the bar below it, so a section is named once it fills most of the page.
  var bar = _almSecBarLine(), cur = ALM_SECBAR_HERO;
  var line = root.getBoundingClientRect().top + bar + Math.max(0, root.clientHeight - bar) * ALM_SECBAR_SWITCH;
  st.sections.forEach(function (s) {
    // A part not laid out (not drawn yet) reads as top 0: it has not begun.
    if (s.els.some(function (e) { var r = e.getBoundingClientRect(); return r.height > 0 && r.top <= line; })) cur = s.key;
  });
  // A pill sent the reader to a section and it still sits at the page's top edge: it keeps its name, though it is shorter than the
  // switch line (the sky, on a phone about as tall as this one) and the next section has risen above that line. Scrolled off, it is forgotten.
  var sent = st.sent && st.sections.filter(function (s) { return s.key === st.sent; })[0];
  if (sent && Math.abs(sent.els[0].getBoundingClientRect().top - root.getBoundingClientRect().top) < ALM_SECBAR_LANDED_PX) cur = st.sent;
  else st.sent = null;
  if (cur !== st.cur) { st.cur = cur; _almSecBarPaint(); }
}
// The bar's face for the current section: shown past the first, the current
// pill lit and brought to the row's start, the list's current item marked.
function _almSecBarPaint() {
  var st = _almSecBar, bar = document.getElementById('alm-secbar');
  if (!st || !bar) return;
  var show = st.cur !== ALM_SECBAR_HERO;
  if (bar.hidden === show) bar.hidden = !show;
  if (!show) _almSecListClose(false);
  _almPinPaint();
  var on = null;
  bar.querySelectorAll('[data-sec]').forEach(function (b) {
    var is = b.getAttribute('data-sec') === st.cur;
    b.classList.toggle('active', is && b.classList.contains('pill'));
    if (is) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current');
    if (is && b.classList.contains('pill')) on = b;
  });
  var row = document.getElementById('alm-secbar-pills');
  if (on && row && show) {
    // The lit pill always rests at the row's start edge, so the strip moves one way and the eye keeps one place.
    var a = on.getBoundingClientRect(), b = row.getBoundingClientRect();
    var d = getComputedStyle(row).direction === 'rtl' ? a.right - b.right : a.left - b.left;
    if (Math.abs(d) > 1) row.scrollBy({ left: d, behavior: _scrollBehavior() });
  }
}
function _almSecGo(key) {
  var st = _almSecBar, root = _almSecBarScroller();
  if (!st || !root) return;
  var s = st.sections.filter(function (x) { return x.key === key; })[0];
  if (!s) return;
  _almSecListClose(false);
  var go = function (how) {
    if (key === ALM_SECBAR_HERO) root.scrollTo({ top: 0, behavior: how });
    else s.els[0].scrollIntoView({ block: 'start', behavior: how });
  };
  _almGlide(root, function () { go('instant'); });
  go(_scrollBehavior());
  st.cur = st.sent = key;
  _almSecBarPaint();
  // Sections flying past on the way are not announced; the scroll's end (or,
  // where the browser has no scrollend, a while after) hands the bar back.
  var done = function () {
    clearTimeout(st.lockTimer);
    ['scrollend', 'touchstart', 'wheel'].forEach(function (ev) { root.removeEventListener(ev, done); });
    st.lock = false;
    _almSecBarSync();
  };
  st.lock = true;
  // A finger or wheel on the page takes it back at once.
  ['scrollend', 'touchstart', 'wheel'].forEach(function (ev) { root.addEventListener(ev, done, { passive: true }); });
  clearTimeout(st.lockTimer);
  st.lockTimer = setTimeout(done, ALM_SECBAR_LOCK_MS);
}
function _almSecListToggle() {
  var list = document.getElementById('alm-secbar-list');
  if (!list) return;
  if (list.hidden) {
    list.hidden = false;
    document.getElementById('alm-secbar-more').setAttribute('aria-expanded', 'true');
    var on = list.querySelector('[aria-current]') || list.querySelector('button');
    if (on) { on.focus({ preventScroll: true }); on.scrollIntoView({ block: 'nearest' }); }
  } else _almSecListClose(true);
}
function _almSecListClose(refocus) {
  var list = document.getElementById('alm-secbar-list'), more = document.getElementById('alm-secbar-more');
  if (!list || list.hidden) return;
  list.hidden = true;
  if (more) { more.setAttribute('aria-expanded', 'false'); if (refocus) more.focus({ preventScroll: true }); }
}
document.addEventListener('keydown', function (e) {
  if (e.key === 'Escape' && document.querySelector('#alm-secbar-list:not([hidden])')) { e.stopPropagation(); _almSecListClose(true); }
}, true);
document.addEventListener('pointerdown', function (e) {
  if (!e.target.closest || e.target.closest('.alm-secbar')) return;
  _almSecListClose(false);
});

// Tables and calculations: the almanac's back matter, for any time. Two rows
// of tiles, each opening its table or calculation over the page
// (almanac-tables.js, with almanac-reference.js's sums and their styles,
// loaded on first use: none of it is on the Almanac's first paint). The
// tiles' order is the view's tabs'.
// In the order you would reach for them cut off from the world (Eric,
// 2026-10-01: "if we were cut off what we'd actually figure out we need"):
// daylight and the water first, then the night, the year and the date, the
// navigator's tables, and last the ones that are mostly wonder.
var ALM_TB_TABLES = ['sunmoon', 'tides', 'twilight', 'phases', 'seasons', 'calendars', 'nav', 'stars', 'eclipses', 'suntime'];
// How far and which way, the right time from the Sun when the clocks have
// stopped, a day's light, measures; then the navigator's fix and the sums
// of dates.
var ALM_TB_CALCS = ['distance', 'sundial', 'sunmoonday', 'units', 'sight', 'days', 'convert', 'zones'];
// The numbers everything above is worked from ("constants rows", Eric): the
// Earth, the Sun and Moon, the bodies' facts and axes, time, the navigator's, physics, the units.
var ALM_TB_CONSTS = ['k_earth', 'k_sunmoon', 'k_bodies', 'k_poles', 'k_time', 'k_nav', 'k_physics', 'k_scene', 'k_capability', 'k_units'];
// One line drawing each, on a 24 grid, in the stroke of the Almanac's other icons.
var ALM_TB_ICONS = {
  sunmoon: '<path d="M3 18h18M7 18a5 5 0 0 1 10 0M12 6v3M5.6 9.6l2 2M18.4 9.6l-2 2"/>',
  twilight: '<path d="M3 15h18M6 19h12M7 15a5 5 0 0 1 10 0M12 3v6M9.5 6.5L12 9l2.5-2.5"/>',
  phases: '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor" stroke="none"/>',
  tides: '<path d="M3 9c2-2 4-2 6 0s4 2 6 0 4-2 6 0M3 14c2-2 4-2 6 0s4 2 6 0 4-2 6 0M3 19c2-2 4-2 6 0s4 2 6 0 4-2 6 0"/>',
  nav: '<circle cx="12" cy="12" r="9"/><path d="M12 6.5l2.2 5.5-2.2 5.5-2.2-5.5z"/>',
  stars: '<path d="M12 3.5l2.4 5.2 5.6.6-4.2 3.8 1.2 5.6L12 15.8l-5 2.9 1.2-5.6L4 9.3l5.6-.6z"/>',
  seasons: '<circle cx="12" cy="12" r="8"/><path d="M12 4v16M4 12h16"/>',
  eclipses: '<circle cx="10" cy="12" r="6"/><circle cx="14.5" cy="12" r="6" fill="currentColor" stroke="none" opacity="0.85"/>',
  calendars: '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4M8 14h2M12 14h2M8 17h2M12 17h2"/>',
  suntime: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3.5 2"/>',
  sight: '<path d="M4 20L12 4l8 16"/><path d="M6.8 14.5a7 7 0 0 0 10.4 0"/>',
  sundial: '<path d="M3 19h18M6 19l9-11v11M15 12l4-2"/>',
  convert: '<path d="M4 8h15l-3.5-3.5M20 16H5l3.5 3.5"/>',
  days: '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4M8.5 15.5h7M13 13l2.5 2.5-2.5 2.5"/>',
  zones: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.2 3 14.8 0 18M12 3c-3 3.2-3 14.8 0 18"/>',
  distance: '<circle cx="5.5" cy="17.5" r="2"/><circle cx="18.5" cy="6.5" r="2"/><path d="M7 16c2.5-5.5 5.5-8.5 9.6-9.3" stroke-dasharray="2 2.5"/>',
  units: '<rect x="2.5" y="8" width="19" height="8" rx="1.5"/><path d="M6.5 8v3M10.5 8v4.5M14.5 8v3M18.5 8v4.5"/>',
  sunmoonday: '<path d="M19.5 14.5A7.5 7.5 0 1 1 9.5 4.5a6 6 0 0 0 10 10z"/>',
  k_earth: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5v17"/><ellipse cx="12" cy="12" rx="4" ry="8.5"/>',
  k_sunmoon: '<circle cx="9" cy="12" r="5"/><circle cx="18.5" cy="8" r="2.5"/><path d="M9 4V3M9 21v-1M1.5 12h1M3.7 6.7l.8.8M3.7 17.3l.8-.8"/>',
  k_bodies: '<circle cx="8" cy="14" r="5"/><circle cx="17.5" cy="8" r="2.5"/><circle cx="18" cy="17.5" r="1.5"/>',
  k_capability: '<rect x="3" y="13" width="4" height="8"/><rect x="10" y="8" width="4" height="13"/><rect x="17" y="3" width="4" height="18"/>',
  k_poles: '<circle cx="12" cy="12" r="6"/><path d="M12 2v20M9.5 4.5L12 2l2.5 2.5"/>',
  k_time: '<path d="M7 3h10M7 21h10M8 3c0 5 8 5 8 9s-8 4-8 9M16 3c0 5-8 5-8 9s8 4 8 9"/>',
  k_nav: '<path d="M12 3v18M3 12h18"/><circle cx="12" cy="12" r="5"/>',
  k_physics: '<circle cx="12" cy="12" r="1.8" fill="currentColor" stroke="none"/><ellipse cx="12" cy="12" rx="9" ry="3.5"/><ellipse cx="12" cy="12" rx="9" ry="3.5" transform="rotate(60 12 12)"/><ellipse cx="12" cy="12" rx="9" ry="3.5" transform="rotate(-60 12 12)"/>',
  k_scene: '<path d="M7 18a4 4 0 0 1-.5-7.96A5.5 5.5 0 0 1 17 8.5 4.5 4.5 0 0 1 17.5 18z"/>',
  k_units: '<path d="M4 20L20 4M7 17l2 2M10 14l1.5 1.5M13 11l2 2M16 8l1.5 1.5"/>'
};
var ALM_PRINT_SVG = '<svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M7 9V3h10v6"/><rect x="3" y="9" width="18" height="8" rx="2"/><path d="M7 14h10v7H7z"/></svg>';
function _almTbIcon(k, px) {
  return '<svg aria-hidden="true" width="' + px + '" height="' + px + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">' + ALM_TB_ICONS[k] + '</svg>';
}
function _almTilesRow(key, ids) {
  return '<h3 class="alm-tiles-h" id="alm-tiles-' + key + '">' + _almEsc(t('tb_' + key)) + '</h3>' +
    '<div class="alm-tiles" role="list" aria-labelledby="alm-tiles-' + key + '">' + ids.map(function (k) {
      return '<button type="button" role="listitem" class="alm-tile" data-tb="' + k + '" onclick="_almRefOpen(\'' + k + '\')">' +
        '<span class="alm-tile-icon">' + _almTbIcon(k, 22) + '</span>' +
        '<span class="alm-tile-name">' + _almEsc(t('tb_' + k)) + '</span>' +
        '<span class="alm-tile-sub">' + _almEsc(t('tb_' + k + '_sub')) + '</span></button>';
    }).join('') + '</div>';
}
// The subjects in the page's order, as the row of chips above the tiles.
var ALM_TB_SUBJECT_ORDER = ['sky', 'calendars', 'time', 'tides', 'stars', 'sun', 'eclipses', 'seasons'];
function _almSubjectChipsHtml() {
  return '<div class="pills-row alm-subject-chips" id="alm-subject-chips" role="group" aria-label="' + _almEsc(t('alm_subject_chips')) + '">' +
    [''].concat(ALM_TB_SUBJECT_ORDER).map(function (s) {
      return '<button type="button" class="pill' + (s ? '' : ' active') + '" data-subj="' + s + '" aria-pressed="' + (s ? 'false' : 'true') + '"' +
        ' onclick="_almSubjectChip(\'' + s + '\')">' + _almEsc(s ? t('alm_subj_' + s) : t('all')) + '</button>';
    }).join('') + '</div>';
}
// Everything the chips show, as one document: copied as Markdown, shared,
// or printed (Save as PDF is in the print dialog). Three icons at the
// title's right, the same three at each table's own (almanac-tables.js):
// Copy, Share where there is a share sheet, Print.
var ALM_COPY_SVG = '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5.5A1.5 1.5 0 0 0 14.5 4h-9A1.5 1.5 0 0 0 4 5.5v9A1.5 1.5 0 0 0 5.5 16H8"/></svg>';
var ALM_SHARE_SVG = '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12"/><path d="M7.5 7.5L12 3l4.5 4.5"/><path d="M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"/></svg>';
var ALM_DOC_ACTIONS = [['copy', ALM_COPY_SVG, 'tb_book_copy'], ['share', ALM_SHARE_SVG, 'reader_share'], ['print', ALM_PRINT_SVG, 'tb_book_print']];
// An icon button: its words are its name and its tooltip.
function _almIconBtn(attrs, label, svg) {
  var l = _almEsc(label);
  return '<button type="button" class="alm-doc-btn" ' + attrs + ' aria-label="' + l + '" title="' + l + '">' + svg + '</button>';
}
// The three, each marked data-<attr>="copy|share|print"; onclick, when
// given, is called with the action.
function _almDocActionsHtml(attr, onclick) {
  return ALM_DOC_ACTIONS.filter(function (a) { return a[0] !== 'share' || navigator.share; }).map(function (a) {
    return _almIconBtn('data-' + attr + '="' + a[0] + '"' + (onclick ? ' onclick="' + onclick + '(\'' + a[0] + '\')"' : ''), t(a[2]), a[1]);
  }).join('');
}
function _almTablesHtml() {
  _almSubject = null;   // a fresh page shows every tile
  return _almGroupOpen('tables', '<span class="alm-book-bar" role="group" aria-label="' + _almEsc(t('tb_book_label')) + '">' +
    _almDocActionsHtml('alm-book', '_almBook') + '</span>') + _almSubjectChipsHtml() +
    _almTilesRow('tables', ALM_TB_TABLES) + _almTilesRow('calcs', ALM_TB_CALCS) + _almTilesRow('consts', ALM_TB_CONSTS) + '</section>';
}

// Each section's own tables, calculations and constants ("pull up all
// relevant tables calculations and constants for each thing in the
// almanac", Eric): the chips above the tiles filter all three rows to one
// subject ("use our slider row things for showing all filters", Eric,
// 2026-10-03). They replaced the table icon each section ended with ("maybe
// just remove the table icons now that the filter pills are clear", Eric,
// 2026-10-03). Which tiles a subject has is this one table.
var ALM_TB_SUBJECTS = {
  sky: ['sunmoon', 'twilight', 'phases', 'stars', 'sunmoonday', 'k_sunmoon', 'k_nav'],
  calendars: ['calendars', 'phases', 'seasons', 'days', 'convert', 'k_time'],
  time: ['suntime', 'sundial', 'zones', 'distance', 'k_time', 'k_earth'],
  tides: ['tides', 'phases', 'k_earth', 'k_sunmoon'],
  stars: ['stars', 'nav', 'sight', 'k_nav', 'k_time'],
  sun: ['sunmoon', 'twilight', 'suntime', 'sundial', 'sight', 'sunmoonday', 'k_sunmoon', 'k_nav'],
  eclipses: ['eclipses', 'phases', 'k_sunmoon'],
  seasons: ['seasons', 'sunmoon', 'twilight', 'k_time', 'k_earth']
};
var _almSubject = null;   // the subject chosen, or null for All
// Only the subject's tiles, each row with none of them hidden; its chip lit.
function _almSubjectFilter(s) {
  var group = document.getElementById('alm-group-tables');
  if (!group) return;
  var ids = s ? ALM_TB_SUBJECTS[s] : null;
  group.querySelectorAll('.alm-tile').forEach(function (b) { b.hidden = !!ids && ids.indexOf(b.getAttribute('data-tb')) < 0; });
  group.querySelectorAll('.alm-tiles').forEach(function (row) {
    var none = !row.querySelector('.alm-tile:not([hidden])');
    row.hidden = none;
    if (row.previousElementSibling) row.previousElementSibling.hidden = none;
  });
  group.querySelectorAll('#alm-subject-chips [data-subj]').forEach(function (c) {
    var on = c.getAttribute('data-subj') === (s || '');
    c.classList.toggle('active', on);
    c.setAttribute('aria-pressed', on ? 'true' : 'false');
    if (on) _almChipIntoView(c);
  });
}
// A chip scrolled into its own row, never the page.
function _almChipIntoView(c) {
  var row = c.parentNode, l = c.offsetLeft - row.offsetLeft, r = l + c.offsetWidth;
  if (l < row.scrollLeft) row.scrollLeft = l;
  else if (r > row.scrollLeft + row.clientWidth) row.scrollLeft = r - row.clientWidth;
}
// A chip: that subject (or All), staying here.
function _almSubjectChip(s) {
  _almSubject = ALM_TB_SUBJECTS[s] ? s : null;
  _almSubjectFilter(_almSubject);
}
// app.js asks on Back: the tables view (almanac-tables.js) takes it first.
function _almTablesPop(e) {
  return typeof _tbHistoryPop === 'function' && _tbHistoryPop(e);
}
var _almRefLoading = false;
var _ALM_REF_LOAD_TIMEOUT_MS = 15000, _ALM_REF_POLL_MS = 50;
var _almRefCss = false;
function _almRefOpen(name) {
  _almRefReady(function () { window.AlmanacRef.open(name); });
}
// The whole book of the tiles shown (the chips' subject, or All): copied,
// shared or printed (almanac-tables.js).
function _almBook(action) {
  var ids = [].map.call(document.querySelectorAll('#alm-group-tables .alm-tile:not([hidden])'), function (b) { return b.getAttribute('data-tb'); });
  if (!ids.length) return;
  var showing = _almSubject ? t('alm_subj_' + _almSubject) : t('all');
  _almRefReady(function () { window.AlmanacRef.book(action, ids, showing); });
}
// The tables' files, loaded on first use, then fn.
function _almRefReady(fn) {
  // The sheets also need the Earth view's Sun and Moon (almanac-earth.js),
  // which loads once the page is shown and quiet, or here, at the first need.
  function ready() { return _almRefCss && window.AlmanacRef && typeof _aeSun === 'function'; }
  if (ready()) return fn();
  if (_almRefLoading) return;
  _almRefLoading = true;
  _almWarmEarth();
  var failed = false;
  if (!window.AlmanacRef) {
    (typeof _ALMANAC_REF_ASSETS !== 'undefined' ? _ALMANAC_REF_ASSETS : []).forEach(function (src) {
      var el;
      if (/\.css(\?|$)/.test(src)) { el = document.createElement('link'); el.rel = 'stylesheet'; el.href = src; el.onload = function () { _almRefCss = true; }; }
      else { el = document.createElement('script'); el.src = src; el.async = false; }
      el.onerror = function () { failed = true; };
      document.head.appendChild(el);
    });
  }
  var waited = 0;
  (function poll() {
    if (typeof AE_MINOR_JS !== 'undefined') _aeLoadJs(AE_MINOR_JS);   // the far moons and dwarfs, for the Bodies pages (almanac-minor.js)
    if (ready()) { _almRefLoading = false; fn(); return; }
    waited += _ALM_REF_POLL_MS;
    if (failed || waited > _ALM_REF_LOAD_TIMEOUT_MS) { _almRefLoading = false; _showToast(t('almanac_unavailable_offline')); return; }
    setTimeout(poll, _ALM_REF_POLL_MS);
  })();
}

// ── Sections that arrive after the first paint ──
// The tide section (almanac-tides.js and its stylesheet, plus its stations
// from the server) and the inscriptions (fetched) are drawn after the page.
// Neither may move what someone is reading:
//   - the tide section holds the height it had last time on this device for
//     the same place, width and language (a fair guess the first time), so
//     content below it is already where it will be;
//   - while either is arriving, any change of its height with something of
//     the page showing below it is taken out of the scroll (_almKeepStill):
//     nobody is reading a section that is not there yet, so what is under
//     the reader's finger stays there. The browser's own scroll
//     anchoring is off for the Almanac (almanac.css) so the two never add up.
// After arrival, only a section wholly above the view is compensated: a
// station list opening under the reader's own tap grows where they look.
var _ALM_PLACE_H_KEY = 'zimi_almanac_place_h';
var _ALM_PLACE_H_MAX = 24;                             // remembered heights kept
// Before any is remembered. The tide is drawn at one height on a phone and
// on a wide screen; measure it again when the tide section changes.
var _ALM_PLACE_GUESS_PX = { tide: 530, empty: 170 };

// The late sections being watched, and whether any is still arriving.
var _almLate = [];
function _almLateArriving() {
  _almLate = _almLate.filter(function (e) { return e.isConnected; });
  return _almLate.some(function (e) { return e._almArriving; });
}
function _almKeepStill(el) {
  if (!el || el._almStill || typeof ResizeObserver === 'undefined') return;
  var scroller = document.getElementById('almanac-content');
  // Where the reader was before this frame's layout: a section that shrinks
  // at the page's end has the browser pull the scroll up first (it cannot
  // stay past the end), and compensating from there would count it twice.
  if (scroller && !scroller._almTop) {
    scroller._almTop = { v: scroller.scrollTop };
    scroller.addEventListener('scroll', function () {
      // A scroll that lands at the very end on the way up is the browser's pull, not the reader: they cannot scroll
      // up onto the end. Chromium on Linux delivers it before the observer below, which would count the pull twice.
      var end = scroller.scrollHeight - scroller.clientHeight;
      if (scroller.scrollTop < scroller._almTop.v && scroller.scrollTop >= end - 1) return;
      scroller._almTop.v = scroller.scrollTop;
    }, { passive: true });
  }
  // Measured now, not at the observer's first call: on a busy first load that
  // call can come after the section has already arrived.
  var last = el.offsetHeight;
  el._almArriving = true;
  _almLate.push(el);
  el._almStill = new ResizeObserver(function () {
    // A page drawn again (new links, a new language) replaces the element.
    if (!el.isConnected) { el._almStill.disconnect(); return; }
    var h = el.offsetHeight, delta = h - last;
    last = h;
    if (!delta || !scroller) return;
    // On the way somewhere (the status bar's tap to the top, a section's pill): a write here would stop the glide.
    if (scroller._almGlide) return;
    // Coming back to a place kept from before (_reopenAlmanacFromLink): the
    // kept offset already has this section at its final height.
    if (scroller._almRestoreTo != null) { scroller.scrollTop = scroller._almTop.v = scroller._almRestoreTo; return; }
    var view = scroller.getBoundingClientRect(), r = el.getBoundingClientRect();
    var oldBottom = r.top + h - delta;
    var line = el._almArriving ? view.bottom : view.top;
    if (oldBottom > line) return;
    // Pulled up by at most what was lost: that was the browser, not the reader.
    var base = scroller.scrollTop, pulled = scroller._almTop.v - base;
    if (delta < 0 && pulled > 0 && pulled <= -delta + 1) base = scroller._almTop.v;
    scroller.scrollTop = scroller._almTop.v = base + delta;
  });
  el._almStill.observe(el);
}
// A smooth scroll the page itself started: the late sections let it run (_almKeepStill) until it ends, or a finger or
// wheel takes the page back. `land`, when given, is called at a glide's own end: what grew above the way while it
// ran was not made up, so it puts the reader where the glide was going.
var ALM_GLIDE_MAX_MS = 1500;
function _almGlide(root, land) {
  if (!root) return;
  var done = function (e) {
    clearTimeout(root._almGlideTimer);
    ['scrollend', 'touchstart', 'wheel'].forEach(function (ev) { root.removeEventListener(ev, done); });
    root._almGlide = false;
    if (land && !root._almGlideTaken && !(e && (e.type === 'touchstart' || e.type === 'wheel'))) land();
    if (root._almTop) root._almTop.v = root.scrollTop;
  };
  clearTimeout(root._almGlideTimer);
  root._almGlide = true;
  root._almGlideTaken = false;
  // A key that scrolls (PageDown, an arrow, Space) is the reader taking the page back too, though the glide still ends
  // on its own scrollend: it is not landed then.
  if (!root._almGlideKeys) {
    root._almGlideKeys = true;
    root.addEventListener('keydown', function () { if (root._almGlide) root._almGlideTaken = true; });
  }
  ['scrollend', 'touchstart', 'wheel'].forEach(function (ev) { root.addEventListener(ev, done, { passive: true }); });
  root._almGlideTimer = setTimeout(done, ALM_GLIDE_MAX_MS);
}
function _almArrived(el) {
  if (!el) return;
  // Arrived once it has been laid out and the fonts its text asked for have
  // come (scripts like Devanagari or Hebrew load on first use and reflow it).
  var done = function () { requestAnimationFrame(function _almArrivedLanded() { el._almArriving = false; }); };
  requestAnimationFrame(function _almArrivedLaidOut() {
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(done, done);
    else done();
  });
}

function _almPlaceHKey(host) {
  var loc = _getLocation();
  return (loc.stored ? loc.lat.toFixed(2) + ',' + loc.lon.toFixed(2) : '-') + '|' +
    Math.round(host.clientWidth) + '|' + ((typeof _currentLang !== 'undefined' && _currentLang) || 'en');
}
function _almPlaceHeights() {
  try { return JSON.parse(localStorage.getItem(_ALM_PLACE_H_KEY)) || {}; } catch (e) { return {}; }
}
function _almPlaceReserve(host) {
  var known = _almPlaceHeights()[_almPlaceHKey(host)];
  var guess = _getLocation().stored ? _ALM_PLACE_GUESS_PX.tide : _ALM_PLACE_GUESS_PX.empty;
  // Nothing drawn here last time (no station near the place) is remembered as 0, so the next visit keeps no space.
  host.style.minHeight = (known != null ? known : guess) + 'px';
}
// Called by almanac-tides.js each time it has drawn its answer: remember the
// height for next time, and let the section be its own height from now on.
function _almPlaceDrawn() {
  var host = document.getElementById('almanac-place');
  if (!host) return;
  host.style.minHeight = '';
  var h = host.offsetHeight;
  // Zero is an answer too (no tide here), but only from a host that is laid out: a hidden Almanac measures nothing.
  if (host.getClientRects().length) {
    var all = _almPlaceHeights(), k = _almPlaceHKey(host);
    delete all[k];
    all[k] = h;
    var keys = Object.keys(all);
    while (keys.length > _ALM_PLACE_H_MAX) delete all[keys.shift()];
    try { localStorage.setItem(_ALM_PLACE_H_KEY, JSON.stringify(all)); } catch (e) {}
    _almCoastRemember(_getLocation(), h > 0);
  }
  _almArrived(host);
  _almSeaGiveUp();
}

// The module loads once the Almanac has painted, in idle time, so it is in
// place before anyone scrolls to it; nothing of it is on the first paint. The
// URLs are app.js's, so they carry the server's content version.
var _almPlaceLoaded = false;
var _ALM_PLACE_IDLE_TIMEOUT_MS = 1500;
// A place the page has been to, and drew a tide section for, is a coast: the sky's sea is in its first picture, so its
// tides load with the page, not after it, and the first picture waits for them (the veil: _almSeaWaiting). A place with
// no station remembered as none, or not been to, loads them later as before; then the sea may come in after the page.
var _almSeaPending = false;
function _almSeaWaiting() { return _almSeaPending && _almRevealing; }
var _ALM_COAST_KEY = 'zimi_almanac_coast', _ALM_COAST_MAX = 24;   // places, and whether a tide station was near each
function _almCoastKey(loc) { return loc.lat.toFixed(2) + ',' + loc.lon.toFixed(2); }
function _almCoasts() {
  try { return JSON.parse(localStorage.getItem(_ALM_COAST_KEY)) || {}; } catch (e) { return {}; }
}
function _almCoastRemember(loc, coast) {
  if (!loc.stored) return;
  var all = _almCoasts(), k = _almCoastKey(loc);
  delete all[k];
  all[k] = coast ? 1 : 0;
  var keys = Object.keys(all);
  while (keys.length > _ALM_COAST_MAX) delete all[keys.shift()];
  try { localStorage.setItem(_ALM_COAST_KEY, JSON.stringify(all)); } catch (e) {}
}
function _almPlaceKnownCoast() {
  var loc = _getLocation();
  return loc.stored && _almCoasts()[_almCoastKey(loc)] === 1;
}
function _almPlaceStartLoad(host) {
  if (_almPlaceLoaded || (typeof _almanacOpen !== 'undefined' && !_almanacOpen)) return;
  _almPlaceLoaded = true;
  var pending = 2;
  var done = function() { if (--pending === 0 && typeof _atRender === 'function') _atRender(); };
  var css = document.createElement('link');
  css.rel = 'stylesheet';
  css.href = _ALM_TIDES_CSS;
  css.onload = css.onerror = done;
  document.head.appendChild(css);
  var js = document.createElement('script');
  js.src = _ALM_TIDES_JS;
  js.onload = done;
  js.onerror = function() { _almPlaceLoaded = false; host.style.minHeight = ''; _almSeaGiveUp(); };
  document.head.appendChild(js);
}
// The sea will not be waited for any more (its answer came, or cannot): the first picture may be shown.
function _almSeaGiveUp() {
  if (!_almSeaPending) return;
  _almSeaPending = false;
  if (typeof _skyMaybeSettle === 'function') _skyMaybeSettle();
}
var _almPlaceEarly = false;   // this draw's place was set going with the page (_almPlaceWatch has nothing to start)
function _almPlaceWatch() {
  var host = document.getElementById('almanac-place');
  if (!host) return;
  _almKeepStill(document.getElementById('almanac-rosetta'));
  if (_almPlaceEarly) { _almPlaceEarly = false; return; }
  if (typeof _atRender === 'function') { _almKeepStill(host); _atRender(); return; }
  // Watched before the space is kept: a reader already below (a slow phone, the module still on its way) keeps their
  // place while the space opens above them, and again when the tide (or nothing, #140) replaces it.
  _almKeepStill(host);
  _almPlaceReserve(host);
  if (_almPlaceLoaded) return;   // on its way: it draws when it lands
  whenQuiet(function() { _almPlaceStartLoad(host); }, { key: 'alm-place', priority: QUIET_PRI_LOAD, maxWaitMs: _ALM_PLACE_IDLE_TIMEOUT_MS });
}

// The sky's colour for the focused hour, on the canvas before the sky module has drawn a pixel (almanac-sky.js).
function _almSkyPreStyle(loc) {
  if (typeof _skyPreBackground !== 'function' || !loc) return '';
  var alt = _sunPosition(typeof _almFocusInstant === 'function' ? _almFocusInstant() : new Date(), loc.lat, loc.lon).altitude;
  return ' style="--sky-pre:' + _skyPreBackground(alt).replace(/"/g, '&quot;') + '"';
}
function _renderAlmanacContent() {
  var now = _almFocusInstant();
  var m = _moonPhase(now);

  var html = '<div class="almanac-inner">' + _almSecBarHostHtml();

  html += '<div id="almanac-head">' + _almClockHtml('head') + '<div id="alm-head-body">' + _almHeadHtml(now) + '</div></div>';
  _almPrevFocusTime = now.getTime();   // seed the hero-moon sweep's start
  _almHeroLiveStart();
  // The 3D view's files come once the page is shown and the person is quiet (_almLoadEarth); the view itself is made
  // ready only when the Moon is touched or the view opened.
  _almEarthLater();
  // The Milky Way's picture, for a night the clock is moved to (it is only fetched and decoded; the GPU gets it when a sky needs it).
  _almWhenSettled(function () { if (typeof _sgPrefetch === 'function') _sgPrefetch(true); });

  // The order 1.12 had, and Eric's way of reading it (2026-10-02): the Moon with its numbers, then the
  // live sky directly above the month like a wall calendar flipped open (Eric, 2026-10-18: nothing between
  // the sky and the calendar, ever), then the place (the map, its clocks, its tide), the solar system,
  // tonight's planets and the star chart, the year's figures, deep time. What the sky says about the hour
  // (the facts a person acts on, in the Moon's own grid; the ask for a place; its caption) belongs to the
  // Moon's block above it, the caption last, directly over the picture it describes (Eric, 2026-10-18). Its clock is the page's (the time machine); almanac-sky.js.
  html += '<div class="alm-sky-info">' +
    '<div id="almanac-sky-invite">' + (_getLocation().stored ? '' : _almSkyInviteHtml()) + '</div>' +
    '<div id="almanac-sky-cap" class="alm-sky-cap"></div>' +
    '</div>';
  html += '<div class="almanac-sky-wrap">' +
    '<canvas id="almanac-sky-canvas" data-red aria-describedby="almanac-sky-desc" role="img" tabindex="0"' + _almSkyPreStyle(_getLocation()) + '></canvas>' +
    '<div class="alm-sky-bar">' +
    '<button type="button" class="alm-sky-stand" onclick="_osStandHere()" aria-label="' + escAttr(t('alm_launch_on_ground')) + '" title="' + escAttr(t('alm_launch_on_ground')) + '">' + ALM_STAND_SVG + '</button>' +
    '<button type="button" class="alm-sky-look" onclick="openAlmanacLook()" aria-label="' + escAttr(t('look_title')) + '" title="' + escAttr(t('look_title')) + '">' + ALM_LOOK_SVG + '</button>' +
    '</div>' +
    '<button type="button" class="alm-sky-gear" id="almanac-sky-gear" onclick="_skyToggleSettings()" aria-expanded="false" aria-controls="almanac-sky-set" aria-label="' + escAttr(t('alm_sky_set')) + '" title="' + escAttr(t('alm_sky_set')) + '">' + ALM_GEAR_SVG + '</button>' +
    '<div id="almanac-sky-set" class="alm-sky-set" role="group" aria-label="' + escAttr(t('alm_sky_set')) + '" hidden></div>' +
    '<div id="almanac-sky-tip" class="alm-sky-tip" hidden></div>' +
    // Inline styles duplicate .sr-only so a stale cached app.css can never
    // expose this text visually (issue #25).
    '<div id="almanac-sky-desc" class="sr-only" style="position:absolute;width:1px;height:1px;margin:-1px;padding:0;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0"></div>' +
    '</div>';
  html += '<div id="almanac-calendar"></div>';

  // The place: the map, the way to choose it, its clocks, its tide
  // (almanac-tides.js, loaded after the first paint), the Sun's year there.
  html += '<div id="almanac-sunmap"></div>';
  html += '<div id="almanac-place"></div>';
  // On this day — curated space & science milestones (only rendered when today has some)
  html += '<div id="almanac-onthisday"></div>';

  // The solar system (almanac-orrery.js).
  html += '<div class="almanac-section">';
  html += '<div class="almanac-section-title">' + _lterm('solar_system', t('alm_solar_system')) + '</div>';
  html += '<div class="almanac-orrery-wrap"><canvas id="almanac-orrery"></canvas></div>';
  html += '<div id="orrery-hint" class="orrery-hint" hidden></div>';
  // Transit slider — appears when a rocket is in flight (aligned with main controls)
  html += '<div id="orrery-transit-wrap" class="orrery-transit-wrap">';
  html += '<span class="orrery-transit-end">' + t('alm_transit') + '</span>';
  html += '<input id="orrery-transit-slider" type="range" min="0" max="1000" value="0" class="orrery-slider" style="flex:1" oninput="_orreryTransitSlider(this.value)" />';
  html += '<span id="orrery-transit-label" class="orrery-transit-label"></span>';
  html += '</div>';
  // Missions panel — inline with controls
  html += '<div id="orrery-missions" class="orrery-missions" style="display:none"></div>';
  // The ride: distance and delay home, and the twin paradox (almanac-orrery.js)
  html += '<div id="orrery-ride" class="orrery-ride" style="display:none"></div>';
  // Voyager detail card — appears on click
  html += '<div id="voyager-card" style="display:none"></div>';
  html += '</div>';
  html += _almSec(t('alm_tonights_sky'), '<div id="almanac-tonight"></div>');
  // Star chart — a circular planisphere of the sky above the chosen location
  // now: drag it to stand elsewhere on Earth, tap a body to identify it.
  html += _almSec(t('alm_star_chart'),
    '<div class="alm-starchart-wrap"><canvas id="almanac-starchart" onclick="_starChartClick(event)"></canvas></div>' +
    '<div id="alm-sc-info" class="alm-sc-info"></div>' +
    '<div id="almanac-starchart-caption" class="alm-starchart-caption"></div>');
  // The Analemma — the Sun's yearly figure-8 (equation of time × declination)
  html += _almSec(_lterm('analemma', t('alm_analemma')),
    '<div class="alm-analemma-wrap"><canvas id="almanac-analemma"></canvas></div>' +
    '<div id="almanac-analemma-caption" class="alm-analemma-caption"></div>');
  html += _almSec(_lterm('meteor_shower', t('alm_meteor_showers')), '<div id="almanac-meteors"></div>');
  html += _almSec(t('alm_celestial_events'), '<div id="almanac-events"></div>');
  html += _almSec(t('alm_astro_data'), '<div id="almanac-astro"></div>');
  html += _almSec(t('alm_deep_time'), '<div id="almanac-deeptime"></div>');
  html += _almSec(t('alm_messages_across_time'), '<div id="almanac-rosetta"></div>');
  // Any time: the tables and the sums, the almanac's back matter.
  html += _almTablesHtml();
  html += _almAboutDataHtml();


  // Footer
  // Zimi's footer, the line Home ends on, under the footer's own sentence (zimifooter.js, one definition for Home, the Almanac
  // and the Games). In Zimi it says the version; in the ZIM read in Kiwix or a browser, the build's year (zimibuild.js).
  html += '<div class="alm-footer">' + t('alm_footer') + '</div>' + _almFooter();

  html += '</div>';
  var anchor = _almRedrawAnchor();
  document.getElementById('almanac-content').innerHTML = html;

  _renderAlmanacCalendar(now);
  // The clock is on screen from the first frame: its words and slider are written now.
  _almClockPaint(now);
  // The place's section keeps the height it will draw at from the first frame: its panel is drawn later, and nothing
  // under it may move when it lands.
  var placeHost = document.getElementById('almanac-place');
  if (placeHost) _almPlaceReserve(placeHost);
  _almPlaceEarly = false;
  _almSeaPending = false;
  if (placeHost && _almRevealing && !anchor && _almPlaceKnownCoast()) {
    _almSeaPending = _almPlaceEarly = true;
    _almKeepStill(placeHost);
    if (typeof _atRender === 'function') _atRender(); else _almPlaceStartLoad(placeHost);
  }
  // The sky's cards (in the Moon's grid) and its caption fill in when the page sky starts, a quiet slice later: a
  // reader already scrolled past them stays where they are. Here from the first frame, so one looking at them is not moved.
  // After every write above: the first height read lays the whole page out, and it does so once, not once per write.
  [document.getElementById('almanac-head'), document.querySelector('#almanac-content .alm-sky-info')].forEach(function (el) {
    _almKeepStill(el);
    if (el) el._almArriving = false;
  });
  // The live sky is the second thing on the page, after the Moon: it starts with the page being shown, not after the
  // panels below it (it was the ninth of ten, and the gradient it left stood in its place for seconds). A first open
  // lets the head be shown first: the sky's sums and first paint (the GPU's, seconds on a phone) are the frame after.
  var startSky = function () { _almSafePanel(function () { _loadSunData(_almFocus || now); }, null); };
  if (_almRevealing) _almAfterShown(startSky); else startSky();
  // Everything under the calendar is drawn after the Moon, the sky and the month have been painted: the first
  // open is the hero in front of the person, not the whole page computed first (Eric, 2026-10-30: "tapping
  // almanac app opens so slow feels broken"; the panels were 40% of the open's main-thread time). A page drawn
  // again over itself keeps its reader's place (anchor) and so draws whole, at once.
  // Each panel reads the focus when it runs: a day picked on the calendar before it is drawn is the one it shows (the
  // world clocks and today's highlights are today's whatever the focus).
  var at = function () { return _almFocus || now; };
  var panels = [
    function () { _renderSunMap(at(), true); },
    function () { _initTzClock(now); },
    function () { _renderOnThisDay(at()); _renderTonightSky(at()); },
    function () { _renderStarChart(at()); },
    function () { _renderAnalemma(at()); _renderAstroPanel(at()); },
    function () { var f = at(); _renderMeteorShowers(f, f === now ? m : _moonPhase(f)); _renderCelestialEvents(f); },
    function () { _renderDeepTime(at()); _renderRosettaStone(at()); },
    function () {
      _orreryStartState();
      _initOrrery();
      // The orrery opens spinning as scenery so planets visibly orbit on load (still, where motion is reduced)
      _orreryLastFrame = performance.now();
      _orreryAnimate();
      if (!_almLowPower()) _almWarmEarth();   // the orrery's way into the 3D view (its glow, the Earth's tap) needs the view's file: drawn now, wanted soon
    },
    function () { _startTzClock(); _cacheAlmanacHighlights(now, m); },
    function () { _almPlaceWatch(); _almSecBarInit(); _almRedrawRestore(anchor); _almPanelsReady = true; }
  ];
  _almPanelsReady = false;
  // Drawn whole here: panels still queued by the draw before are the old page's, so they are called off.
  if (anchor) { ++_almAfterPaintToken; panels.forEach(function (p) { p(); }); }
  else _almAfterPaint(panels);
}

// The panels run after the browser has painted what is already drawn, one to a task, each when the person is not
// touching the screen (app.js whenQuiet), unless the Almanac was closed or drawn again meanwhile: the newer draw is
// the one that counts. A panel that has waited ALM_PANEL_MAX_WAIT_MS is drawn anyway (a finger that is up).
var ALM_PANEL_MAX_WAIT_MS = 900;
var _almPanelsReady = false;   // every panel under the calendar is drawn (the last slice has run)
var _almAfterPaintToken = 0;
// fn once the page is shown AND has had ALM_PANELS_SETTLE_MS to itself (the first seconds are the person's: the Moon,
// the sky and the month answer a touch at once), or sooner when a hand has taken the page (scrolled it). cancelled():
// true drops it (the Almanac was closed or drawn again meanwhile).
function _almWhenSettled(fn, cancelled) {
  var sc = document.getElementById('almanac-content'), started = false, timer = 0;
  var go = function () {
    if (started) return;
    started = true;
    clearTimeout(timer);
    if (sc) sc.removeEventListener('scroll', go);
    if (!_almanacOpen || (cancelled && cancelled())) return;
    fn();
  };
  _almWhenShown(function () {
    // A page drawn long after it was shown (a language changed) has no window left to keep.
    // A page come back to at a scroll (the address's s) has no settle window: the panels are what it is scrolling to.
    var wait = _almShownAt && !_almScrollWanted ? Math.max(0, ALM_PANELS_SETTLE_MS - (performance.now() - _almShownAt)) : 0;
    if (!wait) { go(); return; }
    if (sc) sc.addEventListener('scroll', go, { passive: true });
    timer = setTimeout(go, wait);
  });
}
// The panels start when the page has settled (_almWhenSettled).
function _almAfterPaint(steps) {
  var token = ++_almAfterPaintToken;
  _almWhenSettled(function () {
    steps.forEach(function (fn, i) {
      whenQuiet(function () { if (token === _almAfterPaintToken && _almanacOpen) fn(); },
        { key: 'alm-panel:' + i, priority: QUIET_PRI_PANELS, maxWaitMs: ALM_PANEL_MAX_WAIT_MS });
    });
  }, function () { return token !== _almAfterPaintToken; });
}

// The page drawn again over itself (its deep-links arriving, a new language)
// keeps the reader where they were: the section across the middle of the view
// lands at the same place on screen, and the old height is held for a moment
// so panels that fill in a little later cannot pull the scroll up.
function _almRedrawAnchor() {
  var sc = document.getElementById('almanac-content');
  var inner = sc && sc.querySelector('.almanac-inner');
  if (!inner || !sc.scrollTop) return null;
  var mid = sc.getBoundingClientRect().top + sc.clientHeight / 2;
  for (var i = 0; i < inner.children.length; i++) {
    var r = inner.children[i].getBoundingClientRect();
    if (r.bottom > mid) return { i: i, top: r.top, h: inner.offsetHeight };
  }
  return null;
}
function _almRedrawRestore(a) {
  var sc = document.getElementById('almanac-content');
  var inner = sc && sc.querySelector('.almanac-inner');
  if (!a || !inner) return;
  inner.style.minHeight = a.h + 'px';
  var k = inner.children[a.i];
  if (k) sc.scrollTop += k.getBoundingClientRect().top - a.top;
  requestAnimationFrame(function () { requestAnimationFrame(function () { inner.style.minHeight = ''; }); });
}

// Cache computed almanac highlights for the Today discover card.
// Next time _todayTeaser() runs (in index.html), it picks up this richer data.
function _cacheAlmanacHighlights(now, moon) {
  try {
    var highlights = [];
    var y = now.getFullYear(), mm = now.getMonth(), dd = now.getDate();
    // Meteor showers — next peak within 10 days
    for (var si = 0; si < _METEOR_SHOWERS.length; si++) {
      var s = _METEOR_SHOWERS[si];
      var peak = new Date(y, s.peak[0]-1, s.peak[1]);
      if (peak < now) peak = new Date(y+1, s.peak[0]-1, s.peak[1]);
      var days = Math.ceil((peak - now) / MS_PER_DAY);
      if (days <= 10) highlights.push({ type: 'meteor', name: _showerName(s), days: days, zhr: s.zhr, priority: days === 0 ? 0 : days });
    }
    // Eclipses — check rendered eclipse elements for upcoming dates
    var eclipseEl = document.getElementById('almanac-events');
    if (eclipseEl) {
      var eclRows = eclipseEl.querySelectorAll('.almanac-eclipse-type');
      for (var ei = 0; ei < Math.min(3, eclRows.length); ei++) {
        var untilEl = eclRows[ei].closest('.almanac-eclipse-row');
        if (untilEl) {
          var untilSpan = untilEl.querySelector('.almanac-eclipse-until');
          highlights.push({ type: 'eclipse', name: eclRows[ei].textContent, until: untilSpan ? untilSpan.textContent : '', priority: 5 + ei });
        }
      }
    }
    // Calendar events today. The calendar renders day cells as .alm-day with
    // the number in .alm-num and each holiday/event as .alm-ev (the "+N" more
    // marker is .alm-ev-more — skip it). Older selectors here (.cal-day etc.)
    // matched nothing, so today's holiday never reached the Today card.
    var calEvents = document.querySelectorAll('#almanac-calendar .alm-ev:not(.alm-ev-more)');
    var todayEvents = [];
    calEvents.forEach(function(ev) {
      var dayCell = ev.closest('.alm-day');
      if (dayCell) {
        var dayNum = parseInt(dayCell.querySelector('.alm-num')?.textContent, 10);
        if (dayNum === dd) todayEvents.push(ev.textContent.trim());
      }
    });
    if (todayEvents.length > 0) highlights.push({ type: 'holiday', name: todayEvents[0], days: 0, priority: -1 });
    // Sort by priority (lower = more interesting)
    highlights.sort(function(a, b) { return a.priority - b.priority; });
    // Cache top 3
    var today = now.toISOString().substring(0, 10);
    localStorage.setItem('zimi_almanac_highlights', JSON.stringify({ date: today, items: highlights.slice(0, 3) }));
  } catch(e) { /* non-critical */ }
}

// ── Moon rendering ──

// The hero disc at a given instant: its phase, libration and turn, from the
// canonical _moonView in app.js — the ONE derivation the hero, the sky-scene
// moon, the Today discover card and the 3D view share. Only a place someone
// chose turns it to their own sky; with none, the place the time zone stands
// for does (_getLocation, known) and the disc says whose sky it is
// (_heroMoonOrientNote). Only a zone the table lacks leaves it celestial
// north up, which it then says.
function _heroMoonView(date, loc) {
  return loc.known ? _moonView(date, loc.lat, loc.lon) : _moonView(date, null, null);
}
function _heroMoonTiltDeg(date, loc) { return _heroMoonView(date, loc).tilt; }
// "As seen from Denver" for a place that was guessed from the time zone, else '' (a chosen place is not said).
function _almMoonSeenFromText(loc) {
  if (loc.stored || !loc.known) return '';
  var city = loc.name ? loc.name.split(',')[0].trim() : (typeof _skyZoneCity === 'function' ? _skyZoneCity() : '');
  return city ? t('alm_moon_seen_from', { place: city }) : t('alm_moon_seen_from_zone');
}
function _heroMoonOrientNote(loc) {
  if (!loc.known) return '<div class="almanac-moon-orient">' + _almEsc(t('alm_moon_north_up')) + '</div>';
  var said = _almMoonSeenFromText(loc);
  return said ? '<button type="button" class="almanac-moon-orient almanac-moon-orient-set" title="' + _almEsc(t('alm_place_find')) + '" onclick="_almPlaceFind()">' + _almEsc(said) + '</button>' : '';
}

// ── Hero moon time-travel sweep ──
// When the focus jumps, the big hero disc doesn't cut to the new phase: a live
// <canvas> overlay draws the moon at successive REAL instants between the two
// times, so the terminator sweeps its true path and the disc rotates from the
// old tilt to the new one -- as if a camera stayed on it. Driven by the sky's
// frame loop (via _heroMoonTick; the sweep starts it), so there is no second loop. The
// overlay's opaque disc fully covers the crisp resting <img> beneath it, which
// already shows the destination phase; on completion the overlay is removed and
// that img is revealed with no visible seam. Reduced motion snaps (caller +
// CSS guard). Position never changes -- the hero is centred -- so only phase
// and tilt animate.
var _HERO_MOON_ANIM_SIZE = 256;   // sprite pixels while moving (device px, dpr included)
// Motion sprites are capped at 256 real pixels: _moonSpriteCanvas multiplies
// its size argument by devicePixelRatio, and a fast throw shades a new sprite
// whenever the phase moves 1% or the libration a degree. The map is read back
// once (_moonMapData), so a sprite is just the shading loop. The resting <img>
// still renders at full 200px x dpr; only frames in motion use this.
function _heroMoonAnimGenSize() {
  return _HERO_MOON_ANIM_SIZE / (window.devicePixelRatio || 1);
}
var _HERO_MOON_MIN_SPAN_MS = 1000;// jumps under this (e.g. a location refresh) just snap
var _heroMoonAnim = null;         // active discrete-jump descriptor, or null
var _heroMoonOverlay = null;      // the overlay <canvas>, or null

function _moonEaseInOut(p) {
  return p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
}

// The overlay canvas laid over the current hero moon (created lazily, reused).
// Backing store is the motion sprite size — the sprite blits 1:1 and CSS
// scales the element to the 200px disc; rotation is a compositor transform.
function _heroMoonEnsureOverlay(hero) {
  if (_heroMoonOverlay && _heroMoonOverlay.isConnected) return _heroMoonOverlay;
  var cv = document.createElement('canvas');
  cv.className = 'almanac-moon-anim';
  cv.setAttribute('aria-hidden', 'true');
  cv.width = _HERO_MOON_ANIM_SIZE;
  cv.height = _HERO_MOON_ANIM_SIZE;
  hero.appendChild(cv);
  _heroMoonOverlay = cv;
  return cv;
}

function _heroMoonRemoveOverlay() {
  if (_heroMoonOverlay && _heroMoonOverlay.parentNode) {
    _heroMoonOverlay.parentNode.removeChild(_heroMoonOverlay);
  }
  _heroMoonOverlay = null;
}

// Draw the moon into the overlay. The canvas repaints only when the sprite's
// key changes (a 1% phase or 1 degree libration step, a few times a second at
// travel speed); the per-frame tilt is a CSS transform on the element, which
// the compositor rotates without touching a pixel. The old version cleared +
// rotated + drawImage'd the full 200px x dpr backing every frame — ~4.3ms/frame
// in WebKit even with a warm sprite cache, a quarter of the whole frame budget.
function _heroMoonDrawCanvas(cv, view, tiltDeg) {
  var size = _heroMoonAnimGenSize();
  var key = _moonSpriteKey(view, size);
  if (cv._moonBucket !== key) {
    cv._moonBucket = key;
    var ctx = cv.getContext('2d');
    var W = cv.width;
    ctx.clearRect(0, 0, W, W);
    ctx.drawImage(_moonSpriteCanvas(view, size), 0, 0, W, W);
  }
  // Compose with the stylesheet's translateX(-50%) centring (.almanac-moon-anim).
  cv.style.transform = 'translateX(-50%) rotate(' + tiltDeg.toFixed(2) + 'deg)';
}

// Begin a hero sweep from fromTime to toTime (focus instants, ms). Called right
// after _almHeadHtml has rebuilt the header to the destination phase/tilt.
function _almHeroMoonSweep(head, fromTime, toTime, loc) {
  if (Math.abs(toTime - fromTime) < _HERO_MOON_MIN_SPAN_MS) return; // no real jump
  var hero = head.querySelector('.almanac-hero');
  if (!hero || !hero.querySelector('.almanac-moon')) return;
  _heroMoonEnsureOverlay(hero);
  _heroMoonAnim = {
    fromTime: fromTime, toTime: toTime,
    fromTilt: _heroMoonTiltDeg(new Date(fromTime), loc),
    toTilt: _heroMoonTiltDeg(new Date(toTime), loc),
    start: performance.now(),
    dur: _moonAnimDurMs(fromTime, toTime)
  };
  _skyKick();   // the sky's frame loop carries the sweep (_heroMoonTick)
}

// ── Hero moon during live travel ──
// The disc is drawn from the SAME _moonPhase result the readout cards are
// written from, in the same call, so it cannot show a crescent while the
// illumination beside it reads 94% — which is what happened while this hung off
// the sky loop's own rAF: that branch only ran for the lever (never for wheel
// or arrow-key steps) and only while a sky canvas happened to be alive.
// The sprite key rounds to 1% of phase and a degree of libration, so most
// frames hit the sprite cache; a new one is a 256px re-shade.
var _heroMoonTravelOn = false;

function _heroMoonTravelDraw(focus, m) {
  var heroEl = document.querySelector('#almanac-head .almanac-hero');
  if (!heroEl || !heroEl.querySelector('.almanac-moon')) return;
  _heroMoonAnim = null;              // a live scrub supersedes any settle sweep
  _heroMoonTravelOn = true;
  var view = _heroMoonView(focus, _getLocation());
  _heroMoonDrawCanvas(_heroMoonEnsureOverlay(heroEl), view, view.tilt);
}

// End travel and drop the overlay, revealing the resting <img> beneath.
function _heroMoonTravelEnd() {
  _heroMoonTravelOn = false;
  if (_heroMoonOverlay) _heroMoonRemoveOverlay();
}

// Per-frame hook, called from the sky rAF, for the discrete settle sweep only.
// Live travel draws itself (above) rather than waiting on this loop.
function _heroMoonTick(ts) {
  if (_heroMoonAnim) {
    var a = _heroMoonAnim, cv = _heroMoonOverlay;
    if (!cv || !cv.isConnected) { _heroMoonAnim = null; return; }
    var p = (ts - a.start) / a.dur;
    if (p >= 1) {
      // Removing the overlay reveals the resting <img>, which the header
      // rebuild already rendered at the destination phase and full resolution.
      // (A final full-res canvas draw here was never composited — the removal
      // lands in the same tick — so it was pure waste.)
      _heroMoonRemoveOverlay();
      _heroMoonAnim = null;
      return;
    }
    var e = _moonEaseInOut(p);
    var tilt = a.fromTilt + _angleDelta(a.fromTilt, a.toTilt) * e;
    _heroMoonDrawCanvas(cv, _moonAnimViewAt(a.fromTime, a.toTime, e), tilt);
    return;
  }
  // Not sweeping and not travelling: reveal the resting img.
  if (!_heroMoonTravelOn && _heroMoonOverlay) _heroMoonRemoveOverlay();
}

// Almanac hero moon — delegates to _renderMoonHTML (defined in app.js)
// Adds the almanac-specific glow wrapper
function _renderAlmanacMoon(m, view) {
  var illumFrac = m.illumination / 100;
  var glowOpacity = (illumFrac * 0.15 + 0.02).toFixed(2);
  return '<div class="almanac-moon-glow" style="background:radial-gradient(circle, rgba(232,224,208,' + glowOpacity + ') 0%, transparent 65%)"></div>' +
    '<div class="almanac-moon-open" role="button" tabindex="0" ontouchmove="_almMoonTouchMove(event)" aria-label="' + _almEsc(t('alm_moon_open_3d')) + '" title="' + _almEsc(t('alm_moon_open_3d')) + '">' +
    _renderMoonHTML(view, 'almanac-moon') + '</div>';
}

// ── The hero is the 3D Moon ──
// The disc is a picture of the 3D view's Moon, seen from the Earth (one
// clock, one ephemeris, one shading model). A tap, Enter or Space, or the
// start of a drag lifts it into the 3D view (almanac-earth.js _aeHandIn):
// the view's first frame stands exactly where the disc was, the drag turns
// it, and the view opens around it. Touch keeps the page's vertical scroll
// (touch-action: pan-y): a sideways drag or a tap lifts the Moon, an upward
// swipe scrolls the page. Pointing at the disc or touching it gets the view
// ready if the page has not yet (it does once idle).
var ALM_MOON_DRAG_SLOP_PX = 6;
var _almMoonPress = null;   // { id, x, y, lx, ly, lifted }
function _almMoonTarget(e) {
  return e.target && e.target.closest ? e.target.closest('#almanac-head .almanac-moon-open') : null;
}
function _almMoonPrepare() {
  var go = function () { _aePrepare(true); _aeMoonNext(); };
  if (typeof _aePrepare === 'function') go();
  else _almLoadEarth().then(function () { if (_almanacOpen && typeof _aePrepare === 'function') go(); }, function () {});
}
// The 3D view's file loads once the page is shown and quiet, or at a touch on the Moon (_almLoadEarth): a lift asked
// for before it is in is kept, not dropped, and made the moment it is (a drag on a Moon just painted did nothing at all).
var ALM_LIFT_WAIT_MS = 100, ALM_LIFT_WAIT_TRIES = 100;
function _almMoonLift() {
  var lift = function () { window.openAlmanacEarth({ target: 'moon', fromHero: true }); };
  if (typeof window.openAlmanacEarth === 'function') { lift(); return; }
  _almWarmEarth();
  var tries = 0, timer = setInterval(function () {
    if (typeof window.openAlmanacEarth === 'function') { clearInterval(timer); if (_almanacOpen) lift(); }
    else if (++tries >= ALM_LIFT_WAIT_TRIES || !_almanacOpen) clearInterval(timer);
  }, ALM_LIFT_WAIT_MS);
}
document.addEventListener('pointerover', function (e) { if (_almMoonTarget(e)) _almMoonPrepare(); });
document.addEventListener('focusin', function (e) { if (_almMoonTarget(e)) _almMoonPrepare(); });
document.addEventListener('pointerdown', function (e) {
  var el = _almMoonTarget(e);
  if (!el || (e.button != null && e.button !== 0)) return;
  _almMoonPrepare();
  _almMoonPress = { id: e.pointerId, x: e.clientX, y: e.clientY, lx: e.clientX, ly: e.clientY, lifted: false };
  if (el.setPointerCapture && e.pointerId != null) { try { el.setPointerCapture(e.pointerId); } catch (err) {} }
});
document.addEventListener('pointermove', function (e) {
  var p = _almMoonPress;
  if (!p || e.pointerId !== p.id) return;
  if (!p.lifted && Math.hypot(e.clientX - p.x, e.clientY - p.y) > ALM_MOON_DRAG_SLOP_PX) {
    // A finger that sets off mostly up or down is scrolling the page.
    if (e.pointerType === 'touch' && Math.abs(e.clientY - p.y) > Math.abs(e.clientX - p.x)) {
      _almMoonPress = null;
      return;
    }
    p.lifted = true;
    _almMoonLift();
  }
  if (p.adopted) return;   // the 3D canvas has the drag now, and turns by it
  if (p.lifted) {
    // Before the 3D view's file is in, the drag so far is kept, and handed over with the first move after it is.
    p.bx = (p.bx || 0) + e.clientX - p.lx; p.by = (p.by || 0) + e.clientY - p.ly;
    if (typeof _aeHandDrag === 'function') { _aeHandDrag(p.bx, p.by); p.bx = p.by = 0; }
  }
  p.lx = e.clientX; p.ly = e.clientY;
  // As soon as the view is up, the drag is handed to it whole: the same
  // pointer, captured by the 3D canvas, so the finger never has to lift.
  if (p.lifted && typeof _aeAdoptPointer === 'function') p.adopted = _aeAdoptPointer(e.pointerId, e.clientX, e.clientY);
});
document.addEventListener('pointerup', function (e) {
  var p = _almMoonPress;
  if (!p || e.pointerId !== p.id) return;
  _almMoonPress = null;
  if (!p.lifted) _almMoonLift();
});
// Once lifted, the finger is turning the Moon, however it wanders: the page
// must not take the rest of the gesture for a scroll (which would end the
// pointer stream, and the turn with it). An attribute handler on the disc,
// so it is not passive, and it fires even if the disc is drawn again
// meanwhile (a touch's events stay with the node it began on).
function _almMoonTouchMove(e) {
  if (_almMoonPress && _almMoonPress.lifted && e.cancelable) e.preventDefault();
}
// The disc is a picture, and a picture dragged is a file being dragged: not here.
document.addEventListener('dragstart', function (e) { if (_almMoonTarget(e)) e.preventDefault(); });
// The browser took the gesture (a vertical swipe: the page scrolls).
document.addEventListener('pointercancel', function (e) {
  if (_almMoonPress && e.pointerId === _almMoonPress.id) _almMoonPress = null;
});
document.addEventListener('keydown', function (e) {
  if (!_almMoonTarget(e) || (e.key !== 'Enter' && e.key !== ' ')) return;
  e.preventDefault();
  _almMoonLift();
});

// ── The hero, alive ──
// Live, the hero is now, and now moves: the terminator creeps, and with a
// place chosen the disc turns with the sky (the parallactic angle, up to
// ~15 degrees an hour near the meridian), while the clock and the cards
// under it count on. A timer at each minute's turn, not a frame loop: it
// redraws only what changed by what the eye can tell (a new sprite at 1% of
// phase or a degree of libration, a tenth of a degree of turn), and sleeps
// while the tab is hidden, the 3D view covers the page, or the clock is set
// away from now.
var ALM_MINUTE_MS = 60000;
var _almHeroLiveTimer = 0;
function _almHeroLiveStart() {
  clearTimeout(_almHeroLiveTimer);
  _almHeroLiveTimer = setTimeout(_almHeroLiveTick, ALM_MINUTE_MS - Date.now() % ALM_MINUTE_MS);
}
function _almHeroLiveStop() { clearTimeout(_almHeroLiveTimer); _almHeroLiveTimer = 0; }
function _almHeroLiveTick() {
  _almHeroLiveTimer = 0;
  if (!_almanacOpen) return;
  var covered = typeof _aeIsOpen !== 'undefined' && _aeIsOpen;
  if (!document.hidden && !_almFocus) {
    // Covered by the 3D view, the hero sleeps but the view's own clock pill does not: it read the minute it was painted at
    // and stood there until a tap ("the top time doesn't update when realtime ... a few mins behind").
    if (covered) _almClockPaint(); else _almHeroLiveUpdate(new Date());
  }
  _almHeroLiveStart();
}
function _almHeroLiveUpdate(now) {
  var img = document.querySelector('#almanac-head .almanac-moon-sprite');
  if (!img || _heroMoonOverlay) return;
  var view = _heroMoonView(now, _getLocation());
  _setMoonSprite(img, view);
  var turn = view.tilt ? 'rotate(' + view.tilt.toFixed(1) + 'deg)' : '';
  if (img.parentNode.style.transform !== turn) img.parentNode.style.transform = turn;
  _almScrubClock(now);
  _almLiveHeadCards(now);
}

// The next instant after fromDate that the Moon's phase reaches target (0.5 =
// full, 0 = new), found hourly then bisected; null within 45 days.
function _nextPhaseCrossing(fromDate, target) {
  var t = fromDate.getTime();
  // Signed distance past the target, wrapped to [-0.5, 0.5): a crossing goes from below zero to zero or more.
  var past = function (ms) { var d = _moonPhase(new Date(ms)).phase - target; return d - Math.floor(d + 0.5); };
  var prev = past(t);
  for (var h = 1; h <= 45 * 24; h++) {
    var tt = t + h * 3600000;
    var delta = past(tt);
    if (prev < 0 && delta >= 0 && delta < 0.25) {
      var lo = tt - 3600000, hi = tt;
      for (var b = 0; b < 22; b++) {
        var mid = (lo + hi) / 2;
        if (past(mid) < 0) lo = mid; else hi = mid;
      }
      return new Date(hi);
    }
    prev = delta;
  }
  return null;
}
// Next full moon after fromDate, with its distance and whether it's a
// "supermoon" (full within ~90% of perigee ≈ ≤ 361,500 km).
function _nextFullMoon(fromDate) {
  var fm = _nextPhaseCrossing(fromDate, 0.5);
  if (!fm) return null;
  var d = _moonDistance(fm);
  return { date: fm, distance: d, isSuper: d <= 361500 };
}
function _nextNewMoon(fromDate) { return _nextPhaseCrossing(fromDate, 0); }

// Small inline-SVG moon at a given phase (0=new .. 0.5=full .. 1=new).
// Drawn as the lit limb arc + the terminator half-ellipse: crescent when
// <50% lit, gibbous when >50%. Waxing = lit on the right (N. hemisphere view).
function _moonGlyphSVG(phase, px) {
  var r = 10, cx = 12, cy = 12;
  var frac = (1 - Math.cos(2 * Math.PI * phase)) / 2;
  var tw = Math.abs(Math.cos(2 * Math.PI * phase)) * r; // terminator half-width
  var waxing = phase < 0.5;
  // Lit limb: right semicircle when waxing, left when waning.
  var limbSweep = waxing ? 1 : 0;
  // Terminator sweep: crescent curves toward the lit limb, gibbous bulges past.
  var termSweep = (frac <= 0.5) ? (waxing ? 0 : 1) : (waxing ? 1 : 0);
  var lit = 'M ' + cx + ' ' + (cy - r) +
    ' A ' + r + ' ' + r + ' 0 0 ' + limbSweep + ' ' + cx + ' ' + (cy + r) +
    ' A ' + tw.toFixed(2) + ' ' + r + ' 0 0 ' + termSweep + ' ' + cx + ' ' + (cy - r) + ' Z';
  return '<svg class="cal-moon" viewBox="0 0 24 24" width="' + px + '" height="' + px + '" aria-hidden="true">' +
    '<circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="#161821"/>' +
    (frac > 0.005 ? '<path d="' + lit + '" fill="#ede8d6"/>' : '') +
    '<circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="none" stroke="#454956" stroke-width="0.75"/></svg>';
}

function _moonDistance(date) {
  // Meeus Ch. 47 distance (km), leading periodic terms. The old code used
  // cos(2·M') for the 2nd term where Meeus has cos(2D − M'), and dropped
  // the cos(2D) and cos(2M') terms — that compressed perigee/apogee by
  // ~7000 km, so supermoons read too far. Uses elongation D, sun anomaly
  // M and moon anomaly M' / arg-of-latitude F.
  var JD = _dateToJD(date.getTime());
  var T = _jdToJulianCentury(JD);
  var D  = ((297.8501921 + 445267.1114034 * T) % 360) * DEG_TO_RAD;
  var M  = ((357.5291092 + 35999.0502909 * T) % 360) * DEG_TO_RAD;
  var Mp = ((134.9633964 + 477198.8675055 * T) % 360) * DEG_TO_RAD;
  var F  = ((93.2720950 + 483202.0175233 * T) % 360) * DEG_TO_RAD;
  return 385000.56
    - 20905.355 * Math.cos(Mp)
    - 3699.111  * Math.cos(2 * D - Mp)
    - 2955.968  * Math.cos(2 * D)
    - 569.925   * Math.cos(2 * Mp)
    + 246.158   * Math.cos(2 * D - 2 * Mp)
    - 204.586   * Math.cos(2 * D - M)
    - 170.733   * Math.cos(2 * D + Mp)
    - 152.138   * Math.cos(2 * D - M - Mp)
    - 129.620   * Math.cos(M - Mp)
    + 108.743   * Math.cos(D)
    + 104.755   * Math.cos(M + Mp)
    + 48.888    * Math.cos(M)
    - 3.149     * Math.cos(2 * F);
}

// ── Orrery: JPL Keplerian elements (J2000 epoch) ──


// ── Voyager probes — hyperbolic escape trajectories ──
// The interstellar probes — escaping the Sun almost radially along a fixed
// ecliptic direction (physically correct far from the Sun), so a fixed
// longitude + a distance growing linearly with time is the right model.
// Distances/velocities are 2026-epoch, ecliptic longitudes JPL-Horizons-grade.
var _VOYAGERS = [
  { name: 'Voyager 1', label: 'V1', launch: Date.UTC(1977, 8, 5), refEpoch: Date.UTC(2026, 0, 1), refDist: 167.0, vel: 3.57, lon: 260.5 },
  { name: 'Voyager 2', label: 'V2', launch: Date.UTC(1977, 7, 20), refEpoch: Date.UTC(2026, 0, 1), refDist: 141.4, vel: 3.21, lon: 296.2 },
  { name: 'Pioneer 10', label: 'P10', launch: Date.UTC(1972, 2, 3), refEpoch: Date.UTC(2026, 0, 1), refDist: 139.9, vel: 2.49, lon: 72 },
  { name: 'Pioneer 11', label: 'P11', launch: Date.UTC(1973, 3, 6), refEpoch: Date.UTC(2026, 0, 1), refDist: 117.5, vel: 2.34, lon: 277 },
  { name: 'New Horizons', label: 'NH', launch: Date.UTC(2006, 0, 19), refEpoch: Date.UTC(2026, 0, 1), refDist: 63.3, vel: 2.85, lon: 285 }
];
var _voyagerPositions = []; // [{name, x, y, r, dist, idx}] in CSS pixels

function _voyagerDist(v, simTime) {
  var yearsFromRef = (simTime - v.refEpoch) / (365.25 * MS_PER_DAY);
  return Math.max(0, v.refDist + v.vel * yearsFromRef);
}

// Reference distances for the "deep space" view (AU).
var _HELIO_TERMINATION_AU = 94;   // termination shock (V1 crossed 2004)
var _HELIOPAUSE_AU = 120;         // interstellar boundary (V1 crossed 2012)
var _KUIPER_INNER_AU = 30, _KUIPER_OUTER_AU = 50;

// Deep-space radial map: AU → fraction of the canvas half-width, log-scaled so
// the planets cluster near the centre and the probes get room out near the rim
// (where their year-on-year crawl is finally visible). Normal view keeps the
// linear-ish planet map; this only applies when deep space is toggled on.
function _orrDeepRadius(au) {
  return 0.47 * Math.log(1 + au / 0.3) / Math.log(1 + 200 / 0.3);
}

// Kepler's equation M = E - e sin E (radians), the one solver for planets, moons, dwarfs and comets. Newton's method from E = pi,
// mirrored so M is in (0, pi]: the function is convex there, so every step comes down on the root from the right and never
// overshoots, however close e is to 1 (a start at E = M stalls or diverges above e ~ 0.7). Returns E in [0, 2 pi).
function _solveKepler(M, e) {
  var tau = 2 * Math.PI, KEPLER_MAX_STEPS = 60, KEPLER_TOLERANCE = 1e-13;   // (in here: the tests lift this function out by name)
  M = ((M % tau) + tau) % tau;
  var mirror = M > Math.PI;
  if (mirror) M = tau - M;
  var E = Math.PI;
  for (var i = 0; i < KEPLER_MAX_STEPS; i++) {
    var d = (E - e * Math.sin(E) - M) / (1 - e * Math.cos(E));
    E -= d;
    if (Math.abs(d) < KEPLER_TOLERANCE) break;
  }
  return mirror ? tau - E : E;
}





// ── Orrery time controls & rocket easter egg ──



// The solar system's one squeeze: the orrery's radii (_orrDeepRadius, a log map that leaves room for the probes), the
// share of the drawing's half-width a distance from the Sun is drawn at. The 3D view's planets, belt, probes and minimap
// stand at the same shares of the way out (almanac-earth.js scales it so the Earth is where it is), so a body is in the
// same place in the orrery and in the Planets view.
function _solarSqueeze(au) { return _orrDeepRadius(au); }

// ── Transit speed profile ──
// Rockets use an adaptive 3-phase speed profile:
//   Departure (first 5%) → smooth ramp up → Cruise (middle 90%) → smooth ramp down → Approach (last 5%)
// Speeds scale to transit duration so every launch feels ~12 seconds regardless of planet.


// ── Voyager detail card ──

var _SAGAN_QUOTES = [
  { text: 'Look again at that dot. That\u2019s here. That\u2019s home. That\u2019s us.', src: 'Pale Blue Dot' },
  { text: 'Every saint and sinner in the history of our species lived there \u2014 on a mote of dust suspended in a sunbeam.', src: 'Pale Blue Dot' },
  { text: 'The Earth is a very small stage in a vast cosmic arena.', src: 'Pale Blue Dot' },
  { text: 'For small creatures such as we, the vastness is bearable only through love.', src: 'Contact' },
  { text: 'Somewhere, something incredible is waiting to be known.', src: 'Cosmos' },
  { text: 'We are a way for the cosmos to know itself.', src: 'Cosmos' },
  { text: 'The nitrogen in our DNA, the calcium in our teeth, the iron in our blood, the carbon in our apple pies were made in the interiors of collapsing stars. We are made of starstuff.', src: 'Cosmos' },
  { text: 'If you wish to make an apple pie from scratch, you must first invent the universe.', src: 'Cosmos' },
  { text: 'Extinction is the rule. Survival is the exception.', src: 'The Varieties of Scientific Experience' },
  { text: 'We are like butterflies who flutter for a day and think it is forever.', src: 'Cosmos' },
  { text: 'The cosmos is within us. We are made of star-stuff. We are a way for the universe to know itself.', src: 'Cosmos' },
  { text: 'Science is not only compatible with spirituality; it is a profound source of spirituality.', src: 'The Demon-Haunted World' }
];

var _voyagerCardIdx = -1;
var _voyagerCardQuote = null;

function _showVoyagerCard(idx) {
  _voyagerCardIdx = idx;
  _voyagerCardQuote = _SAGAN_QUOTES[Math.floor(Math.random() * _SAGAN_QUOTES.length)];
  _updateVoyagerCard();
}

function _updateVoyagerCard() {
  if (_voyagerCardIdx < 0) return;
  var el = document.getElementById('voyager-card');
  if (!el) return;
  var v = _VOYAGERS[_voyagerCardIdx];
  var simTime = _orrerySimTime();
  var dist = _voyagerDist(v, simTime);
  var yearsInSpace = ((simTime - v.launch) / (365.25 * MS_PER_DAY));
  var speed = v.vel * AU_KM / SECONDS_PER_JULIAN_YEAR;
  var sig = _signalDelay(dist);

  var html = '<div class="voyager-card-inner">';
  html += '<div class="voyager-card-header">';
  html += '<span class="voyager-card-name">' + v.name + '</span>';
  html += _almDismissX(true);
  html += '</div>';
  html += '<div class="voyager-card-stats">';
  html += '<div class="voyager-stat"><span class="voyager-stat-val">' + _orrNum(dist, null, 1) + ' AU</span><span class="voyager-stat-lbl">' + t('alm_from_sun') + '</span></div>';
  html += '<div class="voyager-stat"><span class="voyager-stat-val">' + _orrNum(speed, null, 1) + ' km/s</span><span class="voyager-stat-lbl">' + t('alm_velocity') + '</span></div>';
  html += '<div class="voyager-stat"><span class="voyager-stat-val">' + _fmtDuration(sig.h, sig.m) + '</span><span class="voyager-stat-lbl">' + t('alm_signal_delay') + '</span></div>';
  html += '<div class="voyager-stat"><span class="voyager-stat-val">' + _orrNum(yearsInSpace, null, 1) + '</span><span class="voyager-stat-lbl">' + t('alm_years_in_space') + '</span></div>';
  html += '</div>';
  var q = _voyagerCardQuote;
  html += '<div class="voyager-card-quote">\u201c' + q.text + '\u201d<br><span style="color:var(--text3)">\u2014 Carl Sagan, ' + q.src + '</span></div>';
  html += '<button class="voyager-record-btn" onclick="_scrollToGoldenRecord()">' + t('alm_view_golden_record') + '</button>';
  html += '</div>';
  el.innerHTML = html;
  el.style.display = 'block';
}

function _hideVoyagerCard() {
  _voyagerCardIdx = -1;
  var el = document.getElementById('voyager-card');
  if (el) { el.style.display = 'none'; el.innerHTML = ''; }
}

// ── Putting an overlay away ──
// Every Almanac overlay (the orrery's tip, a probe's card, the Earth view's
// settings) is registered once by its element's id with the function that
// hides it. One pair of listeners then closes any that is showing when a
// press lands outside it (`inside(target)` names more places that count as
// inside: the canvas that raises the tip, the button that toggles a panel)
// or Escape is pressed; and _almDismissX() is the × a phone gets (a 44px
// target round a small glyph, shown for a coarse pointer by CSS; `always`
// for a card that has no other way out).
var _almDismissables = {};
var _almDismissBound = false;
function _almDismissable(id, hide, inside, returnId) {
  _almDismissables[id] = { hide: hide, inside: inside || null, returnId: returnId || null };
  if (_almDismissBound) return;
  _almDismissBound = true;
  document.addEventListener('pointerdown', function (e) {
    _almDismissShown(function (el, d) { return !el.contains(e.target) && !(d.inside && d.inside(e.target)); });
  }, true);
  // The Escape that puts an overlay away is that overlay's alone: it must not
  // also close the Almanac behind it.
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && _almDismissShown(function () { return true; }, true)) { e.preventDefault(); e.stopPropagation(); }
  }, true);
  document.addEventListener('click', function (e) {
    var x = e.target && e.target.closest && e.target.closest('[data-alm-dismiss]');
    // The x, a press or a key: the opener has the focus back, as with Escape.
    if (x) _almDismissShown(function (el) { return el.contains(x); }, true);
  });
}
function _almDismissShown(wanted, restoreFocus) {
  var n = 0;
  for (var id in _almDismissables) {
    var el = document.getElementById(id), d = _almDismissables[id];
    if (el && el.getClientRects().length && wanted(el, d)) {
      // Escape from inside the overlay: focus goes back to what opened it, not to a hidden panel.
      var held = restoreFocus && d.returnId && el.contains(document.activeElement);
      d.hide(); n++;
      var back = held && document.getElementById(d.returnId);
      if (back) back.focus({ preventScroll: true });
    }
  }
  return n;
}
function _almDismissX(always) {
  return '<button type="button" class="alm-dismiss-x' + (always ? ' alm-dismiss-always' : '') +
    '" data-alm-dismiss aria-label="' + _almEsc(t('alm_tm_close')) + '">\u00d7</button>';
}
_almDismissable('voyager-card', _hideVoyagerCard);



// ── Color helpers ──

function _parseHex(hex) {
  return [parseInt(hex.slice(1,3), 16), parseInt(hex.slice(3,5), 16), parseInt(hex.slice(5,7), 16)];
}

function _hexToRgba(hex, alpha) {
  var c = _parseHex(hex);
  return 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + alpha + ')';
}

function _lighten(hex, amount) {
  var c = _parseHex(hex);
  return 'rgb(' + Math.min(255, c[0] + amount) + ',' + Math.min(255, c[1] + amount) + ',' + Math.min(255, c[2] + amount) + ')';
}

function _darken(hex, amount) {
  var c = _parseHex(hex);
  return 'rgb(' + Math.max(0, c[0] - amount) + ',' + Math.max(0, c[1] - amount) + ',' + Math.max(0, c[2] - amount) + ')';
}

// ── Astro data panel ──

// Compute upcoming eclipses using Meeus's lunation-based algorithm (Ch. 54)
// Works for any date — no hardcoded lists needed
function _computeEclipses(fromDate, count) {
  var JD0 = _dateToJD(fromDate.getTime());
  // Find approximate lunation number (new moon count since J2000)
  var k0 = Math.floor((JD0 - 2451550.1) / 29.530588853);
  var results = [];
  // Check both new moons (solar) and full moons (lunar) for ~100 lunations
  for (var dk = 0; dk < 100 && results.length < count; dk++) {
    for (var half = 0; half < 2; half++) {
      var k = k0 + dk + half * 0.5; // integer=new moon, +0.5=full moon
      var isSolar = (half === 0);
      var T = k / 1236.85;
      var T2 = T * T, T3 = T2 * T, T4 = T3 * T;
      // Mean phase JDE
      var JDE = 2451550.09766 + 29.530588861 * k + 0.00015437 * T2 - 0.000000150 * T3 + 0.00000000073 * T4;
      // Sun's mean anomaly
      var M = (2.5534 + 29.10535670 * k - 0.0000014 * T2 - 0.00000011 * T3) % 360;
      // Moon's mean anomaly
      var Mp = (201.5643 + 385.81693528 * k + 0.0107582 * T2 + 0.00001238 * T3 - 0.000000058 * T4) % 360;
      // Moon's argument of latitude
      var F = (160.7108 + 390.67050284 * k - 0.0016118 * T2 - 0.00000227 * T3 + 0.000000011 * T4) % 360;
      // Longitude of ascending node
      var O = (124.7746 - 1.56375588 * k + 0.0020672 * T2 + 0.00000215 * T3) % 360;
      var Frad = F * DEG_TO_RAD;
      var sinF = Math.sin(Frad);
      // Eclipse condition: |sin(F)| < 0.36 (rough filter)
      if (Math.abs(sinF) > 0.36) continue;
      var Mrad = M * DEG_TO_RAD, Mprad = Mp * DEG_TO_RAD, Orad = O * DEG_TO_RAD;
      var F1 = F - 0.02665 * Math.sin(Orad);
      var F1rad = F1 * DEG_TO_RAD;
      var A1 = (299.77 + 0.107408 * k - 0.009173 * T2) * DEG_TO_RAD;
      // Compute gamma (distance of shadow axis from Earth center)
      var P = 0.2070 * Math.sin(Mrad) + 0.0024 * Math.sin(2 * Mrad)
            - 0.0392 * Math.sin(Mprad) + 0.0116 * Math.sin(2 * Mprad)
            - 0.0073 * Math.sin(Mrad + Mprad) + 0.0067 * Math.sin(Mprad - Mrad)
            + 0.0118 * Math.sin(2 * F1rad);
      var Q = 5.2207 - 0.0048 * Math.cos(Mrad) + 0.0020 * Math.cos(2 * Mrad)
            - 0.3299 * Math.cos(Mprad) + 0.0041 * Math.cos(Mrad + Mprad);
      // gamma = least distance of the shadow axis from Earth's center, in
      // Earth radii (Meeus Ch. 54). The old code dropped P and Q entirely
      // and used |sin F|, so gamma came out ~5x too small: every lunar
      // eclipse read "total", grazing solars lost their "partial" label, and
      // near-miss syzygies (real |gamma|>1.54) slipped through as phantom
      // eclipses (~1/year). Use the actual P·cosF1 + Q·sinF1 formula.
      var W2 = Math.abs(Math.cos(F1rad));
      var gam = Math.abs((P * Math.cos(F1rad) + Q * Math.sin(F1rad)) * (1 - 0.0048 * W2));
      // u: the radius of the Moon's umbral cone (solar) or the widening of
      // Earth's shadow (lunar) at the fundamental plane, in Earth radii.
      var u = 0.0059 + 0.0046 * Math.cos(Mrad) - 0.0182 * Math.cos(Mprad) + 0.0004 * Math.cos(2 * Mprad) - 0.0005 * Math.cos(Mrad + Mprad);
      // Must be within eclipse range. For the Moon that is the edge of the
      // penumbra, 1.5573 + u (Meeus 54): the old 1.0944 is near the umbra's
      // edge, and dropped every shallow penumbral (2027 Jul 18, Aug 17).
      if (isSolar && gam > 1.5433 + u) continue;
      if (!isSolar && gam > 1.5573 + u) continue;
      // Compute JDE corrections for the eclipse
      var dJDE;
      if (isSolar) {
        dJDE = -0.4075 * Math.sin(Mprad) + 0.1721 * Math.sin(Mrad)
             + 0.0161 * Math.sin(2 * Mprad) - 0.0097 * Math.sin(2 * F1rad)
             + 0.0073 * Math.sin(Mprad - Mrad) - 0.0050 * Math.sin(Mprad + Mrad)
             - 0.0023 * Math.sin(Mprad - 2 * F1rad) + 0.0021 * Math.sin(2 * Mrad)
             + 0.0012 * Math.sin(Mprad + 2 * F1rad) + 0.0006 * Math.sin(2 * Mprad + Mrad)
             - 0.0004 * Math.sin(3 * Mprad) - 0.0003 * Math.sin(Mrad + 2 * F1rad)
             + 0.0003 * Math.sin(A1) - 0.0002 * Math.sin(Mrad - 2 * F1rad)
             - 0.0002 * Math.sin(2 * Mprad - Mrad) + 0.0002 * Math.sin(Orad);
      } else {
        dJDE = -0.4065 * Math.sin(Mprad) + 0.1727 * Math.sin(Mrad)
             + 0.0161 * Math.sin(2 * Mprad) - 0.0097 * Math.sin(2 * F1rad)
             + 0.0073 * Math.sin(Mprad - Mrad) - 0.0050 * Math.sin(Mprad + Mrad)
             - 0.0023 * Math.sin(Mprad - 2 * F1rad) + 0.0021 * Math.sin(2 * Mrad)
             + 0.0012 * Math.sin(Mprad + 2 * F1rad) + 0.0006 * Math.sin(2 * Mprad + Mrad)
             - 0.0004 * Math.sin(3 * Mprad) - 0.0003 * Math.sin(Mrad + 2 * F1rad)
             + 0.0003 * Math.sin(A1) - 0.0002 * Math.sin(Mrad - 2 * F1rad)
             - 0.0002 * Math.sin(2 * Mprad - Mrad) + 0.0002 * Math.sin(Orad);
      }
      var eclJDE = JDE + dJDE;
      var eclDate = new Date((eclJDE - JD_UNIX_EPOCH) * MS_PER_DAY);
      if (eclDate < fromDate) continue;
      // Determine type
      var type;
      if (isSolar) {
        if (gam < 0.9972) {
          // Total or annular: whether the Moon's umbral cone reaches Earth (u < 0)
          if (u < 0) type = t('alm_eclipse_total_solar');
          else if (u > 0.0047) type = t('alm_eclipse_annular_solar');
          else type = (gam < 0.9972 && u > 0 && u < 0.0047) ? t('alm_eclipse_hybrid_solar') : t('alm_eclipse_annular_solar');
        } else {
          type = t('alm_eclipse_partial_solar');
        }
      } else {
        // Umbral magnitude >= 1 is total, > 0 partial (Meeus 54).
        if (gam < 0.4678 - u) type = t('alm_eclipse_total_lunar');
        else if (gam < 1.0128 - u) type = t('alm_eclipse_partial_lunar');
        else type = t('alm_eclipse_penumbral_lunar');
      }
      // No visibility region: naming one from sub-solar longitude alone was
      // wrong more often than right (the Aug 2026 Greenland/Iceland/Spain
      // totality read "Americas"). Real ground tracks need Besselian
      // elements — until then, show only what we can stand behind.
      var dateStr = eclDate.getFullYear() + '-' + String(eclDate.getMonth() + 1).padStart(2, '0') + '-' + String(eclDate.getDate()).padStart(2, '0');
      results.push({ date: dateStr, type: type, solar: isSolar });
    }
  }
  return results.slice(0, count);
}

function _renderAstroPanel(now) {
  var el = document.getElementById('almanac-astro');
  if (!el) return;

  var y = now.getFullYear();
  var dayOfYear = _dayOfYear(now);
  var daysInYear = ((y % 4 === 0 && y % 100 !== 0) || y % 400 === 0) ? 366 : 365;

  // The season by the Sun (the equinoxes and solstices), in the observer's
  // hemisphere; the article key follows the label (a "Summer" label in the
  // south links the Summer article, not Winter).
  var _eq = _lterm('equinox', t('alm_equinox')), _sol = _lterm('solstice', t('alm_solstice'));
  // setFullYear (see _dayOfYear) so dates land on the real year for any
  // epoch the time machine reaches, not the 1900s for years 0-99.
  function _dmy(yy, mo, dd) { var x = new Date(0); x.setFullYear(yy, mo, dd); x.setHours(0, 0, 0, 0); return x; }
  var ss = _almSeasonAt(now.getTime(), _getLocation().lat);
  var season = ss && { name: t('season_' + ss.key), nameKey: ss.key, progress: ss.progress, daysUntilNext: ss.toNext,
    next: t('season_' + ss.nextKey) + ' ' + (ss.nextKind === 'solstice' ? _sol : _eq) };

  var perihelion = _dmy(y, 0, 3);
  var daysSincePeri = (now - perihelion) / MS_PER_DAY;
  var earthSunDist = 149598023 * (1 - 0.0167 * Math.cos(daysSincePeri / 365.25 * 2 * Math.PI));
  var earthSunAU = _orrNum(earthSunDist / 149597870.7, null, 4);

  var JD = _dateToJD(now.getTime());
  var T = _jdToJulianCentury(JD);
  var sunLon = (280.46646 + 36000.76983 * T + 0.0003032 * T * T) % 360;
  if (sunLon < 0) sunLon += 360;
  // The constellation the Sun is in (IAU boundaries along the ecliptic), so
  // Ophiuchus too. Ascending by start: a longitude before Aries' start is
  // still in Pisces, the last row, which is the fallback.
  var constellation = _lc(_sunConstellation(sunLon));

  // Compute eclipses algorithmically — works for any date, forever
  var nextEclipses = _computeEclipses(now, 3);

  var html = '<div class="almanac-info-grid">';
  html += '<div class="almanac-info-item"><div class="almanac-info-val">' + dayOfYear + ' / ' + daysInYear + '</div><div class="almanac-info-lbl">' + t('alm_day_of_year') + '</div></div>';
  if (season) {
    html += '<div class="almanac-info-item"><div class="almanac-info-val">' + _lseason(season.nameKey, season.name) + '</div><div class="almanac-info-lbl">' + t('alm_days_to_next', { n: season.daysUntilNext, next: season.next }) + '</div>' +
      '<div class="almanac-progress"><div class="almanac-progress-bar" style="width:' + Math.round(season.progress * 100) + '%"></div></div></div>';
  }
  html += '<div class="almanac-info-item"><div class="almanac-info-val">' + earthSunAU + ' ' + _lterm('astronomical_unit', 'AU') + '</div><div class="almanac-info-lbl">' + t('alm_earth_sun_dist') + '</div></div>';
  html += '<div class="almanac-info-item"><div class="almanac-info-val">' + constellation + '</div><div class="almanac-info-lbl">' + t('alm_sun_constellation') + '</div></div>';
  html += '</div>';

  // Eclipse rows. The date string uses a plain YYYY-MM-DD that Date can't parse
  // for year 0, five-figure, or BCE years — skip any row that comes back invalid
  // rather than printing "Invalid Date / NaN days", and drop the whole section
  // if none survive. (We can't meaningfully date eclipses millennia out anyway.)
  var eclipseRows = '';
  for (var ei = 0; ei < nextEclipses.length; ei++) {
    var ec = nextEclipses[ei];
    var ecDate = new Date(ec.date + 'T00:00:00');
    if (isNaN(ecDate.getTime())) continue;
    var daysUntil = Math.ceil((ecDate - now) / MS_PER_DAY);
    if (!isFinite(daysUntil)) continue;
    var untilStr = daysUntil <= 0 ? t('alm_today') : daysUntil === 1 ? t('alm_tomorrow') : t('alm_n_days', { n: daysUntil });
    eclipseRows += '<div class="almanac-eclipse-row">' +
      '<div><span class="almanac-eclipse-type">' + _alLink(ec.solar ? 'eclipse:total_solar' : 'eclipse:total_lunar', ec.type) + '</span><br><span class="almanac-eclipse-date">' +
      ecDate.toLocaleDateString((typeof _currentLang !== 'undefined') ? _currentLang : undefined, _almEraOpts(ecDate, { month: 'long', day: 'numeric', year: 'numeric' })) + '</span></div>' +
      '<div class="almanac-eclipse-until">' + untilStr + '</div></div>';
  }
  if (eclipseRows) {
    html += '<div style="margin-top:16px">';
    html += '<div style="font-size:12px;color:var(--text2);margin-bottom:8px">' + t('alm_upcoming_eclipses') + '</div>';
    html += eclipseRows;
    html += '</div>';
  }

  el.innerHTML = html;
}

// ── Sun Map — world map with day/night terminator ──

// Eclipse simulator removed — needs proper Besselian elements for accuracy.
// See git history for the canvas-based eclipse visualization code.

var _sunMapImg = new Image();
var _sunMapLoaded = false;
_sunMapImg.onload = function() { _sunMapLoaded = true; _drawSunMap(); };
_sunMapImg.onerror = function() { _sunMapLoaded = false; };
_sunMapImg.src = _almAsset('/static/world-map.svg');

var _sunMapCanvas = null;
var _sunMapFlashTimer = 0;

// Equirectangular projection helpers — the map spans the full -180..180 by
// -90..90 rectangle, so both are straight linear maps. Every point plotted on
// the map (cities, the picked location, the subsolar point, the time zone
// borders) goes through these two rather than repeating the arithmetic.
function _sunMapLonToX(lon, W) { return (lon + 180) / 360 * W; }
function _sunMapLatToY(lat, H) { return (90 - lat) / 180 * H; }

// ── Deep time: the civil-time layer fades with the era ──
// Time zones are a 19th-century invention, not a feature of the planet. Travel
// the almanac to 1500 and the map should show the world the sun lights, not the
// borders a railway timetable drew three centuries later — a UTC+5:30 label
// over Mughal India is a category error, not a detail. So the map splits in
// two: coastlines, the terminator and the subsolar point are physics and draw
// at every date; the zone borders, the UTC label strip and the picked zone's
// highlight are civil constructs and ramp away as the focus date leaves the
// civil-time era.
//
// The ramp spans the adoption curve rather than snapping at one date, because
// standard time arrived in stages:
//   1840  the Great Western Railway puts every station on London time —
//         "railway time", the first clocks on Earth to stop meaning local solar
//         noon. Britain alone for the next forty years.
//   1883  North American railroads adopt the four US/Canada zones (Nov 18).
//   1884  the International Meridian Conference settles on Greenwich.
//   1918  the US Standard Time Act puts the zones into law.
//   1929  hourly offsets are near-universal; the zone geometry on this map is
//         recognisably the one it draws today.
// Smoothstep between the ends rather than a straight line: real adoption was
// S-shaped (one country, then most of the industrial world inside twenty
// years), and easing at both ends also means scrubbing across either threshold
// has no visible kink.
var _MAP_TZ_ERA_DAWN_YEAR = 1840;
var _MAP_TZ_ERA_FULL_YEAR = 1929;

// 0 at or before the dawn year, 1 at or after the full year, smoothstep
// between. Takes a fractional year so a scrub through the ramp is continuous
// rather than stepping once each January 1.
function _mapTzEraOpacity(year) {
  var t = (year - _MAP_TZ_ERA_DAWN_YEAR) / (_MAP_TZ_ERA_FULL_YEAR - _MAP_TZ_ERA_DAWN_YEAR);
  if (!(t > 0)) return 0;          // the negation also catches NaN
  if (t >= 1) return 1;
  return t * t * (3 - 2 * t);
}

// The same value for an instant. A missing or broken date means "now", which
// is fully modern — the overlay must never vanish because of a bad argument.
function _mapTzEraOpacityAt(date) {
  if (!date || isNaN(date.getTime())) return 1;
  var y = date.getUTCFullYear();
  if (y <= _MAP_TZ_ERA_DAWN_YEAR) return 0;
  if (y >= _MAP_TZ_ERA_FULL_YEAR) return 1;
  // Inside the ramp the year is always four digits, so Date.UTC needs no
  // setUTCFullYear dance to dodge its 0-99 -> 1900s fold.
  var start = Date.UTC(y, 0, 1), next = Date.UTC(y + 1, 0, 1);
  return _mapTzEraOpacity(y + (date.getTime() - start) / (next - start));
}

// ── Real time zone boundaries ──
// The actual, irregular civil zone borders — China spanning one zone, India's
// half-hour band, Australia's three-way split, the jagged date line — not the
// clean 15-degree solar meridians an almanac prints. Polylines and per-zone
// polygons come from /static/tz-borders.json (built by
// scripts/build-tz-borders.py from Natural Earth's public-domain 10m Time
// Zones; at sea the borders are the straight nautical meridians by
// definition, on land they follow the politics).
//
// The asset is fetched lazily the first time the map draws — never on app
// boot — and a miss is tolerated silently: the map simply has no borders
// until the network returns (the service worker's stale-while-revalidate
// /static/ route caches it after the first successful load, so offline
// visits after that get it from cache).
var _SM_TZ_STEP_HOURS = 3;      // label every N hours, widened when it gets tight
var _SM_TZ_LABEL_PITCH = 40;    // min CSS px between labels before widening

// Height of the strip along the bottom edge that carries the UTC labels. Sized
// off the map so it stays proportional, floored so the type never collides.
function _sunMapGutter(H, dpr) { return Math.max(12 * dpr, H * 0.07); }

// How many hours between labels at this width — 3, then 6, then 12, so the
// labels stay a readable distance apart down to phone widths.
function _sunMapLabelStep(W, dpr) {
  var pxPerHour = W / dpr / 24;
  var step = _SM_TZ_STEP_HOURS;
  while (step < 12 && pxPerHour * step < _SM_TZ_LABEL_PITCH) step += _SM_TZ_STEP_HOURS;
  return step;
}

// The map's geography layer: background and world image. Physics and
// coastlines only — nothing here depends on the era or the focus date, so it is
// rendered once per size into an offscreen canvas and blitted each frame, which
// costs less than the old code paid to re-rasterise the SVG on every redraw.
var _sunMapBase = null;
var _sunMapBaseKey = '';

function _sunMapBaseLayer(W, H) {
  var key = W + 'x' + H + ':' + (_sunMapLoaded ? '1' : '0');
  if (_sunMapBase && _sunMapBaseKey === key) return _sunMapBase;
  var cv = _sunMapBase || document.createElement('canvas');
  cv.width = W; cv.height = H;
  var c = cv.getContext('2d');
  c.fillStyle = '#0d1117';
  c.fillRect(0, 0, W, H);
  if (_sunMapLoaded) {
    // 0.45, up from the 0.40 the map launched with: the hairline zone borders
    // added a competing texture over the land, and at 0.40 the continents read
    // washed out underneath them. One step brighter keeps the muted night-map
    // voice while letting the coastlines win back the mid-ground.
    c.globalAlpha = 0.45;
    c.drawImage(_sunMapImg, 0, 0, W, H);
    c.globalAlpha = 1;
  }
  _sunMapBase = cv;
  _sunMapBaseKey = key;
  return cv;
}

var _sunMapCities = null, _sunMapCitiesKey = '';
function _sunMapCityLayer(W, H, dpr) {
  var key = W + 'x' + H + '@' + dpr;
  if (_sunMapCities && _sunMapCitiesKey === key) return _sunMapCities;
  var cv = _sunMapCities || document.createElement('canvas');
  cv.width = W; cv.height = H;
  var c = cv.getContext('2d');
  c.clearRect(0, 0, W, H);
  c.fillStyle = 'rgba(210,180,120,0.5)';
  for (var ci = 0; ci < _MAP_CITIES.length; ci++) {
    c.beginPath();
    c.arc(_sunMapLonToX(_MAP_CITIES[ci].lon, W), _sunMapLatToY(_MAP_CITIES[ci].lat, H), 2 * dpr, 0, Math.PI * 2);
    c.fill();
  }
  _sunMapCities = cv; _sunMapCitiesKey = key;
  return cv;
}

// The map's political layer: the zone borders and the label gutter they sit
// over. Kept in its own canvas rather than baked into the geography above so
// the era fade is one globalAlpha on a blit — travelling out of the civil-time
// era never re-rasterises the world SVG, and the two layers cache
// independently. The key carries the border-data flag so the layer rebuilds
// once when the lazy fetch lands.
var _sunMapPolitical = null;
var _sunMapPoliticalKey = '';

function _sunMapPoliticalLayer(W, H, dpr) {
  var key = W + 'x' + H + ':' + dpr + ':' + (_tzBorders ? '1' : '0');
  if (_sunMapPolitical && _sunMapPoliticalKey === key) return _sunMapPolitical;
  var cv = _sunMapPolitical || document.createElement('canvas');
  cv.width = W; cv.height = H;
  var c = cv.getContext('2d');
  c.clearRect(0, 0, W, H);
  _sunMapDrawTzBorders(c, W, H, dpr);
  _sunMapPolitical = cv;
  _sunMapPoliticalKey = key;
  return cv;
}

// Lazy-loaded border polylines: each entry is a flat [lon, lat, lon, lat, ...]
// array, pre-split in the build script so no segment crosses the antimeridian
// (a crossing would stroke a streak across the whole map).
var _tzBorders = null;
var _tzBordersFetched = false;
var _tzBordersPath = null;
var _tzBordersPathKey = '';

function _tzBordersEnsure() {
  if (_tzBordersFetched) return;
  _tzBordersFetched = true;
  // ?v= matches the world-map.svg convention: /static/ is served immutable
  // for a year, so a regenerated asset must bump the version to bust caches.
  fetch(_almAsset('/static/tz-borders.json'))
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (data) {
      if (!data || !data.lines || !data.lines.length) return;
      _tzBorders = data.lines;
      _tzZones = (data.zones && data.zones.length) ? data.zones : null;
      _tzZonesByOffset = _tzZones ? _tzGroupByOffset(_tzZones) : null;
      _tzZoneKey = '';           // re-resolve the highlight for the current pick
      _tzZonePathKey = '';
      _sunMapPoliticalKey = '';  // stale key → political layer rebuilds with borders
      _drawSunMap();
    })
    .catch(function () { /* offline before first cache fill — no borders */ });
}

// One Path2D per map size, projected through the shared lon/lat helpers so
// the borders stay registered with the terminator. Built only when the cached
// base layer rebuilds, then stamped with a single stroke — zero per-frame
// geometry cost.
function _tzBordersPathFor(W, H) {
  var key = W + 'x' + H;
  if (_tzBordersPath && _tzBordersPathKey === key) return _tzBordersPath;
  var p = new Path2D();
  for (var i = 0; i < _tzBorders.length; i++) {
    var line = _tzBorders[i];
    p.moveTo(_sunMapLonToX(line[0], W), _sunMapLatToY(line[1], H));
    for (var j = 2; j < line.length; j += 2) {
      p.lineTo(_sunMapLonToX(line[j], W), _sunMapLatToY(line[j + 1], H));
    }
  }
  _tzBordersPath = p;
  _tzBordersPathKey = key;
  return p;
}

// The real zone borders plus the label gutter under them. Hairline and
// low-contrast so the irregular shapes read as texture under the terminator,
// which stays the brightest line on the map.
function _sunMapDrawTzBorders(c, W, H, dpr) {
  var gutter = _sunMapGutter(H, dpr);
  var top = H - gutter;

  if (_tzBorders) {
    c.save();
    c.beginPath();
    c.rect(0, 0, W, top);    // keep strokes out of the label gutter
    c.clip();
    // A single device pixel (0.5 CSS px on 2x backing) at reduced alpha —
    // heavier reads as a grid fighting the terminator for attention.
    c.strokeStyle = 'rgba(210,180,120,0.13)';
    c.lineWidth = Math.max(0.5, 0.5 * dpr);
    c.lineJoin = 'round';
    c.stroke(_tzBordersPathFor(W, H));
    c.restore();
  }

  // Label gutter — a faint dark strip so the offsets read against the map.
  c.fillStyle = 'rgba(4,7,12,0.45)';
  c.fillRect(0, top, W, gutter);
  c.fillStyle = 'rgba(210,180,120,0.10)';
  c.fillRect(0, Math.round(top), W, Math.max(1, Math.round(dpr)));
}

// The UTC offsets. They belong on top of the night shading — sunk underneath it
// the labels on the dark half come out half as bright as the lit half — but
// they never move, so they are cached too. The strip is only as tall as the
// gutter, so this costs a few hundred KB less than a second full-size layer.
var _sunMapLabels = null;
var _sunMapLabelsKey = '';

// An offset's nominal meridian, wrapped into the map's -180..180 span: the
// +13/+14 zones (Tonga, Samoa, the Line Islands) physically sit WEST of the
// date line, so their strip position is the wrapped -165/-150, not an
// off-canvas 195/210. Shared by the minor ticks and the selected-zone label.
function _sunMapOffsetLon(offMin) {
  var lon = offMin / 4;                    // 60 min of offset = 15 deg of lon
  return ((lon + 180) % 360 + 360) % 360 - 180;
}

// "UTC" at zero, otherwise a signed hour with minutes only when fractional:
// +5:30, -9:30, +14. Same voice as the integer strip labels.
function _sunMapOffsetLabel(offMin) {
  if (!offMin) return 'UTC';
  var a = Math.abs(offMin);
  var mm = a % 60;
  return (offMin < 0 ? '-' : '+') + Math.floor(a / 60) + (mm ? ':' + ('0' + mm).slice(-2) : '');
}

function _sunMapLabelStrip(W, H, dpr) {
  var gutter = Math.round(_sunMapGutter(H, dpr));
  // The zones flag mirrors the base layer's key: the minor ticks come from the
  // lazily fetched zone list, so the cached strip rebuilds once when it lands.
  var key = W + 'x' + gutter + ':' + dpr + ':' + (_tzZones ? '1' : '0');
  if (_sunMapLabels && _sunMapLabelsKey === key) return _sunMapLabels;
  var cv = _sunMapLabels || document.createElement('canvas');
  cv.width = W; cv.height = gutter;
  var c = cv.getContext('2d');
  c.clearRect(0, 0, W, gutter);
  c.font = Math.round(8.5 * dpr) + 'px ui-monospace, SFMono-Regular, Menlo, monospace';
  c.textBaseline = 'middle';
  var step = _sunMapLabelStep(W, dpr);
  for (var off = -12; off <= 12; off += step) {
    var x = _sunMapLonToX(off * 15, W);
    // The outermost labels straddle the canvas edge; anchor them inward.
    if (off <= -12) { c.textAlign = 'left'; x += 3 * dpr; }
    else if (off >= 12) { c.textAlign = 'right'; x -= 3 * dpr; }
    else c.textAlign = 'center';
    c.fillStyle = off === 0 ? 'rgba(245,158,11,0.80)' : 'rgba(210,180,120,0.45)';
    c.fillText(off === 0 ? 'UTC' : (off > 0 ? '+' + off : String(off)), x, gutter / 2);
  }
  // Minor ticks — one per real zone offset that has no integer label of its
  // own: the fractional zones (+5:30, +5:45, +9:30, -3:30 ...) and the +13/+14
  // extensions at their wrapped date-line positions. Forty labels can't fit as
  // text; a quiet tick marks that a zone lives between the printed hours, and
  // picking one lights its exact offset in amber (see
  // _sunMapDrawSelectedOffset).
  if (_tzZonesByOffset) {
    c.strokeStyle = 'rgba(210,180,120,0.38)';
    c.lineWidth = Math.max(1, dpr);
    // The grouping map's keys ARE the distinct offsets, so no dedupe pass.
    var zoneOffsets = Object.keys(_tzZonesByOffset);
    for (var zi = 0; zi < zoneOffsets.length; zi++) {
      var zo = Number(zoneOffsets[zi]);
      if (zo % 60 === 0 && zo >= -720 && zo <= 720) continue;
      var tx = Math.round(_sunMapLonToX(_sunMapOffsetLon(zo), W)) + 0.5;
      c.beginPath();
      c.moveTo(tx, 0);
      c.lineTo(tx, gutter * 0.3);
      c.stroke();
    }
  }
  _sunMapLabels = cv;
  _sunMapLabelsKey = key;
  return cv;
}

function _sunMapDrawTzLabels(c, W, H, dpr) {
  var strip = _sunMapLabelStrip(W, H, dpr);
  c.drawImage(strip, 0, H - strip.height);
}

// The picked location's exact offset, amber on the strip: an integer-hour pick
// re-inks its label; a fractional pick gets the small amber "+5:30"-style
// label at its tick, where no text normally fits. The number shown is the LIVE
// offset of the resolved IANA zone (DST included) — the same figure the world
// clock prints for the place — not the polygon's nominal stamp, which for the
// stale-politics shapes (2010s Russia) can be an hour off today's truth.
function _sunMapDrawSelectedOffset(c, W, H, dpr) {
  if (!_sunMapHasLocation || !_sunMapNow) return;
  var off;
  try { off = _tzUtcOffsetMin(_almTzForLocation(_sunMapLat, _sunMapLon), _sunMapNow); }
  catch (e) { return; }
  if (off == null || isNaN(off)) return;
  var gutter = Math.round(_sunMapGutter(H, dpr));
  var top = H - gutter;
  var x = _sunMapLonToX(_sunMapOffsetLon(off), W);
  var pill = _sunMapOffsetPill(_sunMapOffsetLabel(off), gutter, dpr);
  // The tick stands at the exact meridian; the label pill clamps inward so it
  // never leaves the canvas at the date-line edges.
  var lx = Math.max(0, Math.min(W - pill.width, Math.round(x - pill.width / 2)));
  c.drawImage(pill, lx, top);
  c.save();
  c.strokeStyle = 'rgba(245,158,11,0.95)';
  c.lineWidth = Math.max(1, dpr);
  c.beginPath();
  c.moveTo(Math.round(x) + 0.5, top);
  c.lineTo(Math.round(x) + 0.5, top + gutter * 0.3);
  c.stroke();
  c.restore();
}
// The lit offset's pill (its dark ground and amber words), drawn once per label: setting the font and drawing text
// every travel frame was most of the sun map's frame in WebKit.
var _sunMapPill = { key: '', cv: null };
function _sunMapOffsetPill(label, gutter, dpr) {
  var key = label + '|' + gutter + '|' + dpr;
  if (_sunMapPill.key === key) return _sunMapPill.cv;
  var cv = _sunMapPill.cv || document.createElement('canvas'), c = cv.getContext('2d');
  var font = Math.round(8.5 * dpr) + 'px ui-monospace, SFMono-Regular, Menlo, monospace', pad = 3 * dpr;
  c.font = font;
  var tw = c.measureText(label).width;
  cv.width = Math.ceil(tw + pad * 2); cv.height = gutter;   // (resizing resets the context's state)
  c.fillStyle = 'rgba(4,7,12,0.85)';
  c.fillRect(0, 0, cv.width, gutter);
  c.font = font;
  c.textAlign = 'center';
  c.textBaseline = 'middle';
  c.fillStyle = 'rgba(245,158,11,0.95)';
  c.fillText(label, cv.width / 2, gutter / 2 + gutter * 0.08);
  _sunMapPill = { key: key, cv: cv };
  return cv;
}

// The picked location's time zone, lit up as its TRUE shape — the polygon
// that CONTAINS the point, found by ray cast. Matching on the live UTC offset
// (the old band) can never be right year-round: in August Los Angeles runs
// UTC-7 under DST while its geographic zone is the standard-time -8 shape, so
// an offset-centred band misses the city for half the year. Containment is
// DST-proof. Natural Earth's zones cover the whole globe — nominal zones at
// sea, both poles — so every pick resolves; the nearest-vertex pass below
// only mops up hairline slivers between independently simplified neighbours.
//
// A zone is identified by its UTC OFFSET, not by one polygon. The asset stores
// 117 entries over only 40 distinct offsets, because the build dissolved by
// offset and then emitted one entry per polygon part: India's +5:30 is three
// entries (mainland, Lakshadweep, the Andamans), +6 is seven. Lighting the one
// entry that contains the pick lit one landmass and left the rest of the same
// zone dark — Kavaratti and Port Blair sat outside the shape their own country
// was lit in. The highlight therefore covers EVERY entry sharing the resolved
// offset, drawn as one path.
var _tzZones = null;         // [[offsetMinutes, [flat unclosed ring, ...]], ...]
var _tzZonesByOffset = null; // offsetMinutes -> [entry, ...]; built once on load
var _tzZoneOff = null;       // offset of the pick's zone; null = no zone
var _tzZoneKey = '';         // "lat,lon" _tzZoneOff was resolved for; '' = unresolved
var _tzZonePath = null;      // cached Path2D of every entry at one offset
var _tzZonePathKey = '';

// Offset -> its entries, computed once when the asset lands. The highlight
// needs the whole group on every location change, and rescanning all 117
// entries for each one is work the data shape already answers.
function _tzGroupByOffset(zones) {
  var by = {};
  for (var i = 0; i < zones.length; i++) {
    var off = zones[i][0];
    if (!by[off]) by[off] = [];
    by[off].push(zones[i]);
  }
  return by;
}

// Even-odd ray cast over one zone's rings (flat [lon,lat,...], unclosed — the
// j-wraps-to-last-point seam supplies the closing edge). Holes and multi-part
// zones fall out of the even-odd rule for free.
function _tzZoneContains(rings, lon, lat) {
  var inside = false;
  for (var r = 0; r < rings.length; r++) {
    var ring = rings[r];
    for (var i = 0, j = ring.length - 2; i < ring.length; j = i, i += 2) {
      var yi = ring[i + 1], yj = ring[j + 1];
      if ((yi > lat) !== (yj > lat) &&
          lon < (ring[j] - ring[i]) * (lat - yi) / (yj - yi) + ring[i]) inside = !inside;
    }
  }
  return inside;
}

// Which OFFSET the pick sits in — the offset stamped on the entry containing
// it. Runs at location-change time ONLY (the result is cached on the lat,lon
// key), never per frame: a full scan is ~5k vertices and the answer is stored
// until the pick moves. When no polygon contains the point (a sliver between
// independently simplified neighbours), the nearest ring vertex within 2
// degrees decides; vertex pitch is ~0.25 deg, plenty for a sliver. Returns
// null only when the point is farther than that from every zone on Earth.
function _tzZoneOffsetFor(lat, lon) {
  var key = lat.toFixed(4) + ',' + lon.toFixed(4);
  if (_tzZoneKey === key) return _tzZoneOff;
  var off = null, i, r, ring, j;
  for (i = 0; i < _tzZones.length; i++) {
    if (_tzZoneContains(_tzZones[i][1], lon, lat)) { off = _tzZones[i][0]; break; }
  }
  if (off === null) {
    var best = 4;   // 2 deg squared — beyond that it is a data gap, not a sliver
    var cosLat = Math.cos(lat * DEG_TO_RAD);
    for (i = 0; i < _tzZones.length; i++) {
      var rings = _tzZones[i][1];
      for (r = 0; r < rings.length; r++) {
        ring = rings[r];
        for (j = 0; j < ring.length; j += 2) {
          var dlon = (ring[j] - lon) * cosLat, dlat = ring[j + 1] - lat;
          var dd = dlon * dlon + dlat * dlat;
          if (dd < best) { best = dd; off = _tzZones[i][0]; }
        }
      }
    }
  }
  _tzZoneOff = off;
  _tzZoneKey = key;
  return off;
}

// One Path2D per OFFSET per map size — every entry at that offset, all its
// rings, in a single path — through the shared projection helpers so the
// highlight stays registered with the borders and terminator. Rings never span
// the antimeridian (the build source keeps every ring inside -180..180), so
// closePath draws real zone edges, never a wrap streak.
function _tzZonePathFor(off, W, H) {
  var key = off + ':' + W + 'x' + H;
  if (_tzZonePath && _tzZonePathKey === key) return _tzZonePath;
  var group = (_tzZonesByOffset && _tzZonesByOffset[off]) || [];
  var p = new Path2D();
  for (var e = 0; e < group.length; e++) {
    var rings = group[e][1];
    for (var r = 0; r < rings.length; r++) {
      var ring = rings[r];
      p.moveTo(_sunMapLonToX(ring[0], W), _sunMapLatToY(ring[1], H));
      for (var j = 2; j < ring.length; j += 2) {
        p.lineTo(_sunMapLonToX(ring[j], W), _sunMapLatToY(ring[j + 1], H));
      }
      p.closePath();
    }
  }
  _tzZonePath = p;
  _tzZonePathKey = key;
  return p;
}

// A faint amber wash over the containing zone's shape with a slightly firmer
// outline — same voice the old band spoke in. Drawn over the night shading —
// under it the wash all but disappears on the dark half and the shape looks
// broken at the terminator.
function _sunMapDrawZoneHighlight(c, W, H, dpr) {
  if (!_sunMapHasLocation || !_tzZones) return;
  var off = _tzZoneOffsetFor(_sunMapLat, _sunMapLon);
  if (off === null) return;
  var p = _tzZonePathFor(off, W, H);
  c.save();
  c.beginPath();
  c.rect(0, 0, W, H - _sunMapGutter(H, dpr));  // keep out of the label gutter
  c.clip();
  c.fillStyle = 'rgba(245,158,11,0.09)';
  // NONZERO, not even-odd. Even-odd gives enclave holes for free, but it also
  // turns any OVERLAP into a hole — and same-offset entries do overlap: in
  // Antarctica, Natural Earth's nominal hour wedges overlap the coastal zone
  // shapes in 20 same-offset pairs, so an even-odd union punched a hole
  // through the continent at exactly the spot Antarctic picks light up.
  // Nonzero unions instead, and still cuts the enclave holes correctly because
  // every inner ring in the asset winds against its outer ring
  // (tests/test_tz_zone_grouping.cjs gates both facts).
  c.fill(p);
  c.strokeStyle = 'rgba(245,158,11,0.30)';
  c.lineWidth = Math.max(0.75, 0.75 * dpr);
  c.lineJoin = 'round';
  c.stroke(p);
  c.restore();
}

// Brief label over the map naming the city just picked. Recreated each time — the map re-renders on a pick.
function _sunMapFlash(text) {
  var wrap = document.getElementById('almanac-sunmap');
  if (!wrap) return;
  var el = document.createElement('div');
  el.className = 'sunmap-flash';
  el.textContent = text;
  wrap.appendChild(el);
  requestAnimationFrame(function () { el.classList.add('show'); });
  clearTimeout(_sunMapFlashTimer);
  _sunMapFlashTimer = setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, 2000);
}
var _sunMapNow = null;
var SUNMAP_SNAP_PX = 15;   // a tap this near a city (CSS px) takes the city
var _sunMapLat = 34;
var _sunMapLon = -118;
var _sunMapLocName = '';
var _sunMapHasLocation = false;

function _renderSunMap(now, clockLater) {
  var el = document.getElementById('almanac-sunmap');
  if (!el) return;
  _sunMapNow = now;

  // Get location
  var smLoc = _getLocation();
  _sunMapLat = smLoc.lat; _sunMapLon = smLoc.lon;
  _sunMapLocName = smLoc.name;
  // A free click on open map (or a manual lat/lon entry) stores coordinates
  // with no city name — that pick is every bit as real as a snapped city, so
  // the marker, the zone highlight and the coordinate line key off STORED,
  // not off having a name. Keying off the name left arbitrary-point picks
  // invisible: the location changed but no marker or highlight ever drew.
  _sunMapHasLocation = smLoc.stored;

  // Compute sun info in the CLICKED location's timezone, not the device's
  // (F6) — resolve the point's zone the same way the world clock does.
  var _smOff;
  try { _smOff = _tzUtcOffsetMin(_almTzForLocation(_sunMapLat, _sunMapLon), _sunMapNow); }
  catch (e) { _smOff = -_sunMapNow.getTimezoneOffset(); }
  var sunInfo = _computeSunTimes(_sunMapNow, _sunMapLat, _sunMapLon, _smOff);

  var html = '<div style="margin-top:16px">';
  html += '<div style="position:relative;border-radius:10px;overflow:hidden;border:1px solid var(--border);cursor:crosshair">';
  html += '<canvas id="almanac-sunmap-canvas" style="display:block;width:100%;height:auto"></canvas>';
  html += '</div>';

  // Location line — click city name to search, locate icon for GPS
  html += '<div style="display:flex;align-items:center;justify-content:center;gap:8px;margin-top:6px;position:relative">';
  if (_sunMapHasLocation) {
    var locStr = _sunMapLocName ? _sunMapLocName.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;') : _orrNum(_sunMapLat, null, 1) + '\u00b0, ' + _orrNum(_sunMapLon, null, 1) + '\u00b0';
    html += '<span id="almanac-loc-name" style="font-size:12px;color:var(--text2);cursor:pointer;max-width:280px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;display:inline-block" onclick="_almShowCitySearch()" title="' + locStr + '">' + locStr + '</span>';
  } else {
    html += '<span id="almanac-loc-name" style="font-size:12px;color:var(--text3);cursor:pointer" onclick="_almShowCitySearch()" title="' + t('alm_set_location') + '">' + t('alm_set_location') + '</span>';
  }
  html += _almHereBtnHtml('alm-here-icon');   // the crosshair alone beside the city: the map is what is above it
  // Hidden city search — revealed on click
  html += '<div id="almanac-city-search-wrap" style="display:none;position:absolute;top:-2px;left:50%;transform:translateX(-50%);z-index:10">';
  html += '<input id="almanac-city-search" type="text" placeholder="' + t('alm_search_city') + '" ' +
    'style="width:260px;padding:5px 10px;background:var(--surface);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:12px" autocomplete="off">';
  html += '<div id="almanac-city-results" style="display:none;position:absolute;top:100%;left:0;right:0;background:var(--surface);border:1px solid var(--border);border-radius:6px;margin-top:2px;max-height:200px;overflow-y:auto;z-index:10"></div>';
  html += '</div>';
  html += '</div>';

  // Timezone UI — analog clock with the digital box beside it (shorter),
  // world grid below
  html += '<div class="alm-tz-wrap">';
  html += '<div class="alm-tz-clock-side">';
  // The second hand is its own element over the face, turned by the
  // compositor (_almTzHandSync): it glides without a frame of script.
  html += '<div class="alm-tz-dial"><canvas id="almanac-tz-clock" width="180" height="180"></canvas>' +
    '<span class="alm-tz-hand" id="almanac-tz-hand" aria-hidden="true"></span></div>';
  html += '<div id="almanac-tz-label" class="alm-clock-info"></div>';
  html += '</div>';
  // Above the clocks it filters, at the end of the line (Eric, 2026-10-18).
  html += '<div class="alm-hol-row alm-tz-view" id="almanac-tz-view"></div>';
  html += '<div class="alm-tz-list" id="almanac-tz-pills"></div>';
  html += '</div>';

  html += '</div>';
  el.innerHTML = html;

  // Set up canvas
  _sunMapCanvas = document.getElementById('almanac-sunmap-canvas');
  if (_sunMapCanvas) {
    var dpr = window.devicePixelRatio || 1;
    var w = _sunMapCanvas.parentElement.clientWidth;
    var h = Math.round(w * 0.5);
    _sunMapCanvas.width = w * dpr;
    _sunMapCanvas.height = h * dpr;
    _sunMapCanvas.style.height = h + 'px';
    _drawSunMap();

    // Click to set location
    _sunMapCanvas.onclick = function(e) {
      var rect = _sunMapCanvas.getBoundingClientRect();
      var clickX = e.clientX - rect.left, clickY = e.clientY - rect.top;
      var lon = (clickX / rect.width) * 360 - 180;
      var lat = 90 - (clickY / rect.height) * 180;

      // A tap takes the nearest city within the snap radius, else the point
      // itself. One tap, one place: a dense region is reached by the search.
      var snapDist = SUNMAP_SNAP_PX / rect.width * 360;
      var pick = null, pickD = snapDist;
      for (var ci = 0; ci < _MAP_CITIES.length; ci++) {
        var c = _MAP_CITIES[ci];
        var dlat = lat - c.lat, dlon = (lon - c.lon) * Math.cos(lat * DEG_TO_RAD);
        var dd = Math.sqrt(dlat * dlat + dlon * dlon);
        if (dd < pickD) { pick = c; pickD = dd; }
      }
      if (pick) _saveLocation(pick.lat, pick.lon, pick.name);
      else _saveLocation(lat, lon, '');
      // Refresh only the location-dependent panels in place — a full rebuild
      // wipes the scroll container and yanks the page upward on every click.
      _almRepaintFocus();
      // Flash which city we landed on over the map.
      if (pick) _sunMapFlash(pick.name);
    };
  }

  // City search (revealed via _almShowCitySearch)
  var searchInput = document.getElementById('almanac-city-search');
  var resultsDiv = document.getElementById('almanac-city-results');
  if (searchInput && resultsDiv) {
    searchInput.oninput = function() {
      var q = searchInput.value.trim();
      if (q.length < 2) { resultsDiv.style.display = 'none'; return; }
      var matches = _almFindCities(q, 8);
      if (matches.length === 0) { resultsDiv.style.display = 'none'; return; }
      var rhtml = '';
      for (var i = 0; i < matches.length; i++) {
        rhtml += '<div data-ci="' + i + '" style="padding:6px 10px;font-size:12px;color:var(--text);cursor:pointer;border-bottom:1px solid var(--border)" ' +
          'onmouseenter="this.style.background=\'var(--surface2)\'" onmouseleave="this.style.background=\'transparent\'">' +
          matches[i].name.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;') + '</div>';
      }
      resultsDiv.innerHTML = rhtml;
      resultsDiv.style.display = 'block';
      // Click handlers
      var items = resultsDiv.children;
      for (var i = 0; i < items.length; i++) {
        (function(city) {
          items[i].onclick = function() {
            _saveLocation(city.lat, city.lon, city.name);
            _almRepaintFocus();   // location-only refresh, preserves scroll
          };
        })(matches[i]);
      }
    };
    searchInput.onblur = function() {
      setTimeout(function() {
        resultsDiv.style.display = 'none';
        var wrap = document.getElementById('almanac-city-search-wrap');
        if (wrap) wrap.style.display = 'none';
      }, 200);
    };
  }

  // Timezone analog clock + pills (a caller that draws the page in slices draws them as a slice of their own)
  if (!clockLater) _initTzClock(now);
}

// ── Timezone analog clock ──

// World coverage, west-to-east — every whole offset plus the common halves
// (Tehran +3:30, India +5:30, Kathmandu +5:45, Adelaide +9:30). Issue #28:
// the original list jumped London -> Cairo, so all of Central Europe and
// West Africa snapped to UK time.
var _TZ_CITIES = [
  { key: 'honolulu', tz: 'Pacific/Honolulu', lat: 21.31, lon: -157.86 },
  { key: 'anchorage', tz: 'America/Anchorage', lat: 61.22, lon: -149.90 },
  { key: 'los_angeles', tz: 'America/Los_Angeles', lat: 34.05, lon: -118.24 },
  { key: 'denver', tz: 'America/Denver', lat: 39.74, lon: -104.98 },
  { key: 'mexico_city', tz: 'America/Mexico_City', lat: 19.43, lon: -99.13 },
  { key: 'chicago', tz: 'America/Chicago', lat: 41.88, lon: -87.63 },
  { key: 'new_york', tz: 'America/New_York', lat: 40.71, lon: -74.01 },
  { key: 'buenos_aires', tz: 'America/Argentina/Buenos_Aires', lat: -34.60, lon: -58.38 },
  { key: 'sao_paulo', tz: 'America/Sao_Paulo', lat: -23.55, lon: -46.63 },
  { key: 'london', tz: 'Europe/London', lat: 51.51, lon: -0.13 },
  { key: 'paris', tz: 'Europe/Paris', lat: 48.86, lon: 2.35 },
  { key: 'lagos', tz: 'Africa/Lagos', lat: 6.52, lon: 3.38 },
  { key: 'cairo', tz: 'Africa/Cairo', lat: 30.04, lon: 31.24 },
  { key: 'johannesburg', tz: 'Africa/Johannesburg', lat: -26.20, lon: 28.05 },
  { key: 'moscow', tz: 'Europe/Moscow', lat: 55.76, lon: 37.62 },
  { key: 'tehran', tz: 'Asia/Tehran', lat: 35.69, lon: 51.39 },
  { key: 'dubai', tz: 'Asia/Dubai', lat: 25.20, lon: 55.27 },
  { key: 'karachi', tz: 'Asia/Karachi', lat: 24.86, lon: 67.01 },
  { key: 'mumbai', tz: 'Asia/Kolkata', lat: 19.08, lon: 72.88 },
  { key: 'kathmandu', tz: 'Asia/Kathmandu', lat: 27.72, lon: 85.32 },
  { key: 'dhaka', tz: 'Asia/Dhaka', lat: 23.81, lon: 90.41 },
  { key: 'bangkok', tz: 'Asia/Bangkok', lat: 13.76, lon: 100.50 },
  { key: 'singapore', tz: 'Asia/Singapore', lat: 1.35, lon: 103.82 },
  { key: 'shanghai', tz: 'Asia/Shanghai', lat: 31.23, lon: 121.47 },
  { key: 'tokyo', tz: 'Asia/Tokyo', lat: 35.68, lon: 139.69 },
  { key: 'adelaide', tz: 'Australia/Adelaide', lat: -34.93, lon: 138.60 },
  { key: 'sydney', tz: 'Australia/Sydney', lat: -33.87, lon: 151.21 },
  { key: 'auckland', tz: 'Pacific/Auckland', lat: -36.85, lon: 174.76 }
];

// A zone's offset changes only at a transition, and every transition falls on a quarter hour: the answer is kept per zone
// per quarter hour. It runs every travel frame (the sun map's lit offset, the head cards), and formatting and parsing two
// dates each time was most of the sun map's frame in WebKit.
var ALM_TZ_OFFSET_SLOT_MS = 15 * 60000, ALM_TZ_OFFSET_MEMO_MAX = 512;
var _tzOffsetMemo = new Map();
function _tzUtcOffsetMin(tz, now) {
  var key = tz + '@' + Math.floor(now.getTime() / ALM_TZ_OFFSET_SLOT_MS);
  var hit = _tzOffsetMemo.get(key);
  if (hit !== undefined) return hit;
  // Cached formatters (_tzFmt, en-US so the output stays Date-parseable).
  var fmtOpts = { year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric', second: 'numeric', hour12: false };
  var enFmt = function(z) { return _tzFmt(z, fmtOpts, 'en-US').format(now); };
  var off = Math.round((new Date(enFmt(tz)) - new Date(enFmt('UTC'))) / 60000);
  if (_tzOffsetMemo.size >= ALM_TZ_OFFSET_MEMO_MAX) _tzOffsetMemo.clear();
  _tzOffsetMemo.set(key, off);
  return off;
}

// Anchor set for mapping an arbitrary lat/lon to a timezone. There is no
// offline tz database to consult, so resolution is nearest-anchor over real
// IANA zones. The world-clock GRID stays one-city-per-offset (_TZ_CITIES);
// resolution needs many more points, because a wide political zone with only a
// far anchor misroutes everything at its edges — Central European Time spans
// Madrid to Warsaw, and with Paris as the only CET anchor Germany landed on
// London (#28). Several zones therefore carry more than one anchor.
//
// Anchors are chosen so that a change is only ever additive: adding one can
// only alter results near itself, so each is validated against a fixed city
// list (tests/test_almanac_tz_resolution.cjs) that requires the resolved zone
// to match the true zone's UTC offset in BOTH January and July. Checking both
// is what catches a same-offset/different-DST mismatch, e.g. Phoenix standing
// in for Denver.
var _TZ_ANCHORS = [
  // Americas
  [21.31, -157.86, 'Pacific/Honolulu'], [61.22, -149.90, 'America/Anchorage'],
  [34.05, -118.24, 'America/Los_Angeles'], [49.28, -123.12, 'America/Vancouver'],
  [39.74, -104.99, 'America/Denver'], [35.08, -106.65, 'America/Denver'],
  [33.45, -112.07, 'America/Phoenix'], [53.55, -113.49, 'America/Edmonton'],
  [41.88, -87.63, 'America/Chicago'], [32.78, -96.80, 'America/Chicago'],
  [19.43, -99.13, 'America/Mexico_City'],
  [40.71, -74.01, 'America/New_York'], [35.78, -78.64, 'America/New_York'],
  [43.65, -79.38, 'America/Toronto'],
  [4.71, -74.07, 'America/Bogota'], [10.48, -66.90, 'America/Caracas'],
  [-12.05, -77.04, 'America/Lima'], [-16.50, -68.15, 'America/La_Paz'],
  [-33.45, -70.67, 'America/Santiago'], [-23.55, -46.63, 'America/Sao_Paulo'],
  [-34.60, -58.38, 'America/Argentina/Buenos_Aires'],
  [47.56, -52.71, 'America/St_Johns'], [-54.28, -36.51, 'Atlantic/South_Georgia'],
  [37.74, -25.67, 'Atlantic/Azores'],
  // Europe / Africa
  [64.15, -21.94, 'Atlantic/Reykjavik'], [51.51, -0.13, 'Europe/London'],
  [53.35, -6.26, 'Europe/Dublin'], [38.72, -9.14, 'Europe/Lisbon'],
  [40.42, -3.70, 'Europe/Madrid'], [41.39, 2.17, 'Europe/Madrid'],
  [36.72, -4.42, 'Europe/Madrid'], [48.86, 2.35, 'Europe/Paris'],
  [52.52, 13.40, 'Europe/Berlin'], [52.37, 4.90, 'Europe/Amsterdam'],
  [41.90, 12.50, 'Europe/Rome'], [47.37, 8.54, 'Europe/Zurich'],
  [52.23, 21.01, 'Europe/Warsaw'], [59.33, 18.06, 'Europe/Stockholm'],
  [59.91, 10.75, 'Europe/Oslo'], [44.79, 20.45, 'Europe/Belgrade'],
  [37.98, 23.73, 'Europe/Athens'], [60.17, 24.94, 'Europe/Helsinki'],
  [44.43, 26.10, 'Europe/Bucharest'], [50.45, 30.52, 'Europe/Kyiv'],
  [41.01, 28.98, 'Europe/Istanbul'], [55.76, 37.62, 'Europe/Moscow'],
  [59.93, 30.34, 'Europe/Moscow'],
  [6.52, 3.38, 'Africa/Lagos'], [5.60, -0.19, 'Africa/Accra'],
  [30.04, 31.24, 'Africa/Cairo'], [36.75, 3.06, 'Africa/Algiers'],
  [36.81, 10.18, 'Africa/Tunis'],
  [-1.29, 36.82, 'Africa/Nairobi'], [-26.20, 28.05, 'Africa/Johannesburg'],
  [33.57, -7.59, 'Africa/Casablanca'],
  // Asia / Middle East / Oceania
  [35.69, 51.39, 'Asia/Tehran'], [24.71, 46.68, 'Asia/Riyadh'],
  [33.31, 44.36, 'Asia/Baghdad'], [25.29, 51.53, 'Asia/Qatar'],
  [25.20, 55.27, 'Asia/Dubai'], [34.56, 69.21, 'Asia/Kabul'],
  [41.30, 69.24, 'Asia/Tashkent'],
  // The Caucasus (+4, no DST) had no anchor of its own, so Tbilisi fell to
  // Baghdad (+3) and Baku to Tehran (+3:30) — both map dots printed a clock an
  // hour or more off, and both sit inside the asset's +4 polygon, which was
  // right all along.
  [41.69, 44.80, 'Asia/Tbilisi'], [40.41, 49.87, 'Asia/Baku'],
  [24.86, 67.01, 'Asia/Karachi'], [33.68, 73.05, 'Asia/Karachi'],
  [19.08, 72.88, 'Asia/Kolkata'], [28.61, 77.21, 'Asia/Kolkata'],
  // Kolkata sits ~2 deg of longitude from Dhaka across an international border
  // and used to fall to it, a half hour off inside India's own zone.
  [22.57, 88.36, 'Asia/Kolkata'],
  [27.72, 85.32, 'Asia/Kathmandu'],
  [23.81, 90.41, 'Asia/Dhaka'], [13.76, 100.50, 'Asia/Bangkok'],
  [21.03, 105.85, 'Asia/Ho_Chi_Minh'],
  [-6.21, 106.85, 'Asia/Jakarta'], [-5.13, 119.42, 'Asia/Makassar'],
  [1.35, 103.82, 'Asia/Singapore'],
  [22.32, 114.17, 'Asia/Hong_Kong'], [31.23, 121.47, 'Asia/Shanghai'],
  [29.56, 106.55, 'Asia/Shanghai'], [41.80, 123.43, 'Asia/Shanghai'],
  [14.60, 120.98, 'Asia/Manila'], [-31.95, 115.86, 'Australia/Perth'],
  [37.57, 126.98, 'Asia/Seoul'], [35.68, 139.69, 'Asia/Tokyo'],
  [-12.46, 130.85, 'Australia/Darwin'],
  [-34.93, 138.60, 'Australia/Adelaide'], [-27.47, 153.03, 'Australia/Brisbane'],
  [-37.81, 144.96, 'Australia/Melbourne'],
  [-33.87, 151.21, 'Australia/Sydney'], [-36.85, 174.76, 'Pacific/Auckland'],
  // Remote and fractional island zones, matching the map's remote-zone city
  // dots. Fiji and Apia carry anchors of their own even without dots: without
  // them Suva would fall to the new Noumea anchor (+11, an hour off) and
  // Samoa to Pago Pago (across a full-day offset gap).
  [-14.28, -170.70, 'Pacific/Pago_Pago'], [-13.83, -171.77, 'Pacific/Apia'],
  [-8.91, -140.10, 'Pacific/Marquesas'], [-31.68, 128.89, 'Australia/Eucla'],
  [-31.55, 159.08, 'Australia/Lord_Howe'], [-22.28, 166.46, 'Pacific/Noumea'],
  [-29.06, 167.96, 'Pacific/Norfolk'], [-17.77, 177.97, 'Pacific/Fiji'],
  [-43.95, -176.56, 'Pacific/Chatham'], [-21.14, -175.20, 'Pacific/Tongatapu'],
  [1.87, -157.43, 'Pacific/Kiritimati'],
  // Per-polygon map dots (Siberian belts, Greenland outposts, Indian Ocean
  // territories, Antarctic stations). Each dot whose nearest pre-existing
  // anchor lands on the wrong offset carries its own anchor here; the Gdansk
  // guard exists because the Kaliningrad anchor would otherwise capture it
  // (same shadow class as Suva/Apia above). Yangon's anchor also fixes a
  // pre-existing miss: without it Myanmar's +6:30 resolved to Bangkok's +7.
  [53.90, 27.56, 'Europe/Minsk'], [54.71, 20.51, 'Europe/Kaliningrad'],
  [54.35, 18.65, 'Europe/Warsaw'],
  [55.03, 82.92, 'Asia/Novosibirsk'], [52.29, 104.28, 'Asia/Irkutsk'],
  [62.03, 129.73, 'Asia/Yakutsk'], [67.55, 133.39, 'Asia/Vladivostok'],
  [43.12, 131.89, 'Asia/Vladivostok'], [53.02, 158.65, 'Asia/Kamchatka'],
  [64.42, -173.23, 'Asia/Anadyr'],
  [70.49, -21.97, 'America/Scoresbysund'], [76.77, -18.67, 'America/Danmarkshavn'],
  [46.78, -56.17, 'America/Miquelon'],
  [11.62, 92.73, 'Asia/Kolkata'], [16.87, 96.20, 'Asia/Yangon'],
  [-7.31, 72.41, 'Indian/Chagos'], [-12.19, 96.83, 'Indian/Cocos'],
  [-13.28, -176.17, 'Pacific/Wallis'], [28.21, -177.38, 'Pacific/Midway'],
  [-77.85, 166.67, 'Antarctica/McMurdo'], [-72.01, 2.53, 'Antarctica/Troll'],
  [-69.00, 39.58, 'Antarctica/Syowa'], [-67.60, 62.87, 'Antarctica/Mawson'],
  [-68.60, 78.20, 'Antarctica/Davis'], [-78.46, 106.84, 'Antarctica/Vostok'],
  [-66.28, 110.53, 'Antarctica/Casey'], [-66.66, 140.00, 'Antarctica/DumontDUrville'],
  [-67.57, -68.13, 'Antarctica/Rothera'], [-64.77, -64.05, 'Antarctica/Palmer']
];

// Longitude is compared in RAW degrees, deliberately not scaled by cos(lat).
// Scaling it is what a true surface distance wants, and it is wrong here:
// timezones are longitude bands, so shrinking the longitude term makes the one
// axis that actually determines the answer count for less, and the shrink grows
// without bound toward the poles. At Tromso's 69.7°N cos(lat) is 0.35, so being
// 6° of longitude adrift — a whole zone and a half — scored as 2°, and pure
// latitude proximity handed northern Norway to Helsinki, an hour east. Removing
// the factor also fixed Kiruna, Beijing and Tashkent, and regressed nothing.
function _almTzForLocation(lat, lon) {
  var best = null, bestD = Infinity;
  for (var i = 0; i < _TZ_ANCHORS.length; i++) {
    var a = _TZ_ANCHORS[i];
    var dlat = lat - a[0];
    var dlon = lon - a[1];
    var d = dlat * dlat + dlon * dlon;
    if (d < bestD) { bestD = d; best = a[2]; }
  }
  return best;
}

var _almSelectedTz = null; // null = local timezone

// A card's light, from the Sun's real height at the city (not the clock's hour: a June midnight in Reykjavik is
// twilight, a December 7:30 in Tokyo is day): day above the horizon, dawn or dusk down to nautical twilight
// (dawn while the Sun is rising), night below. A zone with no known place falls back to its hour.
var ALM_TZ_DARK_ALT = -12, ALM_TZ_RISE_PROBE_MS = 600000;
var ALM_TZ_HOUR_OPTS = { hour: 'numeric', hour12: false };
function _almTzPlace(tz) {
  for (var i = 0; i < _TZ_CITIES.length; i++) if (_TZ_CITIES[i].tz === tz) return { lat: _TZ_CITIES[i].lat, lon: _TZ_CITIES[i].lon };
  var z = typeof _skyZonePlace === 'function' ? _skyZonePlace(tz) : null;
  return z ? { lat: z[0], lon: z[1] } : null;
}
function _almTzPhase(tz, now) {
  var p = _almTzPlace(tz);
  if (p) {
    var alt = _sunPosition(now, p.lat, p.lon).altitude;
    if (alt >= 0) return 'day';
    if (alt < ALM_TZ_DARK_ALT) return 'night';
    return _sunPosition(new Date(now.getTime() + ALM_TZ_RISE_PROBE_MS), p.lat, p.lon).altitude > alt ? 'dawn' : 'dusk';
  }
  var h = 0;
  try { h = parseInt(_tzFmt(tz, ALM_TZ_HOUR_OPTS, 'en-US').format(now)); } catch (e) {}
  return (h < 5 || h >= 21) ? 'night' : h < 8 ? 'dawn' : h < 18 ? 'day' : 'dusk';
}

function _initTzClock(now) {
  var pillsEl = document.getElementById('almanac-tz-pills');
  if (!pillsEl) return;

  // The clocks are the reader's own: the place's (lit), this device's when it
  // differs, and the ones they added, west to east ("when we pop the custom
  // one in be sure to put it in the right position", Eric). The curated
  // cities are offered to add, not all shown at once.
  var targetTz = _almSelectedTz || _almDisplayTz();
  var focused = _almTzFocusKey(pillsEl);
  var view = _almClockView();
  var cards = _almClockShown(_almClockCards(targetTz, now), view);
  var localMatch = _almClockLit(cards, targetTz, now);
  _almClockViewPaint(view);

  // Render city cards with times
  var html = '';
  if (view === 'saved' && !_almClocks().length) {
    html += '<p class="alm-tz-hint">' + _almEsc(t('alm_clock_hint_empty')) + '</p>';
  }
  for (var i = 0; i < cards.length; i++) {
    var tzc = cards[i];
    var isActive = (i === localMatch);
    var tzTime = '';
    try { tzTime = _tzFmt(tzc.tz, ALM_TZ_TIME_OPTS).format(now); } catch(e) { continue; }
    var utcOff = _almTzOffsetLabel(tzc.tz, now);
    var phase = _almTzPhase(tzc.tz, now);
    // Sun: solid unicode; moon: CSS crescent (the unicode moons render as
    // thin outlines at small sizes)
    var glyphHtml = phase === 'night'
      ? '<span class="alm-tz-glyph alm-glyph-moon" aria-hidden="true"></span>'
      : '<span class="alm-tz-glyph" aria-hidden="true">☀︎</span>';
    var pick = '_almSelectTz(\'' + tzc.tz + '\')';
    html += '<div class="alm-tz-city-card alm-tz-' + phase + (isActive ? ' alm-tz-city-active' : '') + '" role="button" tabindex="0" data-tz="' + tzc.tz + '"' +
      ' onclick="' + pick + '" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();' + pick + '}">';
    html += glyphHtml;
    html += '<span class="alm-tz-city-name" title="' + _almEsc(tzc.label) + '">' + _almEsc(tzc.label) + '</span>';
    html += '<span class="alm-tz-city-time">' + tzTime + '</span>';
    html += '<span class="alm-tz-city-offset">' + utcOff + '</span>';
    // The place's own clock is always here; every other can be kept or let go.
    if (!tzc.local) {
      var saveLabel = _almEsc(t('alm_clock_save', { city: tzc.label }));
      html += '<button type="button" class="alm-tz-star' + (tzc.saved ? ' on' : '') + '" aria-pressed="' + !!tzc.saved + '" data-tz="' + tzc.tz + '"' +
        ' onclick="event.stopPropagation();_almClockToggle(\'' + tzc.tz + '\')" onkeydown="event.stopPropagation()"' +
        ' aria-label="' + saveLabel + '" title="' + saveLabel + '">' + ALM_STAR_SVG + '</button>';
    }
    html += '</div>';
  }
  // Add a clock: a sheet of every zone the Almanac knows; the one picked is kept.
  html += '<button type="button" class="alm-tz-add" onclick="_almClockSheetOpen(this)">+ ' + _almEsc(t('alm_clock_add')) + '</button>';
  pillsEl.innerHTML = html;
  _almTzFocusRestore(pillsEl, focused);

  // Draw the clock
  _drawTzClock(now);
}

// The reader's saved clocks, kept with the person: zone names, in the order
// saved. (The key is the one added clocks have always used, so they are saved
// ones now.) Which of the two views is showing is kept beside them.
var _ALM_CLOCKS_KEY = SK.ALM_CLOCKS;
var _ALM_CLOCKS_VIEW_KEY = SK.ALM_CLOCKS_VIEW;
var ALM_CLOCKS_VIEWS = ['all', 'saved'];
var ALM_TZ_NAME_RE = /^[A-Za-z0-9_+\/-]+$/;   // an IANA zone name, and nothing that could leave an attribute
function _almClocks() {
  try { var v = JSON.parse(localStorage.getItem(_ALM_CLOCKS_KEY)); return Array.isArray(v) ? v.filter(function (z) { return typeof z === 'string' && ALM_TZ_NAME_RE.test(z); }) : []; }
  catch (e) { return []; }
}
function _almSetClocks(list) {
  _prefWrite(_ALM_CLOCKS_KEY, JSON.stringify(list));
  _initTzClock(_almFocusInstant());
}
function _almClockAdd(tz) {
  if (!tz) return;
  var list = _almClocks();
  if (list.indexOf(tz) < 0) list.push(tz);
  _almSetClocks(list);
}
function _almClockRemove(tz) {
  // A clock let go while it is the one shown returns the big clock to the place's own.
  if (_almClockView() === 'saved' && _almSelectedTz === tz) _almSelectedTz = null;
  _almSetClocks(_almClocks().filter(function (z) { return z !== tz; }));
}
function _almClockToggle(tz) { if (_almClocks().indexOf(tz) < 0) _almClockAdd(tz); else _almClockRemove(tz); }
// Saved clocks, or All of them; All until the reader chooses.
function _almClockView() {
  try { var v = localStorage.getItem(_ALM_CLOCKS_VIEW_KEY); return ALM_CLOCKS_VIEWS.indexOf(v) >= 0 ? v : 'all'; }
  catch (e) { return 'all'; }
}
function _almClockSetView(view) {
  if (ALM_CLOCKS_VIEWS.indexOf(view) < 0) return;
  _prefWrite(_ALM_CLOCKS_VIEW_KEY, view);
  // The big clock never shows a zone the list under it does not: back to the place's own.
  if (view === 'saved' && _almSelectedTz && _almClocks().indexOf(_almSelectedTz) < 0) _almSelectedTz = null;
  // The switch is above the cards that change in number, so it stays where it is; a page that was moved by what the
  // cards gained or lost would move the switch under the finger that pressed it (kept in place all the same).
  _almKeepInPlace(document.getElementById('almanac-tz-view'), function () {
    _initTzClock(_almFocusInstant());
    if (typeof _drawSunMap === 'function') _drawSunMap();
  });
}
function _almKeepInPlace(anchor, change) {
  var root = typeof _almSecBarScroller === 'function' ? _almSecBarScroller() : null;
  if (!anchor || !root) { change(); return; }
  var before = anchor.getBoundingClientRect().top;
  change();
  var moved = anchor.getBoundingClientRect().top - before;
  if (moved) root.scrollTop += moved;
}
// The grid is drawn again on a toggle and each minute: a keyboard user's place
// in it (a card or its star, by zone) is found again afterwards.
function _almTzFocusKey(host) {
  var a = document.activeElement;
  if (!a || !host.contains(a) || !a.getAttribute('data-tz')) return null;
  return { tz: a.getAttribute('data-tz'), star: a.classList.contains('alm-tz-star') };
}
function _almTzFocusRestore(host, key) {
  if (!key) return;
  var all = host.querySelectorAll('[data-tz="' + key.tz + '"]'), pick = null;
  for (var i = 0; i < all.length; i++) if (all[i].classList.contains('alm-tz-star') === key.star) pick = all[i];
  if (pick) pick.focus({ preventScroll: true });
}
// The two-way switch under the clocks, the Regional/Worldwide pill's look.
var ALM_STAR_SVG = '<svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M12 3.5l2.4 5.2 5.6.6-4.2 3.8 1.2 5.6L12 15.8l-5 2.9 1.2-5.6L4 9.3l5.6-.6z"/></svg>';
function _almClockViewPaint(view) {
  var host = document.getElementById('almanac-tz-view');
  if (!host) return;
  var html = '<div class="alm-scope-seg" role="tablist" aria-label="' + _almEsc(t('alm_clock_view_label')) + '">';
  ALM_CLOCKS_VIEWS.forEach(function (v) {
    html += '<button type="button" class="alm-scope-btn' + (v === view ? ' active' : '') + '" role="tab" aria-selected="' + (v === view) + '"' +
      ' onclick="_almClockSetView(\'' + v + '\')">' + _almEsc(t(v === 'saved' ? 'alm_clock_saved' : 'all')) + '</button>';
  });
  html += '</div>';
  if (host._almHtml !== html) { host.innerHTML = html; host._almHtml = html; }
}

// A clock's time, and its zone's offset from UTC now: "UTC+5:30 · IST". The
// short name only when it is a real abbreviation; a GMT/UTC alias (GMT+8,
// UTC-5) would only repeat the offset.
var ALM_TZ_TIME_OPTS = { hour: 'numeric', minute: '2-digit' };   // the hour cycle is the language's own, as the header's is
function _almTzOffsetLabel(tz, now) {
  var out = '';
  try {
    var diffMin = _tzUtcOffsetMin(tz, now);
    var absH = Math.floor(Math.abs(diffMin) / 60), absM = Math.abs(diffMin) % 60;
    out = 'UTC' + (diffMin >= 0 ? '+' : '\u2212') + absH + (absM ? ':' + (absM < 10 ? '0' : '') + absM : '');
    var znp = _tzFmt(tz, { timeZoneName: 'short', hour: 'numeric' }).formatToParts(now);
    for (var i = 0; i < znp.length; i++) {
      if (znp[i].type !== 'timeZoneName') continue;
      var zn = znp[i].value;
      if (zn && !/^(GMT|UTC)([+\u2212-]|$)/.test(zn)) out += ' \u00b7 ' + zn;
      break;
    }
  } catch (e) {}
  return out;
}
// A zone's own city: the IANA name's last part ("Buenos Aires").
function _almTzSegment(tz) { return (String(tz || '').split('/').pop() || String(tz || '')).replace(/_/g, ' '); }
// A zone's name on a clock: a curated city's, in the reader's language, else its own city.
function _almTzCityLabel(tz) {
  for (var i = 0; i < _TZ_CITIES.length; i++) if (_TZ_CITIES[i].tz === tz) return t('alm_city_' + _TZ_CITIES[i].key);
  return _almTzSegment(tz);
}

// Add a clock ("show the full list of tiles and a search box", Eric): a sheet
// with a search on top and every zone the Almanac knows below it (the curated
// cities and the zones the map resolves places to), west to east, each with
// its time now; typing filters, a tap adds. On a phone it stands on the
// keyboard, as the tables' sheets do.
var _almClockSheetEl = null;
function _almClockZones(now) {
  var shown = {}, seen = {}, out = [];
  _almClockShown(_almClockCards(_almSelectedTz || _almDisplayTz(), now), _almClockView()).forEach(function (c) { shown[c.tz] = 1; });
  function add(tz) {
    if (shown[tz] || seen[tz]) return;
    seen[tz] = 1;
    var off;
    try { off = _tzUtcOffsetMin(tz, now); } catch (e) { return; }
    var label = _almTzCityLabel(tz);
    out.push({ tz: tz, label: label, off: off, hay: (label + ' ' + tz.replace(/_/g, ' ')).toLowerCase() });
  }
  _TZ_CITIES.forEach(function (c) { add(c.tz); });
  _TZ_ANCHORS.forEach(function (a) { add(a[2]); });
  return out.sort(function (a, b) { return a.off - b.off || cmpText(a.label, b.label); });
}
function _almClockSheetOpen(btn) {
  _almClockSheetClose();
  var view = document.getElementById('almanac-view');
  if (!view) return;
  var now = _almFocusInstant(), zones = _almClockZones(now), label = _almEsc(t('alm_clock_add'));
  zones.forEach(function (z) {
    try { z.time = _tzFmt(z.tz, ALM_TZ_TIME_OPTS).format(now); } catch (e) { z.time = ''; }
    z.sub = z.time + ' \u00b7 ' + _almTzOffsetLabel(z.tz, now);
  });
  var scrim = document.createElement('div');
  scrim.className = 'tk-scrim';
  var sheet = document.createElement('div');
  sheet.className = 'tk-pop tk-sheet alm-clock-sheet';
  sheet.setAttribute('role', 'dialog');
  sheet.setAttribute('aria-label', t('alm_clock_add'));
  sheet.innerHTML = '<input type="search" class="tk-search" placeholder="' + _almEsc(t('alm_clock_search')) + '" aria-label="' + _almEsc(t('alm_clock_search')) + '" autocomplete="off">' +
    '<div class="tk-list" role="listbox" aria-label="' + label + '"></div>';
  view.appendChild(scrim);
  view.appendChild(sheet);
  var q = sheet.querySelector('.tk-search'), list = sheet.querySelector('.tk-list');
  function draw() {
    var f = q.value.trim().toLowerCase(), h = '';
    zones.forEach(function (z) {
      if (f && z.hay.indexOf(f) < 0) return;
      h += '<button type="button" role="option" class="tk-opt" data-tz="' + _almEsc(z.tz) + '"><span>' + _almEsc(z.label) + '</span>' +
        '<span class="tk-opt-sub" dir="ltr">' + _almEsc(z.sub) + '</span></button>';
    });
    list.innerHTML = h || '<p class="tk-pop-hint">' + _almEsc(t('tb_no_match')) + '</p>';
  }
  draw();
  q.addEventListener('input', draw);
  list.addEventListener('click', function (e) {
    var b = e.target.closest('.tk-opt');
    if (!b) return;
    _almClockSheetClose();
    _almClockAdd(b.getAttribute('data-tz'));
  });
  // Escape closes the sheet, never the Almanac behind it (app.js closes that on an Escape that reaches it).
  sheet.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); _almClockSheetClose(btn); } });
  scrim.addEventListener('click', function () { _almClockSheetClose(btn); });
  _almClockSheetEl = { sheet: sheet, scrim: scrim };
  _almSheetAboveKeyboard(sheet);
  q.focus({ preventScroll: true });
}
// Closed, focus back on the button that opened it (when it is still there).
function _almClockSheetClose(returnTo) {
  if (!_almClockSheetEl) return;
  if (_almClockSheetEl.sheet._almUnfit) _almClockSheetEl.sheet._almUnfit();
  _almClockSheetEl.sheet.remove();
  _almClockSheetEl.scrim.remove();
  _almClockSheetEl = null;
  if (returnTo && returnTo.isConnected) returnTo.focus({ preventScroll: true });
}
// A sheet stands on the bottom of the layout viewport, which an iPhone's
// keyboard covers: it would type into a box nobody can see ("text box is
// stuck to bottom of page and I don't see it", Eric). While the keyboard is
// up, the sheet stands on the top of the keyboard instead, and fits above it.
// Shared with the tables' sheets (almanac-tables.js); the fitting itself is
// the shell's (app.js), which Settings' sheets use too.
function _almSheetAboveKeyboard(pop) {
  pop._almUnfit = _sheetAboveKeyboard(pop);
}
// The cards: the curated world tour (every city in _TZ_CITIES), then what the
// reader brings to it: the place's zone and the device's when no card keeps
// that offset already, and the clocks they added. One each, west to east by
// offset now. The place's own city, when it is a curated one, carries the
// place's name.
function _almClockCards(targetTz, now) {
  var out = [], seen = {}, offs = {}, home = _almDisplayTz(), named = _getLocation().stored, saved = _almClocks();
  function add(tz, onlyIfNewOffset) {
    if (!tz || seen[tz]) return;
    var off = 0;
    try { off = _tzUtcOffsetMin(tz, now); } catch (e) { return; }
    if (onlyIfNewOffset && offs[off]) {
      // The chosen place keeps its name on the card for its time, not a
      // curated city's that happens to share the offset.
      if (tz === home && named) {
        for (var i = 0; i < out.length; i++) if (out[i].off === off) { out[i].tz = tz; out[i].label = _almTzCardLabel(tz); break; }
        seen[tz] = 1;
      }
      return;
    }
    seen[tz] = 1; offs[off] = 1;
    out.push({ tz: tz, saved: saved.indexOf(tz) >= 0, off: off,
      label: tz === home && named ? _almTzCardLabel(tz) : _almTzCityLabel(tz) });
  }
  _TZ_CITIES.forEach(function (c) { add(c.tz); });
  add(home, true);
  add(targetTz, true);
  add(_almDeviceTz(), true);
  saved.forEach(function (tz) { add(tz); });
  out.sort(function (a, b) { return a.off - b.off; });
  // The place's own clock: the card that keeps its time. Always shown, never let go.
  var li = _almClockLit(out, home, now);
  if (li >= 0) out[li].local = true;
  return out;
}
// What a view shows: every card, or the place's own and the saved ones.
function _almClockShown(cards, view) {
  return view === 'saved' ? cards.filter(function (c) { return c.local || c.saved; }) : cards;
}
// The card a zone lights: its own, else the first keeping the same offset now.
function _almClockLit(cards, tz, now) {
  var off = null;
  for (var i = 0; i < cards.length; i++) if (cards[i].tz === tz) return i;
  try { off = _tzUtcOffsetMin(tz, now); } catch (e) { return -1; }
  for (var j = 0; j < cards.length; j++) if (cards[j].off === off) return j;
  return -1;
}

// The name on a card for a zone that is not one of the curated cities: the
// place the person actually picked, trimmed to its first part ("Eucla, Western
// Australia, Australia" is a card label, not a paragraph), falling back to the
// IANA zone's own city segment when nothing was named.
function _almTzCardLabel(tz) {
  var name = (_getLocation().name || '').split(',')[0].trim();
  return name || _almTzSegment(tz);
}

// A clock tapped is shown on the big clock face and its zone on the map. The
// place stays where it was chosen: the clocks are the reader's friends and
// family elsewhere, not a way to move house (the map and the search are).
function _almSelectTz(tz) {
  _almSelectedTz = tz;
  _initTzClock(_almFocusInstant());
  if (typeof _drawSunMap === 'function') _drawSunMap();
}

function _drawTzClock(now) {
  var canvas = document.getElementById('almanac-tz-clock');
  if (!canvas) return;
  var dpr = window.devicePixelRatio || 1;
  var size = 160;
  canvas.width = size * dpr;
  canvas.height = size * dpr;
  canvas.style.width = size + 'px';
  canvas.style.height = size + 'px';
  var ctx = canvas.getContext('2d');
  ctx.scale(dpr, dpr);

  // The zone the lit card shows: the one picked, else the place's (named for
  // it below), else this device's. It read the device's zone under the
  // place's name before.
  var tz = _almSelectedTz || _almDisplayTz();
  var tzLabel = '', tzCityKey = '';
  for (var i = 0; i < _TZ_CITIES.length; i++) {
    if (_TZ_CITIES[i].tz === tz) { tzLabel = t('alm_city_' + _TZ_CITIES[i].key); tzCityKey = _TZ_CITIES[i].key; break; }
  }
  // If the user searched a specific city whose timezone matches, use their city name
  var storedLoc = _getLocation();
  if (storedLoc.name && (!_almSelectedTz || _almSelectedTz === tz)) {
    var cityOnly = storedLoc.name.split(',')[0].trim();
    if (cityOnly) { if (cityOnly !== tzLabel) tzCityKey = ''; tzLabel = cityOnly; }
  }

  // Get time in selected timezone (the clock ticks on the second; see _startTzClock)
  var h24 = 0, mins = 0, secs = 0;
  try {
    h24 = parseInt(_tzFmt(tz, { hour: 'numeric', hour12: false }).format(now));
    mins = parseInt(_tzFmt(tz, { minute: '2-digit' }).format(now).replace(/[^0-9]/g, ''));
    secs = now.getSeconds() + now.getMilliseconds() / 1000;
  } catch(e) { return; }
  var isNight = h24 < 6 || h24 >= 20;

  var cx = size / 2, cy = size / 2, r = size / 2 - 12;

  // Clock face
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.fillStyle = isNight ? 'rgba(10,14,26,0.8)' : 'rgba(30,35,50,0.6)';
  ctx.fill();
  ctx.strokeStyle = 'rgba(245,158,11,0.3)';
  ctx.lineWidth = 1.5;
  ctx.stroke();

  // Hour markers
  for (var i = 0; i < 12; i++) {
    var angle = (i * 30 - 90) * DEG_TO_RAD;
    var isMajor = i % 3 === 0;
    var outerR = r - 4;
    var innerR = isMajor ? r - 14 : r - 9;
    ctx.beginPath();
    ctx.moveTo(cx + Math.cos(angle) * innerR, cy + Math.sin(angle) * innerR);
    ctx.lineTo(cx + Math.cos(angle) * outerR, cy + Math.sin(angle) * outerR);
    ctx.strokeStyle = isMajor ? 'rgba(245,158,11,0.6)' : 'rgba(200,200,200,0.25)';
    ctx.lineWidth = isMajor ? 2 : 1;
    ctx.stroke();
  }

  // Resolve CSS colors (cached — theme never changes without page reload)
  if (!_tzClockColors) {
    var textColor = '#e0e0e0', amberColor = '#f59e0b';
    try {
      var cs = getComputedStyle(canvas);
      var cv = cs.getPropertyValue('--text').trim();
      if (cv) textColor = cv;
      var av = cs.getPropertyValue('--amber').trim();
      if (av) amberColor = av;
    } catch(e) {}
    _tzClockColors = { text: textColor, amber: amberColor };
  }
  var textColor = _tzClockColors.text;
  var amberColor = _tzClockColors.amber;

  // Hour hand
  var hourAngle = ((h24 % 12) + mins / 60) * 30 - 90;
  var hourRad = hourAngle * DEG_TO_RAD;
  ctx.beginPath();
  ctx.moveTo(cx, cy);
  ctx.lineTo(cx + Math.cos(hourRad) * (r * 0.5), cy + Math.sin(hourRad) * (r * 0.5));
  ctx.strokeStyle = textColor;
  ctx.lineWidth = 3;
  ctx.lineCap = 'round';
  ctx.stroke();

  // Minute hand
  var minAngle = (mins + secs / 60) * 6 - 90;
  var minRad = minAngle * DEG_TO_RAD;
  ctx.beginPath();
  ctx.moveTo(cx, cy);
  ctx.lineTo(cx + Math.cos(minRad) * (r * 0.72), cy + Math.sin(minRad) * (r * 0.72));
  ctx.strokeStyle = textColor;
  ctx.lineWidth = 1.5;
  ctx.stroke();

  // Second hand: gliding on its own element where the browser can turn one,
  // drawn here (on the tick) where it cannot.
  if (_almTzHandSync(now)) secs = null;
  if (secs !== null) {
    var secAngle = secs * 6 - 90;
    var secRad = secAngle * DEG_TO_RAD;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + Math.cos(secRad) * (r * 0.78), cy + Math.sin(secRad) * (r * 0.78));
    ctx.strokeStyle = 'rgba(245,158,11,0.6)';
    ctx.lineWidth = 0.8;
    ctx.stroke();
  }

  // Center dot
  ctx.beginPath();
  ctx.arc(cx, cy, 3, 0, Math.PI * 2);
  ctx.fillStyle = amberColor;
  ctx.fill();

  // Time text below clock
  var labelEl = document.getElementById('almanac-tz-label');
  if (labelEl) {
    var parts = [];
    try {
      parts = _tzFmt(tz, { hour: 'numeric', minute: '2-digit', second: '2-digit' }).formatToParts(now);
    } catch(e) {}
    var hm = '', sec = '', ampm = '';
    for (var pi = 0; pi < parts.length; pi++) {
      var pt = parts[pi];
      if (pt.type === 'second') sec = pt.value;
      else if (pt.type === 'dayPeriod') ampm = pt.value;
      else if (pt.type === 'hour' || pt.type === 'minute') hm += pt.value;
      else if (pt.type === 'literal' && sec === '' && hm) hm += pt.value.trim() === '' ? '' : (pi < parts.length - 1 && parts[pi+1].type !== 'dayPeriod' ? pt.value : '');
    }
    hm = hm.replace(/:$/, '');
    if (sec.length === 1) sec = '0' + sec;   // two digits, always: a lone '0' is not a second
    var dateStr = '';
    try {
      dateStr = _tzFmt(tz, { weekday: 'short', month: 'short', day: 'numeric' }).format(now);
    } catch(e) {}
    // Timezone abbreviation (PST, CET, GMT+8...) — encyclopedic honesty
    var tzAbbr = '';
    try {
      var tzp = _tzFmt(tz, { timeZoneName: 'short', hour: 'numeric' }).formatToParts(now);
      for (var ti = 0; ti < tzp.length; ti++) if (tzp[ti].type === 'timeZoneName') tzAbbr = tzp[ti].value;
    } catch(e) {}
    // Only a real abbreviation (PST, JST, CET) earns a slot next to the city
    // name; a GMT/UTC offset alias (GMT, GMT+4, UTC-5) says nothing new.
    if (/^(GMT|UTC)([+−-]|$)/.test(tzAbbr)) tzAbbr = '';
    // The city's name links its article when it is a curated city's own name; the
    // place's name ("Mumbai, Maharashtra" trimmed) links only when it is that city.
    var tzNameHtml = (tzLabel ? (tzCityKey ? _alLink('city:' + tzCityKey, _almEsc(tzLabel)) : _almEsc(tzLabel)) : '') + (tzAbbr ? ' \u00b7 ' + _almEsc(tzAbbr) : '');
    // Only rebuild the shell when needed; the flip card ticks per second
    var secEl = document.getElementById('alm-clock-sec');
    if (!secEl || labelEl.dataset.tz !== tz) {
      labelEl.dataset.tz = tz;
      labelEl.innerHTML =
        '<div class="alm-clock-time"><span class="alm-clock-hm" id="alm-clock-hm"></span>' +
          '<span class="alm-clock-sec" id="alm-clock-sec"></span>' +
          '<span class="alm-clock-ampm" id="alm-clock-ampm">' + ampm + '</span></div>' +
        '<div class="alm-clock-date" id="alm-clock-date">' + dateStr + '</div>' +
        '<div class="alm-clock-sub"><span id="alm-clock-tzname" data-h="' + _almEsc(tzNameHtml) + '">' + tzNameHtml + '</span></div>';
      _rollDigitStr(document.getElementById('alm-clock-hm'), hm);
      _rollDigitStr(document.getElementById('alm-clock-sec'), sec);
    } else {
      _rollDigitStr(document.getElementById('alm-clock-hm'), hm);
      var apEl = document.getElementById('alm-clock-ampm');
      if (apEl && apEl.textContent !== ampm) apEl.textContent = ampm;
      var dEl = document.getElementById('alm-clock-date');
      if (dEl && dEl.textContent !== dateStr) dEl.textContent = dateStr;
      var tnEl = document.getElementById('alm-clock-tzname');
      if (tnEl && tnEl.getAttribute('data-h') !== tzNameHtml) { tnEl.setAttribute('data-h', tzNameHtml); tnEl.innerHTML = tzNameHtml; }
      _rollDigitStr(document.getElementById('alm-clock-sec'), sec);
    }
  }
}

// Render/roll a clock string (seconds "42", or the hours:minutes "9:07") as
// independent digit columns: each digit is its own clipped roll column, each
// non-digit (the colon) a static separator. Column-count agnostic, so the same
// per-digit roll drives hours, minutes and seconds alike. The shell is rebuilt
// only when the column PATTERN changes -- e.g. 9:59 → 10:00 gains an hour digit
// -- so an ordinary tick just rolls the digits that actually changed, and
// _tickDigit's leak clamp keeps each column at ≤2 layers forever.
function _rollDigitStr(el, str) {
  if (!el) return;
  str = '' + str;
  var pattern = str.replace(/[0-9]/g, '#');
  if (el.dataset.pat !== pattern) {
    el.dataset.pat = pattern;
    var shell = '';
    for (var i = 0; i < str.length; i++) {
      var ch = str.charAt(i);
      if (ch >= '0' && ch <= '9') shell += '<span class="alm-clock-sec-col"><span class="alm-clock-sec-d">' + ch + '</span></span>';
      else shell += '<span class="alm-clock-sep">' + ch + '</span>';
    }
    el.innerHTML = shell;
    return;
  }
  var cols = el.querySelectorAll('.alm-clock-sec-col');
  var ci = 0;
  for (var j = 0; j < str.length; j++) {
    var c = str.charAt(j);
    if (c >= '0' && c <= '9') { _tickDigit(cols[ci], c); ci++; }
  }
}

// Animate one clock digit column (seconds, minutes or hours): the old value
// slides/fades up and out, the new value rises in from below — a clean counting
// tick, transform+opacity only (no layout shift; the column clips the vertical
// travel). Honours prefers-reduced-motion by swapping the text instantly.
// Called per digit so a column only animates when ITS value changes.
function _tickDigit(colEl, ch) {
  if (!colEl) return;
  var digits = colEl.querySelectorAll('.alm-clock-sec-d');
  // Leak clamp: at any instant we want at most two layers — the current digit
  // plus one outgoing mid-animation. querySelectorAll returns document order,
  // so the LAST span is always the authoritative current value; earlier spans
  // are outgoing layers. Drop everything older than those two so a missed
  // animationend (backgrounded tab, interrupted transition) can never stack up
  // permanent inline spans and grow the clock horizontally.
  for (var i = 0; i < digits.length - 2; i++) {
    if (digits[i].parentNode) digits[i].parentNode.removeChild(digits[i]);
  }
  var cur = digits.length ? digits[digits.length - 1] : null;
  if (!cur) { colEl.innerHTML = '<span class="alm-clock-sec-d">' + ch + '</span>'; return; }
  // Reading the last span (not the first) is what stops per-frame stacking:
  // once the incoming digit is appended it becomes `cur`, and every remaining
  // RAF frame this second short-circuits here instead of appending again.
  if (cur.textContent === ch) return;
  var reduce = false;
  try { reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) {}
  if (reduce) { cur.textContent = ch; return; }
  var incoming = document.createElement('span');
  incoming.className = 'alm-clock-sec-d alm-sec-in';
  incoming.textContent = ch;
  incoming.addEventListener('animationend', function () { incoming.classList.remove('alm-sec-in'); }, { once: true });
  cur.classList.add('alm-sec-out');
  cur.addEventListener('animationend', function () { if (cur.parentNode) cur.parentNode.removeChild(cur); }, { once: true });
  colEl.appendChild(incoming);
}


// Cached Intl.DateTimeFormat objects — avoid 180+ allocations/sec in the RAF
// loop. Constructing a formatter costs ~1ms; .format() on a cached one is
// microseconds, so every per-frame path (travel clock, head cards, the dock's
// readouts) must come through here rather than calling toLocale*String, each
// of which builds a fresh formatter internally. tz may be null/undefined for
// the device zone; lang overrides the UI language (e.g. the offset math needs
// 'en-US' for a parseable date string).
var _tzFmtCache = {};
function _tzFmt(tz, opts, lang) {
  lang = lang || ((typeof _currentLang !== 'undefined') ? _currentLang : 'en');
  // JSON key, not Object.values().join: two option sets with different keys
  // but the same values ("numeric,2-digit") must not share a formatter.
  var key = lang + '|' + (tz || '') + '|' + JSON.stringify(opts);
  if (!_tzFmtCache[key]) {
    var o = Object.assign({}, opts);
    if (tz) o.timeZone = tz;
    _tzFmtCache[key] = new Intl.DateTimeFormat(lang, o);
  }
  return _tzFmtCache[key];
}

// The second hand sweeps once a minute, continuously ("Clock should glide
// seconds not pop", Eric): a Web Animation on a transform, which the
// compositor runs with no script per frame. Motion reduced, it steps once a
// second instead. Paused with the Almanac's other loops; set to the clock
// again on each tick when it has drifted.
var ALM_TZ_SWEEP_MS = 60000;
var ALM_TZ_SWEEP_STEPS = 60;
var ALM_TZ_DRIFT_MS = 40;
function _almTzHandSync(now) {
  var hand = document.getElementById('almanac-tz-hand');
  if (!hand || typeof hand.animate !== 'function') return false;
  var reduce = _almReduceMotion();
  if (!hand._anim || hand._animReduce !== reduce) {
    if (hand._anim) hand._anim.cancel();
    hand._anim = hand.animate([{ transform: 'rotate(0deg)' }, { transform: 'rotate(360deg)' }],
      { duration: ALM_TZ_SWEEP_MS, iterations: Infinity, easing: reduce ? 'steps(' + ALM_TZ_SWEEP_STEPS + ', end)' : 'linear' });
    hand._animReduce = reduce;
  }
  var want = (now.getSeconds() * 1000 + now.getMilliseconds()) % ALM_TZ_SWEEP_MS;
  var at = hand._anim.currentTime % ALM_TZ_SWEEP_MS;
  // It glides only at the pace of the clock (real time, or the focus moving at 1x): at any other pace, or held, it stands at the second.
  var glides = !_almFocus || _almRate === 1;
  if (!glides) { hand._anim.pause(); hand._anim.currentTime = want; return true; }
  if (hand._anim.playState !== 'running' || Math.abs(at - want) > ALM_TZ_DRIFT_MS) hand._anim.currentTime = want;
  if (hand._anim.playState !== 'running') hand._anim.play();
  return true;
}
function _almTzHandPause() {
  var hand = document.getElementById('almanac-tz-hand');
  if (hand && hand._anim) hand._anim.pause();
}

// The clock's tick: the face, the digits and the cards, once a second.
var _tzClockRAF = null;
var _tzClockFrame = null;
var _tzClockColors = null;
var _tzGridMinute = -1;
// The world clock ticks once a second, on the second, like a quartz watch:
// a sweeping hand redrew it every frame, the largest idle cost left on a
// phone once the sky stopped animating.
var _TZ_CLOCK_TICK_MS = 1000;
// The face and the cards are drawn only while the clocks are on screen: out of sight they stay as they were, and are
// drawn at the time they have reached when they come back (the second's tick, a card grid a minute stale, are
// not worth a phone's main thread under a page nobody is looking at them on).
var _tzClockInView = true;
var _tzClockObs = null;
function _tzWatchView() {
  if (_tzClockObs) { _tzClockObs.disconnect(); _tzClockObs = null; }
  var wrap = document.querySelector('.alm-tz-wrap');
  _tzClockInView = true;
  if (!wrap || typeof IntersectionObserver !== 'function') return;
  _tzClockObs = new IntersectionObserver(function (entries) {
    var on = entries[entries.length - 1].isIntersecting, was = _tzClockInView;
    _tzClockInView = on;
    if (!on) _tzClockHalt();   // out of sight: no tick, no frame, the hand stands
    else if (!was && _almanacOpen && !_almanacLoopsHeld) _tzClockRun();   // the face at the time it has reached (the cards only if a minute has turned), and the tick again
  });
  _tzClockObs.observe(wrap);
}
// The clocks read the focused instant: the time travelled to, or this very moment. The face and the digits each call; the
// cards (one DOM rebuild) only when the minute they show has turned.
function _tzClockTick(at) {
  var now = at || _almFocusInstant(), minute = Math.floor(now.getTime() / ALM_MINUTE_MS);
  if (_tzClockInView) {
    _drawTzClock(now);
    // City cards rendered once and went stale within minutes: refresh the grid on each minute rollover.
    if (minute !== _tzGridMinute) { _tzGridMinute = minute; _initTzClock(now); }
  }
}
function _startTzClock() {
  _tzWatchView();
  _tzClockRun();
}
// The tick runs only while the clocks are open and in view; anything that stops it (out of sight, the page hidden or
// closed) leaves no timer and no frame behind.
function _tzClockRun() {
  _tzClockHalt();
  function next() {
    _tzClockRAF = setTimeout(function () { _tzClockRAF = null; _tzClockFrame = requestAnimationFrame(tick); }, _TZ_CLOCK_TICK_MS - Date.now() % _TZ_CLOCK_TICK_MS);
  }
  function tick() {
    _tzClockFrame = null;
    if (!_almanacOpen || !_tzClockInView) { _tzClockRAF = null; return; }
    _tzClockTick();
    next();
  }
  tick();
}
function _tzClockHalt() {
  if (_tzClockRAF) { clearTimeout(_tzClockRAF); _tzClockRAF = null; }
  // A tick whose timer already fired waits as a frame: cancel that too, or it restarts the clock under a view that paused it.
  if (_tzClockFrame) { cancelAnimationFrame(_tzClockFrame); _tzClockFrame = null; }
  _almTzHandPause();
}

// tzOffsetMin: the LOCATION's UTC offset in minutes. Passed by the Sun Map
// (which can click any city) so times render in that city's zone, not the
// device's (F6). Omitted → the device's offset (own-location card).
function _computeSunTimes(now, lat, lon, tzOffsetMin) {
  // Fractional day-of-year near local noon + 365.25 (F7): declination/EoT are
  // evaluated closer to the actual event than local midnight.
  var B = (_dayOfYear(now) - 0.5) * 2 * Math.PI / 365.25;
  var EoT = _eqOfTime(B);
  var decl = _solarDeclination(B);
  var latRad = lat * DEG_TO_RAD, cd = Math.cos(latRad), sd = Math.sin(latRad);
  var tzOffset = (typeof tzOffsetMin === 'number') ? tzOffsetMin : -now.getTimezoneOffset();
  // Minutes-of-day for the morning/evening crossings of a given sun-center
  // depression below the horizon (deg). 0.833 = refraction + semidiameter;
  // negative = above the horizon (golden hour).
  function cross(depressDeg) {
    var cosHA = (Math.cos((90 + depressDeg) * DEG_TO_RAD) - sd * Math.sin(decl)) / (cd * Math.cos(decl));
    if (cosHA > 1 || cosHA < -1) return null;
    var HA = Math.acos(cosHA) * 180 / Math.PI;
    return { rise: 720 - 4 * (lon + HA) - EoT + tzOffset, set: 720 - 4 * (lon - HA) - EoT + tzOffset };
  }
  var sun = cross(0.833);
  if (!sun) {
    var cosH0 = (Math.cos(90.833 * DEG_TO_RAD) - sd * Math.sin(decl)) / (cd * Math.cos(decl));
    return { polar: cosH0 > 1 ? t('alm_polar_night') : t('alm_midnight_sun') };
  }
  var dayLength = sun.set - sun.rise;
  var result = {
    sunrise: _fmtMinutes(sun.rise),
    sunset: _fmtMinutes(sun.set),
    dayLength: _fmtDuration(Math.floor(dayLength / 60), Math.round(dayLength % 60))
  };
  var gold = cross(-6);
  if (gold) result.goldenHour = _fmtMinutes(gold.set);
  // Twilight bands (F8): sun-center 6/12/18 deg below the horizon.
  var civ = cross(6), naut = cross(12), astr = cross(18);
  if (civ)  { result.civilDawn = _fmtMinutes(civ.rise);   result.civilDusk = _fmtMinutes(civ.set); }
  if (naut) { result.nauticalDawn = _fmtMinutes(naut.rise); result.nauticalDusk = _fmtMinutes(naut.set); }
  if (astr) { result.astroDawn = _fmtMinutes(astr.rise);   result.astroDusk = _fmtMinutes(astr.set); }
  return result;
}

// The map's night and sub-solar point for a moment in travel: the canvas alone, from its cached layers (_renderSunMap rebuilds the panel on settle).
function _sunMapTravelDraw(focus) {
  _sunMapNow = focus;
  _drawSunMap();
}
function _drawSunMap() {
  if (!_sunMapCanvas || !_sunMapNow) return;
  var ctx = _sunMapCanvas.getContext('2d');
  var W = _sunMapCanvas.width, H = _sunMapCanvas.height;
  var dpr = window.devicePixelRatio || 1;
  // The panel can be rendered before it has been laid out (a hidden ancestor
  // leaves clientWidth at 0), and a zero-area cache layer is an illegal
  // drawImage source — it throws where drawing the map image straight to the
  // context used to be a silent no-op. Bail out instead: there is nothing to
  // paint, and throwing here would abort _renderSunMap before it binds the
  // click-to-set-location handler.
  if (!W || !H) return;

  // First draw kicks off the border fetch; when it lands the political layer is
  // invalidated and this repaints with the borders in place.
  _tzBordersEnsure();

  // _sunMapNow is the time machine's focus instant — _almRepaintFocus hands it
  // to _renderSunMap on every settle — so it is also what decides whether civil
  // time exists at the date being drawn.
  var now = _sunMapNow;
  var eraA = _mapTzEraOpacityAt(now);

  // Background and world image, cached
  ctx.drawImage(_sunMapBaseLayer(W, H), 0, 0);

  // Zone borders and their label gutter, faded by era. Under the night shading,
  // where they have always sat.
  if (eraA > 0) {
    ctx.save();
    ctx.globalAlpha = eraA;
    ctx.drawImage(_sunMapPoliticalLayer(W, H, dpr), 0, 0);
    ctx.restore();
  }

  // Compute sun subsolar point
  var B = _solarB(_dayOfYearFraction(now));
  var decl = _solarDeclination(B);
  var declDeg = decl * 180 / Math.PI;
  var utcH = now.getUTCHours() + now.getUTCMinutes() / 60 + now.getUTCSeconds() / 3600;
  var sunLon = -(utcH - 12) * 15;

  // Draw day/night terminator
  var termPoints = [];
  for (var px = 0; px < W; px++) {
    var lon = (px / W) * 360 - 180;
    var dlon = (lon - sunLon) * DEG_TO_RAD;
    var termLat = Math.atan(-Math.cos(dlon) / Math.tan(decl)) * 180 / Math.PI;
    termPoints.push({ x: px, y: _sunMapLatToY(termLat, H) });
  }

  // Fill night side
  ctx.beginPath();
  if (declDeg >= 0) {
    ctx.moveTo(0, termPoints[0].y);
    for (var i = 0; i < termPoints.length; i++) ctx.lineTo(termPoints[i].x, termPoints[i].y);
    ctx.lineTo(W, H); ctx.lineTo(0, H);
  } else {
    ctx.moveTo(0, termPoints[0].y);
    for (var i = 0; i < termPoints.length; i++) ctx.lineTo(termPoints[i].x, termPoints[i].y);
    ctx.lineTo(W, 0); ctx.lineTo(0, 0);
  }
  ctx.closePath();
  ctx.fillStyle = 'rgba(0,0,0,0.55)';
  ctx.fill();

  // Terminator line
  ctx.beginPath();
  ctx.moveTo(termPoints[0].x, termPoints[0].y);
  for (var i = 1; i < termPoints.length; i++) ctx.lineTo(termPoints[i].x, termPoints[i].y);
  ctx.strokeStyle = 'rgba(245,158,11,0.3)';
  ctx.lineWidth = 1.5 * dpr;
  ctx.stroke();

  // Time zone reference — the picked zone's true shape, then the UTC offsets,
  // then the picked zone's exact offset lit amber over the strip. All sit
  // above the night shading so none is swallowed by it, and all three fade with
  // the era on the same alpha as the borders below, so the civil layer arrives
  // and leaves as one thing rather than in pieces.
  if (eraA > 0) {
    ctx.save();
    ctx.globalAlpha = eraA;
    _sunMapDrawZoneHighlight(ctx, W, H, dpr);
    _sunMapDrawTzLabels(ctx, W, H, dpr);
    _sunMapDrawSelectedOffset(ctx, W, H, dpr);
    ctx.restore();
  }

  // Sub-solar point — where the sun is directly overhead right now
  var sunX = _sunMapLonToX(((sunLon + 180 + 360) % 360) - 180, W);
  var sunY = _sunMapLatToY(declDeg, H);
  // Sun rays
  ctx.strokeStyle = 'rgba(251,191,36,0.25)';
  ctx.lineWidth = 1 * dpr;
  for (var ri = 0; ri < 8; ri++) {
    var ra = ri * Math.PI / 4;
    ctx.beginPath();
    ctx.moveTo(sunX + Math.cos(ra) * 5 * dpr, sunY + Math.sin(ra) * 5 * dpr);
    ctx.lineTo(sunX + Math.cos(ra) * 10 * dpr, sunY + Math.sin(ra) * 10 * dpr);
    ctx.stroke();
  }
  ctx.beginPath();
  ctx.arc(sunX, sunY, 3 * dpr, 0, Math.PI * 2);
  ctx.fillStyle = '#fbbf24';
  ctx.fill();

  // City dots: they never move, so they are one cached layer over the night (drawn dot by dot every frame they were
  // most of what the night's travel cost).
  ctx.drawImage(_sunMapCityLayer(W, H, dpr), 0, 0);

  // Current location marker — only if explicitly set
  if (_sunMapHasLocation) {
    var locX = _sunMapLonToX(_sunMapLon, W);
    var locY = _sunMapLatToY(_sunMapLat, H);
    ctx.beginPath();
    ctx.arc(locX, locY, 5 * dpr, 0, Math.PI * 2);
    ctx.strokeStyle = 'rgba(245,158,11,0.8)';
    ctx.lineWidth = 2 * dpr;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(locX, locY, 2 * dpr, 0, Math.PI * 2);
    ctx.fillStyle = '#f59e0b';
    ctx.fill();
  }
}

// ── Sky scene init (uses location for sun/moon position) ──

function _loadSunData(now) {
  var loc = _getLocation();
  _initSkyScene(now, loc.lat, loc.lon);
}

function _almShowCitySearch() {
  var wrap = document.getElementById('almanac-city-search-wrap');
  if (wrap) {
    wrap.style.display = 'block';
    var input = document.getElementById('almanac-city-search');
    if (input) { input.value = ''; input.focus(); }
  }
}

// Show where I am: a crosshair, the mark every map uses for "locate me"
// (the 3D view's button too).
var ALM_MAP_SVG = '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 4L3 6v14l6-2 6 2 6-2V4l-6 2-6-2z"/><path d="M9 4v14M15 6v14"/></svg>';
var ALM_LOCATE_SVG = '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2" fill="currentColor"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/></svg>';

// "Where I am": the button back to the device's own place (geolocation, else
// the manual prompt), offered wherever a place is showing.
function _almHereBtnHtml(cls) {
  return '<button type="button" class="alm-invite-btn ' + cls + '" onclick="_shareAlmanacLocation()" title="' + _almEsc(t('alm_use_location')) + '" aria-label="' + _almEsc(t('alm_place_here')) + '">' +
    ALM_LOCATE_SVG + '<span>' + _almEsc(t('alm_place_here')) + '</span></button>';
}

// The map of the Almanac's place (the shared flow: its installed map, or the one worth downloading), an icon beside
// the crosshair; absent without a place, and where the app shell is not (the Almanac ZIM on its own).
function _almMapBtnHtml(loc) {
  if (typeof _mapHere !== 'function' || !loc || !loc.stored) return '';
  return '<button type="button" class="alm-invite-btn alm-here-icon" onclick="_almMapHere()" title="' + _almEsc(t('map_here')) + '" aria-label="' + _almEsc(t('map_here')) + '">' + ALM_MAP_SVG + '</button>';
}
function _almMapHere() {
  var loc = _getLocation();
  if (loc.stored) _mapHere().then(function(m) { if (m) m.go(loc.lat, loc.lon, loc.name ? loc.name.split(',')[0].trim() : ''); });
}

// No place chosen yet: one line asking for it, with the two ways to give it
// (where I am, or a search on the map). The sky and the tides both say it;
// nothing pretends to stand somewhere.
function _almPlaceInviteHtml(text) {
  return '<p class="alm-place-invite"><span>' + _almEsc(text || t('alm_place_invite')) + '</span> ' +
    _almHereBtnHtml('') + ' ' +
    '<button type="button" class="alm-invite-btn" onclick="_almPlaceFind()">' + _almEsc(t('alm_place_find')) + '</button></p>';
}
// Under the sky the ask says what is being shown meanwhile (the place guessed from the time zone), once: one line and
// its two buttons, not a guess line and then an ask under it.
function _almSkyInviteHtml() { return _almPlaceInviteHtml(typeof _skyGuessText === 'function' ? _skyGuessText() : ''); }
// The search on the map, brought into view.
function _almPlaceFind() {
  var map = document.getElementById('almanac-sunmap');
  if (map) map.scrollIntoView({ block: 'center', behavior: _almReduceMotion() ? 'auto' : 'smooth' });
  _almShowCitySearch();
}

// The Almanac's cities whose names hold q (the plotted ones and the wider
// search-only set), best first: a name that starts with it, then any word of
// one, then anywhere in it. Shared by the map's search and the tables' place.
function _almFindCities(q, n) {
  q = String(q || '').toLowerCase().trim();
  if (!q) return [];
  var pool = _MAP_CITIES.concat(_SEARCH_CITIES);
  var all = [], seen = {};
  for (var i = 0; i < pool.length; i++) {
    var name = pool[i].name.toLowerCase();
    if (seen[name]) continue; seen[name] = 1;   // dedup overlap between lists
    var idx = name.indexOf(q);
    if (idx === -1) continue;
    var rank = idx === 0 ? 0 : (name.charAt(idx - 1) === ' ' || name.charAt(idx - 1) === ',') ? 1 : 2;
    all.push({ city: pool[i], rank: rank, i: all.length });
  }
  all.sort(function(a, b) { return a.rank - b.rank || a.i - b.i; });
  return all.slice(0, n).map(function(m) { return m.city; });
}
// The nearest plotted city's name, when one is within about two degrees.
var _ALM_NEAR_CITY_DEG2 = 4;
function _almNearestCityName(lat, lon) {
  var best = null, bestDist = Infinity;
  for (var ci = 0; ci < _MAP_CITIES.length; ci++) {
    var dlat = lat - _MAP_CITIES[ci].lat;
    var dlon = (lon - _MAP_CITIES[ci].lon) * Math.cos(lat * DEG_TO_RAD);
    var d = dlat * dlat + dlon * dlon;
    if (d < bestDist) { bestDist = d; best = _MAP_CITIES[ci].name; }
  }
  return bestDist > _ALM_NEAR_CITY_DEG2 ? '' : best;
}

function _shareAlmanacLocation() {
  // Try GPS first (works in browsers, fails silently in pywebview/desktop)
  if (navigator.geolocation) {
    navigator.geolocation.getCurrentPosition(function(pos) {
      var lat = pos.coords.latitude, lon = pos.coords.longitude;
      var locData = { lat: lat, lon: lon, name: _almNearestCityName(lat, lon) };
      _saveLocation(locData.lat, locData.lon, locData.name);
      _almRepaintFocus();   // location-only refresh, preserves scroll
    }, function() {
      // GPS denied or unavailable — fall back to manual entry
      _promptAlmanacLocation();
    }, { timeout: 5000 });
  } else {
    _promptAlmanacLocation();
  }
}

// ── Cities for map picker (200+ world cities) ──
var _MAP_CITIES = [
  // North America
  { name: 'New York, New York, United States', lat: 40.71, lon: -74.01 },
  { name: 'Los Angeles, California, United States', lat: 34.05, lon: -118.24 },
  { name: 'Chicago, Illinois, United States', lat: 41.88, lon: -87.63 },
  { name: 'Houston, Texas, United States', lat: 29.76, lon: -95.37 },
  { name: 'Phoenix, Arizona, United States', lat: 33.45, lon: -112.07 },
  { name: 'Philadelphia, Pennsylvania, United States', lat: 39.95, lon: -75.17 },
  { name: 'San Antonio, Texas, United States', lat: 29.42, lon: -98.49 },
  { name: 'San Diego, California, United States', lat: 32.72, lon: -117.16 },
  { name: 'Dallas, Texas, United States', lat: 32.78, lon: -96.80 },
  { name: 'San Francisco, California, United States', lat: 37.77, lon: -122.42 },
  { name: 'Seattle, Washington, United States', lat: 47.61, lon: -122.33 },
  { name: 'Denver, Colorado, United States', lat: 39.74, lon: -104.99 },
  { name: 'Washington DC, United States', lat: 38.91, lon: -77.04 },
  { name: 'Boston, Massachusetts, United States', lat: 42.36, lon: -71.06 },
  { name: 'Atlanta, Georgia, United States', lat: 33.75, lon: -84.39 },
  { name: 'Miami, Florida, United States', lat: 25.76, lon: -80.19 },
  { name: 'Minneapolis, Minnesota, United States', lat: 44.98, lon: -93.27 },
  { name: 'Portland, Oregon, United States', lat: 45.52, lon: -122.68 },
  { name: 'Las Vegas, Nevada, United States', lat: 36.17, lon: -115.14 },
  { name: 'Honolulu, Hawaii, United States', lat: 21.31, lon: -157.86 },
  { name: 'Anchorage, Alaska, United States', lat: 61.22, lon: -149.90 },
  { name: 'Toronto, Ontario, Canada', lat: 43.65, lon: -79.38 },
  { name: 'Montreal, Quebec, Canada', lat: 45.50, lon: -73.57 },
  { name: 'Vancouver, British Columbia, Canada', lat: 49.28, lon: -123.12 },
  { name: 'Mexico City, Mexico', lat: 19.43, lon: -99.13 },
  { name: 'Guadalajara, Jalisco, Mexico', lat: 20.67, lon: -103.35 },
  { name: 'Havana, Cuba', lat: 23.11, lon: -82.37 },
  { name: 'San Juan, Puerto Rico', lat: 18.47, lon: -66.11 },
  { name: 'St. John’s, Newfoundland, Canada', lat: 47.56, lon: -52.71 },
  // South America
  { name: 'S\u00e3o Paulo, Brazil', lat: -23.55, lon: -46.63 },
  { name: 'Rio de Janeiro, Brazil', lat: -22.91, lon: -43.17 },
  { name: 'Buenos Aires, Argentina', lat: -34.60, lon: -58.38 },
  { name: 'Bogot\u00e1, Colombia', lat: 4.71, lon: -74.07 },
  { name: 'Lima, Peru', lat: -12.05, lon: -77.04 },
  { name: 'Santiago, Chile', lat: -33.45, lon: -70.67 },
  { name: 'Caracas, Venezuela', lat: 10.49, lon: -66.90 },
  { name: 'Quito, Ecuador', lat: -0.18, lon: -78.47 },
  { name: 'Montevideo, Uruguay', lat: -34.88, lon: -56.17 },
  { name: 'Medell\u00edn, Colombia', lat: 6.25, lon: -75.56 },
  // Europe
  { name: 'London, England, United Kingdom', lat: 51.51, lon: -0.13 },
  { name: 'Paris, France', lat: 48.86, lon: 2.35 },
  { name: 'Berlin, Germany', lat: 52.52, lon: 13.40 },
  { name: 'Madrid, Spain', lat: 40.42, lon: -3.70 },
  { name: 'Rome, Italy', lat: 41.90, lon: 12.50 },
  { name: 'Amsterdam, Netherlands', lat: 52.37, lon: 4.90 },
  { name: 'Vienna, Austria', lat: 48.21, lon: 16.37 },
  { name: 'Prague, Czech Republic', lat: 50.08, lon: 14.44 },
  { name: 'Brussels, Belgium', lat: 50.85, lon: 4.35 },
  { name: 'Stockholm, Sweden', lat: 59.33, lon: 18.07 },
  { name: 'Oslo, Norway', lat: 59.91, lon: 10.75 },
  { name: 'Copenhagen, Denmark', lat: 55.68, lon: 12.57 },
  { name: 'Helsinki, Finland', lat: 60.17, lon: 24.94 },
  { name: 'Dublin, Ireland', lat: 53.35, lon: -6.26 },
  { name: 'Lisbon, Portugal', lat: 38.72, lon: -9.14 },
  { name: 'Barcelona, Spain', lat: 41.39, lon: 2.17 },
  { name: 'Munich, Bavaria, Germany', lat: 48.14, lon: 11.58 },
  { name: 'Milan, Italy', lat: 45.46, lon: 9.19 },
  { name: 'Zurich, Switzerland', lat: 47.38, lon: 8.54 },
  { name: 'Warsaw, Poland', lat: 52.23, lon: 21.01 },
  { name: 'Budapest, Hungary', lat: 47.50, lon: 19.04 },
  { name: 'Athens, Greece', lat: 37.98, lon: 23.73 },
  { name: 'Bucharest, Romania', lat: 44.43, lon: 26.10 },
  { name: 'Moscow, Russia', lat: 55.76, lon: 37.62 },
  { name: 'St. Petersburg, Russia', lat: 59.93, lon: 30.32 },
  { name: 'Kyiv, Ukraine', lat: 50.45, lon: 30.52 },
  { name: 'Istanbul, Turkey', lat: 41.01, lon: 28.98 },
  { name: 'Edinburgh, Scotland, United Kingdom', lat: 55.95, lon: -3.19 },
  { name: 'Reykjavik, Iceland', lat: 64.15, lon: -21.94 },
  // Middle East
  { name: 'Dubai, United Arab Emirates', lat: 25.20, lon: 55.27 },
  { name: 'Riyadh, Saudi Arabia', lat: 24.71, lon: 46.67 },
  { name: 'Doha, Qatar', lat: 25.29, lon: 51.53 },
  { name: 'Tehran, Iran', lat: 35.69, lon: 51.39 },
  { name: 'Baghdad, Iraq', lat: 33.31, lon: 44.37 },
  { name: 'Tel Aviv, Israel', lat: 32.09, lon: 34.78 },
  { name: 'Jerusalem, Israel', lat: 31.77, lon: 35.23 },
  { name: 'Amman, Jordan', lat: 31.95, lon: 35.93 },
  { name: 'Beirut, Lebanon', lat: 33.89, lon: 35.50 },
  { name: 'Muscat, Oman', lat: 23.59, lon: 58.54 },
  // Africa
  { name: 'Cairo, Egypt', lat: 30.04, lon: 31.24 },
  { name: 'Lagos, Nigeria', lat: 6.52, lon: 3.38 },
  { name: 'Nairobi, Kenya', lat: -1.29, lon: 36.82 },
  { name: 'Cape Town, South Africa', lat: -33.93, lon: 18.42 },
  { name: 'Johannesburg, South Africa', lat: -26.20, lon: 28.04 },
  { name: 'Casablanca, Morocco', lat: 33.59, lon: -7.62 },
  { name: 'Accra, Ghana', lat: 5.56, lon: -0.19 },
  { name: 'Addis Ababa, Ethiopia', lat: 9.02, lon: 38.75 },
  { name: 'Dar es Salaam, Tanzania', lat: -6.79, lon: 39.28 },
  { name: 'Kinshasa, Democratic Republic of the Congo', lat: -4.32, lon: 15.31 },
  { name: 'Algiers, Algeria', lat: 36.75, lon: 3.04 },
  { name: 'Tunis, Tunisia', lat: 36.81, lon: 10.18 },
  { name: 'Dakar, Senegal', lat: 14.69, lon: -17.44 },
  { name: 'Kampala, Uganda', lat: 0.35, lon: 32.58 },
  // South Asia
  { name: 'Mumbai, Maharashtra, India', lat: 19.08, lon: 72.88 },
  { name: 'Delhi, India', lat: 28.61, lon: 77.21 },
  { name: 'Bangalore, Karnataka, India', lat: 12.97, lon: 77.59 },
  { name: 'Chennai, Tamil Nadu, India', lat: 13.08, lon: 80.27 },
  { name: 'Kolkata, West Bengal, India', lat: 22.57, lon: 88.36 },
  { name: 'Karachi, Sindh, Pakistan', lat: 24.86, lon: 67.01 },
  { name: 'Lahore, Punjab, Pakistan', lat: 31.55, lon: 74.35 },
  { name: 'Dhaka, Bangladesh', lat: 23.81, lon: 90.41 },
  { name: 'Colombo, Sri Lanka', lat: 6.93, lon: 79.85 },
  { name: 'Kathmandu, Nepal', lat: 27.72, lon: 85.32 },
  // East & Southeast Asia
  { name: 'Beijing, China', lat: 39.90, lon: 116.40 },
  { name: 'Shanghai, China', lat: 31.23, lon: 121.47 },
  { name: 'Guangzhou, Guangdong, China', lat: 23.13, lon: 113.26 },
  { name: 'Shenzhen, Guangdong, China', lat: 22.54, lon: 114.06 },
  { name: 'Hong Kong, China', lat: 22.32, lon: 114.17 },
  { name: 'Tokyo, Japan', lat: 35.68, lon: 139.69 },
  { name: 'Osaka, Japan', lat: 34.69, lon: 135.50 },
  { name: 'Seoul, South Korea', lat: 37.57, lon: 126.98 },
  { name: 'Taipei, Taiwan', lat: 25.03, lon: 121.57 },
  { name: 'Singapore', lat: 1.35, lon: 103.82 },
  { name: 'Bangkok, Thailand', lat: 13.76, lon: 100.50 },
  { name: 'Jakarta, Indonesia', lat: -6.21, lon: 106.85 },
  { name: 'Manila, Philippines', lat: 14.60, lon: 120.98 },
  { name: 'Ho Chi Minh City, Vietnam', lat: 10.82, lon: 106.63 },
  { name: 'Hanoi, Vietnam', lat: 21.03, lon: 105.85 },
  { name: 'Kuala Lumpur, Malaysia', lat: 3.14, lon: 101.69 },
  { name: 'Yangon, Myanmar', lat: 16.87, lon: 96.20 },
  { name: 'Phnom Penh, Cambodia', lat: 11.56, lon: 104.93 },
  // Central Asia
  { name: 'Kabul, Afghanistan', lat: 34.56, lon: 69.21 },
  { name: 'Tashkent, Uzbekistan', lat: 41.30, lon: 69.28 },
  { name: 'Almaty, Kazakhstan', lat: 43.24, lon: 76.95 },
  { name: 'Tbilisi, Georgia', lat: 41.69, lon: 44.80 },
  { name: 'Baku, Azerbaijan', lat: 40.41, lon: 49.87 },
  // Oceania
  { name: 'Sydney, New South Wales, Australia', lat: -33.87, lon: 151.21 },
  { name: 'Melbourne, Victoria, Australia', lat: -37.81, lon: 144.96 },
  { name: 'Brisbane, Queensland, Australia', lat: -27.47, lon: 153.03 },
  { name: 'Perth, Western Australia, Australia', lat: -31.95, lon: 115.86 },
  { name: 'Adelaide, South Australia, Australia', lat: -34.93, lon: 138.60 },
  { name: 'Auckland, New Zealand', lat: -36.85, lon: 174.76 },
  { name: 'Wellington, New Zealand', lat: -41.29, lon: 174.78 },
  { name: 'Suva, Fiji', lat: -17.77, lon: 177.97 },
  // Remote-zone representatives: with these, every UTC offset the real zone
  // map carries (fractional and island zones included) has at least one
  // clickable dot, except uninhabited UTC-12 open ocean. Each is gated by the
  // per-offset coverage check in tests/test_tz_borders.cjs.
  { name: 'Pago Pago, American Samoa', lat: -14.28, lon: -170.70 },
  { name: 'Taiohae, Marquesas Islands, French Polynesia', lat: -8.91, lon: -140.10 },
  { name: 'Grytviken, South Georgia', lat: -54.28, lon: -36.51 },
  { name: 'Ponta Delgada, Azores, Portugal', lat: 37.74, lon: -25.67 },
  { name: 'Eucla, Western Australia, Australia', lat: -31.68, lon: 128.89 },
  { name: 'Lord Howe Island, New South Wales, Australia', lat: -31.55, lon: 159.08 },
  { name: 'Nouméa, New Caledonia', lat: -22.28, lon: 166.46 },
  { name: 'Kingston, Norfolk Island', lat: -29.06, lon: 167.96 },
  { name: 'Waitangi, Chatham Islands, New Zealand', lat: -43.95, lon: -176.56 },
  { name: 'Nukuʻalofa, Tonga', lat: -21.14, lon: -175.20 },
  { name: 'Kiritimati, Line Islands, Kiribati', lat: 1.87, lon: -157.43 },
  // Per-POLYGON representatives: the offset coverage above still left whole
  // zone polygons with no dot inside them (Siberia's belts, Belarus, the
  // Indian Ocean territories, Greenland's outposts, the Antarctic stations).
  // One settlement per tappable polygon; tests/test_tz_borders.cjs enumerates
  // every polygon and holds the documented exemption list to uninhabited
  // ocean/ice sectors and sub-tap-size slivers.
  { name: 'Minsk, Belarus', lat: 53.90, lon: 27.56 },
  { name: 'Kaliningrad, Russia', lat: 54.71, lon: 20.51 },
  { name: 'Novosibirsk, Russia', lat: 55.03, lon: 82.92 },
  { name: 'Irkutsk, Russia', lat: 52.29, lon: 104.28 },
  { name: 'Yakutsk, Sakha Republic, Russia', lat: 62.03, lon: 129.73 },
  { name: 'Verkhoyansk, Sakha Republic, Russia', lat: 67.55, lon: 133.39 },
  { name: 'Vladivostok, Russia', lat: 43.12, lon: 131.89 },
  { name: 'Petropavlovsk-Kamchatsky, Russia', lat: 53.02, lon: 158.65 },
  { name: 'Provideniya, Chukotka, Russia', lat: 64.42, lon: -173.23 },
  { name: 'Ittoqqortoormiit, Greenland', lat: 70.49, lon: -21.97 },
  { name: 'Danmarkshavn, Greenland', lat: 76.77, lon: -18.67 },
  { name: 'Saint-Pierre, Saint Pierre and Miquelon', lat: 46.78, lon: -56.17 },
  { name: 'Port Blair, Andaman and Nicobar Islands, India', lat: 11.62, lon: 92.73 },
  { name: 'Kavaratti, Lakshadweep, India', lat: 10.57, lon: 72.64 },
  { name: 'Diego Garcia, Chagos Archipelago', lat: -7.31, lon: 72.41 },
  { name: 'Thimphu, Bhutan', lat: 27.47, lon: 89.64 },
  { name: 'West Island, Cocos (Keeling) Islands', lat: -12.19, lon: 96.83 },
  { name: 'Mata-Utu, Wallis and Futuna', lat: -13.28, lon: -176.17 },
  { name: 'Midway Atoll, United States Minor Outlying Islands', lat: 28.21, lon: -177.38 },
  // Antarctic research stations — the year-round settlements of their sectors.
  // Davis is plotted ~0.1° off the station so its dot sits inside the
  // station's own +7 polygon rather than the +5 ocean zone overlapping it.
  { name: 'McMurdo Station, Antarctica', lat: -77.85, lon: 166.67 },
  { name: 'Troll Station, Antarctica', lat: -72.01, lon: 2.53 },
  { name: 'Syowa Station, Antarctica', lat: -69.00, lon: 39.58 },
  { name: 'Mawson Station, Antarctica', lat: -67.60, lon: 62.87 },
  { name: 'Davis Station, Antarctica', lat: -68.60, lon: 78.20 },
  { name: 'Vostok Station, Antarctica', lat: -78.46, lon: 106.84 },
  { name: 'Casey Station, Antarctica', lat: -66.28, lon: 110.53 },
  { name: 'Dumont d’Urville Station, Antarctica', lat: -66.66, lon: 140.00 },
  { name: 'Rothera Station, Antarctica', lat: -67.57, lon: -68.13 },
  { name: 'Palmer Station, Antarctica', lat: -64.77, lon: -64.05 }
];

// Extra cities the location SEARCH can resolve (no map dots — the map plots
// only _MAP_CITIES). Small list, big reach; coords to ~0.1° are plenty for a
// point-on-Earth picker.
var _SEARCH_CITIES = [
  // North America
  { name: 'Seattle, Washington, United States', lat: 47.61, lon: -122.33 },
  { name: 'Denver, Colorado, United States', lat: 39.74, lon: -104.99 },
  { name: 'Boston, Massachusetts, United States', lat: 42.36, lon: -71.06 },
  { name: 'Miami, Florida, United States', lat: 25.76, lon: -80.19 },
  { name: 'Atlanta, Georgia, United States', lat: 33.75, lon: -84.39 },
  { name: 'Dallas, Texas, United States', lat: 32.78, lon: -96.80 },
  { name: 'San Diego, California, United States', lat: 32.72, lon: -117.16 },
  { name: 'Portland, Oregon, United States', lat: 45.52, lon: -122.68 },
  { name: 'Las Vegas, Nevada, United States', lat: 36.17, lon: -115.14 },
  { name: 'Minneapolis, Minnesota, United States', lat: 44.98, lon: -93.27 },
  { name: 'Detroit, Michigan, United States', lat: 42.33, lon: -83.05 },
  { name: 'Nashville, Tennessee, United States', lat: 36.16, lon: -86.78 },
  { name: 'New Orleans, Louisiana, United States', lat: 29.95, lon: -90.07 },
  { name: 'Salt Lake City, Utah, United States', lat: 40.76, lon: -111.89 },
  { name: 'Kansas City, Missouri, United States', lat: 39.10, lon: -94.58 },
  { name: 'St. Louis, Missouri, United States', lat: 38.63, lon: -90.20 },
  { name: 'Pittsburgh, Pennsylvania, United States', lat: 40.44, lon: -79.996 },
  { name: 'Cleveland, Ohio, United States', lat: 41.50, lon: -81.69 },
  { name: 'Baltimore, Maryland, United States', lat: 39.29, lon: -76.61 },
  { name: 'Austin, Texas, United States', lat: 30.27, lon: -97.74 },
  { name: 'Charlotte, North Carolina, United States', lat: 35.23, lon: -80.84 },
  { name: 'Orlando, Florida, United States', lat: 28.54, lon: -81.38 },
  { name: 'Tampa, Florida, United States', lat: 27.95, lon: -82.46 },
  { name: 'Honolulu, Hawaii, United States', lat: 21.31, lon: -157.86 },
  { name: 'Anchorage, Alaska, United States', lat: 61.22, lon: -149.90 },
  { name: 'Ottawa, Canada', lat: 45.42, lon: -75.70 },
  { name: 'Calgary, Canada', lat: 51.05, lon: -114.07 },
  { name: 'Edmonton, Canada', lat: 53.55, lon: -113.49 },
  { name: 'Winnipeg, Canada', lat: 49.90, lon: -97.14 },
  { name: 'Quebec City, Canada', lat: 46.81, lon: -71.21 },
  { name: 'Halifax, Canada', lat: 44.65, lon: -63.58 },
  // Latin America
  { name: 'Guadalajara, Mexico', lat: 20.66, lon: -103.35 },
  { name: 'Monterrey, Mexico', lat: 25.69, lon: -100.32 },
  { name: 'Tijuana, Mexico', lat: 32.51, lon: -117.04 },
  { name: 'Havana, Cuba', lat: 23.11, lon: -82.37 },
  { name: 'Santo Domingo, Dominican Republic', lat: 18.49, lon: -69.93 },
  { name: 'San Juan, Puerto Rico', lat: 18.47, lon: -66.11 },
  { name: 'Guatemala City, Guatemala', lat: 14.63, lon: -90.51 },
  { name: 'San José, Costa Rica', lat: 9.93, lon: -84.08 },
  { name: 'Panama City, Panama', lat: 8.98, lon: -79.52 },
  { name: 'Medellín, Colombia', lat: 6.24, lon: -75.58 },
  { name: 'Cali, Colombia', lat: 3.44, lon: -76.52 },
  { name: 'Quito, Ecuador', lat: -0.18, lon: -78.47 },
  { name: 'Guayaquil, Ecuador', lat: -2.17, lon: -79.92 },
  { name: 'La Paz, Bolivia', lat: -16.50, lon: -68.15 },
  { name: 'Montevideo, Uruguay', lat: -34.90, lon: -56.16 },
  { name: 'Asunción, Paraguay', lat: -25.28, lon: -57.63 },
  { name: 'Belo Horizonte, Brazil', lat: -19.92, lon: -43.94 },
  { name: 'Brasília, Brazil', lat: -15.79, lon: -47.88 },
  { name: 'Porto Alegre, Brazil', lat: -30.03, lon: -51.23 },
  { name: 'Recife, Brazil', lat: -8.05, lon: -34.88 },
  { name: 'Salvador, Brazil', lat: -12.97, lon: -38.51 },
  { name: 'Curitiba, Brazil', lat: -25.43, lon: -49.27 },
  { name: 'Rosario, Argentina', lat: -32.95, lon: -60.64 },
  { name: 'Córdoba, Argentina', lat: -31.42, lon: -64.18 },
  // Europe
  { name: 'Manchester, United Kingdom', lat: 53.48, lon: -2.24 },
  { name: 'Birmingham, United Kingdom', lat: 52.49, lon: -1.89 },
  { name: 'Glasgow, United Kingdom', lat: 55.86, lon: -4.25 },
  { name: 'Edinburgh, United Kingdom', lat: 55.95, lon: -3.19 },
  { name: 'Leeds, United Kingdom', lat: 53.80, lon: -1.55 },
  { name: 'Liverpool, United Kingdom', lat: 53.41, lon: -2.99 },
  { name: 'Bristol, United Kingdom', lat: 51.45, lon: -2.59 },
  { name: 'Belfast, United Kingdom', lat: 54.60, lon: -5.93 },
  { name: 'Dublin, Ireland', lat: 53.35, lon: -6.26 },
  { name: 'Marseille, France', lat: 43.30, lon: 5.37 },
  { name: 'Lyon, France', lat: 45.76, lon: 4.84 },
  { name: 'Nice, France', lat: 43.70, lon: 7.27 },
  { name: 'Toulouse, France', lat: 43.60, lon: 1.44 },
  { name: 'Bordeaux, France', lat: 44.84, lon: -0.58 },
  { name: 'Strasbourg, France', lat: 48.57, lon: 7.75 },
  { name: 'Hamburg, Germany', lat: 53.55, lon: 9.99 },
  { name: 'Munich, Germany', lat: 48.14, lon: 11.58 },
  { name: 'Frankfurt, Germany', lat: 50.11, lon: 8.68 },
  { name: 'Cologne, Germany', lat: 50.94, lon: 6.96 },
  { name: 'Stuttgart, Germany', lat: 48.78, lon: 9.18 },
  { name: 'Naples, Italy', lat: 40.85, lon: 14.27 },
  { name: 'Turin, Italy', lat: 45.07, lon: 7.69 },
  { name: 'Milan, Italy', lat: 45.46, lon: 9.19 },
  { name: 'Florence, Italy', lat: 43.77, lon: 11.26 },
  { name: 'Venice, Italy', lat: 45.44, lon: 12.34 },
  { name: 'Bologna, Italy', lat: 44.49, lon: 11.34 },
  { name: 'Palermo, Italy', lat: 38.12, lon: 13.36 },
  { name: 'Valencia, Spain', lat: 39.47, lon: -0.38 },
  { name: 'Seville, Spain', lat: 37.39, lon: -5.99 },
  { name: 'Bilbao, Spain', lat: 43.26, lon: -2.93 },
  { name: 'Málaga, Spain', lat: 36.72, lon: -4.42 },
  { name: 'Zaragoza, Spain', lat: 41.65, lon: -0.89 },
  { name: 'Porto, Portugal', lat: 41.15, lon: -8.61 },
  { name: 'Rotterdam, Netherlands', lat: 51.92, lon: 4.48 },
  { name: 'The Hague, Netherlands', lat: 52.08, lon: 4.30 },
  { name: 'Antwerp, Belgium', lat: 51.22, lon: 4.40 },
  { name: 'Zurich, Switzerland', lat: 47.37, lon: 8.54 },
  { name: 'Geneva, Switzerland', lat: 46.20, lon: 6.14 },
  { name: 'Gothenburg, Sweden', lat: 57.71, lon: 11.97 },
  { name: 'Bergen, Norway', lat: 60.39, lon: 5.32 },
  { name: 'Kraków, Poland', lat: 50.06, lon: 19.94 },
  { name: 'Gdańsk, Poland', lat: 54.35, lon: 18.65 },
  { name: 'Brno, Czechia', lat: 49.20, lon: 16.61 },
  { name: 'Bratislava, Slovakia', lat: 48.15, lon: 17.11 },
  { name: 'Ljubljana, Slovenia', lat: 46.06, lon: 14.51 },
  { name: 'Zagreb, Croatia', lat: 45.81, lon: 15.98 },
  { name: 'Belgrade, Serbia', lat: 44.79, lon: 20.45 },
  { name: 'Sofia, Bulgaria', lat: 42.70, lon: 23.32 },
  { name: 'Bucharest, Romania', lat: 44.43, lon: 26.10 },
  { name: 'Thessaloniki, Greece', lat: 40.64, lon: 22.94 },
  { name: 'Reykjavík, Iceland', lat: 64.15, lon: -21.94 },
  { name: 'Vilnius, Lithuania', lat: 54.69, lon: 25.28 },
  { name: 'Riga, Latvia', lat: 56.95, lon: 24.11 },
  { name: 'Tallinn, Estonia', lat: 59.44, lon: 24.75 },
  { name: 'Kharkiv, Ukraine', lat: 49.99, lon: 36.23 },
  { name: 'Odesa, Ukraine', lat: 46.48, lon: 30.72 },
  { name: 'Lviv, Ukraine', lat: 49.84, lon: 24.03 },
  { name: 'Kazan, Russia', lat: 55.83, lon: 49.07 },
  { name: 'Yekaterinburg, Russia', lat: 56.84, lon: 60.61 },
  { name: 'Novosibirsk, Russia', lat: 55.01, lon: 82.93 },
  // Middle East
  { name: 'Mecca, Saudi Arabia', lat: 21.42, lon: 39.83 },
  { name: 'Jeddah, Saudi Arabia', lat: 21.49, lon: 39.19 },
  { name: 'Doha, Qatar', lat: 25.29, lon: 51.53 },
  { name: 'Abu Dhabi, United Arab Emirates', lat: 24.45, lon: 54.38 },
  { name: 'Kuwait City, Kuwait', lat: 29.38, lon: 47.99 },
  { name: 'Manama, Bahrain', lat: 26.23, lon: 50.59 },
  { name: 'Muscat, Oman', lat: 23.59, lon: 58.41 },
  { name: 'Amman, Jordan', lat: 31.95, lon: 35.93 },
  { name: 'Beirut, Lebanon', lat: 33.89, lon: 35.50 },
  { name: 'Baghdad, Iraq', lat: 33.32, lon: 44.36 },
  { name: 'Isfahan, Iran', lat: 32.65, lon: 51.67 },
  { name: 'Mashhad, Iran', lat: 36.30, lon: 59.61 },
  { name: 'Izmir, Turkey', lat: 38.42, lon: 27.14 },
  { name: 'Tbilisi, Georgia', lat: 41.72, lon: 44.83 },
  { name: 'Yerevan, Armenia', lat: 40.18, lon: 44.51 },
  { name: 'Baku, Azerbaijan', lat: 40.41, lon: 49.87 },
  { name: 'Jerusalem, Israel', lat: 31.77, lon: 35.21 },
  // Africa
  { name: 'Casablanca, Morocco', lat: 33.57, lon: -7.59 },
  { name: 'Marrakesh, Morocco', lat: 31.63, lon: -7.99 },
  { name: 'Tripoli, Libya', lat: 32.89, lon: 13.19 },
  { name: 'Khartoum, Sudan', lat: 15.50, lon: 32.56 },
  { name: 'Addis Ababa, Ethiopia', lat: 9.03, lon: 38.74 },
  { name: 'Mombasa, Kenya', lat: -4.04, lon: 39.67 },
  { name: 'Dar es Salaam, Tanzania', lat: -6.79, lon: 39.21 },
  { name: 'Kampala, Uganda', lat: 0.35, lon: 32.58 },
  { name: 'Kinshasa, DR Congo', lat: -4.44, lon: 15.27 },
  { name: 'Luanda, Angola', lat: -8.84, lon: 13.23 },
  { name: 'Abuja, Nigeria', lat: 9.06, lon: 7.50 },
  { name: 'Accra, Ghana', lat: 5.60, lon: -0.19 },
  { name: 'Abidjan, Ivory Coast', lat: 5.36, lon: -4.01 },
  { name: 'Dakar, Senegal', lat: 14.72, lon: -17.47 },
  { name: 'Harare, Zimbabwe', lat: -17.83, lon: 31.05 },
  { name: 'Lusaka, Zambia', lat: -15.42, lon: 28.28 },
  { name: 'Windhoek, Namibia', lat: -22.56, lon: 17.08 },
  { name: 'Maputo, Mozambique', lat: -25.97, lon: 32.57 },
  { name: 'Durban, South Africa', lat: -29.86, lon: 31.02 },
  { name: 'Pretoria, South Africa', lat: -25.75, lon: 28.19 },
  { name: 'Alexandria, Egypt', lat: 31.20, lon: 29.92 },
  // Asia
  { name: 'Osaka, Japan', lat: 34.69, lon: 135.50 },
  { name: 'Nagoya, Japan', lat: 35.18, lon: 136.91 },
  { name: 'Sapporo, Japan', lat: 43.06, lon: 141.35 },
  { name: 'Fukuoka, Japan', lat: 33.59, lon: 130.40 },
  { name: 'Kyoto, Japan', lat: 35.01, lon: 135.77 },
  { name: 'Yokohama, Japan', lat: 35.44, lon: 139.64 },
  { name: 'Busan, South Korea', lat: 35.18, lon: 129.08 },
  { name: 'Incheon, South Korea', lat: 37.46, lon: 126.71 },
  { name: 'Pyongyang, North Korea', lat: 39.04, lon: 125.76 },
  { name: 'Guangzhou, China', lat: 23.13, lon: 113.26 },
  { name: 'Shenzhen, China', lat: 22.54, lon: 114.06 },
  { name: 'Chengdu, China', lat: 30.57, lon: 104.07 },
  { name: 'Chongqing, China', lat: 29.56, lon: 106.55 },
  { name: 'Wuhan, China', lat: 30.59, lon: 114.31 },
  { name: "Xi'an, China", lat: 34.34, lon: 108.94 },
  { name: 'Hangzhou, China', lat: 30.27, lon: 120.15 },
  { name: 'Nanjing, China', lat: 32.06, lon: 118.80 },
  { name: 'Tianjin, China', lat: 39.13, lon: 117.20 },
  { name: 'Shenyang, China', lat: 41.81, lon: 123.43 },
  { name: 'Harbin, China', lat: 45.80, lon: 126.53 },
  { name: 'Qingdao, China', lat: 36.07, lon: 120.38 },
  { name: 'Hong Kong, China', lat: 22.32, lon: 114.17 },
  { name: 'Taipei, Taiwan', lat: 25.03, lon: 121.57 },
  { name: 'Kaohsiung, Taiwan', lat: 22.63, lon: 120.30 },
  { name: 'Hanoi, Vietnam', lat: 21.03, lon: 105.85 },
  { name: 'Ho Chi Minh City, Vietnam', lat: 10.82, lon: 106.63 },
  { name: 'Phnom Penh, Cambodia', lat: 11.56, lon: 104.92 },
  { name: 'Vientiane, Laos', lat: 17.97, lon: 102.63 },
  { name: 'Yangon, Myanmar', lat: 16.87, lon: 96.20 },
  { name: 'Chiang Mai, Thailand', lat: 18.79, lon: 98.99 },
  { name: 'George Town, Malaysia', lat: 5.41, lon: 100.34 },
  { name: 'Surabaya, Indonesia', lat: -7.26, lon: 112.75 },
  { name: 'Bandung, Indonesia', lat: -6.92, lon: 107.62 },
  { name: 'Medan, Indonesia', lat: 3.60, lon: 98.67 },
  { name: 'Cebu, Philippines', lat: 10.32, lon: 123.90 },
  { name: 'Davao, Philippines', lat: 7.19, lon: 125.46 },
  { name: 'Colombo, Sri Lanka', lat: 6.93, lon: 79.86 },
  { name: 'Chittagong, Bangladesh', lat: 22.36, lon: 91.78 },
  { name: 'Kathmandu, Nepal', lat: 27.72, lon: 85.32 },
  { name: 'Lahore, Pakistan', lat: 31.55, lon: 74.34 },
  { name: 'Islamabad, Pakistan', lat: 33.68, lon: 73.05 },
  { name: 'Peshawar, Pakistan', lat: 34.02, lon: 71.58 },
  { name: 'Kabul, Afghanistan', lat: 34.56, lon: 69.21 },
  { name: 'Tashkent, Uzbekistan', lat: 41.30, lon: 69.24 },
  { name: 'Almaty, Kazakhstan', lat: 43.24, lon: 76.89 },
  { name: 'Astana, Kazakhstan', lat: 51.17, lon: 71.43 },
  { name: 'Bishkek, Kyrgyzstan', lat: 42.87, lon: 74.59 },
  { name: 'Ulaanbaatar, Mongolia', lat: 47.89, lon: 106.91 },
  { name: 'Bangalore, India', lat: 12.97, lon: 77.59 },
  { name: 'Chennai, India', lat: 13.08, lon: 80.27 },
  { name: 'Hyderabad, India', lat: 17.39, lon: 78.49 },
  { name: 'Kolkata, India', lat: 22.57, lon: 88.36 },
  { name: 'Pune, India', lat: 18.52, lon: 73.86 },
  { name: 'Ahmedabad, India', lat: 23.03, lon: 72.58 },
  { name: 'Jaipur, India', lat: 26.91, lon: 75.79 },
  { name: 'Lucknow, India', lat: 26.85, lon: 80.95 },
  { name: 'Kochi, India', lat: 9.93, lon: 76.27 },
  { name: 'Chandigarh, India', lat: 30.73, lon: 76.78 },
  // Oceania
  { name: 'Melbourne, Australia', lat: -37.81, lon: 144.96 },
  { name: 'Brisbane, Australia', lat: -27.47, lon: 153.03 },
  { name: 'Perth, Australia', lat: -31.95, lon: 115.86 },
  { name: 'Adelaide, Australia', lat: -34.93, lon: 138.60 },
  { name: 'Canberra, Australia', lat: -35.28, lon: 149.13 },
  { name: 'Gold Coast, Australia', lat: -28.02, lon: 153.40 },
  { name: 'Hobart, Australia', lat: -42.88, lon: 147.33 },
  { name: 'Darwin, Australia', lat: -12.46, lon: 130.84 },
  { name: 'Auckland, New Zealand', lat: -36.85, lon: 174.76 },
  { name: 'Wellington, New Zealand', lat: -41.29, lon: 174.78 },
  { name: 'Christchurch, New Zealand', lat: -43.53, lon: 172.64 },
  { name: 'Suva, Fiji', lat: -18.14, lon: 178.44 },
  { name: 'Port Moresby, Papua New Guinea', lat: -9.44, lon: 147.18 },
  // ── Wider world coverage (1.8.1): major cities by population, coordinates
  //    from the GeoNames cities15000 dataset; deduped against the lists above. ──
  { name: 'Aden, Yemen', lat: 12.78, lon: 45.04 },
  { name: 'Al Basrah al Qadimah, Iraq', lat: 30.50, lon: 47.82 },
  { name: 'Al Mawsil al Jadidah, Iraq', lat: 36.33, lon: 43.11 },
  { name: 'Aleppo, Syria', lat: 36.20, lon: 37.16 },
  { name: 'Andijon, Uzbekistan', lat: 40.78, lon: 72.35 },
  { name: 'Ankara, Turkey', lat: 39.92, lon: 32.85 },
  { name: 'Antananarivo, Madagascar', lat: -18.91, lon: 47.54 },
  { name: 'Antsirabe, Madagascar', lat: -19.87, lon: 47.03 },
  { name: 'Arequipa, Peru', lat: -16.40, lon: -71.54 },
  { name: 'Arhus, Denmark', lat: 56.16, lon: 10.21 },
  { name: 'Ashgabat, Turkmenistan', lat: 37.95, lon: 58.38 },
  { name: 'Asmara, Eritrea', lat: 15.34, lon: 38.93 },
  { name: 'Bamako, Mali', lat: 12.61, lon: -7.98 },
  { name: 'Bamenda, Cameroon', lat: 5.96, lon: 10.15 },
  { name: 'Bangui, Central African Republic', lat: 4.36, lon: 18.55 },
  { name: 'Banja Luka, Bosnia and Herzegovina', lat: 44.78, lon: 17.21 },
  { name: 'Benghazi, Libya', lat: 32.11, lon: 20.07 },
  { name: 'Bharatpur, Nepal', lat: 27.68, lon: 84.44 },
  { name: 'Bissau, Guinea-Bissau', lat: 11.86, lon: -15.60 },
  { name: 'Blantyre, Malawi', lat: -15.78, lon: 35.01 },
  { name: 'Bo, Sierra Leone', lat: 7.96, lon: -11.74 },
  { name: 'Bobo-Dioulasso, Burkina Faso', lat: 11.18, lon: -4.29 },
  { name: 'Borama, Somalia', lat: 9.94, lon: 43.18 },
  { name: 'Bouake, Ivory Coast', lat: 7.69, lon: -5.03 },
  { name: 'Bujumbura, Burundi', lat: -3.38, lon: 29.36 },
  { name: 'Bulawayo, Zimbabwe', lat: -20.15, lon: 28.58 },
  { name: 'Bursa, Turkey', lat: 40.20, lon: 29.06 },
  { name: 'Camagueey, Cuba', lat: 21.38, lon: -77.92 },
  { name: 'Chisinau, Moldova', lat: 47.01, lon: 28.86 },
  { name: 'Ciudad del Este, Paraguay', lat: -25.50, lon: -54.65 },
  { name: 'Cochabamba, Bolivia', lat: -17.38, lon: -66.16 },
  { name: 'Conakry, Guinea', lat: 9.54, lon: -13.68 },
  { name: 'Constantine, Algeria', lat: 36.37, lon: 6.61 },
  { name: 'Cork, Ireland', lat: 51.90, lon: -8.47 },
  { name: 'Cotonou, Benin', lat: 6.37, lon: 2.42 },
  { name: 'Cuenca, Ecuador', lat: -2.90, lon: -79.00 },
  { name: 'Damascus, Syria', lat: 33.51, lon: 36.29 },
  { name: 'Danli, Honduras', lat: 14.03, lon: -86.58 },
  { name: 'Dasoguz, Turkmenistan', lat: 41.84, lon: 59.97 },
  { name: 'Djibouti, Djibouti', lat: 11.59, lon: 43.15 },
  { name: 'Dodoma, Tanzania', lat: -6.17, lon: 35.74 },
  { name: 'Douala, Cameroon', lat: 4.05, lon: 9.70 },
  { name: 'Dushanbe, Tajikistan', lat: 38.54, lon: 68.78 },
  { name: 'Fes, Morocco', lat: 34.03, lon: -5.00 },
  { name: 'Freetown, Sierra Leone', lat: 8.49, lon: -13.24 },
  { name: 'Gaborone, Botswana', lat: -24.65, lon: 25.91 },
  { name: 'Ganja, Azerbaijan', lat: 40.68, lon: 46.36 },
  { name: 'Gaza, Palestinian Territory', lat: 31.50, lon: 34.47 },
  { name: 'Georgetown, Guyana', lat: 6.80, lon: -58.16 },
  { name: 'Gonder, Ethiopia', lat: 12.60, lon: 37.47 },
  { name: 'Graz, Austria', lat: 47.07, lon: 15.44 },
  { name: 'Haiphong, Vietnam', lat: 20.86, lon: 106.68 },
  { name: 'Hamhung, North Korea', lat: 39.92, lon: 127.54 },
  { name: 'Hargeysa, Somalia', lat: 9.56, lon: 44.06 },
  { name: 'Herat, Afghanistan', lat: 34.35, lon: 62.20 },
  { name: 'Homs, Syria', lat: 34.72, lon: 36.73 },
  { name: 'Homyel\', Belarus', lat: 52.43, lon: 30.98 },
  { name: 'Hrodna, Belarus', lat: 53.68, lon: 23.83 },
  { name: 'Iasi, Romania', lat: 47.17, lon: 27.60 },
  { name: 'Ibadan, Nigeria', lat: 7.38, lon: 3.91 },
  { name: 'Irbid, Jordan', lat: 32.56, lon: 35.85 },
  { name: 'Isfara, Tajikistan', lat: 40.13, lon: 70.63 },
  { name: 'Istaravshan, Tajikistan', lat: 39.91, lon: 69.00 },
  { name: 'Jijiga, Ethiopia', lat: 9.35, lon: 42.80 },
  { name: 'Juba, South Sudan', lat: 4.85, lon: 31.58 },
  { name: 'Kakamega, Kenya', lat: 0.28, lon: 34.75 },
  { name: 'Kano, Nigeria', lat: 12.00, lon: 8.52 },
  { name: 'Kaunas, Lithuania', lat: 54.90, lon: 23.91 },
  { name: 'Kenema, Sierra Leone', lat: 7.88, lon: -11.19 },
  { name: 'Kigali, Rwanda', lat: -1.95, lon: 30.06 },
  { name: 'Kingston, Jamaica', lat: 18.00, lon: -76.79 },
  { name: 'Kitwe, Zambia', lat: -12.80, lon: 28.21 },
  { name: 'Kosice, Slovakia', lat: 48.71, lon: 21.26 },
  { name: 'Koutiala, Mali', lat: 12.39, lon: -5.47 },
  { name: 'Kumasi, Ghana', lat: 6.69, lon: -1.62 },
  { name: 'Libreville, Gabon', lat: 0.39, lon: 9.45 },
  { name: 'Lilongwe, Malawi', lat: -13.97, lon: 33.79 },
  { name: 'Linz, Austria', lat: 48.31, lon: 14.29 },
  { name: 'Lome, Togo', lat: 6.13, lon: 1.22 },
  { name: 'Lubumbashi, Democratic Republic of the Congo', lat: -11.66, lon: 27.48 },
  { name: 'Macau, Macao', lat: 22.20, lon: 113.55 },
  { name: 'Managua, Nicaragua', lat: 12.13, lon: -86.25 },
  { name: 'Mandalay, Myanmar', lat: 21.97, lon: 96.08 },
  { name: 'Maracaibo, Venezuela', lat: 10.64, lon: -71.61 },
  { name: 'Maradi, Niger', lat: 13.50, lon: 7.10 },
  { name: 'Maseru, Lesotho', lat: -29.32, lon: 27.48 },
  { name: 'Mazar-e Sharif, Afghanistan', lat: 36.71, lon: 67.11 },
  { name: 'Mbuji-Mayi, Democratic Republic of the Congo', lat: -6.14, lon: 23.59 },
  { name: 'Minsk, Belarus', lat: 53.90, lon: 27.57 },
  { name: 'Misratah, Libya', lat: 32.38, lon: 15.09 },
  { name: 'Mogadishu, Somalia', lat: 2.04, lon: 45.34 },
  { name: 'Monrovia, Liberia', lat: 6.30, lon: -10.80 },
  { name: 'Mwanza, Tanzania', lat: -2.52, lon: 32.90 },
  { name: 'Mzuzu, Malawi', lat: -11.47, lon: 34.02 },
  { name: 'N\'Djamena, Chad', lat: 12.11, lon: 15.04 },
  { name: 'Namangan, Uzbekistan', lat: 41.00, lon: 71.67 },
  { name: 'Nampula, Mozambique', lat: -15.12, lon: 39.27 },
  { name: 'Nassau, Bahamas', lat: 25.06, lon: -77.34 },
  { name: 'Nay Pyi Taw, Myanmar', lat: 19.75, lon: 96.13 },
  { name: 'Ndola, Zambia', lat: -12.96, lon: 28.64 },
  { name: 'Niamey, Niger', lat: 13.51, lon: 2.11 },
  { name: 'Nicosia, Cyprus', lat: 35.17, lon: 33.35 },
  { name: 'Nis, Serbia', lat: 43.32, lon: 21.90 },
  { name: 'Nouakchott, Mauritania', lat: 18.09, lon: -15.98 },
  { name: 'Novi Sad, Serbia', lat: 45.25, lon: 19.84 },
  { name: 'Nzerekore, Guinea', lat: 7.76, lon: -8.82 },
  { name: 'Oran, Algeria', lat: 35.70, lon: -0.64 },
  { name: 'Osh, Kyrgyzstan', lat: 40.53, lon: 72.80 },
  { name: 'Ostrava, Czechia', lat: 49.83, lon: 18.28 },
  { name: 'Ouagadougou, Burkina Faso', lat: 12.37, lon: -1.53 },
  { name: 'Paramaribo, Suriname', lat: 5.87, lon: -55.17 },
  { name: 'Plovdiv, Bulgaria', lat: 42.15, lon: 24.75 },
  { name: 'Podgorica, Montenegro', lat: 42.44, lon: 19.26 },
  { name: 'Pointe-Noire, Republic of the Congo', lat: -4.78, lon: 11.86 },
  { name: 'Pokhara, Nepal', lat: 28.27, lon: 83.97 },
  { name: 'Port-au-Prince, Haiti', lat: 18.54, lon: -72.34 },
  { name: 'Pristina, Kosovo', lat: 42.67, lon: 21.17 },
  { name: 'Rabat, Morocco', lat: 34.01, lon: -6.83 },
  { name: 'San Miguel, El Salvador', lat: 13.48, lon: -88.18 },
  { name: 'San Pedro Sula, Honduras', lat: 15.51, lon: -88.03 },
  { name: 'San Salvador, El Salvador', lat: 13.69, lon: -89.19 },
  { name: 'Sanaa, Yemen', lat: 15.35, lon: 44.21 },
  { name: 'Santa Cruz de la Sierra, Bolivia', lat: -17.79, lon: -63.18 },
  { name: 'Santiago de Cuba, Cuba', lat: 20.02, lon: -75.82 },
  { name: 'Santiago de los Caballeros, Dominican Republic', lat: 19.45, lon: -70.69 },
  { name: 'Sarajevo, Bosnia and Herzegovina', lat: 43.85, lon: 18.36 },
  { name: 'Serekunda, Gambia', lat: 13.44, lon: -16.68 },
  { name: 'Sfax, Tunisia', lat: 34.74, lon: 10.76 },
  { name: 'Shymkent, Kazakhstan', lat: 42.31, lon: 69.60 },
  { name: 'Sikasso, Mali', lat: 11.32, lon: -5.67 },
  { name: 'Skopje, North Macedonia', lat: 42.00, lon: 21.43 },
  { name: 'Sousse, Tunisia', lat: 35.83, lon: 10.64 },
  { name: 'Taichung, Taiwan', lat: 24.15, lon: 120.68 },
  { name: 'Taiz, Yemen', lat: 13.58, lon: 44.02 },
  { name: 'Takeo, Cambodia', lat: 10.99, lon: 104.78 },
  { name: 'Tamale, Ghana', lat: 9.40, lon: -0.84 },
  { name: 'Tampere, Finland', lat: 61.50, lon: 23.79 },
  { name: 'Tegucigalpa, Honduras', lat: 14.08, lon: -87.21 },
  { name: 'Tirana, Albania', lat: 41.33, lon: 19.82 },
  { name: 'Toamasina, Madagascar', lat: -18.15, lon: 49.40 },
  { name: 'Touba, Senegal', lat: 14.86, lon: -15.88 },
  { name: 'Trondheim, Norway', lat: 63.43, lon: 10.40 },
  { name: 'Tuerkmenabat, Turkmenistan', lat: 39.07, lon: 63.58 },
  { name: 'Varna, Bulgaria', lat: 43.22, lon: 27.91 },
  { name: 'Winejok, South Sudan', lat: 9.01, lon: 27.57 },
  { name: 'Wroclaw, Poland', lat: 51.10, lon: 17.03 },
  { name: 'Yaounde, Cameroon', lat: 3.87, lon: 11.52 },
  { name: 'Yei, South Sudan', lat: 4.09, lon: 30.68 },
  { name: 'Zinder, Niger', lat: 13.81, lon: 8.99 },
];

// Coastline data removed — using Natural Earth SVG map (/static/world-map.svg)

function _promptAlmanacLocation() {
  var overlay = document.createElement('div');
  overlay.id = 'almanac-map-overlay';
  overlay.style.cssText = 'position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.88);z-index:200;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:16px;backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px)';

  var gpsBtn = navigator.geolocation
    ? '<button id="almanac-map-gps" style="padding:6px 14px;background:transparent;color:var(--accent);border:1px solid var(--accent);border-radius:6px;font-size:12px;cursor:pointer;opacity:0.8">\uD83D\uDCCD ' + t('alm_use_gps') + '</button>'
    : '';

  // Map uses Natural Earth 110m SVG (public domain) as background
  overlay.innerHTML = '<div style="color:var(--text);font-size:16px;font-weight:600;margin-bottom:4px">' + t('alm_set_location_title') + '</div>' +
    '<div style="color:var(--text3);font-size:12px;margin-bottom:12px">' + t('alm_tap_city') + '</div>' +
    '<div id="almanac-map-wrap" style="position:relative;max-width:560px;width:100%;border-radius:10px;overflow:hidden;border:1px solid var(--border);cursor:crosshair">' +
      '<img src="' + _almAsset('/static/world-map.svg') + '" width="800" height="400" style="display:block;width:100%;height:auto" draggable="false" alt="World map">' +
      '<div id="almanac-map-marker" style="display:none;position:absolute;pointer-events:none">' +
        '<div style="width:20px;height:20px;border:2px solid rgba(210,170,100,0.7);border-radius:50%;position:absolute;left:-10px;top:-10px"></div>' +
        '<div style="width:6px;height:6px;background:#d4aa64;border-radius:50%;position:absolute;left:-3px;top:-3px"></div>' +
      '</div>' +
      '<div id="almanac-map-cities" style="position:absolute;top:0;left:0;right:0;bottom:0;pointer-events:none"></div>' +
    '</div>' +
    '<div id="almanac-map-hint" style="color:var(--text2);font-size:12px;margin-top:8px;min-height:18px"></div>' +
    '<div style="margin-top:10px;display:flex;gap:8px;align-items:center;flex-wrap:wrap;justify-content:center">' +
      '<input id="almanac-map-lat" type="text" placeholder="' + t('alm_latitude') + '" style="width:90px;padding:6px 10px;background:var(--surface);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px;text-align:center">' +
      '<input id="almanac-map-lon" type="text" placeholder="' + t('alm_longitude') + '" style="width:90px;padding:6px 10px;background:var(--surface);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px;text-align:center">' +
      '<button id="almanac-map-ok" style="padding:6px 18px;background:var(--accent);color:#000;border:none;border-radius:6px;font-size:13px;font-weight:600;cursor:pointer">' + t('alm_set') + '</button>' +
      gpsBtn +
      '<button id="almanac-map-cancel" style="padding:6px 14px;background:transparent;color:var(--text3);border:1px solid var(--border);border-radius:6px;font-size:12px;cursor:pointer">' + t('alm_cancel') + '</button>' +
    '</div>';
  document.body.appendChild(overlay);

  var wrap = document.getElementById('almanac-map-wrap');
  var marker = document.getElementById('almanac-map-marker');
  var citiesEl = document.getElementById('almanac-map-cities');

  // Draw city dots on the map
  function drawCities() {
    var rect = wrap.getBoundingClientRect();
    var w = rect.width, h = rect.height;
    var html = '';
    for (var ci = 0; ci < _MAP_CITIES.length; ci++) {
      var c = _MAP_CITIES[ci];
      var x = ((c.lon + 180) / 360 * 100).toFixed(2);
      var y = ((90 - c.lat) / 180 * 100).toFixed(2);
      html += '<div style="position:absolute;left:' + x + '%;top:' + y + '%;pointer-events:auto;cursor:pointer;padding:6px;margin:-6px" data-city="' + ci + '">' +
        '<div style="width:4px;height:4px;background:rgba(210,180,120,0.6);border-radius:50%;box-shadow:0 0 6px rgba(210,170,100,0.2)"></div></div>';
    }
    citiesEl.innerHTML = html;
  }
  drawCities();

  function showMarker(lat, lon) {
    var x = (lon + 180) / 360 * 100;
    var y = (90 - lat) / 180 * 100;
    marker.style.display = 'block';
    marker.style.left = x + '%';
    marker.style.top = y + '%';
  }

  // Click map or city dot
  wrap.onclick = function(e) {
    var cityIdx = e.target.closest('[data-city]');
    var rect = wrap.getBoundingClientRect();
    var lat, lon;
    if (cityIdx) {
      var c = _MAP_CITIES[parseInt(cityIdx.dataset.city)];
      lat = c.lat; lon = c.lon;
      document.getElementById('almanac-map-hint').textContent = c.name + ' (' + _orrNum(c.lat, null, 2) + '\u00b0, ' + _orrNum(c.lon, null, 2) + '\u00b0)';
    } else {
      var clickX = e.clientX - rect.left, clickY = e.clientY - rect.top;
      lon = (clickX / rect.width) * 360 - 180;
      lat = 90 - (clickY / rect.height) * 180;
      // Snap to nearby city
      var snapDist = 15 / rect.width * 360;
      var snapped = false;
      for (var ci = 0; ci < _MAP_CITIES.length; ci++) {
        var c = _MAP_CITIES[ci];
        var dlat = lat - c.lat, dlon = (lon - c.lon) * Math.cos(lat * DEG_TO_RAD);
        if (Math.sqrt(dlat * dlat + dlon * dlon) < snapDist) {
          lat = c.lat; lon = c.lon;
          document.getElementById('almanac-map-hint').textContent = c.name + ' (' + _orrNum(c.lat, null, 2) + '\u00b0, ' + _orrNum(c.lon, null, 2) + '\u00b0)';
          snapped = true;
          break;
        }
      }
      if (!snapped) {
        document.getElementById('almanac-map-hint').textContent = _orrNum(lat, null, 2) + '\u00b0, ' + _orrNum(lon, null, 2) + '\u00b0';
      }
    }
    document.getElementById('almanac-map-lat').value = lat.toFixed(2);
    document.getElementById('almanac-map-lon').value = lon.toFixed(2);
    showMarker(lat, lon);
  };

  document.getElementById('almanac-map-ok').onclick = function() {
    var lat = parseFloat(document.getElementById('almanac-map-lat').value);
    var lon = parseFloat(document.getElementById('almanac-map-lon').value);
    if (!isNaN(lat) && !isNaN(lon)) {
      var locData = { lat: lat, lon: lon };
      var hint = document.getElementById('almanac-map-hint').textContent;
      for (var ci = 0; ci < _MAP_CITIES.length; ci++) {
        if (hint.indexOf(_MAP_CITIES[ci].name) === 0) { locData.name = _MAP_CITIES[ci].name; break; }
      }
      _saveLocation(locData.lat, locData.lon, locData.name);
      document.body.removeChild(overlay);
      _almRepaintFocus();   // location-only refresh, preserves scroll
    }
  };

  // GPS button
  var gpsEl = document.getElementById('almanac-map-gps');
  if (gpsEl) {
    gpsEl.onclick = function() {
      gpsEl.textContent = t('alm_locating');
      navigator.geolocation.getCurrentPosition(function(pos) {
        var lat = pos.coords.latitude, lon = pos.coords.longitude;
        document.getElementById('almanac-map-lat').value = lat.toFixed(2);
        document.getElementById('almanac-map-lon').value = lon.toFixed(2);
        document.getElementById('almanac-map-hint').textContent = t('alm_gps_coords', { lat: _orrNum(lat, null, 2) + '\u00b0', lon: _orrNum(lon, null, 2) + '\u00b0' });
        gpsEl.textContent = '\uD83D\uDCCD ' + t('alm_use_gps');
        showMarker(lat, lon);
      }, function() {
        gpsEl.textContent = t('alm_gps_unavailable');
        setTimeout(function() { gpsEl.textContent = '\uD83D\uDCCD ' + t('alm_use_gps'); }, 2000);
      }, { timeout: 8000 });
    };
  }

  document.getElementById('almanac-map-cancel').onclick = function() {
    document.body.removeChild(overlay);
  };

  overlay.onclick = function(e) {
    if (e.target === overlay) document.body.removeChild(overlay);
  };
}

function _fmtMinutes(m) {
  m = ((m % 1440) + 1440) % 1440;
  var d = new Date(2023, 0, 1, Math.floor(m / 60), Math.round(m % 60));
  // Cached formatter: sunrise/sunset/golden-hour readouts run per travel frame.
  return _tzFmt(null, { hour: 'numeric', minute: '2-digit' }).format(d);
}

// ── Live Sky Scene ──



function _sunPosition(date, lat, lon) {
  var doy = _dayOfYear(date);
  var B = _solarB(doy);
  var EoT = _eqOfTime(B);
  var decl = _solarDeclination(B);
  var solarTime = date.getUTCHours() * 60 + date.getUTCMinutes() + date.getUTCSeconds() / 60 + EoT + lon * 4;
  // Normalize the hour angle to [-180, 180) BEFORE the hemisphere flip below.
  // Unnormalized, western-longitude evenings drove it past -180 and the
  // `> 0` test misfired — reflecting the azimuth east, so the sky scene drew
  // the setting Sun on the wrong side of the sky every evening. Altitude was
  // unaffected (cosine is even), which is why sunrise/sunset times were fine.
  var haDeg = ((solarTime / 4 - 180) % 360 + 540) % 360 - 180;
  var hourAngle = haDeg * DEG_TO_RAD;
  var latRad = lat * DEG_TO_RAD;
  var sinAlt = Math.sin(latRad) * Math.sin(decl) + Math.cos(latRad) * Math.cos(decl) * Math.cos(hourAngle);
  var altitude = Math.asin(sinAlt) * 180 / Math.PI;
  var cosAz = (Math.sin(decl) - Math.sin(latRad) * sinAlt) / (Math.cos(latRad) * Math.cos(Math.asin(sinAlt)));
  cosAz = Math.max(-1, Math.min(1, cosAz));
  if (isNaN(cosAz)) cosAz = 0; // zenith/nadir at poles — azimuth undefined
  var azimuth = Math.acos(cosAz) * 180 / Math.PI;
  if (haDeg > 0) azimuth = 360 - azimuth;
  return { altitude: altitude, azimuth: azimuth };
}

// ── Moon position — simplified lunar alt/az ──
// Equatorial coordinates come from the canonical _moonEqCoords in app.js (the
// same evaluation every moon renderer derives from); this converts them to
// horizontal coordinates (same pipeline as the sun). The disc's screen tilt is
// NOT here — that is _moonView (app.js), shared by the hero, the
// sky-scene moon and the Today card.
function _moonPosition(date, lat, lon) {
  var eq = _moonEqCoords(date);
  var dec = eq.dec, ra = eq.ra;

  // Local sidereal time
  var GMST = (280.46061837 + 360.98564736629 * (eq.JD - JD_J2000)) % 360;
  var LST = (GMST + lon) * DEG_TO_RAD;
  var HA = LST - ra;
  HA = ((HA % (2 * Math.PI)) + 3 * Math.PI) % (2 * Math.PI) - Math.PI; // normalize to [-pi, pi]

  // Horizontal coordinates
  var latR2 = lat * DEG_TO_RAD;
  var sinAlt = Math.sin(latR2) * Math.sin(dec) + Math.cos(latR2) * Math.cos(dec) * Math.cos(HA);
  var altitude = Math.asin(sinAlt) * 180 / Math.PI;
  var cosAz = (Math.sin(dec) - Math.sin(latR2) * sinAlt) / (Math.cos(latR2) * Math.cos(Math.asin(sinAlt)));
  cosAz = Math.max(-1, Math.min(1, cosAz));
  if (isNaN(cosAz)) cosAz = 0; // zenith/nadir at poles — azimuth undefined
  var azimuth = Math.acos(cosAz) * 180 / Math.PI;
  if (HA > 0) azimuth = 360 - azimuth;
  // Geocentric → apparent altitude (F5): topocentric parallax pulls the Moon
  // down (up to ~1° at the horizon), then refraction lifts the apparent disc.
  var hp = Math.asin(6378.14 / _moonDistance(date)) * 180 / Math.PI; // horizontal parallax
  altitude = altitude - hp * Math.cos(altitude * DEG_TO_RAD);
  altitude = _skyRefract(altitude);
  return { altitude: altitude, azimuth: azimuth };
}

// ── Star catalog — bright stars with real RA/Dec coordinates ──
// [RA hours, Dec degrees, visual magnitude]
// 59 stars: major constellations + bright field stars








// ── Palm tree — lush filled fronds ──


// ── Tonight's Sky — planet visibility ──


function _planetVisibility(now) {
  var JD = _dateToJD(now.getTime());
  var T = _jdToJulianCentury(JD);
  var earth = _planetPosition('Earth', T);
  var sunLon = (Math.atan2(-earth.y, -earth.x) * 180 / Math.PI + 360) % 360;
  var results = [];
  for (var i = 0; i < _VISIBLE_PLANETS.length; i++) {
    var name = _VISIBLE_PLANETS[i];
    var pos = _planetPosition(name, T);
    var dx = pos.x - earth.x, dy = pos.y - earth.y;
    var delta = Math.sqrt(dx * dx + dy * dy);
    var geoLon = (Math.atan2(dy, dx) * 180 / Math.PI + 360) % 360;
    var elong = ((geoLon - sunLon) + 540) % 360 - 180; // signed, -180 to +180
    var elongAbs = Math.abs(elong);
    var mag = _planetMagnitude(name, pos.r, delta, earth.r);
    var visible = mag < 5.5 && elongAbs > 12;
    var sky = elong > 0 ? t('alm_evening') : t('alm_morning');
    var dir = elong > 0 ? (elongAbs > 120 ? t('alm_east') : elongAbs > 60 ? t('alm_south') : t('alm_west')) :
                          (elongAbs > 120 ? t('alm_west') : elongAbs > 60 ? t('alm_south') : t('alm_east'));
    results.push({ name: name, elongation: elongAbs, magnitude: mag, visible: visible, sky: sky, direction: dir, distance: delta, color: _PLANETS[name].color });
  }
  return results;
}












// The Analemma — the figure-8 the Sun traces if photographed at the same clock
// time every day for a year. Laid out horizontally: the long axis is solar
// declination (how high the Sun climbs), the short vertical axis is the
// equation of time (how far ahead/behind the clock the real Sun runs). Both
// come straight from the offline solar math already used for sunrise/sunset —
// no data, works forever.
function _renderAnalemma(now) {
  var canvas = document.getElementById('almanac-analemma');
  if (!canvas) return;
  var wrap = canvas.parentElement;
  var dpr = window.devicePixelRatio || 1;
  var w = Math.min(wrap.clientWidth, 460);
  var h = 260;
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  canvas.style.width = w + 'px';
  canvas.style.height = h + 'px';
  var ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  // Sample the whole year. Horizontal position = declination (deg, the wide
  // ±23° swing); vertical position = equation of time (min, the narrow ±16
  // swing) — so the figure-8 lies on its side.
  var pts = [];
  var minDecl = 99, maxDecl = -99, minEot = 99, maxEot = -99;
  for (var d = 1; d <= 366; d++) {
    var B = _solarB(d);
    var eot = _eqOfTime(B);                          // minutes
    var decl = _solarDeclination(B) * 180 / Math.PI; // degrees
    pts.push({ d: d, eot: eot, decl: decl });
    if (decl < minDecl) minDecl = decl; if (decl > maxDecl) maxDecl = decl;
    if (eot < minEot) minEot = eot; if (eot > maxEot) maxEot = eot;
  }
  var padL = 30, padR = 30, padT = 26, padB = 26;
  var padD = (maxDecl - minDecl) * 0.08, padE = (maxEot - minEot) * 0.14;
  minDecl -= padD; maxDecl += padD; minEot -= padE; maxEot += padE;
  // fx: declination → horizontal (summer/high-Sun to the right).
  function fx(decl) { return padL + (decl - minDecl) / (maxDecl - minDecl) * (w - padL - padR); }
  // fy: equation of time → vertical (Sun ahead of the clock plotted upward).
  function fy(eot) { return padT + (maxEot - eot) / (maxEot - minEot) * (h - padT - padB); }

  var styles = getComputedStyle(document.documentElement);
  var amber = (styles.getPropertyValue('--amber') || '#e0b060').trim();
  var faint = (styles.getPropertyValue('--border') || 'rgba(255,255,255,0.12)').trim();

  // Reference lines: equinox meridian (decl 0, vertical) and mean-time line
  // (EoT 0, horizontal).
  ctx.strokeStyle = faint;
  ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(fx(0), padT); ctx.lineTo(fx(0), h - padB); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(padL, fy(0)); ctx.lineTo(w - padR, fy(0)); ctx.stroke();

  // The figure-8 itself.
  ctx.strokeStyle = amber;
  ctx.globalAlpha = 0.85;
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  for (var i = 0; i < pts.length; i++) {
    var X = fx(pts[i].decl), Y = fy(pts[i].eot);
    if (i === 0) ctx.moveTo(X, Y); else ctx.lineTo(X, Y);
  }
  ctx.closePath();
  ctx.stroke();
  ctx.globalAlpha = 1;

  // Month ticks on the 1st of each month, so the loop reads as a calendar you
  // can trace. Label the seasonal turning points with locale-aware month names,
  // placed above the point in the upper half and below in the lower half.
  var seasonMonths = { 0: 1, 3: 1, 5: 1, 8: 1, 11: 1 };
  var loc = (typeof _currentLang !== 'undefined') ? _currentLang : undefined;
  ctx.fillStyle = (styles.getPropertyValue('--text3') || '#888').trim();
  ctx.font = '10px system-ui, sans-serif';
  ctx.textAlign = 'center';
  for (var mo = 0; mo < 12; mo++) {
    var doy = _dayOfYear(new Date(now.getFullYear(), mo, 1));
    var p = pts[doy - 1];
    if (!p) continue;
    var mx = fx(p.decl), my = fy(p.eot);
    ctx.beginPath(); ctx.arc(mx, my, 1.6, 0, Math.PI * 2); ctx.fill();
    if (seasonMonths[mo]) {
      var lbl = new Date(now.getFullYear(), mo, 1).toLocaleDateString(loc, { month: 'short' });
      ctx.fillText(lbl, mx, p.eot >= 0 ? my - 6 : my + 13);
    }
  }
  ctx.textAlign = 'start';

  // Today's Sun.
  // At the moment's own fraction of the day (noon of day d is d, as in the figure's points), so it glides through a time
  // travel and does not step from one day's point to the next.
  var tB = _solarB(Math.min(_dayOfYearFraction(now), 366));
  var td = { eot: _eqOfTime(tB), decl: _solarDeclination(tB) * 180 / Math.PI };
  var tx = fx(td.decl), ty = fy(td.eot);
  var grad = ctx.createRadialGradient(tx, ty, 0, tx, ty, 9);
  grad.addColorStop(0, amber);
  grad.addColorStop(1, 'rgba(224,176,96,0)');
  ctx.fillStyle = grad;
  ctx.beginPath(); ctx.arc(tx, ty, 9, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = '#fff';
  ctx.beginPath(); ctx.arc(tx, ty, 3, 0, Math.PI * 2); ctx.fill();

  // Caption — today's numbers + a one-line explanation.
  var cap = document.getElementById('almanac-analemma-caption');
  if (cap) {
    var mins = Math.abs(td.eot);
    var fastSlow = td.eot >= 0 ? t('alm_sun_ahead') : t('alm_sun_behind');
    cap.innerHTML =
      '<div class="alm-analemma-now">' + t('alm_sun') + ': ' + _lterm('equation_of_time', _orrNum(mins, null, 1) + ' ' + t('alm_min') + ' ' + fastSlow) +
      ' · ' + _lterm('declination', t('alm_declination')) + ' ' + _orrNum(td.decl, null, 1) + '°</div>' +
      '<div class="alm-analemma-desc">' + t('alm_analemma_desc') + '</div>';
  }
}

// On This Day — render the curated space/science milestones for today's date.
// The wrapping section only appears when the day actually has entries, so the
// almanac never shows an empty "On This Day" box.
function _renderOnThisDay(now) {
  var el = document.getElementById('almanac-onthisday');
  if (!el) return;
  var events = _onThisDay(now);
  if (!events.length) { el.innerHTML = ''; return; }
  var thisYear = now.getFullYear();
  var rows = '';
  for (var i = 0; i < events.length; i++) {
    var ev = events[i];
    var ago = thisYear - ev.y;
    var agoStr = ago > 0 ? String(ago) + ' ' + (ago === 1 ? t('alm_year_ago') : t('alm_years_ago')) : '';
    var evText = (window.AlmanacLinks && window.AlmanacLinks.linkifyEvent)
      ? window.AlmanacLinks.linkifyEvent(ev.t, ev.w) : _almEsc(ev.t);
    rows += '<div class="alm-otd-row">' +
      '<div class="alm-otd-year">' + String(ev.y) + '</div>' +
      '<div class="alm-otd-text">' + evText +
      (agoStr ? ' <span class="alm-otd-ago">' + agoStr + '</span>' : '') + '</div></div>';
  }
  el.innerHTML = '<div class="almanac-section">' +
    '<div class="almanac-section-title">' + t('alm_on_this_day') + '</div>' + rows + '</div>';
}

function _renderTonightSky(now) {
  var el = document.getElementById('almanac-tonight');
  if (!el) return;
  var planets = _planetVisibility(now);
  var visible = planets.filter(function(p) { return p.visible; });
  visible.sort(function(a, b) { return a.magnitude - b.magnitude; }); // brightest first
  var notVisible = planets.filter(function(p) { return !p.visible; });
  var html = '';
  if (visible.length === 0) {
    html = '<div class="almanac-info-item" style="text-align:center"><div class="almanac-info-val">' + t('alm_no_planets') + '</div><div class="almanac-info-lbl">' + t('alm_planets_near_sun') + '</div></div>';
  } else {
    for (var i = 0; i < visible.length; i++) {
      var p = visible[i];
      var magStr = _orrNum(p.magnitude, null, 1);
      // Brightness indicator: dots based on magnitude
      var brightness = p.magnitude < -3 ? t('alm_brightness_brilliant') : p.magnitude < -1 ? t('alm_brightness_very_bright') : p.magnitude < 1 ? t('alm_brightness_bright') : p.magnitude < 3 ? t('alm_brightness_visible') : t('alm_brightness_faint');
      html += '<div class="almanac-eclipse-row">' +
        '<div>' +
        '<span class="almanac-eclipse-type" style="color:' + p.color + '">' + _lp(p.name) + '</span>' +
        '<br><span class="almanac-eclipse-date">' + brightness + ' &middot; ' + _lterm('apparent_magnitude', 'mag') + ' ' + magStr + ' &middot; ' + _lterm('elongation', _orrNum(p.elongation, null, 0) + '\u00b0 ' + t('alm_from_sun')) + '</span>' +
        '</div>' +
        '<div class="almanac-eclipse-until" style="font-size:11px">' + p.sky + '<br>' + p.direction + '</div></div>';
    }
    if (notVisible.length > 0) {
      var names = notVisible.map(function(p) { return _lp(p.name); });
      html += '<div style="margin-top:8px;font-size:11px;color:var(--text3);text-align:center">' + names.join(', ') + ' \u2014 ' + t('alm_not_visible_tonight') + '</div>';
    }
  }
  el.innerHTML = html;
}

// ── Meteor Showers ──

var _METEOR_SHOWERS = [
  { key: 'quadrantids', peak: [1, 3], zhr: 120, parent: '2003 EH\u2081', radiant: 'Bo\u00f6tes', speed: 'Medium' },
  { key: 'lyrids', peak: [4, 22], zhr: 18, parent: 'C/1861 G1 Thatcher', radiant: 'Lyra', speed: 'Fast' },
  { key: 'eta_aquariids', peak: [5, 6], zhr: 50, parent: '1P/Halley', radiant: 'Aquarius', speed: 'Fast' },
  { key: 's_delta_aquariids', peak: [7, 30], zhr: 25, parent: '96P/Machholz', radiant: 'Aquarius', speed: 'Medium' },
  { key: 'alpha_capricornids', peak: [7, 30], zhr: 5, parent: '169P/NEAT', radiant: 'Capricornus', speed: 'Slow' },
  { key: 'perseids', peak: [8, 12], zhr: 100, parent: '109P/Swift\u2013Tuttle', radiant: 'Perseus', speed: 'Fast' },
  { key: 'draconids', peak: [10, 8], zhr: 10, parent: '21P/Giacobini\u2013Zinner', radiant: 'Draco', speed: 'Slow' },
  { key: 'orionids', peak: [10, 21], zhr: 20, parent: '1P/Halley', radiant: 'Orion', speed: 'Fast' },
  { key: 'taurids', peak: [11, 5], zhr: 10, parent: '2P/Encke', radiant: 'Taurus', speed: 'Slow' },
  { key: 'leonids', peak: [11, 17], zhr: 15, parent: '55P/Tempel\u2013Tuttle', radiant: 'Leo', speed: 'Fast' },
  { key: 'geminids', peak: [12, 14], zhr: 150, parent: '3200 Phaethon', radiant: 'Gemini', speed: 'Medium' },
  { key: 'ursids', peak: [12, 22], zhr: 10, parent: '8P/Tuttle', radiant: 'Ursa Minor', speed: 'Medium' }
];

function _renderMeteorShowers(now, moon) {
  var el = document.getElementById('almanac-meteors');
  if (!el) return;
  var y = now.getFullYear();
  var upcoming = [];
  // Calendar days, not hours rounded: a shower peaks on the NIGHT of its date,
  // and rounding the time to that date's midnight said "Tonight!" on the peak
  // evening and "Peak!" the morning after.
  var today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  // Check this year and next for upcoming showers
  for (var yr = y; yr <= y + 1; yr++) {
    for (var si = 0; si < _METEOR_SHOWERS.length; si++) {
      var s = _METEOR_SHOWERS[si];
      var peakDate = new Date(yr, s.peak[0] - 1, s.peak[1]);
      var daysUntil = Math.round((peakDate - today) / MS_PER_DAY);
      if (daysUntil >= 0 && daysUntil <= 365) {
        // Moon interference: check moon illumination on peak night
        var peakMoon = _moonPhase(peakDate);
        var moonInterference = peakMoon.illumination > 60 ? t('alm_moon_poor') : peakMoon.illumination > 30 ? t('alm_moon_fair') : t('alm_moon_ideal');
        var moonIcon = peakMoon.illumination > 60 ? '\u{1F315}' : peakMoon.illumination > 30 ? '\u{1F313}' : '\u{1F311}';
        upcoming.push({
          key: s.key, zhr: s.zhr, parent: s.parent, radiant: s.radiant,
          speed: s.speed, date: peakDate, daysUntil: daysUntil,
          moonCondition: moonInterference, moonIcon: moonIcon,
          moonIllum: peakMoon.illumination
        });
      }
    }
  }
  upcoming.sort(function(a, b) { return a.daysUntil - b.daysUntil; });
  upcoming = upcoming.slice(0, 5);

  var html = '';
  for (var i = 0; i < upcoming.length; i++) {
    var s = upcoming[i];
    // A shower at (or just past) its peak gets a highlighted chip; everything
    // else is a plain amber countdown value.
    var isPeaking = s.daysUntil === 0;  // tonight is the peak night
    var untilStr = isPeaking ? t('alm_peak') : s.daysUntil === 1 ? t('alm_tomorrow') : s.daysUntil + ' ' + t('alm_days');
    var untilClass = 'almanac-eclipse-until' + (isPeaking ? ' almanac-eclipse-peak' : '');
    var rateDesc = s.zhr >= 100 ? t('alm_meteor_major') : s.zhr >= 25 ? t('alm_meteor_moderate') : t('alm_meteor_minor');
    var condColor = s.moonCondition === t('alm_moon_ideal') ? 'var(--accent)' : s.moonCondition === t('alm_moon_fair') ? 'var(--text2)' : 'var(--text3)';
    html += '<div class="almanac-eclipse-row">' +
      '<div>' +
      '<span class="almanac-eclipse-type">' + _alLink('shower:' + s.key, t('alm_shower_' + s.key)) + '</span>' +
      '<br><span class="almanac-eclipse-date">~' + s.zhr + t('alm_per_hour') + ' &middot; ' + _lc(s.radiant) + ' &middot; ' + t('alm_speed_' + s.speed.toLowerCase()) +
      ' &middot; ' + t('alm_shower_parent', { name: _alLink('parent:' + s.key, _almEsc(s.parent)) }) +
      ' &middot; <span class="almanac-eclipse-moon" style="color:' + condColor + '"><span class="alm-emoji">' + s.moonIcon + '</span> ' + s.moonCondition + '</span></span>' +
      '</div>' +
      '<div class="' + untilClass + '">' + untilStr + '</div></div>';
  }
  html += '<div style="margin-top:10px;font-size:11px;color:var(--text3)">' + t('alm_moon_conditions') + ': ' +
    '<span class="alm-emoji">\u{1F311}</span> ' + t('alm_moon_ideal_desc') + ' &middot; <span class="alm-emoji">\u{1F313}</span> ' + t('alm_moon_fair') + ' &middot; <span class="alm-emoji">\u{1F315}</span> ' + t('alm_moon_poor_desc') + '</div>';
  el.innerHTML = html;
}

// ── Celestial Events — conjunctions, oppositions, elongations ──

function _scanCelestialEvents(now) {
  var JD0 = _dateToJD(now.getTime());
  var scanNames = ['Mercury', 'Venus', 'Mars', 'Jupiter', 'Saturn'];
  var events = [];

  // Precompute positions at 2-day intervals for 400 days (speed vs accuracy tradeoff)
  var DAYS = 400, STEP = 2;
  var cache = {};
  for (var d = 0; d <= DAYS; d += STEP) {
    var T = _jdToJulianCentury(JD0 + d);
    cache[d] = { Earth: _planetPosition('Earth', T) };
    for (var pi = 0; pi < scanNames.length; pi++) {
      cache[d][scanNames[pi]] = _planetPosition(scanNames[pi], T);
    }
  }

  // Scan for conjunctions (angular separation < 5° between planet pairs)
  for (var i = 0; i < scanNames.length - 1; i++) {
    for (var j = i + 1; j < scanNames.length; j++) {
      var bestSep = 999, bestDay = 0;
      for (var d = STEP; d <= DAYS; d += STEP) {
        var e = cache[d].Earth;
        var p1 = cache[d][scanNames[i]], p2 = cache[d][scanNames[j]];
        var lon1 = Math.atan2(p1.y - e.y, p1.x - e.x);
        var lon2 = Math.atan2(p2.y - e.y, p2.x - e.x);
        var sep = Math.abs(((lon1 - lon2) * 180 / Math.PI + 540) % 360 - 180);
        if (sep < bestSep) { bestSep = sep; bestDay = d; }
      }
      if (bestSep < 5) {
        events.push({ type: 'conjunction', planets: [scanNames[i], scanNames[j]],
          separation: bestSep, daysUntil: bestDay,
          date: new Date(now.getTime() + bestDay * MS_PER_DAY) });
      }
    }
  }

  // Scan for oppositions (Mars, Jupiter, Saturn — elongation nearest 180°)
  var outerPlanets = ['Mars', 'Jupiter', 'Saturn'];
  for (var pi = 0; pi < outerPlanets.length; pi++) {
    var bestDiff = 999, bestDay = 0;
    for (var d = STEP; d <= DAYS; d += STEP) {
      var e = cache[d].Earth;
      var p = cache[d][outerPlanets[pi]];
      if (!p) continue;
      var sunLon = Math.atan2(-e.y, -e.x);
      var geoLon = Math.atan2(p.y - e.y, p.x - e.x);
      var elong = Math.abs(((geoLon - sunLon) * 180 / Math.PI + 540) % 360 - 180);
      var diff = Math.abs(180 - elong);
      if (diff < bestDiff) { bestDiff = diff; bestDay = d; }
    }
    if (bestDiff < 8 && bestDay > 0) {
      events.push({ type: 'opposition', planet: outerPlanets[pi], daysUntil: bestDay,
        date: new Date(now.getTime() + bestDay * MS_PER_DAY) });
    }
  }

  // Scan for greatest elongation (Mercury, Venus — max angular distance from sun)
  var innerPlanets = ['Mercury', 'Venus'];
  for (var pi = 0; pi < innerPlanets.length; pi++) {
    // Find local maxima in elongation
    var prevElong = 0, rising = false, bestElong = 0, bestDay = 0, foundCount = 0;
    for (var d = STEP; d <= DAYS && foundCount < 2; d += STEP) {
      var e = cache[d].Earth;
      var p = cache[d][innerPlanets[pi]];
      if (!p) continue;
      var sunLon = Math.atan2(-e.y, -e.x);
      var geoLon = Math.atan2(p.y - e.y, p.x - e.x);
      var elong = Math.abs(((geoLon - sunLon) * 180 / Math.PI + 540) % 360 - 180);
      if (elong > prevElong) {
        rising = true; bestElong = elong; bestDay = d;
      } else if (rising && elong < prevElong && bestElong > 15) {
        // Determine if evening or morning
        var signedElong = ((geoLon - sunLon) * 180 / Math.PI + 540) % 360 - 180;
        var sky = signedElong > 0 ? 'evening' : 'morning';
        events.push({ type: 'elongation', planet: innerPlanets[pi], elongation: bestElong,
          sky: sky, daysUntil: bestDay, date: new Date(now.getTime() + bestDay * MS_PER_DAY) });
        rising = false; bestElong = 0; foundCount++;
      }
      prevElong = elong;
    }
  }

  events.sort(function(a, b) { return a.daysUntil - b.daysUntil; });
  return events;
}

function _renderCelestialEvents(now) {
  var el = document.getElementById('almanac-events');
  if (!el) return;
  var events = _scanCelestialEvents(now);
  var _almLocale = (typeof _currentLang !== 'undefined') ? _currentLang : 'en';

  var html = '';
  if (events.length === 0) {
    html = '<div style="text-align:center;color:var(--text3);font-size:13px;padding:12px 0">' + t('alm_no_events') + '</div>';
  } else {
    var soonEvents = [], laterEvents = [];
    for (var i = 0; i < events.length; i++) {
      if (events[i].daysUntil <= 60) soonEvents.push(events[i]);
      else laterEvents.push(events[i]);
    }
    var allVisible = soonEvents.concat(laterEvents);
    for (var i = 0; i < allVisible.length; i++) {
      var ev = allVisible[i];
      var dateStr = ev.date.toLocaleDateString(_almLocale, _almEraOpts(ev.date, { month: 'short', day: 'numeric', year: 'numeric' }));
      var untilStr = ev.daysUntil <= 1 ? t('alm_now_exclaim') : ev.daysUntil + ' ' + t('alm_days');
      var title, detail;
      if (ev.type === 'conjunction') {
        title = _lp(ev.planets[0]) + ' \u2013 ' + _lp(ev.planets[1]) + ' ' + _lterm('conjunction', t('alm_conjunction'));
        detail = _orrNum(ev.separation, null, 1) + '\u00b0 ' + t('alm_apart') + ' &middot; ' + dateStr;
      } else if (ev.type === 'opposition') {
        title = _lp(ev.planet) + ' ' + _lterm('opposition', t('alm_at_opposition'));
        detail = t('alm_closest_brightest') + ' &middot; ' + dateStr;
      } else if (ev.type === 'elongation') {
        title = t('alm_event_elongation', { planet: _lp(ev.planet), event: _lterm('elongation', t('alm_greatest_elongation')) });
        var skyLabel = ev.sky === 'evening' ? t('alm_evening_sky') : t('alm_morning_sky');
        detail = _orrNum(ev.elongation, null, 1) + '\u00b0 &middot; ' + skyLabel + ' &middot; ' + dateStr;
      }
      var hidden = (i >= soonEvents.length && laterEvents.length > 0) ? ' style="display:none" class="almanac-eclipse-row almanac-event-later"' : ' class="almanac-eclipse-row"';
      html += '<div' + hidden + '>' +
        '<div><span class="almanac-eclipse-type">' + title + '</span><br>' +
        '<span class="almanac-eclipse-date">' + detail + '</span></div>' +
        '<div class="almanac-eclipse-until">' + untilStr + '</div></div>';
    }
    if (laterEvents.length > 0) {
      html += '<div style="text-align:center;margin-top:8px">' +
        '<a class="almanac-location-link" onclick="var els=document.querySelectorAll(\'.almanac-event-later\');for(var i=0;i<els.length;i++)els[i].style.display=\'\';this.parentElement.style.display=\'none\'">' +
        t('alm_show_more', { n: laterEvents.length }) + '</a></div>';
    }
  }
  el.innerHTML = html;
}

// ── Almanac Calendar — wall calendar with events ──

// Easter — Anonymous Gregorian algorithm (Meeus/Jones/Butcher)
function _computeEaster(year) {
  var a = year % 19, b = Math.floor(year / 100), c = year % 100;
  var d = Math.floor(b / 4), e = b % 4, f = Math.floor((b + 8) / 25);
  var g = Math.floor((b - f + 1) / 3), h = (19 * a + b - d - g + 15) % 30;
  var i = Math.floor(c / 4), k = c % 4;
  var l = (32 + 2 * e + 2 * i - h - k) % 7;
  var m = Math.floor((a + 11 * h + 22 * l) / 451);
  var month = Math.floor((h + l - 7 * m + 114) / 31);
  var day = ((h + l - 7 * m + 114) % 31) + 1;
  return { month: month, day: day };
}

// Nth weekday of month: weekday 0=Sun..6=Sat, n=1..5
function _nthWeekday(year, month, weekday, n) {
  var first = new Date(year, month - 1, 1).getDay();
  var day = 1 + ((weekday - first + 7) % 7) + (n - 1) * 7;
  return day;
}

// Last weekday of month
function _lastWeekday(year, month, weekday) {
  var last = new Date(year, month, 0); // last day of month
  var lastDay = last.getDate();
  var lastDow = last.getDay();
  var diff = (lastDow - weekday + 7) % 7;
  return lastDay - diff;
}

// Hindu & Sikh holidays — verified dates from drikpanchang.com (New Delhi panchang)
// Lookup table used for accuracy: Hindu calendar dates depend on tithi-at-sunrise in IST,
// which can't be reliably computed from astronomical data alone (±1 day errors).
// For years outside the table, falls back to lunar approximation.
var _HINDU_SIKH_DATES = {
  //       Holi        Ram Navami  Raksha B.   Janmasht.   Ganesh Ch.  Navratri    Dussehra    Diwali      Guru Nanak
  2024: [[3,25],      [4,17],     [8,19],     [8,26],     [9,7],      [10,3],     [10,12],    [11,1],     [11,15]],
  2025: [[3,14],      [4,6],      [8,9],      [8,15],     [8,27],     [9,22],     [10,2],     [10,20],    [11,5]],
  2026: [[3,4],       [3,26],     [8,28],     [9,4],      [9,14],     [10,11],    [10,20],    [11,8],     [11,24]],
  2027: [[3,22],      [4,15],     [8,17],     [8,25],     [9,3],      [9,30],     [10,9],     [10,28],    [11,14]],
  2028: [[3,11],      [4,3],      [8,5],      [8,13],     [8,23],     [9,19],     [9,27],     [10,17],    [11,2]],
  2029: [[3,1],       [4,23],     [8,23],     [9,1],      [9,11],     [10,8],     [10,16],    [11,5],     [11,21]],
  2030: [[3,20],      [4,12],     [8,13],     [8,21],     [9,1],      [9,28],     [10,6],     [10,25],    [11,10]]
};
var _HINDU_SIKH_NAMES = [
  'Holi', 'Ram Navami', 'Raksha Bandhan', 'Janmashtami', 'Ganesh Chaturthi',
  'Navratri begins', 'Dussehra', 'Diwali', 'Guru Nanak Jayanti'
];
var _hinduSikhCache = { year: 0, holidays: [] };
function _hinduSikhHolidays(year) {
  if (_hinduSikhCache.year === year) return _hinduSikhCache.holidays;
  var h = [];
  // Fixed Gregorian dates (solar, not lunar — same every year)
  h.push({m: 1, d: 14, name: 'Makar Sankranti'});
  h.push({m: 4, d: 14, name: 'Vaisakhi'});
  // Use lookup table for verified years
  var table = _HINDU_SIKH_DATES[year];
  if (table) {
    for (var i = 0; i < table.length; i++) {
      h.push({m: table[i][0], d: table[i][1], name: _HINDU_SIKH_NAMES[i]});
    }
  } else {
    // Fallback for years outside table: approximate from lunar phase
    h = h.concat(_hinduSikhApprox(year));
  }
  _hinduSikhCache = { year: year, holidays: h };
  return h;
}

// Approximate Hindu holidays from lunar phases (fallback for years without verified dates)
function _findMoonNear(year, anchorMonth, anchorDay, type) {
  var target = type === 'full' ? 0.5 : 0;
  var anchor = new Date(year, anchorMonth - 1, anchorDay);
  var best = null, bestDist = 1;
  for (var i = -15; i <= 15; i++) {
    var d = new Date(anchor.getTime() + i * 86400000);
    var p = _moonPhase(d).phase;
    var dist = Math.abs(p - target);
    if (dist > 0.5) dist = 1 - dist;
    if (dist < bestDist) { bestDist = dist; best = d; }
  }
  return best ? { month: best.getMonth() + 1, day: best.getDate() } : null;
}
function _hinduSikhApprox(year) {
  var h = [];
  var chaitra = _findMoonNear(year, 3, 29, 'new');
  if (!chaitra) return h;
  var _nmBase = new Date(year, chaitra.month - 1, chaitra.day);
  function _nthNM(n) {
    var approx = new Date(_nmBase.getTime() + Math.round(n * 29.53) * 86400000);
    return _findMoonNear(approx.getFullYear(), approx.getMonth() + 1, approx.getDate(), 'new');
  }
  function _purnima(nm) {
    if (!nm) return null;
    var approx = new Date(year, nm.month - 1, nm.day + 15);
    return _findMoonNear(approx.getFullYear(), approx.getMonth() + 1, approx.getDate(), 'full');
  }
  var preC = new Date(year, chaitra.month - 1, chaitra.day - 15);
  var holi = _findMoonNear(preC.getFullYear(), preC.getMonth() + 1, preC.getDate(), 'full');
  if (holi) h.push({m: holi.month, d: holi.day, name: 'Holi'});
  var rn = new Date(year, chaitra.month - 1, chaitra.day + 9);
  h.push({m: rn.getMonth() + 1, d: rn.getDate(), name: 'Ram Navami'});
  var nm4 = _nthNM(4);
  var sp = _purnima(nm4);
  if (sp) {
    h.push({m: sp.month, d: sp.day, name: 'Raksha Bandhan'});
    var jk = new Date(year, sp.month - 1, sp.day + 8);
    h.push({m: jk.getMonth() + 1, d: jk.getDate(), name: 'Janmashtami'});
  }
  var nm5 = _nthNM(5);
  if (nm5) { var gc = new Date(year, nm5.month - 1, nm5.day + 4); h.push({m: gc.getMonth() + 1, d: gc.getDate(), name: 'Ganesh Chaturthi'}); }
  var nm6 = _nthNM(6);
  if (nm6) {
    var nv = new Date(year, nm6.month - 1, nm6.day + 1); h.push({m: nv.getMonth() + 1, d: nv.getDate(), name: 'Navratri begins'});
    var ds = new Date(year, nm6.month - 1, nm6.day + 10); h.push({m: ds.getMonth() + 1, d: ds.getDate(), name: 'Dussehra'});
  }
  var nm7 = _nthNM(7);
  if (nm7) h.push({m: nm7.month, d: nm7.day, name: 'Diwali'});
  var kp = _purnima(nm7);
  if (kp) h.push({m: kp.month, d: kp.day, name: 'Guru Nanak Jayanti'});
  return h;
}

// ── Region-aware Gregorian holidays (issue #28) ─────────────────────────
// The Gregorian calendar used to show a US-only view of the world. The
// international base always renders; a region pack layers national days on
// top. Region comes from the browser locale's country subtag, then the IANA
// timezone. All offline — data + date math, no APIs.
// fixed: [month, day, label]; nth: [month, weekday(0=Sun), n, label] where
// n=-1 means last; dst: 'us' | 'eu' | 'au' | null.
var _REGION_HOLIDAYS = {
  US: {
    fixed: [[2, 2, 'Groundhog Day'], [4, 15, 'Tax Day'], [5, 5, 'Cinco de Mayo'], [6, 14, 'Flag Day'], [6, 19, 'Juneteenth'], [7, 4, 'Independence Day'], [9, 11, 'Patriot Day'], [11, 11, 'Veterans Day'], [12, 26, 'Kwanzaa']],
    nth: [[1, 1, 3, 'Martin Luther King Jr. Day'], [2, 0, 2, 'Super Bowl Sunday'], [2, 1, 3, "Presidents' Day"], [5, 1, -1, 'Memorial Day'], [9, 1, 1, 'Labor Day'], [10, 1, 2, "Indigenous Peoples' Day"], [11, 4, 4, 'Thanksgiving']],
    dst: 'us'
  },
  CA: {
    fixed: [[7, 1, 'Canada Day'], [9, 30, 'Truth and Reconciliation Day'], [12, 26, 'Boxing Day']],
    nth: [[9, 1, 1, 'Labour Day'], [10, 1, 2, 'Thanksgiving']],
    dst: 'us'
  },
  GB: {
    fixed: [[4, 23, "St. George's Day"], [11, 5, 'Guy Fawkes Night'], [11, 11, 'Remembrance Day'], [12, 26, 'Boxing Day']],
    nth: [[5, 1, 1, 'Early May Bank Holiday'], [5, 1, -1, 'Spring Bank Holiday'], [8, 1, -1, 'Summer Bank Holiday']],
    dst: 'eu'
  },
  IE: { fixed: [[2, 1, "St. Brigid's Day"], [12, 26, "St. Stephen's Day"]], nth: [[10, 1, -1, 'October Bank Holiday']], dst: 'eu' },
  FR: { fixed: [[5, 8, 'Victory in Europe Day'], [7, 14, 'Bastille Day'], [11, 11, 'Armistice Day']], dst: 'eu' },
  DE: { fixed: [[10, 3, 'German Unity Day'], [12, 6, 'Nikolaus'], [12, 26, 'Second Christmas Day']], dst: 'eu' },
  IT: { fixed: [[4, 25, 'Liberation Day'], [6, 2, 'Republic Day'], [8, 15, 'Ferragosto'], [12, 26, "St. Stephen's Day"]], dst: 'eu' },
  ES: { fixed: [[10, 12, 'Fiesta Nacional'], [12, 6, 'Constitution Day'], [12, 8, 'Immaculate Conception']], dst: 'eu' },
  AU: { fixed: [[1, 26, 'Australia Day'], [4, 25, 'ANZAC Day'], [12, 26, 'Boxing Day']], dst: 'au' },
  NZ: { fixed: [[2, 6, 'Waitangi Day'], [4, 25, 'ANZAC Day'], [12, 26, 'Boxing Day']], dst: 'au' },
  IN: { fixed: [[1, 26, 'Republic Day'], [8, 15, 'Independence Day'], [10, 2, 'Gandhi Jayanti']], dst: null },
  BR: { fixed: [[4, 21, 'Tiradentes'], [9, 7, 'Independence Day'], [10, 12, 'Nossa Senhora Aparecida'], [11, 15, 'Republic Day'], [11, 20, 'Black Consciousness Day']], dst: null },
  MX: { fixed: [[2, 5, 'Constitution Day'], [5, 5, 'Cinco de Mayo'], [9, 16, 'Independence Day'], [11, 1, 'Day of the Dead'], [11, 2, 'Day of the Dead II']], dst: null },
  JP: { fixed: [[2, 11, 'National Foundation Day'], [4, 29, 'Showa Day'], [5, 3, 'Constitution Day'], [5, 5, "Children's Day"], [8, 11, 'Mountain Day'], [11, 3, 'Culture Day']], dst: null },
  CN: { fixed: [[5, 4, 'Youth Day'], [10, 1, 'National Day']], dst: null },
  ZA: { fixed: [[3, 21, 'Human Rights Day'], [4, 27, 'Freedom Day'], [6, 16, 'Youth Day'], [9, 24, 'Heritage Day'], [12, 16, 'Day of Reconciliation'], [12, 26, 'Day of Goodwill']], dst: null },
  RU: { fixed: [[1, 7, 'Orthodox Christmas'], [2, 23, 'Defender of the Fatherland Day'], [5, 9, 'Victory Day'], [6, 12, 'Russia Day'], [11, 4, 'Unity Day']], dst: null },
  // Pseudo-region: European locale without its own pack — correct DST rule.
  EU: { fixed: [[12, 26, 'Boxing Day']], dst: 'eu' }
};

// Timezones that pin a region when the locale has no country subtag.
var _TZ_REGION = {
  'Europe/London': 'GB', 'Europe/Dublin': 'IE', 'Europe/Paris': 'FR',
  'Europe/Berlin': 'DE', 'Europe/Rome': 'IT', 'Europe/Madrid': 'ES',
  'America/Toronto': 'CA', 'America/Vancouver': 'CA',
  'Australia/Sydney': 'AU', 'Australia/Melbourne': 'AU', 'Australia/Adelaide': 'AU', 'Australia/Perth': 'AU',
  'Pacific/Auckland': 'NZ', 'Asia/Kolkata': 'IN', 'America/Sao_Paulo': 'BR',
  'America/Mexico_City': 'MX', 'Asia/Tokyo': 'JP', 'Asia/Shanghai': 'CN',
  'Africa/Johannesburg': 'ZA', 'Europe/Moscow': 'RU'
};

// Nearest-anchor country resolution for map clicks. Anchors tagged '' are
// major non-pack countries — they exist so a click on, say, Nigeria gets
// the international set instead of snapping to the nearest pack country.
// Coarse by design: ~80 anchors, borders are approximate.
var _REGION_ANCHORS = [
  [40.7, -74.0, 'US'], [34.1, -118.2, 'US'], [41.9, -87.6, 'US'], [29.8, -95.4, 'US'], [39.7, -105.0, 'US'], [47.6, -122.3, 'US'], [25.8, -80.2, 'US'], [42.4, -71.1, 'US'], [61.2, -149.9, 'US'], [21.3, -157.9, 'US'],
  [49.3, -123.1, 'CA'], [51.0, -114.1, 'CA'], [43.7, -79.4, 'CA'], [45.5, -73.6, 'CA'], [44.6, -63.6, 'CA'], [53.5, -113.5, 'CA'],
  [19.4, -99.1, 'MX'], [25.7, -100.3, 'MX'], [21.2, -86.8, 'MX'],
  [-23.6, -46.6, 'BR'], [-15.8, -47.9, 'BR'], [-3.1, -60.0, 'BR'], [-8.1, -34.9, 'BR'],
  [51.5, -0.1, 'GB'], [53.5, -2.2, 'GB'], [55.9, -3.2, 'GB'], [53.3, -6.3, 'IE'],
  [48.9, 2.4, 'FR'], [45.8, 4.8, 'FR'], [43.6, 1.4, 'FR'],
  [52.5, 13.4, 'DE'], [48.1, 11.6, 'DE'], [50.1, 8.7, 'DE'],
  [41.9, 12.5, 'IT'], [45.5, 9.2, 'IT'], [40.9, 14.3, 'IT'],
  [40.4, -3.7, 'ES'], [41.4, 2.2, 'ES'], [37.4, -6.0, 'ES'],
  [-33.9, 151.2, 'AU'], [-37.8, 145.0, 'AU'], [-27.5, 153.0, 'AU'], [-31.9, 115.9, 'AU'], [-34.9, 138.6, 'AU'], [-12.5, 130.8, 'AU'],
  [-36.8, 174.8, 'NZ'], [-41.3, 174.8, 'NZ'], [-43.5, 172.6, 'NZ'],
  [28.6, 77.2, 'IN'], [19.1, 72.9, 'IN'], [22.6, 88.4, 'IN'], [13.1, 80.3, 'IN'], [12.9, 77.6, 'IN'],
  [35.7, 139.7, 'JP'], [34.7, 135.5, 'JP'], [43.1, 141.4, 'JP'],
  [39.9, 116.4, 'CN'], [31.2, 121.5, 'CN'], [30.6, 104.1, 'CN'], [23.1, 113.3, 'CN'], [43.8, 87.6, 'CN'],
  [55.8, 37.6, 'RU'], [59.9, 30.4, 'RU'], [55.0, 82.9, 'RU'], [56.8, 60.6, 'RU'], [43.1, 131.9, 'RU'],
  [-26.2, 28.0, 'ZA'], [-33.9, 18.4, 'ZA'], [-29.9, 31.0, 'ZA'],
  [64.1, -21.9, ''], [59.9, 10.8, ''], [59.3, 18.1, ''], [60.2, 24.9, ''], [52.2, 21.0, ''], [48.2, 16.4, ''], [47.4, 8.5, ''], [52.4, 4.9, ''], [50.8, 4.4, ''], [38.7, -9.1, ''], [38.0, 23.7, ''], [41.0, 28.9, ''], [50.5, 30.5, ''], [44.4, 26.1, ''], [47.5, 19.0, ''], [50.1, 14.4, ''], [55.7, 12.6, ''],
  [30.0, 31.2, ''], [6.5, 3.4, ''], [-1.3, 36.8, ''], [9.0, 38.7, ''], [33.6, -7.6, ''], [36.8, 10.2, ''], [-4.3, 15.3, ''], [5.6, -0.2, ''],
  [24.7, 46.7, ''], [25.2, 55.3, ''], [35.7, 51.4, ''], [33.3, 44.4, ''], [32.1, 34.8, ''], [24.9, 67.0, ''], [23.8, 90.4, ''], [27.7, 85.3, ''], [6.9, 79.9, ''],
  [13.8, 100.5, ''], [21.0, 105.8, ''], [14.6, 121.0, ''], [-6.2, 106.8, ''], [3.1, 101.7, ''], [1.4, 103.8, ''], [37.6, 127.0, ''], [25.0, 121.6, ''], [47.9, 106.9, ''],
  [-34.6, -58.4, ''], [-33.4, -70.7, ''], [-12.0, -77.0, ''], [4.7, -74.1, ''], [10.5, -66.9, ''], [23.1, -82.4, ''], [14.6, -90.5, '']
];

// Location (map click / city pick / GPS) → holiday region. Nearest anchor
// wins; nothing within ~15 degrees (open ocean) means international-only.
function _almRegionForLocation(lat, lon) {
  var best = '', bestD = Infinity;
  for (var i = 0; i < _REGION_ANCHORS.length; i++) {
    var a = _REGION_ANCHORS[i];
    var dlat = lat - a[0];
    var dlon = (lon - a[1]) * Math.cos(lat * DEG_TO_RAD);
    var d = dlat * dlat + dlon * dlon;
    if (d < bestD) { bestD = d; best = a[2]; }
  }
  return bestD <= 225 ? best : '';
}

// Localized country name for the caption ("Showing United States holidays")
function _almRegionName(region) {
  if (!region || region === 'EU') return '';
  try {
    var lang = (typeof _currentLang !== 'undefined' && _currentLang) ? _currentLang : 'en';
    return new Intl.DisplayNames([lang], { type: 'region' }).of(region) || region;
  } catch (e) { return region; }
}

function _almRegion() {
  // The chosen location is the source of truth: clicking Italy on the map
  // means Italian holidays, whatever the browser locale says.
  var loc = _getLocation();
  if (loc.stored) return _almRegionForLocation(loc.lat, loc.lon);
  try {
    var m = String(navigator.language || '').match(/[-_]([A-Za-z]{2})(\b|$)/);
    if (m) {
      var r = m[1].toUpperCase();
      if (_REGION_HOLIDAYS[r]) return r;
      // Known locale country without a pack: still want the right DST rule
      if (/^(AT|BE|BG|CH|CY|CZ|DK|EE|FI|GR|HR|HU|LT|LU|LV|MT|NL|NO|PL|PT|RO|SE|SI|SK|UA)$/.test(r)) return 'EU';
    }
  } catch (e) {}
  try {
    var tz = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
    if (_TZ_REGION[tz]) return _TZ_REGION[tz];
    if (tz.indexOf('Europe/') === 0) return 'EU';
    if (tz.indexOf('America/') === 0) return 'US';
  } catch (e) {}
  return '';
}

function _applyRegionHolidays(region, year, month, add, worldwide) {
  var pack = _REGION_HOLIDAYS[region];
  if (!pack) return;
  // Region-scoped: the caption already names the country, so each entry's tag is
  // just its colour. Worldwide: 18 packs at once, so every entry carries the
  // full country name ("Bastille Day · France") to say whose day it is — the
  // same ISO→name map the cell tooltip uses, falling back to the ISO code if
  // Intl.DisplayNames is unavailable.
  var src = _almRegionName(region) || region;
  var i;
  for (i = 0; i < (pack.fixed || []).length; i++) {
    var fx = pack.fixed[i];
    if (fx[0] === month) add(fx[1], fx[2], 'holiday', '', src, region);
  }
  for (i = 0; i < (pack.nth || []).length; i++) {
    var nh = pack.nth[i];
    if (nh[0] !== month) continue;
    var day = nh[2] === -1 ? _lastWeekday(year, month, nh[1]) : _nthWeekday(year, month, nh[1], nh[2]);
    add(day, nh[3], 'holiday', '', src, region);
  }
  // Clock changes are location-specific; layering 18 countries' worth would be
  // pure noise, so only the single region-scoped pack contributes them.
  if (worldwide) return;
  // Clock changes: labels hold both hemispheres (October IS spring in AU)
  var dst = pack.dst;
  if (dst === 'us') {
    if (month === 3) add(_nthWeekday(year, 3, 0, 2), 'Spring Forward', 'seasonal', '', '', '', 'term:daylight_saving');
    if (month === 11) add(_nthWeekday(year, 11, 0, 1), 'Fall Back', 'seasonal', '', '', '', 'term:daylight_saving');
  } else if (dst === 'eu') {
    if (month === 3) add(_lastWeekday(year, 3, 0), 'Clocks Forward', 'seasonal', '', '', '', 'term:daylight_saving');
    if (month === 10) add(_lastWeekday(year, 10, 0), 'Clocks Back', 'seasonal', '', '', '', 'term:daylight_saving');
  } else if (dst === 'au') {
    if (month === 10) add(_nthWeekday(year, 10, 0, 1), 'Clocks Forward', 'seasonal', '', '', '', 'term:daylight_saving');
    if (month === 4) add(_nthWeekday(year, 4, 0, 1), 'Clocks Back', 'seasonal', '', '', '', 'term:daylight_saving');
  }
}

// Worldwide scope: layer every national pack (skipping the EU pseudo-region,
// which carries no national days of its own, only a DST rule). Each entry is
// tagged with its full country name (ISO code as fallback) via the worldwide
// path of _applyRegionHolidays.
function _applyAllRegionHolidays(year, month, add) {
  for (var iso in _REGION_HOLIDAYS) {
    if (iso === 'EU') continue;
    _applyRegionHolidays(iso, year, month, add, true);
  }
}

// ── Equinoxes & solstices: computed, not hardcoded (Meeus ch. 27) ──────
// JDE0 mean-instant polynomials (valid 1000-3000 CE) plus the 24-term
// periodic correction — accurate to minutes. The old code pinned fixed
// dates (Mar 20/Jun 20/Sep 22/Dec 21), which drift a day across years.
var _SEASON_JDE0 = [
  [2451623.80984, 365242.37404, -0.05169, 0.00411, 0.00057],   // March eq. (Meeus 27.B; signs were transcribed flipped)
  [2451716.56767, 365241.62603, 0.00325, 0.00888, -0.00030],   // June sol.
  [2451810.21715, 365242.01767, -0.11575, 0.00337, 0.00078],   // Sept eq.
  [2451900.05952, 365242.74049, -0.06223, -0.00823, 0.00032]   // Dec sol.
];
var _SEASON_PERIODIC = [
  [485, 324.96, 1934.136], [203, 337.23, 32964.467], [199, 342.08, 20.186],
  [182, 27.85, 445267.112], [156, 73.14, 45036.886], [136, 171.52, 22518.443],
  [77, 222.54, 65928.934], [74, 296.72, 3034.906], [70, 243.58, 9037.513],
  [58, 119.81, 33718.147], [52, 297.17, 150.678], [50, 21.02, 2281.226],
  [45, 247.54, 29929.562], [44, 325.15, 31555.956], [29, 60.93, 4443.417],
  [18, 155.12, 67555.328], [17, 288.79, 4562.452], [16, 198.04, 62894.029],
  [14, 199.76, 31436.921], [12, 95.39, 14577.848], [12, 287.11, 31931.756],
  [12, 320.81, 34777.259], [9, 227.73, 1222.114], [8, 15.45, 16859.074]
];

function _seasonInstantJDE(year, k) {
  var Y = (year - 2000) / 1000;
  var c = _SEASON_JDE0[k];
  var J0 = c[0] + c[1] * Y + c[2] * Y * Y + c[3] * Y * Y * Y + c[4] * Y * Y * Y * Y;
  var T = (J0 - 2451545.0) / 36525;
  var W = (35999.373 * T - 2.47) * DEG_TO_RAD;
  var dl = 1 + 0.0334 * Math.cos(W) + 0.0007 * Math.cos(2 * W);
  var S = 0;
  for (var i = 0; i < _SEASON_PERIODIC.length; i++) {
    var t2 = _SEASON_PERIODIC[i];
    S += t2[0] * Math.cos((t2[1] + t2[2] * T) * DEG_TO_RAD);
  }
  return J0 + (0.00001 * S) / dl;
}

// The season at an instant, by the Sun: from the equinox or solstice
// before it to the one after, named for the hemisphere (October is spring
// in Sydney). { key, day (1 on its first day), toNext (whole days, rounded
// up), nextKey, nextKind ('equinox' | 'solstice'), progress (0..1) }.
var ALM_SEASONS_NORTH = ['spring', 'summer', 'autumn', 'winter'];   // after k = 0..3
var ALM_SEASONS_SOUTH = ['autumn', 'winter', 'spring', 'summer'];
function _almSeasonMs(year, k) { return (_seasonInstantJDE(year, k) - JD_UNIX_EPOCH) * MS_PER_DAY; }
function _almSeasonAt(ms, lat) {
  if (!isFinite(ms)) return null;
  var y = new Date(ms).getUTCFullYear(), marks = [{ ms: _almSeasonMs(y - 1, 3), k: 3 }];
  for (var k = 0; k < 4; k++) marks.push({ ms: _almSeasonMs(y, k), k: k });
  marks.push({ ms: _almSeasonMs(y + 1, 0), k: 0 });
  var i = marks.length - 2;
  while (i > 0 && marks[i].ms > ms) i--;
  var from = marks[i], to = marks[i + 1], names = lat < 0 ? ALM_SEASONS_SOUTH : ALM_SEASONS_NORTH;
  return { key: names[from.k], day: Math.floor((ms - from.ms) / MS_PER_DAY) + 1, toNext: Math.ceil((to.ms - ms) / MS_PER_DAY),
    nextKey: names[to.k], nextKind: to.k % 2 ? 'solstice' : 'equinox', progress: (ms - from.ms) / (to.ms - from.ms) };
}
// "Day 12 of autumn · 79 days to the solstice", for the live sky's caption.
function _almSeasonText(ms, lat) {
  var ss = _almSeasonAt(ms, lat);
  if (!ss) return '';
  return t('alm_season_day_' + ss.key, { n: ss.day }) + ' · ' + tPlural('alm_season_to_' + ss.nextKind, ss.toNext);
}

var _seasonCache = { key: '', events: [] };

function _seasonEventsForYear(year) {
  // Hemisphere-aware names: October IS spring in Sydney. Chosen location
  // decides; no location defaults to the northern names.
  var loc = _getLocation();
  var key = year + (loc.known ? (loc.lat < 0 ? 'S' : 'N') : '?');
  if (_seasonCache.key === key) return _seasonCache.events;
  var names = !loc.known
    ? ['March Equinox', 'June Solstice', 'September Equinox', 'December Solstice']
    : loc.lat < 0
      ? ['Autumn Equinox', 'Winter Solstice', 'Spring Equinox', 'Summer Solstice']
      : ['Spring Equinox', 'Summer Solstice', 'Autumn Equinox', 'Winter Solstice'];
  var events = [];
  for (var k = 0; k < 4; k++) {
    // JDE (TT ~ UTC at day precision) -> the user's local calendar date
    var d = new Date((_seasonInstantJDE(year, k) - 2440587.5) * 86400000);
    events.push({ month: d.getMonth() + 1, day: d.getDate(), label: names[k], link: k % 2 ? 'term:solstice' : 'term:equinox' });
  }
  _seasonCache = { key: key, events: events };
  return events;
}

// Get almanac events for a given calendar system's month, keyed by day number
function _getAlmanacEvents(sys, year, month) {
  var events = {};
  function add(day, label, type, icon, src, region, link) {
    if (day < 1 || day > 31) return;
    if (!events[day]) events[day] = [];
    // Belt-and-suspenders: base set + one region pack should never
    // collide, but a same-day duplicate label renders as noise if they do.
    for (var di = 0; di < events[day].length; di++) {
      if (events[day][di].label === label) return;
    }
    // `region` (ISO code) lets a shared label like "Independence Day" deep-link
    // to the right country's article; '' for worldwide/native events.
    events[day].push({ label: label, type: type, icon: icon || '', src: src || '', region: region || '', link: link || '' });
  }

  // Base worldwide / regional / astronomical events are computed on absolute
  // Gregorian dates and projected onto whatever grid is shown (each display day
  // has a JDN → look up that Gregorian date's events), so switching calendars
  // no longer drops them. Then layer this system's own native table on top.
  var daysInMonth = _calDaysInMonth(sys, year, month);
  var firstJDN = _calFirstDayJDN(sys, year, month);
  var gregMonths = {};
  for (var _pd = 1; _pd <= daysInMonth; _pd++) {
    var _pg = _jdnToGregorian(firstJDN + _pd - 1);
    gregMonths[_pg.year * 100 + _pg.month] = { gy: _pg.year, gm: _pg.month };
  }
  var baseByJDN = {};
  for (var _gk in gregMonths) {
    (function (gy, gm) {
      _gregorianBaseEvents(gy, gm, function (gDay, label, type, icon, src, region, link) {
        var jdn = _gregorianToJDN(gy, gm, gDay);
        (baseByJDN[jdn] = baseByJDN[jdn] || []).push({ label: label, type: type, icon: icon || '', src: src || '', region: region || '', link: link || '' });
      });
    })(gregMonths[_gk].gy, gregMonths[_gk].gm);
  }
  for (var _dd = 1; _dd <= daysInMonth; _dd++) {
    var _be = baseByJDN[firstJDN + _dd - 1];
    if (_be) for (var _bi = 0; _bi < _be.length; _bi++) add(_dd, _be[_bi].label, _be[_bi].type, _be[_bi].icon, _be[_bi].src, _be[_bi].region, _be[_bi].link);
  }

  _systemNativeEvents(sys, year, month, add);
  return events;
}

// The rich base event set, keyed by Gregorian day of `month` via add(day,...).
function _gregorianBaseEvents(year, month, add) {
  {
    // International base — observed widely enough to show everywhere. Mix of
    // UN international days, cultural observances, and a few for fun.
    if (month === 1) { add(1, t('hol_new_year_day'), 'holiday'); add(4, 'World Braille Day', 'holiday'); add(6, 'Epiphany', 'holiday'); add(24, 'International Day of Education', 'holiday'); add(27, 'Holocaust Remembrance Day', 'holiday'); }
    if (month === 2) { add(4, 'World Cancer Day', 'holiday'); add(11, 'Intl. Day of Women in Science', 'holiday'); add(12, 'Darwin Day', 'holiday'); add(14, t('hol_valentines'), 'holiday'); add(21, 'International Mother Language Day', 'holiday'); }
    if (month === 3) { add(3, 'World Wildlife Day', 'holiday'); add(8, "International Women's Day", 'holiday'); add(14, 'Pi Day', 'holiday'); add(17, "St. Patrick's Day", 'holiday'); add(20, 'International Day of Happiness', 'holiday'); add(21, 'World Poetry Day', 'holiday'); add(22, 'World Water Day', 'holiday'); add(27, 'World Theatre Day', 'holiday'); }
    if (month === 4) { add(1, "April Fools' Day", 'holiday'); add(7, 'World Health Day', 'holiday'); add(15, 'World Art Day', 'holiday'); add(22, t('hol_earth_day'), 'holiday'); add(23, 'World Book Day', 'holiday'); add(29, 'International Dance Day', 'holiday'); }
    if (month === 5) { add(1, "May Day / Workers' Day", 'holiday'); add(3, 'World Press Freedom Day', 'holiday'); add(4, 'Star Wars Day', 'holiday'); add(15, 'International Day of Families', 'holiday'); add(20, 'World Bee Day', 'holiday'); add(25, 'Towel Day', 'holiday'); }
    if (month === 6) { add(5, 'World Environment Day', 'holiday'); add(8, 'World Oceans Day', 'holiday'); add(20, 'World Refugee Day', 'holiday'); add(21, 'International Yoga Day', 'holiday'); add(21, 'World Music Day', 'holiday'); }
    if (month === 7) { add(11, 'World Population Day', 'holiday'); add(17, 'World Emoji Day', 'holiday'); add(18, 'Nelson Mandela Day', 'holiday'); add(20, 'Moon Landing Day', 'holiday'); add(30, 'International Friendship Day', 'holiday'); }
    if (month === 8) { add(8, 'International Cat Day', 'holiday'); add(12, 'International Youth Day', 'holiday'); add(19, 'World Humanitarian Day', 'holiday'); add(19, 'World Photography Day', 'holiday'); add(26, 'International Dog Day', 'holiday'); }
    if (month === 9) { add(8, 'International Literacy Day', 'holiday'); add(21, 'International Day of Peace', 'holiday'); add(23, 'International Day of Sign Languages', 'holiday'); add(27, 'World Tourism Day', 'holiday'); }
    if (month === 10) { add(1, 'International Coffee Day', 'holiday'); add(4, 'World Animal Day', 'holiday'); add(5, "World Teachers' Day", 'holiday'); add(10, 'World Mental Health Day', 'holiday'); add(16, 'World Food Day', 'holiday'); add(24, 'United Nations Day', 'holiday'); add(31, t('hol_halloween'), 'holiday'); }
    if (month === 11) { add(10, 'World Science Day', 'holiday'); add(13, 'World Kindness Day', 'holiday'); add(19, "International Men's Day", 'holiday'); add(20, "World Children's Day", 'holiday'); add(21, 'World Television Day', 'holiday'); }
    if (month === 12) { add(3, 'Intl. Day of Persons with Disabilities', 'holiday'); add(5, 'International Volunteer Day', 'holiday'); add(10, 'Human Rights Day', 'holiday'); add(11, 'International Mountain Day', 'holiday'); add(24, t('hol_christmas_eve'), 'holiday'); add(25, t('hol_christmas'), 'holiday'); add(31, t('hol_new_year_eve'), 'holiday'); }
    // Mother's/Father's Day on the US dates — the majority convention
    // (US, CA, AU, DE, IT, BR, IN, CN, JP and others)
    if (month === 5) { add(_nthWeekday(year, 5, 0, 2), t('hol_mothers_day'), 'holiday'); }
    if (month === 6) { add(_nthWeekday(year, 6, 0, 3), t('hol_fathers_day'), 'holiday'); }
    // National days: every pack when Worldwide is chosen, else the detected
    // region's (which also contributes its clock changes).
    if (_almHolidayScope() === 'worldwide') _applyAllRegionHolidays(year, month, add);
    else _applyRegionHolidays(_almRegion(), year, month, add);
    // Easter and related
    var easter = _computeEaster(year);
    if (easter.month === month) { add(easter.day, 'Easter', 'holiday'); }
    var gfDate = new Date(year, easter.month - 1, easter.day - 2);
    if (gfDate.getMonth() + 1 === month) { add(gfDate.getDate(), 'Good Friday', 'holiday'); }
    var ashWed = new Date(year, easter.month - 1, easter.day - 46);
    if (ashWed.getMonth() + 1 === month) { add(ashWed.getDate(), 'Ash Wednesday', 'holiday'); }
    var palmSun = new Date(year, easter.month - 1, easter.day - 7);
    if (palmSun.getMonth() + 1 === month) { add(palmSun.getDate(), 'Palm Sunday', 'holiday'); }
    var ascension = new Date(year, easter.month - 1, easter.day + 39);
    if (ascension.getMonth() + 1 === month) { add(ascension.getDate(), 'Ascension', 'holiday'); }
    var pentecost = new Date(year, easter.month - 1, easter.day + 49);
    if (pentecost.getMonth() + 1 === month) { add(pentecost.getDate(), 'Pentecost', 'holiday'); }
    // Hindu & Sikh holidays (lookup table for 2024-2030, lunar approx fallback)
    var _hsh = _hinduSikhHolidays(year);
    for (var _hi = 0; _hi < _hsh.length; _hi++) {
      if (_hsh[_hi].m === month) add(_hsh[_hi].d, _hsh[_hi].name, 'holiday');
    }
    // Solstices & Equinoxes — computed (Meeus), hemisphere-aware labels
    var seasonEvents = _seasonEventsForYear(year);
    for (var sei = 0; sei < seasonEvents.length; sei++) {
      if (seasonEvents[sei].month === month) {
        add(seasonEvents[sei].day, seasonEvents[sei].label, 'astro', '', '', '', seasonEvents[sei].link);
      }
    }
  }

  // Meteor shower peaks — Gregorian dates, so part of the projected base.
  for (var si = 0; si < _METEOR_SHOWERS.length; si++) {
    var s = _METEOR_SHOWERS[si];
    if (s.peak[0] === month) { add(s.peak[1], _showerName(s), 'meteor', '☄', '', '', 'shower:' + s.key); }
  }
}

// Each calendar system's own native religious/civil holidays, keyed to that
// system's own month & day (layered on top of the projected Gregorian base).
function _systemNativeEvents(sys, year, month, add) {
  if (sys === 'hebrew') {
    // `month` arrives as a DISPLAY position into the Hebrew month list, which
    // omits Adar I in non-leap years — so from position 6 on it sits one
    // ahead of the internal month code (1=Tishrei … 7=Adar/Adar II, 8=Nisan
    // … 13=Elul). Convert, then key on the code. The old code treated the
    // position AS the code, landing Passover in Iyar, Shavuot in Tammuz, etc.
    // in every non-leap year (12 of 19; 5786/2026 is one).
    var isLeap = _hebrewLeapYear(year);
    var code = (!isLeap && month >= 6) ? month + 1 : month;
    var HAN = ['', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII'];
    var kislevLen = _hebrewMonthDays(year, 3); // 29 or 30 — shifts Hanukkah's tail into Tevet
    if (code === 1) { add(1, 'Rosh Hashanah', 'holiday'); add(2, 'Rosh Hashanah II', 'holiday'); add(3, 'Tzom Gedaliah', 'holiday'); add(10, 'Yom Kippur', 'holiday'); add(15, 'Sukkot', 'holiday'); add(16, 'Sukkot II', 'holiday'); add(21, 'Hoshana Rabbah', 'holiday'); add(22, "Sh'mini Atzeret", 'holiday'); add(23, 'Simchat Torah', 'holiday'); }
    if (code === 3) { for (var _hk = 25; _hk <= kislevLen; _hk++) add(_hk, 'Hanukkah ' + HAN[_hk - 24], 'holiday'); }
    if (code === 4) { var _ht = 8 - (kislevLen - 24); for (var _td = 1; _td <= _ht; _td++) add(_td, 'Hanukkah ' + HAN[kislevLen - 24 + _td], 'holiday'); add(10, "Asara B'Tevet", 'holiday'); }
    if (code === 5) { add(15, "Tu BiShvat", 'holiday'); }
    if (code === 7) { add(13, 'Fast of Esther', 'holiday'); add(14, 'Purim', 'holiday'); add(15, 'Shushan Purim', 'holiday'); }
    if (code === 8) { add(14, 'Erev Pesach', 'holiday'); add(15, 'Passover', 'holiday'); add(16, 'Passover II', 'holiday'); add(21, 'Passover VII', 'holiday'); add(22, 'Passover VIII', 'holiday'); add(27, 'Yom HaShoah', 'holiday'); }
    if (code === 9) { add(4, 'Yom HaZikaron', 'holiday'); add(5, "Yom Ha'Atzmaut", 'holiday'); add(14, 'Pesach Sheni', 'holiday'); add(18, "Lag BaOmer", 'holiday'); add(28, 'Yom Yerushalayim', 'holiday'); }
    if (code === 10) { add(6, 'Shavuot', 'holiday'); add(7, 'Shavuot II', 'holiday'); }
    if (code === 11) { add(17, "Tzom Tammuz", 'holiday'); }
    if (code === 12) { add(9, "Tisha B'Av", 'holiday'); add(15, "Tu B'Av", 'holiday'); }
    if (code === 13) { add(29, 'Erev Rosh Hash.', 'holiday'); }
  }

  else if (sys === 'islamic') {
    // Islamic months: 1=Muharram..12=Dhu al-Hijjah
    if (month === 1) { add(1, 'Islamic New Year', 'holiday'); add(9, 'Tasu\u2019a', 'holiday'); add(10, 'Ashura', 'holiday'); }
    if (month === 2) { add(20, 'Arba\u2019een', 'holiday'); }
    if (month === 3) { add(1, 'Rabi\u2019 al-Awwal', 'holiday'); add(12, 'Mawlid', 'holiday'); add(17, 'Mawlid (Shia)', 'holiday'); }
    if (month === 7) { add(1, 'Rajab begins', 'holiday'); add(13, '1st White Night', 'holiday'); add(27, "Isra Mi'raj", 'holiday'); }
    if (month === 8) { add(1, "Sha'ban begins", 'holiday'); add(15, "Sha'ban Night", 'holiday'); }
    if (month === 9) { add(1, 'Ramadan begins', 'holiday'); add(17, 'Nuzul al-Quran', 'holiday'); add(21, 'Laylat al-Qadr', 'holiday'); add(27, 'Laylat al-Qadr', 'holiday'); }
    if (month === 10) { add(1, 'Eid al-Fitr', 'holiday'); add(2, 'Eid al-Fitr II', 'holiday'); add(3, 'Eid al-Fitr III', 'holiday'); }
    if (month === 12) { add(1, 'Dhul Hijjah', 'holiday'); add(8, 'Hajj begins', 'holiday'); add(9, 'Day of Arafah', 'holiday'); add(10, 'Eid al-Adha', 'holiday'); add(11, 'Eid al-Adha II', 'holiday'); add(12, 'Eid al-Adha III', 'holiday'); add(13, 'Eid al-Adha IV', 'holiday'); }
  }

  else if (sys === 'persian') {
    // Persian months: 1=Farvardin..12=Esfand
    if (month === 1) { add(1, 'Nowruz', 'holiday'); add(2, 'Nowruz II', 'holiday'); add(3, 'Nowruz III', 'holiday'); add(4, 'Nowruz IV', 'holiday'); add(12, 'Islamic Republic', 'holiday'); add(13, 'Sizdah Bedar', 'holiday'); }
    if (month === 3) { add(14, 'Khordad Uprising', 'holiday'); }
    if (month === 4) { add(13, 'Tirgan', 'holiday'); }
    if (month === 7) { add(10, 'Mehregan', 'holiday'); }
    if (month === 8) { add(10, 'Aban Festival', 'holiday'); }
    if (month === 9) { add(1, 'Azar Festival', 'holiday'); add(30, 'Yalda Night', 'holiday'); }
    if (month === 10) { add(5, 'Sadeh', 'holiday'); }
    if (month === 11) { add(22, 'Revolution Day', 'holiday'); add(29, 'Chaharshanbe Suri', 'holiday'); }
    if (month === 12) { add(29, 'Oil Nationalization', 'holiday'); }
  }

  else if (sys === 'chinese') {
    // `month` arrives as a display position into the civil year; festivals are
    // keyed by the real month NUMBER and never fall in a leap month.
    var _cm = _cnYearMonths(year - 2697)[month - 1];
    if (!_cm || _cm.leap) return;
    month = _cm.num;
    // Chinese months: 1=Zhengyue..12=Layue
    if (month === 1) { add(1, 'Spring Festival', 'holiday'); add(2, 'Spring Festival II', 'holiday'); add(3, 'Spring Festival III', 'holiday'); add(5, 'Po Wu', 'holiday'); add(7, 'Renri', 'holiday'); add(9, 'Jade Emperor', 'holiday'); add(15, 'Lantern Festival', 'holiday'); }
    if (month === 2) { add(2, 'Zhonghe Festival', 'holiday'); }
    if (month === 3) { add(3, 'Shangsi Festival', 'holiday'); add(5, 'Qingming', 'holiday'); }
    if (month === 5) { add(5, 'Dragon Boat', 'holiday'); }
    if (month === 6) { add(6, 'Tiankuang Fest.', 'holiday'); add(24, 'Torch Festival', 'holiday'); }
    if (month === 7) { add(7, 'Qixi (Lovers)', 'holiday'); add(15, 'Ghost Festival', 'holiday'); }
    if (month === 8) { add(15, 'Mid-Autumn', 'holiday'); }
    if (month === 9) { add(9, 'Chongyang', 'holiday'); }
    if (month === 10) { add(1, 'Hanyi Festival', 'holiday'); add(15, 'Xiayuan Fest.', 'holiday'); }
    if (month === 12) { add(8, 'Laba Festival', 'holiday'); add(23, 'Little New Year', 'holiday'); add(30, 'Chuxi (NYE)', 'holiday'); }
  }

  else if (sys === 'buddhist') {
    // Buddhist calendar uses Gregorian months
    if (month === 1) { add(1, "New Year's", 'holiday'); add(25, 'Mahayana NY', 'holiday'); }
    if (month === 2) { add(8, 'Nirvana Day', 'holiday'); add(15, 'Parinirvana', 'holiday'); }
    if (month === 3) { add(1, 'Magha Puja', 'holiday'); }
    if (month === 4) { add(8, "Buddha's Birthday", 'holiday'); add(13, 'Songkran', 'holiday'); add(14, 'Songkran', 'holiday'); add(15, 'Songkran', 'holiday'); }
    if (month === 5) { add(15, 'Vesak', 'holiday'); }
    if (month === 6) { add(4, 'Poson Poya', 'holiday'); }
    if (month === 7) { add(19, 'Dharma Day', 'holiday'); add(24, 'Asalha Puja', 'holiday'); add(25, 'Vassa begins', 'holiday'); }
    if (month === 10) { add(13, 'Vassa ends', 'holiday'); add(24, 'Kathina', 'holiday'); }
    if (month === 11) { add(15, 'Loy Krathong', 'holiday'); }
    if (month === 12) { add(8, 'Bodhi Day', 'holiday'); }
  }

  else if (sys === 'julian') {
    // Julian calendar — Orthodox/Eastern Christianity
    if (month === 1) { add(1, t('hol_new_year_day'), 'holiday'); add(5, 'Paramony', 'holiday'); add(6, 'Theophany', 'holiday'); add(7, 'Christmas (Julian)', 'holiday'); add(19, 'Epiphany (Julian)', 'holiday'); }
    if (month === 2) { add(2, 'Presentation of Jesus', 'holiday'); add(15, 'Meatfare Sunday', 'holiday'); }
    if (month === 3) { add(25, 'Annunciation', 'holiday'); }
    if (month === 8) { add(6, 'Transfiguration', 'holiday'); add(15, 'Dormition of the Theotokos', 'holiday'); }
    if (month === 9) { add(8, 'Nativity of Mary', 'holiday'); add(14, 'Exaltation of the Cross', 'holiday'); }
    if (month === 11) { add(21, 'Presentation of Mary', 'holiday'); }
    if (month === 12) { add(25, t('hol_christmas'), 'holiday'); add(6, "St. Nicholas Day", 'holiday'); }
  }
}

// Almanac calendar state
var _almSystem = 'gregorian';
var _almYear = 0, _almMonth = 0;
var _almSelectedJDN = 0, _almTodayJDN = 0;


function _renderAlmanacCalendar(now) {
  var el = document.getElementById('almanac-calendar');
  if (!el) return;
  var todayJDN = _gregorianToJDN(now.getFullYear(), now.getMonth() + 1, now.getDate());
  _almTodayJDN = todayJDN;
  if (_almSelectedJDN === 0) _almSelectedJDN = todayJDN;
  if (_almYear === 0) {
    var cal = _jdnToCalendar(_almSystem, todayJDN);
    _almYear = cal.year; _almMonth = cal.month;
  }
  _drawAlmanacGrid();
}

function _drawAlmanacGrid() {
  var el = document.getElementById('almanac-calendar');
  if (!el) return;

  var daysInMonth = _calDaysInMonth(_almSystem, _almYear, _almMonth);
  var firstJDN = _calFirstDayJDN(_almSystem, _almYear, _almMonth);
  // Columns start on the reader's first day of the week (Monday in most of
  // Europe, Saturday across much of the Arab world), not always Sunday.
  var weekStart = (typeof _weekFirstDay === 'function') ? _weekFirstDay() : 0; // 0=Sun
  var firstDow = ((firstJDN + 1) % 7 - weekStart + 7) % 7; // empty cells before the 1st
  var monthName = _calMonthName(_almSystem, _almYear, _almMonth);

  // Today's JDN for highlighting
  var today = new Date();
  var todayJDN = _gregorianToJDN(today.getFullYear(), today.getMonth() + 1, today.getDate());

  var events = _getAlmanacEvents(_almSystem, _almYear, _almMonth);

  // Year suffix
  var yearStr = _almYear + _calYearSuffix(_almSystem);

  var html = '';

  // Navigation. The year is directly clickable/typable \u2014 jump to any year,
  // including 0, five-figure years, or a negative year for BCE.
  html += '<div class="alm-nav">';
  html += '<button class="alm-arrow" onclick="_almPrev()">\u25C0</button>';
  html += '<div class="alm-title">' +
    '<span class="alm-month" tabindex="0" role="button" aria-haspopup="menu" onclick="_almMonthPick(event)" onkeydown="_almMonthTitleKey(event)" title="' + _almEsc(_tLookup('alm_month_pick', 'Choose month')) + '">' + monthName + '</span> ' +
    '<span class="alm-year" tabindex="0" role="button" onclick="_almYearEdit(event)" onkeydown="_almYearTitleKey(event)" title="' + _almEsc(t('alm_tm_year_hint')) + '">' +
    _almYear + '</span>' + _calYearSuffix(_almSystem) + '</div>';
  html += '<button class="alm-arrow" onclick="_almNext()">\u25B6</button>';
  var todayCal = _jdnToCalendar(_almSystem, todayJDN);
  var isCurrentMonth = (_almYear === todayCal.year && _almMonth === todayCal.month);
  var isToSelected = (_almSelectedJDN === _almTodayJDN);
  html += '<button class="alm-today-btn" onclick="_almToday()"' + (isCurrentMonth && isToSelected ? ' style="visibility:hidden"' : '') + '>' + t('alm_today') + '</button>';
  html += '</div>';

  // Grid
  html += '<div class="alm-grid">';
  var _dlLocale = (typeof _currentLang !== 'undefined') ? _currentLang : 'en';
  var dayLabels = [];
  for (var di = 0; di < 7; di++) {
    var _d = new Date(2023, 0, 1 + (weekStart + di) % 7); // Jan 1, 2023 = Sunday
    dayLabels.push(_d.toLocaleDateString(_dlLocale, { weekday: 'short' }));
  }
  for (var i = 0; i < 7; i++) {
    html += '<div class="alm-hdr">' + dayLabels[i] + '</div>';
  }
  for (var i = 0; i < firstDow; i++) {
    html += '<div class="alm-cell alm-empty"></div>';
  }
  var _gridTz = _almDisplayTz();
  for (var d = 1; d <= daysInMonth; d++) {
    var cellJDN = firstJDN + d - 1;
    var isToday = (cellJDN === todayJDN);
    var isSelected = (cellJDN === _almSelectedJDN);
    var cls = 'alm-cell alm-day' + (isToday ? ' alm-today' : '') + (isSelected ? ' alm-selected' : '');
    var dayEvents = events[d] || [];
    html += '<div class="' + cls + '" onclick="_almSelectDay(' + cellJDN + ')">';
    html += '<div class="alm-num">' + d + '</div>';
    // The principal moon phase of this day where the almanac is, top-right.
    var _pp = _principalPhaseOnDay(cellJDN, _gridTz);
    if (_pp) {
      html += '<span class="cal-moon-wrap" title="' + _almEsc(_localMoonName(_pp.name)) + '">' +
        _moonGlyphSVG(_pp.p, 16) + '</span>';
    }
    var shown = Math.min(dayEvents.length, 2);
    for (var ei = 0; ei < shown; ei++) {
      var ev = dayEvents[ei];
      var escapedLabel = _th(ev.label).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
      // Worldwide entries carry a 2-letter ISO code as src; expand it to the full
      // country name for the tooltip ("France holiday", not "FR holiday").
      var srcName = (ev.src && ev.src.length === 2) ? (_almRegionName(ev.src) || ev.src) : ev.src;
      var srcTitle = ev.src ? ' title="' + _tLookup('alm_region_holiday', '{c} holiday').replace('{c}', srcName).replace(/"/g, '&quot;') + '"' : ' title="' + escapedLabel.replace(/"/g, '&quot;') + '"';
      // The cell is 44px wide: the name is cut with an ellipsis there, whole in the title and in the day's detail below.
      // Country-specific holidays (those with a region src) get their own
      // colour so they read apart from the worldwide observances (#33).
      var evCls = 'alm-ev alm-ev-' + ev.type + (ev.src ? ' alm-ev-country' : '');
      html += '<div class="' + evCls + '"' + srcTitle + '>' +
        (ev.icon ? '<span class="alm-emoji">' + ev.icon + '</span> ' : '') + escapedLabel + '</div>';
    }
    if (dayEvents.length > 2) {
      html += '<div class="alm-ev alm-ev-more">+' + (dayEvents.length - 2) + '</div>';
    }
    html += '</div>';
  }
  // Trailing empty cells to fill last row
  var totalCells = firstDow + daysInMonth;
  var trailingEmpty = (7 - (totalCells % 7)) % 7;
  for (var i = 0; i < trailingEmpty; i++) {
    html += '<div class="alm-cell alm-empty"></div>';
  }
  html += '</div>';

  // Holiday scope pill — centered directly under the calendar grid it filters.
  // A two-segment pill (Regional/Worldwide) sets the scope; the location
  // affordance lives on the sun-map, so no caption here. Gregorian only — the
  // national packs are keyed to Gregorian month/day, not other systems.
  if (_almSystem === 'gregorian') {
    var scope = _almHolidayScope();
    html += '<div class="alm-hol-row">' +
      '<div class="alm-scope-seg" role="tablist" aria-label="' +
        _tLookup('alm_scope_toggle_hint', 'Switch between your region and every country').replace(/"/g, '&quot;') + '">' +
        '<button type="button" class="alm-scope-btn' + (scope === 'region' ? ' active' : '') + '" role="tab" aria-selected="' + (scope === 'region') + '" onclick="_almSetHolidayScope(\'region\')">' +
          _tLookup('alm_scope_regional', 'Regional') + '</button>' +
        '<button type="button" class="alm-scope-btn' + (scope === 'worldwide' ? ' active' : '') + '" role="tab" aria-selected="' + (scope === 'worldwide') + '" onclick="_almSetHolidayScope(\'worldwide\')">' +
          _tLookup('alm_scope_worldwide', 'Worldwide') + '</button>' +
      '</div>' +
      '</div>';
  }

  // Selected day detail — full event list for the selected day
  var selCal = _jdnToCalendar(_almSystem, _almSelectedJDN);
  if (selCal.year === _almYear && selCal.month === _almMonth) {
    var selEvents = events[selCal.day] || [];
    if (selEvents.length > 0) {
      html += '<div class="alm-day-detail">';
      for (var ei = 0; ei < selEvents.length; ei++) {
        var ev = selEvents[ei];
        var rawLabel = _th(ev.label);
        var escName = rawLabel.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
        // Holidays deep-link into the library (fail-soft); a shower, a season or a clock change links its own entity (ev.link).
        var detailLabel = (ev.type === 'holiday' && window.AlmanacLinks)
          ? window.AlmanacLinks.wrapHoliday(escName, rawLabel, ev.region)
          : (ev.link ? _alLink(ev.link, escName) : escName);
        if (ev.src) detailLabel += ' <span style="color:var(--text3)">\u00b7 ' + ev.src.replace(/</g,'&lt;') + '</span>';
        html += '<div class="alm-ev alm-ev-' + ev.type + (ev.src ? ' alm-ev-country' : '') + '" style="font-size:12px;padding:2px 0">' +
          (ev.icon ? '<span class="alm-emoji">' + ev.icon + '</span> ' : '') + detailLabel + '</div>';
      }
      html += '</div>';
    }
  }

  // Cross-reference — selected date in all calendar systems (replaces pills)
  html += _almRenderCrossRef(_almSelectedJDN);

  el.innerHTML = html;
  _almGlideGrid(el);
}

// -- Month glide (#75) --------------------------------------------------------
// Which month the grid last painted, as {sys, y, m}; null until the first paint.
var _almGridShownYM = null;

// Slide the freshly painted grid in when browsing landed on a different month
// (day pick outside the view, month plate, arrows, Today). Entry-only: the old
// grid is a full innerHTML teardown, so there is nothing left to animate out —
// a short directional slide-and-fade on the incoming month reads as the page
// turning. Inert on the travel path: the lever repaints the grid on its own
// cadence with the panel height pinned (_almTravelFrozen), and the motion face
// means a throw is in flight even around those frames — an entry animation
// there would fight the scrub.
function _almGlideGrid(el) {
  var prev = _almGridShownYM;
  _almGridShownYM = { sys: _almSystem, y: _almYear, m: _almMonth };
  // First paint, a same-month repaint (day pick within view, scope toggle), or
  // a calendar-system switch (a relabelling of the same day, not a jump).
  if (!prev || prev.sys !== _almSystem) return;
  if (prev.y === _almYear && prev.m === _almMonth) return;
  if (_almTravelFrozen) return;
  var grid = el.querySelector('.alm-grid');
  if (!grid) return;
  var forward = (_almYear > prev.y) || (_almYear === prev.y && _almMonth > prev.m);
  var cls = forward ? 'alm-glide-next' : 'alm-glide-prev';
  grid.classList.add(cls);
  // Drop the class once the glide ends so a later same-month repaint (which
  // reuses fresh DOM anyway) can never replay it.
  grid.addEventListener('animationend', function () { grid.classList.remove(cls); }, { once: true });
}

function _almSwitchSystem(sys) {
  // Convert selected day's JDN to the new system
  _almSystem = sys;
  var cal = _jdnToCalendar(sys, _almSelectedJDN);
  _almYear = cal.year;
  _almMonth = cal.month;
  _drawAlmanacGrid();
}

function _almSelectDay(jdn) {
  if (_almRunToRAF) return;   // still running to the last day picked
  _almSelectedJDN = jdn;
  // The picked day at the time of day the clock shows, and the clock keeps its pace, so "this time, that day" stays in
  // step. In the zone the clock shows (the place's, not the device's), or a far place lands a day off. Always straight
  // there, never running through the hours between: a near day ran through the night and a far one did not (Eric
  // 2026-11-08: "be consistent").
  var g = _jdnToGregorian(jdn), from = _almFocusInstant(), tz = _almClockTz(), P = _almTzParts(from, tz);
  // The seconds go with it: dropped, each pick would land up to a minute behind the clock, and today picked again would
  // no longer be within a minute of now, so the clock would not come back to live.
  var secs = ((from.getTime() % ALM_MINUTE_MS) + ALM_MINUTE_MS) % ALM_MINUTE_MS;
  var to = _almClampInstant(new Date(_almInstantFromTz(g.year, g.month, g.day, P.h, P.mi, tz).date.getTime() + secs));
  var cal = _jdnToCalendar(_almSystem, jdn);
  _almYear = cal.year;
  _almMonth = cal.month;
  _drawAlmanacGrid();
  if (_almClockFast()) { _almFocus = to; return; }   // the fast clock runs on from there
  _almClockGoTo(to);
}

// Is a _jdnToCalendar result a date a human could actually read? Non-finite is
// the obvious failure, but the interesting one is finite garbage: the Meeus
// series the Chinese calendar is built on are truncated fits, and three million
// lunations out from J2000 they stop describing the Moon — month lengths spread
// from 24 to 38 days, so a day can fall outside every month of the year it was
// looked up in and come back as "day 93 of month 12". Finite, plausible-looking,
// and meaningless. Any month past 13 or day past 31 means the conversion has
// left the span where it means anything.
var _CAL_MAX_MONTHS = 13;              // lunisolar leap years reach 13
var _CAL_MAX_DAY = 31;
// The Gregorian years a calendar's conversion is good for, where that is less
// than the whole travel range. The Chinese calendar stands on Meeus's
// solstice series, which he gives for years -1000 to +3000; past that its
// answers stay finite and plausible and mean nothing (-270000 came back as
// "Jiuyue 6, Monkey").
var _CAL_SPAN_YEARS = { chinese: [-1000, 3000] };
function _calInSpan(sys, jdn) {
  var span = _CAL_SPAN_YEARS[sys];
  if (!span) return true;
  var y = _jdnToGregorian(jdn).year;
  return y >= span[0] && y <= span[1];
}
function _calResultUsable(cal) {
  return !!cal && isFinite(cal.year) && isFinite(cal.month) && isFinite(cal.day) &&
    cal.month >= 1 && cal.month <= _CAL_MAX_MONTHS &&
    cal.day >= 1 && cal.day <= _CAL_MAX_DAY;
}

// "Oktober 17, 2026" is not German: a day, a month's name and a year in the order, and with the punctuation, the language
// writes them in (read off its own long date, whose day, month and year are put in place by what each is).
function _almDayMonthYear(day, monthName, yearStr) {
  var lang = (typeof _currentLang !== 'undefined') ? _currentLang : 'en', parts;
  try { parts = _tzFmt('UTC', { day: 'numeric', month: 'long', year: 'numeric' }, lang).formatToParts(new Date(Date.UTC(2000, 0, 17))); }
  catch (e) { return monthName + ' ' + day + ', ' + yearStr; }
  var fill = { day: day, month: monthName, year: yearStr };
  // Chinese and Japanese write a numbered month as 1 + 月; a named month
  // (一月) already ends in it, so the literal after it is dropped.
  return parts.map(function (p, i) {
    var prev = parts[i - 1];
    if (p.type === 'literal' && prev && prev.type === 'month' && /^\d+$/.test(prev.value) &&
        p.value.trim() && String(monthName).slice(-p.value.trim().length) === p.value.trim()) return '';
    return fill[p.type] != null ? fill[p.type] : p.value;
  }).join('');
}
// In a right-to-left line a calendar's Latin month name ("Aban") is its own left-to-right run, or it takes the words around it with it.
function _almLtrRuns(text) {
  return text.replace(/[A-Za-z\u00c0-\u024f][A-Za-z\u00c0-\u024f' .-]*[A-Za-z\u00c0-\u024f]/g, '<bdi dir="ltr">$&</bdi>');
}
function _almRenderCrossRef(jdn) {
  var greg = _jdnToGregorian(jdn);
  var html = '<div class="alm-crossref">';
  for (var i = 0; i < _CAL_SYSTEMS.length; i++) {
    var sys = _CAL_SYSTEMS[i];
    // Beyond a lunisolar calendar's meaningful span its conversion returns a
    // non-finite or absurd value; show a quiet "beyond range" note rather than
    // NaN or garbage. The Gregorian/Julian arithmetic stays valid throughout.
    var dateStr;
    try {
      if (!_calInSpan(sys, jdn)) throw 0;
      var cal = _jdnToCalendar(sys, jdn);
      if (!_calResultUsable(cal)) throw 0;
      var monthName = _calMonthName(sys, cal.year, cal.month);
      var yearStr = cal.year + _calYearSuffix(sys);
      dateStr = _almDayMonthYear(cal.day, monthName, yearStr);
      if (document.documentElement.dir === 'rtl') dateStr = _almLtrRuns(dateStr);
      if (sys === 'chinese') {
        // Key the animal to the CHINESE year being displayed (era 2697), which is
        // the Gregorian year of that year's New Year \u2014 so the animal doesn't flip
        // on Jan 1 in the weeks before Chinese New Year.
        var chinese = _chineseZodiac(cal.year - 2697);
        dateStr = monthName + ' ' + cal.day + ' \u00b7 ' + _alLink('zodiac:' + chinese.animalKey, chinese.animal) + ' \u00b7 ' + yearStr;
      }
    } catch (e) {
      dateStr = _almBeyondHtml('span');
    }
    var isActive = sys === _almSystem ? ' alm-crossref-active' : '';
    html += '<div class="alm-crossref-row' + isActive + '"' +
      ' onclick="_almSwitchSystem(\'' + sys + '\')">' +
      '<span class="alm-crossref-label">' + _alLink('cal:' + sys, _calLabel(sys)) + '</span>' +
      '<span class="alm-crossref-date">' + dateStr + '</span>' +
      '</div>';
  }
  html += '</div>';
  return html;
}

function _almPrev() {
  _almMonth--;
  if (_almMonth < 1) { _almYear--; _almMonth = _calMonthCount(_almSystem, _almYear); }
  _drawAlmanacGrid();
}

function _almNext() {
  var max = _calMonthCount(_almSystem, _almYear);
  _almMonth++;
  if (_almMonth > max) { _almYear++; _almMonth = 1; }
  _drawAlmanacGrid();
}

function _almToday() {
  _almSelectedJDN = _almTodayJDN;
  var cal = _jdnToCalendar(_almSystem, _almTodayJDN);
  _almYear = cal.year;
  _almMonth = cal.month;
  _drawAlmanacGrid();
}

// Turn the calendar's year label into a number field you can type any year
// into. Enter/blur commits, Escape restores. The field is unbounded in the
// markup; _almJumpYear does the clamping.
function _almYearEdit(e) {
  if (e) e.stopPropagation();
  var span = document.querySelector('#almanac-calendar .alm-year');
  if (!span) return;
  var input = document.createElement('input');
  input.type = 'number';
  input.step = '1';
  input.className = 'alm-year-input';
  input.value = _almYear;
  input.setAttribute('aria-label', t('alm_tm_year'));
  input.setAttribute('inputmode', 'numeric');
  var done = false;
  function commit() { if (done) return; done = true; _almJumpYear(input.value); }
  function cancel() { if (done) return; done = true; _drawAlmanacGrid(); }
  span.replaceWith(input);
  input.focus();
  if (input.select) input.select();
  input.addEventListener('keydown', function (ev) {
    if (ev.key === 'Enter') { ev.preventDefault(); commit(); }
    else if (ev.key === 'Escape') { ev.preventDefault(); cancel(); }
  });
  input.addEventListener('blur', commit);
}

function _almYearTitleKey(e) {
  if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); _almYearEdit(e); }
}

// The month name in the calendar title opens a compact month grid — the month
// counterpart of the typable year beside it. Built from _calMonthName each
// time, so a 13-month lunisolar year simply shows 13 cells and localized
// names come for free. Picking a month redraws the grid (which also removes
// the pop, since it lives inside the calendar container).
function _almMonthPick(e) {
  if (e) e.stopPropagation();
  var old = document.getElementById('alm-month-pop');
  if (old) { old.remove(); return; }
  var nav = document.querySelector('#almanac-calendar .alm-nav');
  if (!nav) return;
  var count = _calMonthCount(_almSystem, _almYear);
  var pop = document.createElement('div');
  pop.id = 'alm-month-pop';
  pop.className = 'alm-month-pop';
  pop.setAttribute('role', 'menu');
  pop.setAttribute('aria-label', _tLookup('alm_month_pick', 'Choose month'));
  for (var m = 1; m <= count; m++) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'alm-month-cell' + (m === _almMonth ? ' alm-month-cur' : '');
    b.setAttribute('role', 'menuitem');
    b.textContent = _calMonthName(_almSystem, _almYear, m);
    b.onclick = (function (mm) { return function () { _almMonth = mm; _drawAlmanacGrid(); }; })(m);
    pop.appendChild(b);
  }
  nav.appendChild(pop);
  var cur = pop.querySelector('.alm-month-cur');
  if (cur) cur.focus();
  // Outside tap or Escape puts it away — the same dismissal the dock's month
  // plate uses (_almPopDismissOn). A tap on the month name itself is left to
  // the name's own click handler, which toggles.
  // swallowEsc for the same reason the app's own key handler puts "topmost
  // popovers first": the Escape that shuts this grid must not carry on to the
  // document handler, which would close the whole almanac out from under a
  // keyboard user who only meant to put the month list away.
  _almPopDismissOn('alm-month-pop', { keep: '.alm-month', swallowEsc: true });
}

function _almMonthTitleKey(e) {
  if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); _almMonthPick(e); }
}

// Jump the browsed calendar to an arbitrary year in the current system. Clamp
// to the span where JS Date stays valid so no downstream conversion goes NaN.
function _almJumpYear(v) {
  var y = parseInt(v, 10);
  if (isNaN(y)) { _drawAlmanacGrid(); return; }
  _almYear = Math.max(_ALM_YEAR_MIN, Math.min(_ALM_YEAR_MAX, y));
  var max = _calMonthCount(_almSystem, _almYear);
  if (_almMonth > max) _almMonth = max;
  if (_almMonth < 1) _almMonth = 1;
  _drawAlmanacGrid();
}

// ── World Calendars — every date across civilizations ──

// Shared JDN utilities — used by all calendar conversions
function _gregorianToJDN(year, month, day) {
  var a = Math.floor((14 - month) / 12);
  var y = year + 4800 - a;
  var m = month + 12 * a - 3;
  return day + Math.floor((153 * m + 2) / 5) + 365 * y + Math.floor(y / 4) - Math.floor(y / 100) + Math.floor(y / 400) - 32045;
}

function _jdnToGregorian(jdn) {
  var a = jdn + 32044;
  var b = Math.floor((4 * a + 3) / 146097);
  var c = a - Math.floor(146097 * b / 4);
  var d = Math.floor((4 * c + 3) / 1461);
  var e = c - Math.floor(1461 * d / 4);
  var m = Math.floor((5 * e + 2) / 153);
  var day = e - Math.floor((153 * m + 2) / 5) + 1;
  var month = m + 3 - 12 * Math.floor(m / 10);
  var year = 100 * b + d - 4800 + Math.floor(m / 10);
  return { year: year, month: month, day: day };
}

// Hebrew calendar helpers (module scope — needed for reverse conversion + month grid)
var _HEBREW_EPOCH = 347995.5; // Hebrew epoch in JDN

function _hebrewDelay1(yr) {
  var months = Math.floor((235 * yr - 234) / 19);
  var parts = 12084 + 13753 * months;
  var day0 = months * 29 + Math.floor(parts / 25920);
  if ((3 * (day0 + 1)) % 7 < 3) day0++;
  return day0;
}
function _hebrewDelay2(yr) {
  var last = _hebrewDelay1(yr - 1);
  var present = _hebrewDelay1(yr);
  var next = _hebrewDelay1(yr + 1);
  if (next - present === 356) return 2;
  if (present - last === 382) return 1;
  return 0;
}
// The JDN (a whole day number) of 1 Tishrei of year yr. Fourmilab's
// hebrew_to_jd is EPOCH + delay1 + delay2 + day + 1, a midnight (.5) Julian
// Date; for day 1 that is EPOCH + delay1 + delay2 + 2, and the day it starts
// is that + 0.5. Leaving out the + day + 1 and then flooring the midnight put
// every Hebrew date 2 to 3 days late (tests/test_almanac_hebrew.cjs).
function _hebrewNewYear(yr) {
  return _HEBREW_EPOCH + 2.5 + _hebrewDelay1(yr) + _hebrewDelay2(yr);
}
function _hebrewDaysInYear(yr) {
  return _hebrewNewYear(yr + 1) - _hebrewNewYear(yr);
}
function _hebrewMonthDays(yr, mo) {
  var diy = _hebrewDaysInYear(yr);
  if (mo === 2) return (diy % 10 === 5) ? 30 : 29;     // Marcheshvan
  if (mo === 3) return (diy % 10 === 3) ? 29 : 30;     // Kislev
  if (mo === 5) return 30;                               // Shevat
  if (mo === 6) return _hebrewLeapYear(yr) ? 30 : 0;   // Adar I
  if (mo === 7) return 29;                               // Adar (or Adar II)
  if (mo === 8) return 30; if (mo === 9) return 29;
  if (mo === 10) return 30; if (mo === 11) return 29;
  if (mo === 12) return 30; if (mo === 13) return 29;
  if (mo === 1) return 30;                               // Tishrei (civil month 1)
  return 29;
}
function _hebrewLeapYear(yr) { return ((7 * yr + 1) % 19) < 7; }

// Hebrew calendar (Maimonides algorithm)
// Persian (Solar Hijri) Calendar — algorithmic
// Floored modulo. JS `%` truncates toward zero, so `-5 % 3` is -2, not 1 — but
// the cycle arithmetic below pairs every remainder with a `Math.floor` quotient,
// which floors. The two only agree while the dividend is positive, i.e. for
// Gregorian years after roughly -974. Travel further back (the time machine
// reaches -270000) and the mismatch surfaces as negative months and days.
function _floorMod(a, n) { return ((a % n) + n) % n; }

function _gregorianToPersian(gy, gm, gd) {
  // 33-year subcycle algorithm (jalaali-js, well-tested)
  var gdm = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
  var gy2 = (gm > 2) ? (gy + 1) : gy;
  var days = 355666 + (365 * gy) + Math.floor((gy2 + 3) / 4) -
    Math.floor((gy2 + 99) / 100) + Math.floor((gy2 + 399) / 400) + gd + gdm[gm - 1];

  var jy = -1595 + 33 * Math.floor(days / 12053);
  days = _floorMod(days, 12053);
  jy += 4 * Math.floor(days / 1461);
  days = _floorMod(days, 1461);
  if (days > 365) {
    jy += Math.floor((days - 1) / 365);
    days = (days - 1) % 365;
  }

  var jm, jd;
  if (days < 186) { jm = 1 + Math.floor(days / 31); jd = 1 + (days % 31); }
  else { jm = 7 + Math.floor((days - 186) / 30); jd = 1 + ((days - 186) % 30); }

  return { year: jy, month: jm, day: jd };
}

// Chinese calendar — 60-year cycle (Heavenly Stems + Earthly Branches)
function _chineseZodiac(year) {
  var stems = ['\u7532','\u4e59','\u4e19','\u4e01','\u620a','\u5df1','\u5e9a','\u8f9b','\u58ec','\u7678'];
  var branches = ['\u5b50','\u4e11','\u5bc5','\u536f','\u8fb0','\u5df3','\u5348','\u672a','\u7533','\u9149','\u620c','\u4ea5'];
  var animals = [t('alm_zodiac_rat'),t('alm_zodiac_ox'),t('alm_zodiac_tiger'),t('alm_zodiac_rabbit'),t('alm_zodiac_dragon'),t('alm_zodiac_snake'),t('alm_zodiac_horse'),t('alm_zodiac_goat'),t('alm_zodiac_monkey'),t('alm_zodiac_rooster'),t('alm_zodiac_dog'),t('alm_zodiac_pig')];
  var elements = [t('alm_element_wood'),t('alm_element_wood'),t('alm_element_fire'),t('alm_element_fire'),t('alm_element_earth'),t('alm_element_earth'),t('alm_element_metal'),t('alm_element_metal'),t('alm_element_water'),t('alm_element_water')];
  var animalKeys = ['rat','ox','tiger','rabbit','dragon','snake','horse','goat','monkey','rooster','dog','pig'];
  var offset = year - 4; // 4 CE was a Jia-Zi year
  var stemIdx = ((offset % 10) + 10) % 10;
  var branchIdx = ((offset % 12) + 12) % 12;
  var cycleYear = ((offset % 60) + 60) % 60 + 1;
  // Chinese year number (approximate — Chinese New Year is Jan/Feb)
  var chineseYear = year + 2697; // Huang Di epoch (approximate)
  return {
    stem: stems[stemIdx], branch: branches[branchIdx],
    animal: animals[branchIdx], animalKey: animalKeys[branchIdx], element: elements[stemIdx],
    cycle: stems[stemIdx] + branches[branchIdx],
    cycleYear: cycleYear, year: chineseYear
  };
}

// ── Reverse conversions — calendar date → JDN ──

// Hebrew month list for a given year — [{name, days, idx}] in civil order
function _hebrewMonthList(year) {
  var names = ['Tishrei','Marcheshvan','Kislev','Tevet','Shevat'];
  if (_hebrewLeapYear(year)) names.push('Adar I', 'Adar II');
  else names.push('Adar');
  names = names.concat(['Nisan','Iyar','Sivan','Tammuz','Av','Elul']);
  var codes = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13];
  var result = [];
  var ni = 0;
  for (var i = 0; i < codes.length; i++) {
    var d = _hebrewMonthDays(year, codes[i]);
    if (d > 0) {
      result.push({ name: names[ni], days: d, idx: i });
      ni++;
    }
  }
  return result;
}

// Islamic → JDN: arithmetic tabular formula
var _HIJRI_EPOCH = 1948439.5;
function _hijriToJDN(year, month, day) {
  return Math.floor((11 * year + 3) / 30) + 354 * year + 30 * month - Math.floor((month - 1) / 2) + day + 1948440 - 385;
}
function _hijriDaysInMonth(year, month) {
  // Odd months have 30 days, even months 29, except month 12 in leap years gets 30
  if (month % 2 === 1) return 30;
  if (month === 12 && (11 * year + 14) % 30 < 11) return 30;
  return 29;
}
function _jdnToHijri(jdn) {
  var l = jdn - 1948440 + 10632;
  var n = Math.floor((l - 1) / 10631);
  l = l - 10631 * n + 354;
  var j = Math.floor((10985 - l) / 5316) * Math.floor((50 * l) / 17719) + Math.floor(l / 5670) * Math.floor((43 * l) / 15238);
  l = l - Math.floor((30 - j) / 15) * Math.floor((17719 * j) / 50) - Math.floor(j / 16) * Math.floor((15238 * j) / 43) + 29;
  var m = Math.floor((24 * l) / 709);
  var d = l - Math.floor((709 * m) / 24);
  var y = 30 * n + j - 30;
  return { year: y, month: m, day: d };
}

// Persian → Gregorian (reverse of 33-year subcycle)
function _persianToGregorian(jy, jm, jd) {
  var jy2 = jy + 1595;
  // _floorMod for the same reason as the forward direction: these remainders
  // are paired with Math.floor quotients, and both dividends go negative for
  // Persian years before its epoch. Left truncated, the round-trip through
  // _persianToJDN drifted ~404 years for any BCE date.
  var days = -355668 + (365 * jy2) + Math.floor(jy2 / 33) * 8 + Math.floor((_floorMod(jy2, 33) + 3) / 4) + jd;
  days += (jm < 7) ? (jm - 1) * 31 : ((jm - 7) * 30 + 186);
  var gy = 400 * Math.floor(days / 146097);
  days = _floorMod(days, 146097);
  if (days > 36524) {
    gy += 100 * Math.floor(--days / 36524);
    days = days % 36524;
    if (days >= 365) days++;
  }
  gy += 4 * Math.floor(days / 1461);
  days = days % 1461;
  if (days > 365) {
    gy += Math.floor((days - 1) / 365);
    days = (days - 1) % 365;
  }
  var gdm = [0, 31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  var isLeap = (gy % 4 === 0 && gy % 100 !== 0) || gy % 400 === 0;
  gdm[2] = isLeap ? 29 : 28;
  var gm = 0;
  for (gm = 1; gm <= 12; gm++) {
    if (days < gdm[gm]) break;
    days -= gdm[gm];
  }
  return { year: gy, month: gm, day: days + 1 };
}
function _persianDaysInMonth(year, month) {
  if (month <= 6) return 31;
  if (month <= 11) return 30;
  return _persianLeapYear(year) ? 30 : 29;
}
function _persianLeapYear(year) {
  var breaks = [1, 5, 9, 13, 17, 22, 26, 30];
  var r = ((year + 2346) % 2820 + 2820) % 2820;
  var m33 = r % 33;
  for (var i = 0; i < breaks.length; i++) {
    if (m33 === breaks[i]) return true;
  }
  return false;
}
function _persianToJDN(jy, jm, jd) {
  var g = _persianToGregorian(jy, jm, jd);
  return _gregorianToJDN(g.year, g.month, g.day);
}

// Julian → JDN
function _julianToJDN(year, month, day) {
  var a = Math.floor((14 - month) / 12);
  var y = year + 4800 - a;
  var m = month + 12 * a - 3;
  return day + Math.floor((153 * m + 2) / 5) + 365 * y + Math.floor(y / 4) - 32083;
}
function _jdnToJulian(jdn) {
  var c = jdn + 32082;
  var d = Math.floor((4 * c + 3) / 1461);
  var e = c - Math.floor(1461 * d / 4);
  var m = Math.floor((5 * e + 2) / 153);
  return {
    year: d - 4800 + Math.floor(m / 10),
    month: m + 3 - 12 * Math.floor(m / 10),
    day: e - Math.floor((153 * m + 2) / 5) + 1
  };
}

// ── Calendar dispatchers — uniform interface for any calendar system ──

// Chronological by origin: Chinese (~2637 BCE), Hebrew (~359 CE codified),
// Buddhist (543 BCE epoch), Julian (45 BCE), Islamic (622 CE), Gregorian (1582 CE), Persian (1925 CE)
var _CAL_SYSTEMS = ['persian', 'gregorian', 'islamic', 'julian', 'buddhist', 'hebrew', 'chinese'];
var _GREGORIAN_DAYS_PER_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
function _calLabel(sys) { return t('cal_' + sys); }
function _calYearSuffix(sys) {
  if (sys === 'islamic') return ' ' + t('alm_year_ah');
  if (sys === 'persian') return ' ' + t('alm_year_sh');
  if (sys === 'buddhist') return ' ' + t('alm_year_be');
  return '';
}

// Gregorian month name — locale-aware
function _gregorianMonthName(month1based) {
  var loc = (typeof _currentLang !== 'undefined') ? _currentLang : 'en';
  return new Date(2023, month1based - 1, 1).toLocaleDateString(loc, { month: 'long' });
}
var _HIJRI_MONTHS = ['Muharram','Safar','Rabi\u2019 al-Awwal','Rabi\u2019 al-Thani',
  'Jumada al-Ula','Jumada al-Thani','Rajab','Sha\u2019ban',
  'Ramadan','Shawwal','Dhu al-Qi\u2019dah','Dhu al-Hijjah'];
var _PERSIAN_MONTHS = ['Farvardin','Ordibehesht','Khordad','Tir','Mordad','Shahrivar',
  'Mehr','Aban','Azar','Dey','Bahman','Esfand'];
// _JULIAN_MONTHS removed — Julian calendar uses the same month names as Gregorian

// Convert JDN → {year, month, day} in the given calendar system (month is 1-based)
function _jdnToCalendar(sys, jdn) {
  if (sys === 'gregorian') {
    var g = _jdnToGregorian(jdn);
    return { year: g.year, month: g.month, day: g.day };
  }
  if (sys === 'hebrew') {
    // Find Hebrew year
    var approx = Math.floor((jdn - _HEBREW_EPOCH) / 365.25) + 1;
    var hYear = approx;
    while (_hebrewNewYear(hYear) > jdn) hYear--;
    while (_hebrewNewYear(hYear + 1) <= jdn) hYear++;
    var months = _hebrewMonthList(hYear);
    var dayInYear = jdn - _hebrewNewYear(hYear);
    var remaining = dayInYear;
    for (var i = 0; i < months.length; i++) {
      if (remaining < months[i].days) {
        return { year: hYear, month: i + 1, day: remaining + 1 };
      }
      remaining -= months[i].days;
    }
    return { year: hYear, month: months.length, day: remaining + 1 };
  }
  if (sys === 'islamic') {
    var h = _jdnToHijri(jdn);
    return { year: h.year, month: h.month, day: h.day };
  }
  if (sys === 'persian') {
    var g = _jdnToGregorian(jdn);
    var p = _gregorianToPersian(g.year, g.month, g.day);
    return { year: p.year, month: p.month, day: p.day };
  }
  if (sys === 'julian') {
    var j = _jdnToJulian(jdn);
    return { year: j.year, month: j.month, day: j.day };
  }
  if (sys === 'buddhist') {
    var g = _jdnToGregorian(jdn);
    return { year: g.year + 543, month: g.month, day: g.day };
  }
  if (sys === 'chinese') {
    return _jdnToChineseLunar(jdn);
  }
  return { year: 0, month: 1, day: 1 };
}

// ── Chinese lunisolar calendar — real astronomy (Meeus) ──
// Month boundaries are true new moons in China Standard Time (UTC+8); leap
// months are placed by the solar-term (zhongqi) rule anchored to the winter
// solstice. Accurate against the HK Observatory civil calendar for ~1900–2100.
// Refs: Meeus, Astronomical Algorithms ch.25/27/49; Aslaksen, The Mathematics
// of the Chinese Calendar.
var _CHINESE_MONTHS = ['Zhēngyue','Eryue','Sānyue','Sìyue','Wǔyue','Liùyue',
  'Qīyue','Bāyue','Jiǔyue','Shíyue','Shíyīyue','Làyue'];
var _CN_SYN = 29.530588861;
var _CN_TZ = 8 / 24;   // China Standard Time offset (days)

// ΔT (TT−UT) in days, Espenak–Meeus piecewise — good for 1900–2150.
// Coefficients verbatim from Espenak & Meeus, "Polynomial Expressions for
// Delta T (ΔT)", NASA Eclipse Web Site (Five Millennium Canon):
// https://eclipse.gsfc.nasa.gov/SEcat5/deltatpoly.html
//
// 1920–1986 uses the three pieces Espenak–Meeus define for it (1920–1941,
// 1941–1961, 1961–1986). An earlier revision stretched the 1900–1920 quartic
// across that whole span; that quartic leaves its fitted window fast — at 1985
// it read ≈-6787 s where the observed value is ≈+54 s, ~113 minutes of error
// feeding straight into _cnChinaDay's midnight floor, plus an 0.08-day jump at
// the 1986 seam.
//
// Each piece is only valid inside its own window, and OUTSIDE 1900–2150 the
// answer is the Espenak–Meeus long-term parabola, not a continuation of the
// nearest piece. That distinction is load-bearing, not pedantry: the 1900–1920
// quartic's -0.000197·w⁴ term reaches -1.2e13 DAYS at year -270000, which makes
// _cnChinaDay(k) *rise* as k falls. _cnNm11 searches for a lunation by walking
// k against that comparison, so a diverging ΔT turns its scan into an infinite
// loop and locks the tab. The parabola stays inside ±2800 days across the whole
// travel range and keeps _cnChinaDay strictly increasing in k, so the scan
// always terminates.
function _cnDeltaTdays(jde) {
  var y = _jdnToGregorian(Math.floor(jde + 0.5)).year;
  var t = y - 2000, s;
  if (y >= 2005 && y <= 2050) s = 62.92 + 0.32217 * t + 0.005589 * t * t;
  else if (y >= 1986 && y < 2005) s = 63.86 + 0.3345 * t - 0.060374 * t * t + 0.0017275 * Math.pow(t, 3) + 0.000651814 * Math.pow(t, 4) + 0.00002373599 * Math.pow(t, 5);
  else if (y > 2050 && y <= 2150) { var u2 = (y - 1820) / 100; s = -20 + 32 * u2 * u2 - 0.5628 * (2150 - y); }
  else if (y >= 1961 && y < 1986) { var t61 = y - 1975; s = 45.45 + 1.067 * t61 - t61 * t61 / 260 - Math.pow(t61, 3) / 718; }
  else if (y >= 1941 && y < 1961) { var t41 = y - 1950; s = 29.07 + 0.407 * t41 - t41 * t41 / 233 + Math.pow(t41, 3) / 2547; }
  else if (y >= 1920 && y < 1941) { var t20 = y - 1920; s = 21.20 + 0.84493 * t20 - 0.076100 * t20 * t20 + 0.0020936 * Math.pow(t20, 3); }
  else if (y >= 1900 && y < 1920) { var w = y - 1900; s = -2.79 + 1.494119 * w - 0.0598939 * w * w + 0.0061966 * Math.pow(w, 3) - 0.000197 * Math.pow(w, 4); }
  else { var u = (y - 1820) / 100; s = -20 + 32 * u * u; }
  return s / 86400;
}

// New-moon instant (TT Julian Date) for integer lunation index k. Meeus ch.49,
// new-moon column of Table 49.a plus the largest planetary term A1.
function _cnNewMoonJDE(k) {
  var T = k / 1236.85;
  var JDE = 2451550.09766 + _CN_SYN * k + 0.00015437 * T * T - 0.000000150 * Math.pow(T, 3) + 0.00000000073 * Math.pow(T, 4);
  var M = (2.5534 + 29.10535670 * k - 0.0000014 * T * T - 0.00000011 * Math.pow(T, 3)) * DEG_TO_RAD;
  var Mp = (201.5643 + 385.81693528 * k + 0.0107582 * T * T + 0.00001238 * Math.pow(T, 3) - 0.000000058 * Math.pow(T, 4)) * DEG_TO_RAD;
  var F = (160.7108 + 390.67050284 * k - 0.0016118 * T * T - 0.00000227 * Math.pow(T, 3) + 0.000000011 * Math.pow(T, 4)) * DEG_TO_RAD;
  var Om = (124.7746 - 1.56375588 * k + 0.0020672 * T * T + 0.00000215 * Math.pow(T, 3)) * DEG_TO_RAD;
  var E = 1 - 0.002516 * T - 0.0000074 * T * T;
  JDE += -0.40720 * Math.sin(Mp) + 0.17241 * E * Math.sin(M) + 0.01608 * Math.sin(2 * Mp)
    + 0.01039 * Math.sin(2 * F) + 0.00739 * E * Math.sin(Mp - M) - 0.00514 * E * Math.sin(Mp + M)
    + 0.00208 * E * E * Math.sin(2 * M) - 0.00111 * Math.sin(Mp - 2 * F) - 0.00057 * Math.sin(Mp + 2 * F)
    + 0.00056 * E * Math.sin(2 * Mp + M) - 0.00042 * Math.sin(3 * Mp) + 0.00042 * E * Math.sin(M + 2 * F)
    + 0.00038 * E * Math.sin(M - 2 * F) - 0.00024 * E * Math.sin(2 * Mp - M) - 0.00017 * Math.sin(Om)
    - 0.00007 * Math.sin(Mp + 2 * M) + 0.00004 * Math.sin(2 * Mp - 2 * F) + 0.00004 * Math.sin(3 * M)
    + 0.00003 * Math.sin(Mp + M - 2 * F) + 0.00003 * Math.sin(2 * Mp + 2 * F) - 0.00003 * Math.sin(Mp + M + 2 * F)
    + 0.00003 * Math.sin(Mp - M + 2 * F) - 0.00002 * Math.sin(Mp - M - 2 * F) - 0.00002 * Math.sin(3 * Mp + M) + 0.00002 * Math.sin(4 * Mp);
  var A1 = (299.77 + 0.107408 * k - 0.009173 * T * T) * DEG_TO_RAD;
  JDE += 0.000325 * Math.sin(A1);
  return JDE;
}

// Sun's apparent ecliptic longitude (deg) for a TT Julian date. Meeus ch.25.
function _cnSolarLongitude(jde) {
  var T = (jde - 2451545.0) / 36525;
  var L0 = 280.46646 + 36000.76983 * T + 0.0003032 * T * T;
  var M = (357.52911 + 35999.05029 * T - 0.0001537 * T * T) * DEG_TO_RAD;
  var C = (1.914602 - 0.004817 * T - 0.000014 * T * T) * Math.sin(M)
    + (0.019993 - 0.000101 * T) * Math.sin(2 * M) + 0.000289 * Math.sin(3 * M);
  var Om = (125.04 - 1934.136 * T) * DEG_TO_RAD;
  var lam = L0 + C - 0.00569 - 0.00478 * Math.sin(Om);
  return ((lam % 360) + 360) % 360;
}

// TT Julian date where the Sun reaches ecliptic longitude targetDeg (near approxJD).
function _cnSolarTermJDE(approxJD, targetDeg) {
  var jd = approxJD;
  for (var i = 0; i < 6; i++) {
    var d = (((targetDeg - _cnSolarLongitude(jd) + 180) % 360) + 360) % 360 - 180;
    jd += d / 0.98565;
  }
  return jd;
}

// Integer China-civil JDN of a TT instant (subtract ΔT → UT, add +8h, floor).
function _cnChinaDay(jde) { return Math.floor((jde - _cnDeltaTdays(jde)) + _CN_TZ + 0.5); }
function _cnNewMoonDay(k) { return _cnChinaDay(_cnNewMoonJDE(k)); }

// Does lunar month k contain a zhongqi (a major solar term, longitude a
// multiple of 30°), tested by the term's CIVIL DAY falling inside the month?
// The rigorous test — the cheaper longitude-at-new-moon index test misfires
// when a term and a new moon land on the same China-civil day (e.g. 2020's
// summer solstice), which is exactly when leap-month placement turns on it.
function _cnMonthHasZhongqi(k) {
  var start = _cnNewMoonDay(k), end = _cnNewMoonDay(k + 1);
  var nm = _cnNewMoonJDE(k);
  var lam0 = _cnSolarLongitude(nm);
  var nextZq = Math.ceil((lam0 - 1e-9) / 30) * 30;      // next multiple of 30° (deg)
  var zqJDE = _cnSolarTermJDE(nm + 1, ((nextZq % 360) + 360) % 360);
  var zqDay = _cnChinaDay(zqJDE);
  return zqDay >= start && zqDay < end;
}

// Lunation index k of the month-11 new moon whose December solstice it contains.
//
// The seed inverts _cnNewMoonJDE by fixed-point iteration rather than dividing
// the solstice by the mean synodic month: dividing ignores the series' T³/T⁴
// terms, which reach ~4e4 days (≈1400 lunations) at the ends of the travel
// range, so the scans below would have to walk that whole distance one lunation
// at a time. Inverting lands within a lunation everywhere, so the scans are the
// ±1 correction they were meant to be. dJDE/dk ≈ _CN_SYN, so the iteration is a
// contraction and four passes are ample.
//
// The scans are then hard-bounded. They are one-directional walks over a
// _cnNewMoonDay that is strictly increasing in k, so the bound is unreachable
// unless that monotonicity is broken (which is exactly the class of bug that
// hung the tab). Stopping one lunation off beats never returning.
var _CN_NM11_SEED_PASSES = 4;
var _CN_NM11_MAX_STEPS = 64;
var _CN_TROPICAL_YEAR = 365.2422;      // days between December solstices
function _cnNm11FromSolstice(ws) {
  var wsD = _cnChinaDay(ws);
  var k = Math.round((ws - 2451550.09766) / _CN_SYN), i;
  for (i = 0; i < _CN_NM11_SEED_PASSES; i++) k = Math.round(k + (ws - _cnNewMoonJDE(k)) / _CN_SYN);
  for (i = 0; i < _CN_NM11_MAX_STEPS && _cnNewMoonDay(k) > wsD; i++) k--;
  for (i = 0; i < _CN_NM11_MAX_STEPS && _cnNewMoonDay(k + 1) <= wsD; i++) k++;
  return k;
}

// The December solstice as a TT instant. Seeded in TT, not civil time:
// everything downstream of _cnSolarTermJDE is TT, so handing it a raw civil JDN
// silently assumes ΔT ≈ 0. That holds to five minutes for 1900–2150 (the search
// converges to the same root either way, so nothing moves there), but ΔT reaches
// ~2700 days at the ends of the travel range — enough to settle on the solstice
// of a different year entirely.
function _cnSolsticeTT(gy) {
  var civil = _gregorianToJDN(gy, 12, 21);
  return _cnSolarTermJDE(civil + 0.5 + _cnDeltaTdays(civil), 270);
}
function _cnNm11(gy) { return _cnNm11FromSolstice(_cnSolsticeTT(gy)); }

// Build the suì starting at month-11 lunation k11: [{k,num,leap,start,end}].
// Bounded so a long scrub — the lever reaches ~300 simulated years per second,
// and every calendar day it crosses asks for a suì — cannot grow this without
// limit. The cache is a scrubbing optimisation, not state, so dropping it
// wholesale is free.
var _CN_SUI_CACHE_MAX = 4096;
var _cnSuiCache = {};
var _cnSuiCacheCount = 0;
function _cnBuildSui(k11) {
  if (_cnSuiCache[k11]) return _cnSuiCache[k11];
  // Chain to the next suì through the SOLSTICE, not through a Gregorian year
  // label. Labelling used the year of this suì's month-11 new moon and added
  // one — which assumes that new moon shares a year with the solstice it
  // contains. Near the ends of the travel range the Gregorian year has slipped
  // weeks against the tropical year, that assumption breaks, and the chain
  // skipped a whole suì: _cnYearMonths then stitched two non-adjacent halves
  // together and _jdnToChineseLunar reported days like "day 93 of month 12".
  // This suì's solstice lives inside month 11 by definition, so start there and
  // step one tropical year.
  var ws = _cnSolarTermJDE(_cnNewMoonJDE(k11) + 15, 270);
  var k11n = _cnNm11FromSolstice(_cnSolarTermJDE(ws + _CN_TROPICAL_YEAR, 270));
  var n = k11n - k11, leapK = -1, i;
  // A suì is 12 or 13 lunations by construction. Anything else means the
  // solstice search drifted, and n feeds a push loop below — clamp it so a bad
  // n can never turn that loop into an allocation bomb. (NaN clamps to 12.)
  if (!(n >= 12 && n <= 13)) n = (n > 13) ? 13 : 12;
  var leap = (n === 13);
  if (leap) {
    for (i = 0; i < n; i++) {
      if (!_cnMonthHasZhongqi(k11 + i)) { leapK = k11 + i; break; }
    }
  }
  // A leap month takes the number of the month it FOLLOWS (闰二月 = leap-2), so
  // carry prevNum for it rather than the already-advanced running number.
  var months = [], num = 11, prevNum = 11;
  for (i = 0; i < n; i++) {
    var k = k11 + i, isLeap = (k === leapK);
    var thisNum = isLeap ? prevNum : num;
    months.push({ k: k, num: thisNum, leap: isLeap, start: _cnNewMoonDay(k), end: _cnNewMoonDay(k + 1) });
    if (!isLeap) { prevNum = num; num = (num % 12) + 1; }
  }
  if (_cnSuiCacheCount >= _CN_SUI_CACHE_MAX) { _cnSuiCache = {}; _cnSuiCacheCount = 0; }
  _cnSuiCache[k11] = months;
  _cnSuiCacheCount++;
  return months;
}

// The ordered civil-year months (position 1 = CNY … 12) for the Chinese year
// whose New Year falls in Gregorian year gyCNY.
function _cnYearMonths(gyCNY) {
  var out = [], j;
  var a = _cnBuildSui(_cnNm11(gyCNY - 1));
  var i = 0; while (i < a.length && !(a[i].num === 1 && !a[i].leap)) i++;
  for (; i < a.length; i++) out.push(a[i]);       // months 1..10 (+ any leap among them)
  var b = _cnBuildSui(_cnNm11(gyCNY));
  for (j = 0; j < b.length; j++) { if (b[j].num === 1 && !b[j].leap) break; out.push(b[j]); } // 11,12(+leap)
  return out;
}

function _cnChineseNewYearJDN(gy) { return _cnYearMonths(gy)[0].start; }

// JDN → Chinese { year (Huangdi era), month (1-based position in the civil
// year), day, monthNum, leap }.
function _jdnToChineseLunar(jdn) {
  var g = _jdnToGregorian(jdn);
  var gyCNY = g.year;
  if (jdn < _cnChineseNewYearJDN(g.year)) gyCNY = g.year - 1;
  var months = _cnYearMonths(gyCNY);
  for (var p = 0; p < months.length; p++) {
    if (jdn >= months[p].start && jdn < months[p].end) {
      return { year: gyCNY + 2697, month: p + 1, day: jdn - months[p].start + 1, monthNum: months[p].num, leap: months[p].leap };
    }
  }
  var last = months[months.length - 1];
  return { year: gyCNY + 2697, month: months.length, day: jdn - last.start + 1, monthNum: last.num, leap: last.leap };
}

// Get JDN for first day of a given month
function _calFirstDayJDN(sys, year, month) {
  if (sys === 'gregorian') return _gregorianToJDN(year, month, 1);
  if (sys === 'hebrew') {
    var months = _hebrewMonthList(year);
    var jdn = _hebrewNewYear(year);
    for (var i = 0; i < month - 1 && i < months.length; i++) {
      jdn += months[i].days;
    }
    return jdn;
  }
  if (sys === 'islamic') return _hijriToJDN(year, month, 1);
  if (sys === 'persian') return _persianToJDN(year, month, 1);
  if (sys === 'julian') return _julianToJDN(year, month, 1);
  if (sys === 'buddhist') return _gregorianToJDN(year - 543, month, 1);
  if (sys === 'chinese') {
    var cm = _cnYearMonths(year - 2697);
    var mi = Math.max(1, Math.min(cm.length, month)) - 1;
    return cm[mi].start;
  }
  return 0;
}

// Get number of days in a given month
function _calDaysInMonth(sys, year, month) {
  if (sys === 'gregorian') {
    if (month === 2 && ((year % 4 === 0 && year % 100 !== 0) || year % 400 === 0)) return 29;
    return _GREGORIAN_DAYS_PER_MONTH[month - 1];
  }
  if (sys === 'hebrew') {
    var months = _hebrewMonthList(year);
    if (month >= 1 && month <= months.length) return months[month - 1].days;
    return 30;
  }
  if (sys === 'islamic') return _hijriDaysInMonth(year, month);
  if (sys === 'persian') return _persianDaysInMonth(year, month);
  if (sys === 'julian') {
    if (month === 2 && year % 4 === 0) return 29;
    return _GREGORIAN_DAYS_PER_MONTH[month - 1];
  }
  if (sys === 'buddhist') {
    var gYear = year - 543;
    if (month === 2 && ((gYear % 4 === 0 && gYear % 100 !== 0) || gYear % 400 === 0)) return 29;
    return _GREGORIAN_DAYS_PER_MONTH[month - 1];
  }
  if (sys === 'chinese') {
    var cm = _cnYearMonths(year - 2697);
    var mi = Math.max(1, Math.min(cm.length, month)) - 1;
    return cm[mi].end - cm[mi].start;
  }
  return 30;
}

// Get month name
function _calMonthName(sys, year, month) {
  if (sys === 'gregorian') return _gregorianMonthName(month);
  if (sys === 'hebrew') {
    var months = _hebrewMonthList(year);
    if (month >= 1 && month <= months.length) return months[month - 1].name;
    return '';
  }
  if (sys === 'islamic') return _HIJRI_MONTHS[month - 1] || '';
  if (sys === 'persian') return _PERSIAN_MONTHS[month - 1] || '';
  if (sys === 'julian') return _gregorianMonthName(month);
  if (sys === 'buddhist') return _gregorianMonthName(month);
  if (sys === 'chinese') {
    var cm = _cnYearMonths(year - 2697);
    var mi = Math.max(1, Math.min(cm.length, month)) - 1;
    var mo = cm[mi];
    var nm = _CHINESE_MONTHS[mo.num - 1] || t('alm_month_n', { n: mo.num });
    return (mo.leap ? '闰' : '') + nm;   // 闰 = leap-month marker
  }
  return '';
}

// Get number of months in a year
function _calMonthCount(sys, year) {
  if (sys === 'hebrew') return _hebrewMonthList(year).length;
  if (sys === 'chinese') return _cnYearMonths(year - 2697).length; // 12 or 13 (leap years)
  return 12;
}

// ── Interactive Calendar Browser ──


// ── Deep Time — facts that transcend centuries ──

// How far from J2000 the deep-time fits mean anything. The obliquity cubic
// and the eccentricity line hold for about ten millennia (T in centuries);
// the Polaris line is a rough fit around its closest approach in 2100. Past
// these a row says so: at year -270000 the tilt read -10076 degrees beside
// text saying it cycles between 22.1 and 24.5.
var _DEEP_TIME_SPAN_CENTURIES = 100;
// One deep-time fact: value, label, a line of explanation. A value of false
// means its fit does not hold at this date; the row says so, without the
// explanation, which would describe a number that is not there.
function _deepTimeRow(val, lbl, desc) {
  var beyond = '<span class="alm-beyond">' + _tLookup('alm_dt_beyond_fit', 'Beyond what this estimate covers') + '</span>';
  return '<div class="almanac-info-item"><div class="almanac-info-val">' + (val === false ? beyond : val) + '</div>' +
    '<div class="almanac-info-lbl">' + lbl + '</div>' +
    (val === false ? '' : '<div style="font-size:11px;color:var(--text3);margin-top:4px">' + desc + '</div>') + '</div>';
}
var _POLARIS_SPAN_YEARS = [0, 4200];
function _renderDeepTime(now) {
  var el = document.getElementById('almanac-deeptime');
  if (!el) return;
  var JD = _dateToJD(now.getTime());
  var T = _jdToJulianCentury(JD);
  var fitsHold = Math.abs(T) <= _DEEP_TIME_SPAN_CENTURIES;
  var polarisHolds = now.getFullYear() >= _POLARIS_SPAN_YEARS[0] && now.getFullYear() <= _POLARIS_SPAN_YEARS[1];

  // Axial tilt (obliquity of ecliptic)
  // IAU formula: ε = 23°26'21.448" - 46.8150"T - 0.00059"T² + 0.001813"T³
  var obliquityAS = 84381.448 - 46.8150 * T - 0.00059 * T * T + 0.001813 * T * T * T; // arcseconds
  var obliquityDeg = obliquityAS / 3600;
  var obliquityRate = -46.8150 / 3600; // degrees per century (negative = decreasing)
  // Milankovitch: tilt oscillates between 22.1° and 24.5° over ~41,000 years
  var tiltInCycle = _orrNum((obliquityDeg - 22.1) / (24.5 - 22.1) * 100, null, 0);

  // Precession — angle of celestial pole from Polaris
  // Polaris is at roughly RA 2h31m, Dec +89°15'50" (J2000)
  // Precession rate: ~50.29"/yr = 1.397°/century
  // Current pole-to-Polaris distance: ~0.7° in 2026, minimum ~0.45° around 2100
  var yearsSince2000 = (now.getFullYear() - 2000) + now.getMonth() / 12;
  // Simplified: distance decreases until ~2100 then increases
  // Rough model: d = 0.45 + 0.003 * |year - 2100|  (good enough for display)
  var polarisDist = _orrNum(0.45 + 0.003 * Math.abs(now.getFullYear() - 2100), null, 2);
  var precessionCyclePct = _orrNum((yearsSince2000 % 25772) / 25772 * 100, null, 1);

  // Day length change
  // Earth's rotation slows ~1.8ms per century due to tidal friction (Morrison & Stephenson 2004)
  // Base: 86400.000s in year 2000. Current excess grows at 1.8ms/century.
  var centuriesSince2000 = yearsSince2000 / 100;
  var excessMs = 1.8 * centuriesSince2000; // ms longer than year-2000 day
  var daySeconds = 86400 + excessMs / 1000;
  var dayH = Math.floor(daySeconds / 3600);
  var dayMin = Math.floor((daySeconds % 3600) / 60);
  var daySec = _orrNum(daySeconds % 60, null, 3);

  // Julian Date — universal time reference that survives all calendar reforms
  var julianDate = _orrNum(JD, null, 2);

  // Earth's orbital eccentricity
  var earthEccNum = 0.0167086 - 0.0000420 * T, earthEcc = _orrNum(earthEccNum, null, 6);
  // Rate of change: compare eccentricity now vs 1 century ago
  var eccPrev = 0.0167086 - 0.0000420 * (T - 1);
  // Human-scale season direction
  var tiltDir = obliquityAS < 84381.448 ? t('alm_decreasing') : t('alm_increasing');
  var seasonImpact = obliquityAS < 84381.448 ? t('alm_seasons_milder') : t('alm_seasons_extreme');

  var html = '<div class="almanac-info-grid">';

  // Axial tilt
  html += _deepTimeRow(fitsHold && _orrNum(obliquityDeg, null, 2) + '\u00b0',
    _lterm('axial_tilt', t('alm_dt_tilt')),
    t('alm_dt_tilt_desc', { trend: tiltDir, impact: seasonImpact, pct: tiltInCycle }));

  // North Star
  html += _deepTimeRow(polarisHolds && polarisDist + '\u00b0 ' + t('alm_from_true_north'),
    _alLink('star:polaris', t('alm_dt_polaris')),
    t('alm_dt_polaris_desc', { years: _orrNum(14000 - now.getFullYear(), null, 0) }));

  // Day getting longer
  var totalExcessMs = (daySeconds - 86400) * 1000;
  var dayStr = totalExcessMs > 1 ? '+' + _orrNum(totalExcessMs, null, 1) + 'ms ' + t('alm_over_24h') :
               totalExcessMs > 0.01 ? '+' + _orrNum(totalExcessMs * 1000, null, 0) + '\u00b5s ' + t('alm_over_24h') :
               '~24h';
  html += _deepTimeRow(fitsHold && dayStr,
    _lterm('tidal_acceleration', t('alm_dt_daylen')),
    t('alm_dt_daylen_desc', { ms: _orrNum(excessMs, null, 1) }));

  // Orbital eccentricity
  var eccTrendStr = earthEccNum < eccPrev ? t('alm_decreasing') : t('alm_increasing');
  html += _deepTimeRow(fitsHold && earthEcc,
    _lterm('orbital_eccentricity', t('alm_dt_orbit')),
    t('alm_dt_orbit_desc', { trend: eccTrendStr }));

  // Julian Date
  html += _deepTimeRow('JD ' + julianDate, _lterm('julian_day', t('alm_dt_julian')), t('alm_dt_julian_desc'));

  // Galactic Year
  var galacticPeriod = 225;
  var sunAge = 4600 + (now.getFullYear() - 2000) / 1e6;
  var orbitsCompleted = Math.floor(sunAge / galacticPeriod);
  var currentOrbitPct = _orrNum((sunAge % galacticPeriod) / galacticPeriod * 100, null, 1);

  html += _deepTimeRow(t('alm_galactic_orbit', { pct: currentOrbitPct, n: orbitsCompleted + 1 }),
    _lterm('galactic_year', t('alm_dt_galactic')),
    t('alm_dt_galactic_desc', { age: _orrNum(sunAge / 1000, null, 1), orbits: orbitsCompleted }));

  html += '</div>';
  el.innerHTML = html;
}

// ── Messages Across Time — enduring inscriptions in every language ──
// Texts loaded async from /static/rosetta/*.json (manifest + per-inscription files)
// Golden Record gallery images from /static/golden-record/ (credits.json: 8 NASA, public domain; the rest copyright their owners)
// Future: this section could become its own ZIM — see project_zim_format.md breadcrumb

var _rosettaManifest = null;
var _rosettaCache = {};
var _rosettaLangs = [(typeof _currentLang !== 'undefined') ? _currentLang : 'en'];
var _rosettaTextIdx = 9; // Georgia Guidestones — thematically fitting default for Zimi

var _ALL_LANGS = [
  {code:'en',name:'English'},{code:'fr',name:'Français'},{code:'de',name:'Deutsch'},
  {code:'es',name:'Español'},{code:'pt',name:'Português'},{code:'ru',name:'Русский'},
  {code:'zh',name:'中文'},{code:'ar',name:'العربية'},{code:'hi',name:'हिन्दी'},{code:'he',name:'עברית'}
];
var _RTL_CODES = ['ar','he'];
function _almFooter() {
  if (typeof ZimiFooter === 'undefined') return '';
  var version = (typeof _zimiVersion === 'string' && _zimiVersion) || window.ZIMI_BUILT_VERSION || '';
  return ZimiFooter.html({ version: version, year: version ? '' : window.ZIMI_BUILT_YEAR, poweredBy: t('powered_by') });
}

// The Golden Record's pictures, in the record's order: golden-record/credits.json says each one's
// file, caption, who it is by and whether it is public domain. The Almanac built for Kiwix
// (almanacstage, community) marks the copyrighted ones omitted and leaves their files out:
// those are named in the list as a line of text (number, title, credit), so the sequence stays whole.
var _GR_CREDITS_URL = _almAsset('/static/golden-record/credits.json');
var _GR_DIR = '/static/golden-record/';
var _grImages = null, _grFailed = false;
// The table is kept once it has come; a failed fetch leaves an empty list for this render and is tried again at the next.
async function _loadGrCredits() {
  if (_grImages && !_grFailed) return _grImages;
  try {
    var resp = await fetch(_GR_CREDITS_URL);
    _grImages = (await resp.json()).images || [];
    _grFailed = false;
  } catch (e) { _grImages = []; _grFailed = true; }
  return _grImages;
}
function _grCap(idx) { return t('gr_cap_' + _grImages[idx].cap); }
// "NASA · public domain" or "© Jon Lomberg": the credit printed on the picture itself.
function _grCredit(idx) {
  var im = _grImages[idx];
  return im.pd ? im.by + ' \u00b7 ' + t('alm_gr_pd') : '\u00a9 ' + im.by;
}
var _grLightboxIdx = -1;
var _grTouchStartX = 0;

async function _loadRosettaManifest() {
  if (_rosettaManifest) return _rosettaManifest;
  try {
    var resp = await fetch(_almAsset('/static/rosetta/manifest.json'));
    _rosettaManifest = await resp.json();
  } catch(e) { _rosettaManifest = []; }
  return _rosettaManifest;
}

async function _loadInscription(id) {
  if (_rosettaCache[id]) return _rosettaCache[id];
  try {
    var resp = await fetch(_almAsset('/static/rosetta/' + id + '.json'));
    _rosettaCache[id] = await resp.json();
  } catch(e) { _rosettaCache[id] = {texts:{}}; }
  return _rosettaCache[id];
}

async function _renderRosettaStone(now) {
  var el = document.getElementById('almanac-rosetta');
  if (!el) return;

  var manifest = await _loadRosettaManifest();
  if (!manifest.length) { el.innerHTML = ''; _almArrived(el); return; }

  var entry = manifest[_rosettaTextIdx] || manifest[0];
  var data = await _loadInscription(entry.id);
  var availLangs = Object.keys(data.texts || {});

  // Localized field helper — reads i18n object from manifest, falls back to English
  var _cl = (typeof _currentLang !== 'undefined') ? _currentLang : 'en';
  function _rf(e, f) { return (e.i18n && e.i18n[_cl] && e.i18n[_cl][f]) || e[f]; }

  // Inscription pills (top row). The active pill doubles as the encyclopedia
  // link: a second tap on it opens the article (same closed-set Q-ID open the
  // old in-body title link used). The tooltip, and an underline on hover,
  // appear only when the curated Q-ID resolved to an installed article.
  var html = '<div class="rosetta-pills">';
  for (var si = 0; si < manifest.length; si++) {
    var isSel = si === _rosettaTextIdx;
    var linkable = isSel && window.AlmanacLinks && AlmanacLinks.linkFor('rosetta:' + manifest[si].id);
    var cls = 'pill' + (isSel ? ' active' : '') + (linkable ? ' rosetta-pill-link' : '');
    var hint = linkable
      ? ' title="' + _almEsc(t('alm_open_article')) + '" aria-label="' + _almEsc(_rf(manifest[si], 'title') + '. ' + t('alm_open_article')) + '"'
      : '';
    html += '<button class="' + cls + '" aria-pressed="' + (isSel ? 'true' : 'false') + '"' + hint + ' onclick="_selectRosettaText(' + si + ')">' + _rf(manifest[si], 'title') + '</button>';
  }
  html += '</div>';

  // Metadata
  html += '<div class="rosetta-meta">' + _rf(entry, 'date') + ' \u00b7 ' + _rf(entry, 'place') + ' \u00b7 ' + _rf(entry, 'medium') + '</div>';
  html += '<div class="rosetta-context">' + _rf(entry, 'context') + '</div>';

  // Language pills + text blocks live in stable containers so a language toggle
  // can rewrite only them (via _updateRosettaLangs) without tearing down the
  // artifact's image gallery below — its ~50 <img> nodes would otherwise be
  // destroyed and re-decoded on every pill click.
  html += '<div class="rosetta-pills" id="alm-rosetta-langpills">' + _rosettaLangPillsHtml(availLangs) + '</div>';
  html += '<div id="alm-rosetta-texts">' + _rosettaTextsHtml(data) + '</div>';

  // Golden Record image gallery (only when that inscription is selected)
  if (entry.id === 'golden-record') {
    await _loadGrCredits();
    // Another inscription was chosen while the credits were coming: that one's render stands, not this one.
    if ((manifest[_rosettaTextIdx] || manifest[0]) !== entry) return;
    html += _renderGoldenRecordGallery();
  }

  el.innerHTML = html;
  _almArrived(el);
}

// Language pill row (bottom) — active state reflects the chosen language(s).
// Split out so a language toggle rebuilds only the pills, not the gallery.
function _rosettaLangPillsHtml(availLangs) {
  var html = '';
  for (var li = 0; li < _ALL_LANGS.length; li++) {
    var lc = _ALL_LANGS[li].code;
    var langLabel = t('lang_name_' + lc);
    if (langLabel === 'lang_name_' + lc) langLabel = _ALL_LANGS[li].name; // fallback to native name
    var avail = availLangs.indexOf(lc) !== -1;
    var isActive = _rosettaLangs.indexOf(lc) !== -1;
    if (avail) {
      html += '<button class="' + (isActive ? 'pill active' : 'pill') + '" onclick="_toggleRosettaLang(\'' + lc + '\')">' + langLabel + '</button>';
    } else {
      html += '<button class="pill disabled" disabled>' + langLabel + '</button>';
    }
  }
  return html;
}

// Inscription text block(s) for the chosen language(s) — one, or a two-up
// comparison. The only part that changes when languages toggle.
function _rosettaTextsHtml(data) {
  var twoUp = _rosettaLangs.length === 2;
  var html = twoUp ? '<div class="rosetta-compare">' : '';
  for (var ri = 0; ri < _rosettaLangs.length; ri++) {
    var langCode = _rosettaLangs[ri];
    var text = (data.texts || {})[langCode] || (data.texts || {})['en'] || '';
    var isRtl = _RTL_CODES.indexOf(langCode) !== -1;
    var dir = isRtl ? ' dir="rtl"' : '';
    var align = isRtl ? 'text-align:right' : '';
    var langName = langCode;
    for (var ln = 0; ln < _ALL_LANGS.length; ln++) {
      if (_ALL_LANGS[ln].code === langCode) { langName = _ALL_LANGS[ln].name; break; }
    }
    html += '<div class="alm-rosetta-block"' + dir + ' style="' + align + '">' +
      '<div class="alm-rosetta-title">' + langName + '</div>' +
      '<div class="alm-rosetta-text">' + text.replace(/\n/g, '<br>') + '</div>' +
      '</div>';
  }
  if (twoUp) html += '</div>';
  return html;
}

// Swap only the language pills + text blocks in place, leaving the artifact
// title, metadata and (expensive) image gallery untouched.
async function _updateRosettaLangs() {
  var manifest = await _loadRosettaManifest();
  if (!manifest.length) return;
  var entry = manifest[_rosettaTextIdx] || manifest[0];
  var data = await _loadInscription(entry.id);   // served from _rosettaCache
  var availLangs = Object.keys(data.texts || {});
  var pills = document.getElementById('alm-rosetta-langpills');
  if (pills) pills.innerHTML = _rosettaLangPillsHtml(availLangs);
  var texts = document.getElementById('alm-rosetta-texts');
  if (texts) texts.innerHTML = _rosettaTextsHtml(data);
}

// One scrolling list in the record's order: each picture beside its number, title and credit (a tap
// enlarges it); a picture this edition leaves out is one line of text in its place.
function _renderGoldenRecordGallery() {
  var omitted = _grImages.some(function (im) { return im.omitted; });
  var html = '<div class="gr-gallery">';
  html += '<div class="gr-gallery-title">' + t('alm_gr_title') + '</div>';
  html += '<div class="gr-gallery-sub">' + t('alm_gr_subtitle') + '</div>';
  if (omitted) html += '<div class="gr-gallery-sub">' + _almEsc(t('alm_gr_omitted')) + '</div>';
  html += '<ol class="gr-list">';
  for (var i = 0; i < _grImages.length; i++) {
    var cap = _almEsc(_grCap(i)), im = _grImages[i];
    html += '<li class="gr-row' + (im.omitted ? ' gr-row-text' : '') + '"><span class="gr-n">' + (i + 1) + '</span>' +
      (im.omitted ? '' : '<button class="gr-pic" onclick="_openGrLightbox(' + i + ')" aria-label="' + cap + '">' +
        '<img src="' + _almEsc(_almAsset(_GR_DIR + im.file)) + '" alt="" loading="lazy"></button>') +
      '<span class="gr-txt"><span class="gr-cap">' + cap + '</span><span class="gr-by">' + _almEsc(_grCredit(i)) + '</span></span></li>';
  }
  html += '</ol>';
  html += '<p class="gr-note">' + _almEsc(t('alm_gr_note')) + '</p>';
  html += '</div>';
  return html;
}

function _openGrLightbox(idx) {
  _grLightboxIdx = idx;
  _renderGrLightbox();
  // Capture on window: it runs before the app's own keydown handler, which
  // otherwise saw the same Escape and closed the whole almanac.
  window.addEventListener('keydown', _grKeyHandler, true);
}

function _closeGrLightbox() {
  _grLightboxIdx = -1;
  var lb = document.getElementById('gr-lightbox');
  if (lb) lb.remove();
  window.removeEventListener('keydown', _grKeyHandler, true);
}

function _grKeyHandler(e) {
  if (e.key === 'Escape') { e.stopPropagation(); e.preventDefault(); _closeGrLightbox(); }
  else if (e.key === 'ArrowRight') { e.preventDefault(); _grNav(1); }
  else if (e.key === 'ArrowLeft') { e.preventDefault(); _grNav(-1); }
}

// The next picture this edition carries (an omitted one has nothing to enlarge).
function _grNav(dir) {
  var n = _grImages.length;
  do { _grLightboxIdx = (_grLightboxIdx + dir + n) % n; } while (_grImages[_grLightboxIdx].omitted);
  _renderGrLightbox();
}

function _renderGrLightbox() {
  var im = _grImages[_grLightboxIdx];
  var cap = _almEsc(_grCap(_grLightboxIdx));
  var lb = document.getElementById('gr-lightbox');
  if (!lb) {
    lb = document.createElement('div');
    lb.id = 'gr-lightbox';
    lb.className = 'gr-lightbox';
    document.body.appendChild(lb);
    // Swipe support
    lb.addEventListener('touchstart', function(e) {
      _grTouchStartX = e.touches[0].clientX;
    }, {passive:true});
    lb.addEventListener('touchend', function(e) {
      var dx = e.changedTouches[0].clientX - _grTouchStartX;
      if (Math.abs(dx) > 50) _grNav(dx < 0 ? 1 : -1);
    }, {passive:true});
  }
  lb.innerHTML =
    '<div class="gr-lb-bg" onclick="_closeGrLightbox()"></div>' +
    '<button class="gr-lb-close" onclick="_closeGrLightbox()">&times;</button>' +
    '<button class="gr-lb-arrow gr-lb-prev" onclick="event.stopPropagation();_grNav(-1)"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="10,2 4,8 10,14"/></svg></button>' +
    '<div class="gr-lb-main" onclick="event.stopPropagation()">' +
      '<img src="' + _almEsc(_almAsset(_GR_DIR + im.file)) + '" alt="' + cap + '">' +
      '<div class="gr-lb-cap">' + cap + '</div>' +
      '<div class="gr-lb-by">' + _almEsc(_grCredit(_grLightboxIdx)) + '</div>' +
      '<div class="gr-lb-num">' + (_grLightboxIdx + 1) + ' / ' + _grImages.length + '</div>' +
    '</div>' +
    '<button class="gr-lb-arrow gr-lb-next" onclick="event.stopPropagation();_grNav(1)"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6,2 12,8 6,14"/></svg></button>';
}

// Timestamp of the last selection change: a ghost/double tap landing right
// after a pill becomes active must not immediately fire the article open.
var _rosettaSelectedAt = 0;
var _ROSETTA_NAV_GUARD_MS = 350;

function _selectRosettaText(idx) {
  if (idx === _rosettaTextIdx) {
    // Second tap on the already-active pill opens the encyclopedia article,
    // through the same closed-set resolution the in-body title link used.
    // AlmanacLinks.open() is a no-op when the Q-ID did not resolve.
    if (Date.now() - _rosettaSelectedAt < _ROSETTA_NAV_GUARD_MS) return;
    var manifest = _rosettaManifest || [];
    var entry = manifest[idx];
    if (entry && window.AlmanacLinks) AlmanacLinks.open('rosetta:' + entry.id);
    return;
  }
  _rosettaTextIdx = idx;
  _rosettaSelectedAt = Date.now();
  _renderRosettaStone(new Date());
}

function _toggleRosettaLang(code) {
  var idx = _rosettaLangs.indexOf(code);
  if (idx !== -1) {
    if (_rosettaLangs.length > 1) _rosettaLangs.splice(idx, 1);
  } else {
    if (_rosettaLangs.length >= 2) _rosettaLangs.shift();
    _rosettaLangs.push(code);
  }
  // Language-only change — swap the text without rebuilding the image gallery.
  _updateRosettaLangs();
}

// Scroll to Messages Across Time and select Golden Record (called from Voyager card)
async function _scrollToGoldenRecord() {
  var manifest = _rosettaManifest || [];
  for (var i = 0; i < manifest.length; i++) {
    if (manifest[i].id === 'golden-record') { _rosettaTextIdx = i; break; }
  }
  _rosettaSelectedAt = Date.now();  // programmatic selection: same nav guard as a pill tap
  await _renderRosettaStone(new Date());
  var el = document.getElementById('almanac-rosetta');
  if (el) el.scrollIntoView({behavior:'smooth',block:'start'});
}

var _LANG_TO_CALENDAR = {
  en:'gregorian', fr:'gregorian', de:'gregorian', es:'gregorian', pt:'gregorian',
  ru:'julian', zh:'chinese', ar:'islamic', hi:'buddhist', he:'hebrew'
};

// Called from setLanguage() in index.html when the global UI language changes
function _onGlobalLanguageChanged(langCode) {
  var cal = _LANG_TO_CALENDAR[langCode] || 'gregorian';
  if (cal !== _almSystem) _almSwitchSystem(cal);
  _rosettaLangs = [langCode];
  if (_almanacOpen) _renderRosettaStone(new Date());
}

// ── Resize handler ──
var _almanacResizeTimer = null;
window.addEventListener('resize', function() {
  if (!_almanacOpen) return;
  clearTimeout(_almanacResizeTimer);
  _almanacResizeTimer = setTimeout(function() {
    _initOrrery();
    var loc = _getLocation();
    // Redraw for the CURRENTLY focused instant, not live now — resizing while
    // parked in the past/future must not snap the moon back to today. No
    // animateMoon: from == to position, so it repaints in place without a glide.
    _initSkyScene(_almFocusInstant(), loc.lat, loc.lon);
    _almClockPaint();   // the 3D view's time chip fits its date to the new width (_almChipFit)
  }, 200);
});
