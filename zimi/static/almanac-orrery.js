// ── Almanac: solar-system orrery ──
// Split out of almanac.js, which had grown past 5,900 lines.
// Keplerian planet positions, the canvas orrery, its speed/date controls and the rocket transits.
// Loaded before almanac.js; all almanac scripts share one global scope.

var _almanacOrreryRAF = null;
var _almanacLoopsHeld = false;   // the Almanac's loops are stopped by _cancelAllRAF (the Earth view, the phone's Look, a hidden tab) until _resumeAllRAF

// Planet visual radius is now a fraction of canvas width — much bigger, Apple Watch style
var _PLANETS = {
  Mercury: { a: 0.38710, e: 0.20563, I: 7.005, L: 252.251, LP: 77.457, N: 48.331, da: 0, de: 0.00002, dI: -0.0060, dL: 149472.674, dLP: 0.160, dN: -0.125, color: '#b0a090', glow: '#c4b8a8', vr: 0.008 },
  Venus:   { a: 0.72333, e: 0.00677, I: 3.395, L: 181.980, LP: 131.564, N: 76.680, da: 0, de: -0.00005, dI: -0.0008, dL: 58517.816, dLP: 0.013, dN: -0.278, color: '#e8c87a', glow: '#f0d890', vr: 0.014 },
  Earth:   { a: 1.00000, e: 0.01671, I: 0.000, L: 100.464, LP: 102.937, N: 0, da: 0, de: -0.00004, dI: -0.0131, dL: 35999.373, dLP: 0.323, dN: 0, color: '#4a90d9', glow: '#6ab0ff', vr: 0.015 },
  Mars:    { a: 1.52368, e: 0.09340, I: 1.850, L: 355.453, LP: 336.060, N: 49.558, da: 0, de: 0.00008, dI: -0.0013, dL: 19140.300, dLP: 0.444, dN: -0.293, color: '#c46040', glow: '#e07050', vr: 0.011 },
  Jupiter: { a: 5.20260, e: 0.04849, I: 1.303, L: 34.351, LP: 14.331, N: 100.464, da: -0.00002, de: 0.00018, dI: -0.0055, dL: 3034.906, dLP: 0.215, dN: 0.177, color: '#c49868', glow: '#e0b888', vr: 0.032, mb: -0.00012452, mc: 0.06064060, ms: -0.35635438, mf: 38.35125 },
  Saturn:  { a: 9.55491, e: 0.05551, I: 2.489, L: 50.077, LP: 93.057, N: 113.665, da: -0.00003, de: -0.00035, dI: 0.0033, dL: 1222.114, dLP: 0.752, dN: -0.250, color: '#d4b878', glow: '#f0da98', vr: 0.026, rings: true, mb: 0.00025899, mc: -0.13434469, ms: 0.87320147, mf: 38.35125 },
  Uranus:  { a: 19.1884, e: 0.04638, I: 0.773, L: 314.055, LP: 173.005, N: 74.006, da: -0.00002, de: -0.00002, dI: -0.0023, dL: 428.467, dLP: 0.009, dN: 0.074, color: '#78c8c8', glow: '#a0e8e8', vr: 0.018, mb: 0.00058331, mc: -0.97731848, ms: 0.17689245, mf: 7.67025 },
  Neptune: { a: 30.0699, e: 0.00895, I: 1.770, L: 304.223, LP: 46.682, N: 131.784, da: 0.00003, de: 0.00001, dI: 0.0001, dL: 218.460, dLP: 0.010, dN: -0.005, color: '#3868c8', glow: '#5888f0', vr: 0.016, mb: -0.00041348, mc: 0.68346318, ms: -0.10162547, mf: 7.67025 },
};

// The Sun's limb darkening, shared by every Sun the Almanac draws (the live
// sky's disc, the 3D view's photosphere): its brightness at mu, the cosine of
// the angle from the disc's centre, as a share of the centre's, in red, green
// and blue, I(mu) = a0 + a1 mu + ... + a5 mu^5. Fifth-order fits to the
// measured centre-to-limb variation near 650, 550 and 450 nm (after Neckel
// and Labs 1994, Solar Physics 153, 91): each is 1 at the centre; at the limb
// red keeps 35% and blue 15%, which is why the edge of the Sun is darker and
// warmer.
var SUN_LIMB_POLY = [
  [0.34685, 1.37539, -2.04425, 2.70493, -1.94290, 0.55999],
  [0.26073, 1.27428, -1.30352, 1.47085, -0.96618, 0.26384],
  [0.15248, 1.38517, -1.49615, 1.99886, -1.48155, 0.44119]
];
function _sunLimb(mu) {
  return SUN_LIMB_POLY.map(function (a) {
    var v = 0;
    for (var k = a.length - 1; k >= 0; k--) v = a[k] + mu * v;
    return v;
  });
}

var _ORRERY_MAX_ECC = 0.99;
// A planet's elements at T (Julian centuries from J2000; JPL's approximate
// Keplerian elements, J2000 ecliptic and equinox) and its place in its own
// orbit plane: xp toward perihelion, yp a quarter turn on, the way it moves.
function _planetOrbit(name, T) {
  var p = _PLANETS[name];
  var a = p.a + p.da * T;
  // The element rates are linear fits for a few thousand years. Hundreds of
  // millennia out they carry e past 1, sqrt(1 - e*e) turns NaN and the canvas
  // throws; an orbit is an ellipse only for 0 <= e < 1, so hold it there.
  var e = Math.min(Math.max(p.e + p.de * T, 0), _ORRERY_MAX_ECC);
  var L = (p.L + p.dL * T) % 360;
  var LP = (p.LP + p.dLP * T) % 360;
  var M = L - LP;
  // Jupiter to Neptune pull on each other; JPL's Table 2b terms put that into
  // the mean anomaly (b T^2 + c cos fT + s sin fT, degrees).
  if (p.mf) M += p.mb * T * T + p.mc * Math.cos(p.mf * T * DEG_TO_RAD) + p.ms * Math.sin(p.mf * T * DEG_TO_RAD);
  M = (M % 360 + 360) % 360;
  var E = _solveKepler(M * DEG_TO_RAD, e);
  return {
    xp: a * (Math.cos(E) - e), yp: a * Math.sqrt(1 - e * e) * Math.sin(E),
    a: a, e: e, LP: LP, N: p.N + p.dN * T, I: p.I + p.dI * T
  };
}

// The orrery's flat solar system: the orbit turned to its perihelion in the
// ecliptic plane (the drawing has no up or down).
function _planetPosition(name, T) {
  var o = _planetOrbit(name, T);
  var LPrad = o.LP * DEG_TO_RAD;
  var x = o.xp * Math.cos(LPrad) - o.yp * Math.sin(LPrad);
  var y = o.xp * Math.sin(LPrad) + o.yp * Math.cos(LPrad);
  return { x: x, y: y, r: Math.sqrt(x * x + y * y) };
}

// A body from the Sun in three dimensions (AU, J2000 ecliptic): where every view draws it (the sky, the orrery, the 3D view).
// VSOP87D once its coefficients are here (almanac-3dmath.js, loaded with the ephemeris when the page goes quiet:
// almanac-3dmath.js _ephHelioPrecise); until then, and for a dwarf, the private fallback below. The Almanac's first paint never
// waits for the coefficients and never needs them.
function _planetHelio3D(name, T) {
  var h = typeof _ephHelioPrecise === 'function' ? _ephHelioPrecise(name, JD_J2000_ORR + T * DAYS_PER_CENTURY_ORR) : null;
  return h ? { x: h[0], y: h[1], z: h[2] } : _planetHelio3DKeplerFallback(name, T);
}
// The fallback: the orbit from its elements, node and inclination too (Venus stands up to 8 degrees off the ecliptic seen from
// here). JPL, "Keplerian Elements for Approximate Positions of the Major Planets" (Standish), eq. 8. Arcminutes off (Mars 49,500 km
// at Perseverance's arrival); private to _planetHelio3D and the ephemeris's dwarfs.
function _planetHelio3DKeplerFallback(name, T) {
  var o = _planetOrbit(name, T);
  return _orbitToEcliptic(o, o.xp, o.yp);
}
// A point (xp, yp) of an orbit's own plane, as o (a _planetOrbit) turns it into the J2000 ecliptic, AU.
function _orbitToEcliptic(o, xp, yp) {
  var w = (o.LP - o.N) * DEG_TO_RAD, N = o.N * DEG_TO_RAD, I = o.I * DEG_TO_RAD;
  var cw = Math.cos(w), sw = Math.sin(w), cN = Math.cos(N), sN = Math.sin(N), cI = Math.cos(I), sI = Math.sin(I);
  return {
    x: (cw * cN - sw * sN * cI) * xp + (-sw * cN - cw * sN * cI) * yp,
    y: (cw * sN + sw * cN * cI) * xp + (-sw * sN + cw * cN * cI) * yp,
    z: sw * sI * xp + cw * sI * yp
  };
}

// ── Light and relativity: the numbers behind the hover delay, the ride and the twins ──
// Both defining constants are exact (the metre since 1983; the AU by IAU 2012 B2).
// Literals, not MS_PER_DAY: this file is evaluated before almanac.js defines it.
var SPEED_OF_LIGHT_M_S = 299792458;
var SPEED_OF_LIGHT_KM_S = SPEED_OF_LIGHT_M_S / 1000;
var AU_M = 149597870700;
var AU_KM = AU_M / 1000;
var LIGHT_SECONDS_PER_AU = AU_M / SPEED_OF_LIGHT_M_S; // ~499.005 s, sunlight's trip at 1 AU
var SECONDS_PER_MINUTE = 60;
var SECONDS_PER_HOUR = 3600;
var SECONDS_PER_DAY = 86400;
var SECONDS_PER_JULIAN_YEAR = 365.25 * SECONDS_PER_DAY;

// One-way light (radio) travel time across a distance in AU.
function _lightDelaySeconds(au) { return au * LIGHT_SECONDS_PER_AU; }

// Lorentz factor gamma = 1 / sqrt(1 - beta^2), beta = v / c.
function _lorentzFactor(beta) { return 1 / Math.sqrt(1 - beta * beta); }

// How much less time a clock moving at beta records than one at rest over
// `sec` of rest-frame time: sec * (1 - 1/gamma), written as
// sec * beta^2 / (1 + sqrt(1 - beta^2)) so a real rocket's ~1e-9 difference
// survives instead of vanishing into 1 - 0.999999999.
function _timeDilationLag(sec, beta) {
  return sec * beta * beta / (1 + Math.sqrt(1 - beta * beta));
}

// The moving clock's own reading (proper time) over `sec` of rest-frame time.
function _properTime(sec, beta) { return sec - _timeDilationLag(sec, beta); }

// A ship that burns at constant proper acceleration `a` (m/s^2) from rest, the
// relativistic rocket: after covering x metres its gamma is 1 + a x / c^2, the
// Earth-frame time is (c / a) sqrt(gamma^2 - 1) and the ship's own clock reads
// (c / a) acosh(gamma). Nothing here assumes a cruise speed: the speed is what
// the burn has built up so far.
var STANDARD_GRAVITY_M_S2 = 9.80665;
var LIGHT_YEAR_M = SPEED_OF_LIGHT_M_S * SECONDS_PER_JULIAN_YEAR;
function _rocketBurn(x, a) {
  var g = 1 + a * x / (SPEED_OF_LIGHT_M_S * SPEED_OF_LIGHT_M_S), k = SPEED_OF_LIGHT_M_S / a;
  return { gamma: g, earth: k * Math.sqrt(g * g - 1), ship: k * Math.acosh(g) };
}

// A one-way trip of `distM` metres that speeds up at `a` to the halfway point
// and slows down at `a` the rest of the way, at the share `frac` of the
// distance: both clocks so far, the gamma and beta there, and the trip's
// totals and peak gamma (at the halfway point).
function _rocketTripAt(distM, a, frac) {
  var half = _rocketBurn(distM / 2, a), x = frac * distM;
  var total = { earth: 2 * half.earth, ship: 2 * half.ship };
  var out = {
    earthTotal: total.earth, shipTotal: total.ship, peakGamma: half.gamma,
    earth: 0, ship: 0, gamma: 1, beta: 0
  };
  if (x <= distM / 2) {
    var up = _rocketBurn(x, a);
    out.earth = up.earth; out.ship = up.ship; out.gamma = up.gamma;
  } else {
    var down = _rocketBurn(distM - x, a);
    out.earth = total.earth - down.earth; out.ship = total.ship - down.ship; out.gamma = down.gamma;
  }
  out.beta = Math.sqrt(1 - 1 / (out.gamma * out.gamma));
  return out;
}

// Heliocentric ecliptic position (AU) of a body at a sim instant; the Sun is the origin.
function _orreryBodyAU(name, simMs) {
  if (name === 'Sun') return { x: 0, y: 0, r: 0 };
  return _planetPosition(name, _jdToJulianCentury(_dateToJD(simMs)));
}

function _auBetween(a, b) {
  var dx = a.x - b.x, dy = a.y - b.y;
  return Math.sqrt(dx * dx + dy * dy);
}

// Distance from Earth (AU) to a body, from the orrery's own positions.
function _orreryDistanceFromEarthAU(name, simMs) {
  return _auBetween(_orreryBodyAU(name, simMs), _orreryBodyAU('Earth', simMs));
}

// ── Localized readouts ──
// Units come from Intl in the reader's language ("12 min 40 sec", "12 мин 40 с",
// "12分钟40秒"), so no unit strings to translate. Formatters are cached: the
// ride rewrites its readout every frame, the Earth view (almanac-earth.js)
// its readouts ten times a second, and each Intl formatter is costly.
var _orrFmtCache = {};
function _orrLang() { return (typeof _currentLang !== 'undefined' && _currentLang) ? _currentLang : 'en'; }
// The formatter for a shape in the reader's language, built by build(lang)
// the first time it is asked for.
function _orrFormatter(shape, build) {
  var key = _orrLang() + '|' + shape;
  return _orrFmtCache[key] || (_orrFmtCache[key] = build(_orrLang()));
}
function _orrNum(n, unit, fracDigits) {
  var d = fracDigits || 0;
  return _orrFormatter('n|' + (unit || '') + '|' + d, function (lang) {
    var opts = { minimumFractionDigits: d, maximumFractionDigits: d };
    if (unit) { opts.style = 'unit'; opts.unit = unit; opts.unitDisplay = 'short'; }
    try { return new Intl.NumberFormat(lang, opts); }
    catch (e) { return { format: function (x) { return x.toFixed(d) + (unit ? ' ' + unit : ''); } }; }
  }).format(n);
}

// Two whole units, the larger first ("12 min 40 sec", "3 hr 5 min"); the
// smaller is dropped when it is zero.
function _orrTwoUnits(sec, big, bigUnit, small, smallUnit) {
  var total = Math.round(sec / small);
  var per = big / small;
  var a = Math.floor(total / per), b = total % per;
  return _orrNum(a, bigUnit) + (b ? ' ' + _orrNum(b, smallUnit) : '');
}

// Below a second, the unit that keeps the number readable: a real rocket's
// twin lag is tens of milliseconds, and it starts at zero.
var _ORR_SUBSECOND_UNITS = [[1e-3, 'millisecond'], [1e-6, 'microsecond'], [1e-9, 'nanosecond']];
var _ORR_ONE_DECIMAL_BELOW = 10; // "8.3 sec" but "40 sec"
var _ORR_DAYS_WITH_HOURS = 10;   // "3 days 4 hr" but "259 days"

// A span of seconds, from nanoseconds to years, in the reader's language.
function _orrFmtSpan(sec) {
  // Round to the shown step first, so 59.6 s reads "1 min", not "60 sec".
  sec = _orrSpanRound(Math.max(0, sec || 0));
  if (sec >= SECONDS_PER_JULIAN_YEAR) return _orrNum(sec / SECONDS_PER_JULIAN_YEAR, 'year', 1);
  if (sec >= SECONDS_PER_DAY * _ORR_DAYS_WITH_HOURS) return _orrNum(Math.round(sec / SECONDS_PER_DAY), 'day');
  if (sec >= SECONDS_PER_DAY) return _orrTwoUnits(sec, SECONDS_PER_DAY, 'day', SECONDS_PER_HOUR, 'hour');
  if (sec >= SECONDS_PER_HOUR) return _orrTwoUnits(sec, SECONDS_PER_HOUR, 'hour', SECONDS_PER_MINUTE, 'minute');
  if (sec >= SECONDS_PER_MINUTE) return _orrTwoUnits(sec, SECONDS_PER_MINUTE, 'minute', 1, 'second');
  if (sec >= 1) return _orrNum(sec, 'second', sec < _ORR_ONE_DECIMAL_BELOW ? 1 : 0);
  for (var i = 0; i < _ORR_SUBSECOND_UNITS.length; i++) {
    var v = sec / _ORR_SUBSECOND_UNITS[i][0];
    if (v >= 1) return _orrNum(v, _ORR_SUBSECOND_UNITS[i][1], v < _ORR_ONE_DECIMAL_BELOW ? 1 : 0);
  }
  return _orrNum(0, 'second');
}

// The smallest step _orrFmtSpan shows for a span (0 below a second, where the
// unit changes instead), so two readouts can be subtracted as displayed.
function _orrSpanStep(sec) {
  if (sec >= SECONDS_PER_JULIAN_YEAR) return SECONDS_PER_JULIAN_YEAR / 10;
  if (sec >= SECONDS_PER_DAY * _ORR_DAYS_WITH_HOURS) return SECONDS_PER_DAY;
  if (sec >= SECONDS_PER_DAY) return SECONDS_PER_HOUR;
  if (sec >= SECONDS_PER_HOUR) return SECONDS_PER_MINUTE;
  if (sec >= _ORR_ONE_DECIMAL_BELOW) return 1;
  if (sec >= 1) return 0.1;
  return 0;
}
function _orrSpanRound(sec) { var s = _orrSpanStep(sec); return s ? Math.round(sec / s) * s : sec; }

// The twins' difference as the reader will check it: Earth's clock minus the
// ship's, as both are shown ("15 min 30 sec" and "6 min 45 sec" give 8 min 45
// sec, not the 8 min 44.6 sec underneath). When the two read the same, as for
// a real rocket, the exact lag is the only honest number.
function _orreryShownLag(tw) {
  var d = _orrSpanRound(tw.earth) - _orrSpanRound(tw.ship);
  return d > 0 ? d : tw.lag;
}

function _orrFmtAU(au) { return _orrNum(au, null, 2); }

// Speed as a fraction of light: "0.90c".
function _orrFmtBeta(beta) { return _orrNum(beta, null, 2) + 'c'; }

// A top speed as a fraction of light with enough decimals to tell it from 1:
// "0.95c" to Alpha Centauri, "0.9999999972c" to the galactic centre.
function _orrFmtTopBeta(beta) {
  var gap = 1 - beta;
  var d = gap > 0 && gap < 0.01 ? Math.ceil(-Math.log10(gap)) + 1 : 2;
  return _orrNum(beta, null, Math.min(d, _ORR_MAX_FRACTION_DIGITS)) + 'c';
}

// Gamma with enough decimals to show two significant digits past the 1:
// "2.29" at 0.9c, "1.0000000038" for a real rocket.
var _ORR_MAX_FRACTION_DIGITS = 20; // Intl's ceiling
function _orrFmtGamma(g) {
  var ex = g - 1;
  var d = ex > 0 ? Math.max(2, Math.ceil(-Math.log10(ex)) + 1) : 2;
  return _orrNum(g, null, Math.min(d, _ORR_MAX_FRACTION_DIGITS));
}

// ── The ride: the newest mission, which the camera follows and the readout describes ──
function _orreryRide() { return _orreryRockets.length ? _orreryRockets[_orreryRockets.length - 1] : null; }

// Sweep of a ride's path in radians: counter-clockwise outbound, the other way
// inbound (the direction the transfers have always been drawn).
function _orreryRideSweep(rk) {
  var s = rk.arrivalAngle - rk.launchAngle;
  if (rk.outbound) { while (s <= 0) s += 2 * Math.PI; }
  else { while (s >= 0) s -= 2 * Math.PI; }
  return s;
}

// A ride at fraction `frac` (0 launch, 1 arrival) as polar {angle, r} between
// radius r0 (Earth's orbit) and r1 (the target's): the angle sweeps evenly and
// the radius eases on a cosine, so the path leaves and meets both orbits
// tangentially, like a real transfer. In visual radii it draws the rocket; in
// AU it gives the readout, so the numbers describe the rocket on screen.
function _orreryRidePolar(rk, frac, r0, r1) {
  var ease = 0.5 - 0.5 * Math.cos(frac * Math.PI);
  return { angle: rk.launchAngle + frac * _orreryRideSweep(rk), r: r0 + (r1 - r0) * ease };
}

// The same point placed on a canvas centred at (cx, cy), y down.
function _orreryRideScreen(rk, frac, r0, r1, cx, cy) {
  var p = _orreryRidePolar(rk, frac, r0, r1);
  return { x: cx + Math.cos(p.angle) * p.r, y: cy - Math.sin(p.angle) * p.r };
}

// The rocket's heliocentric position in AU.
function _orreryRideAU(rk, frac) {
  var p = _orreryRidePolar(rk, frac, rk.r0AU, rk.r1AU);
  return { x: p.r * Math.cos(p.angle), y: p.r * Math.sin(p.angle) };
}

// Length (AU) of a ride's path, summed along the same curve the rocket flies.
var _ORR_PATH_SAMPLES = 64;
function _orreryRidePathAU(rk) {
  var len = 0, prev = _orreryRideAU(rk, 0);
  for (var i = 1; i <= _ORR_PATH_SAMPLES; i++) {
    var p = _orreryRideAU(rk, i / _ORR_PATH_SAMPLES);
    len += _auBetween(p, prev);
    prev = p;
  }
  return len;
}

// Where the ride is and how long a message home takes, at its own clock.
// Its clock runs on past arrival (the orrery keeps turning), and the rocket,
// now orbiting the planet, goes where the planet goes: "a message home now
// takes" follows the planet, not the instant of arrival.
function _orreryRideStatus(rk) {
  var frac = Math.min(1, Math.max(0, rk.elapsed / rk.duration));
  var simMs = rk._launchRealTime + Math.max(0, rk.elapsed);
  var at = frac < 1 ? _orreryRideAU(rk, frac) : _orreryBodyAU(rk.target, simMs);
  var au = _auBetween(at, _orreryBodyAU('Earth', simMs));
  return { frac: frac, au: au, delay: _lightDelaySeconds(au) };
}

// A transit's progress in whole days, in the reader's language: "122 / 259 days".
function _orrFmtTransitDays(rk) {
  var done = Math.min(Math.max(0, rk.elapsed), rk.duration);
  return _orrNum(Math.round(done / MS_PER_DAY)) + ' / ' + _orrNum(Math.round(rk.duration / MS_PER_DAY), 'day');
}

// ── The twin paradox, on the ride ──
// Stop 0 is the rocket as flown: its average speed along the drawn path over
// the transfer time (tens of km/s, some 0.0001c). The other stops are what-ifs:
// a ship that burns at 1 g, half the way accelerating and half decelerating, to
// a star. A planet is too close for that to build up any relativistic speed
// (1 g to Mars peaks near 0.0001c), so the what-ifs are the stars. Both clocks
// run with the ride's progress, as a share of the distance, and stop at arrival.
var _TWIN_TRIPS = [null,
  { name: 'alm_orr_twin_dest_alpha', ly: 4.37 },
  { name: 'alm_orr_twin_dest_core', ly: 26000 }];
var _TWIN_MAX_BETA = 0.99;     // the light clock's drawing stops here, however fast the ship
var _orreryTwinTrip = 0;
var _orreryTwinOpen = false;   // the twins and the light clock, shown behind a quiet link

function _twinSliderToTrip(v) {
  return Math.min(_TWIN_TRIPS.length - 1, Math.max(0, Math.round(v) || 0));
}

function _orreryRealSpeedKmS(rk) { return rk.pathAU * AU_KM / (rk.duration / 1000); }

function _orreryTwinClocks(rk, trip, frac) {
  if (trip > 0) {
    var r = _rocketTripAt(_TWIN_TRIPS[trip].ly * LIGHT_YEAR_M, STANDARD_GRAVITY_M_S2, frac);
    return { beta: r.beta, gamma: r.gamma, earth: r.earth, ship: r.ship, lag: r.earth - r.ship, peakGamma: r.peakGamma };
  }
  var beta = _orreryRealSpeedKmS(rk) * 1000 / SPEED_OF_LIGHT_M_S;
  var earth = rk.duration / 1000 * frac;
  return { beta: beta, gamma: _lorentzFactor(beta), earth: earth,
           ship: _properTime(earth, beta), lag: _timeDilationLag(earth, beta) };
}

// Opened or closed in place: the panel is not built again, so the slider keeps its hold.
function _orreryTwinToggle() {
  _orreryTwinOpen = !_orreryTwinOpen;
  var box = document.getElementById('orrery-twin'), btn = document.getElementById('orrery-twin-link');
  if (box) box.hidden = !_orreryTwinOpen;
  if (btn) btn.setAttribute('aria-expanded', String(_orreryTwinOpen));
  _orreryLcStart = 0;
  _orreryUpdateRide();
}
function _orreryTwinInput(val) {
  _orreryTwinTrip = _twinSliderToTrip(parseInt(val, 10));
  _orreryUpdateRide();
}

// ── Camera ──
// World coordinates are the un-zoomed canvas in CSS px, where every hit zone
// is recorded; the camera maps them to the screen. At rest it is the identity
// (the whole system, the Sun centred). On a ride it centres the rocket and
// zooms until the ride's outer orbit fills the view, then eases back out once
// the arrival flourish has faded.
var _ORRERY_CAM_REST = { x: 0.5, y: 0.5, zoom: 1 };  // screen-centre point (fractions of width), zoom
var _ORRERY_CAM_TAU_MS = 500;       // easing time constant
var _ORRERY_CAM_MAX_STEP_MS = 100;  // a long gap between frames eases, never jumps
var _ORRERY_RIDE_FIT = 0.36;        // the ride's outer orbit radius after zoom, in canvas widths
var _ORRERY_RIDE_MAX_ZOOM = 3.5;
var _orreryCam = { x: 0.5, y: 0.5, zoom: 1 };
var _orreryCamStamp = 0;

function _orreryCamReset() {
  _orreryCam = { x: _ORRERY_CAM_REST.x, y: _ORRERY_CAM_REST.y, zoom: _ORRERY_CAM_REST.zoom };
  _orreryCamStamp = 0;
}

function _orreryCssWidth() {
  return _orreryCanvas ? (_orreryCanvas.clientWidth || _orreryCanvas.width / _orreryDpr) : 0;
}

function _orreryScreenToWorld(sx, sy) {
  var w = _orreryCssWidth();
  return { x: (sx - w / 2) / _orreryCam.zoom + _orreryCam.x * w,
           y: (sy - w / 2) / _orreryCam.zoom + _orreryCam.y * w };
}

function _orreryWorldToScreen(wx, wy) {
  var w = _orreryCssWidth();
  return { x: (wx - _orreryCam.x * w) * _orreryCam.zoom + w / 2,
           y: (wy - _orreryCam.y * w) * _orreryCam.zoom + w / 2 };
}

// Reduced motion: the camera stays on the whole system (no follow, no zoom)
// and the Earth glow holds still. The query is kept, not rebuilt each frame.
var _orreryReduceMq = null;
function _orreryReduceMotion() {
  try {
    _orreryReduceMq = _orreryReduceMq || window.matchMedia('(prefers-reduced-motion: reduce)');
    return _orreryReduceMq.matches;
  } catch (e) { return false; }
}

// Where the camera wants to be this frame (fractions of the canvas width).
function _orreryCamTarget(z, T) {
  var rk = _orreryRide();
  if (!rk || (rk.arrived && !(rk.pathFade > 0)) || _orreryReduceMotion()) return _ORRERY_CAM_REST;
  var zoom = Math.min(_ORRERY_RIDE_MAX_ZOOM, Math.max(1,
    _ORRERY_RIDE_FIT / Math.max(_orreryPlanetR('Earth'), _orreryPlanetR(rk.target))));
  if (rk.arrived) {   // hold on the planet itself, which keeps moving
    var tp = _planetPosition(rk.target, T), a = Math.atan2(tp.y, tp.x), vr = _orreryPlanetR(rk.target);
    return { x: 0.5 + Math.cos(a) * vr, y: 0.5 - Math.sin(a) * vr, zoom: zoom };
  }
  var p = _orreryRideScreen(rk, Math.min(1, rk.elapsed / rk.duration),
    _orreryPlanetR('Earth'), _orreryPlanetR(rk.target), 0.5, 0.5);
  return { x: p.x, y: p.y, zoom: zoom };
}

// Ease the camera toward its target, frame-rate independent.
function _orreryCamStep(target) {
  var now = (typeof performance !== 'undefined') ? performance.now() : Date.now();
  var dt = _orreryCamStamp ? Math.min(now - _orreryCamStamp, _ORRERY_CAM_MAX_STEP_MS) : _ORRERY_CAM_MAX_STEP_MS;
  _orreryCamStamp = now;
  var k = 1 - Math.exp(-dt / _ORRERY_CAM_TAU_MS);
  _orreryCam.x += (target.x - _orreryCam.x) * k;
  _orreryCam.y += (target.y - _orreryCam.y) * k;
  _orreryCam.zoom += (target.zoom - _orreryCam.zoom) * k;
}

// ── The Earth glow: a way into the Earth view (almanac-earth.js) ──
// Drawn only while that view exists, so a build without it shows no dead glow.
// Still and quiet: the hero Moon is the main way into the 3D view, so Earth
// keeps a faint halo and a thin ring, no breath and no beacon (Eric,
// 2026-09-30).
var _EARTH_GLOW_SCALE = 2.6;        // glow radius, in Earth radii
var _EARTH_GLOW_ALPHA = 0.09;       // its strength
var _EARTH_RING_AT = 0.62;          // the ring, as a share of the glow's radius
var _EARTH_RING_ALPHA = 0.16;

// Once a first open finds no WebGL (almanac-earth.js sets .unsupported), the
// glow and the tips' buttons go, and Earth and the Sun open their articles again.
// Not yet loaded counts as available where the file is held back (_almLowPower): the tap fetches it.
function _orreryEarthViewAvailable() {
  if (typeof window.openAlmanacEarth === 'function') return !window.openAlmanacEarth.unsupported;
  return typeof _almLoadEarth === 'function' && _almLowPower();
}
// Into the 3D view: the orrery lifts into it, over the body tapped (the Earth when none is named): the 3D camera starts
// on this drawing (the same projection, the same scale) and flies in from there (almanac-orrery3d.js).
function _orreryOpenEarthView(target) {
  if (!_orreryEarthViewAvailable()) return;
  _orreryMarkTried('earth');
  if (typeof window.openAlmanacEarth !== 'function') {   // held back on a small device: the tap fetches it, then comes again
    _almLoadEarth().then(function () { if (typeof window.openAlmanacEarth === 'function') _orreryOpenEarthView(target); }, function () {});
    return;
  }
  _orreryCommitScenery();
  window.openAlmanacEarth({ target: target || 'earth', fromOrrery: true });
}

// ── The hand-over to the 3D view and back ──
// What the 3D view needs of this drawing to stand where it stands: the canvas on the screen (a square) and the camera
// (_orreryCam: the ride's follow and zoom; the rest state is the identity). Null when the drawing is not on the page.
function _orreryFrameState() {
  if (!_orreryCanvas || !_orreryCanvas.isConnected) return null;
  var r = _orreryCanvas.getBoundingClientRect();
  if (!r.width) return null;
  return { left: r.left, top: r.top, size: r.width, cam: { x: _orreryCam.x, y: _orreryCam.y, zoom: _orreryCam.zoom } };
}
// The opening spin is scenery, an offset on the drawn moment and never the page's: a drawing that is about to become the
// 3D view's moment gives its moment to the page's clock first, so the two show the same instant.
function _orreryCommitScenery() {
  if (!_orreryScenery && !_orrerySceneryMs) return;
  var ms = _orrerySimTime();
  _orreryClockTouched();
  if (typeof _almScrubSettle === 'function') _almScrubSettle(new Date(ms));
}
// The 3D view is coming back to this drawing: it is brought on screen, at rest and painted at the page's moment, and the
// canvas is returned for the view to settle onto (null when it is not there).
function _orreryHandBack() {
  if (!_orreryCanvas || !_orreryCanvas.isConnected) return null;
  _orreryCamReset();
  _orreryCanvas.scrollIntoView({ block: 'center' });   // at once: a smooth scroll is cut short behind the view
  if (typeof _almSecBarSync === 'function') _almSecBarSync();
  _drawOrrery(_orreryCanvas, _orreryDpr);
  return _orreryFrameState();
}
// A line where the hint stands, for a moment: what the tap could not do (no 3D here).
var _ORRERY_NOTE_MS = 5000;
var _orreryNoteTimer = 0;
function _orreryNote(text) {
  var el = document.getElementById('orrery-hint');
  if (!el) return;
  clearTimeout(_orreryNoteTimer);
  el.textContent = text;
  el.hidden = false;
  _orreryNoteTimer = setTimeout(_orreryRenderHint, _ORRERY_NOTE_MS);
}
// The canvas breathes while the 3D view is being made ready behind it (the first tap on a cold page).
function _orreryWake(on) {
  if (_orreryCanvas) _orreryCanvas.classList.toggle('alm-orrery-waking', on);
}

// ── Saying what the orrery does, until it has been done ──
// A phone has no hover, and nothing said that a planet flies or that Earth
// opens in 3D (Eric, 2026-09-29, found neither). Until each has been done
// once for this person, a line under the orrery says it (on touch). Done,
// each goes quiet for good.
var _ORRERY_TRIED_KEY = SK.ALM_ORRERY_TRIED;
var _orreryTriedCache = null;          // read once: the draw loop asks every frame
function _orreryTried() {
  if (!_orreryTriedCache) {
    try { _orreryTriedCache = JSON.parse(localStorage.getItem(_ORRERY_TRIED_KEY)) || {}; }
    catch (e) { _orreryTriedCache = {}; }
  }
  return _orreryTriedCache;
}
function _orreryMarkTried(what) {
  var tried = _orreryTried();
  if (tried[what]) return;
  tried[what] = 1;
  _prefWrite(_ORRERY_TRIED_KEY, JSON.stringify(tried));
  _orreryRenderHint();
}
function _orreryRenderHint() {
  var el = document.getElementById('orrery-hint');
  if (!el) return;
  var tried = _orreryTried(), parts = [];
  if (!tried.fly) parts.push(t('alm_orr_hint_fly'));
  if (!tried.earth && _orreryEarthViewAvailable()) parts.push(t('alm_orr_hint_earth'));
  el.textContent = parts.join(' · ');
  el.hidden = !parts.length;
}

var _orreryPlanetPositions = []; // [{name, x, y, r, glowR?}] in world CSS px for hover

var _orrerySunPos = null; // {x, y, r} in world CSS px — the Sun is always at center

// ── Tapping a body ──
// Interaction model (the pre-1.8 direct actions, the article link added, not
// substituted):
//   • A click does what it always did: a planet flies (the ride), a probe opens
//     its detail card, the Sun and the belts open their article. Earth opens
//     the Earth view when it exists, otherwise its article.
//   • Hover shows the body's tooltip: for a planet its distance from Earth and
//     the radio delay to it now, for the Sun how old its light is. The NAME is a
//     dotted-amber link (.alm-link idiom) when the curated Q-ID resolved.
//   • Touch has no hover, so the first tap on a planet or the Sun shows that
//     tooltip (with a Fly button) and the second tap acts. Other bodies act on
//     the first tap and show the tooltip when they have a link.
//   • With a mouse, a SECOND click on a body whose article resolved opens it.

var _orrerySelectedKey = null; // link key of the selected body
// How far past a body's edge a finger still reaches it: a planet is a few
// pixels across on a phone, a fingertip about forty. The nearest body wins. 22 each side makes a 44px target
// round even a point (the sky's SKY_TAP_PX and the 3D view's AE_TAP_RADIUS_PX reach the same).
var _ORRERY_TOUCH_REACH_PX = 22;

// Belt annulus hit zones, recorded on each draw (asteroid + Kuiper belts). Each
// is {key, rIn, rOut} in world CSS px measured from the canvas centre.
var _orreryBeltZones = [];

// Find the hit target at a screen position (CSS px), or null. The Sun (small,
// fixed at center) and planets/probes win over the belts (they sit inside/over
// the bands); belts — and the heliopause ring — are broad/thin ring zones.
// The nearest planet disc wins, and Earth's glow only catches taps no disc did.
function _orreryHitTest(mx, my, tolerance) {
  var wp = _orreryScreenToWorld(mx, my);
  mx = wp.x; my = wp.y;
  tolerance /= _orreryCam.zoom;
  // The Sun is one more disc in the nearest-wins race: taken first, its
  // finger-wide margin swallowed Mercury and Venus beside it.
  var best = null, bestGap = Infinity, glow = null, sun = false;
  if (_orrerySunPos) {
    var sd = Math.sqrt((mx - _orrerySunPos.x) * (mx - _orrerySunPos.x) + (my - _orrerySunPos.y) * (my - _orrerySunPos.y));
    if (sd - _orrerySunPos.r < tolerance) { sun = true; bestGap = sd - _orrerySunPos.r; }
  }
  for (var i = 0; i < _orreryPlanetPositions.length; i++) {
    var p = _orreryPlanetPositions[i];
    var dx = mx - p.x, dy = my - p.y;
    var d = Math.sqrt(dx * dx + dy * dy);
    if (d - p.r < tolerance && d - p.r < bestGap) { best = p; bestGap = d - p.r; }
    if (p.glowR && d < p.glowR + tolerance) glow = p;
  }
  if (best) return { type: 'planet', data: best };
  if (sun) return { type: 'sun', data: _orrerySunPos };
  if (glow) return { type: 'planet', data: glow };
  for (var j = 0; j < _voyagerPositions.length; j++) {
    var v = _voyagerPositions[j];
    var vdx = mx - v.x, vdy = my - v.y;
    if (vdx * vdx + vdy * vdy < (v.r + tolerance + 6) * (v.r + tolerance + 6)) return { type: 'voyager', data: v };
  }
  if (_orreryCanvas && _orreryBeltZones.length) {
    var c = (_orreryCanvas.clientWidth || 0) / 2;
    var brx = mx - c, bry = my - c;
    var rr = Math.sqrt(brx * brx + bry * bry);
    for (var b = 0; b < _orreryBeltZones.length; b++) {
      var bz = _orreryBeltZones[b];
      if (rr >= bz.rIn - tolerance && rr <= bz.rOut + tolerance) {
        return { type: 'belt', data: { key: bz.key, labelKey: bz.labelKey, x: mx, y: my, r: 0 } };
      }
    }
  }
  return null;
}

// AlmanacLinks key for a hit-test result, or null for un-mappable bodies.
function _orreryLinkKey(hit) {
  if (!hit) return null;
  if (hit.type === 'sun') return 'planet:sun';
  if (hit.type === 'planet') return 'planet:' + hit.data.name.toLowerCase();
  if (hit.type === 'voyager') return 'probe:' + hit.data.name.toLowerCase().replace(/[^a-z0-9]+/g, '');
  if (hit.type === 'belt') return hit.data.key;
  return null;
}

// The resolved article for a hit (null when not a link / batch not yet landed).
function _orreryLinkFor(hit) {
  var key = _orreryLinkKey(hit);
  return (key && window.AlmanacLinks) ? window.AlmanacLinks.linkFor(key) : null;
}

function _orreryOpenLink(key) { if (key && window.AlmanacLinks) window.AlmanacLinks.open(key); }

// The live sky's way here (almanac-sky.js): a planet tapped in the sky is
// shown where the planets are drawn, the orrery brought into view and the
// planet's tip open, its Fly button and its article one tap on.
var _orreryShowTipFn = null;   // _initOrrery's tip, for that
// Whether the sky can show a body of the orrery (the Sun, a planet it draws), as the id Find leads to it by
// (almanac-skyfind.js), or null: the Earth is where we stand, and the dwarf planets are beyond the eye.
function _orreryFindId(hit) {
  if (hit.type === 'sun') return 'sun';
  return hit.type === 'planet' && _VISIBLE_PLANETS.indexOf(hit.data.name) >= 0 ? 'planet:' + hit.data.name : null;
}
// Its small round button on the tip: a tap opens the sky from here, aimed at it (almanac-look.js, opts.find).
var ORR_FIND_SVG = '<svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5.5 5.5"/></svg>';
function _orreryFindHtml(hit) {
  var id = typeof openAlmanacLook === 'function' ? _orreryFindId(hit) : null;
  return id ? '<button type="button" class="orrery-tip-find" data-orr-find="' + _almEsc(id) + '" aria-label="' + _almEsc(t('sky_find_btn')) + '">' + ORR_FIND_SVG + '</button>' : '';
}
function _orreryShowBody(name) {
  if (!_orreryCanvas) return;
  // At once: a smooth scroll is cut short while the 3D view readies itself behind the page. To the section's top,
  // under the page's section bar (which names it, as a tap on the bar would), the orrery below.
  (_orreryCanvas.closest('.almanac-section') || _orreryCanvas).scrollIntoView({ block: 'start' });
  // The bar learns where it landed now, not at the next scroll.
  if (typeof _almSecBarSync === 'function') _almSecBarSync();
  for (var i = 0; i < _orreryPlanetPositions.length; i++) {
    var rec = _orreryPlanetPositions[i];
    if (rec.name !== name) continue;
    _orrerySelectedKey = 'planet:' + name.toLowerCase();
    if (_orreryShowTipFn) _orreryShowTipFn({ type: 'planet', data: rec });
    return;
  }
}

// A launchable planet: every planet but the one the rockets leave from.
function _orreryIsDestination(hit) { return hit.type === 'planet' && hit.data.name !== 'Earth'; }

// Bodies whose first touch shows the tooltip rather than acting.
function _orreryInfoFirst(hit) { return hit.type === 'sun' || _orreryIsDestination(hit); }

// A body's direct action; returns what it did.
function _orreryAct(hit) {
  // A planet opens in the 3D view, where it is (the light-speed ride stays its tip's Fly button); without that view,
  // the ride, as before.
  if (_orreryIsDestination(hit) && _orreryEarthViewAvailable()) { _orreryOpenEarthView(hit.data.name.toLowerCase()); return 'earth'; }
  if (_orreryIsDestination(hit)) { _orreryLaunchRocket(hit.data.name); return 'fly'; }
  if (hit.type === 'planet' && _orreryEarthViewAvailable()) { _orreryOpenEarthView(); return 'earth'; }
  if (hit.type === 'sun' && _orreryEarthViewAvailable()) { _orreryOpenEarthView('sun'); return 'earth'; }
  if (hit.type === 'voyager') { _showVoyagerCard(hit.data.idx); return 'card'; }
  _orreryOpenLink(_orreryLinkKey(hit));   // Earth without its view, the Sun, a belt: the article
  return 'link';
}

// Tap handler for mouse (touch = false) and touch. Returns { hit, action }
// with action 'info' (tooltip only), 'fly', 'earth', 'card' or 'link', so the
// touch path knows whether to raise the tooltip; null on empty space.
function _orreryTap(mx, my, tolerance, touch) {
  var hit = _orreryHitTest(mx, my, tolerance);
  if (!hit) { _orrerySelectedKey = null; return null; }
  var linkKey = _orreryLinkKey(hit);
  if (touch && _orreryInfoFirst(hit)) {
    if (linkKey !== _orrerySelectedKey) { _orrerySelectedKey = linkKey; return { hit: hit, action: 'info' }; }
    _orrerySelectedKey = null;
    return { hit: hit, action: _orreryAct(hit) };
  }
  var resolved = !!_orreryLinkFor(hit);
  // Mouse: a second click on the same, already-selected body (whose article
  // resolved) opens it, the same open as the tooltip name-link.
  if (resolved && linkKey && linkKey === _orrerySelectedKey) {
    _orreryOpenLink(linkKey);
    return { hit: hit, action: 'link' };
  }
  var action = _orreryAct(hit);
  // Remember the selection only when its article resolved, so a second click
  // has somewhere to go (no link, no second-click open, never a search). The
  // Earth view is Earth's click every time, so it never selects.
  _orrerySelectedKey = (resolved && action !== 'earth') ? linkKey : null;
  return { hit: hit, action: action };
}

// The tooltip's distance and delay lines for a body at a sim instant, from the
// orrery's own positions, so the time machine moves them with everything else.
// A planet: how far from Earth and how long a message takes to reach it. The
// Sun: how far, and how old its light is when it arrives.
function _orreryDelayLines(hit, simMs) {
  var name = hit.type === 'sun' ? 'Sun' : (_orreryIsDestination(hit) ? hit.data.name : null);
  if (!name) return [];
  var au = _orreryDistanceFromEarthAU(name, simMs);
  var span = _orrFmtSpan(_lightDelaySeconds(au));
  return [
    t('alm_orr_au_from_earth', { d: _orrFmtAU(au) }),
    name === 'Sun' ? t('alm_orr_sun_light', { t: span }) : t('alm_orr_msg_to', { planet: _tp(name), t: span })
  ];
}

function _initOrrery() {
  var canvas = document.getElementById('almanac-orrery');
  if (!canvas) return;
  var wrap = canvas.parentElement;
  var dpr = window.devicePixelRatio || 1;
  var w = wrap.clientWidth;
  canvas.width = w * dpr;
  canvas.height = w * dpr;
  // Its CSS size is the box's (almanac.css): a width written here would outlive the layout it was measured in.
  canvas.style.borderRadius = '12px';
  // Cache DOM refs for RAF loop (avoids getElementById per frame)
  _orreryCanvas = canvas;
  _orreryDpr = dpr;
  // (Re)arm the travel-tick visibility gate on this render's canvas.
  if (_orreryViewObs) _orreryViewObs.disconnect();
  if (typeof IntersectionObserver === 'function') {
    _orreryViewObs = new IntersectionObserver(function (entries) {
      _orreryInView = entries[entries.length - 1].isIntersecting;
      // Back on screen: the loop that parked itself (_orreryAnimate) starts again, unless something else holds it (the Earth view over the page).
      if (_orreryInView && !_almanacOrreryRAF && _orreryPlaying && _almanacOpen && !_almanacLoopsHeld) _orreryAnimate();
    });
    // The whole section, its controls and readout as well as the canvas: any of them on screen is the orrery in view.
    _orreryViewObs.observe(canvas.closest('.almanac-section') || canvas);
  } else {
    _orreryInView = true;
  }
  _orrerySelectedKey = null;
  _orreryRenderHint();
  _orreryCamReset();
  _drawOrrery(canvas, dpr);
  _orreryUpdateRide();

  // Hover tooltip: the body stats with the body NAME as a dotted-amber link when
  // its curated Q-ID resolved, and the Fly / Earth-view buttons. The tooltip
  // box itself takes pointer events (see CSS) and a grace period
  // (_ORRERY_TIP_GRACE_MS) keeps it open while the pointer crosses the small
  // gap between the body and the box — long enough to reach and click the link
  // or a button, without lingering once the pointer is truly gone.
  var _ORRERY_TIP_GRACE_MS = 300;
  var _ORRERY_TIP_GAP_PX = 8;   // between the body's edge and the tip
  var tooltip = document.getElementById('orrery-tooltip');
  if (!tooltip) {
    tooltip = document.createElement('div');
    tooltip.id = 'orrery-tooltip';
    wrap.style.position = 'relative';
    wrap.appendChild(tooltip);
    tooltip.addEventListener('click', function (e) {
      var el = e.target;
      if (!el || !el.getAttribute) return;
      var key = el.getAttribute('data-alm-key');
      var fly = el.getAttribute('data-orr-fly');
      var find = el.closest && el.closest('[data-orr-find]');
      if (find) { e.stopPropagation(); tooltip.style.display = 'none'; _orrerySelectedKey = null; openAlmanacLook({ find: find.getAttribute('data-orr-find') }); }
      else if (key) { e.stopPropagation(); _orreryOpenLink(key); }
      else if (fly) { e.stopPropagation(); tooltip.style.display = 'none'; _orrerySelectedKey = null; _orreryLaunchRocket(fly); }
      else if (el.hasAttribute('data-orr-earth')) {
        // "1" is the Earth; any other value names the body to open on (the Sun, a planet).
        var to = el.getAttribute('data-orr-earth');
        e.stopPropagation(); tooltip.style.display = 'none'; _orreryOpenEarthView(to === '1' ? null : to);
      }
    });
  }
  var _tipHideTimer = null;
  function _cancelTipHide() { if (_tipHideTimer) { clearTimeout(_tipHideTimer); _tipHideTimer = null; } }
  function _hideTip() { _cancelTipHide(); tooltip.style.display = 'none'; }
  function _tipHasAction() { return !!tooltip.querySelector('.alm-link, .orrery-tip-btn, .orrery-tip-find'); }
  function _scheduleTipHide(ms) { _cancelTipHide(); _tipHideTimer = setTimeout(function () { tooltip.style.display = 'none'; }, ms); }
  function _releaseTip() { if (_tipHasAction()) _scheduleTipHide(_ORRERY_TIP_GRACE_MS); else _hideTip(); }
  // Put away by the person (a press outside it, Escape, its x): the body's
  // selection goes with it, so the next tap on the body shows the tip again.
  // The canvas raises and lowers the tip itself, so a press on it is not "outside".
  _almDismissable('orrery-tooltip', function () { _orrerySelectedKey = null; _hideTip(); },
    function (target) { return target === canvas; });

  // Info for a hit, split so the NAME can carry the link idiom while the trailing
  // stats stay plain text: { name, rest } where `rest` includes its leading ' · '.
  function _tipInfo(hit) {
    if (hit.type === 'sun') return { name: t('alm_sun'), rest: '' };
    if (hit.type === 'planet') {
      var rest = '';
      if (hit.data.name !== 'Earth') {
        var days = Math.round(_hohmannDays(_PLANETS['Earth'].a, _PLANETS[hit.data.name].a));
        rest = (days < 365) ? ' · ' + t('alm_transfer_days', { n: days })
                            : ' · ' + t('alm_transfer_years', { n: (days / 365.25).toFixed(1) });
      }
      return { name: _tp(hit.data.name), rest: rest };
    }
    if (hit.type === 'voyager') {
      var sig = _signalDelay(hit.data.dist);
      return { name: hit.data.name, rest: ' · ' + hit.data.dist.toFixed(1) + ' AU · ' +
        _fmtDuration(sig.h, sig.m) + ' ' + t('alm_signal_delay') };
    }
    if (hit.type === 'belt') return { name: t(hit.data.labelKey), rest: '' };
    return { name: '', rest: '' };
  }

  // The tip's button: Fly to a planet (not while the time machine holds the
  // clock, when launches are refused), or step into the Earth view.
  function _tipButtonHtml(hit) {
    // A planet: up close in the 3D view (the same planet, the same place round the Sun), and the light-speed ride.
    var close = hit.type === 'planet' && hit.data.name !== 'Earth' && _orreryEarthViewAvailable()
      ? '<button type="button" class="orrery-tip-btn" data-orr-earth="' + _almEsc(hit.data.name.toLowerCase()) + '">' +
        _almEsc(t('alm_orr_planet_view', { name: _tp(hit.data.name) })) + '</button>'
      : '';
    if (_orreryIsDestination(hit)) {
      // Two ways in, one primary: the ride is the amber button, the close-up beside it is the quiet one.
      return close.replace('class="orrery-tip-btn"', 'class="orrery-tip-btn orrery-tip-quiet"') + '<button type="button" class="orrery-tip-btn" data-orr-fly="' + _almEsc(hit.data.name) + '">' +
        _almEsc(t('alm_orr_fly')) + '</button>';
    }
    if (close) return close;
    if (hit.type === 'planet' && hit.data.name === 'Earth' && _orreryEarthViewAvailable()) {
      return '<button type="button" class="orrery-tip-btn" data-orr-earth="1">' + _almEsc(t('alm_orr_earth_view')) + '</button>';
    }
    if (hit.type === 'sun' && _orreryEarthViewAvailable()) {
      return '<button type="button" class="orrery-tip-btn" data-orr-earth="sun">' + _almEsc(t('alm_orr_sun_view')) + '</button>';
    }
    return '';
  }

  // The part of the orrery's box that is on the screen, below the top bar,
  // in the box's own coordinates; the whole box when the screen cannot hold a tip.
  var _ORRERY_TIP_EDGE_PX = 12;
  function _tipVisibleBand() {
    var box = wrap.getBoundingClientRect(), bar = document.querySelector('.topbar');
    var top = Math.max(2, (bar ? bar.getBoundingClientRect().bottom : 0) - box.top + _ORRERY_TIP_EDGE_PX);
    var bottom = Math.min(wrap.clientHeight - 2, window.innerHeight - box.top - _ORRERY_TIP_EDGE_PX);
    return bottom - top >= tooltip.offsetHeight ? { top: top, bottom: bottom } : { top: 2, bottom: wrap.clientHeight - 2 };
  }

  // Render + place the tip next to the target on the side away from the Sun,
  // clamped inside the orrery box. The inner planets crowd the middle, and on
  // a phone the tip is wide enough that beside-placement buried them (and the
  // Sun) under it; above or below the body, away from centre, keeps them clear.
  function _showTip(hit) {
    _cancelTipHide();
    var linkKey = _orreryLinkFor(hit) ? _orreryLinkKey(hit) : null;
    var info = _tipInfo(hit);
    // The body NAME is the link — a subtle dotted-amber underline (the almanac
    // link idiom), no separate "Wikipedia" line. AlmanacLinks.wrap yields the
    // same .alm-link span used everywhere else; the click handler above only
    // acts on data-alm-key / data-orr-* targets, so the rest of the box is inert.
    var nameHtml = _almEsc(info.name);
    if (linkKey) nameHtml = window.AlmanacLinks.wrap(linkKey, nameHtml);
    var html = '<span class="orrery-tip-info">' + nameHtml + _almEsc(info.rest) + _orreryFindHtml(hit) + '</span>' + _almDismissX();
    var lines = _orreryDelayLines(hit, _orrerySimTime());
    for (var i = 0; i < lines.length; i++) html += '<span class="orrery-tip-line">' + _almEsc(lines[i]) + '</span>';
    tooltip.innerHTML = html + _tipButtonHtml(hit);
    tooltip.style.display = 'block';
    tooltip._orrKind = hit.type;
    var maxX = wrap.clientWidth, maxY = wrap.clientHeight;
    var tw = tooltip.offsetWidth, th = tooltip.offsetHeight;
    var at = _orreryWorldToScreen(hit.data.x, hit.data.y), r = hit.data.r * _orreryCam.zoom;
    var gap = r + _ORRERY_TIP_GAP_PX;
    var above = at.y - gap - th, below = at.y + gap;
    // Above or below the body, away from the centre; and on the side where
    // the whole tip, its button too, is on the screen (the orrery is often
    // half below the fold, and a button under the phone's edge is no button).
    var band = _tipVisibleBand();
    var order = at.y < maxY / 2 ? [above, below] : [below, above];
    var ty = order[0];
    for (var oi = 0; oi < order.length; oi++) {
      if (order[oi] >= band.top && order[oi] + th <= band.bottom) { ty = order[oi]; break; }
    }
    ty = Math.max(band.top, Math.min(ty, band.bottom - th));
    var lx = Math.max(2, Math.min(at.x - tw / 2, maxX - tw - 2));
    tooltip.style.left = lx + 'px';
    tooltip.style.top = ty + 'px';
  }

  // Is the pointer over the tip's box? Only its link and button take the
  // pointer (CSS), so the rest of the box lets the canvas see through it.
  function _overTip(p) {
    if (tooltip.style.display === 'none') return false;
    var b = tooltip.getBoundingClientRect();
    return p.clientX >= b.left && p.clientX <= b.right && p.clientY >= b.top && p.clientY <= b.bottom;
  }

  // The hit-test tolerance for a pointer at canvas (mx, my), or -1 when the
  // tip's box keeps it. Through the box only a body's own disc is reached (a
  // planet the tip had covered: Earth's sat on Mars and held the pointer off
  // it). Near misses and the belts' wide rings under the box are the tip's,
  // so crossing it toward its button beside another planet never flips it,
  // and a click or tap on its text never acts on what lies beneath.
  function _tipTolerance(p, mx, my, tol) {
    if (!_overTip(p)) return tol;
    var h = _orreryHitTest(mx, my, 0);
    return (h && h.type !== 'belt') ? 0 : -1;
  }

  // Keep the tip alive while the pointer is on its link or button; stepping
  // off them onto the tip's own text only starts the grace period, which
  // the canvas cancels below while the pointer stays inside the box.
  tooltip.onmouseenter = _cancelTipHide;
  tooltip.onmouseleave = _releaseTip;

  canvas.onmousemove = function(e) {
    var rect = canvas.getBoundingClientRect();
    var mx = e.clientX - rect.left, my = e.clientY - rect.top;
    var tol = _tipTolerance(e, mx, my, 8);
    var hit = tol < 0 ? null : _orreryHitTest(mx, my, tol);
    // A belt's wide ring does not take the tip from a body's: on the way
    // from Mars to its Fly button the pointer crosses the asteroid belt,
    // and the tip flipped to the belt (then to Jupiter) before it arrived.
    // The body's tip keeps its grace period; the belt's comes after it.
    if (hit && hit.type === 'belt' && tooltip.style.display !== 'none' && tooltip._orrKind !== 'belt') hit = null;
    if (hit) {
      _showTip(hit);
      // Pointer for anything actionable: a launchable planet, Earth with its
      // view, a probe, or any body whose article resolved.
      var actionable = _orreryIsDestination(hit) || hit.type === 'voyager' || !!_orreryLinkFor(hit) ||
        (hit.type === 'planet' && _orreryEarthViewAvailable());
      canvas.style.cursor = actionable ? 'pointer' : 'default';
    } else if (tol < 0) {
      // Crossing the tip's text toward its button: it stays.
      _cancelTipHide();
      canvas.style.cursor = 'default';
    } else {
      // Grace period so the pointer can reach the tip's link or button before it hides.
      _releaseTip();
      canvas.style.cursor = 'default';
    }
  };
  canvas.onmouseleave = _releaseTip;

  // A click does the body's direct action (fly / Earth view / detail card /
  // open article), exactly as before. The mouse path lets hover manage the tip,
  // except that a ride or the Earth view moves the scene out from under it.
  canvas.onclick = function(e) {
    var rect = canvas.getBoundingClientRect();
    var mx = e.clientX - rect.left, my = e.clientY - rect.top;
    var tol = _tipTolerance(e, mx, my, 10);
    if (tol < 0) return;
    var res = _orreryTap(mx, my, tol, false);
    if (res && (res.action === 'fly' || res.action === 'earth')) _hideTip();
  };

  // Touch support. A touchstart→touchend that moved more than a few px is a
  // scroll/drag, not a tap. On a hit we preventDefault to kill the synthetic
  // click. The first tap on a planet or the Sun shows its tip (the hover touch
  // cannot have); a tap that acted keeps the tip only when it carries a link.
  var _orreryTouchStart = null;
  canvas.addEventListener('touchstart', function(e) {
    if (e.touches.length === 1) _orreryTouchStart = { x: e.touches[0].clientX, y: e.touches[0].clientY };
  }, { passive: true });
  canvas.addEventListener('touchend', function(e) {
    if (e.changedTouches.length === 0) return;
    var touch = e.changedTouches[0];
    if (_orreryTouchStart) {
      var moved = Math.abs(touch.clientX - _orreryTouchStart.x) + Math.abs(touch.clientY - _orreryTouchStart.y);
      _orreryTouchStart = null;
      if (moved > 12) return; // a drag/scroll, not a tap
    }
    var rect = canvas.getBoundingClientRect();
    var tx = touch.clientX - rect.left, ty = touch.clientY - rect.top;
    var tol = _tipTolerance(touch, tx, ty, _ORRERY_TOUCH_REACH_PX);
    if (tol < 0) { e.preventDefault(); return; }   // a tap on the tip's text: the tip stays as it was
    var res = _orreryTap(tx, ty, tol, true);
    if (res) e.preventDefault();
    var keep = res && (res.action === 'info' ||
      (res.action !== 'fly' && res.action !== 'earth' && _orreryLinkFor(res.hit)));
    if (keep) _showTip(res.hit); else _hideTip();
  });

  _orreryShowTipFn = _showTip;

  _orrerySyncToFocus();
}

// Deterministic seeded PRNG (Park-Miller minimal-standard LCG) — every
// decorative starfield in the almanac (orrery, horizon scene, star chart) is
// generated from one of these rather than Math.random, so a layout is stable
// across frames/re-inits and only ever changes if its seed does.
function _lcgRand(seed) {
  var s = seed;
  return function () { s = (s * 16807) % 2147483647; return s / 2147483647; };
}

// Pre-computed orrery background stars (computed once, not per frame)
var _orreryBgStars = null;

function _ensureOrreryStars(W, dpr) {
  if (_orreryBgStars && _orreryBgStars.W === W) return _orreryBgStars.stars;
  var sr = _lcgRand(73);
  var stars = [];
  for (var i = 0; i < 40; i++) {
    stars.push({ x: sr() * W, y: sr() * W, b: 0.03 + sr() * 0.06, r: (0.3 + sr() * 0.4) * dpr });
  }
  _orreryBgStars = { W: W, stars: stars };
  return stars;
}

// ── The solar system as the orrery draws it, for the orrery and for the 3D view's minimap ──
// The same picture at any size: orbit rings at the shared squeeze (_solarSqueeze), the Sun, the planets where
// _orreryDrawnOffset puts them. W is the drawing's width in device px, u one CSS px in it.
// Where the drawing puts a body (the 3D view puts it in the same place, almanac-earth.js _aeUpdatePlanets): in its true
// direction from the Sun, at the one squeeze (_solarSqueeze) of its true distance, seen from above the ecliptic. The
// positions are the ephemeris's (almanac-3dmath.js, the elements the Earth view reads) once that file is here. Offsets are
// shares of the drawing's width, east and north of the Sun.
var JD_J2000_ORR = 2451545, DAYS_PER_CENTURY_ORR = 36525;
function _orreryHelioAU(name, T) {
  var p = _planetHelio3D(name, T);
  return [p.x, p.y, p.z];
}
function _orreryDrawnOffset(h) {
  var r = Math.sqrt(h[0] * h[0] + h[1] * h[1] + h[2] * h[2]);
  if (!r) return { x: 0, y: 0 };
  var k = _solarSqueeze(r) / r;
  return { x: h[0] * k, y: h[1] * k };
}
// How far from the Sun each planet was drawn last (shares of the width): the rides and the camera aim at the planet
// where it stands, not at the mean of its orbit.
var _orreryDrawnR = {};

// Each orbit as the drawing shows it: its own ellipse squeezed like everything else, so Mercury and Mars show the shape
// of theirs and every planet stands on its line. Worked out once a month (the 3D view redraws its own as often).
var _ORR_ORBIT_SEGMENTS = 120, _ORR_ORBIT_REUSE_DAYS = 30;
var _orreryOrbitCache = {};
function _orreryOrbitPoints(name, T) {
  var day = T * DAYS_PER_CENTURY_ORR, c = _orreryOrbitCache[name];
  if (c && Math.abs(c.day - day) < _ORR_ORBIT_REUSE_DAYS) return c.pts;
  var o = _planetOrbit(name, T), b = o.a * Math.sqrt(1 - o.e * o.e), pts = new Float32Array(2 * (_ORR_ORBIT_SEGMENTS + 1));
  for (var i = 0; i <= _ORR_ORBIT_SEGMENTS; i++) {
    var E = 2 * Math.PI * i / _ORR_ORBIT_SEGMENTS, h = _orbitToEcliptic(o, o.a * (Math.cos(E) - o.e), b * Math.sin(E));
    var off = _orreryDrawnOffset([h.x, h.y, h.z]);
    pts[2 * i] = off.x; pts[2 * i + 1] = off.y;
  }
  _orreryOrbitCache[name] = { day: day, pts: pts };
  return pts;
}
function _orreryPaintOrbits(ctx, cx, cy, W, T, u, names, alpha) {
  ctx.strokeStyle = 'rgba(255,255,255,' + (alpha || 0.07) + ')';
  ctx.lineWidth = 0.7 * u;
  for (var i = 0; i < names.length; i++) {
    var pts = _orreryOrbitPoints(names[i], T);
    ctx.beginPath();
    for (var k = 0; k < pts.length; k += 2) {
      if (k) ctx.lineTo(cx + pts[k] * W, cy - pts[k + 1] * W); else ctx.moveTo(cx + pts[0] * W, cy - pts[1] * W);
    }
    ctx.closePath();
    ctx.stroke();
  }
}
// `discR` (optional): the disc's radius when another drawing sizes it (the 3D view's marks and minimap put the Sun on
// their planets' scale); its haze keeps the orrery's proportion to the disc.
var _ORR_SUN_R = 0.022, _ORR_SUN_HAZE = 0.14;
function _orreryPaintSun(ctx, cx, cy, W, discR) {
  var sunR = discR || W * _ORR_SUN_R, hazeR = sunR * _ORR_SUN_HAZE / _ORR_SUN_R;

  // Wide outer haze
  var haze = ctx.createRadialGradient(cx, cy, 0, cx, cy, hazeR);
  haze.addColorStop(0, 'rgba(255,210,100,0.10)');
  haze.addColorStop(0.2, 'rgba(255,180,60,0.04)');
  haze.addColorStop(0.6, 'rgba(255,150,40,0.01)');
  haze.addColorStop(1, 'transparent');
  ctx.fillStyle = haze;
  ctx.beginPath(); ctx.arc(cx, cy, hazeR, 0, Math.PI * 2); ctx.fill();

  // Inner corona
  var corona = ctx.createRadialGradient(cx, cy, 0, cx, cy, sunR * 4);
  corona.addColorStop(0, 'rgba(255,240,200,0.25)');
  corona.addColorStop(0.3, 'rgba(255,200,100,0.10)');
  corona.addColorStop(0.7, 'rgba(255,160,60,0.03)');
  corona.addColorStop(1, 'transparent');
  ctx.fillStyle = corona;
  ctx.beginPath(); ctx.arc(cx, cy, sunR * 4, 0, Math.PI * 2); ctx.fill();

  // Sun disc
  var sd = ctx.createRadialGradient(cx, cy, 0, cx, cy, sunR);
  sd.addColorStop(0, '#fffff4');
  sd.addColorStop(0.4, '#fff0c0');
  sd.addColorStop(0.8, '#ffc840');
  sd.addColorStop(1, '#e08820');
  ctx.fillStyle = sd;
  ctx.beginPath(); ctx.arc(cx, cy, sunR, 0, Math.PI * 2); ctx.fill();

  return sunR;
}
// Returns each planet's place and size, in the drawing's px: [{ name, x, y, r, glowR? }].
// One planet as the orrery draws it, at (px, py) with radius pr (device px), lit from the Sun at (cx, cy): its halo,
// Saturn's rings, the shaded body and its few marks. The orrery's drawing and the 3D view's marks both use it.
function _orreryPaintPlanet(ctx, name, px, py, pr, cx, cy, dpr, u, opts) {
  var p = _PLANETS[name];
  // Glow halo
  var halo = ctx.createRadialGradient(px, py, pr * 0.5, px, py, pr * 2.5);
  halo.addColorStop(0, _hexToRgba(p.glow, 0.10));
  halo.addColorStop(1, 'transparent');
  ctx.fillStyle = halo;
  ctx.beginPath(); ctx.arc(px, py, pr * 2.5, 0, Math.PI * 2); ctx.fill();

  // Saturn's rings — drawn BEHIND planet body on far side, IN FRONT on near side
  if (p.rings) {
    ctx.save();
    ctx.translate(px, py);
    ctx.rotate(-0.4);
    // A-ring (outer)
    var ringGrad = ctx.createLinearGradient(-pr * 3, 0, pr * 3, 0);
    ringGrad.addColorStop(0, 'rgba(200,180,120,0.10)');
    ringGrad.addColorStop(0.3, 'rgba(210,190,140,0.35)');
    ringGrad.addColorStop(0.5, 'rgba(220,200,150,0.40)');
    ringGrad.addColorStop(0.7, 'rgba(210,190,140,0.35)');
    ringGrad.addColorStop(1, 'rgba(200,180,120,0.10)');
    ctx.strokeStyle = ringGrad;
    ctx.lineWidth = 2.5 * dpr;
    ctx.beginPath(); ctx.ellipse(0, 0, pr * 2.8, pr * 0.75, 0, 0, Math.PI * 2); ctx.stroke();
    // B-ring (inner, brighter)
    ctx.lineWidth = 2 * dpr;
    ctx.beginPath(); ctx.ellipse(0, 0, pr * 2.2, pr * 0.58, 0, 0, Math.PI * 2); ctx.stroke();
    // Cassini division (dark gap)
    ctx.strokeStyle = 'rgba(0,0,0,0.3)';
    ctx.lineWidth = 0.5 * dpr;
    ctx.beginPath(); ctx.ellipse(0, 0, pr * 2.5, pr * 0.66, 0, 0, Math.PI * 2); ctx.stroke();
    ctx.restore();
  }

  // Planet body — sphere with directional lighting from sun
  var lightAngle = Math.atan2(py - cy, px - cx);
  var hlX = px - Math.cos(lightAngle) * pr * 0.3;
  var hlY = py - Math.sin(lightAngle) * pr * 0.3;
  var pg = ctx.createRadialGradient(hlX, hlY, 0, px, py, pr);
  pg.addColorStop(0, _lighten(p.color, 50));
  pg.addColorStop(0.4, p.color);
  pg.addColorStop(1, _darken(p.color, 70));
  ctx.fillStyle = pg;
  ctx.beginPath(); ctx.arc(px, py, pr, 0, Math.PI * 2); ctx.fill();

  // Jupiter bands
  if (name === 'Jupiter') {
    ctx.save();
    ctx.beginPath(); ctx.arc(px, py, pr, 0, Math.PI * 2); ctx.clip();
    var bands = [-0.55, -0.25, 0.1, 0.4, 0.65];
    for (var bi = 0; bi < bands.length; bi++) {
      ctx.fillStyle = bi % 2 === 0 ? 'rgba(140,90,50,0.22)' : 'rgba(190,150,90,0.15)';
      ctx.fillRect(px - pr, py + bands[bi] * pr - pr * 0.06, pr * 2, pr * 0.12);
    }
    // Great Red Spot hint
    ctx.beginPath();
    ctx.ellipse(px + pr * 0.25, py + pr * 0.3, pr * 0.15, pr * 0.1, 0, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(180,80,50,0.20)';
    ctx.fill();
    ctx.restore();
  }

  // Earth — blue with green hints and white polar
  if (name === 'Earth') {
    ctx.save();
    ctx.beginPath(); ctx.arc(px, py, pr, 0, Math.PI * 2); ctx.clip();
    ctx.fillStyle = 'rgba(40,130,60,0.30)';
    ctx.beginPath(); ctx.ellipse(px - pr * 0.15, py - pr * 0.1, pr * 0.45, pr * 0.35, 0.3, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.ellipse(px + pr * 0.3, py + pr * 0.25, pr * 0.3, pr * 0.2, -0.2, 0, Math.PI * 2); ctx.fill();
    // Polar ice
    ctx.fillStyle = 'rgba(255,255,255,0.15)';
    ctx.beginPath(); ctx.ellipse(px, py - pr * 0.85, pr * 0.5, pr * 0.2, 0, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
  }

  // Mars — rusty with polar cap
  if (name === 'Mars') {
    ctx.save();
    ctx.beginPath(); ctx.arc(px, py, pr, 0, Math.PI * 2); ctx.clip();
    ctx.fillStyle = 'rgba(255,255,255,0.20)';
    ctx.beginPath(); ctx.ellipse(px, py - pr * 0.8, pr * 0.3, pr * 0.15, 0, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
  }

  // The Earth glow: a still halo that says the tap leads into the Earth
  // view, drawn only while that view exists.
  var glowR = 0;
  if (name === 'Earth' && !(opts && opts.plain) && _orreryEarthViewAvailable()) {
    glowR = pr * _EARTH_GLOW_SCALE;
    var eg = ctx.createRadialGradient(px, py, pr, px, py, glowR);
    eg.addColorStop(0, _hexToRgba(p.glow, 0));
    eg.addColorStop(0.45, _hexToRgba(p.glow, _EARTH_GLOW_ALPHA));
    eg.addColorStop(1, _hexToRgba(p.glow, 0));
    ctx.fillStyle = eg;
    ctx.beginPath(); ctx.arc(px, py, glowR, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.arc(px, py, glowR * _EARTH_RING_AT, 0, Math.PI * 2);
    ctx.strokeStyle = _hexToRgba(p.glow, _EARTH_RING_ALPHA);
    ctx.lineWidth = 0.8 * u; ctx.stroke();
  }

  var rec = { name: name, x: px / dpr, y: py / dpr, r: pr / dpr };
  if (glowR) rec.glowR = glowR / dpr;
  return rec;
}
function _orreryPaintPlanets(ctx, cx, cy, W, T, z, dpr, u, names, opts) {
  var out = [];
  for (var i = 0; i < names.length; i++) {
    var off = _orreryDrawnOffset(_orreryHelioAU(names[i], T));
    _orreryDrawnR[names[i]] = Math.sqrt(off.x * off.x + off.y * off.y);
    var px = cx + off.x * W;
    var py = cy - off.y * W;
    var p = _PLANETS[names[i]];
    var pr = p.vr * W; // planet radius as fraction of canvas
    out.push(_orreryPaintPlanet(ctx, names[i], px, py, pr, cx, cy, dpr, u, opts));
  }
  return out;
}

function _drawOrrery(canvas, dpr) {
  var ctx = canvas.getContext('2d');
  var W = canvas.width;
  var cx = W / 2, cy = W / 2;

  var simTime = _orrerySimTime();
  var JD = _dateToJD(simTime);
  var T = _jdToJulianCentury(JD);

  ctx.clearRect(0, 0, W, W);

  // Match page background
  ctx.fillStyle = '#0a0a0b';
  ctx.fillRect(0, 0, W, W);

  // Background stars — pre-computed positions, drawn every frame
  var bgStars = _ensureOrreryStars(W, dpr);
  for (var si = 0; si < bgStars.length; si++) {
    var st = bgStars[si];
    ctx.beginPath();
    ctx.arc(st.x, st.y, st.r, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(255,255,255,' + st.b.toFixed(3) + ')';
    ctx.fill();
  }

  var names = ['Mercury', 'Venus', 'Earth', 'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune'];

  // z: how far the view has glided out toward the probes (0 = clean planet view
  // at "now", 1 = full deep space after scrubbing years away).
  var z = _orreryDeepFactor();

  // Everything below the stars goes through the camera (the ride's follow and
  // zoom). `u` is one screen CSS px in world device px: strokes, text and
  // markers are sized in u so they stay crisp and constant while bodies and
  // distances scale with the zoom.
  _orreryCamStep(_orreryCamTarget(z, T));
  var cam = _orreryCam;
  var u = dpr / cam.zoom;
  ctx.save();
  ctx.setTransform(cam.zoom, 0, 0, cam.zoom, W / 2 - cam.x * W * cam.zoom, W / 2 - cam.y * W * cam.zoom);

  // Orbit rings — Apple Watch style: visible but understated
  _orreryPaintOrbits(ctx, cx, cy, W, T, u, names);

  // Faint labelled band helper (asteroid + Kuiper belts). Records each band's
  // annulus (CSS px) so the tap/hover hit-test can open its article.
  _orreryBeltZones = [];
  var _belt = function (auIn, auOut, fill, labelCol, label, key, labelKey) {
    var rIn = _orrR(auIn) * W, rOut = _orrR(auOut) * W, rMid = (rIn + rOut) / 2;
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, rOut, 0, Math.PI * 2);
    ctx.arc(cx, cy, rIn, 0, Math.PI * 2, true);
    ctx.fillStyle = fill; ctx.fill('evenodd');
    ctx.font = (7.5 * u) + 'px -apple-system, system-ui, sans-serif';
    ctx.fillStyle = labelCol; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(label, cx, cy - rMid);
    ctx.textBaseline = 'alphabetic';
    ctx.restore();
    if (key) _orreryBeltZones.push({ key: key, labelKey: labelKey, rIn: rIn / dpr, rOut: rOut / dpr });
  };

  // Asteroid belt — a faint band in the Mars–Jupiter gap.
  _belt(2.1, 3.3, 'rgba(200,190,170,0.06)', 'rgba(200,190,170,0.5)', t('alm_asteroid_belt'), 'belt:asteroid', 'alm_asteroid_belt');

  // Deep-space reference rings — fade in as the view eases out (z), giving the
  // probes something to be "beyond".
  if (z > 0.02) {
    ctx.save();
    ctx.globalAlpha = z;
    var _refRing = function (au, col, dash, label, key, labelKey) {
      var rr = _orrR(au) * W;
      ctx.save();
      ctx.beginPath(); ctx.arc(cx, cy, rr, 0, Math.PI * 2);
      ctx.strokeStyle = col; ctx.lineWidth = 0.8 * u;
      ctx.setLineDash(dash ? [3 * u, 4 * u] : []);
      ctx.stroke();
      if (label) {
        ctx.setLineDash([]);
        ctx.font = (8 * u) + 'px -apple-system, system-ui, sans-serif';
        ctx.fillStyle = col; ctx.textAlign = 'center';
        ctx.fillText(label, cx, cy - rr - 3 * u);
      }
      ctx.restore();
      // A thin ring (not a filled band) still gets a narrow hit zone around its
      // drawn line, same annulus scheme the belts use.
      if (key) {
        var ringTol = 4 * u;
        _orreryBeltZones.push({ key: key, labelKey: labelKey, rIn: (rr - ringTol) / dpr, rOut: (rr + ringTol) / dpr });
      }
    };
    _belt(_KUIPER_INNER_AU, _KUIPER_OUTER_AU, 'rgba(120,160,220,0.05)', 'rgba(150,180,230,0.55)', t('alm_kuiper_belt'), 'belt:kuiper', 'alm_kuiper_belt');
    _refRing(_HELIO_TERMINATION_AU, 'rgba(255,180,60,0.22)', true, null);
    _refRing(_HELIOPAUSE_AU, 'rgba(120,200,255,0.30)', true, t('alm_heliopause'), 'belt:heliopause', 'alm_heliopause');
    ctx.restore();
  }

  // Sun — large luminous glow, Apple Watch style
  var sunR = _orreryPaintSun(ctx, cx, cy, W);
  _orrerySunPos = { x: cx / dpr, y: cy / dpr, r: sunR / dpr }; // hover/tap hit zone (CSS px)

  // Planets — big, no labels, Apple Watch proportions
  _orreryPlanetPositions = _orreryPaintPlanets(ctx, cx, cy, W, T, z, dpr, u, names);

  // ── Interstellar probes — amber diamonds out past Neptune, revealed as the
  // view eases into deep space (z) where they have room to visibly crawl. ──
  _voyagerPositions = [];
  ctx.save();
  ctx.globalAlpha = z;
  for (var vi = 0; z > 0.02 && vi < _VOYAGERS.length; vi++) {
    var v = _VOYAGERS[vi];
    var dist = _voyagerDist(v, simTime);
    if (dist <= 0) continue; // pre-launch
    var angle = v.lon * DEG_TO_RAD;
    var visR = _orrR(dist) * W;
    var vx = cx + Math.cos(angle) * visR;
    // Match the planets' Y convention (cy − sin): the probes were mirrored
    // across the horizontal axis, plotting each one 2×longitude off.
    var vy = cy - Math.sin(angle) * visR;
    var vs = 2.5 * u;
    // Subtle amber glow
    var vGlow = ctx.createRadialGradient(vx, vy, 0, vx, vy, vs * 4);
    vGlow.addColorStop(0, 'rgba(255,180,60,0.15)');
    vGlow.addColorStop(1, 'transparent');
    ctx.fillStyle = vGlow;
    ctx.beginPath(); ctx.arc(vx, vy, vs * 4, 0, Math.PI * 2); ctx.fill();
    // Diamond shape (rotated square)
    ctx.save();
    ctx.translate(vx, vy);
    ctx.rotate(Math.PI / 4);
    ctx.fillStyle = '#ffb83c';
    ctx.fillRect(-vs, -vs, vs * 2, vs * 2);
    ctx.restore();
    // Small label
    ctx.font = (8 * u) + 'px -apple-system, system-ui, sans-serif';
    ctx.fillStyle = 'rgba(255,184,60,0.5)';
    ctx.textAlign = 'left';
    ctx.fillText(v.label || ('V' + (vi + 1)), vx + vs * 2.5, vy + vs * 0.5);
    _voyagerPositions.push({ name: v.name, x: vx / dpr, y: vy / dpr, r: vs * 1.5 / dpr, dist: dist, idx: vi });
  }
  ctx.restore();

  // ── Draw Hohmann transfer orbits + rockets (supports multiple simultaneous) ──
  for (var ri = 0; ri < _orreryRockets.length; ri++) {
    var rk = _orreryRockets[ri];
    var progress = Math.min(1, rk.elapsed / rk.duration);

    // Smooth visual-space path (_orreryRidePolar): the orrery uses compressed
    // distances, so a physical Kepler ellipse looks warped; a cosine-eased
    // radius is tangent to both orbits at the ends, like a real transfer.
    var earthVisR = _orreryPlanetR('Earth') * W;
    var targetVisR = _orreryPlanetR(rk.target) * W;

    // Draw transfer path (fades after arrival)
    var pathAlpha = (rk.pathFade !== undefined ? rk.pathFade : 1) * 0.18;
    if (pathAlpha > 0.001) {
      ctx.save();
      ctx.setLineDash([4 * u, 6 * u]);
      ctx.strokeStyle = 'rgba(255,180,60,' + pathAlpha.toFixed(3) + ')';
      ctx.lineWidth = 1 * u;
      ctx.beginPath();
      for (var ai = 0; ai <= 80; ai++) {
        var pt = _orreryRideScreen(rk, ai / 80, earthVisR, targetVisR, cx, cy);
        if (ai === 0) ctx.moveTo(pt.x, pt.y); else ctx.lineTo(pt.x, pt.y);
      }
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.restore();
    }

    // In-flight rocket
    if (!rk.arrived) {
      var rp = _orreryRideScreen(rk, progress, earthVisR, targetVisR, cx, cy);
      var rkX = rp.x, rkY = rp.y;

      // Trail
      rk.trail.push({ x: rkX, y: rkY, age: 0 });
      for (var ti = rk.trail.length - 1; ti >= 0; ti--) {
        rk.trail[ti].age++;
        if (rk.trail[ti].age > 80) rk.trail.splice(ti, 1);
      }
      for (var ti = 0; ti < rk.trail.length; ti++) {
        var dot = rk.trail[ti];
        var tAlpha = (1 - dot.age / 80) * 0.55;
        var tR2 = (1 - dot.age / 80) * 2.5 * u;
        ctx.beginPath(); ctx.arc(dot.x, dot.y, tR2, 0, Math.PI * 2);
        ctx.fillStyle = 'rgba(255,180,60,' + tAlpha.toFixed(3) + ')';
        ctx.fill();
      }

      // Heading
      var rpPrev = _orreryRideScreen(rk, Math.max(0, progress - 0.005), earthVisR, targetVisR, cx, cy);
      var hdx = rkX - rpPrev.x, hdy = rkY - rpPrev.y;
      var heading = Math.atan2(-hdy, hdx);

      // Exhaust glow
      var exBX = rkX - Math.cos(heading) * 6 * u;
      var exBY = rkY + Math.sin(heading) * 6 * u;
      var exGlow = ctx.createRadialGradient(exBX, exBY, 0, exBX, exBY, 10 * u);
      exGlow.addColorStop(0, 'rgba(255,200,80,0.35)');
      exGlow.addColorStop(0.5, 'rgba(255,140,40,0.12)');
      exGlow.addColorStop(1, 'transparent');
      ctx.fillStyle = exGlow;
      ctx.beginPath(); ctx.arc(exBX, exBY, 10 * u, 0, Math.PI * 2); ctx.fill();

      // Rocket body + flame
      ctx.save();
      ctx.translate(rkX, rkY);
      ctx.rotate(-heading + Math.PI / 2);
      ctx.fillStyle = '#fff';
      ctx.beginPath();
      ctx.moveTo(0, -5 * u);
      ctx.lineTo(-2.2 * u, 3.5 * u);
      ctx.lineTo(2.2 * u, 3.5 * u);
      ctx.closePath();
      ctx.fill();
      var flameLen = (7 + Math.random() * 4) * u;
      ctx.fillStyle = 'rgba(255,160,40,0.85)';
      ctx.beginPath();
      ctx.moveTo(-1.5 * u, 3.5 * u); ctx.lineTo(0, flameLen); ctx.lineTo(1.5 * u, 3.5 * u);
      ctx.closePath(); ctx.fill();
      ctx.fillStyle = 'rgba(255,240,180,0.6)';
      ctx.beginPath();
      ctx.moveTo(-0.8 * u, 3.5 * u); ctx.lineTo(0, flameLen * 0.6); ctx.lineTo(0.8 * u, 3.5 * u);
      ctx.closePath(); ctx.fill();
      ctx.restore();
      // No days label beside the rocket: the transit slider's readout, just
      // below the canvas, says the same (and the label sat on the trail).
    }

    // Arrived — orbiting target planet
    if (rk.arrived) {
      var targetPos = null;
      for (var pi = 0; pi < _orreryPlanetPositions.length; pi++) {
        if (_orreryPlanetPositions[pi].name === rk.target) { targetPos = _orreryPlanetPositions[pi]; break; }
      }
      if (targetPos) {
        var tpx = targetPos.x * dpr, tpy = targetPos.y * dpr;
        var glowColor = _PLANETS[rk.target] ? _PLANETS[rk.target].glow : '#ffffff';

        if (rk.arrivalGlow > 0) {
          var glowR = (targetPos.r * dpr + 25 * u) * rk.arrivalGlow;
          ctx.beginPath(); ctx.arc(tpx, tpy, glowR * 0.8, 0, Math.PI * 2);
          ctx.strokeStyle = _hexToRgba(glowColor, 0.4 * rk.arrivalGlow);
          ctx.lineWidth = 2 * u; ctx.stroke();
          var arrGlow = ctx.createRadialGradient(tpx, tpy, targetPos.r * dpr * 0.5, tpx, tpy, glowR);
          arrGlow.addColorStop(0, _hexToRgba(glowColor, 0.5 * rk.arrivalGlow));
          arrGlow.addColorStop(0.4, _hexToRgba(glowColor, 0.2 * rk.arrivalGlow));
          arrGlow.addColorStop(1, 'transparent');
          ctx.fillStyle = arrGlow;
          ctx.beginPath(); ctx.arc(tpx, tpy, glowR, 0, Math.PI * 2); ctx.fill();
          for (var si = 0; si < 8; si++) {
            var sa = (si / 8) * Math.PI * 2 + rk.arrivalGlow * 3;
            var sd = glowR * (0.5 + 0.5 * rk.arrivalGlow);
            ctx.beginPath(); ctx.arc(tpx + Math.cos(sa) * sd, tpy + Math.sin(sa) * sd, 1.5 * u * rk.arrivalGlow, 0, Math.PI * 2);
            ctx.fillStyle = _hexToRgba(glowColor, 0.6 * rk.arrivalGlow); ctx.fill();
          }
        }

        // Rocket orbits the planet — small circular orbit, no flame
        var orbitDist = (targetPos.r * dpr + 8 * u);
        var orbAngle = rk.orbitAngle || 0;
        var orbX = tpx + Math.cos(orbAngle) * orbitDist;
        var orbY = tpy + Math.sin(orbAngle) * orbitDist;

        ctx.beginPath(); ctx.arc(tpx, tpy, orbitDist, 0, Math.PI * 2);
        ctx.strokeStyle = 'rgba(255,255,255,0.08)';
        ctx.lineWidth = 0.5 * u; ctx.stroke();

        var orbHeading = orbAngle + Math.PI / 2;
        ctx.save();
        ctx.translate(orbX, orbY);
        ctx.rotate(-orbHeading + Math.PI / 2);
        ctx.fillStyle = '#ddd';
        ctx.beginPath();
        ctx.moveTo(0, -4 * u);
        ctx.lineTo(-1.8 * u, 3 * u);
        ctx.lineTo(1.8 * u, 3 * u);
        ctx.closePath();
        ctx.fill();
        ctx.restore();
      }
    }
  }

  ctx.restore(); // the camera
}

// The orrery has no clock of its own: it draws the moment the page shows (_almFocusInstant), at the page's pace. Its
// loop (_orreryAnimate) runs only for what moves by itself: the opening spin (the scenery) and the rockets' glow and orbits.
var _orreryPlaying = false;

// The opening spin: planets turn fast on their own so the page opens alive, until the clock is touched. It is scenery,
// an offset on the drawn moment, never the page's own. Reduced motion, it holds still.
var ORRERY_SCENERY_SPEED = 100000;
var _orreryScenery = false;
var _orrerySceneryMs = 0;

var _orreryLastFrame = 0;        // last rAF timestamp

// The one moment every orrery consumer reads (planet draw, rocket launches, the Voyager card).
function _orrerySimTime() { return _almFocusInstant().getTime() + _orrerySceneryMs; }

// The clock was set by someone (the slider, a typed date, a calendar day, a ride): the scenery has done its part.
function _orreryClockTouched() {
  _orreryScenery = false;
  _orrerySceneryMs = 0;
  _orreryAutoTransit = false;
}

// Travel-tick visibility gate. The orrery lives well below the fold, so most
// scrubbing happens with it offscreen — measured in headless Chromium, gating
// those paints is the difference between 48fps and 60fps on a fast throw
// (_drawOrrery builds belt/ring gradients per frame). IntersectionObserver
// costs nothing per frame: no layout reads, just a flag flipped on scroll.
var _orreryInView = true;
var _orreryViewObs = null;

// Half-rate cap for travel repaints (~30Hz). _drawOrrery rebuilds belt/ring
// gradients every paint, and at full frame rate that alone dragged a fast
// throw from 60fps to ~33fps in headless profiling with the canvas on screen.
// At 30Hz the planet sweep still reads as continuous motion.
var _ORRERY_TRAVEL_TICK_MS = 28;

// Canvas-tier hook for _almTravelLive: while the orrery's own rAF loop runs it
// already repaints with the moving focus every frame (via _orrerySimTime), so
// this only paints when the loop is parked (speed at 1×) and the canvas is
// actually on screen — throttled via the shared travel throttle so the cadence
// resets on settle like every other tier. _orrerySyncToFocus paints the exact
// settled frame either way, so scrolling down after a throw never shows a
// stale sky.
function _orreryTravelTick() {
  if (_almanacOrreryRAF || !_orreryCanvas || !_orreryInView) return;
  _almTravelThrottled('orrery', _ORRERY_TRAVEL_TICK_MS, function () {
    _drawOrrery(_orreryCanvas, _orreryDpr);
    if (_voyagerCardIdx >= 0) _updateVoyagerCard();
  });
}

// Settle-time sync (called from _almRepaintFocus): a fresh frame for the settled moment even when the loop is parked.
function _orrerySyncToFocus() {
  if (!_almanacOrreryRAF && _orreryCanvas) _drawOrrery(_orreryCanvas, _orreryDpr);
}

// The orrery always shows the interstellar probes out past Neptune — the view
// sits at full "deep space" so they're always there and always creeping outward
// as the clock runs. (Kept as a factor, not a hard-coded scale, so the planet-
// vs-deep balance stays a one-line tuning knob.)
function _orreryDeepFactor() { return 1; }

// How far from the Sun a planet is drawn, as a share of the canvas width: where it was drawn last, else its orbit's mean.
function _orreryPlanetR(name) {
  return _orreryDrawnR[name] != null ? _orreryDrawnR[name] : _solarSqueeze(_PLANETS[name].a);
}

// The drawn radius of an arbitrary distance (rings, belts, probes), as a share of the canvas width.
function _orrR(au) { return _solarSqueeze(au); }

var _orreryRockets = [];         // all rocket missions (in-flight + orbiting)

var _orreryAutoTransit = false;  // true when rocket launch controls speed profile

var _orreryCanvas = null;        // cached DOM refs for RAF loop

var _orreryDpr = 1;

// Hohmann transfer transit time in days
// Half-period of transfer ellipse: t = (T/2) where T = a^(3/2) years (Kepler's 3rd law)
function _hohmannDays(r1, r2) {
  return (365.25 / 2) * Math.pow((r1 + r2) / 2, 1.5);
}

function _transitEffectiveSpeed(rk) {
  var p = Math.max(0, Math.min(1, rk.elapsed / rk.duration));
  var rampUp = _smoothstep(0, 0.05, p);
  var rampDown = 1 - _smoothstep(0.95, 1.0, p);
  var blend = Math.min(rampUp, rampDown);
  return rk.departSpeed + blend * (rk.cruiseSpeed - rk.departSpeed);
}

// How the orrery opens: spinning as scenery, or, where motion is reduced or the machine is slow, still until someone asks.
function _orreryStartState() {
  var still = typeof _almStill === 'function' && _almStill();
  _orreryScenery = !still;
  _orrerySceneryMs = 0;
  _orreryPlaying = _orreryScenery;
}

// Now: the rides end and the view comes home. The clock itself is the page's (_almBackToToday).
function _orreryClockReset(closing) {
  _orreryAutoTransit = false;
  _orreryScenery = false;
  _orrerySceneryMs = 0;
  _orreryRockets = [];
  _orreryPlaying = false;
  if (closing) return;
  _orreryShowTransit(false);
  _orreryUpdateRide();
  _orreryCamReset();
  if (_orreryCanvas) _drawOrrery(_orreryCanvas, _orreryDpr);
}

// A flight sets the clock's pace while it is auto-flown: slow off the pad, fast in the cruise, slow to arrive. The
// clock's loop asks each frame; at arrival the clock goes back to real time.
function _orreryRideTick() {
  if (!_orreryAutoTransit) return;
  var rk = _orreryGetActiveRocket();
  if (rk) rk.elapsed = _orreryRocketElapsed(rk);
  // Out of view the orrery's own loop is parked and never marks the arrival, so the clock's loop ends the ride too.
  if (rk && rk.elapsed < rk.duration) {
    _almRate = _transitEffectiveSpeed(rk);
  } else {
    _orreryAutoTransit = false;
    _almRate = 1;
  }
}
// A rocket's time in flight is the clock's distance from its launch: a rewind un-flies it, a pause holds it.
function _orreryRocketElapsed(rk) { return Math.max(0, _orrerySimTime() - rk._launchRealTime); }

function _orreryShowTransit(show) {
  var wrap = document.getElementById('orrery-transit-wrap');
  if (wrap) wrap.style.display = show ? 'flex' : 'none';
}

// Get the newest in-flight rocket (for transit slider control)
function _orreryGetActiveRocket() {
  for (var i = _orreryRockets.length - 1; i >= 0; i--) {
    if (!_orreryRockets[i].arrived) return _orreryRockets[i];
  }
  return null;
}

function _orreryTransitSlider(val) {
  var rk = _orreryGetActiveRocket();
  if (!rk) return;
  _orreryClockTouched();
  _almClockNudge(new Date(rk._launchRealTime + (val / 1000) * rk.duration));
  rk.elapsed = _orreryRocketElapsed(rk);
  _orreryUpdateTransitLabel();
  _orreryUpdateRide();
  if (!_orreryPlaying && _orreryCanvas) _drawOrrery(_orreryCanvas, _orreryDpr);
}

function _orreryUpdateTransitLabel() {
  var label = document.getElementById('orrery-transit-label');
  var slider = document.getElementById('orrery-transit-slider');
  var rk = _orreryGetActiveRocket();
  if (!label || !rk) return;
  // The ride panel just below names the ride's planet; the slider names its
  // own only when it holds an older rocket still in flight.
  var days = _orrFmtTransitDays(rk);
  label.textContent = rk === _orreryRide() ? days : _tp(rk.target) + ' · ' + days;
  if (slider) {
    slider.value = Math.round((rk.elapsed / rk.duration) * 1000);
  }
}

// The missions the ride panel does not describe: earlier rockets, still on
// their way or orbiting where they arrived. The ride (the newest) is the
// panel's, so a single flight lists nothing here.
function _orreryMissionHtml(rk) {
  var color = _PLANETS[rk.target] ? _PLANETS[rk.target].color : '#888';
  var html = '<div class="orrery-mission"><span style="color:' + color + '">●</span>';
  if (rk.arrived) return html + _almEsc(_tp(rk.target) + ' · ' + t('alm_orbiting')) + '</div>';
  var pct = Math.floor(Math.min(1, Math.max(0, rk.elapsed / rk.duration)) * 100);
  return html + _almEsc(t('alm_orr_ride_to', { planet: _tp(rk.target) })) +
    '<span class="orrery-mission-pct">' + _almEsc(_orrNum(pct, 'percent')) + '</span>' +
    '<span class="orrery-mission-days">' + _almEsc(_orrFmtTransitDays(rk)) + '</span></div>';
}

function _orreryUpdateMissions() {
  var el = document.getElementById('orrery-missions');
  if (!el) return;
  var html = '';
  for (var i = 0; i < _orreryRockets.length - 1; i++) html += _orreryMissionHtml(_orreryRockets[i]);
  // Called every frame: write only what changed.
  if (el._orrHtml !== html) { el.innerHTML = html; el._orrHtml = html; }
  el.style.display = html ? 'block' : 'none';
}

// ── The ride's readout and the twins (#orrery-ride, under the controls) ──
// Built once per ride panel and then only its text nodes change, so the twin
// slider keeps working while the readout updates every frame.
function _orreryRidePanelHtml() {
  var slider = _orreryTwinTrip, max = _TWIN_TRIPS.length - 1;
  return '<div class="orrery-ride-head"><span id="orrery-ride-where" class="orrery-ride-where"></span>' +
      '<span id="orrery-ride-dist" class="orrery-ride-dist"></span></div>' +
    '<div id="orrery-ride-delay" class="orrery-ride-delay"></div>' +
    // The message home is the answer; the twins and the light clock are behind one quiet link.
    '<button type="button" id="orrery-twin-link" class="orrery-twin-link" aria-expanded="' + _orreryTwinOpen + '" aria-controls="orrery-twin"' +
      ' onclick="_orreryTwinToggle()">' + _almEsc(t('alm_orr_twin_whatif')) + '</button>' +
    '<div class="orrery-twin" id="orrery-twin"' + (_orreryTwinOpen ? '' : ' hidden') + '>' +
      '<div class="orrery-twin-head"><span class="orrery-twin-title">' + _lterm('twin_paradox', _almEsc(t('alm_orr_twin_title'))) + '</span></div>' +
      '<div class="orrery-twin-ctl"><input id="orrery-twin-slider" type="range" min="0" max="' + max + '" value="' + slider + '"' +
        ' class="orrery-slider" aria-label="' + _almEsc(t('alm_orr_twin_whatif')) + '" oninput="_orreryTwinInput(this.value)" />' +
        '<span id="orrery-twin-speed" class="orrery-twin-speed"></span></div>' +
      '<div class="orrery-twin-clocks">' +
        '<div class="orrery-twin-clock"><span class="orrery-twin-lbl">' + _almEsc(t('alm_orr_twin_earth')) + '</span><span id="orrery-twin-earth" class="orrery-twin-val"></span></div>' +
        '<div class="orrery-twin-clock"><span class="orrery-twin-lbl">' + _almEsc(t('alm_orr_twin_ship')) + '</span><span id="orrery-twin-ship" class="orrery-twin-val"></span></div>' +
      '</div>' +
      '<div id="orrery-twin-note" class="orrery-twin-note"></div>' +
      '<div class="orrery-lc">' +
        '<div class="orrery-twin-head"><span class="orrery-twin-title">' + _lterm('time_dilation', _almEsc(t('alm_lc_title'))) + '</span>' +
          '<span id="orrery-lc-gamma" class="orrery-twin-speed"></span></div>' +
        '<div class="orrery-lc-labels"><span id="orrery-lc-rest"></span><span id="orrery-lc-moving"></span></div>' +
        '<canvas id="orrery-lc" class="orrery-lc-canvas" aria-hidden="true"></canvas>' +
        '<div id="orrery-lc-note" class="orrery-twin-note"></div>' +
      '</div>' +
    '</div>';
}

// ── The light clock, under the twins ──
// Two mirrors and a pulse of light between them: one tick is the light's trip
// up and back. Beside the clock at rest, the same clock flying at the twin
// slider's speed: its light must cover the longer, slanted path at the same
// speed c, so each tick takes gamma times as long. The gap between the mirrors
// is the same for both, and short enough that a whole moving tick fits.
var _LC_TICK_MS = 1600;      // one tick of the clock at rest, as drawn
var _LC_HEIGHT_PX = 84;
var _LC_PAD_PX = 12;
var _LC_MIRROR_PX = 9;       // half a mirror's width
var _LC_TRAIL_STEPS = 48;
var _orreryLcStart = 0;

// The photon's height (0 at the lower mirror, 1 at the upper) at a share p of a tick.
function _lcBounce(p) { p = p - Math.floor(p); return p < 0.5 ? p * 2 : 2 - p * 2; }

// Ticks each clock has made since the panel opened: the moving one's are gamma times as long.
function _lcTicks(ms, gamma) {
  return { rest: Math.floor(ms / _LC_TICK_MS), moving: Math.floor(ms / (_LC_TICK_MS * gamma)) };
}

function _orreryLightClock(beta, speedText, nowMs) {
  var cv = document.getElementById('orrery-lc');
  if (!cv || !cv.clientWidth) return;
  var dpr = window.devicePixelRatio || 1, w = cv.clientWidth, H = _LC_HEIGHT_PX;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(H * dpr); }
  var ctx = cv.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, H);
  var gamma = _lorentzFactor(beta), still = _orreryReduceMotion();
  if (!_orreryLcStart) _orreryLcStart = nowMs;
  var tickM = _LC_TICK_MS * gamma;
  // Motion reduced: one whole moving tick, drawn still.
  var el = still ? tickM : nowMs - _orreryLcStart;
  var rtl = document.documentElement.dir === 'rtl';
  var half = w / 2, areaW = half - 2 * _LC_PAD_PX;
  var L = Math.min(H - 2 * _LC_PAD_PX, areaW * 0.45 / Math.max(beta * gamma, 1e-12));
  var yLo = H / 2 + L / 2, yHi = H / 2 - L / 2;
  var restX0 = rtl ? half : 0, moveX0 = rtl ? 0 : half;
  var amber = (getComputedStyle(document.documentElement).getPropertyValue('--amber') || '#e0a030').trim();
  function mirrors(x) {
    ctx.strokeStyle = 'rgba(200,210,230,0.8)';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(x - _LC_MIRROR_PX, yHi); ctx.lineTo(x + _LC_MIRROR_PX, yHi);
    ctx.moveTo(x - _LC_MIRROR_PX, yLo); ctx.lineTo(x + _LC_MIRROR_PX, yLo);
    ctx.stroke();
  }
  function photon(x, y) {
    ctx.fillStyle = amber;
    ctx.beginPath(); ctx.arc(x, y, 3, 0, Math.PI * 2); ctx.fill();
  }
  // At rest: straight up and down.
  var rx = restX0 + half / 2;
  ctx.strokeStyle = 'rgba(224,160,48,0.25)'; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(rx, yHi); ctx.lineTo(rx, yLo); ctx.stroke();
  mirrors(rx);
  photon(rx, yLo - L * _lcBounce(still ? 0.25 : el / _LC_TICK_MS));
  // Moving at beta: the clock slides on at beta c, where c is the photon's
  // speed as drawn (2L a tick), and the light's path is the slanted one.
  var vx = beta * 2 * L / _LC_TICK_MS;
  var left = moveX0 + _LC_PAD_PX;
  function xAt(ms) { return left + ((vx * ms) % areaW + areaW) % areaW; }
  ctx.strokeStyle = 'rgba(224,160,48,0.45)';
  ctx.beginPath();
  var prev = null;
  for (var i = 0; i <= _LC_TRAIL_STEPS; i++) {
    var ms = el - tickM + tickM * i / _LC_TRAIL_STEPS;
    if (ms < 0) { prev = null; continue; }
    var px = xAt(ms), py = yLo - L * _lcBounce(ms / tickM);
    if (prev === null || px < prev) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    prev = px;
  }
  ctx.stroke();
  var mx = xAt(el);
  mirrors(mx);
  photon(mx, yLo - L * _lcBounce(el / tickM));
  var n = _lcTicks(el, gamma);
  // An equation reads left to right in any language (isolated from the page's direction).
  _orrSetText('orrery-lc-gamma', '\u2066\u03b3 = ' + _orrFmtGamma(gamma) + '\u2069');
  _orrSetText('orrery-lc-rest', t('alm_lc_rest') + (still ? '' : ' \u00b7 ' + t('alm_lc_ticks', { n: n.rest })));
  _orrSetText('orrery-lc-moving', t('alm_lc_moving', { v: speedText }) + (still ? '' : ' \u00b7 ' + t('alm_lc_ticks', { n: n.moving })));
  _orrSetText('orrery-lc-note', t('alm_lc_explain', { g: _orrFmtGamma(gamma) }));
}

function _orrSetText(id, s) {
  var e = document.getElementById(id);
  if (e && e.textContent !== s) e.textContent = s;
}

function _orreryUpdateRide() {
  var el = document.getElementById('orrery-ride');
  if (!el) return;
  var rk = _orreryRide();
  if (!rk) {
    if (el.style.display !== 'none') { el.style.display = 'none'; el.innerHTML = ''; }
    _orreryLcStart = 0;
    return;
  }
  if (!el.firstChild) { el.innerHTML = _orreryRidePanelHtml(); _orreryLcStart = 0; }
  el.style.display = 'block';
  var st = _orreryRideStatus(rk);
  var arrived = st.frac >= 1;
  var planet = _tp(rk.target);
  var span = _orrFmtSpan(st.delay);
  _orrSetText('orrery-ride-where', t(arrived ? 'alm_orr_arrived' : 'alm_orr_ride_to', { planet: planet }));
  _orrSetText('orrery-ride-dist', t('alm_orr_au_from_earth', { d: _orrFmtAU(st.au) }));
  _orrSetText('orrery-ride-delay', t(arrived ? 'alm_orr_msg_home_now' : 'alm_orr_msg_home', { t: span }));
  var tw = _orreryTwinClocks(rk, _orreryTwinTrip, st.frac);
  var whatIf = _orreryTwinTrip > 0, speed, lcBeta = tw.beta;
  if (whatIf) {
    speed = _orrFmtTopBeta(Math.sqrt(1 - 1 / (tw.peakGamma * tw.peakGamma)));
    _orrSetText('orrery-twin-speed', t('alm_orr_twin_whatif_at', { dest: t(_TWIN_TRIPS[_orreryTwinTrip].name), v: speed }));
    lcBeta = Math.min(tw.beta, _TWIN_MAX_BETA);
    speed = _orrFmtBeta(lcBeta);
  } else {
    speed = _orrNum(_orreryRealSpeedKmS(rk), 'kilometer-per-second');
    _orrSetText('orrery-twin-speed', t('alm_orr_twin_real', { v: speed }));
  }
  _orrSetText('orrery-twin-earth', _orrFmtSpan(tw.earth));
  _orrSetText('orrery-twin-ship', _orrFmtSpan(tw.ship));
  _orrSetText('orrery-twin-note', t('alm_orr_twin_explain', { lag: _orrFmtSpan(_orreryShownLag(tw)) }) +
    (whatIf ? ' ' + t('alm_orr_twin_burn') : ''));
  if (_orreryTwinOpen) _orreryLightClock(lcBeta, speed, performance.now());
}

function _orreryAnimate() {
  if (!_orreryPlaying || !_almanacOpen) {
    _almanacOrreryRAF = null;
    return;
  }
  // Out of view the loop parks, keeping _orreryLastFrame: the first frame back on screen takes the whole gap in one
  // step, so the scenery and the rockets' glow are where they would have been, and nothing woke the page meanwhile.
  if (!_orreryInView) { _almanacOrreryRAF = null; return; }
  var now = performance.now();
  var dt = now - _orreryLastFrame;
  _orreryLastFrame = now;
  // The scenery is ambient motion: its frames are timed for ZimiCap, and once they prove slow (or the level drops to
  // low) the spin holds where it is; the loop goes on only for rockets.
  if (_orreryScenery && typeof _almStill === 'function' && _almStill()) {
    _orreryScenery = false;
    if (!_orreryRockets.length) _orreryPlaying = false;
  } else if (_orreryScenery) {
    _orrerySceneryMs += dt * ORRERY_SCENERY_SPEED;
    if (typeof ZimiCap !== 'undefined' && typeof _skyMotionOk !== 'undefined' && _skyMotionOk) ZimiCap.paintedFrame(now);   // once the page has settled (almanac-sky.js)
  }

  // Update all rocket missions: where each is in its flight is the clock's, what glows and orbits is this loop's.
  var hasInFlight = false;
  for (var ri = 0; ri < _orreryRockets.length; ri++) {
    var rk = _orreryRockets[ri];
    rk.elapsed = _orreryRocketElapsed(rk);
    var prog = rk.elapsed / rk.duration;
    // Un-arrive if rewinding past arrival
    if (prog < 1 && rk.arrived) { rk.arrived = false; rk.pathFade = 1.0; }
    if (prog >= 1 && !rk.arrived) {
      rk.arrived = true;
      rk.arrivalGlow = 1.0;
      rk.orbitAngle = 0;
      rk.trail = [];
    }
    if (rk.arrived) {
      if (rk.arrivalGlow > 0) {
        rk.arrivalGlow -= dt / 1500;
        if (rk.arrivalGlow < 0) rk.arrivalGlow = 0;
      }
      if (rk.pathFade > 0) {
        rk.pathFade -= dt / 3000;
        if (rk.pathFade < 0) rk.pathFade = 0;
      }
      rk.orbitAngle += dt * 0.001;
    } else {
      hasInFlight = true;
    }
  }
  // Transit slider tracks the newest in-flight rocket
  var activeRocket = _orreryGetActiveRocket();
  if (activeRocket) {
    _orreryUpdateTransitLabel();
  }
  if (_orreryRockets.length > 0) _orreryShowTransit(hasInFlight);   // a rewind past an arrival brings the slider back
  _orreryUpdateMissions();
  _orreryUpdateRide();

  if (_orreryCanvas) _drawOrrery(_orreryCanvas, _orreryDpr);

  // Live-update Voyager stats card if open
  if (_voyagerCardIdx >= 0) _updateVoyagerCard();

  // One loop, ever: a start while the loop runs (the Almanac opening, a
  // resume, a ride) takes over the frame already asked for instead of
  // asking for a second.
  if (_almanacOrreryRAF) cancelAnimationFrame(_almanacOrreryRAF);
  _almanacOrreryRAF = requestAnimationFrame(_orreryAnimate);
}

function _orreryLaunchRocket(targetName) {
  if (targetName === 'Earth') return;
  _orreryMarkTried('fly');
  _orreryClockTouched();   // the flight is timed on the page's clock, so the scenery stops first

  var earthA = _PLANETS['Earth'].a;
  var targetA = _PLANETS[targetName].a;
  var transitDays = _hohmannDays(earthA, targetA);
  var transitMs = transitDays * MS_PER_DAY;

  // Compute launch and arrival positions
  var simNow = _orrerySimTime();
  var JD = _dateToJD(simNow);
  var T = _jdToJulianCentury(JD);
  var earthPos = _planetPosition('Earth', T);
  var launchAngle = Math.atan2(earthPos.y, earthPos.x);

  // Compute where the target planet will be at arrival time
  var arrivalJD = JD + transitDays;
  var T_arr = _jdToJulianCentury(arrivalJD);
  var targetPosArr = _planetPosition(targetName, T_arr);
  var arrivalAngle = Math.atan2(targetPosArr.y, targetPosArr.x);

  // Don't allow duplicate missions to the same planet
  for (var ri = _orreryRockets.length - 1; ri >= 0; ri--) {
    if (_orreryRockets[ri].target === targetName && !_orreryRockets[ri].arrived) {
      _orreryRockets.splice(ri, 1); // replace in-flight mission to same target
    }
  }
  // Speed profile: departure covers 2% of distance in ~1.5s, cruise covers 96% in ~9s
  var departSpeed = Math.max(10, Math.round(0.02 * transitMs / 1500));
  var cruiseSpeed = Math.max(departSpeed, Math.round(0.96 * transitMs / 9000));

  var rk = {
    target: targetName,
    earthOrbit: earthA,
    targetOrbit: targetA,
    duration: transitMs,
    elapsed: 0,
    launchAngle: launchAngle,
    arrivalAngle: arrivalAngle,
    outbound: targetA > earthA,
    arrived: false,
    arrivalGlow: 0,
    pathFade: 1.0,
    trail: [],
    _launchRealTime: simNow,
    departSpeed: departSpeed,
    cruiseSpeed: cruiseSpeed,
    // The ride's physics (AU): from Earth's distance from the Sun at launch to
    // the target's at arrival, and the straight line a what-if ship would fly.
    r0AU: earthPos.r,
    r1AU: targetPosArr.r,
    straightAU: _orreryDistanceFromEarthAU(targetName, simNow)
  };
  rk.pathAU = _orreryRidePathAU(rk);
  _orreryRockets.push(rk);
  _orreryShowTransit(true);
  _orreryUpdateTransitLabel();
  _orreryUpdateRide();

  // The clock sets out at the flight's own pace, and the flight keeps it (_orreryRideTick).
  _almClockSetRate(departSpeed);
  _orreryAutoTransit = true;
  if (!_orreryPlaying) {
    _orreryPlaying = true;
    _orreryLastFrame = performance.now();
    _orreryAnimate();
  }
}

var _PLANET_V0 = { Saturn: -8.88, Uranus: -7.19, Neptune: -6.87 };   // the outer planets: magnitude at 1 AU from both, full phase

// A planet's apparent magnitude from its distances in AU: to the Sun r, to
// the Earth delta, and the Earth's own from the Sun R. Mercury, Venus, Mars
// and Jupiter by Mallama and Hilton (2018, Astronomy and Computing 25): the
// distance term plus a polynomial in the phase angle (degrees) fitted to the
// planet's own brightness curve; the three distant planets, whose phase hardly
// changes, by their magnitude at 1 AU.
var _MALLAMA_MERCURY = [-0.613, 6.3280e-2, -1.6336e-3, 3.3644e-5, -3.4265e-7, 1.6893e-9, -3.0334e-12];
var _MALLAMA_VENUS = [-4.384, -1.044e-3, 3.687e-4, -2.814e-6, 8.938e-9];
var _MALLAMA_VENUS_NEAR_NEW = [236.05828, -2.81914, 8.39034e-3];   // beyond 163.7 degrees
var _MALLAMA_VENUS_NEAR_NEW_FROM = 163.7;
var _MALLAMA_MARS_LOW = [-1.601, 0.02267, -0.0001302], _MALLAMA_MARS_HIGH = [-0.367, -0.02573, 0.0003445], _MALLAMA_MARS_SPLIT = 50;
var _MALLAMA_JUPITER_LOW = [-9.395, -3.7e-4, 6.16e-4], _MALLAMA_JUPITER_SPLIT = 12;
function _polyAt(c, x) { var v = 0; for (var i = c.length - 1; i >= 0; i--) v = v * x + c[i]; return v; }
function _planetMagnitude(name, r, delta, R) {
  var cosPA = Math.max(-1, Math.min(1, (r * r + delta * delta - R * R) / (2 * r * delta))), a = Math.acos(cosPA) * 180 / Math.PI;
  var dist = 5 * Math.log10(r * delta);
  if (name === 'Mercury') return _polyAt(_MALLAMA_MERCURY, a) + dist;
  if (name === 'Venus') return (a > _MALLAMA_VENUS_NEAR_NEW_FROM ? _polyAt(_MALLAMA_VENUS_NEAR_NEW, a) : _polyAt(_MALLAMA_VENUS, a)) + dist;
  if (name === 'Mars') return _polyAt(a <= _MALLAMA_MARS_SPLIT ? _MALLAMA_MARS_LOW : _MALLAMA_MARS_HIGH, a) + dist;
  if (name === 'Jupiter') {
    if (a <= _MALLAMA_JUPITER_SPLIT) return _polyAt(_MALLAMA_JUPITER_LOW, a) + dist;
    var f = a / 180;
    return -9.428 - 2.5 * Math.log10(1 - 1.507 * f - 0.363 * f * f - 0.062 * f * f * f + 2.809 * Math.pow(f, 4) - 1.876 * Math.pow(f, 5)) + dist;
  }
  return _PLANET_V0[name] + dist;
}

var _VISIBLE_PLANETS = ['Mercury', 'Venus', 'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune'];
