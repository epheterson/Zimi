// ── What is under me: the country or the sea, and the nearest town ──
// The UFO, the station's follow and a walk say it beside the bare latitude and longitude (almanac-earth.js _aePlaceUnder asks). It is
// read off places-v1.bin (scripts/build_places.py: Natural Earth's countries and seas on a quarter-degree grid) and the towns of
// landmarks-earth-v1.json. This file and those are fetched the first time a place is asked for, never with the view; until they are
// in, the readout is what it was. The lookup runs at most once a second, and not at all while the craft has stayed within a few km
// of the last one.
var AE_PLACES_URL = _almAsset('/static/earth/places-v1.bin'), AE_PLACES_MAGIC = 'ZPLC';
// The nearest named town is the nearest of every city the landmarks hold (not only the ones a continent's scale labels: standing in a
// small city, the big one two hours away is not "near"); and the Almanac's own place, when it is named and the spot is in it, is said by its name.
var AE_PLACE_TICK_MS = 1000, AE_PLACE_STILL_KM = 5, AE_PLACE_TOWN_KM = 250, AE_PLACE_HOME_KM = 15;
var AE_PLACE_SEA_KINDS = ['ocean', 'sea', 'bay', 'strait'];
var _aePlace = { state: 0, grid: null, w: 0, h: 0, names: null, towns: [], seaNames: {}, regions: null, last: null };
// The grid and its names out of the file: header, JSON names, then run-length rows.
function _aePlaceParse(buf) {
  var dv = new DataView(buf), u8 = new Uint8Array(buf);
  if (String.fromCharCode(u8[0], u8[1], u8[2], u8[3]) !== AE_PLACES_MAGIC) return null;
  var n = dv.getUint32(4, true), head = JSON.parse(new TextDecoder().decode(u8.subarray(8, 8 + n)));
  var w = head.w, h = head.h, grid = new Uint16Array(w * h), o = 8 + n;
  for (var r = 0; r < h; r++) {
    var runs = dv.getUint16(o, true), c = 0;
    o += 2;
    for (var k = 0; k < runs; k++) {
      var len = dv.getUint16(o + 2, true);
      grid.fill(dv.getUint16(o, true), r * w + c, r * w + c + len);
      c += len; o += 4;
    }
  }
  return { w: w, h: h, names: head.names, grid: grid };
}
function _aePlaceLoad() {
  var P = _aePlace;
  if (P.state || typeof fetch !== 'function') return;
  P.state = 1;
  var lang = typeof _uiLangPrimary === 'function' ? _uiLangPrimary() : 'en';
  var get = function (url, kind) { return fetch(url).then(function (r) { if (!r.ok) throw new Error(url); return r[kind](); }); };
  var local = AE_LM_EARTH_LANGS.indexOf(lang) < 0 ? Promise.resolve(null) : get(_almAsset('/static/earth/landmarks-earth-names-' + lang + '-v1.json'), 'json').catch(function () { return null; });
  Promise.all([get(AE_PLACES_URL, 'arrayBuffer'), get(AE_LM_EARTH_URL, 'json').catch(function () { return null; }), local]).then(function (got) {
    var parsed = _aePlaceParse(got[0]);
    if (!parsed) throw new Error('places');
    ((got[1] && got[1].earth) || []).forEach(function (row, i) {
      var name = got[2] && got[2][i] ? got[2][i] : row[0];
      if (row[3] === 'city') P.towns.push([name, row[1], row[2]]);
      else if (row[4] && AE_PLACE_SEA_KINDS.indexOf(row[3]) >= 0) P.seaNames[row[4]] = name;
    });
    P.grid = parsed.grid; P.w = parsed.w; P.h = parsed.h; P.names = parsed.names;
    P.state = 2;
    if (_ae) _aeHudInfoPaint(true);
  }).catch(function () { P.state = 3; });   // (offline files missing: the readout stays as it was, nothing retried)
}
// A country's name in the reader's language (the browser's own region names), the English where it has none.
function _aeCountryName(code, en) {
  if (!code || typeof Intl === 'undefined' || !Intl.DisplayNames) return en;
  var lang = typeof _uiLangPrimary === 'function' ? _uiLangPrimary() : 'en';
  try {
    if (!_aePlace.regions) _aePlace.regions = new Intl.DisplayNames([lang], { type: 'region' });
    return _aePlace.regions.of(code) || en;
  } catch (e) { return en; }
}
function _aePlaceText(p) {
  var P = _aePlace, col = Math.min(P.w - 1, Math.floor((((p.lon + 180) % 360 + 360) % 360) / 360 * P.w)), row = _aeClamp(Math.floor((90 - p.lat) / 180 * P.h), 0, P.h - 1);
  var v = P.grid[row * P.w + col], e = v ? P.names[v - 1] : null;
  var name = !e ? '' : e[0] === 'c' ? _aeCountryName(e[1], e[2]) : (P.seaNames[e[3]] || e[2]);
  var home = _aePlaceHome(p);
  if (home) return [name, home].filter(Boolean).join(AH_DOT);
  var best = null, bestKm = AE_PLACE_TOWN_KM;
  for (var i = 0; i < P.towns.length; i++) {
    var t = P.towns[i];
    if (Math.abs(t[1] - p.lat) > AE_PLACE_TOWN_KM / _aeRad(AE_EARTH_RADIUS_KM)) continue;   // (a degree of latitude is the same everywhere: most of the list is passed here)
    var km = _aePlaceKm(p, { lat: t[1], lon: t[2] });
    if (km < bestKm) { bestKm = km; best = t; }
  }
  return [name, best ? _aeT('alm_earth_place_near', { town: best[0] }) : ''].filter(Boolean).join(AH_DOT);
}
// The Almanac's own place's name (its first part, "Salamanca" of "Salamanca, Spain") when the spot is within it, else ''.
function _aePlaceHome(p) {
  var loc = typeof _getLocation === 'function' ? _getLocation() : null, name = loc && loc.stored && loc.name ? loc.name.split(',')[0].trim() : '';
  return name && _aePlaceKm(p, loc) < AE_PLACE_HOME_KM ? name : '';
}
// The place's words at a latitude and longitude ('' until the files are in, or where nothing is named). `tag` is the mode asking: a
// change of mode reads at once, within a mode the last reading stands for a second, or for as long as the craft has not moved.
function _aePlaceRead(p, tag, now) {
  var P = _aePlace, l = P.last;
  if (!P.state) _aePlaceLoad();
  if (P.state !== 2 || !p || !isFinite(p.lat) || !isFinite(p.lon)) return '';
  if (l && l.tag === tag && (now - l.at < AE_PLACE_TICK_MS || _aePlaceKm(p, l.p) < AE_PLACE_STILL_KM)) return l.text;
  P.last = { tag: tag, at: now, p: { lat: p.lat, lon: p.lon }, text: _aePlaceText(p) };
  return P.last.text;
}
