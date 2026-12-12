// ── Almanac 3D maths: the ephemeris, the frames, the eclipses ──
// In order: the ephemeris (below), then the Earth view's maths (frames, geodesy, eclipses, what an element set's age allows), then
// the generated VSOP87D planet table. Everything is a pure function or a constant; the layer map is at the top of almanac-earth.js.
//
// Where the Sun, the Moon and the planets are:
// One source of positions for every Almanac view. Pure functions and tables:
// no WebGL, no DOM, no clock, so the numbers can be tested alone and the scenes
// on top (the Earth view, the live sky) can change
// without touching them. Loaded after almanac-orrery.js (its Keplerian planets,
// AU_KM) and before almanac-earth.js; the Julian Day
// helpers are almanac.js's, called only when a position is asked for.
//
//   Sun    VSOP87D (Bretagnon & Francou), apparent place of date: _aeSun
//   Moon   Meeus ch. 47, the full tables, apparent place of date: _aeMoon
//   Planets  JPL's approximate Keplerian elements (Standish): _planetHelio3D
//
// Two frames, one conversion between them:
//   of date    the true equator and equinox of the instant (what the Earth view
//              and the sky use: RA/Dec, sidereal time)
//   J2000      the heliocentric ecliptic of 2000 January 1.5 (what the flown
//              solar system draws: AU, x toward the J2000 equinox)
// _ephMoonGeoJ2000, _ephEarthHelioJ2000 and _ephBodyJ2000 are the J2000 frame;
// _ephEqOfDateToEclJ2000 and its inverse are the conversion.

// ── Constants and angles ──
var AE_ARCSEC_TO_DEG = 1 / 3600;
// Aberration of the Sun: the constant of aberration over the Sun's distance
// in AU (Meeus 25.10).
var AE_SUN_ABERRATION_ARCSEC = 20.4898;
// Moon mean distance, the constant of Meeus 47 (km).
var AE_MOON_MEAN_DIST_KM = 385000.56;
// The mean motions of Meeus 47.1-47.5, degrees per Julian century of TT, and
// the mean obliquity of Meeus 22.2 at J2000 and its rate (arcseconds). Named
// so the Almanac's Constants tables read the very numbers the Moon is built on.
var AE_MOON_MEAN_LON_RATE = 481267.88123421;   // the Moon's mean longitude
var AE_MOON_ELONG_RATE = 445267.1114034;       // its mean elongation from the Sun
var AE_SUN_ANOMALY_RATE = 35999.0502909;       // the Sun's mean anomaly
var AE_MOON_ANOMALY_RATE = 477198.8675055;     // the Moon's mean anomaly
var AE_MOON_ARGLAT_RATE = 483202.0175233;      // its argument of latitude
var AE_OBLIQUITY_J2000_ARCSEC = 23 * 3600 + 26 * 60 + 21.448;
var AE_OBLIQUITY_RATE_ARCSEC = -46.8150;

function _aeDeg(x) { return x * 180 / Math.PI; }
function _aeRad(x) { return x * Math.PI / 180; }
// A moment this near the real one is now: a visit marks a live clock by it, and a mode that shows history (a mission, the pad) leaves when the clock is put there.
var AE_NOW_TOL_MS = 120000;
function _aeIsNowMs(ms, nowMs) { return Math.abs(ms - nowMs) < AE_NOW_TOL_MS; }
function _aeNormDeg(x) { return ((x % 360) + 360) % 360; }
// The unit vector of a latitude and longitude (degrees) on a body: from orbit (the plumes) as well as on the ground (the terrain), so it lives here, not in the lazy terrain file.
function _aeUnitVec(lat, lon) {
  var la = lat * Math.PI / 180, lo = lon * Math.PI / 180, c = Math.cos(la);
  return [c * Math.cos(lo), c * Math.sin(lo), Math.sin(la)];
}

// TT - UT in days for a UT Julian Day. The Almanac's own Espenak-Meeus fit
// (almanac.js _cnDeltaTdays) when it is loaded, which it always is in the app.
function _aeDeltaTDays(jdUT) {
  return (typeof _cnDeltaTdays === 'function') ? _cnDeltaTdays(jdUT) : 0;
}

// ── Nutation and obliquity (Meeus ch. 22, the 0.5" series) ──
// T in Julian centuries of TT from J2000. Returns degrees.
function _aeNutation(T) {
  var omega = _aeRad(125.04452 - 1934.136261 * T);   // Moon's ascending node
  var Ls = _aeRad(280.4665 + 36000.7698 * T);        // Sun's mean longitude
  var Lm = _aeRad(218.3165 + 481267.8813 * T);       // Moon's mean longitude
  var dpsi = (-17.20 * Math.sin(omega) - 1.32 * Math.sin(2 * Ls) - 0.23 * Math.sin(2 * Lm) + 0.21 * Math.sin(2 * omega)) * AE_ARCSEC_TO_DEG;
  var deps = (9.20 * Math.cos(omega) + 0.57 * Math.cos(2 * Ls) + 0.10 * Math.cos(2 * Lm) - 0.09 * Math.cos(2 * omega)) * AE_ARCSEC_TO_DEG;
  // Mean obliquity of the ecliptic (Meeus 22.2).
  var eps0 = (AE_OBLIQUITY_J2000_ARCSEC + AE_OBLIQUITY_RATE_ARCSEC * T - 0.00059 * T * T + 0.001813 * T * T * T) / 3600;
  return { dpsi: dpsi, deps: deps, eps0: eps0, eps: eps0 + deps };
}

// Ecliptic (longitude, latitude, degrees) to equatorial RA/Dec (radians) for
// obliquity eps (degrees). Meeus 13.3 / 13.4.
function _aeEclipticToEquatorial(lonDeg, latDeg, epsDeg) {
  var l = _aeRad(lonDeg), b = _aeRad(latDeg), e = _aeRad(epsDeg);
  var ra = Math.atan2(Math.sin(l) * Math.cos(e) - Math.tan(b) * Math.sin(e), Math.cos(l));
  var dec = Math.asin(Math.sin(b) * Math.cos(e) + Math.cos(b) * Math.sin(e) * Math.sin(l));
  return { ra: ra, dec: dec };
}

// ── The Sun: the Earth's orbit from VSOP87 (version D), apparent place ──
// Meeus ch. 25's short series is good to ~30" against JPL DE421, which moves
// the Moon's shadow on the Earth by up to ~50 km. These are the largest terms
// of VSOP87D (Bretagnon & Francou 1988, IMCCE, file VSOP87D.ear), the fewest
// that keep L, B and R (as an angle) within 1" of the full series over
// 1500-2500, written here by scripts/build_vsop87.py, which truncates the
// other planets the same way (the generated block at the end of this file). Each term is [A, B, C]:
// A cos(B + C tau), tau in Julian millennia of TT from J2000; row i is
// multiplied by tau^i. Against JPL Horizons (DE440) at the missions' dates:
// tests/test_planets_vsop87.cjs.
var AE_VSOP_L = [
  [[1.75347045673,0,0],[.03341656456,4.669256804,6283.07585],[.00034894275,4.626102418,12566.1517],[.00003417571,2.828865796,3.5231183],[.00003497056,2.74411801,5753.3848849],[.00003135896,3.627670418,77713.7714681],[.00002676218,4.418083514,7860.4193924],[.00002342687,6.135162376,3930.2096962],[.00001273166,2.037096558,529.6909651],[.00001324292,.742463564,11506.7697698],[.00000901855,2.045054435,26.2983198],[.00001199167,1.109629443,1577.3435424],[.00000857223,3.50849157,398.1490034],[.00000779786,1.178826521,5223.6939198],[.0000099025,5.232681296,5884.9268466],[.00000753141,2.533390538,5507.5532387],[.00000505264,4.582925631,18849.22755],[.00000492379,4.205066399,775.5226113],[.00000356655,2.919541169,.0673103],[.00000284125,1.898690342,796.2980068],[.0000024281,.344811409,5486.7778432],[.00000317087,5.849019522,11790.6290887],[.00000271039,.314886076,10977.0788047],[.0000020616,4.806466061,2544.3144199],[.00000205385,1.869478137,5573.1428014],[.00000202261,2.457677955,6069.7767546],[.00000126184,1.083026302,20.7753955],[.00000155516,.833060738,213.2990954],[.00000115132,.645449117,.9803211],[.00000102851,.635998467,4694.0029547],[.00000101724,4.266798214,7.113547],[.00000099206,6.209929403,2146.1654165],[.00000132212,3.411182756,2942.4634233],[.00000097607,.681012723,155.4203994],[.00000085128,1.29870743,6275.962303],[.00000074651,1.755089162,5088.6288398],[.00000101895,.975692218,15720.8387849],[.00000084711,3.67080093,71430.6956181],[.00000073547,4.679265655,801.8209311],[.00000073874,3.503194432,3154.6870849],[.00000078756,3.036983131,12036.4607349],[.00000079637,1.807913307,17260.1546547],[.00000085803,5.983226313,161000.6857377],[.00000056963,2.78430398,6286.5989683],[.00000061148,1.81839811,7084.8967811],[.00000069627,.83297597,9437.7629349],[.00000056116,4.386948808,14143.4952424],[.00000062449,3.977638806,8827.3902699],[.00000051145,.283068645,5856.4776591],[.00000055577,3.470060091,6279.5527316],[.00000041036,5.368173514,8429.2412665],[.00000051605,1.33282747,1748.0164131],[.00000051992,.189149458,12139.5535091],[.00000049,.48735065,1194.4470102],[.000000392,6.16832995,10447.3878396],[.0000003677,6.041338593,10213.2855462],[.00000036596,2.569552386,1059.3819302],[.00000040938,2.398508817,19651.0484811]],
  [[6283.31966747491,0,0],[.00206058863,2.678234556,6283.07585],[.0000430343,2.635126504,12566.1517],[.00000425264,1.590469807,3.5231183],[.00000108977,2.96618002,1577.3435424],[.00000093478,2.592128354,18849.22755],[.00000119261,5.795574878,26.2983198]],
  [[.0005291887,0,0],[.00008719837,1.072096652,6283.07585],[.00000309125,.867288188,12566.1517]],
  [],
  [],
  []
];
var AE_VSOP_B = [
  [[.0000027962,3.19870156,84334.6615813]],
  [],
  [],
  [],
  []
];
var AE_VSOP_R = [
  [[1.00013988799,0,0],[.01670699626,3.098463508,6283.07585],[.00013956023,3.055246096,12566.1517],[.0000308372,5.198466744,77713.7714681],[.00001628461,1.17387749,5753.3848849],[.00001575568,2.846852458,7860.4193924],[.00000924799,5.452922341,11506.7697698],[.00000542444,4.564091498,3930.2096962],[.0000047211,3.661000221,5884.9268466],[.0000032878,5.899836465,5223.6939198],[.00000345983,.963686177,5507.5532387],[.00000306784,.298671395,5573.1428014],[.00000174844,3.011936365,18849.22755],[.00000243189,4.273495362,11790.6290887],[.00000211829,5.847145403,1577.3435424],[.00000185752,5.021944472,10977.0788047],[.00000109835,5.055106363,5486.7778432],[.00000098316,.886813113,6069.7767546],[.00000086499,5.689597783,15720.8387849],[.00000085825,1.270837334,161000.6857377],[.00000062916,.921771088,529.6909651],[.00000057056,2.01374292,83996.8473181],[.00000064903,.272506138,17260.1546547],[.00000049384,3.245012404,2544.3144199],[.00000055736,5.241597989,71430.6956181],[.00000046963,2.578050704,775.5226113],[.00000044661,5.537158073,9437.7629349]],
  [[.00103018608,1.107489696,6283.07585],[.00001721238,1.064423014,12566.1517],[.00000702215,3.141592654,0]],
  [[.00004359385,5.784551337,6283.07585]],
  [],
  [],
  []
];
var AE_DAYS_PER_JULIAN_MILLENNIUM = 365250;
// VSOP's dynamical frame to FK5 (Meeus 32.3), arcseconds.
var AE_FK5_DLON_ARCSEC = -0.09033;
var AE_FK5_DLAT_ARCSEC = 0.03916;

function _aeVsopSum(series, tau) {
  var total = 0, tp = 1;
  for (var p = 0; p < series.length; p++) {
    var s = 0, row = series[p];
    for (var i = 0; i < row.length; i++) s += row[i][0] * Math.cos(row[i][1] + row[i][2] * tau);
    total += s * tp;
    tp *= tau;
  }
  return total;
}

// Geocentric apparent place of the Sun at jde (TT): RA/Dec (radians),
// ecliptic longitude (degrees), distance (km).
function _aeSun(jde) {
  var tau = (jde - JD_J2000) / AE_DAYS_PER_JULIAN_MILLENNIUM;
  var T = (jde - JD_J2000) / JULIAN_CENTURY;
  var R = _aeVsopSum(AE_VSOP_R, tau);                              // AU
  // The Sun is where the Earth is not: geocentric = heliocentric + 180 deg.
  var lon = _aeDeg(_aeVsopSum(AE_VSOP_L, tau)) + 180;
  var lat = -_aeDeg(_aeVsopSum(AE_VSOP_B, tau));
  var lp = _aeRad(lon - 1.397 * T - 0.00031 * T * T);
  lon += AE_FK5_DLON_ARCSEC * AE_ARCSEC_TO_DEG;
  lat += AE_FK5_DLAT_ARCSEC * AE_ARCSEC_TO_DEG * (Math.cos(lp) - Math.sin(lp));
  var nut = _aeNutation(T);
  lon += nut.dpsi - AE_SUN_ABERRATION_ARCSEC / R * AE_ARCSEC_TO_DEG;
  var eq = _aeEclipticToEquatorial(lon, lat, nut.eps);
  return { ra: eq.ra, dec: eq.dec, distKm: R * AU_KM, lon: _aeNormDeg(lon), nut: nut };
}

// ── The Moon (Meeus ch. 47, the full tables 47.A and 47.B) ──
// Rows: [D, M, M', F, sum-l coefficient (1e-6 deg), sum-r coefficient (1e-3 km)].
var AE_MOON_LR = [
  [0,0,1,0,6288774,-20905355],[2,0,-1,0,1274027,-3699111],[2,0,0,0,658314,-2955968],
  [0,0,2,0,213618,-569925],[0,1,0,0,-185116,48888],[0,0,0,2,-114332,-3149],
  [2,0,-2,0,58793,246158],[2,-1,-1,0,57066,-152138],[2,0,1,0,53322,-170733],
  [2,-1,0,0,45758,-204586],[0,1,-1,0,-40923,-129620],[1,0,0,0,-34720,108743],
  [0,1,1,0,-30383,104755],[2,0,0,-2,15327,10321],[0,0,1,2,-12528,0],
  [0,0,1,-2,10980,79661],[4,0,-1,0,10675,-34782],[0,0,3,0,10034,-23210],
  [4,0,-2,0,8548,-21636],[2,1,-1,0,-7888,24208],[2,1,0,0,-6766,30824],
  [1,0,-1,0,-5163,-8379],[1,1,0,0,4987,-16675],[2,-1,1,0,4036,-12831],
  [2,0,2,0,3994,-10445],[4,0,0,0,3861,-11650],[2,0,-3,0,3665,14403],
  [0,1,-2,0,-2689,-7003],[2,0,-1,2,-2602,0],[2,-1,-2,0,2390,10056],
  [1,0,1,0,-2348,6322],[2,-2,0,0,2236,-9884],[0,1,2,0,-2120,5751],
  [0,2,0,0,-2069,0],[2,-2,-1,0,2048,-4950],[2,0,1,-2,-1773,4130],
  [2,0,0,2,-1595,0],[4,-1,-1,0,1215,-3958],[0,0,2,2,-1110,0],
  [3,0,-1,0,-892,3258],[2,1,1,0,-810,2616],[4,-1,-2,0,759,-1897],
  [0,2,-1,0,-713,-2117],[2,2,-1,0,-700,2354],[2,1,-2,0,691,0],
  [2,-1,0,-2,596,0],[4,0,1,0,549,-1423],[0,0,4,0,537,-1117],
  [4,-1,0,0,520,-1571],[1,0,-2,0,-487,-1739],[2,1,0,-2,-399,0],
  [0,0,2,-2,-381,-4421],[1,1,1,0,351,0],[3,0,-2,0,-340,0],
  [4,0,-3,0,330,0],[2,-1,2,0,327,0],[0,2,1,0,-323,1165],
  [1,1,-1,0,299,0],[2,0,3,0,294,0],[2,0,-1,-2,0,8752]
];
// Rows: [D, M, M', F, sum-b coefficient (1e-6 deg)].
var AE_MOON_B = [
  [0,0,0,1,5128122],[0,0,1,1,280602],[0,0,1,-1,277693],[2,0,0,-1,173237],
  [2,0,-1,1,55413],[2,0,-1,-1,46271],[2,0,0,1,32573],[0,0,2,1,17198],
  [2,0,1,-1,9266],[0,0,2,-1,8822],[2,-1,0,-1,8216],[2,0,-2,-1,4324],
  [2,0,1,1,4200],[2,1,0,-1,-3359],[2,-1,-1,1,2463],[2,-1,0,1,2211],
  [2,-1,-1,-1,2065],[0,1,-1,-1,-1870],[4,0,-1,-1,1828],[0,1,0,1,-1794],
  [0,0,0,3,-1749],[0,1,-1,1,-1565],[1,0,0,1,-1491],[0,1,1,1,-1475],
  [0,1,1,-1,-1410],[0,1,0,-1,-1344],[1,0,0,-1,-1335],[0,0,3,1,1107],
  [4,0,0,-1,1021],[4,0,-1,1,833],[0,0,1,-3,777],[4,0,-2,1,671],
  [2,0,0,-3,607],[2,0,2,-1,596],[2,-1,1,-1,491],[2,0,-2,1,-451],
  [0,0,3,-1,439],[2,0,2,1,422],[2,0,-3,-1,421],[2,1,-1,1,-366],
  [2,1,0,1,-351],[4,0,0,1,331],[2,-1,1,1,315],[2,-2,0,-1,302],
  [0,0,1,3,-283],[2,1,1,-1,-229],[1,1,0,-1,223],[1,1,0,1,223],
  [0,1,-2,-1,-220],[2,1,-1,-1,-220],[1,0,1,1,-185],[2,-1,-2,-1,181],
  [0,1,2,1,-177],[4,0,-2,-1,176],[4,-1,-1,-1,166],[1,0,1,-1,-164],
  [4,0,1,-1,132],[1,0,-1,-1,-119],[4,-1,0,-1,115],[2,-2,0,1,107]
];
var AE_MOON_COEF_SCALE = 1e-6;   // table units: 1e-6 degree
var AE_MOON_DIST_SCALE = 1e-3;   // table units: 1e-3 km

// Geocentric apparent place of the Moon at jde (TT): RA/Dec (radians),
// ecliptic longitude/latitude (degrees) and distance (km).
function _aeMoon(jde) {
  var T = (jde - JD_J2000) / JULIAN_CENTURY;
  var T2 = T * T, T3 = T2 * T, T4 = T3 * T;
  var Lp = 218.3164477 + AE_MOON_MEAN_LON_RATE * T - 0.0015786 * T2 + T3 / 538841 - T4 / 65194000;   // mean longitude
  var D = 297.8501921 + AE_MOON_ELONG_RATE * T - 0.0018819 * T2 + T3 / 545868 - T4 / 113065000;     // mean elongation
  var M = 357.5291092 + AE_SUN_ANOMALY_RATE * T - 0.0001536 * T2 + T3 / 24490000;                     // Sun's mean anomaly
  var Mp = 134.9633964 + AE_MOON_ANOMALY_RATE * T + 0.0087414 * T2 + T3 / 69699 - T4 / 14712000;       // Moon's mean anomaly
  var F = 93.2720950 + AE_MOON_ARGLAT_RATE * T - 0.0036539 * T2 - T3 / 3526000 + T4 / 863310000;      // argument of latitude
  var A1 = 119.75 + 131.849 * T;      // action of Venus
  var A2 = 53.09 + 479264.290 * T;    // action of Jupiter
  var A3 = 313.45 + 481266.484 * T;   // flattening of the Earth
  var E = 1 - 0.002516 * T - 0.0000074 * T2;   // decreasing eccentricity of the Earth's orbit
  var Dr = _aeRad(D), Mr = _aeRad(M), Mpr = _aeRad(Mp), Fr = _aeRad(F);
  var sl = 0, sr = 0, sb = 0, i, row, arg, ef;
  for (i = 0; i < AE_MOON_LR.length; i++) {
    row = AE_MOON_LR[i];
    arg = row[0] * Dr + row[1] * Mr + row[2] * Mpr + row[3] * Fr;
    ef = Math.abs(row[1]) === 1 ? E : (Math.abs(row[1]) === 2 ? E * E : 1);
    sl += row[4] * ef * Math.sin(arg);
    sr += row[5] * ef * Math.cos(arg);
  }
  for (i = 0; i < AE_MOON_B.length; i++) {
    row = AE_MOON_B[i];
    arg = row[0] * Dr + row[1] * Mr + row[2] * Mpr + row[3] * Fr;
    ef = Math.abs(row[1]) === 1 ? E : (Math.abs(row[1]) === 2 ? E * E : 1);
    sb += row[4] * ef * Math.sin(arg);
  }
  sl += 3958 * Math.sin(_aeRad(A1)) + 1962 * Math.sin(_aeRad(Lp - F)) + 318 * Math.sin(_aeRad(A2));
  sb += -2235 * Math.sin(_aeRad(Lp)) + 382 * Math.sin(_aeRad(A3)) + 175 * Math.sin(_aeRad(A1 - F)) +
        175 * Math.sin(_aeRad(A1 + F)) + 127 * Math.sin(_aeRad(Lp - Mp)) - 115 * Math.sin(_aeRad(Lp + Mp));
  var nut = _aeNutation(T);
  var lon = _aeNormDeg(Lp + sl * AE_MOON_COEF_SCALE + nut.dpsi);
  var lat = sb * AE_MOON_COEF_SCALE;
  var eq = _aeEclipticToEquatorial(lon, lat, nut.eps);
  return { ra: eq.ra, dec: eq.dec, lon: lon, lat: lat, distKm: AE_MOON_MEAN_DIST_KM + sr * AE_MOON_DIST_SCALE };
}

// ── The Earth's turning (Meeus 12.4, and 12 for apparent time) ──
// Greenwich apparent sidereal time, radians, for a UT Julian Day. Nutation
// (the equation of the equinoxes) puts it on the same true equinox the Sun
// and Moon above are referred to.
function _aeGast(jdUT, nut) {
  var T = (jdUT - JD_J2000) / JULIAN_CENTURY;
  var gmst = 280.46061837 + 360.98564736629 * (jdUT - JD_J2000) + 0.000387933 * T * T - T * T * T / 38710000;
  return _aeRad(_aeNormDeg(gmst + nut.dpsi * Math.cos(_aeRad(nut.eps))));
}

// ── The small ephemeris and the great circle (low precision, for what needs no more) ──
// Days since J2000 at a JS time (UT, uncorrected).
function _aeDaysJ2000(ms) { return ms / MS_PER_DAY + JD_UNIX_EPOCH - JD_J2000; }
// The sidereal angle at an instant (radians): the low-precision formula (Meeus 12.3 first terms), the one the satellites' worker also carries.
function _aeGmst(ms) {
  return (((18.697374558 + 24.06570982441908 * _aeDaysJ2000(ms)) % 24 + 24) % 24) * 15 * DEG_TO_RAD;
}
// The Sun's direction (a unit vector, equatorial), to a few hundredths of a degree: all a shadow and a dark sky need.
function _aeSunUnit(ms) {
  var n = _aeDaysJ2000(ms);
  var L = (280.460 + 0.9856474 * n) * DEG_TO_RAD, g = (357.528 + 0.9856003 * n) * DEG_TO_RAD;
  var lam = L + (1.915 * Math.sin(g) + 0.020 * Math.sin(2 * g)) * DEG_TO_RAD, eps = (23.439 - 0.0000004 * n) * DEG_TO_RAD;
  return [Math.cos(lam), Math.cos(eps) * Math.sin(lam), Math.sin(eps) * Math.sin(lam)];
}
// The Sun's altitude (degrees) at a place (degrees, east positive) and instant, from the two above.
function _aeSunAlt(ms, lat, lon) {
  var th = _aeGmst(ms) + lon * DEG_TO_RAD, la = lat * DEG_TO_RAD, s = _aeSunUnit(ms);
  return Math.asin(Math.cos(la) * Math.cos(th) * s[0] + Math.cos(la) * Math.sin(th) * s[1] + Math.sin(la) * s[2]) / DEG_TO_RAD;
}
// The haversine distance (in R's unit) and the initial bearing (radians clockwise from north) from one place to another (degrees).
function _aeGreatCircle(la1, lo1, la2, lo2, R) {
  var p1 = la1 * DEG_TO_RAD, p2 = la2 * DEG_TO_RAD, dl = (lo2 - lo1) * DEG_TO_RAD;
  var a = Math.sin((p2 - p1) / 2) * Math.sin((p2 - p1) / 2) + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
  return { d: 2 * R * Math.asin(Math.min(1, Math.sqrt(a))), bearing: Math.atan2(Math.sin(dl) * Math.cos(p2), Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl)) };
}
// In a world's shadow cylinder: rel from its centre, sun a unit vector, R its radius.
function _aeInShadow(rel, sun, R) { var b = _aeDot(rel, sun); return b < 0 && _aeDot(rel, rel) - b * b < R * R; }

// A place in an orbit's plane (xv to perihelion) turned into the ecliptic by w, the node om and the inclination i (radians).
function _aeOrbitToEcl(xv, yv, w, om, i) {
  var cw = Math.cos(w), sw = Math.sin(w), co = Math.cos(om), so = Math.sin(om), ci = Math.cos(i), xp = xv * cw - yv * sw, yp = xv * sw + yv * cw;
  return [xp * co - yp * so * ci, xp * so + yp * co * ci, yp * Math.sin(i)];
}

// Unit vector (or scaled by r) from RA/Dec in radians.
function _aeEqVec(ra, dec, r) {
  var c = Math.cos(dec);
  return [r * c * Math.cos(ra), r * c * Math.sin(ra), r * Math.sin(dec)];
}

// ── Small vector helpers ──
function _aeDot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
function _aeAdd(a, b) { return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]; }
function _aeSub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
function _aeLen(a) { return Math.sqrt(_aeDot(a, a)); }
function _aeScale(a, s) { return [a[0] * s, a[1] * s, a[2] * s]; }
function _aeNorm(a) { return _aeScale(a, 1 / _aeLen(a)); }
function _aeCross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
function _aeBasisApply(f, v) { return [f.x[0] * v[0] + f.y[0] * v[1] + f.z[0] * v[2], f.x[1] * v[0] + f.y[1] * v[1] + f.z[1] * v[2], f.x[2] * v[0] + f.y[2] * v[1] + f.z[2] * v[2]]; }   // v from basis f ({x, y, z}) to its outer frame
// Angle between two directions, stable for tiny angles (atan2 of the cross and
// dot products; acos loses everything below ~1e-4 rad in float arithmetic).
function _aeAngle(a, b) { return Math.atan2(_aeLen(_aeCross(a, b)), _aeDot(a, b)); }

function _aeClamp(x, lo, hi) { return Math.max(lo, Math.min(hi, x)); }
// A three.js vector as an array; a unit vector's latitude and longitude (degrees).
function _aeXyz(v) { return [v.x, v.y, v.z]; }
function _aeLatLonOf(q) { return { lat: _aeDeg(Math.asin(_aeClamp(q[2], -1, 1))), lon: _aeDeg(Math.atan2(q[1], q[0])) }; }
function _aeEaseOut(p) { return 1 - Math.pow(1 - p, 3); }
// A flight speeds up, cruises and slows to arrive: cubic in and out.
// Zero speed and zero acceleration at both ends: a turn eased with it starts and stops without a step in its rate.
function _aeSmoother(p) { p = _aeClamp(p, 0, 1); return p * p * p * (p * (6 * p - 15) + 10); }
// The camera's up for a line of sight `dir` turned `rollDeg` from celestial
// north toward east. East on the sky, looking along dir, is north x dir.
function _aeViewUp(dir, rollDeg) {
  var d = _aeNorm(dir);
  var n = _aeSub([0, 0, 1], _aeScale(d, d[2]));
  if (_aeLen(n) < 1e-9) return [0, 0, 1];
  n = _aeNorm(n);
  var e = _aeCross(n, d), r = _aeRad(rollDeg);
  return _aeNorm([n[0] * Math.cos(r) + e[0] * Math.sin(r), n[1] * Math.cos(r) + e[1] * Math.sin(r), n[2] * Math.cos(r) + e[2] * Math.sin(r)]);
}
// `v` turned `ang` radians about the unit vector `axis` (Rodrigues).
function _aeRotateAbout(v, axis, ang) {
  var c = Math.cos(ang), sn = Math.sin(ang), k = _aeCross(axis, v), dk = _aeDot(axis, v) * (1 - c);
  return [v[0] * c + k[0] * sn + axis[0] * dk, v[1] * c + k[1] * sn + axis[1] * dk, v[2] * c + k[2] * sn + axis[2] * dk];
}
// ── A flight's open sky: where its up may turn ──
// A flight turns its up onto the view's own (north-up) only where neither the body it left nor the body it goes to is in the picture: the picture
// turned about a body is that body seen to turn over (Saturn, left from high above its rings, turned upside down as the flight swung away from it).
// A body (middle `c`, radius `r`) is in the picture of a camera at `pos` looking along unit `look` while some of it stands within AE_FLY_SEEN_RAD of
// the line of sight (wider than any screen's half-diagonal) and its radius looks at least AE_FLY_SEEN_SIN of its distance (smaller, a turn about it
// is not seen). AE_FLY_SKY_MIN: the least share of a flight worth turning in.
var AE_FLY_SEEN_RAD = _aeRad(35), AE_FLY_SEEN_SIN = Math.sin(_aeRad(1.5)), AE_FLY_SKY_MIN = 0.15;
function _aeFlightSees(c, r, pos, look) {
  var to = _aeSub(c, pos), n = _aeLen(to);
  if (n <= r) return true;
  return r >= n * AE_FLY_SEEN_SIN && Math.acos(_aeClamp(_aeDot(to, look) / n, -1, 1)) - Math.asin(r / n) < AE_FLY_SEEN_RAD;
}
// The planning pass's frames, each { p: how far through the flight, from, to: that body in the picture }: the stretch [start, end] from the last
// sight of the body left to the first lasting sight of the one arrived at, or null when it is too short to turn in (a hop with both in view).
function _aeFlightSky(steps) {
  var a = 0, b = 1, i;
  for (i = 0; i < steps.length; i++) if (steps[i].from) a = (steps[i + 1] || steps[i]).p;
  for (i = steps.length - 1; i >= 0 && steps[i].to; i--) b = steps[i].p;
  return b - a >= AE_FLY_SKY_MIN ? [a, b] : null;
}
// How far the turn has gone at `prog` through a flight whose open sky is `sky` (eased in and out, its rate without a step at either end).
function _aeFlightSkyW(sky, prog) { return _aeSmoother((prog - sky[0]) / (sky[1] - sky[0])); }

// ── Turning a vector (active rotations, right-handed) ──
function _aeRotX(v, ang) {
  var c = Math.cos(ang), s = Math.sin(ang);
  return [v[0], c * v[1] - s * v[2], s * v[1] + c * v[2]];
}
function _aeRotY(v, ang) {
  var c = Math.cos(ang), s = Math.sin(ang);
  return [c * v[0] + s * v[2], v[1], -s * v[0] + c * v[2]];
}
function _aeRotZ(v, ang) {
  var c = Math.cos(ang), s = Math.sin(ang);
  return [c * v[0] - s * v[1], s * v[0] + c * v[1], v[2]];
}

// ── One frame: the heliocentric ecliptic of J2000, AU ──
// Moving between the two frames takes the Lieske / IAU 2006 precession angles
// (Meeus 21.2: zeta, z, theta from J2000, arcseconds, as polynomial coefficients
// in T Julian centuries), the mean obliquity of date, and the nutation that the
// apparent places above carry. The equator and the ecliptic of J2000 are one
// turn apart by the J2000 obliquity.
var EPH_OBLIQUITY_DEG = AE_OBLIQUITY_J2000_ARCSEC / 3600;
var EPH_PREC_ZETA = [2306.2181, 0.30188, 0.017998];    // arcseconds: T, T^2, T^3
var EPH_PREC_Z = [2306.2181, 1.09468, 0.018203];
var EPH_PREC_THETA = [2004.3109, -0.42665, -0.041833];

function _ephPrecAngle(c, T) { return _aeRad((c[0] * T + c[1] * T * T + c[2] * T * T * T) * AE_ARCSEC_TO_DEG); }

// A vector on the mean equator of J2000 -> the mean equator of date (T from J2000, centuries), and back.
function _ephPrecess(v, T) {
  return _aeRotZ(_aeRotY(_aeRotZ(v, _ephPrecAngle(EPH_PREC_ZETA, T)), -_ephPrecAngle(EPH_PREC_THETA, T)), _ephPrecAngle(EPH_PREC_Z, T));
}
function _ephUnprecess(v, T) {
  return _aeRotZ(_aeRotY(_aeRotZ(v, -_ephPrecAngle(EPH_PREC_Z, T)), _ephPrecAngle(EPH_PREC_THETA, T)), -_ephPrecAngle(EPH_PREC_ZETA, T));
}

// A vector on the mean ecliptic and equinox of date -> the J2000 ecliptic, and back.
function _ephMeanEclDateToEclJ2000(v, T) {
  var eps0 = _aeRad(_aeNutation(T).eps0);
  return _aeRotX(_ephUnprecess(_aeRotX(v, eps0), T), -_aeRad(EPH_OBLIQUITY_DEG));
}
function _ephEclJ2000ToMeanEclDate(v, T) {
  var eps0 = _aeRad(_aeNutation(T).eps0);
  return _aeRotX(_ephPrecess(_aeRotX(v, _aeRad(EPH_OBLIQUITY_DEG)), T), -eps0);
}

// A vector on the true equator and equinox of date (what the Earth view and
// the sky use) -> the J2000 ecliptic, and back. jde is TT.
function _ephEqOfDateToEclJ2000(v, jde) {
  var T = (jde - JD_J2000) / JULIAN_CENTURY, nut = _aeNutation(T);
  var trueEcl = _aeRotX(v, -_aeRad(nut.eps));
  return _ephMeanEclDateToEclJ2000(_aeRotZ(trueEcl, -_aeRad(nut.dpsi)), T);
}
function _ephEclJ2000ToEqOfDate(v, jde) {
  var T = (jde - JD_J2000) / JULIAN_CENTURY, nut = _aeNutation(T);
  var trueEcl = _aeRotZ(_ephEclJ2000ToMeanEclDate(v, T), _aeRad(nut.dpsi));
  return _aeRotX(trueEcl, _aeRad(nut.eps));
}

// Spherical (longitude and latitude in degrees, radius) to a vector.
function _ephSphericalVec(lonDeg, latDeg, r) {
  var lo = _aeRad(lonDeg), la = _aeRad(latDeg);
  return [r * Math.cos(la) * Math.cos(lo), r * Math.cos(la) * Math.sin(lo), r * Math.sin(la)];
}

// The Moon from the Earth's centre, AU, J2000 ecliptic, at UT Julian Day jd:
// _aeMoon's apparent longitude and latitude of date, turned to J2000.
function _ephMoonGeoJ2000(jd) {
  var jde = jd + _aeDeltaTDays(jd), T = (jde - JD_J2000) / JULIAN_CENTURY, q = _aeMoon(jde);
  var trueEcl = _ephSphericalVec(q.lon, q.lat, q.distKm / AU_KM);
  return _ephMeanEclDateToEclJ2000(_aeRotZ(trueEcl, -_aeRad(_aeNutation(T).dpsi)), T);
}

// The Earth from the Sun, AU, J2000 ecliptic: VSOP87D's heliocentric longitude,
// latitude and radius (the Sun's place above, the other way round), mean equinox
// of date turned back to J2000. The Earth itself, not the Earth-Moon barycentre
// the planets' Keplerian elements describe (4700 km off).
function _ephEarthHelioJ2000(jd) {
  var jde = jd + _aeDeltaTDays(jd), tau = (jde - JD_J2000) / AE_DAYS_PER_JULIAN_MILLENNIUM;
  var v = _ephSphericalVec(_aeDeg(_aeVsopSum(AE_VSOP_L, tau)), _aeDeg(_aeVsopSum(AE_VSOP_B, tau)), _aeVsopSum(AE_VSOP_R, tau));
  return _ephMeanEclDateToEclJ2000(v, (jde - JD_J2000) / JULIAN_CENTURY);
}

// A planet from the Sun, AU, J2000 ecliptic: VSOP87D (the generated block at the end of this file), mean equinox of date turned
// back to J2000 as the Earth's is. null for a body the series does not hold.
function _ephPlanetHelioJ2000(name, jd) {
  var s = typeof EPH_VSOP87D !== 'undefined' && EPH_VSOP87D[name];
  if (!s) return null;
  var jde = jd + _aeDeltaTDays(jd), tau = (jde - JD_J2000) / AE_DAYS_PER_JULIAN_MILLENNIUM;
  var v = _ephSphericalVec(_aeDeg(_aeVsopSum(s[0], tau)), _aeDeg(_aeVsopSum(s[1], tau)), _aeVsopSum(s[2], tau));
  return _ephMeanEclDateToEclJ2000(v, (jde - JD_J2000) / JULIAN_CENTURY);
}

// The Earth (itself, not its barycentre with the Moon) or a planet from the Sun by VSOP87D, AU, J2000 ecliptic; null for what the
// series do not hold. What almanac-orrery.js _planetHelio3D returns once this file is here.
function _ephHelioPrecise(name, jd) {
  return name === 'Earth' ? _ephEarthHelioJ2000(jd) : _ephPlanetHelioJ2000(name, jd);
}

// A body from the Sun, AU, J2000 ecliptic: the one place every view draws it (the 3D view, the orrery, the sky). 'Sun', 'Earth'
// and 'Moon' from the series above, Mercury to Neptune from VSOP87D, a dwarf from its elements (almanac-orrery.js).
function _ephBodyJ2000(name, jd) {
  if (name === 'Sun') return [0, 0, 0];
  if (name === 'Earth') return _ephEarthHelioJ2000(jd);
  if (name === 'Moon') {
    var e = _ephEarthHelioJ2000(jd), m = _ephMoonGeoJ2000(jd);
    return [e[0] + m[0], e[1] + m[1], e[2] + m[2]];
  }
  var vs = _ephPlanetHelioJ2000(name, jd);
  if (vs) return vs;
  var p = _planetHelio3DKeplerFallback(name, _jdToJulianCentury(jd));
  return [p.x, p.y, p.z];
}

// ═══ The Earth view's maths: frames, geodesy, eclipses, satellite standing ═══
// Pure functions and constants the view and its modes read (one global scope with almanac-earth.js). No DOM, no GL: plain
// numbers in, plain numbers out, so tests/test_almanac_earth.cjs checks them against published values.

// ── Physical constants ──
// The AU, the speed of light and the day in seconds are the orrery's
// (almanac-orrery.js AU_KM, SPEED_OF_LIGHT_KM_S, SECONDS_PER_DAY); the
// Julian Day is almanac.js's _dateToJD. They share this global scope.
var AE_EARTH_RADIUS_KM = 6378.137;            // WGS84 equatorial radius
var AE_EARTH_FLATTENING = 1 / 298.257223563;  // WGS84
var AE_EARTH_E2 = AE_EARTH_FLATTENING * (2 - AE_EARTH_FLATTENING); // first eccentricity squared
var AE_MOON_RADIUS_KM = 1737.4;               // IAU mean radius
var AE_SUN_RADIUS_KM = 695700;                // IAU 2015 nominal solar radius
var AE_GM_EARTH = 398600.4418;                // km^3/s^2, WGS84 / IERS
// L_G: the rate by which a clock on the geoid (Earth's rotation included)
// runs slow against one far from the Earth, W0/c^2 (IAU 2000 Resolution B1.9).
var AE_L_G = 6.969290134e-10;
var AE_MICRO = 1e6;
var AE_NANO = 1e9;
// The Earth's shadow is wider than the solid Earth: the atmosphere blocks
// sunlight too. Chauvenet's rule enlarges it by 1/50 (Meeus ch. 54).
var AE_SHADOW_ENLARGE = 1.02;
// Everything the view draws for one instant, in scene units (Earth radii).
// ms is a JS time (UTC).
function _aeSceneAt(ms) {
  var jd = _dateToJD(ms);
  var jde = jd + _aeDeltaTDays(jd);
  var sun = _aeSun(jde), moon = _aeMoon(jde);
  return {
    ms: ms, jd: jd, jde: jde,
    sun: _aeEqVec(sun.ra, sun.dec, sun.distKm / AE_EARTH_RADIUS_KM),
    moon: _aeEqVec(moon.ra, moon.dec, moon.distKm / AE_EARTH_RADIUS_KM),
    sunEq: sun, moonEq: moon,
    gast: _aeGast(jd, sun.nut)
  };
}

// Where the Sun is drawn (AE_SUN_SHOW_DIST): its true direction, nearer.
function _aeSunShown(scene) {
  return _aeScale(_aeNorm(scene.sun), AE_SUN_SHOW_DIST);
}

// ── Geodesy (WGS84): Earth-fixed position <-> latitude and longitude ──
// Earth-fixed position (Earth radii) of a surface point, geodetic degrees.
function _aeGeodeticToFixed(latDeg, lonDeg) {
  var la = _aeRad(latDeg), lo = _aeRad(lonDeg);
  var N = 1 / Math.sqrt(1 - AE_EARTH_E2 * Math.sin(la) * Math.sin(la));
  return [N * Math.cos(la) * Math.cos(lo), N * Math.cos(la) * Math.sin(lo), N * (1 - AE_EARTH_E2) * Math.sin(la)];
}
// Geodetic latitude/longitude (degrees) of a point on the ellipsoid surface.
function _aeFixedToGeodetic(p) {
  var lon = _aeDeg(Math.atan2(p[1], p[0]));
  var lat = _aeDeg(Math.atan2(p[2], (1 - AE_EARTH_E2) * Math.sqrt(p[0] * p[0] + p[1] * p[1])));
  return { lat: lat, lon: lon };
}
// Scene position -> Earth-fixed, and back, for an instant's sidereal angle.
function _aeSceneToFixed(v, gast) { return _aeRotZ(v, -gast); }
function _aeFixedToScene(v, gast) { return _aeRotZ(v, gast); }

// Where a ray first meets the ellipsoid, or null. Scaling z by 1/(1-f) turns
// the ellipsoid into the unit sphere.
function _aeRayEllipsoid(origin, dir) {
  var k = 1 / (1 - AE_EARTH_FLATTENING);
  var o = [origin[0], origin[1], origin[2] * k], d = [dir[0], dir[1], dir[2] * k];
  var a = _aeDot(d, d), b = 2 * _aeDot(o, d), c = _aeDot(o, o) - 1;
  var disc = b * b - 4 * a * c;
  if (disc < 0) return null;
  var t = (-b - Math.sqrt(disc)) / (2 * a);
  if (t < 0) return null;
  return [origin[0] + t * dir[0], origin[1] + t * dir[1], origin[2] + t * dir[2]];
}

// (These two are the orbit view's own: the info corner reads the place under the picture's centre before the ground's code is in.)
// The point on the Earth with the Sun overhead: latitude = the Sun's
// declination, longitude from the Earth's turning.
function _aeSubsolarPoint(scene) {
  return _aeFixedToGeodeticDirection(_aeSceneToFixed(scene.sun, scene.gast));
}
// Latitude/longitude of the surface point straight below a direction (the
// geodetic point whose normal points along it).
function _aeFixedToGeodeticDirection(v) {
  var n = _aeNorm(v);
  return { lat: _aeDeg(Math.asin(n[2])), lon: _aeDeg(Math.atan2(n[1], n[0])) };
}

// ── Eclipses: how much of the Sun's disc a body covers ──
// Fraction of a disc of angular radius r1 covered by a disc of radius r2
// whose centre is d away (all in the same angular unit). Flat-disc geometry,
// fine at half a degree; the Sun's limb darkening is ignored. The GLSL twin
// in the view's shaders (AE_GLSL_OVERLAP) is this same formula.
function _aeDiscOverlap(r1, r2, d) {
  if (d >= r1 + r2) return 0;
  if (d <= Math.abs(r1 - r2)) return r2 >= r1 ? 1 : (r2 * r2) / (r1 * r1);
  var a1 = r1 * r1 * Math.acos(_aeClamp((d * d + r1 * r1 - r2 * r2) / (2 * d * r1), -1, 1));
  var a2 = r2 * r2 * Math.acos(_aeClamp((d * d + r2 * r2 - r1 * r1) / (2 * d * r2), -1, 1));
  var tri = 0.5 * Math.sqrt(Math.max(0, (-d + r1 + r2) * (d + r1 - r2) * (d - r1 + r2) * (d + r1 + r2)));
  return (a1 + a2 - tri) / (Math.PI * r1 * r1);
}

// Fraction of the Sun's light reaching `point` (scene units) with a body of
// radius `occR` at `occ` in the way. 1 = full sunlight, 0 = inside the umbra.
function _aeSunlightAt(point, sun, occ, occR) {
  var toSun = _aeSub(sun, point), toOcc = _aeSub(occ, point);
  var dSun = _aeLen(toSun), dOcc = _aeLen(toOcc);
  var rSun = Math.asin(Math.min(1, AE_SUN_RADIUS_KM / AE_EARTH_RADIUS_KM / dSun));
  var rOcc = Math.asin(Math.min(1, occR / dOcc));
  if (_aeDot(toSun, toOcc) <= 0) return 1;   // the body is behind the point
  return 1 - _aeDiscOverlap(rSun, rOcc, _aeAngle(toSun, toOcc));
}

var AE_MOON_RADIUS_RE = AE_MOON_RADIUS_KM / AE_EARTH_RADIUS_KM;
var AE_SUN_RADIUS_RE = AE_SUN_RADIUS_KM / AE_EARTH_RADIUS_KM;

// The Moon's shadow on the Earth. gamma: the shadow axis's least distance
// from the Earth's centre in Earth radii (Besselian gamma, signed north
// positive); hit: where the axis meets the ground (geodetic), or null when it
// passes the Earth by. umbra: the axis carries the umbra (total) rather than
// the antumbra (annular) at the Earth.
function _aeSolarShadow(scene) {
  var axis = _aeNorm(_aeSub(scene.moon, scene.sun));       // Sun -> Moon, the shadow's way
  var along = _aeDot(_aeScale(scene.moon, -1), axis);     // Earth centre's distance down the axis
  var closest = [scene.moon[0] + axis[0] * along, scene.moon[1] + axis[1] * along, scene.moon[2] + axis[2] * along];
  var gamma = _aeLen(closest) * (closest[2] >= 0 ? 1 : -1);
  var hitScene = _aeRayEllipsoid(scene.moon, axis);
  var hit = hitScene ? _aeFixedToGeodetic(_aeSceneToFixed(hitScene, scene.gast)) : null;
  // Umbra length: the cone of the Sun's and Moon's radii converges this far
  // behind the Moon (similar triangles).
  var sunMoon = _aeLen(_aeSub(scene.moon, scene.sun));
  var umbraLen = sunMoon * AE_MOON_RADIUS_RE / (AE_SUN_RADIUS_RE - AE_MOON_RADIUS_RE);
  var toGround = hitScene ? _aeLen(_aeSub(hitScene, scene.moon)) : along;
  return { gamma: gamma, hit: hit, umbra: toGround < umbraLen, axis: axis };
}

// The Earth's shadow on the Moon, in the classical geocentric angles (Meeus
// ch. 54, Chauvenet's 1/50 enlargement). gamma: the Moon centre's distance
// from the shadow axis in Earth radii; magnitudes: the fraction of the Moon's
// diameter inside the umbra and the penumbra (negative = clear of it).
function _aeLunarShadow(scene) {
  var dMoon = _aeLen(scene.moon), dSun = _aeLen(scene.sun);
  var piMoon = Math.asin(1 / dMoon);                    // Moon's horizontal parallax
  var piSun = Math.asin(1 / dSun);                      // Sun's horizontal parallax
  var sSun = Math.asin(AE_SUN_RADIUS_RE / dSun);        // Sun's semi-diameter
  var sMoon = Math.asin(AE_MOON_RADIUS_RE / dMoon);     // Moon's semi-diameter
  var umbraR = AE_SHADOW_ENLARGE * (piMoon + piSun - sSun);
  var penumbraR = AE_SHADOW_ENLARGE * (piMoon + piSun + sSun);
  var anti = _aeScale(_aeNorm(scene.sun), -1);
  var sep = _aeAngle(anti, scene.moon);                 // Moon centre from the shadow axis
  var axisDist = dMoon * Math.sin(sep);
  var north = _aeDot(_aeSub(_aeNorm(scene.moon), anti), [0, 0, 1]) >= 0 ? 1 : -1;
  return {
    gamma: axisDist * north,
    umbralMag: (umbraR + sMoon - sep) / (2 * sMoon),
    penumbralMag: (penumbraR + sMoon - sep) / (2 * sMoon),
    umbraR: umbraR, penumbraR: penumbraR, sMoon: sMoon, sep: sep
  };
}

// The instant (ms) near `ms` where f(ms) is least, by golden-section search
// over +/- spanMs. f must be unimodal there (an eclipse's axis distance is).
var AE_GOLDEN = (Math.sqrt(5) - 1) / 2;
var AE_MIN_SEARCH_TOL_MS = 1000;
function _aeMinimize(f, ms, spanMs) {
  var a = ms - spanMs, b = ms + spanMs;
  var c = b - AE_GOLDEN * (b - a), d = a + AE_GOLDEN * (b - a);
  var fc = f(c), fd = f(d);
  while (b - a > AE_MIN_SEARCH_TOL_MS) {
    if (fc < fd) { b = d; d = c; fd = fc; c = b - AE_GOLDEN * (b - a); fc = f(c); }
    else { a = c; c = d; fc = fd; d = a + AE_GOLDEN * (b - a); fd = f(d); }
  }
  return (a + b) / 2;
}

// Greatest eclipse near `ms`: the instant the shadow axis passes closest to
// the Earth's centre (solar) or the Moon's centre is closest to the Earth's
// shadow axis (lunar). Search +/- a day and a half, enough to cover the
// local-date slack of the Almanac's eclipse list.
var AE_ECLIPSE_SEARCH_MS = 1.5 * MS_PER_DAY;
function _aeGreatestEclipse(ms, solar) {
  var f = solar
    ? function (t) { return Math.abs(_aeSolarShadow(_aeSceneAt(t)).gamma); }
    : function (t) { return Math.abs(_aeLunarShadow(_aeSceneAt(t)).gamma); };
  // Coarse hourly scan first, then the golden section inside the best hour:
  // the guess can sit a day off the eclipse, and over three days the distance
  // need not fall steadily toward it from both ends.
  var best = ms, bestV = Infinity, step = MS_PER_DAY / 24;
  for (var t = ms - AE_ECLIPSE_SEARCH_MS; t <= ms + AE_ECLIPSE_SEARCH_MS; t += step) {
    var v = f(t);
    if (v < bestV) { bestV = v; best = t; }
  }
  return _aeMinimize(f, best, step);
}

// ── Satellites: the GPS clock's relativity ──
// A GPS satellite's clock against a clock on the ground, as fractional
// rates: gravity is weaker up there, so it runs fast by (W0 - GM/r)/c^2; it
// moves, so it runs slow by v^2/(2 c^2). r in km, v in km/s (inertial).
function _aeGpsClockRates(rKm, vKmS) {
  var c2 = SPEED_OF_LIGHT_KM_S * SPEED_OF_LIGHT_KM_S;
  var grav = AE_L_G - AE_GM_EARTH / (rKm * c2);
  var speed = -(vKmS * vKmS) / (2 * c2);
  return { grav: grav, speed: speed, net: grav + speed };
}
// Microseconds a day for a fractional rate, and the ranging error it becomes
// in a day if ignored (the clock error times the speed of light), km.
function _aeMicrosPerDay(rate) { return rate * SECONDS_PER_DAY * AE_MICRO; }
function _aeKmPerDay(rate) { return rate * SECONDS_PER_DAY * SPEED_OF_LIGHT_KM_S; }

// ── Satellites: what the data supports ──
// Elements are drawn only near the instant they describe. GPS orbits hold
// their shape for months at this scale. The ISS's orbit does too (SGP4 keeps
// its plane well), but drag and reboosts move its place along the orbit:
// past AE_ISS_EXACT_DAYS its dot fades and is labelled approximate, and past
// AE_ISS_DOT_DAYS, when that place could be anywhere round the orbit (2-3
// weeks of unmodelled reboosts), only the orbit is drawn, with a dated note.
var AE_SAT_WINDOW_DAYS = 180;
// Past that a GPS satellite keeps its dot, faded and marked approximate, rather than vanishing, out to AE_SAT_APPROX_DAYS. The window is SGP4's error growth: with no drag at 20,000 km
// what grows is the along-track error of the mean motion, about 1.5 km a day (the unmodelled slot changes of a constellation that keeps station add to it), so 1,100 days is about
// 1,650 km, a hundredth of the orbit's circumference, 0.26 Earth radii on the screen: still where the constellation was, to a dot's eye. Past it the planes have changed more than that
// (satellites retired, others launched) and nothing is drawn. The dot's strength falls in a straight line between the two.
var AE_SAT_APPROX_DAYS = 1100, AE_SAT_APPROX_ALPHA_FROM = 0.6, AE_SAT_APPROX_ALPHA_TO = 0.12;
function _aeSatApproxAlpha(ageDays) { return AE_SAT_APPROX_ALPHA_FROM + (AE_SAT_APPROX_ALPHA_TO - AE_SAT_APPROX_ALPHA_FROM) * _aeClamp((Math.abs(ageDays) - AE_SAT_WINDOW_DAYS) / (AE_SAT_APPROX_DAYS - AE_SAT_WINDOW_DAYS), 0, 1); }
var AE_ISS_EXACT_DAYS = 3;
var AE_ISS_DOT_DAYS = 14;
var AE_MINUTES_PER_DAY = 1440;
var AE_MS_PER_MINUTE = 60000;

// JS time of an element set's epoch, from satellite.js's Julian date.
function _aeSatEpochMs(satrec) { return (satrec.jdsatepoch - JD_UNIX_EPOCH) * MS_PER_DAY; }

// How an element set this many days from the displayed instant (either
// direction) is drawn: 'exact', 'approximate' (a faded dot), 'orbit' (the
// ISS's ring alone) or 'none'.
// `watched`: time running fast, or the view on the station. Then the ISS keeps its (approximate) dot past
// AE_ISS_DOT_DAYS: at an hour a second a fortnight passes in six minutes and the station went out like a light, and a
// flight to it had nothing to follow. Where along its orbit is the guess the faded dot and its label already own.
function _aeSatStanding(ageDays, isIss, watched) {
  var a = Math.abs(ageDays);
  if (a > AE_MOMENT_REF.elementDays && typeof _momActive === 'function' && _momActive()) return 'none';   // at a Moment, today's elements are not drawn at a date they do not describe (almanac-moments.js)
  if (!isIss) return a <= AE_SAT_WINDOW_DAYS ? 'exact' : a <= AE_SAT_APPROX_DAYS ? 'approximate' : 'none';
  if (a > AE_SAT_WINDOW_DAYS) return 'none';
  if (a <= AE_ISS_EXACT_DAYS) return 'exact';
  return a <= AE_ISS_DOT_DAYS || watched ? 'approximate' : 'orbit';
}

// SGP4 answers in TEME (true equator, mean equinox); the scene is on the
// true equinox, a turn of the equation of the equinoxes away. km -> Earth radii.
function _aeTemeToScene(pKm, eqeq) {
  return _aeScale(_aeRotZ(_aeXyz(pKm), eqeq), 1 / AE_EARTH_RADIUS_KM);
}
// The equation of the equinoxes (radians) for a scene.
function _aeEqEq(scene) {
  return _aeRad(scene.sunEq.nut.dpsi * Math.cos(_aeRad(scene.sunEq.nut.eps)));
}

// What is being eclipsed right now, for the status line: a solar eclipse
// while the Moon's penumbra touches the Earth, a lunar one while the Moon is
// in the Earth's penumbra. The penumbra's half-width at the Earth: the cone
// through the Sun's and Moon's limbs, crossed, widening past the Moon.
function _aeEclipseNow(scene) {
  var facing = _aeDot(scene.moon, scene.sun) > 0;
  if (facing) {
    var sol = _aeSolarShadow(scene);
    var sunMoon = _aeLen(_aeSub(scene.moon, scene.sun));
    var penHalf = AE_MOON_RADIUS_RE + (AE_SUN_RADIUS_RE + AE_MOON_RADIUS_RE) * _aeLen(scene.moon) / sunMoon;
    if (Math.abs(sol.gamma) < 1 + penHalf) return { solar: true, central: !!sol.hit, total: sol.umbra, hit: sol.hit };
    return null;
  }
  var lun = _aeLunarShadow(scene);
  if (lun.penumbralMag > 0) return { solar: false, total: lun.umbralMag >= 1, partial: lun.umbralMag > 0, umbralMag: lun.umbralMag };
  return null;
}

// ═══ GENERATED: VSOP87D planets (scripts/build_vsop87.py rewrites everything down to the END line) ═══
// The planets Mercury to Neptune from VSOP87D (Bretagnon and Francou 1988, A&A 202, 309; IMCCE), heliocentric longitude, latitude
// (radians) and radius (AU) in the ecliptic and equinox of date, each series [power of tau][term], a term [A, B, C] (almanac-3dmath.js _aeVsopSum):
// sum of A cos(B + C tau) times tau^power, tau in Julian millennia (TT) from J2000. Truncated by scripts/build_vsop87.py to the fewest
// terms within 1 arcsecond of the full series over 1500-2500 (the Nautical Almanac pages' span, almanac-reference.js, read them too). Read by almanac-3dmath.js _ephBodyJ2000 (the file this block ends).
// Generated: do not edit.
var EPH_VSOP87D = {
  Mercury: [[[[4.40250710144,0,0],[.40989414976,1.483020342,26087.9031416],[.05046294199,4.477854895,52175.8062831],[.00855346843,1.165203224,78263.7094247],[.00165590362,4.119691632,104351.6125663],[.00034561897,.779307658,130439.5157079],[.00007583476,3.713484005,156527.4188494],[.0000355974,1.512026694,1109.3785521],[.00001726012,.358322399,182615.321991],[.00001803463,4.103331784,5661.3320492],[.00001364682,4.599183187,27197.2816937],[.00001589923,2.995104178,25028.5212114],[.00001017332,.88031439,31749.2351907],[.00000714182,1.541448653,24978.5245895],[.00000643759,5.302661108,21535.9496445],[.000004042,3.28228847,208703.2251326],[.00000352441,5.241562971,20426.5710924],[.00000343313,5.765318853,955.5997416],[.00000339214,5.86327765,25558.2121765],[.00000451137,6.049892753,51116.424353],[.00000325335,1.336743348,53285.1848352],[.00000259587,.987324282,4551.9534971],[.00000345212,2.792119015,15874.6175954],[.00000272947,2.49451164,529.6909651],[.0000023483,.266721189,11322.6640983],[.00000238793,.113439534,1059.3819302],[.00000264336,3.91705094,57837.1383323],[.00000216645,.659872073,13521.7514416],[.00000183359,2.628786708,27043.5028832],[.00000175965,4.536368299,51066.4277311],[.00000181629,2.434135025,25661.3049507],[.00000208995,2.09178234,47623.8527861],[.00000172643,2.452001642,24498.8302463],[.00000142316,3.360039488,37410.5672399],[.00000137942,.290984478,10213.2855462],[.00000118233,2.781497864,77204.3274945],[.0000009686,6.203982027,234791.1282742],[.00000125219,3.720798044,39609.6545832],[.00000086819,2.642193494,51646.1153181],[.00000086723,1.959530426,46514.474234],[.00000088329,5.41338796,26617.5941067],[.00000106422,4.205721163,19804.8272916],[.00000089987,5.852436311,41962.5207369],[.00000084971,4.33100365,79373.0879768],[.00000069247,4.194464375,19.6697609],[.00000063463,3.147008777,7238.6755916],[.00000068493,.634248193,83925.0414739],[.00000069729,3.572017097,25132.3034],[.00000059481,2.74692752,16983.9961475],[.0000006483,.047629258,33326.5787332],[.00000055376,4.05312663,30639.8566386],[.00000054442,3.143315425,27147.2850718],[.0000004756,5.497220992,3.8813354],[.00000049567,3.989858639,6770.7106012],[.00000056531,5.119205577,73711.7559277],[.00000041764,5.641851596,53131.4060248],[.00000051458,5.477864635,50586.7333879],[.00000044744,1.223668575,77154.3308726],[.00000041882,5.193092985,6283.07585],[.00000038045,2.431173275,12566.1517],[.00000035627,.813901266,32858.6137428],[.00000048007,5.492605549,51749.2080923],[.00000035392,3.369648594,36301.1886878],[.00000033951,2.78618091,14765.2390433],[.0000003056,5.840450742,43071.899289],[.00000035964,1.423808386,2218.7571042],[.00000034044,.474702992,65697.5577247],[.000000308,5.770173102,103292.2306361],[.00000028496,.650489927,426.5981909],[.00000029538,.697712441,213.2990954],[.00000027504,.980101278,45892.7304332],[.00000027086,.085017387,63498.4703815]],[[26088.14706222746,0,0],[.01126007832,6.21703971,26087.9031416],[.00303471395,3.055654724,52175.8062831],[.00080538452,6.104547434,78263.7094247],[.00021245035,2.835319345,104351.6125663],[.00005592094,5.826756733,130439.5157079],[.00001472233,2.518454584,156527.4188494],[.00000352244,3.052380944,1109.3785521],[.00000388318,5.480392259,182615.321991],[.0000009354,6.117911639,27197.2816937],[.00000090579,.000454817,24978.5245895],[.00000102743,2.148791738,208703.2251326]],[[.00053049845,0,0],[.00016903658,4.690723006,26087.9031416],[.00007396711,1.347356247,52175.8062831],[.00003018297,4.456435397,78263.7094247],[.00001107419,1.262265376,104351.6125663],[.00000378173,4.319980559,130439.5157079],[.00000122998,1.068685411,156527.4188494]],[],[],[]],
    [[[.11737528962,1.983574988,26087.9031416],[.02388076996,5.037389597,52175.8062831],[.01222839532,3.141592654,0],[.0054325181,1.79644364,78263.7094247],[.0012977877,4.83232504,104351.6125663],[.00031866927,1.580884957,130439.5157079],[.00007963301,4.609721263,156527.4188494],[.00002014189,1.353241647,182615.321991],[.00000513953,4.378354093,208703.2251326],[.00000207674,4.917725641,27197.2816937],[.00000208584,2.020202942,24978.5245895],[.00000132013,1.119084923,234791.1282742],[.00000100454,5.656847342,20426.5710924],[.00000121395,1.812717521,53285.1848352],[.00000091566,2.281631287,25028.5212114],[.00000099214,.093918871,51116.424353],[.00000094574,1.241849092,31749.2351907],[.00000078785,4.4072588,57837.1383323],[.00000077747,.525570617,1059.3819302],[.00000084264,5.085103883,51066.4277311],[.00000049948,3.497529937,5661.3320492],[.00000046454,3.237392708,77204.3274945],[.00000044767,4.878498167,79373.0879768],[.00000040766,2.465583322,46514.474234],[.00000037378,4.457687979,4551.9534971],[.00000034082,4.142092106,260879.0314157],[.00000035911,1.090573179,1109.3785521],[.00000031953,1.185163897,83925.0414739]],[[.00429151362,3.501697804,26087.9031416],[.00146233668,3.141592654,0],[.00022675295,.015153669,52175.8062831],[.00010894981,.48540174,78263.7094247],[.00006353462,3.4294392,104351.6125663],[.00002495743,.160512107,130439.5157079],[.00000859585,3.184524336,156527.4188494],[.00000277503,6.210207742,182615.321991],[.00000086233,2.952443918,208703.2251326]],[[.00011830934,4.790655858,26087.9031416],[.00001913516,0,0],[.00001044801,1.212165405,52175.8062831],[.00000266213,4.434183365,78263.7094247],[.0000017028,1.622556387,104351.6125663]],[],[],[]],
    [[[.39528271652,0,0],[.07834131817,6.192337226,26087.9031416],[.00795525557,2.959896901,52175.8062831],[.00121281763,6.010641538,78263.7094247],[.00021921969,2.77820094,104351.6125663],[.00004354065,5.828945433,130439.5157079],[.00000918228,2.596505626,156527.4188494],[.00000260033,3.028177535,27197.2816937],[.00000289955,1.42441937,25028.5212114],[.00000201855,5.647250404,182615.321991],[.00000201499,5.592277242,31749.2351907],[.0000014198,6.252642026,24978.5245895],[.00000100144,3.734356087,21535.9496445],[.00000077561,3.66972527,20426.5710924],[.00000063277,4.299059181,25558.2121765],[.00000062951,4.765888999,1059.3819302],[.00000066754,2.525203092,5661.3320492],[.000000755,4.47428643,51116.424353],[.00000048266,6.068244788,53285.1848352],[.00000045748,2.414809516,208703.2251326],[.00000035224,1.059178027,27043.5028832],[.00000040815,2.358820164,57837.1383323],[.00000044234,1.219573149,15874.6175954],[.00000033873,.863815547,25661.3049507],[.00000037203,.517338215,47623.8527861],[.00000030092,1.795005306,37410.5672399],[.00000028417,3.020636257,51066.4277311],[.00000030903,.883663355,24498.8302463],[.00000026105,2.150219632,39609.6545832],[.00000018699,4.964960084,11322.6640983],[.0000002127,5.368571398,13521.7514416],[.00000019422,4.983786477,10213.2855462],[.00000016941,3.887653934,26617.5941067],[.00000017087,1.240777642,77204.3274945],[.00000016297,2.632935878,19804.8272916]],[[.00217347739,4.656171587,26087.9031416],[.00044141826,1.42385544,52175.8062831],[.00010094479,4.474663263,78263.7094247],[.00002432804,1.242260834,104351.6125663],[.00001624367,0,0],[.00000603996,4.293031166,130439.5157079],[.00000152851,1.060607798,156527.4188494],[.00000039202,4.111367514,182615.321991]],[[.00003117867,3.082318403,26087.9031416],[.00001245396,6.151833174,52175.8062831],[.00000424822,2.92583353,78263.7094247],[.0000013613,5.979839258,104351.6125663]],[],[],[]]],
  Venus: [[[[3.17614666774,0,0],[.01353968419,5.593133196,10213.2855462],[.00089891645,5.306500485,20426.5710924],[.00005477201,4.416306525,7860.4193924],[.00003455732,2.699644708,11790.6290887],[.00002372061,2.993775396,3930.2096962],[.00001317108,5.186682191,26.2983198],[.00001664069,4.25018935,1577.3435424],[.00001438322,4.15745044,9683.5945811],[.00001200521,6.153571153,30639.8566386],[.0000076138,1.950147021,529.6909651],[.00000707676,1.064667072,775.5226113],[.00000584836,3.998398848,191.4482661],[.00000769314,.816296159,9437.7629349],[.00000499915,4.123402101,15720.8387849],[.00000326221,4.590564731,10404.7338123],[.00000429498,3.586428598,19367.1891622],[.00000326967,5.677365837,5507.5532387],[.00000231937,3.162510571,9153.903616],[.00000179695,4.653379156,1109.3785521],[.00000128263,4.226044937,20.7753955],[.00000155464,5.570438889,19651.0484811],[.00000127907,.962098227,5661.3320492],[.00000105547,1.537211913,801.8209311],[.00000085722,.3558925,3154.6870849],[.00000099121,.832881851,213.2990954],[.00000098804,5.393896555,13367.9726311],[.00000082094,3.215969908,18837.4981971],[.00000088031,3.888688603,9999.9864508],[.00000071577,.111457393,11015.1064773],[.00000056122,4.240398555,7.113547],[.00000070239,.674588133,23581.2581773],[.00000050796,.24531603,11322.6640983]],[[10213.52943052898,0,0],[.00095707712,2.46424449,10213.2855462],[.00014444977,.516245647,20426.5710924],[.00000213374,1.795479294,30639.8566386],[.00000151669,6.106352824,1577.3435424],[.00000173904,2.655358794,26.2983198]],[[.00054127076,0,0],[.0000389146,.3451436,10213.2855462],[.0000133788,2.020112861,20426.5710924]],[],[],[]],
    [[[.05923638472,.267027758,10213.2855462],[.00040107978,1.147371781,20426.5710924],[.00032814918,3.141592654,0],[.00001011392,1.08946123,30639.8566386],[.00000149458,6.253902961,18073.7049387],[.00000137788,.860201465,1577.3435424],[.00000129973,3.671524837,9437.7629349],[.00000119507,3.704688128,2352.8661538],[.00000107971,4.539036776,22003.9146349],[.00000092029,1.539545627,9153.903616],[.00000052982,2.281381723,5507.5532387]],[[.00513347602,1.803643108,10213.2855462],[.000043801,3.386157116,20426.5710924],[.00000196586,2.530011975,30639.8566386],[.00000199162,0,0]],[[.00022377665,3.385091439,10213.2855462],[.00000281739,0,0]],[[.00000646671,4.991665653,10213.2855462]],[],[]],
    [[[.72334820905,0,0],[.00489824185,4.021518323,10213.2855462],[.00001658058,4.90206728,20426.5710924],[.00001632093,2.845488519,7860.4193924],[.00001378048,1.128465906,11790.6290887],[.00000498399,2.586821877,9683.5945811],[.00000373958,1.423148371,3930.2096962],[.00000263616,5.529381859,9437.7629349],[.00000237455,2.55135904,15720.8387849],[.00000221983,2.013467768,19367.1891622],[.00000119467,3.019753653,10404.7338123],[.00000125896,2.727698336,1577.3435424],[.00000076178,1.595772245,9153.903616],[.00000085336,3.986079538,19651.0484811]],[[.00034551039,.891987106,10213.2855462],[.00000234203,1.772249427,20426.5710924],[.00000233998,3.141592654,0]],[[.00001406587,5.063663952,10213.2855462]],[],[],[]]],
  Mars: [[[[6.20347711583,0,0],[.186563681,5.050371003,3340.6124267],[.01108216792,5.40099837,6681.2248534],[.00091798394,5.754787451,10021.8372801],[.00027744987,5.970495129,3.5231183],[.0001061023,2.93958525,2281.2304965],[.00012315897,.849560812,2810.9214616],[.00008926772,4.156978459,.0172537],[.00008715688,6.110051598,13362.4497068],[.00006797552,.364622436,398.1490034],[.00007774867,3.339686551,5621.8429232],[.00003575079,1.661865401,2544.3144199],[.00004161101,.228149753,2942.4634233],[.0000307525,.856965971,191.4482661],[.00002628122,.648061436,3337.0893084],[.00002937543,6.078937114,.0673103],[.0000238942,5.038964013,796.2980068],[.00002579842,.029967062,3344.135545],[.0000152814,1.149793062,6151.5338883],[.00001798808,.656340268,529.6909651],[.00001264356,3.622750922,5092.1519581],[.00001286232,3.067959246,2146.1654165],[.00001546408,2.915796334,1751.5395314],[.00001024907,3.693342936,8962.4553499],[.00000891567,.182938991,16703.0621335],[.0000085876,2.400937042,2914.0142358],[.00000832718,2.464185913,3340.595173],[.00000832724,4.494957535,3340.6296804],[.00000712899,3.663360148,1059.3819302],[.00000748724,3.822483995,155.4203994],[.00000723863,.674975658,3738.7614301],[.00000635557,2.921827043,8432.7643848],[.00000655163,.488640752,3127.3133313],[.00000550472,3.810012054,.9803211],[.00000552746,4.47478863,1748.0164131],[.00000425972,.553651382,6283.07585],[.00000415132,.496623148,213.2990954],[.00000472164,3.625478194,1194.4470102],[.00000306552,.38052863,6684.7479717],[.00000312141,.998533228,6677.7017351],[.00000293199,4.221312779,20.7753955],[.00000302377,4.486181503,3532.0606928],[.00000274028,.542221418,3340.5451164],[.00000281073,5.881633729,1349.8674097],[.00000231185,1.282406853,3870.3033918],[.000002836,5.768854941,3149.1641606],[.00000236114,5.755045156,3333.4988797],[.00000274035,.133725012,3340.679737],[.00000299396,2.783237057,6254.6266625],[.00000204161,2.821332662,1221.8485663],[.00000238857,5.371554717,4136.9104335],[.00000188639,1.491030165,9492.146315],[.00000221225,3.504666722,382.8965322],[.00000179196,1.005611126,951.7184063],[.0000017211,.439430417,5486.7778432],[.00000193126,3.357151377,3.5904287],[.00000144305,1.418741934,135.06508],[.00000160011,3.948547352,4562.460993],[.00000174068,2.413603326,553.5694028],[.00000130993,4.044917203,12303.0677766],[.00000138245,4.301451769,7.113547],[.00000128062,1.806656433,5088.6288398],[.00000139897,3.325925162,2700.7151404],[.00000128102,2.20806651,1592.5960136],[.00000116945,3.128052822,7903.0734197],[.00000110375,1.051950797,242.728604],[.00000113486,3.700707981,1589.0728953],[.0000010009,3.243437409,11773.3768115],[.00000095592,.539541811,20043.6745602],[.00000098947,4.845582947,6681.2421071],[.00000104541,.785353821,8827.3902699],[.00000084187,3.989707207,4399.9943569],[.00000086931,2.201867405,11243.6858464],[.00000071437,2.8030755,3185.1920273],[.00000072091,5.846721025,5884.9268466],[.00000073476,2.184280126,8429.2412665],[.00000098946,2.814811404,6681.2075997],[.00000068414,2.738349144,2288.3440435],[.00000086751,1.020922216,7079.3738568],[.0000006532,2.681185976,28.4491875],[.00000083749,3.20256131,4690.4798364],[.00000075034,.766434183,6467.925758],[.00000068984,3.763997318,6041.3275671],[.00000066706,.736306208,3723.5089589],[.00000063314,4.527714705,426.5981909],[.00000061683,6.168315094,2274.1169495],[.00000052256,.899415313,9623.6882767],[.00000055488,4.60625467,4292.330833],[.00000051332,4.148236365,3341.5927478],[.00000056629,5.062504102,15.2524712],[.00000063376,.912962408,3553.9115221],[.00000045829,.787842351,1990.745017],[.00000048542,3.956704187,4535.0594369],[.00000041223,6.020193299,3894.1818295],[.00000041939,3.583264251,8031.0922631],[.00000056396,1.687271503,6872.6731195],[.00000055909,3.462608335,263.0839234],[.00000051678,2.813074927,3339.6321056],[.00000040671,3.138326218,9595.2390892],[.00000038107,.734019463,10025.3603984],[.00000039495,5.632253922,3097.8838227],[.00000044174,3.195297367,5628.9564702],[.00000036716,2.637207751,692.1576012],[.00000045905,.287189815,5614.7293762],[.00000038352,5.828807074,3191.0492296],[.00000038206,2.348359841,162.4666361],[.00000032562,.484006593,6681.2921637],[.00000037135,.685081508,2818.0350086],[.00000031168,3.98160913,20.3553194],[.00000032561,.892503169,6681.1575431],[.00000037752,4.154829553,2803.8079146],[.00000033626,6.119924011,6489.7765873],[.00000029007,2.427073857,3319.8370312],[.0000003879,1.351984988,10018.3141618],[.00000033148,1.1402377,5.5229243],[.00000027584,1.596912031,7210.9158185],[.00000028686,5.720554567,7477.5228602],[.00000034031,2.595440825,11769.8536932],[.0000002538,.520931161,10.6366653],[.00000026357,1.345326466,3496.0328261],[.00000024554,4.003231831,11371.7046898],[.00000025637,.249635234,522.5774181],[.00000027278,4.556453281,3361.3878222],[.0000002754,6.083899423,6674.1113064],[.00000025512,3.432423528,3443.7052009],[.00000024378,.969946964,632.7837393]],[[3340.85627474342,0,0],[.01458227051,3.604260536,3340.6124267],[.00164901343,3.92631251,6681.2248534],[.00019963338,4.26594061,10021.8372801],[.00003452399,4.732103864,3.5231183],[.0000248548,4.612775673,13362.4497068],[.00000841551,4.458582568,2281.2304965],[.00000537566,5.015897275,398.1490034],[.00000521041,4.994226782,3344.135545],[.00000432614,2.560664029,191.4482661],[.00000429656,5.316461624,155.4203994],[.00000381747,3.538812894,796.2980068],[.00000314129,4.96335266,16703.0621335],[.00000282804,3.159675182,2544.3144199],[.00000205664,4.568914557,2146.1654165],[.00000168805,1.328948134,3337.0893084],[.00000157587,4.18501036,1751.5395314],[.00000133686,2.233251042,.9803211],[.00000116561,2.213476525,1059.3819302],[.00000117591,6.024072139,6151.5338883],[.00000113595,5.428032243,3738.7614301],[.00000133563,5.974219039,1748.0164131],[.00000091098,1.096278366,1349.8674097],[.00000083301,5.296366263,6684.7479717],[.00000113876,2.128694551,1194.4470102],[.00000080776,4.428134059,529.6909651],[.00000079531,2.248642663,8962.4553499],[.00000072505,5.842081632,242.728604],[.00000072946,2.501894606,951.7184063],[.00000071487,3.856360944,2914.0142358],[.00000085342,3.90854841,553.5694028],[.00000067582,5.023276865,382.8965322],[.00000065089,1.018024393,3340.595173],[.00000065089,3.04879604,3340.6296804],[.00000061508,4.151831598,3149.1641606],[.00000048477,4.873621215,213.2990954],[.0000005652,3.888136993,4136.9104335],[.00000047613,1.182380461,3333.4988797]],[[.00058015791,2.049794633,3340.6124267],[.00054187645,0,0],[.00013908426,2.457423599,6681.2248534],[.00002465104,2.800000209,10021.8372801],[.00000398379,3.141184283,13362.4497068],[.00000222022,3.1943608,3.5231183],[.00000120957,.543252925,155.4203994]],[[.00001482423,.444346949,3340.6124267],[.00000662095,.884691787,6681.2248534]],[],[]],
    [[[.03197134986,3.768320424,3340.6124267],[.00298033234,4.106169962,6681.2248534],[.00289104742,0,0],[.00031365538,4.446510529,10021.8372801],[.000034841,4.788125479,13362.4497068],[.00000442999,5.652330159,3337.0893084],[.00000443401,5.026426205,3344.135545],[.00000399109,5.130568147,16703.0621335],[.00000292506,3.792906446,2281.2304965],[.00000181982,6.136480117,6151.5338883],[.00000163159,4.263996266,529.6909651],[.00000159678,2.231946102,1059.3819302],[.00000139323,2.417963442,8962.4553499],[.00000149297,2.165012099,5621.8429232],[.00000142686,1.182150161,3340.595173],[.00000142685,3.212921808,3340.6296804],[.00000082544,5.366678723,6684.7479717],[.0000007364,5.091875248,398.1490034],[.0000007266,5.537757104,6283.07585],[.00000086377,5.744296484,3738.7614301],[.00000083276,5.988663157,6677.7017351],[.00000060116,3.679608088,796.2980068],[.00000063111,.730491134,5884.9268466],[.00000062338,4.850719992,2942.4634233],[.00000046951,5.543397238,3340.5451164],[.00000046953,5.134866272,3340.679737],[.00000047199,4.521847363,3149.1641606]],[[.00350068845,5.368478362,3340.6124267],[.0001411603,3.141592654,0],[.00009670755,5.478777865,6681.2248534],[.00001471918,3.202057668,10021.8372801],[.00000425864,3.408438129,13362.4497068],[.00000102039,.776172862,3337.0893084]],[[.0001672669,.602213924,3340.6124267],[.00004986799,3.141592654,0],[.00000302141,5.55871276,6681.2248534]],[[.00000606506,1.980506335,3340.6124267]],[],[]],
    [[[1.53033488276,0,0],[.14184953153,3.479712835,3340.6124267],[.00660776357,3.817834421,6681.2248534],[.00046179117,4.155953163,10021.8372801],[.00008109738,5.559584602,2810.9214616],[.00007485315,1.772389981,5621.8429232],[.00005523193,1.364363189,2281.2304965],[.0000382516,4.494071824,13362.4497068],[.00002306539,.090817425,2544.3144199],[.00001999399,5.360596052,3337.0893084],[.00002484385,4.925455779,2942.4634233],[.00001960198,4.742493863,3344.135545],[.00001167115,2.112615012,5092.1519581],[.00001102828,5.009082642,398.1490034],[.00000899077,4.40790434,529.6909651],[.00000992252,5.838624011,6151.5338883],[.00000807348,2.102166471,1059.3819302],[.0000079791,3.448390262,796.2980068],[.0000074098,1.499063369,2146.1654165],[.0000069234,2.133788148,8962.4553499],[.00000633144,.89353285,3340.595173],[.00000725583,1.245169135,8432.7643848],[.0000063314,2.924304482,3340.6296804],[.00000574352,.828961963,2914.0142358],[.00000526187,5.382922762,3738.7614301],[.00000629976,1.287381359,1751.5395314],[.00000472776,5.198504579,3127.3133313],[.00000348095,4.832191989,16703.0621335],[.00000283702,2.906922949,3532.0606928],[.00000279552,5.257492475,6283.07585],[.00000233827,5.105464925,5486.7778432],[.00000219428,5.583402488,191.4482661],[.00000269891,3.763947286,5884.9268466],[.00000208333,5.254760808,3340.5451164],[.00000275224,2.908188838,1748.0164131],[.00000275501,1.217679678,6254.6266625],[.00000239133,2.036698962,1194.4470102],[.0000022319,4.198615938,3149.1641606],[.00000182686,5.080626834,6684.7479717],[.00000186213,5.698715557,6677.7017351],[.00000175995,5.953417864,3870.3033918],[.00000178613,4.184230255,3333.4988797],[.00000208336,4.846264421,3340.679737],[.00000228128,3.255290206,6872.6731195],[.00000144286,.212960123,5088.6288398],[.00000163534,3.798890681,4136.9104335],[.0000013312,1.539101067,7903.0734197],[.00000141759,2.477903213,4562.460993],[.00000114941,4.317450881,1349.8674097],[.00000118781,2.121780712,1589.0728953],[.00000102096,6.181385501,9492.146315],[.00000128555,5.498832949,8827.3902699],[.00000111538,.553391696,11243.6858464],[.00000082498,1.622270446,11773.3768115],[.00000083212,.615533806,8429.2412665],[.0000008447,.622745931,1592.5960136],[.00000086659,1.749883301,2700.7151404],[.00000071826,2.474898994,12303.0677766],[.00000085312,1.616210979,4690.4798364],[.00000063641,2.673341267,426.5981909],[.00000068599,2.401978284,4399.9943569],[.00000058559,4.720527875,213.2990954],[.00000062015,1.100658662,1221.8485663],[.00000066509,2.213077052,6041.3275671],[.00000055811,1.232883259,3185.1920273],[.00000054989,5.726913853,951.7184063],[.00000055686,5.446866992,3723.5089589],[.00000058959,3.262426661,6681.2421071],[.00000058959,1.231655029,6681.2075997]],[[.0110743334,2.03250525,3340.6124267],[.00103175886,2.370718457,6681.2248534],[.000128772,0,0],[.0001081588,2.708880938,10021.8372801],[.0000119455,3.047021825,13362.4497068],[.00000438579,2.888350726,2281.2304965],[.00000395698,3.423246113,3344.135545],[.00000182572,1.58428644,2544.3144199],[.0000013585,3.38507018,16703.0621335],[.00000128204,.629912206,1059.3819302],[.00000127068,1.953897757,796.2980068],[.00000118443,2.997613451,2146.1654165],[.00000128362,6.043433604,3337.0893084]],[[.00044242247,.479306039,3340.6124267],[.00008138042,.869983981,6681.2248534],[.00001274915,1.225940508,10021.8372801]],[[.00001113107,5.149873501,3340.6124267]],[],[]]],
  Jupiter: [[[[.59954691495,0,0],[.09695898711,5.061917931,529.6909651],[.00573610145,1.44406206,7.113547],[.0030638918,5.4173473,1059.3819302],[.0009717828,4.142647088,632.7837393],[.00072903096,3.640429093,522.5774181],[.00064263986,3.411451852,103.0927742],[.00039806051,2.293767449,419.4846439],[.0003885778,1.272317249,316.3918697],[.00027964622,1.784545895,536.8045121],[.00013589738,5.774810316,1589.0728953],[.00008246362,3.582279617,206.1855484],[.00008768686,3.630003244,949.175609],[.00007368057,5.081011256,735.8765135],[.00006263171,.024976437,213.2990954],[.0000611405,4.513195317,1162.4747044],[.00004905419,1.320846317,110.2063212],[.00005305283,1.306712368,14.227094],[.00005305457,4.186250535,1052.2683832],[.00004647249,4.699581095,3.9321533],[.00003045009,4.316759603,426.5981909],[.00002610001,1.566675948,846.0828348],[.00002028191,1.063765474,3.1813937],[.00001764768,2.141480778,1066.4954772],[.00001722983,3.880360089,1265.5674786],[.00001920959,.971689288,639.8972863],[.00001633217,3.582010898,515.4638711],[.00001431997,4.296836903,625.6701923],[.00000973278,4.097649571,95.9792272],[.00000884439,2.437014261,412.3710969],[.00000732875,6.085341132,838.9692878],[.00000731072,3.80591234,1581.9593483],[.00000691928,6.133682229,2118.7638604],[.0000070919,1.292725737,742.9900605],[.00000614464,4.108534968,1478.8665741],[.00000495224,3.755674614,323.5054167],[.00000581902,4.539677176,309.2783227],[.00000375657,4.702991248,1368.6602528],[.00000389864,4.897161059,1692.1656695],[.00000341006,5.714525258,533.6231184],[.00000330458,4.740498195,.0481841],[.00000440854,2.958184609,454.9093665],[.00000417266,1.035544302,2.4476806],[.0000024417,5.220208789,728.7629665],[.0000026154,1.87652461,.9632078],[.00000256568,3.724107242,199.0720014],[.00000261009,.820472464,380.127768],[.00000220382,1.65115016,543.9180591],[.00000201996,1.806845742,1375.7737998],[.00000207327,1.854616666,525.7588118],[.00000197046,5.29252149,1155.3611574],[.00000235141,1.226939081,909.8187331],[.00000174809,5.909735053,956.289156],[.00000149368,4.377451043,1685.0521225],[.00000175184,3.226349034,1898.3512179],[.00000175191,3.729665548,942.062062],[.00000157909,4.364839218,1795.2584437],[.00000137871,1.317979208,1169.5882514],[.00000117495,2.500221409,1596.1864423],[.00000150502,3.906250226,74.7815986],[.00000116757,3.38920921,.5212649],[.00000105895,4.554397982,526.5095714],[.00000130531,4.168679455,1045.1548362],[.00000141445,3.135683579,491.5579295],[.00000099511,1.421173957,532.8723588],[.00000096137,1.1815687,117.3198682],[.00000091758,.857566335,1272.6810256],[.00000087695,1.217381408,453.4248938],[.00000068507,2.352429595,2.9207613],[.00000066098,5.343861495,1471.7530271],[.00000077401,4.426763371,39.3568759],[.00000072006,4.238349237,2111.6503134],[.00000063406,4.97665525,.7507595],[.00000059427,4.111304986,2001.4439922],[.00000062481,.51211384,220.4126424],[.00000066532,2.988643581,2214.7430876],[.00000060194,4.126281796,4.1927857],[.00000056012,1.154932226,21.340641],[.00000052854,.912072155,10.2949407],[.00000070297,5.141805553,835.0371345],[.00000051916,4.1004818,1258.4539316],[.00000046442,4.665311635,5.6290743],[.0000005819,5.866463803,5753.3848849],[.00000040103,4.688011141,.1600587],[.00000046654,4.793948353,305.3461694],[.00000046042,5.109835151,4.6658664],[.00000054459,1.570727041,983.1158589],[.000000468,3.546405383,5.416626],[.0000004183,4.679824936,302.1647757],[.00000043402,.149922891,528.2064924]],[[529.93480757497,0,0],[.00489741194,4.220666899,529.6909651],[.00228918538,6.02647464,7.113547],[.0002765538,4.572659568,1059.3819302],[.00020720943,5.459389363,522.5774181],[.00012105732,.16985765,536.8045121],[.00006068051,4.42419502,103.0927742],[.00005433924,3.984783826,419.4846439],[.00004237795,5.890093513,14.227094],[.00002211854,5.267714466,206.1855484],[.00001295769,5.551327651,3.1813937],[.00001745919,4.926693785,1589.0728953],[.00001163411,.514508953,3.9321533],[.00001007216,.464783986,735.8765135],[.00001173129,5.856473044,1052.2683832],[.00000847678,5.758058505,110.2063212],[.00000827329,4.803120157,213.2990954],[.00001003574,3.150403018,426.5981909],[.00001098735,5.307049816,515.4638711],[.00000816397,.586430549,1066.4954772],[.00000725447,5.518274715,639.8972863],[.00000567845,5.988670495,625.6701923],[.00000474181,4.132452692,412.3710969],[.0000041293,5.736528913,95.9792272],[.00000335817,3.73248749,1162.4747044],[.00000345249,4.241595654,632.7837393],[.00000234066,6.243022266,309.2783227],[.00000194784,2.218790109,323.5054167],[.0000023434,4.034699703,949.175609],[.00000183938,6.279635888,543.9180591],[.00000198525,1.504584428,838.9692878],[.00000186899,6.086205659,742.9900605],[.0000017138,5.416559838,199.0720014],[.00000130771,.626433774,728.7629665],[.00000107575,4.492827601,956.289156],[.00000115393,.680190502,846.0828348],[.00000115047,5.286416991,2118.7638604]],[[.00047233598,4.321483236,7.113547],[.00030629053,2.930214402,529.6909651],[.0003896555,0,0],[.00003189317,1.055046156,522.5774181],[.00002723358,3.414115266,1059.3819302],[.00002729292,4.845454814,536.8045121],[.00001721069,4.187343852,14.227094],[.00000383258,5.767907144,419.4846439],[.00000367498,6.055091204,103.0927742],[.00000377524,.760489649,515.4638711],[.00000337386,3.786443842,3.1813937],[.000003082,.693566541,206.1855484],[.00000218408,3.813891914,1589.0728953],[.00000198883,5.339964434,1066.4954772],[.00000197445,2.483564021,3.9321533]],[[.00006501665,2.598628805,7.113547],[.00001356524,1.346358864,529.6909651],[.00000470716,2.475039779,14.227094],[.0000041696,3.244512432,536.8045121],[.00000352851,2.97360159,522.5774181]],[[.00000669483,.852824211,7.113547]],[]],
    [[[.02268615703,3.558526067,529.6909651],[.00109971634,3.908093474,1059.3819302],[.00110090358,0,0],[.00008101427,3.605095734,522.5774181],[.00006043996,4.258831088,1589.0728953],[.00006437782,.306271214,536.8045121],[.0000110688,2.985344219,1162.4747044],[.00000941651,2.936190724,1052.2683832],[.00000894088,1.754474299,7.113547],[.0000076728,2.154735941,632.7837393],[.00000944328,1.675222884,426.5981909],[.0000068422,3.678087701,213.2990954],[.00000629223,.643432823,1066.4954772],[.00000835861,5.178819732,103.0927742],[.0000053167,2.703059544,110.2063212],[.00000558524,.013548305,846.0828348],[.00000464449,1.173372492,949.175609],[.00000431072,2.608250005,419.4846439],[.00000351433,4.610629907,2118.7638604],[.00000123148,3.349681814,1692.1656695],[.00000115038,5.048922954,316.3918697],[.0000013216,4.778169907,742.9900605],[.00000103402,2.318789996,1478.8665741],[.00000116379,1.38688232,323.5054167],[.0000010242,3.152937854,1581.9593483],[.00000103762,3.701038381,515.4638711],[.0000007865,3.983186532,1265.5674786]],[[.00177351787,5.701664885,529.6909651],[.00003230171,5.779416193,1059.3819302],[.00003081364,5.474642965,522.5774181],[.00002211914,4.734774802,536.8045121],[.00001694232,3.141592654,0],[.00000346445,4.745951741,1052.2683832],[.00000234264,5.188560999,1066.4954772],[.00000196154,6.185542866,7.113547]],[[.00008094051,1.463228437,529.6909651],[.00000742415,.95691639,522.5774181],[.00000813244,3.141592654,0],[.00000398951,2.898886664,536.8045121],[.00000342226,1.446837897,1059.3819302]],[],[],[]],
    [[[5.20887429471,0,0],[.2520932702,3.4910864,529.6909651],[.00610599902,3.841153656,1059.3819302],[.00282029465,2.574198799,632.7837393],[.00187647391,2.075903801,522.5774181],[.00086792941,.710010906,419.4846439],[.00072062869,.214656947,536.8045121],[.00065517227,5.979958508,316.3918697],[.0002913462,1.677592437,103.0927742],[.00030135275,2.161320584,949.175609],[.00023453209,3.540231473,735.8765135],[.0002228371,4.193627735,1589.0728953],[.0002394734,.274578549,7.113547],[.000130326,2.960430557,1162.4747044],[.00009703346,1.906695724,206.1855484],[.00012749004,2.715501029,1052.2683832],[.00009161431,4.413526189,213.2990954],[.00007894539,2.479075514,426.5981909],[.00007057978,2.181847531,1265.5674786],[.00006137755,6.264175425,846.0828348],[.00005477093,5.657293252,639.8972863],[.00003502519,.565312974,1066.4954772],[.0000413689,2.722199797,625.6701923],[.00004170012,2.016050339,515.4638711],[.00002499966,4.551820559,838.9692878],[.00002616955,2.009939671,1581.9593483],[.00001911876,.856219274,412.3710969],[.00002127644,6.127514618,742.9900605],[.00001610549,3.088677893,1368.6602528],[.00001479484,2.680261914,1478.8665741],[.00001230708,1.890429797,323.5054167],[.0000121681,1.80171561,110.2063212],[.00000961072,4.548769898,2118.7638604],[.00000885708,4.147859485,533.6231184],[.000007767,3.676969547,728.7629665],[.00000998579,2.872089401,309.2783227],[.00001014959,1.386732377,454.9093665],[.00000727162,3.988246864,1155.3611574],[.00000655289,2.790656042,1685.0521225],[.00000821465,1.593425344,1898.3512179],[.00000620798,4.82284339,956.289156],[.00000653981,3.381507753,1692.1656695],[.00000812036,5.940918991,909.8187331],[.0000056212,.080959872,543.9180591],[.00000542221,.283602664,525.7588118],[.00000457859,.127226945,1375.7737998],[.00000614784,2.276249156,942.062062],[.00000435805,2.602721297,95.9792272],[.00000496066,5.530059478,380.127768],[.00000469965,2.818962761,1795.2584437],[.00000445003,.14623567,14.227094],[.00000290869,3.893391436,1471.7530271],[.00000276627,2.522384507,2001.4439922],[.00000293875,2.049384389,199.0720014],[.00000290985,6.031312262,1169.5882514],[.00000338342,2.798731926,1045.1548362],[.00000319013,1.348031308,2214.7430876],[.00000309352,5.368558049,1272.6810256],[.00000345804,1.564042937,491.5579295],[.00000303364,1.154074544,5753.3848849]],[[.01271801596,2.649375111,529.6909651],[.00061661771,3.00076251,1059.3819302],[.00053443592,3.897176442,522.5774181],[.00031185167,4.882766635,536.8045121],[.00041390257,0,0],[.0001184719,2.413295882,419.4846439],[.0000916636,4.759794086,7.113547],[.00003175763,2.792979871,103.0927742],[.00003203446,5.210832855,735.8765135],[.00003403605,3.34688538,1589.0728953],[.00002600003,3.634351016,206.1855484],[.00002412207,1.469473083,426.5981909],[.00002806064,3.742236936,515.4638711],[.00002676575,4.330528787,1052.2683832],[.00002100507,3.927626823,639.8972863],[.00001646182,5.309535109,1066.4954772],[.00001641257,4.416286698,625.6701923],[.00001049866,3.16113623,213.2990954],[.00001024802,2.55432643,412.3710969],[.00000740996,2.170946306,1162.4747044],[.00000806404,2.677508014,632.7837393],[.00000676928,6.249534798,838.9692878],[.00000567076,4.576554147,742.9900605]],[[.00079644833,1.358658966,529.6909651],[.00008251618,5.777739354,522.5774181],[.00007029864,3.274769658,536.8045121],[.00005314006,1.838351097,1059.3819302],[.00001860833,2.976821394,7.113547]],[[.00003519257,6.058006338,529.6909651]],[],[]]],
  Saturn: [[[[.87401354029,0,0],[.1110765978,3.962050902,213.2990954],[.01414150958,4.585815159,7.113547],[.00398379386,.52112026,206.1855484],[.00350769223,3.30329903,426.5981909],[.00206816296,.246583669,103.0927742],[.00079271288,3.840070785,220.4126424],[.00023990338,4.669769349,110.2063212],[.00016573583,.437191235,419.4846439],[.00014906995,5.769032838,316.3918697],[.000158203,.938089538,632.7837393],[.00014609562,1.565185737,3.9321533],[.00013160308,4.448911802,14.227094],[.00015053509,2.716700279,639.8972863],[.00013005305,5.981190671,11.0457003],[.00010725066,3.129395965,202.2533952],[.00005863207,.236570288,529.6909651],[.00005227771,4.207831624,3.1813937],[.00006126308,1.763284997,277.0349937],[.00005019658,3.177879195,433.7117379],[.00004592541,.619764244,199.0720014],[.00004005862,2.244798939,63.7358983],[.00002953815,.982803852,95.9792272],[.00003873696,3.222826926,138.5174969],[.00002461172,2.031636312,735.8765135],[.0000326949,.774918958,949.175609],[.00001758143,3.265805148,522.5774181],[.00001640183,5.505049662,846.0828348],[.00001391336,4.023319781,323.5054167],[.00001580641,4.372663141,309.2783227],[.00001123515,2.837267936,415.5524906],[.00001017258,3.716981518,227.5261894],[.00000848643,3.191498258,209.3669422],[.00001087237,4.183432325,2.4476806],[.00000956752,.507408899,1265.5674786],[.00000789205,5.007451231,.9632078],[.00000686965,1.747144078,1052.2683832],[.0000065447,1.598893315,.0481841],[.00000748811,2.143981493,853.1963818],[.0000063398,2.29889903,412.3710969],[.00000743584,5.252769546,224.3447957],[.00000852677,3.421413507,175.1660598],[.00000579857,3.09259007,74.7815986],[.00000624904,.970468313,210.1177017],[.00000529861,4.449388971,117.3198682],[.00000542643,1.518243205,9.5612276],[.00000474279,5.47527186,742.9900605],[.00000448542,1.289904162,127.4717966],[.00000546358,2.126785542,350.3321196],[.00000478054,2.964880543,137.0330242],[.00000354944,3.01286483,838.9692878],[.00000451827,1.044366642,490.3340892],[.00000347413,1.539282278,340.770892],[.00000343475,.246040391,.5212649],[.00000309001,3.494867349,216.4804892],[.00000322185,.961374561,203.7378679],[.00000372308,2.278191086,217.2312487],[.00000321543,2.571823545,647.0108333],[.00000330196,.247156178,1581.9593483],[.00000249116,1.470105344,1368.6602528],[.00000286688,2.370437459,351.8165923],[.00000220225,4.204224249,200.7689225],[.00000277775,.400204089,211.8146227],[.000002045,6.010822066,265.9892935],[.00000207663,.483498205,1162.4747044],[.00000208655,1.345162553,625.6701923],[.00000182454,5.491222924,2.9207613],[.00000226609,4.910031631,12.530173],[.00000207659,1.283022189,39.3568759],[.00000173914,1.863058068,.7507595],[.0000018469,3.50344405,149.5631971],[.00000183511,.972549527,4.1927857],[.00000146068,6.231025441,195.1398482],[.00000164541,.440055175,5.416626],[.00000147526,1.535293205,5.6290743],[.00000139666,4.294502601,21.340641],[.00000131283,4.068289619,10.2949407],[.00000117283,2.679204006,1155.3611574],[.00000149299,5.735943498,52.690198],[.00000122373,1.975887772,4.6658664],[.00000113747,5.594275447,1059.3819302],[.00000102702,1.197481241,1685.0521225],[.00000118156,5.340729339,554.0699875],[.00000109275,3.438127157,536.8045121],[.00000110399,.166040241,1.4844727],[.00000124969,6.277378058,1898.3512179],[.00000089949,5.803929347,114.1384745],[.00000103956,2.192103631,88.8656802],[.00000112437,1.105026635,191.2076949],[.0000010657,4.011566085,956.289156],[.0000009143,1.875215775,38.1330356],[.00000083791,5.488106556,.1118746],[.00000083461,2.289727673,628.8515861],[.00000096987,4.536665958,302.1647757],[.00000100631,4.965136665,269.9214467],[.00000075491,2.180452741,728.7629665],[.0000009633,2.833191892,275.550521],[.00000082363,3.054698761,440.8252849],[.00000073888,5.089142051,1375.7737998],[.00000071633,5.109407434,65.220371],[.00000070409,4.868464514,.2124483],[.0000006976,3.710290225,14.9778535],[.00000088772,3.86334564,278.5194664],[.0000006809,.73415461,1478.8665741],[.00000066501,.026775803,70.8494453],[.00000065682,2.021655596,142.4496501],[.00000075765,1.614104878,284.1485407],[.00000063153,3.49493353,479.2883889],[.00000062539,2.587136115,422.6660376],[.00000069313,3.439797314,515.4638711],[.00000079021,4.451549416,35.4247227],[.00000063664,3.317495287,62.2514256],[.00000052939,5.513927252,.2606324],[.00000053011,3.184807017,8.0767548],[.00000054492,2.456740905,22.0914005],[.00000050514,4.26749347,99.160621],[.0000005517,.967974461,942.062062],[.00000049288,2.386414241,1471.7530271],[.00000047199,2.025152482,312.199084],[.0000006108,1.502950921,210.8514149],[.00000045126,.931093765,2001.4439922],[.00000060556,2.687155516,388.4651552],[.00000043452,2.526020117,288.080694],[.00000042544,3.817939803,330.6189637],[.00000039915,5.713786529,408.4389436],[.00000050145,6.031647599,2214.7430876],[.0000004586,.542297218,212.3358876],[.00000054165,.781548354,191.9584544],[.00000047016,4.599346712,437.6438911],[.00000042362,1.90070071,430.5303441],[.00000039722,1.632594199,1066.4954772],[.00000036345,.847569927,213.3472795],[.00000035468,4.186037729,215.746776],[.00000036344,3.932957303,213.2509113],[.00000038005,.313138031,423.4167971],[.00000044746,1.124883412,6.1503392],[.00000037902,1.197958511,2.708313],[.00000043402,1.37363944,563.631215],[.00000043764,3.93043803,525.4981794],[.00000034825,1.015666054,203.0041547],[.00000036388,6.005860326,18.1592473],[.00000032812,.536494797,107.0249275],[.00000032644,.812047015,1795.2584437],[.00000037769,3.696669037,1272.6810256],[.00000037699,4.519970495,24.3790224],[.00000034885,4.460957618,214.2623033],[.0000003265,.663723958,692.5874844]],[[213.54295595986,0,0],[.01296855005,1.828205447,213.2990954],[.00564347566,2.885001364,7.113547],[.0009832303,1.080700613,426.5981909],[.0010767877,2.277699119,206.1855484],[.00040254586,2.041282571,220.4126424],[.00019941734,1.279546627,103.0927742],[.00010511706,2.748803928,14.227094],[.00006939233,.4049308,639.8972863],[.00004803325,2.441940977,419.4846439],[.00004056325,2.921666188,110.2063212],[.0000376863,3.649656315,3.9321533],[.00003384684,2.416942517,3.1813937],[.000033022,1.262564867,433.7117379],[.00003071382,2.327393177,199.0720014],[.00001953036,3.563946833,11.0457003],[.00001249348,2.628037375,95.9792272],[.00000921683,1.960898342,227.5261894],[.00000705587,4.416892493,529.6909651],[.00000649654,6.174180937,202.2533952],[.00000627603,6.110882272,309.2783227],[.00000486843,6.039982003,853.1963818],[.00000468377,4.617078439,63.7358983],[.00000478501,4.98776988,522.5774181],[.0000041701,2.117081693,323.5054167],[.0000040763,1.299495567,209.3669422],[.00000343826,3.958541786,412.3710969],[.00000339724,3.633963988,316.3918697],[.00000335936,3.771730727,735.8765135],[.00000331933,2.860776999,210.1177017],[.00000352489,2.317070795,632.7837393],[.00000289429,2.732630802,117.3198682],[.00000265801,.543446313,647.0108333],[.00000230493,1.644288796,216.4804892],[.00000280911,5.743988454,2.4476806],[.00000191667,2.965129466,224.3447957],[.00000172891,4.07695221,846.0828348],[.00000167131,2.597452027,21.340641],[.00000136328,2.285802466,10.2949407],[.00000131364,3.441083556,742.9900605],[.00000127838,4.095334712,217.2312487],[.00000108862,6.161410723,415.5524906],[.00000093909,3.483972799,1052.2683832],[.00000092482,3.947554999,88.8656802],[.00000097584,4.728454367,838.9692878],[.000000866,1.219513251,440.8252849],[.00000083463,3.112695047,625.6701923],[.00000077588,6.244089388,302.1647757],[.00000067106,.289617386,4.6658664],[.00000065843,5.647570427,9.5612276]],[[.00116441181,1.179878506,7.113547],[.00091920844,.074252611,213.2990954],[.00090592251,0,0],[.00015276909,4.064920075,206.1855484],[.00010631396,.257782774,220.4126424],[.00010604979,5.409635959,426.5981909],[.00004265368,1.045955566,14.227094],[.00001215527,2.918600421,103.0927742],[.00001164684,4.60942129,639.8972863],[.00001081967,5.691303517,433.7117379],[.00001020079,.633691826,3.1813937],[.00001044754,4.042064536,199.0720014],[.00000633582,4.3882541,419.4846439],[.00000549329,5.573031342,3.9321533],[.00000456914,1.268409713,110.2063212],[.000004251,.209354993,227.5261894],[.00000273739,4.288410118,95.9792272],[.00000161571,1.381391494,11.0457003]],[[.00016038734,5.739453774,7.113547],[.00004249793,4.585396756,213.2990954],[.00001906524,4.760820502,220.4126424],[.00001465687,5.913266783,206.1855484],[.00001162041,5.619731324,14.227094],[.00001066581,3.608165331,426.5981909]],[[.00001661894,3.99826249,7.113547]],[]],
    [[[.0433067804,3.602844284,213.2990954],[.00240348303,2.852384894,426.5981909],[.00084745939,0,0],[.00030863357,3.484415045,220.4126424],[.00034116063,.572973078,206.1855484],[.0001473407,2.118465979,639.8972863],[.00009916668,5.790031894,419.4846439],[.00006993564,4.736046892,7.113547],[.00004807587,5.433053156,316.3918697],[.00004788392,4.965129274,110.2063212],[.00003432125,2.732557521,433.7117379],[.00001506129,6.013045361,103.0927742],[.00001060298,5.630992924,529.6909651],[.00000969071,5.204349661,632.7837393],[.0000094205,1.396466781,853.1963818],[.00000707645,3.803023295,323.5054167],[.00000552313,5.13149109,202.2533952],[.00000399675,3.35891414,227.5261894],[.00000316063,1.997167642,647.0108333],[.0000031938,3.62571551,209.3669422],[.00000284494,4.886484816,224.3447957],[.00000314225,.465102724,217.2312487],[.00000236442,2.138874723,11.0457003],[.00000215354,5.949826101,846.0828348],[.00000208522,2.120038938,415.5524906],[.00000178958,2.953615147,63.7358983],[.00000207213,.730214629,199.0720014],[.0000013914,1.998219909,735.8765135],[.00000134884,5.245008196,742.9900605],[.00000140585,.644176203,490.3340892],[.00000121669,3.115371409,522.5774181],[.0000013924,4.59535168,14.227094],[.00000115524,3.108915472,216.4804892],[.00000114218,.962614421,210.1177017],[.00000096376,4.481643398,117.3198682],[.00000080593,1.316927501,277.0349937],[.00000072952,3.059884824,536.8045121],[.00000069261,4.923786336,309.2783227],[.00000074302,2.893765396,149.5631971],[.0000006804,2.18002264,351.8165923],[.00000061734,.677281066,1066.4954772],[.00000056598,2.609633913,440.8252849]],[[.00397554998,5.332899926,213.2990954],[.00049478641,3.141592654,0],[.00018571607,6.099192064,426.5981909],[.00014800587,2.305860605,206.1855484],[.00009643981,1.696746601,220.4126424],[.00003757161,1.25429514,419.4846439],[.00002716647,5.911666648,639.8972863],[.00001455309,.851616165,433.7117379],[.00001290595,2.917708571,7.113547],[.0000085263,.43572079,316.3918697],[.00000284386,1.618817548,227.5261894],[.00000292185,5.315742513,853.1963818],[.0000027509,3.888641373,103.0927742],[.00000297726,.919092067,632.7837393],[.00000172359,.052151466,647.0108333],[.00000127731,1.207114525,529.6909651],[.00000166237,2.443516132,199.0720014],[.0000015822,5.208501258,110.2063212],[.00000109839,2.456955516,217.2312487]],[[.00020629977,.504824228,213.2990954],[.00003719555,3.998334758,206.1855484],[.00001627158,6.181899395,220.4126424],[.00001346067,0,0],[.00000705842,3.039143088,419.4846439],[.00000365042,5.099286807,426.5981909],[.00000329632,5.2789921,433.7117379],[.00000219335,3.828415338,639.8972863]],[[.00000666252,1.990063402,213.2990954],[.0000063235,5.697783168,206.1855484],[.00000398051,0,0]],[],[]],
    [[[9.55758135801,0,0],[.52921382465,2.392262197,213.2990954],[.01873679934,5.235496051,206.1855484],[.01464663959,1.647630455,426.5981909],[.00821891059,5.935200254,316.3918697],[.00547506899,5.015326285,103.0927742],[.00371684449,2.271148334,220.4126424],[.00361778433,3.139043033,7.113547],[.00140617548,5.70406653,632.7837393],[.00108974737,3.293135956,110.2063212],[.00069007015,5.940996224,419.4846439],[.0006105335,.940377612,639.8972863],[.00048913044,1.557333885,202.2533952],[.00034143794,.195185507,277.0349937],[.00032401718,5.470846069,949.175609],[.00020936573,.46349164,735.8765135],[.00020839118,1.521025906,433.7117379],[.00020746678,5.332556676,199.0720014],[.00015298457,3.059436529,529.6909651],[.00014296479,2.604335379,323.5054167],[.00011993314,5.980514219,846.0828348],[.00011380261,1.731057466,522.5774181],[.00012884128,1.648923104,138.5174969],[.00007752769,5.851913189,95.9792272],[.00009796061,5.20475864,1265.5674786],[.00006465967,.177331601,1052.2683832],[.00006770621,3.004334793,14.227094],[.00005850443,1.455196361,415.5524906],[.00005307481,.59737534,63.7358983],[.00004695746,2.14919037,227.5261894],[.00004043988,1.640103239,209.3669422],[.00003688132,.780161332,412.3710969],[.00003376457,3.695284788,224.3447957],[.00002885348,1.387640776,838.9692878],[.00002976033,5.684679311,210.1177017],[.00003419551,4.945491489,1581.9593483],[.00003460943,1.850888029,175.1660598],[.00003400616,.553867475,350.3321196],[.0000250763,3.538518633,742.9900605],[.00002448325,6.184123863,1368.6602528],[.00002406138,2.965592203,117.3198682],[.00002881181,.179607579,853.1963818],[.00002173959,.015085874,340.770892],[.00002024483,5.054112713,11.0457003],[.00001740254,2.346570435,309.2783227],[.00001861397,5.933616382,625.6701923],[.00001888436,.029684434,3.9321533],[.00001610859,1.173024635,74.7815986],[.00001462631,1.92588134,216.4804892],[.00001474547,5.676704611,203.7378679],[.00001395109,5.936694049,127.4717966],[.00001781165,.763143881,217.2312487],[.00001817186,5.777132258,490.3340892],[.00001472392,1.400649157,137.0330242],[.00001304089,.77235614,647.0108333],[.00001149773,5.740212497,1162.4747044],[.00001126667,4.467078038,265.9892935],[.00001277489,2.984125864,1059.3819302],[.00001207053,.752859332,351.8165923],[.00001071399,1.135672651,1155.3611574],[.00001020922,5.912335128,1685.0521225],[.00001315042,5.112025726,211.8146227],[.00001295553,4.691841399,1898.3512179],[.00001099037,1.817651186,149.5631971],[.00000998462,2.631315969,200.7689225],[.00000985869,2.259928497,956.289156],[.00000932434,3.669807932,554.0699875],[.00000664481,.602977248,728.7629665],[.0000065985,4.666354395,195.1398482],[.0000061774,5.62092,942.062062],[.00000626382,5.942082326,1478.8665741],[.0000048223,1.840701795,479.2883889],[.00000487689,2.793736168,3.1813937],[.00000470086,.83847755,1471.7530271],[.00000451817,5.644684599,2001.4439922],[.00000553128,3.410886008,269.9214467],[.00000534397,1.264433314,275.550521],[.00000472572,1.881985847,515.4638711],[.00000405434,1.640014135,536.8045121],[.00000517196,4.443104505,2214.7430876],[.00000452848,3.003491172,302.1647757],[.0000049434,2.286266751,278.5194664],[.00000489825,5.806314204,191.2076949],[.00000427459,.057413444,284.1485407],[.00000339763,1.401986577,440.8252849],[.00000340627,.890911043,628.8515861],[.00000385974,1.997004025,1272.6810256],[.00000342968,5.856003223,1795.2584437],[.00000341117,2.375852473,525.4981794]],[[.06182981282,.25843515,213.2990954],[.00506577574,.711146509,206.1855484],[.00341394136,5.79635774,426.5981909],[.00188491375,.472157194,220.4126424],[.0018626154,3.141592654,0],[.00143891176,1.407448642,7.113547],[.00049621111,6.017444696,103.0927742],[.00020928189,5.092456545,639.8972863],[.00019952612,1.17560125,419.4846439],[.00018839639,1.608195632,110.2063212],[.00012892827,5.943302584,433.7117379],[.00013876565,.758862044,199.0720014],[.00005396699,1.288524059,14.227094],[.00004869308,.867938942,323.5054167],[.00004247455,.392993845,227.5261894],[.00003252084,1.258534705,95.9792272],[.00002856006,2.167314054,735.8765135],[.00002909411,4.606791548,202.2533952],[.00003081408,3.436625574,522.5774181],[.00001987689,2.450542048,412.3710969],[.00001941309,6.023933851,209.3669422],[.00001581446,1.291917897,210.1177017],[.00001339511,4.308018218,853.1963818],[.0000131559,1.25296446,117.3198682],[.00001203085,1.866546738,316.3918697],[.00001091088,.075272469,216.4804892],[.00000954403,5.151734105,647.0108333],[.00000966012,.479913791,632.7837393],[.00000881827,1.884717245,1052.2683832],[.00000874215,1.402246839,224.3447957],[.00000897512,.983437761,529.6909651],[.00000784866,3.063775175,838.9692878],[.00000739892,1.382253567,625.6701923]],[[.00436902464,4.78671673,213.2990954],[.0007192276,2.500699949,206.1855484],[.00049766792,4.971681509,220.4126424],[.00043220894,3.869404438,426.5981909],[.00029645554,5.963102643,7.113547],[.0000414165,4.106709408,433.7117379],[.00004720909,2.475279924,199.0720014],[.0000378937,3.097710251,639.8972863],[.0000296399,1.372062488,103.0927742],[.00002556363,2.850657215,419.4846439],[.00002208457,6.275888587,110.2063212],[.00002187621,5.855458322,14.227094],[.00001956896,4.92448618,227.5261894],[.00002326801,0,0]],[[.00020315005,3.02186626,213.2990954],[.00008923581,3.191442058,220.4126424],[.00006908677,4.351748894,206.1855484],[.00004087129,4.224069274,7.113547],[.00003879041,2.01056446,426.5981909]],[],[]]],
  Uranus: [[[[5.48129294299,0,0],[.09260408252,.891064215,74.7815986],[.01504247826,3.627192622,1.4844727],[.00365981718,1.899621891,73.2971259],[.00272328132,3.358237105,149.5631971],[.00070328499,5.39254432,63.7358983],[.00068892609,6.09292489,76.2660713],[.00061998592,2.269520405,2.9689454],[.00061950714,2.850989076,11.0457003],[.00026468869,3.141520879,71.8126532],[.00025710505,6.113798429,454.9093665],[.00021078897,4.360594651,148.0787244],[.00017818665,1.744369825,36.6485629],[.00014613471,4.73732048,3.9321533],[.00011162535,5.826819937,224.3447957],[.00010997934,.488654932,138.5174969],[.00009527487,2.955168931,35.1640902],[.00007545543,5.236264407,109.9456888],[.0000422017,3.233285355,70.8494453],[.0000405185,2.277541587,151.0476698],[.00003354607,1.065490089,4.4534181],[.00002926671,4.629036955,9.5612276],[.00003490352,5.483055673,146.5942517],[.00003144093,4.751993076,77.750544],[.0000292241,5.352367434,85.8272988],[.0000227279,4.366008028,70.3281804],[.00002051209,1.517735635,.1118746],[.00002148599,.607458009,38.1330356],[.00001991726,4.924372908,277.0349937],[.00001376208,2.042814091,65.220371],[.0000166691,3.627445809,380.127768],[.00001284183,3.113463369,202.2533952],[.00001150416,.93344454,3.1813937],[.00001533223,2.585934143,52.690198],[.00001281641,.542698695,222.860323],[.000013721,4.196416156,111.4301615],[.00001220998,.199013962,108.4612161],[.00000946195,1.192494631,127.4717966],[.00001150993,4.17898207,33.6796175],[.00001244342,.916126806,2.4476806],[.00001072008,.235645029,62.2514256],[.00001090461,1.775016389,12.530173],[.00000707875,5.182852266,213.2990954],[.00000653401,.965869091,78.7137518],[.00000627562,.18210182,984.6003316],[.00000524495,2.01276707,299.1263943],[.0000055937,3.357767377,.5212649],[.00000606827,5.43209729,529.6909651],[.00000404891,5.986890114,8.0767548],[.00000467211,.414840689,145.109779],[.00000471288,1.406643364,184.7272874],[.00000483219,2.105539902,.9632078],[.00000395614,5.870395809,351.8165923],[.00000433532,5.521429783,183.2428146],[.00000309885,5.833013047,145.6310439],[.00000378609,2.34975805,56.6223513],[.00000398996,.338107654,415.5524906],[.00000300379,5.643539741,22.0914005],[.00000249229,4.746171206,225.8292684],[.00000239334,2.350458747,137.0330242],[.00000294172,5.839168262,39.6175083],[.0000021648,4.778474814,340.770892],[.00000251792,1.636967756,221.3758503],[.00000219621,1.92212988,67.6680516],[.00000201963,1.296930409,.0481841],[.00000224097,.515748635,84.3428261],[.00000216549,6.142118627,5.9378908],[.00000222588,2.843093803,.2606324],[.00000207828,5.5802057,68.8437077],[.00000187474,1.319243263,.1600587],[.00000158028,.738119972,54.1746707],[.00000199146,.95634155,152.5321426],[.00000168648,5.878740009,18.1592473],[.000001703,3.677175207,5.416626],[.00000193652,1.888001226,456.3938392],[.00000192998,.916160585,453.4248938],[.00000181934,3.536240292,79.2350167],[.00000173145,1.538607281,160.6088974],[.00000164588,1.423797148,106.9767434],[.00000171968,5.679526855,219.8913776],[.00000162792,3.050293777,112.9146342],[.00000146653,1.263001723,59.803745],[.00000139453,5.385977234,32.1951448],[.00000138585,4.259947867,909.8187331],[.00000143058,1.299954876,35.4247227],[.0000012384,1.373599903,7.113547],[.00000104414,5.028208888,.7507595],[.00000103277,.680953013,14.9778535],[.00000094741,.906740904,74.669724],[.00000082978,2.928287184,265.9892935],[.00000110163,2.02685779,554.0699875],[.00000094226,3.942663283,74.8934732],[.00000079858,1.014468292,6.5922821],[.00000109376,5.705818333,77.9629923],[.00000085876,1.706494356,82.8583534],[.00000103562,1.457702702,24.3790224],[.00000074667,4.631775526,69.3649726],[.00000079919,3.009740842,297.6419216],[.00000084502,.368871896,186.2117601],[.0000008881,.524813306,181.7583419],[.00000070303,1.1898688,66.7048437],[.00000069965,.874760819,305.3461694],[.00000069927,3.761027493,131.4039499],[.00000084604,5.887251833,256.5399405],[.00000074341,6.242713238,447.7958195],[.0000006231,.169013766,479.2883889],[.00000072726,2.848927757,462.0229135],[.0000006906,4.439348544,39.3568759],[.00000076568,4.587211103,6.2197751],[.00000073387,4.276034486,87.3117715],[.00000055307,1.496365441,71.6002048],[.00000057291,1.630151655,143.6253063],[.00000061661,3.186047435,77.2292791],[.00000057634,3.671806854,51.2057253],[.00000050289,1.122793846,20.6069278],[.00000053744,5.518909862,128.9562693],[.00000057894,2.668775934,381.6122407],[.00000058112,1.586293522,60.7669529],[.00000045382,.480539331,14.0146457],[.00000037581,6.068229319,211.8146227],[.0000003864,3.435970502,153.4953504],[.00000046087,4.362016396,75.7448064],[.00000040088,4.573339275,46.2097905],[.00000034229,2.939677822,140.0019696],[.00000038669,5.589410742,99.160621],[.00000034827,1.02792863,203.7378679],[.00000040024,.698896674,218.4069049],[.00000032538,4.216256574,200.7689225],[.00000031865,5.509615034,72.333918],[.00000041695,3.824380311,81.0013737],[.00000034795,.393634902,1.3725981],[.00000039775,6.056008369,293.1885034],[.00000036279,1.665860854,258.0244132],[.00000035442,1.966528065,835.0371345],[.00000035361,3.7225869,692.5874844],[.00000034472,1.079079455,191.2076949],[.00000034227,6.056172727,275.550521]],[[75.02543121646,0,0],[.00154458244,5.242016581,74.7815986],[.00024456413,1.712557053,1.4844727],[.00009257828,.428446391,11.0457003],[.00008265977,1.502200351,63.7358983],[.00007841715,1.319836073,149.5631971],[.00003899105,.46483574,3.9321533],[.00002283777,4.17367534,76.2660713],[.000019266,.530130802,2.9689454],[.00001232727,1.586344582,70.8494453],[.00000791206,5.436412241,3.1813937],[.00000766954,1.995554096,73.2971259],[.00000481671,2.984019969,85.8272988],[.00000449798,4.138262375,138.5174969],[.000004456,3.723004003,224.3447957],[.00000426554,4.731260594,71.8126532],[.00000347735,2.453722613,9.5612276],[.00000353752,2.583244969,148.0787244],[.00000317084,5.578552321,52.690198],[.0000017992,5.683677309,12.530173],[.00000171084,3.000600753,78.7137518],[.00000205585,2.362631443,2.4476806],[.00000158029,2.909319695,.9632078],[.00000189068,4.202428814,56.6223513],[.0000015467,5.590839256,4.4534181],[.00000183762,.283710047,151.0476698],[.00000143464,2.590492467,62.2514256],[.00000151984,2.942173269,77.750544],[.00000153515,4.651868859,35.1640902],[.00000121452,4.148392049,127.4717966],[.00000115546,3.732246038,65.220371],[.00000102022,4.18754518,145.6310439],[.00000101718,6.03385875,.1118746],[.00000088202,3.99035788,18.1592473],[.00000087549,6.155207876,202.2533952],[.0000008053,2.641247439,22.0914005],[.00000072047,6.045459336,70.3281804],[.0000006857,4.050718953,77.9629923]],[[.00053033277,0,0],[.00002357636,2.260146617,74.7815986],[.00000769129,4.525610418,11.0457003],[.00000551533,3.25814281,63.7358983],[.00000541532,2.275739074,3.9321533],[.00000529473,4.923484338,1.4844727],[.00000257521,3.690592169,3.1813937],[.00000238835,5.858066384,149.5631971],[.00000181904,6.217636034,70.8494453]],[],[],[]],
    [[[.01346277639,2.618778105,74.7815986],[.00062341405,5.081111759,149.5631971],[.00061601203,3.141592654,0],[.00009963744,1.616038764,76.2660713],[.00009926151,.576303879,73.2971259],[.00003259455,1.26119386,224.3447957],[.00002972318,2.243670355,1.4844727],[.00002010257,6.055504011,148.0787244],[.00001522172,.279603864,63.7358983],[.00000924055,4.038229279,151.0476698],[.00000760624,6.140004319,71.8126532],[.00000420265,5.212799848,11.0457003],[.00000430668,3.554450349,213.2990954],[.00000436843,3.380825243,529.6909651],[.00000522309,3.320851948,138.5174969],[.00000434625,.340652819,77.750544],[.0000046263,.742567276,85.8272988],[.00000232649,2.257164214,222.860323],[.00000215838,1.591217049,38.1330356],[.00000244698,.787951503,2.9689454],[.00000179935,3.724879527,299.1263943],[.00000174895,1.235502622,146.5942517],[.00000173667,1.936542691,380.127768],[.00000160368,5.336354365,111.4301615],[.00000144064,5.962393264,35.1640902],[.00000102049,2.618762565,78.7137518],[.00000116363,5.7387719,70.8494453],[.00000106441,.94103113,70.3281804],[.00000086163,.702625066,39.6175083]],[[.00206366162,4.123943114,74.7815986],[.0000856323,.338199862,149.5631971],[.00001725703,2.121931599,73.2971259],[.0000136886,3.06861722,76.2660713],[.00001374449,0,0],[.00000399847,2.847670378,224.3447957],[.00000450639,3.77656181,1.4844727],[.00000307214,1.254567667,148.0787244]],[[.00009211656,5.800443058,74.7815986],[.00000556926,0,0]],[],[]],
    [[[19.21264847881,0,0],[.88784984055,5.60377527,74.7815986],[.03440835545,.32836099,73.2971259],[.02055653495,1.7829517,149.5631971],[.00649321851,4.522472981,76.2660713],[.00602248144,3.860038205,63.7358983],[.00496404171,1.401399347,454.9093665],[.00338525522,1.580026829,138.5174969],[.00243508222,1.570865951,71.8126532],[.00190521915,1.998093645,1.4844727],[.00161858251,2.791378635,148.0787244],[.00143705902,1.383685745,11.0457003],[.00093192359,.174371936,36.6485629],[.00071424265,4.245093274,224.3447957],[.00089805842,3.661053663,109.9456888],[.00039009624,1.669711289,70.8494453],[.00046677322,1.399765639,35.1640902],[.00039025681,3.362347107,277.0349937],[.0003675516,3.886489347,146.5942517],[.00030348875,.701004463,151.0476698],[.00029156264,3.180561746,77.750544],[.00020471584,1.555889615,202.2533952],[.0002562036,5.256562928,380.127768],[.00025785805,3.785377415,85.8272988],[.00022637152,.725191377,529.6909651],[.00020473163,2.796398116,70.3281804],[.00017900561,.554554886,2.9689454],[.00012328151,5.960391509,127.4717966],[.00014701566,4.904344066,108.4612161],[.00011494701,.437740279,65.220371],[.00015502809,5.354050376,38.1330356],[.00010792699,1.421048585,213.2990954],[.00011696085,3.298255991,3.9321533],[.00011959355,1.750440722,984.6003316],[.00012896507,2.621540182,111.4301615],[.00011852996,.993428146,52.690198],[.00009111446,4.996386,62.2514256],[.0000842055,5.253507166,222.860323],[.00007449125,.79491906,351.8165923],[.00008402147,5.038775165,415.5524906],[.0000604637,5.679609484,78.7137518],[.00005524133,3.114994842,9.5612276],[.00007329454,3.972775278,183.2428146],[.00005444878,5.105756354,145.109779],[.00005238103,2.629601418,33.6796175],[.00004079167,3.220647887,340.770892],[.00003801606,6.109855585,184.7272874],[.00003919476,4.250152889,39.6175083],[.00002940492,2.146374603,137.0330242],[.00003781219,3.458402729,456.3938392],[.00002942239,.423938089,299.1263943],[.00003686787,2.487181165,453.4248938],[.00003101743,4.140310639,219.8913776],[.00002962641,.82977992,56.6223513],[.00002937799,3.676574509,140.0019696],[.00002865128,.309969038,12.530173],[.00002538032,4.85457832,131.4039499],[.0000196251,5.243422241,84.3428261],[.0000236355,.442533284,554.0699875],[.00001979394,6.128361817,106.9767434],[.00002182572,2.940404316,305.3461694],[.00001962974,.041147391,221.3758503],[.0000182956,4.011057716,68.8437077],[.0000164292,.355641026,67.6680516],[.0000158485,3.162671718,225.8292684],[.00001848655,2.911117594,909.8187331],[.0000163243,4.230617928,22.0914005],[.0000140139,1.390840235,265.9892935],[.00001403717,5.635636375,4.4534181],[.00001655866,1.964312974,79.2350167],[.00001248978,5.440273809,54.1746707],[.00001563447,1.479178355,112.9146342],[.00001248054,4.889843536,479.2883889],[.00001197439,2.521857449,145.6310439],[.00001506952,5.241861856,181.7583419],[.00001481746,5.662030469,152.5321426],[.00001438838,1.530462876,447.7958195],[.00001408514,4.419217496,462.0229135],[.00001477112,4.322146906,256.5399405],[.00001228314,5.97703331,59.803745],[.00001249958,6.244845461,160.6088974],[.00000906468,5.620258695,74.669724],[.00001090681,4.153938138,77.9629923],[.00000844931,.129433986,82.8583534],[.00000900363,2.373159258,74.8934732],[.00001071957,1.742867143,528.2064924],[.00000689708,3.0809706,69.3649726],[.00000718559,4.000475093,128.9562693],[.00000699574,.039871681,143.6253063],[.00000759004,2.137000574,692.5874844],[.00000710449,5.416057551,218.4069049],[.00000651632,4.423400616,18.1592473],[.00000710276,4.2196726,381.6122407],[.00000710134,4.48972172,293.1885034],[.00000705482,.455211777,835.0371345],[.00000641914,2.71127457,87.3117715]],[[.0147989637,3.672057053,74.7815986],[.00071212085,6.226010067,63.7358983],[.00068626972,6.134112651,149.5631971],[.00020857262,5.246254942,11.0457003],[.00021468152,2.601767043,76.2660713],[.00024059649,3.141592654,0],[.00011405346,.018484616,70.8494453],[.00007496775,.423600333,73.2971259],[.000042438,1.416923504,85.8272988],[.00003505936,2.583540489,138.5174969],[.00003228835,5.254996029,3.9321533],[.00003926694,3.155139913,71.8126532],[.0000306001,.153218932,1.4844727],[.00003578446,2.311606683,224.3447957],[.00002564251,.980768464,148.0787244],[.00002429445,3.994401225,52.690198],[.00001644719,2.653493131,127.4717966],[.00001583766,1.430456192,78.7137518],[.00001413112,4.574618921,202.2533952],[.00001489525,2.675591673,56.6223513],[.00001403237,1.369853497,77.750544],[.00001508028,5.059963254,151.0476698]],[[.00022439904,.699531188,74.7815986],[.00004727037,1.699016415,63.7358983]],[],[]]],
  Neptune: [[[[5.31188633047,0,0],[.01798475509,2.901012731,38.1330356],[.01019727662,.485809237,1.4844727],[.00124531845,4.830080907,36.6485629],[.0004206445,5.410549916,2.9689454],[.00037714589,6.092218349,35.1640902],[.00033784734,1.244888656,76.2660713],[.00016482741,.000077293,491.5579295],[.00009198582,4.937470599,39.6175083],[.00008994249,.274621426,175.1660598],[.00004216235,1.987119144,73.2971259],[.00003364818,1.035901218,33.6796175],[.000022848,4.206069326,4.4534181],[.00001433512,2.783404327,74.7815986],[.0000090024,2.076067024,109.9456888],[.00000744996,3.190325301,71.8126532],[.00000506206,5.747853703,114.3991069],[.00000399552,.349723426,1021.2488946],[.00000345195,3.461862102,41.1019811],[.00000306338,.496840399,.5212649],[.00000287322,4.50523446,.0481841],[.00000323004,2.248151886,32.1951448],[.00000340323,3.303699004,77.750544],[.00000266605,4.889326095,.9632078],[.00000227079,1.797130545,453.4248938],[.00000244722,1.246933379,9.5612276],[.00000232887,2.50459795,137.0330242],[.0000028217,2.245655797,146.5942517],[.00000251941,5.781665973,388.4651552],[.0000015018,2.997061104,5.9378908],[.00000170404,3.323906307,108.4612161],[.00000151401,2.191530943,33.9402499],[.00000148295,.859489861,111.4301615],[.00000118672,3.677062043,2.4476806],[.00000101821,5.70539237,.1118746],[.00000097873,2.805182605,8.0767548],[.00000103054,4.40441222,70.3281804],[.00000103305,.040789667,.2606324],[.000001093,2.41599378,183.2428146],[.00000073938,1.328050415,529.6909651],[.00000077725,4.164465164,4.1927857],[.00000086379,4.22834506,490.0734567],[.00000081536,5.199080462,493.0424022]],[[38.37687716731,0,0],[.00016604187,4.863191296,1.4844727],[.00015807148,2.279234885,38.1330356],[.00003334701,3.68199676,76.2660713],[.0000130584,3.673208135,2.9689454],[.00000604832,1.504777475,35.1640902],[.00000178623,3.453185241,39.6175083]],[[.00053892649,0,0]],[],[],[]],
    [[[.03088622933,1.441043726,38.1330356],[.00027780087,5.912718828,76.2660713],[.00027623609,0,0],[.0001535549,2.521237995,36.6485629],[.00015448133,3.508770809,39.6175083],[.00001999919,1.509986695,74.7815986],[.0000196754,4.377781958,1.4844727],[.00001015137,3.215610359,35.1640902],[.00000605767,2.802466014,73.2971259],[.00000594878,2.128927081,41.1019811],[.00000588805,3.186558825,2.9689454],[.0000040183,4.168832872,114.3991069],[.00000254333,3.271204994,453.4248938],[.00000261647,3.767227047,213.2990954],[.00000279964,1.681653097,77.750544],[.0000020559,4.256523489,529.6909651]],[[.00227279214,3.807930899,38.1330356],[.0000180312,1.975764854,76.2660713],[.00001385733,4.82555548,36.6485629],[.000014333,3.141592654,0],[.00001073298,6.080542407,39.6175083]],[[.00009690766,5.571237503,38.1330356]],[],[],[]],
    [[[30.07013206102,0,0],[.2706225949,1.329994589,38.1330356],[.01691764281,3.251861389,36.6485629],[.00807830737,5.185928362,1.4844727],[.00537760613,4.521139028,35.1640902],[.00495725642,1.571056548,491.5579295],[.0027457197,1.845522568,175.1660598],[.00135134095,3.372206074,39.6175083],[.00121801825,5.797544443,76.2660713],[.00100895397,.377027487,73.2971259],[.00069791722,3.796172269,2.9689454],[.00046687838,5.749378101,33.6796175],[.00024593778,.508017282,109.9456888],[.00016939242,1.59422167,71.8126532],[.00014229686,1.077861129,74.7815986],[.00012011825,1.920621316,1021.2488946],[.00008394731,.678168955,146.5942517],[.000075718,1.071492634,388.4651552],[.00005720852,2.590595123,4.4534181],[.00004839672,1.906859911,41.1019811],[.00004483492,2.905734575,529.6909651],[.00004270202,3.413438658,453.4248938],[.0000435379,.679856624,32.1951448],[.00004420804,1.749937965,108.4612161],[.00002881063,1.986001051,137.0330242],[.00002635535,3.097559434,213.2990954],[.0000338093,.848106833,183.2428146],[.00002878942,3.674159019,350.3321196],[.00002306293,2.809629357,70.3281804],[.00002530149,5.79839567,490.0734567],[.00002523132,.486308,493.0424022],[.00002087303,.618583783,33.9402499],[.00001976522,5.117030446,168.0525128]],[[.00236338502,.704980112,38.1330356],[.00013220279,3.320154999,1.4844727],[.00008621863,6.216289516,35.1640902]],[],[],[]]]
};
// ═══ END GENERATED ═══
