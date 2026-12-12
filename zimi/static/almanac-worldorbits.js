// ── Almanac: craft in orbit round other worlds ──
// The orbiters of Mars, Mercury, Venus, Vesta and Ceres have no table of their own (the orbit is hours long, the mission years), so each
// is worked out where it is wanted: the world's own place (the ephemeris, or the table that carries Ceres and Vesta) plus a point on the mean
// orbit the mission flew, a Kepler ellipse round the world. A craft joins the probes' table as a track whose `at(jd)` answers in
// heliocentric AU, so its dot, its model, its flight and its card are the probes' own. Outside the dates it flew at a world it is nowhere.
// Loaded with the Sent list (almanac-sent.js); shares the Almanac's global scope; every name here is _aeWorldOrbit*, _aeWo* or AE_WORBIT*.
//
// Each leg: the world, the dates (UTC, from inclusive, to exclusive; null is still there), the closest and farthest height above the world's
// mean radius (km), the inclination, the argument of the periapsis, and the node: a fixed angle in the world's equatorial plane (measured from
// the plane's crossing with the ecliptic), or `ltan`, the local mean solar time of its ascending node: a sun-synchronous orbit keeps it as the
// Sun moves, so the node follows the Sun. Sources and the published orbits are in static/earth/SOURCES.txt (space-tracks section).

var AE_WORBIT_GM = { mercury: 22031.78, venus: 324858.59, mars: 42828.37, ceres: 62.6284, vesta: 17.288 };   // km^3/s^2 (JPL)
var AE_WORBIT_FAR = '2100-01-01';                              // "still there": the table runs to this
var AE_WORBIT = {
  odyssey: { name: 'Mars Odyssey', model: 'odyssey', launch: '2001-04-07', legs: [   // the first mapping orbit; its crossing hour has since drifted later
    { body: 'mars', from: '2001-10-24', to: null, rp: 400, ra: 400, inc: 93.2, ltan: 2 }] },
  mro: { name: 'Mars Reconnaissance Orbiter', model: 'mro', launch: '2005-08-12', legs: [   // the science orbit (aerobraking is not drawn)
    { body: 'mars', from: '2006-03-10', to: null, rp: 255, ra: 320, inc: 92.7, ltan: 3 }] },
  maven: { name: 'MAVEN', model: 'maven', launch: '2013-11-18', legs: [
    { body: 'mars', from: '2014-09-22', to: '2025-12-06', rp: 150, ra: 6200, inc: 75, argp: 0, node: 0 }] },
  messenger: { name: 'MESSENGER', model: 'messenger', launch: '2004-08-03', legs: [   // periapsis at 60 degrees north: sin(60) = sin(inc) sin(argp)
    { body: 'mercury', from: '2011-03-18', to: '2015-04-30', rp: 200, ra: 15193, inc: 82.5, argp: 61, node: 0 }] },
  magellan: { name: 'Magellan', model: 'magellan', launch: '1989-05-04', legs: [
    { body: 'venus', from: '1990-08-10', to: '1994-10-13', rp: 295, ra: 8500, inc: 85.3, argp: 10, node: 0 }] },
  dawn: { name: 'Dawn', model: 'dawn', launch: '2007-09-27', legs: [   // polar, near the terminator, an orbit a phase of the mission
    { body: 'vesta', from: '2011-07-16', to: '2011-09-29', rp: 2700, ra: 2700, inc: 90, ltan: 6 },
    { body: 'vesta', from: '2011-09-29', to: '2011-12-12', rp: 680, ra: 680, inc: 90, ltan: 6 },
    { body: 'vesta', from: '2011-12-12', to: '2012-06-15', rp: 210, ra: 210, inc: 90, ltan: 6 },
    { body: 'vesta', from: '2012-06-15', to: '2012-09-05', rp: 680, ra: 680, inc: 90, ltan: 6 },
    { body: 'ceres', from: '2015-03-06', to: '2015-05-09', rp: 13500, ra: 13500, inc: 90, ltan: 6 },
    { body: 'ceres', from: '2015-05-09', to: '2015-08-17', rp: 4400, ra: 4400, inc: 90, ltan: 6 },
    { body: 'ceres', from: '2015-08-17', to: '2015-12-16', rp: 1470, ra: 1470, inc: 90, ltan: 6 },
    { body: 'ceres', from: '2015-12-16', to: '2016-09-02', rp: 385, ra: 385, inc: 90, ltan: 6 },
    { body: 'ceres', from: '2016-09-02', to: '2018-06-06', rp: 1480, ra: 1480, inc: 90, ltan: 6 },
    { body: 'ceres', from: '2018-06-06', to: null, rp: 35, ra: 4000, inc: 90, argp: 0, node: 0 }] }   // its last orbit, silent since the fuel ran out
};
var AE_WORBIT_KEEP_DAYS = 30;                                   // a row for a craft that is gone takes the clock to this long before its end
var AE_WORBIT_KEPLER_STEPS = 12, AE_WORBIT_KEPLER_EPS = 1e-12;

function _aeWoJd(date) { return Date.parse(date + 'T00:00:00Z') / MS_PER_DAY + JD_UNIX_EPOCH; }
// Its legs with the dates as Julian days, once.
function _aeWoLegs(key) {
  var c = AE_WORBIT[key];
  if (!c.jd) c.jd = c.legs.map(function (l) { return { l: l, jd0: _aeWoJd(l.from), jd1: _aeWoJd(l.to || AE_WORBIT_FAR) }; });
  return c.jd;
}
// The leg flown at jd, or null where it was at none of these worlds.
function _aeWoLegAt(key, jd) {
  var legs = _aeWoLegs(key);
  for (var i = 0; i < legs.length; i++) if (jd >= legs[i].jd0 && jd < legs[i].jd1) return legs[i];
  return null;
}
// The eccentric anomaly for a mean anomaly, Newton's steps from the mean anomaly itself (every orbit here has e under 0.8).
function _aeWoEccentric(M, e) {
  var E = M + e * Math.sin(M);
  for (var i = 0; i < AE_WORBIT_KEPLER_STEPS; i++) {
    var d = (E - e * Math.sin(E) - M) / (1 - e * Math.cos(E));
    E -= d;
    if (Math.abs(d) < AE_WORBIT_KEPLER_EPS) break;
  }
  return E;
}
// Its offset from the world's centre at jd (km), in the ecliptic: the leg's ellipse turned into the world's equator. The reference is the
// equator's crossing with the ecliptic, as the moons' is (_aeUpdatePlanets); `sunAt` is the Sun's direction from the world, for a node that follows it.
function _aeWoOffset(L, b, jd, sunAt) {
  var l = L.l, R = b.km, rp = R + l.rp, ra = R + l.ra, a = (rp + ra) / 2, e = (ra - rp) / (ra + rp);
  var n = Math.sqrt(AE_WORBIT_GM[b.key] / (a * a * a));                       // rad/s
  var E = _aeWoEccentric(((jd - L.jd0) * 86400 * n) % (2 * Math.PI), e);
  var nu = 2 * Math.atan2(Math.sqrt(1 + e) * Math.sin(E / 2), Math.sqrt(1 - e) * Math.cos(E / 2)), r = a * (1 - e * Math.cos(E));
  var pole = _aePlanetFrameEcl(b, jd).z, ax = _aeNorm(_aeCross([0, 0, 1], pole)), ay = _aeCross(pole, ax);
  var node = _aeRad(l.node || 0);
  if (l.ltan !== undefined) node = Math.atan2(_aeDot(sunAt, ay), _aeDot(sunAt, ax)) + _aeRad((l.ltan - 12) * 15);
  var u = _aeRad(l.argp || 0) + nu, i = _aeRad(l.inc);
  var x = r * (Math.cos(node) * Math.cos(u) - Math.sin(node) * Math.sin(u) * Math.cos(i));
  var y = r * (Math.sin(node) * Math.cos(u) + Math.cos(node) * Math.sin(u) * Math.cos(i));
  return _aeAdd(_aeAdd(_aeScale(ax, x), _aeScale(ay, y)), _aeScale(pole, r * Math.sin(u) * Math.sin(i)));
}
// Where it is at jd: the world's heliocentric place (AU) and its offset (AU); null when it was at no world then, or the world's table is not here yet.
function _aeWoAt(key, jd) {
  var L = _aeWoLegAt(key, jd), b = L && _aePlanetBody(L.l.body), h = b && _aeHelioOf(b)(jd);
  if (!h) return null;
  return _aeAdd(h, _aeScale(_aeWoOffset(L, b, jd, _aeNorm(_aeScale(h, -1))), 1 / AU_KM));
}
// Its track, in the probes' table: the launch and each arrival as its events, and `at` answering as the Hermite curves of the others do.
function _aeWoTrack(key) {
  var c = AE_WORBIT[key], legs = _aeWoLegs(key), events = [[_aeWoJd(c.launch), 'launch', '']], last = '';
  legs.forEach(function (L) {
    if (L.l.body !== last) events.push([L.jd0, 'orbit', L.l.body.charAt(0).toUpperCase() + L.l.body.slice(1)]);
    last = L.l.body;
  });
  return { name: c.name, id: key, jd0: legs[0].jd0, jd1: legs[legs.length - 1].jd1, events: events, s: [], at: function (jd) { return _aeWoAt(key, jd); } };
}
// A craft whose cruise to its world is in the table (Horizons, heliocentric): the orbit it flew round a world answers while it flew one, the table
// otherwise, so the road from the Earth to the world is drawn too. Its events are the table's with the arrivals from the legs.
function _aeWoMerge(k, t) {
  var cruise = { jd0: t.jd0, jd1: t.jd1, hold: t.hold, s: t.s }, wo = _aeWoTrack(k);
  t.at = function (jd) { return _aeWoAt(k, jd) || _aeTrackAt(cruise, jd); };
  t.jd1 = wo.jd1;
  t.events = t.events.concat(wo.events.filter(function (e) { return e[1] === 'orbit'; })).sort(function (a, b) { return a[0] - b[0]; });
}
// The craft join the probes' table once it is here (the Sent list asks, and the table's own arrival calls this again).
function _aeWorldOrbitJoin() {
  if (!_aeTracks) { _aeTracksLoad(); return; }
  Object.keys(AE_WORBIT).forEach(function (k) {
    var t = _aeTracks.tracks[k];
    if (t) { if (!t.at) _aeWoMerge(k, t); }   // (the table's own probes were added when it arrived)
    else {
      _aeTracks.tracks[k] = _aeWoTrack(k);
      _aeTracks.probes.push(k);
      if (typeof _aeAddProbe === 'function') _aeAddProbe(k);   // (the view's file of another build lacks it: the craft is then not a target, and Go to still works)
    }
    AE_CRAFT_MODEL[k] = AE_WORBIT[k].model;
  });
  if (_ae) _aeRedraw();
}

// ── The Sent list ──
// A row that names one of these (where.orbit) is a craft to fly to whatever its state says: today's words say where it is if it is at a world today.
function _aeWorldOrbitNow(o, now) {
  var key = o.where.orbit;
  if (!AE_WORBIT[key] || now.word === 'sent_not_yet' || now.word.indexOf('sent_en') === 0) return now;
  var L = _aeWoLegAt(key, Date.now() / MS_PER_DAY + JD_UNIX_EPOCH);
  return { word: L ? 'sent_orbit_' + L.l.body : now.word, sign: L ? 'loop' : now.sign, go: 'craft', craft: key, year: now.year };
}
// Where the clock must stand for the row to have its craft: null if it is there already; 'now' if it is at a world today; else a time inside
// its last leg (a craft that is gone is seen as it was a short while before its end).
function _aeWorldOrbitClock(o, shownJd) {
  var key = o.where.orbit, legs = _aeWoLegs(key);
  if (_aeWoLegAt(key, shownJd)) return null;
  if (_aeWoLegAt(key, Date.now() / MS_PER_DAY + JD_UNIX_EPOCH)) return 'now';
  var L = legs[legs.length - 1];
  return (Math.max(L.jd0, L.jd1 - AE_WORBIT_KEEP_DAYS) - JD_UNIX_EPOCH) * MS_PER_DAY;
}
_aeWorldOrbitJoin();
