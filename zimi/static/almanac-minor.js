// ── Almanac: minor bodies of the 3D view ──
// Moons and dwarf planets added to AE_PLANETS (almanac-earth.js) from here, so the view's own file stays within its size
// budget. Loaded on its own, the first time the view looks at the planets or the Go to sheet or the Constants are opened (the
// first thing a cold open of the globe does not do): it adds the bodies to the scene as it lands. Every body here is placed by data
// that scripts/build_minor_bodies.py fetched once (JPL Horizons, JPL Small-Body Database) and wrote into AMN_FIT below;
// nothing is asked of the network when the view runs.
//
// Moons: a mean circular orbit in the planet's equator, fitted as the big moons' are (scripts/fit_moon_orbits.py), or
// for the two whose orbit a circle cannot hold (Phoebe, tilted and backwards; Nereid, e = 0.75) mean Keplerian elements
// with a steady drift of the node and periapsis, fitted to Horizons over 1990-2060 (the worst miss is in AMN_FIT).
// Dwarf planets: JPL's osculating elements at the epoch the database states, two-body motion from there, drawn through the
// same elements path the planets use (_PLANETS in almanac-orrery.js). Sizes, masses and spins are published values, each
// with its source in `src` and `sizeSrc` (the Almanac's Constants list them).
// Maps: none of these has a public-domain global map in the view yet, so each is a plain shaded sphere of its colour
// (neutral greys scaled by the published geometric albedo; a tint only where the spectrum is red: Amalthea, Makemake, Sedna).

var AMN_G = 6.6743e-20;                 // km^3 kg^-1 s^-2 (CODATA 2018), to turn JPL's GM values into masses
var AMN_ECL_NORTH = [270, 66.5607];     // the ecliptic's north pole (RA, Dec J2000): none of the dwarfs' poles is measured, so they are drawn upright to it
var AMN_FLAT_PX = 2;                    // the plain texture a map-less body is drawn from (one colour)
var AMN_SRC_SAT = 'JPL SSD planetary satellite physical parameters (GM, mean radius)';
var AMN_SRC_WORKED = 'worked out from GM and radius';
var AMN_SRC_ELEMENTS = 'JPL Small-Body Database, osculating elements';
var AMN_SRC_COLOUR = 'Zimi (grey scaled by published albedo)';

/* AMN_FIT_BEGIN */
var AMN_FIT = {
 "circles": {
  "amalthea": [
   181352,
   73.982,
   722.631721,
   0.4
  ],
  "ariel": [
   190929,
   341.938,
   -142.835648,
   0.3
  ],
  "deimos": [
   23458,
   216.017,
   285.161881,
   0.4
  ],
  "hydra": [
   64738,
   250.077,
   9.423585,
   2.5
  ],
  "hyperion": [
   1489180,
   249.042,
   16.919967,
   24.0
  ],
  "miranda": [
   129848,
   216.271,
   -254.690655,
   1.8
  ],
  "nix": [
   48711,
   109.209,
   14.484171,
   2.7
  ],
  "oberon": [
   583450,
   192.492,
   -26.739482,
   0.4
  ],
  "proteus": [
   117647,
   249.591,
   320.765635,
   0.1
  ],
  "titania": [
   436282,
   263.49,
   -41.351415,
   0.3
  ],
  "umbriel": [
   265983,
   293.804,
   -86.868873,
   0.5
  ]
 },
 "dwarfs": {
  "eris": {
   "a": 67.9339469,
   "e": 0.4382385,
   "epoch": 2461200.5,
   "i": 43.9258279,
   "ma": 211.7744343,
   "n": 0.001760248,
   "om": 36.0047704,
   "w": 150.7949236
  },
  "haumea": {
   "a": 43.0602902,
   "e": 0.194443,
   "epoch": 2461200.5,
   "i": 28.2084739,
   "ma": 223.2104119,
   "n": 0.003488098,
   "om": 121.7860561,
   "w": 240.6905473
  },
  "makemake": {
   "a": 45.5709332,
   "e": 0.158889,
   "epoch": 2461200.5,
   "i": 29.027856,
   "ma": 169.9379962,
   "n": 0.00320385,
   "om": 79.2948338,
   "w": 297.0922733
  },
  "sedna": {
   "a": 543.7195289,
   "e": 0.8598825,
   "epoch": 2461200.5,
   "i": 11.9252758,
   "ma": 358.5956944,
   "n": 7.7739e-05,
   "om": 144.5061663,
   "w": 311.0987726
  }
 },
 "kepler": {
  "nereid": {
   "a": 5513779,
   "dom": -9.483e-05,
   "dw": 7.706e-05,
   "e": 0.7498,
   "i": 5.0635,
   "m0": 216.0559,
   "miss_deg": 10.8,
   "miss_km": 283729,
   "n": 0.9996952,
   "om": 319.7115,
   "w": 296.7095
  },
  "phoebe": {
   "a": 12944323,
   "dom": 0.00087768,
   "dw": 0.00160573,
   "e": 0.1637,
   "i": 172.9783,
   "m0": 52.8334,
   "miss_deg": 2.6,
   "miss_km": 497212,
   "n": 0.6534566,
   "om": 262.6721,
   "w": 358.92
  }
 }
};
/* AMN_FIT_END */

// The moons: [key, planet, the row it stands after in the Go to list, mean radius km, colour, GM km^3/s^2 (null: not known well enough), discoverer, year].
var AMN_MOONS = [
  ['deimos', 'mars', 'phobos', 6.2, [0.5, 0.45, 0.4], 0.0000962, 'Asaph Hall', 1877],
  ['amalthea', 'jupiter', 'callisto', 83.5, [0.62, 0.33, 0.22], 0.16456, 'E. E. Barnard', 1892],
  ['hyperion', 'saturn', 'iapetus', 135, [0.66, 0.6, 0.52], 0.37049, 'William Bond, George Bond, William Lassell', 1848],
  ['phoebe', 'saturn', 'hyperion', 106.5, [0.3, 0.3, 0.3], 0.55479, 'William Pickering', 1899],
  ['miranda', 'uranus', 'phoebe', 235.8, [0.66, 0.67, 0.68], 4.3, 'Gerard Kuiper', 1948],
  ['ariel', 'uranus', 'miranda', 578.9, [0.72, 0.72, 0.72], 83.5, 'William Lassell', 1851],
  ['umbriel', 'uranus', 'ariel', 584.7, [0.4, 0.4, 0.4], 85.1, 'William Lassell', 1851],
  ['titania', 'uranus', 'umbriel', 788.9, [0.63, 0.6, 0.58], 226.9, 'William Herschel', 1787],
  ['oberon', 'uranus', 'titania', 761.4, [0.55, 0.51, 0.48], 205.3, 'William Herschel', 1787],
  ['proteus', 'neptune', 'triton', 208, [0.38, 0.38, 0.38], null, 'Voyager 2 imaging team (Stephen Synnott)', 1989],
  ['nereid', 'neptune', 'proteus', 170, [0.62, 0.62, 0.64], null, 'Gerard Kuiper', 1949],
  ['nix', 'pluto', 'charon', 18, [0.62, 0.6, 0.58], 0.0015, 'Hubble Pluto Companion Search Team', 2005],
  ['hydra', 'pluto', 'nix', 18.5, [0.8, 0.8, 0.8], 0.002, 'Hubble Pluto Companion Search Team', 2005]
];
// The dwarf planets, after Vesta in the list. rot: the spin period in hours; its pole is not measured (see AMN_ECL_NORTH).
// Haumea is a stretched ellipsoid: `axes` are its three semi-axes as shares of the longest (km is the longest).
var AMN_DWARFS = [
  { key: 'eris', eph: 'Eris', km: 1163, color: [0.9, 0.9, 0.87], hex: '#e6e6de', rot: 25.9, rotSrc: 'Roe et al. 2008 (uncertain by about 30 %)',
    sizeSrc: 'Sicardy et al. 2011 (occultation: 2,326 km across)', mass: 1.6466e22, massSrc: 'Holler et al. 2021 (from Dysnomia\'s orbit)',
    found: ['Mike Brown, Chad Trujillo, David Rabinowitz', 2005] },
  { key: 'haumea', eph: 'Haumea', km: 1161, axes: [1, 852 / 1161, 513 / 1161], color: [0.86, 0.86, 0.9], hex: '#dcdce6', rot: 3.9154, rotSrc: 'Lellouch et al. 2010',
    sizeSrc: 'Ortiz et al. 2017 (occultation: semi-axes 1,161 × 852 × 513 km; the longest is the radius)', mass: 4.006e21, massSrc: 'Ragozzine & Brown 2009 (from its moons\' orbits)',
    found: ['Mike Brown, José Luis Ortiz and their teams', 2004] },
  { key: 'makemake', eph: 'Makemake', km: 715, color: [0.74, 0.55, 0.45], hex: '#bd8c73', rot: 22.83, rotSrc: 'Hromakina et al. 2019',
    sizeSrc: 'Ortiz et al. 2012 (occultation: about 1,430 km across)', mass: 3.1e21, massSrc: 'Parker et al. 2016 (from its moon\'s orbit)',
    found: ['Mike Brown, Chad Trujillo, David Rabinowitz', 2005] },
  { key: 'sedna', eph: 'Sedna', km: 498, color: [0.62, 0.28, 0.2], hex: '#9e4733', rot: 10.27, rotSrc: 'Gaudi et al. 2005 (uncertain)',
    sizeSrc: 'Pál et al. 2012 (thermal: about 995 km across, ±80)', mass: null,
    found: ['Mike Brown, Chad Trujillo, David Rabinowitz', 2003] }
];
var AMN_KEYS = [];

// A number to three significant figures, as the fact sheets give them.
function _amnSig(x) { return +x.toPrecision(3); }
// A body's fact-sheet entry (almanac-earth.js AE_BODY_FACTS) from its mass (kg) and mean radius (km): surface gravity and escape speed worked out.
function _amnFacts(key, km, kg, found, src, extra) {
  var f = { found: { by: found[0], year: found[1] }, src: src, minor: true };
  if (kg) {
    f.mass = _amnSig(kg);
    if (!extra || !extra.noSurface) {
      var gm = kg * AMN_G;   // km^3/s^2
      f.gravity = _amnSig(gm / (km * km) * 1000);
      f.escape = _amnSig(Math.sqrt(2 * gm / km));
    }
  }
  AE_BODY_FACTS[key] = f;
}
// The mean Keplerian elements of AMN_FIT.kepler as a place: the planet-centred offset (km, J2000 ecliptic) at jd.
function _amnKepler(el) {
  var D = Math.PI / 180, ci = Math.cos(el.i * D), si = Math.sin(el.i * D), b = Math.sqrt(1 - el.e * el.e);
  return function (jd) {
    var t = jd - JD_J2000, om = (el.om + el.dom * t) * D, w = (el.w + el.dw * t) * D;
    var E = _solveKepler(((el.m0 + el.n * t) % 360 * D + 2 * Math.PI) % (2 * Math.PI), el.e);
    var xp = el.a * (Math.cos(E) - el.e), yp = el.a * b * Math.sin(E);
    var cw = Math.cos(w), sw = Math.sin(w), co = Math.cos(om), so = Math.sin(om);
    return [(cw * co - sw * so * ci) * xp + (-sw * co - cw * so * ci) * yp,
      (cw * so + sw * co * ci) * xp + (-sw * so + cw * co * ci) * yp,
      sw * si * xp + cw * si * yp];
  };
}
// A dwarf's JPL elements as the orrery's row (almanac-orrery.js _PLANETS): the mean longitude carried from the epoch to J2000, no drift.
function _amnOrreryRow(el, hex) {
  return { a: el.a, e: el.e, I: el.i, L: el.ma + el.n * (JD_J2000 - el.epoch) + el.w + el.om, LP: el.w + el.om, N: el.om,
    da: 0, de: 0, dI: 0, dL: el.n * JULIAN_CENTURY, dLP: 0, dN: 0, color: hex, glow: hex, vr: 0.004 };
}
function _amnPlace(row, after) {
  var at = -1;
  AE_PLANETS.forEach(function (b, i) { if (b.key === after) at = i; });
  if (at < 0) AE_PLANETS.push(row); else AE_PLANETS.splice(at + 1, 0, row);
  AMN_KEYS.push(row.key);
}
// The rows go into AE_PLANETS, so the Go to list, the orbits, the sheets and the Constants read them as they read the rest. Once.
function _amnInstall() {
  if (AMN_KEYS.length) return;
  AMN_MOONS.forEach(function (m) {
    var key = m[0], kp = AMN_FIT.kepler[key], c = AMN_FIT.circles[key];
    var row = { key: key, parent: m[1], km: m[3], color: m[4], amn: true, orbit: kp ? [kp.a, 0, kp.n] : c.slice(0, 3), miss: kp ? kp.miss_deg : c[3] };
    if (kp) { row.at = _amnKepler(kp); row.kep = kp; }
    _amnPlace(row, m[2]);
    _amnFacts(key, m[3], m[5] && m[5] / AMN_G, [m[6], m[7]], AMN_SRC_SAT);
  });
  var after = 'vesta';
  AMN_DWARFS.forEach(function (d) {
    var el = AMN_FIT.dwarfs[d.key];
    _PLANETS[d.eph] = _amnOrreryRow(el, d.hex);
    _amnPlace({ key: d.key, eph: d.eph, track: 'kepler', amn: true, km: d.km, color: d.color, axes: d.axes, kep: el, rotSrc: d.rotSrc, sizeSrc: d.sizeSrc, poleAssumed: true,
      pole: [AMN_ECL_NORTH[0], AMN_ECL_NORTH[1], 0, 360 * 24 / d.rot] }, after);
    after = d.key;
    _amnFacts(d.key, d.km, d.mass, d.found, d.massSrc, d.axes && { noSurface: true });
  });
  if (typeof AE_REF_ORDER !== 'undefined') AMN_KEYS.forEach(function (k) { if (AE_REF_ORDER.indexOf(k) < 0) AE_REF_ORDER.push(k); });
}
// A view that is already up gets the bodies as they land: known, in the scene, marked and in the Go to list.
function _amnJoinView() {
  _aeKnowPlanets();
  var S = _ae && _ae.gl, ringMap = { value: null };
  AE_PLANETS.forEach(function (b) {
    if (!b.amn || !S || !S.planets || S.planets[b.key]) return;
    _aeBuildPlanet(S, b, ringMap);
    AE_MARKED.forEach(function (m) { if (m.body === b.key) _aeAddMark(m); });
  });
  if (_ae && _ae.dirty !== undefined) _aeRedraw();
  _aeGoRender();
}

// ── What the view's own code asks of these bodies, answered here ──
// A dwarf on its elements has no table: its place is the orrery's (almanac-orrery.js), the way a planet's is.
var _amnTrackedBase = _aeTracked;
_aeTracked = function (b, jd) { return b.track === 'kepler' ? _ephBodyJ2000(b.eph, jd) : _amnTrackedBase(b, jd); };
// A moon on its own orbit (b.at) has no circle to draw.
var _amnMoonOrbitBase = _aeDrawMoonOrbit;
_aeDrawMoonOrbit = function (p, b, centre, ax, ay, r, toScene) {
  if (b.at) { p.orbit.visible = false; return; }
  _amnMoonOrbitBase(p, b, centre, ax, ay, r, toScene);
};
// A name in the person's language (alm_planet_<key>); the big moons' own names stay as the view has them.
var _amnBodyNameBase = _aeBodyName;
_aeBodyName = function (b) { return b.amn && b.parent ? _tp(b.key.charAt(0).toUpperCase() + b.key.slice(1)) : _amnBodyNameBase(b); };
// A body with no map is one plain colour: its texture is a tiny canvas of that colour, so nothing is asked for that does not exist.
var _amnMapUrlBase = _aePlanetMapUrl;
_aePlanetMapUrl = function (b) {
  if (!b.amn || b.map) return _amnMapUrlBase(b);
  if (!b.flatUrl) {
    var cv = document.createElement('canvas');
    cv.width = cv.height = AMN_FLAT_PX;
    var g = cv.getContext('2d');
    g.fillStyle = 'rgb(' + b.color.map(function (v) { return Math.round(v * 255); }).join(',') + ')';
    g.fillRect(0, 0, AMN_FLAT_PX, AMN_FLAT_PX);
    b.flatUrl = cv.toDataURL();
  }
  return b.flatUrl;
};
// In the Go to sheet a body with no disc in the sprite sheet is a shaded ball of its colour (the sheet's first cell is the Sun's).
var _amnGoDiscBase = _aeGoDisc;
_aeGoDisc = function (body) {
  var html = _amnGoDiscBase(body), b = _aePlanetBody(body);
  return b && b.amn ? html.replace('style="', 'style="background-image:var(--g);background-size:100% 100%;') : html;
};
// Haumea's shape: its mesh is a sphere of the longest semi-axis, squeezed along the other two once the view has placed it.
var _amnUpdatePlanetsBase = _aeUpdatePlanets;
_aeUpdatePlanets = function (sc) {
  _amnUpdatePlanetsBase(sc);
  var S = _ae && _ae.gl;
  if (!S || !S.planets) return;
  AE_PLANETS.forEach(function (b) {
    var p = b.axes && S.planets[b.key];
    if (!p) return;
    var e = p.mesh.matrix.elements;
    for (var k = 0; k < 3; k++) { e[k] *= b.axes[0]; e[4 + k] *= b.axes[1]; e[8 + k] *= b.axes[2]; }
  });
};

_amnInstall();
_amnJoinView();

// The small bodies (the point clouds and the comets) are a lazy file of their own, brought in with these.
var AMN_SMALL_JS = _almAsset('/static/almanac-small.js');
if (document.createElement) _aeLoadJs(AMN_SMALL_JS);
