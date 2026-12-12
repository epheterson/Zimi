// ── Almanac: Moments ──
// A Moment is a place and an instant: choosing one moves the Almanac's place and clock together, and a pill above the clock
// names it with an x that returns to now and the person's own place. A Moment is a way of moving the clock, so the clock keeps
// its form (it is the existing time travel and the existing place override that a link's place uses; nothing here draws a clock).
//
// Where they come from: the person's own (made from the place and time on show, or from a typed date and place; kept with the
// account, almanac-moments.js _momRead/_momWrite), every orbital launch (earth/launches-v1.json: the launch at its pad, the
// release of its satellites, and the train they make over the person's place) and the ascents off the Moon, and a night relived
// (a place and a date: what was worth looking up for, ranked, each one a Moment).
//
// Satellites as they were. Zimi has no element sets from the past, so a Moment far from now cannot draw today's catalogue
// run backwards. Two things are done instead (and the sheet says so, in one line):
//   - at a Moment, a catalogue satellite is drawn only when it had been launched and its elements were made near that instant
//     (almanac-sats.js _asAtMoment), so today's catalogue goes away from a Moment that is not near now;
//   - a train in its first days is modelled from its launch (the table, and AE_MOMENT_REF, which the Almanac's reference
//     lists with sources): Starlink's sixty satellites, or the payloads of any other release into a low near-circular orbit,
//     released on the orbit the launch made, spaced a little further apart every day, held at the release height (Starlink's
//     climb to their shell after a couple of days). Each is given synthetic elements and run through
//     the same SGP4 as every other satellite, in the live sky (almanac-onesky.js's one registry) and in the 3D view.
// Loaded the first time the 3D Go sheet's Moments tab is shown or a search is typed in it (almanac-3dui.js _aeMomentsStart), never with the page.

var MOM_LAUNCHES_URL = _almAsset('/static/earth/launches-v1.json');
var MOM_FLAG_FAILED = 1, MOM_FLAG_TIME_ESTIMATED = 2, MOM_FLAG_MOON = 4;   // a launch row's flags (scripts/build_launches.py)
var MOM_MAX = 60, MOM_NAME_MAX = 60;       // a person's Moments kept (the account's setting is one value of at most 16 KB), and the longest name
var MOM_ORBIT_STANDIN = 2;                 // a launch row's orbit column: 2 = the release orbit is a stand-in (the median of its kind), not the satellites' own
var MOM_NORAD_BASE = 990000;               // the synthetic elements' catalogue numbers: nothing real is that high
var MOM_SIGHT_STEP_S = 30, MOM_SIGHT_MIN_EL = 10, MOM_SIGHT_MIN_N = 3, MOM_SIGHT_REACH_KM = 3200, MOM_SIGHT_SUN_ALT = -6;   // the search for the first night a train is over a place
var MOM_SKY_TAIL = { steps: 3, stepS: 1.5, fade: 1.6 };   // the tail each point of a train draws, as the catalogue's satellites do
var MOM_LAUNCH_PITCH_DEG = AE_MOMENT_REF.launchPitchDeg, MOM_ZENITH_ALT = AE_MOMENT_REF.zenithAltDeg, MOM_SHADOW_HEADING = AE_MOMENT_REF.shadowHeadingDeg;
var MOM_POINT_PX = 5;                      // a train's points in the 3D view (a size below the selected satellite's, which is drawn plain)
var MOM_RGB = [0.43, 0.91, 0.85];          // Starlink's colour in the 3D view (almanac-sats.js AS_GROUP_COLOR.starlink)
var _momR = AE_MOMENT_REF;

// ── The model (no page in it: tests run these from their source) ──
// The rate a circular orbit at this height goes round (radians a second).
function _momRate(altKm) { var a = _momR.earthRadiusKm + altKm; return Math.sqrt(_momR.muKm3S2 / (a * a * a)); }
// The climb a day of the era a launch is in, and the working shell of its inclination (AE_MOMENT_REF.eras, .shells).
function _momEra(L) {
  var t = L.ms, era = _momR.eras[0];
  _momR.eras.forEach(function (e) { if (t >= e.fromMs) era = e; });
  return L.kind === 'starlink' ? era : { raiseKmDay: 0 };   // only Starlink's satellites raise themselves; the others stay where they were released
}
function _momShellKm(L) {
  if (L.kind !== 'starlink') return L.altKm;
  var best = _momR.shells[0];
  _momR.shells.forEach(function (s) { if (Math.abs(s.incDeg - L.incDeg) < Math.abs(best.incDeg - L.incDeg)) best = s; });
  return best.km;
}
// Their height, a number of days after the launch: held where they were released, then climbing to the working shell.
function _momAltKm(L, days) {
  return Math.max(L.altKm, Math.min(_momShellKm(L), L.altKm + Math.max(0, days - _momR.holdDays) * _momEra(L).raiseKmDay));
}
function _momSpacingDeg(days) { return _momR.spacingStartDeg + _momR.spacingDegPerDay * Math.max(0, days); }
// Whether a launch released a train this model can draw: Starlink's always, any other when it released enough payloads into a
// low, near-circular orbit of a known inclination (AE_MOMENT_REF: trainMinN to trainMaxKm).
function _momTrainable(L) {
  if (L.kind === 'starlink') return true;
  if (L.kind !== 'other' || L.failed || !L.hasOrbit || L.lat === null) return false;
  return L.n >= _momR.trainMinN && L.n <= _momR.trainMaxN && L.incDeg > 0 && L.altKm >= _momR.trainMinKm && L.altKm <= _momR.trainMaxKm && L.apoKm - L.perKm <= _momR.trainMaxEccKm;
}
function _momReleaseAfterS(L) { return L.kind === 'starlink' ? _momR.insertAfterS : _momR.releaseAfterOtherS; }
function _momMagAt550(L) { return L.kind === 'starlink' ? _momR.magAt550 : _momR.magAt550Other; }
function _momRgb(L) { return L.kind === 'starlink' ? MOM_RGB : _momR.colorOther; }
// Where the train's middle is when it is released: the orbit's plane (right ascension of the node) from where the pad was
// turned to at lift-off, and how far round the orbit the release is (angle from the node).
function _momRelease(L) {
  var inc = L.incDeg * DEG_TO_RAD, lat = L.lat * DEG_TO_RAD, tL = L.ms;
  var uPad = Math.asin(Math.min(1, Math.sin(lat) / Math.sin(inc)));        // the first crossing of the pad's latitude, going north
  var dLon = Math.atan2(Math.cos(inc) * Math.sin(uPad), Math.cos(uPad));    // from the node to that point, along the equator
  return { t: tL + _momReleaseAfterS(L) * 1000, raan: _aeGmst(tL) + L.lon * DEG_TO_RAD - dLon, u: uPad + _momR.insertArcDeg * DEG_TO_RAD };
}
// The train's middle at an instant: angle round the orbit and node, added up from the release (the orbit climbs, and the node
// drifts west with the Earth's bulge, so each step is its own).
function _momMiddle(L, ms) {
  var r = _momRelease(L), t = r.t, u = r.u, raan = r.raan, inc = L.incDeg * DEG_TO_RAD, tL = L.ms, alt = L.altKm;
  while (t < ms) {
    var dt = Math.min(_momR.stepS * 1000, ms - t);
    alt = _momAltKm(L, (t + dt / 2 - tL) / MS_PER_DAY);
    var n = _momRate(alt), a = _momR.earthRadiusKm + alt;
    u += n * dt / 1000;
    raan -= 1.5 * _momR.j2 * Math.pow(_momR.earthRadiusKm / a, 2) * n * Math.cos(inc) * dt / 1000;
    t += dt;
  }
  return { u: u, raan: raan, altKm: _momAltKm(L, (ms - tL) / MS_PER_DAY) };
}
// A launch whose satellites never kept their orbit (AE_MOMENT_REF.lostIds): no train is drawn for it.
function _momLost(L) { return _momR.lostIds.indexOf(L.id) >= 0 || (L.failed && L.kind === 'starlink'); }
// A launch that lost part of its train after release (AE_MOMENT_REF.partialLosses): how many of its satellites are still up
// days after the launch. The ones the public catalogue holds a decay date for come down on that date (decayDays); the rest
// were never catalogued and come down evenly between the first and the last of those dates, so the train thins.
function _momCount(L, ms) {
  var loss = _momR.partialLosses[L.id];
  if (!loss) return L.n;
  var d = (ms - L.ms) / MS_PER_DAY, dated = loss.decayDays || [], undated = L.n - loss.kept - dated.length;
  var f = Math.max(0, Math.min(1, (d - loss.fromDays) / (loss.toDays - loss.fromDays)));
  return L.n - dated.filter(function (x) { return x <= d; }).length - Math.round(undated * f);
}
// Whether satellite k is still up: the ones that come down first are spread along the train, not taken from one end.
function _momAlive(L, k, ms) { return ((k * _momR.lossStride) % L.n) < _momCount(L, ms); }
// Whether the train exists at an instant: after it is released, and for trainDays after the launch (never for a lost launch).
function _momTrainAt(L, ms) {
  if (ms < L.ms || ms > L.ms + _momR.trainDays * MS_PER_DAY) return false;   // (the cheap test first: this runs over every launch each frame)
  return !_momLost(L) && _momTrainable(L) && ms >= _momRelease(L).t;
}
// How much of the tail a point draws: a tail longer than half the gap to its neighbour runs the points into one streak, so
// while the gap is small (the first days) the tail shrinks with it. 1 = the full tail.
function _momTailScale(L, ms) {
  var days = (ms - L.ms) / MS_PER_DAY, a = _momR.earthRadiusKm + _momAltKm(L, days);
  var gapKm = a * _momSpacingDeg(days) * DEG_TO_RAD, tailKm = _momRate(_momAltKm(L, days)) * a * MOM_SKY_TAIL.steps * MOM_SKY_TAIL.stepS;
  return Math.min(1, _momR.tailShare * gapKm / tailKm);
}
function _momDeg(rad) { return (((rad / DEG_TO_RAD) % 360) + 360) % 360; }
// One element set for each satellite, for the epoch at the middle of a bucket of bucketS seconds (the middle is made again
// for each bucket, so the elements never run far from where they were made).
function _momOmms(L, epochMs) {
  var mid = _momMiddle(L, epochMs), days = (epochMs - L.ms) / MS_PER_DAY, gap = _momSpacingDeg(days) * DEG_TO_RAD, out = [];
  for (var k = 0; k < L.n; k++) {
    out.push({
      OBJECT_NAME: L.name + ' ' + (k + 1), NORAD_CAT_ID: MOM_NORAD_BASE + k, EPOCH: new Date(epochMs).toISOString(),
      MEAN_MOTION: _momRate(mid.altKm) * 86400 / (2 * Math.PI), ECCENTRICITY: _momR.eccentricity, INCLINATION: L.incDeg,
      RA_OF_ASC_NODE: _momDeg(mid.raan), ARG_OF_PERICENTER: 0, MEAN_ANOMALY: _momDeg(mid.u + (k - (L.n - 1) / 2) * gap),
      BSTAR: 0, MEAN_MOTION_DOT: 0, MEAN_MOTION_DDOT: 0
    });
  }
  return out;
}
// The satellite records for an instant, kept for the bucket it falls in: { epochMs, recs }. null when there is no train then.
var _momBuckets = {};
function _momRecs(lib, L, ms) {
  if (!_momTrainAt(L, ms)) return null;
  var span = _momR.bucketS * 1000, b = Math.floor(ms / span), key = L.id + ':' + b, hit = _momBuckets[key];
  if (hit) return hit;
  var epochMs = Math.max(_momRelease(L).t, (b + 0.5) * span), recs = [];
  _momOmms(L, epochMs).forEach(function (omm) { var r = lib.json2satrec(omm); if (!r.error) recs.push(r); });
  var keys = Object.keys(_momBuckets);
  if (keys.length > 8) delete _momBuckets[keys[0]];   // the few buckets a clock running by is in
  return (_momBuckets[key] = { L: L, epochMs: epochMs, recs: recs });
}
// A satellite's place in the Earth-fixed frame's TEME at an instant, km: null when SGP4 has no answer.
function _momPos(lib, set, k, ms) {
  var pv = lib.sgp4(set.recs[k], (ms - set.epochMs) / 60000);
  return pv && pv.position && typeof pv.position.x === 'number' && !isNaN(pv.position.x) ? pv.position : null;
}
// What a place sees of a train at an instant: for each satellite, up and lit, where and how bright. look(posKm, ms, place) gives {el, az, range}.
function _momSeen(lib, L, ms, place, look) {
  var set = _momRecs(lib, L, ms), out = [];
  if (!set) return out;
  var sun = _aeSunUnit(ms);
  for (var k = 0; k < set.recs.length; k++) {
    if (!_momAlive(L, k, ms)) continue;
    var p = _momPos(lib, set, k, ms);
    if (!p || _aeInShadow([p.x, p.y, p.z], sun, _momR.earthRadiusKm)) continue;   // (lit unless in the cylinder of the Earth's shadow; p is TEME, km)
    var lk = look(p, ms, place);
    if (lk.el < 0) continue;
    out.push({ k: k, az: lk.az, el: lk.el, range: lk.range, mag: _momMagAt550(L) + 5 * Math.log10(lk.range / _momR.magRefKm) });
  }
  return out;
}
// The brightest of what a place sees: the nearest (the magnitude falls with the range).
function _momBrightest(seen) {
  return seen.reduce(function (b, s) { return !b || s.range < b.range ? s : b; }, null);
}

// ── The state ──
var _mom = { active: null, home: null, face: null, pitch: null, faceFor: null, launches: null, loading: null, lib: null, sky: null, skyOff: null, cloud: null, track: null, more: 0, relived: null, eclipses: null };
function _momActive() { return !!_mom.active; }

// What the table gives (rows under cols, as the build writes them), each launch with its pad's place folded in (lat, lon, pad),
// newest first. Its release height is the middle of the perigee and apogee it was released into.
// kind: 'starlink' (its ids start sl-), 'moon' (an ascent off the Moon: lat and lon are the site's on the Moon) or 'other'.
function _momExpand(j) {
  var ix = {};
  j.cols.forEach(function (c, i) { ix[c] = i; });
  return j.rows.map(function (r) {
    var s = j.sites[r[ix.site]], fl = r[ix.flags] || 0, id = r[ix.id], veh = j.vehicles[r[ix.veh]] || '', has = r[ix.perKm] !== null && r[ix.apoKm] !== null && r[ix.incDeg] !== null;
    return { id: id, name: r[ix.name] || veh, vehicle: veh, ms: r[ix.t] * 1000, utc: new Date(r[ix.t] * 1000).toISOString(), n: r[ix.n], incDeg: r[ix.incDeg], perKm: r[ix.perKm], apoKm: r[ix.apoKm],
      altKm: has ? (r[ix.perKm] + r[ix.apoKm]) / 2 : null, hasOrbit: has, orbit: r[ix.orbit], lat: s.lat, lon: s.lon, padName: s.name, moon: !!(fl & MOM_FLAG_MOON),
      failed: !!(fl & MOM_FLAG_FAILED), timeEstimated: !!(fl & MOM_FLAG_TIME_ESTIMATED), kind: (fl & MOM_FLAG_MOON) ? 'moon' : id.indexOf('sl-') === 0 ? 'starlink' : 'other' };
  }).sort(function (a, b) { return b.ms - a.ms; });
}
function _momLoadLaunches() {
  if (_mom.launches) return Promise.resolve(_mom.launches);
  if (!_mom.loading) _mom.loading = fetch(MOM_LAUNCHES_URL).then(function (r) { if (!r.ok) throw new Error('launches'); return r.json(); }).then(function (j) {
    _mom.launches = _momExpand(j);
    _mom.source = j.source;
    return _mom.launches;
  }).catch(function (e) { _mom.loading = null; throw e; });
  return _mom.loading;
}
// The libraries the live sky and 3D view need (SGP4, and almanac-sats.js's look-angle helper), once.
function _momLibs() {
  if (_mom.lib) return Promise.resolve(_mom.lib);
  return Promise.all([_aeLoadSgp4(), _aeLoadJs(AE_SATS_JS)]).then(function (r) {
    if (!r[1] || typeof _asLook !== 'function') throw new Error('sats');
    return (_mom.lib = r[0]);
  });
}
// The trains that exist at an instant.
function _momTrainsAt(ms) { return (_mom.launches || []).filter(function (L) { return _momTrainAt(L, ms); }); }

// ── Moving the Almanac ──
// Sets the place and the clock together: the place the way a link's is (never stored), the clock by the time travel's own jump.
function _momSet(m) {
  if (!m || !_almValidLatLon(m.lat, m.lon) || !isFinite(m.t)) return false;
  _mom.overAsk = null;   // a Moment chosen: an Over me still searching is too late
  // A mission, a landing site or the ground is left first, its clock put back as its way out does. Left after the clock went to
  // the Moment (by the view's landing), that put-back ran last: the clock went back to now and the Moment was dropped with it.
  if (typeof _aeHudLeaveGround === 'function' && typeof _ae !== 'undefined' && _ae) _aeHudLeaveGround();
  if (!_mom.active) _mom.home = _getLocation();
  _almLinkPlace = { lat: m.lat, lon: m.lon };
  _almSelectedTz = _almTzForLocation(m.lat, m.lon);
  _mom.active = { id: m.id || '', name: m.name || '', place: m.place || '', lat: m.lat, lon: m.lon, t: m.t, launch: m.launch || '', eclipse: m.eclipse || '', body: m.body || m.eclipse || '' };
  var look = typeof m.az === 'number' ? { az: m.az, pitch: typeof m.pitch === 'number' ? m.pitch : MOM_LAUNCH_PITCH_DEG } : _momEclipseLook(_mom.active);   // a Moment may carry the way to look (a launch seen from afar)
  _mom.face = look ? look.az : null; _mom.pitch = look ? look.pitch : null; _mom.faceFor = look ? _mom.active : null;
  _momFaceApply();
  _momSkySync();
  _almClockGoTo(new Date(m.t), true);   // (a Moment within the minute stays a Moment: no snap to live time)
  _momLand(_mom.active);
  _momPaintAll();
  _momChanged();
  _momLoadLaunches().then(function () { _momSkySync(); _momFaceSync(); _momChanged(); }, function () {});
  return true;
}
// x, Now and closing the Almanac: the clock goes back to now (when asked to) and the place to the person's own.
function _momReset(goNow) {
  if (!_mom.active) return;
  _mom.active = null; _mom.home = null; _mom.face = null; _mom.pitch = null; _mom.faceFor = null;
  _momTrackDrop();
  _momFaceApply();
  _almLinkPlace = null; _almSelectedTz = null;
  _momSkySync();
  _momPaintAll();
  _momChanged();
  if (goNow) _almBackToToday();
}
// ── Facing ──
// A Moment with a train turns the live sky (and Look, which starts from the same default heading: almanac-onesky.js
// _osDefaultHeading) toward the train's brightest satellite, so the dots are in frame. At a launch with no train yet (the lift-off
// itself) it faces the way the rocket climbs: the launch azimuth. An eclipse faces the Sun (the Moon, for a lunar one).
function _momFacing() { return _mom.active && typeof _mom.face === 'number' ? _mom.face : null; }
// And how high it looks (degrees above the horizon), null when the Moment says nothing: a launch looks a little above the horizon
// along the ascent, a train at its brightest satellite, an eclipse at its body's height (almanac-onesky.js _osDefaultPitch).
function _momPitch() { return _mom.active && typeof _mom.face === 'number' && typeof _mom.pitch === 'number' ? _mom.pitch : null; }
// The bearing a launch from the pad flies (degrees from north): sin(azimuth) = cos(inclination) / cos(latitude), the northbound
// branch the modelled orbit takes (Sutton & Biblarz, Rocket Propulsion Elements, the launch azimuth for a given inclination).
function _momLaunchAz(L) {
  return _momDeg(Math.asin(Math.max(-1, Math.min(1, Math.cos(L.incDeg * DEG_TO_RAD) / Math.cos(L.lat * DEG_TO_RAD)))));
}
// Where the Sun or the Moon is from a place at an instant, from the Almanac's own positions: a bearing from north (az) and its height above the horizon (alt), degrees.
function _momBodyLook(ms, lat, lon, body) {
  var sc = _aeSceneAt(ms), d = _aeSub(_aeSceneToFixed(body === 'moon' ? sc.moon : sc.sun, sc.gast), _aeGeodeticToFixed(lat, lon));
  var la = lat * DEG_TO_RAD, lo = lon * DEG_TO_RAD;
  var east = -Math.sin(lo) * d[0] + Math.cos(lo) * d[1];
  var north = -Math.sin(la) * Math.cos(lo) * d[0] - Math.sin(la) * Math.sin(lo) * d[1] + Math.cos(la) * d[2];
  var up = Math.cos(la) * Math.cos(lo) * d[0] + Math.cos(la) * Math.sin(lo) * d[1] + Math.sin(la) * d[2];
  return { az: _momDeg(Math.atan2(east, north)), alt: Math.asin(up / Math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])) / DEG_TO_RAD };
}
function _momFaceSync() {
  var m = _mom.active;
  if (!m || !_mom.lib || !_mom.launches || _mom.faceFor === m) return;
  _mom.faceFor = m;
  var place = { lat: m.lat, lon: m.lon }, best = null;
  _momTrainsAt(m.t).forEach(function (L) {
    var b = _momBrightest(_momSeen(_mom.lib, L, m.t, place, _asLook));
    if (b && (!best || b.range < best.range)) best = b;
  });
  var az = best ? best.az : null, pitch = best ? best.el : null, L0 = m.launch && _momLaunchOf(m.launch);
  if (az === null && L0 && isFinite(_momLaunchAz(L0))) { az = _momLaunchAz(L0); pitch = MOM_LAUNCH_PITCH_DEG; }
  _mom.face = az; _mom.pitch = pitch;
  _momFaceApply();
}
// An eclipse needs no train or library: it faces its body as soon as it is set.
// Near the zenith (the greatest point of a central eclipse) the body's bearing means nothing: it looks at the body's height and
// heads the way the Moon's shadow travels over the ground, east.
function _momEclipseLook(m) {
  var body = m.body || m.eclipse;
  if (!body) return null;
  var b = _momBodyLook(m.t, m.lat, m.lon, body === 'moon' ? 'moon' : 'sun');
  return { az: b.alt >= MOM_ZENITH_ALT ? MOM_SHADOW_HEADING : b.az, pitch: Math.max(0, b.alt) };
}
// The live sky takes a new default heading unless the person has pointed it somewhere.
function _momFaceApply() {
  if (typeof _skyViewChanged === 'function' && typeof _skyState !== 'undefined' && _skyState && !_skyViewReq) _skyViewChanged();
}
function _momChanged() { if (typeof _osChanged === 'function') _osChanged(); if (typeof _skyKick === 'function' && typeof _skyState !== 'undefined' && _skyState) _skyKick(); if (typeof _aeKick === 'function' && typeof _ae !== 'undefined' && _ae) _aeKick(); }

// ── The pill above the clock ──
function _momPillText(m) {
  var bits = [_aeT('alm_mom_pill'), m.name];
  if (m.place && m.place !== m.name) bits.push(m.place);
  return bits.filter(Boolean).join(' · ');
}
function _momPaintRoot(root) {
  var el = root.querySelector('.alm-ck-moment');
  if (!el) return;
  var m = _mom.active, key = m ? _momPillText(m) : '';
  if (root._momKey === key) return;
  root._momKey = key;
  if (!m) { el.hidden = true; el.textContent = ''; return; }
  el.hidden = false;
  el.innerHTML = '<span class="alm-ck-moment-t">' + _almEsc(key) + '</span><button type="button" class="alm-ck-moment-x" aria-label="' + _almEsc(_aeT('alm_mom_exit')) + '" title="' + _almEsc(_aeT('alm_mom_exit')) + '"><span aria-hidden="true">×</span></button>';
}
function _momPaintAll() {
  Array.prototype.forEach.call(document.querySelectorAll('.alm-clock'), _momPaintRoot);
  if (typeof _almPinPaint === 'function') _almPinPaint();   // the pinned strip grows by the pill, or gives it back
}

// ── A train in the live sky ──
// A source of the one registry (almanac-onesky.js): called every picture with the place and the instant it shows.
function _momSkyObjects(body, lat, lon, tMs) {
  if (!_mom.active || !_mom.lib || !_mom.launches || typeof _asLook !== 'function') return [];
  var place = { lat: lat, lon: lon }, out = [];
  _momTrainsAt(tMs).forEach(function (L) {
    var label = L.name + ' ' + _aeT('alm_mom_train'), set = _momRecs(_mom.lib, L, tMs), stepMs = MOM_SKY_TAIL.stepS * 1000 * _momTailScale(L, tMs);
    _momSeen(_mom.lib, L, tMs, place, _asLook).forEach(function (s) {
      var trail = [];
      for (var j = 1; j <= MOM_SKY_TAIL.steps; j++) {
        var back = tMs - j * stepMs, p = set && _momPos(_mom.lib, set, s.k, back);
        if (!p) break;
        var lk = _asLook(p, back, place);
        if (lk.el < 0) break;
        trail.push({ az: lk.az, el: lk.el, mag: s.mag + j * MOM_SKY_TAIL.fade });
      }
      out.push({ az: s.az, el: s.el, mag: s.mag, kind: 'train', rgb: _momRgb(L), trail: trail, name: label });
    });
  });
  return out.sort(function (a, b) { return b.el - a.el; });   // the highest is named (the label is drawn beside the first of a name)
}
// Joined to the registry while a Moment is set (and its libraries loaded), left when it is not.
function _momSkySync() {
  if (_mom.active && !_mom.lib && _mom.libLoading !== _mom.active) {
    _mom.libLoading = _mom.active;
    _momLibs().then(function () { _momSkySync(); _momFaceSync(); _momChanged(); }, function () {});
  }
  var want = !!_mom.active && !!_mom.lib && typeof _osSkySource === 'function';
  if (want && !_mom.skyOff) _mom.skyOff = _osSkySource(_momSkyObjects);
  else if (!want && _mom.skyOff) { _mom.skyOff(); _mom.skyOff = null; }
  if (!_mom.active) _momCloudDrop();
}

// ── A train in the 3D view ──
// The 3D Earth calls this each frame (almanac-earth.js). A small set of points, drawn with the satellites' own shader, at the
// positions SGP4 gives for the instant on show.
function _momCloudDrop() {
  if (!_mom.cloud) return;
  if (_mom.cloud.parent) _mom.cloud.parent.remove(_mom.cloud);
  _mom.cloud.geometry.dispose(); _mom.cloud.material.dispose();
  _mom.cloud = null;
}
function _momCloudMake(n) {
  var S = _ae.gl, THREE = S.THREE, g = new THREE.BufferGeometry();
  ['position', 'aVel', 'aColor'].forEach(function (k) { g.setAttribute(k, new THREE.BufferAttribute(new Float32Array(n * 3), 3)); });
  ['aAlpha', 'aSize'].forEach(function (k) { g.setAttribute(k, new THREE.BufferAttribute(new Float32Array(n), 1)); });
  var u = { dpr: { value: S.dpr }, dt: { value: 0 }, sunDir: { value: new THREE.Vector3(1, 0, 0) }, glow: { value: 0 }, fade: _aeFadeU };
  var p = new THREE.Points(g, new THREE.ShaderMaterial({ uniforms: u, vertexShader: AS_VERT, fragmentShader: AE_POINTS_FRAG, transparent: true, depthWrite: false, depthTest: true }));
  p.frustumCulled = false; p.renderOrder = 1;
  for (var i = 0; i < n; i++) {
    g.attributes.aColor.array.set(MOM_RGB, i * 3); g.attributes.aSize.array[i] = MOM_POINT_PX;
  }
  S.scene.add(p);
  p._n = n; p._scene = S.scene;
  return p;
}
function _momFrame(ms, sc) {
  _momTrackFrame(sc);
  if (!_mom.active || !_mom.lib || !_mom.launches || !_ae || !_ae.gl || typeof AS_VERT === 'undefined') { if (_mom.cloud) _momCloudDrop(); return; }
  var trains = _momTrainsAt(ms), sets = trains.map(function (L) { return _momRecs(_mom.lib, L, ms); }).filter(Boolean);
  var n = sets.reduce(function (s, x) { return s + x.recs.length; }, 0);
  if (!n || _ae.target !== 'earth') { if (_mom.cloud) _mom.cloud.visible = false; return; }
  if (_mom.cloud && (_mom.cloud._n !== n || _mom.cloud._scene !== _ae.gl.scene)) _momCloudDrop();
  if (!_mom.cloud) _mom.cloud = _momCloudMake(n);
  var c = _mom.cloud, a = c.geometry.attributes, eq = _aeEqEq(sc), sun = sc.sun, sl = _aeLen(sun), i = 0;
  var colours = sets.map(function (set) { return set.L.kind + ':' + set.recs.length; }).join(), paint = c._colours !== colours;   // (a train's colour is its kind's: written again only when the trains change)
  c.visible = true; c._colours = colours;
  sets.forEach(function (set) {
    var rgb = _momRgb(set.L);
    for (var k = 0; k < set.recs.length; k++, i++) {
      var p = _momAlive(set.L, k, ms) ? _momPos(_mom.lib, set, k, ms) : null;
      a.aAlpha.array[i] = p ? 1 : 0;
      if (paint) a.aColor.array.set(rgb, i * 3);
      if (!p) continue;
      a.position.array.set(_aeTemeToScene(p, eq), i * 3);
    }
  });
  c.material.uniforms.sunDir.value.set(sun[0] / sl, sun[1] / sl, sun[2] / sl);
  a.position.needsUpdate = a.aAlpha.needsUpdate = true;   // (aSize is set once, when the cloud is made)
  if (paint) a.aColor.needsUpdate = true;
}

// ── In the 3D view a Moment lands on its subject ──
// A Moment chosen while the 3D view is up takes the view to what it is about, at its instant: an eclipse of the Sun is the whole Earth
// from over the Moment's place (the point of greatest eclipse, the Moon's shadow under the camera, or the person's own place for a night
// relived); an eclipse of the Moon, and an ascent off it, is the Moon from the Earth's side, as from home, in the Earth's shadow; a launch,
// a train, a night and a person's own Moment are the Earth from close over their place.
function _momSolar(m) { return !!m && m.body === 'sun'; }
function _momSubject(m, sc) {
  if (m.body === 'moon') return { body: 'moon', dist: _aeBodyFitDist('moon'), azel: _aeAzElOf(_aeScale(sc.moon, -1)) };
  return { body: 'earth', dist: _momSolar(m) ? _aeFitDist(AE_FIT_EARTH) : AE_PLACE_DIST, azel: _aeAzElOf(_aeFixedToScene(_aeGeodeticToFixed(m.lat, m.lon), sc.gast)) };
}
function _momLand(m) {
  if (typeof _aeIsOpen === 'undefined' || !_aeIsOpen || !_ae || !_ae.gl || typeof _aeLandOn !== 'function') return;
  var s = _momSubject(m, _aeSceneAt(m.t));
  if (_ae.ship) { _aePreset(s.body); return; }   // flying: the ship goes to the body
  _aeLandOn(s.body, s.dist, s.azel);
}
// The way the middle of the Moon's shadow crosses the ground at an eclipse of the Sun: where its axis meets the Earth, every
// MOM_TRACK_STEP_MIN minutes for MOM_TRACK_SPAN_MIN either side of the instant ([{ lat, lon }], in time order; the minutes the axis
// misses the Earth have no point, so a partial eclipse has no line at all).
var MOM_TRACK_SPAN_MIN = 150, MOM_TRACK_STEP_MIN = 2, MOM_TRACK_LIFT = 1.003, MOM_TRACK_COLOR = 0xffc94d, MOM_TRACK_ALPHA = 0.95;
function _momTrack(t) {
  var out = [];
  for (var k = -MOM_TRACK_SPAN_MIN; k <= MOM_TRACK_SPAN_MIN; k += MOM_TRACK_STEP_MIN) {
    var hit = _aeSolarShadow(_aeSceneAt(t + k * 60000)).hit;
    if (hit) out.push({ lat: hit.lat, lon: hit.lon });
  }
  return out;
}
function _momTrackDrop() {
  var tr = _mom.track;
  _mom.track = null;
  if (!tr || !tr.line) return;
  if (tr.line.parent) tr.line.parent.remove(tr.line);
  tr.line.geometry.dispose(); tr.line.material.dispose();
}
// Each frame at the Earth: the line stands on the ground, which turns under the sky (the points are the ground's, placed for the frame's instant).
function _momTrackFrame(sc) {
  var m = _mom.active, S = _ae && _ae.gl, tr = _mom.track;
  if (!_momSolar(m) || !S) { if (tr) _momTrackDrop(); return; }
  if (tr && (tr.t !== m.t || (tr.line && tr.line.parent !== S.scene))) { _momTrackDrop(); tr = null; }
  if (!tr) {
    tr = _mom.track = { t: m.t, pts: _momTrack(m.t).map(function (p) { return _aeScale(_aeGeodeticToFixed(p.lat, p.lon), MOM_TRACK_LIFT); }), line: null };
    if (tr.pts.length > 1) { tr.line = _aeLine(S.THREE, S.THREE.Line, tr.pts.length, MOM_TRACK_COLOR, MOM_TRACK_ALPHA); S.scene.add(tr.line); }
  }
  if (!tr.line) return;
  tr.line.visible = _ae.target === 'earth' || !!_ae.fly;
  if (!tr.line.visible) return;
  var pos = tr.line.geometry.attributes.position;
  tr.pts.forEach(function (p, i) { pos.array.set(_aeFixedToScene(p, sc.gast), i * 3); });
  pos.needsUpdate = true;
  tr.line.geometry.setDrawRange(0, tr.pts.length);
}

// ── The first night a train is over a place ──
// Steps through the days after the launch with the train's middle satellite (cheap), and where it is within reach of the
// place at night counts the satellites up; the run's best minute is the answer. { t, n } or null.
// opt (all optional): from and to bound the search (a night), magLimit counts only satellites at least this bright, and all
// keeps looking past the first run for the best minute of the whole span.
function _momSight(lib, L, place, look, opt) {
  opt = opt || {};
  var from = Math.max(_momRelease(L).t, opt.from || 0), to = Math.min(L.ms + _momR.trainDays * MS_PER_DAY, opt.to || Infinity);
  var step = MOM_SIGHT_STEP_S * 1000, best = null, run = false, magLimit = opt.magLimit === undefined ? Infinity : opt.magLimit;
  for (var t = from; t <= to; t += step) {
    var set = _momRecs(lib, L, t), near = false;
    if (set && _aeSunAlt(t, place.lat, place.lon) < MOM_SIGHT_SUN_ALT) {
      var mid = _momPos(lib, set, Math.floor(set.recs.length / 2), t);
      near = !!mid && look(mid, t, place).range < MOM_SIGHT_REACH_KM;
    }
    if (!near) { if (run && best && !opt.all) return best; run = false; continue; }
    var seen = _momSeen(lib, L, t, place, look).filter(function (s) { return s.el >= MOM_SIGHT_MIN_EL && s.mag <= magLimit; }), up = seen.length;
    if (up >= MOM_SIGHT_MIN_N) { run = true; if (!best || up > best.n) { var br = _momBrightest(seen); best = { t: t, n: up, az: br.az, el: br.el }; } }
    else if (run && best && !opt.all) return best;
  }
  return best;
}

// ── Eclipses: where on Earth each is greatest ──
// The point of greatest eclipse, at the instant the shadow axis passes closest to the Earth's centre (almanac-3dmath.js
// _aeGreatestEclipse). Solar: where the Moon's shadow axis meets the ground (central eclipses); a partial eclipse's axis misses the
// Earth, so it is the surface point nearest the axis. Lunar: the point with the Moon overhead (the sub-lunar point), the place where
// the eclipse is seen highest. Method: Besselian geometry from the Almanac's own Sun and Moon (Espenak & Meeus, Five Millennium Canon).
function _momGreatestPoint(ms, solar) {
  var sc = _aeSceneAt(ms);
  if (!solar) return _aeFixedToGeodeticDirection(_aeSceneToFixed(sc.moon, sc.gast));
  var sh = _aeSolarShadow(sc);
  if (sh.hit) return { lat: sh.hit.lat, lon: sh.hit.lon };
  var along = -_aeDot(sc.moon, sh.axis);
  var near = [sc.moon[0] + sh.axis[0] * along, sc.moon[1] + sh.axis[1] * along, sc.moon[2] + sh.axis[2] * along];
  return _aeFixedToGeodeticDirection(_aeSceneToFixed(near, sc.gast));
}
// The eclipses from `fromMs` on (the Almanac's list: almanac.js _computeEclipses), each with its greatest instant and point, in time order.
function _momEclipses(fromMs, count) {
  var list = _computeEclipses(new Date(fromMs), count || _momR.eclipseCount), out = [];
  list.forEach(function (e) {
    var m = /^(-?\d+)-(\d+)-(\d+)$/.exec(e.date);
    if (!m) return;
    var guess = new Date(0);
    guess.setUTCFullYear(+m[1], +m[2] - 1, +m[3]);
    var t = Math.round(_aeGreatestEclipse(guess.getTime() + MS_PER_DAY / 2, e.solar)), at = _momGreatestPoint(t, e.solar);
    out.push({ t: t, solar: e.solar, type: e.type, lat: at.lat, lon: at.lon });
  });
  return out.sort(function (a, b) { return a.t - b.t; });
}
// The place's name: the nearest city the Almanac knows (within a few degrees), else the coordinates.
function _momEclipsePlace(e) {
  var city = typeof _almNearestCityName === 'function' ? _almNearestCityName(e.lat, e.lon) : '';
  return city ? city.split(',')[0] : _momPlaceName({ lat: e.lat, lon: e.lon });
}
function _momEclipseMoment(e) {
  return { name: e.type, place: _momEclipsePlace(e), lat: e.lat, lon: e.lon, t: e.t, eclipse: e.solar ? 'sun' : 'moon' };
}

// ── Finding a launch ──
// Every word of the query must match: a four-digit year, a month's name (in the page's language or English, three letters
// or more), or a piece of the launch's name or pad. "June 2021" finds the month's launches.
function _momMonthIndex(word) {
  if (word.length < 3) return -1;
  var names = [];
  for (var i = 0; i < 12; i++) {
    var d = new Date(Date.UTC(2000, i, 1)), n = [];
    ['en', undefined].forEach(function (lang) { try { n.push(new Intl.DateTimeFormat(lang, { month: 'long', timeZone: 'UTC' }).format(d).toLowerCase()); } catch (e) {} });
    names.push(n);
  }
  for (var k = 0; k < 12; k++) if (names[k].some(function (nm) { return nm.indexOf(word) === 0; })) return k;
  return -1;
}
function _momSearch(list, q) {
  var words = String(q || '').toLowerCase().split(/[\s,]+/).filter(Boolean);
  if (!words.length) return [];
  var dateOnly = words.every(function (w) { return /^\d{4}$/.test(w) || _momMonthIndex(w) >= 0; });   // "2021" or "June 2021" is a date, not a piece of a name
  var tests = words.map(function (w) {
    var month = /^\d{4}$/.test(w) ? -1 : _momMonthIndex(w);
    return function (L) {
      var d = new Date(L.utc);
      if (/^\d{4}$/.test(w) && d.getUTCFullYear() === +w) return true;
      if (month >= 0 && d.getUTCMonth() === month) return true;
      if (dateOnly) return false;
      return L.name.toLowerCase().indexOf(w) >= 0 || L.vehicle.toLowerCase().indexOf(w) >= 0 || L.padName.toLowerCase().indexOf(w) >= 0;
    };
  });
  var hit = list.filter(function (L) { return tests.every(function (f) { return f(L); }); });
  if (!hit.length) return _momNearDate(list, words);
  return dateOnly ? hit : _momByRelevance(hit, words.filter(function (w) { return !/^\d{4}$/.test(w) && _momMonthIndex(w) < 0; }));
}
// How well a launch's name answers the words: 0 the whole name, 1 begins with them, 2 each word begins a word of the name, 3 the name holds them,
// 4 only its vehicle or pad does.
function _momRelevance(L, words) {
  var name = L.name.toLowerCase(), phrase = words.join(' ');
  if (name === phrase) return 0;
  if (name.indexOf(phrase) === 0) return 1;
  var parts = name.split(/[\s,]+/);
  if (words.every(function (w) { return parts.some(function (p) { return p.indexOf(w) === 0; }); })) return 2;
  return words.every(function (w) { return name.indexOf(w) >= 0; }) ? 3 : 4;
}
// Best answer first; launches that answer alike keep to the lists' order, newest first.
function _momByRelevance(hit, words) {
  if (!words.length) return hit;
  return hit.map(function (L) { return { L: L, r: _momRelevance(L, words) }; }).sort(function (a, b) { return a.r - b.r || b.L.ms - a.L.ms; }).map(function (x) { return x.L; });
}
// A query of only a year and/or a month that no launch matches (no Starlink flew in June 2021) finds the launches nearest in time;
// the list carries near = true so the sheet can say so.
function _momNearDate(list, words) {
  var year = null, month = null;
  for (var i = 0; i < words.length; i++) {
    if (/^\d{4}$/.test(words[i]) && year === null) year = +words[i];
    else if (month === null && _momMonthIndex(words[i]) >= 0) month = _momMonthIndex(words[i]);
    else return [];
  }
  if (year === null) return [];
  var mid = Date.UTC(year, month === null ? 6 : month, 15);
  var out = list.slice().sort(function (a, b) { return Math.abs(a.ms - mid) - Math.abs(b.ms - mid); }).slice(0, _momR.recentLaunches);
  out.near = true;
  return out.sort(function (a, b) { return b.ms - a.ms; });   // chosen by nearness, listed newest first like every list here
}

// ── A person's own Moments, kept with the account ──
function _momValid(m) {
  return m && typeof m.id === 'string' && typeof m.name === 'string' && typeof m.place === 'string' && isFinite(m.t) && _almValidLatLon(m.lat, m.lon);
}
function _momRead() {
  try { var v = JSON.parse(localStorage.getItem(SK.ALM_MOMENTS)); return Array.isArray(v) ? v.filter(_momValid).slice(0, MOM_MAX) : []; }
  catch (e) { return []; }
}
function _momWrite(list) { _prefWrite(SK.ALM_MOMENTS, list.length ? JSON.stringify(list.slice(0, MOM_MAX)) : null); }
function _momNewId() { return Date.now().toString(36) + Math.floor(Math.random() * 1296).toString(36); }
function _momClean(name) { return String(name || '').replace(/\s+/g, ' ').trim().slice(0, MOM_NAME_MAX); }
function _momPlaceName(loc) { return loc.name || (Math.abs(loc.lat).toFixed(2) + '°' + (loc.lat < 0 ? 'S' : 'N') + ' ' + Math.abs(loc.lon).toFixed(2) + '°' + (loc.lon < 0 ? 'W' : 'E')); }
function _momAdd(m) {
  var list = _momRead(), item = { id: _momNewId(), name: _momClean(m.name), place: _momClean(m.place), lat: m.lat, lon: m.lon, t: m.t };
  if (!_momValid(item)) return null;
  list.unshift(item);
  _momWrite(list);
  return item;
}
function _momRename(id, name) {
  var list = _momRead(), item = list.filter(function (m) { return m.id === id; })[0], nm = _momClean(name);
  if (!item || !nm) return false;
  item.name = nm;
  _momWrite(list);
  return true;
}
function _momDelete(id) { _momWrite(_momRead().filter(function (m) { return m.id !== id; })); }

// The date and time a person typed, as the place's own wall clock, to the instant it is (the zone's offset found at that date).
function _momWallToMs(local, lat, lon) {
  var m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(local || '');
  if (!m) return NaN;
  var wall = Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]), tz = _almTzForLocation(lat, lon), t = wall;
  for (var i = 0; i < 2; i++) t = wall - _tzUtcOffsetMin(tz, new Date(t)) * 60000;
  return t;
}


// ── A launch as a Moment ──
// The lift-off at its pad; off the Moon, the instant it lifted off and the place on Earth where the Moon stood overhead then,
// looking at the Moon (the same Moment an eclipse of the Moon is).
function _momTitle(L) { return L.moon ? _aeT('alm_mom_ascent', { name: L.name }) : L.name; }
function _momLaunchMoment(L) {
  if (L.moon) {
    var at = _momGreatestPoint(L.ms, false);
    return { name: _momTitle(L), place: L.padName, lat: at.lat, lon: at.lon, t: L.ms, launch: L.id, body: 'moon' };
  }
  return L.lat === null ? null : { name: L.name, place: L.padName, lat: L.lat, lon: L.lon, t: L.ms, launch: L.id };
}
// The release of a launch's satellites: the ground under the train's middle, a moment after it lets go, looking at the clump.
function _momReleaseMoment(L) {
  var t = _momRelease(L).t + _momR.relive.releaseViewS * 1000, mid = _momMiddle(L, t), inc = L.incDeg * DEG_TO_RAD;
  var lat = Math.asin(Math.sin(inc) * Math.sin(mid.u)) / DEG_TO_RAD, lon = (Math.atan2(Math.cos(inc) * Math.sin(mid.u), Math.cos(mid.u)) + mid.raan - _aeGmst(t)) / DEG_TO_RAD;
  lon = ((lon + 540) % 360) - 180;
  return { name: _aeT('alm_mom_rl_release', { name: L.name }), place: L.padName, lat: lat, lon: lon, t: t, launch: L.id };
}

// ── Relive a night ──
// A place and a night: the sky as it was, and what was worth looking up for, ranked. Every item is a Moment, found a different way:
//   a launch whose plume could be seen from the place (the rocket at the horizon's distance for its height, in a sky dark enough),
//   an ascent off the Moon (the Moon up), the release of satellites and the train they made (modelled: the satellites' own
//   orbits from then are not held), an eclipse seen from there, a meteor shower near its peak with its radiant up in the dark,
//   and two planets (or a planet and the Moon) close together in a dark sky.
// The ISS and the bright passes need the elements of the night; none are held for a night past, so they are not offered.
// The distance and bearing (radians) from one {lat, lon} to another: the Almanac's great circle (almanac-3dmath.js), on the Earth's radius the model uses.
function _momGc(a, b) { return _aeGreatCircle(a.lat, a.lon, b.lat, b.lon, _momR.earthRadiusKm); }
// How high a point at heightKm over the ground dKm away stands above the horizon (degrees; the Earth's curve taken off).
function _momElevation(dKm, heightKm) {
  var R = _momR.earthRadiusKm, th = dKm / R;
  return Math.atan2((R + heightKm) * Math.cos(th) - R, (R + heightKm) * Math.sin(th)) / DEG_TO_RAD;
}
function _momNextDay(date) { var p = date.split('-'); return new Date(Date.UTC(+p[0], +p[1] - 1, +p[2] + 1)).toISOString().slice(0, 10); }
// The span to search: the night of a date (the Sun's setting that evening to its rising, found to edgeStepMin) or a rough time
// (a window either side). Where the Sun does not set or rise in that day, local 18:00 to 06:00. { from, to, at, night } or null.
function _momNightWindow(lat, lon, date, time) {
  var rl = _momR.relive;
  if (time) {
    var c = _momWallToMs(date + 'T' + time, lat, lon);
    return isFinite(c) ? { from: c - rl.timeAroundMin * 60000, to: c + rl.timeAroundMin * 60000, at: c, night: false } : null;
  }
  var noon = _momWallToMs(date + 'T12:00', lat, lon), next = _momWallToMs(_momNextDay(date) + 'T12:00', lat, lon), from = null, to = null;
  if (!isFinite(noon) || !isFinite(next)) return null;
  for (var t = noon; t <= next; t += rl.edgeStepMin * 60000) {
    var up = _aeSunAlt(t, lat, lon) > rl.sunsetAlt;
    if (from === null && !up) from = t;
    else if (from !== null && up) { to = t; break; }
  }
  if (from === null || to === null) { from = _momWallToMs(date + 'T' + _momPad2(rl.fallbackFromH) + ':00', lat, lon); to = _momWallToMs(_momNextDay(date) + 'T' + _momPad2(rl.fallbackToH) + ':00', lat, lon); }
  return { from: from, to: to, at: from + (to - from) / 2, night: true };
}
function _momPad2(n) { return (n < 10 ? '0' : '') + n; }
function _momItem(kind, score, t, title, detail, moment) { return { kind: kind, score: score, t: t, title: title, detail: detail, moment: moment }; }

// Launches seen from the place: the plume shows over the horizon out to sqrt(2 R h) for a rocket h high, in a sky the Sun is
// below launchMaxSunAlt in; near the pad the lift-off is the Moment, farther it is when the plume clears the horizon.
function _momReliveLaunches(place, win) {
  var rl = _momR.relive, sc = rl.score, reach = Math.sqrt(2 * _momR.earthRadiusKm * rl.rocketReachKm), out = [];
  (_mom.launches || []).forEach(function (L) {
    if (L.lat === null || L.ms > win.to || L.ms < win.from - rl.leadMin * 60000) return;
    if (L.moon) {
      var mk = _momBodyLook(L.ms, place.lat, place.lon, 'moon');
      if (mk.alt > 0 && L.ms >= win.from) out.push(_momItem('ascent', sc.moonAscent, L.ms, _momTitle(L), L.padName, { name: _momTitle(L), place: _momPlaceName(place), lat: place.lat, lon: place.lon, t: L.ms, body: 'moon', launch: L.id }));
      return;
    }
    var gc = _momGc(place, L), d = gc.d, near = d <= rl.nearKm;
    if (d > reach || _aeSunAlt(L.ms, place.lat, place.lon) > rl.launchMaxSunAlt) return;
    var t = near ? L.ms : L.ms + rl.farViewS * 1000;
    var az = d < 1 ? (isFinite(_momLaunchAz(L)) ? _momLaunchAz(L) : 0) : _momDeg(gc.bearing), pitch = near ? MOM_LAUNCH_PITCH_DEG : Math.max(0, _momElevation(d, rl.rocketViewKm));
    out.push(_momItem('launch', sc.launch + sc.launchSpan * (1 - d / reach), t, L.name, _aeT('alm_mom_rl_away', { km: Math.round(d), pad: L.padName }) + (L.failed ? ' · ' + _aeT('alm_mom_rl_failed') : ''),
      { name: L.name, place: _momPlaceName(place), lat: place.lat, lon: place.lon, t: t, az: az, pitch: pitch, launch: L.id }));
  });
  return out;
}

// The release and the train of every launch whose satellites were up in the span: the release when it is seen (the clump over
// the place in a dark sky), the train at its best minute over the place.
function _momReliveTrains(place, win, lib) {
  var rl = _momR.relive, sc = rl.score, out = [], look = _asLook;
  (_mom.launches || []).forEach(function (L) {
    if (!_momTrainable(L) || _momLost(L) || L.ms > win.to || L.ms + _momR.trainDays * MS_PER_DAY < win.from) return;
    var rt = _momRelease(L).t + rl.releaseViewS * 1000;
    if (rt >= win.from - rl.leadMin * 60000 && rt <= win.to && _aeSunAlt(rt, place.lat, place.lon) < MOM_SIGHT_SUN_ALT) {
      var seen = _momSeen(lib, L, rt, place, look).filter(function (s) { return s.el >= rl.minEl && s.mag <= rl.magLimit; });
      if (seen.length >= MOM_SIGHT_MIN_N) {
        var br = _momBrightest(seen);
        out.push(_momItem('release', sc.release + sc.trainSpan * Math.min(1, seen.length / L.n), rt, _aeT('alm_mom_rl_release', { name: L.name }), _aeT('alm_mom_rl_in_view', { n: seen.length }),
          { name: _aeT('alm_mom_rl_release', { name: L.name }), place: _momPlaceName(place), lat: place.lat, lon: place.lon, t: rt, az: br.az, pitch: br.el, launch: L.id }));
      }
    }
    var hit = _momSight(lib, L, place, look, { from: win.from, to: win.to, all: true, magLimit: rl.magLimit });
    if (hit) out.push(_momItem('train', sc.train + sc.trainSpan * Math.min(1, hit.n / L.n), hit.t, L.name + ' ' + _aeT('alm_mom_train'), _aeT('alm_mom_rl_in_view', { n: hit.n }),
      { name: L.name + ' ' + _aeT('alm_mom_train'), place: _momPlaceName(place), lat: place.lat, lon: place.lon, t: hit.t, az: hit.az, pitch: hit.el, launch: L.id }));
  });
  return out;
}

// An eclipse is shown when its greatest instant is in the span (a little either side): the Moon up for a lunar one, the Sun up
// and the place within solarReachKm of the greatest point for a solar one.
function _momReliveEclipses(place, win) {
  var rl = _momR.relive, sc = rl.score, slack = rl.eclipseSlackH * 3600000, out = [];
  _momEclipses(win.from - 2 * MS_PER_DAY, 4).forEach(function (e) {
    if (e.t < win.from - slack || e.t > win.to + slack) return;
    var seen = e.solar ? _momGc(place, e).d <= rl.solarReachKm && _momBodyLook(e.t, place.lat, place.lon, 'sun').alt > 0 : _momBodyLook(e.t, place.lat, place.lon, 'moon').alt > 0;
    if (!seen) return;
    var total = /total|annular|central|hybrid/i.test(e.type);
    out.push(_momItem('eclipse', total ? sc.eclipseTotal : sc.eclipsePartial, e.t, e.type, _aeT('alm_mom_greatest', { place: _momEclipsePlace(e) }), { name: e.type, place: _momPlaceName(place), lat: place.lat, lon: place.lon, t: e.t, body: e.solar ? 'sun' : 'moon' }));
  });
  return out;
}

// A meteor shower within meteorDays of its peak night, at the time in the span its radiant stands highest (above radiantMinAlt in a sky below meteorSunAlt).
function _momReliveMeteors(place, win, date) {
  if (typeof _METEOR_SHOWERS === 'undefined' || typeof _skyHorizontal !== 'function' || typeof SKY_RADIANTS === 'undefined') return [];
  var rl = _momR.relive, sc = rl.score, p = date.split('-'), night = Date.UTC(+p[0], +p[1] - 1, +p[2]), out = [];
  var sinLat = Math.sin(place.lat * DEG_TO_RAD), cosLat = Math.cos(place.lat * DEG_TO_RAD);
  _METEOR_SHOWERS.forEach(function (sh) {
    var rad = SKY_RADIANTS[sh.key], near = false;
    [+p[0], +p[0] + 1].forEach(function (y) {
      var pk = Date.UTC(y, sh.peak[0] - 1, sh.peak[1]);
      if (Math.min(Math.abs(pk - night), Math.abs(pk - night - MS_PER_DAY)) <= rl.meteorDays * MS_PER_DAY) near = true;
    });
    if (!rad || !near) return;
    var best = null;
    for (var t = win.from; t <= win.to; t += rl.stepMin * 60000) {
      if (_aeSunAlt(t, place.lat, place.lon) > rl.meteorSunAlt) continue;
      var h = _skyHorizontal(rad[0] * DEG_TO_RAD, rad[1] * DEG_TO_RAD, _skyLST(new Date(t), place.lon), sinLat, cosLat);
      if (h.alt >= rl.radiantMinAlt && (!best || h.alt > best.alt)) best = { t: t, alt: h.alt, az: h.az };
    }
    if (!best) return;
    var name = typeof _showerName === 'function' ? _showerName(sh) : sh.key;
    out.push(_momItem('meteor', sc.meteor + sc.meteorSpan * Math.min(1, sh.zhr / 150), best.t, _aeT('alm_mom_rl_meteor', { name: name }), _aeT('alm_mom_rl_zhr', { n: sh.zhr }),
      { name: _aeT('alm_mom_rl_meteor', { name: name }), place: _momPlaceName(place), lat: place.lat, lon: place.lon, t: best.t, az: best.az, pitch: Math.min(60, best.alt) }));
  });
  return out;
}

// Two bodies (a planet and a planet, or a planet and the Moon) within conjDeg of each other, both above planetMinAlt in a sky below conjSunAlt: each pair once, at its closest.
function _momReliveConjunctions(place, win) {
  if (typeof _skyEphemeris !== 'function') return [];
  var rl = _momR.relive, sc = rl.score, pairs = {}, out = [];
  for (var t = win.from; t <= win.to; t += rl.stepMin * 60000) {
    var eph = _skyEphemeris(new Date(t), place.lat, place.lon);
    if (eph.sunGeoAlt > rl.conjSunAlt) continue;
    var bodies = eph.planets.filter(function (b) { return b.alt >= rl.planetMinAlt; }).map(function (b) { return { name: b.name, alt: b.alt, az: b.az }; });
    if (eph.moon && eph.moon.alt >= rl.planetMinAlt) bodies.push({ name: 'Moon', alt: eph.moon.alt, az: eph.moon.az });
    for (var i = 0; i < bodies.length; i++) for (var j = i + 1; j < bodies.length; j++) {
      var a = bodies[i], b = bodies[j], k = a.name + '|' + b.name;
      var c = Math.sin(a.alt * DEG_TO_RAD) * Math.sin(b.alt * DEG_TO_RAD) + Math.cos(a.alt * DEG_TO_RAD) * Math.cos(b.alt * DEG_TO_RAD) * Math.cos((a.az - b.az) * DEG_TO_RAD);
      var sep = Math.acos(Math.max(-1, Math.min(1, c))) / DEG_TO_RAD;
      if (sep <= rl.conjDeg && (!pairs[k] || sep < pairs[k].sep)) pairs[k] = { sep: sep, t: t, a: a, b: b };
    }
  }
  Object.keys(pairs).forEach(function (k) {
    var q = pairs[k], na = _momBodyName(q.a.name), nb = _momBodyName(q.b.name), name = _aeT('alm_mom_rl_conj', { a: na, b: nb });
    out.push(_momItem('conjunction', sc.conj + sc.conjSpan * (1 - q.sep / rl.conjDeg), q.t, name, _aeT('alm_mom_rl_apart', { deg: q.sep.toFixed(1) }),
      { name: name, place: _momPlaceName(place), lat: place.lat, lon: place.lon, t: q.t, az: (q.a.az + q.b.az) / 2, pitch: Math.min(60, (q.a.alt + q.b.alt) / 2) }));
  });
  return out;
}
function _momBodyName(n) { return n === 'Moon' ? _aeT('alm_mom_rl_moon') : typeof _tp === 'function' ? _tp(n) : n; }

// The span's items, ranked: highest score first, earlier first among equals. date is the local date 'YYYY-MM-DD'.
function _momReliveItems(place, win, date, lib) {
  var items = [];
  [function () { return _momReliveLaunches(place, win); }, function () { return lib ? _momReliveTrains(place, win, lib) : []; }, function () { return _momReliveEclipses(place, win); },
    function () { return _momReliveMeteors(place, win, date); }, function () { return _momReliveConjunctions(place, win); }].forEach(function (part) {
    try { items = items.concat(part()); } catch (e) { /* one kind failing never takes the others */ }
  });
  items.sort(function (a, b) { return b.score - a.score || a.t - b.t; });
  return items.slice(0, _momR.relive.listMax);
}
// Asked of the sheet: loads the table and the satellites' libraries (the libraries failing leaves the rest), then ranks.
function _momRelive(place, date, time) {
  var win = _momNightWindow(place.lat, place.lon, date, time);
  if (!win) return Promise.reject(new Error('time'));
  return Promise.all([_momLoadLaunches(), _momLibs().catch(function () { return null; })]).then(function (r) {
    return { win: win, items: _momReliveItems(place, win, date, r[1]) };
  });
}

// ── The Go sheet's Moments tab ──
// From the top: relive a night (the entry), their own Moments, the missions to ride along, the latest launches of every kind, and the
// eclipses ahead. Each heading is a pill of the sheet (data-pill). A launch or a Moment is found from the sheet's own search
// (_momFoundKeys), with everything else it finds.
var _momSheet = null;   // { sheet: the element the tab is drawn in, draw }, while the tab is up
// A heading, and its pill.
function _momHead(id, key) {
  var words = _almEsc(_aeT(key));
  return '<h4 class="alm-mom-h" data-pill="' + id + '" data-label="' + words + '"><span>' + words + '</span></h4>';
}
function _momDateText(ms, tz) {
  try { return _tzFmt(tz, { year: 'numeric', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(new Date(ms)); }
  catch (e) { return new Date(ms).toISOString().slice(0, 16).replace('T', ' ') + ' UTC'; }
}
// A calendar day (YYYY-MM-DD) as words, in the viewer's language; the day itself, whatever the zone.
function _momDayText(day) {
  var p = day.split('-').map(Number), at = new Date(Date.UTC(p[0], p[1] - 1, p[2], 12));
  try { return _tzFmt('UTC', { year: 'numeric', month: 'short', day: 'numeric' }).format(at); } catch (e) { return day; }
}
function _momLocalInput(ms, lat, lon) {
  var tz = _almTzForLocation(lat, lon), off = _tzUtcOffsetMin(tz, new Date(ms));
  return new Date(ms + off * 60000).toISOString().slice(0, 16);
}
// A Moment chosen puts the Go sheet away (the Moments tab is drawn again, fresh, the next time it is shown).
function _momClose() {
  _momSheet = null;
  var host = document.getElementById('ae-go-groups');
  if (host) host.removeAttribute('data-tab');
  if (typeof _aeShowGo === 'function') _aeShowGo(false);
}
function _momHere() { return _mom.active ? _mom.home || _getLocation() : _getLocation(); }
function _momOptions(keys, cur) { return keys.map(function (k) { return '<option value="' + k[0] + '"' + (k[0] === cur ? ' selected' : '') + '>' + _almEsc(_aeT(k[1])) + '</option>'; }).join(''); }
// The entry: a date, the whole night or a time, and a place (their own to begin with).
function _momReliveForm() {
  var esc = _almEsc, loc = _momHere(), now = _momLocalInput(_almFocusInstant().getTime(), loc.lat, loc.lon);
  return _momHead('relive', 'alm_mom_relive') +
    '<div class="alm-mom-make"><input type="date" class="alm-mom-date" value="' + esc(now.slice(0, 10)) + '" aria-label="' + esc(_aeT('alm_mom_date')) + '">' +
    '<select class="alm-mom-span" aria-label="' + esc(_aeT('alm_mom_span')) + '">' + _momOptions([['night', 'alm_mom_whole_night'], ['time', 'alm_mom_at_time']], 'night') + '</select>' +
    '<input type="time" class="alm-mom-time" value="' + esc(now.slice(11, 16)) + '" aria-label="' + esc(_aeT('alm_mom_time')) + '" hidden></div>' +
    '<div class="alm-mom-make alm-mom-at">' + _momCoordField('alm-mom-lat', 'alm_mom_lat', loc.lat) + _momCoordField('alm-mom-lon', 'alm_mom_lon', loc.lon) +
    '<button type="button" class="alm-mom-btn alm-mom-primary" data-act="relive">' + esc(_aeT('alm_mom_relive_go')) + '</button>' +
    '<button type="button" class="alm-mom-btn" data-act="pick-save">' + esc(_aeT('alm_mom_save')) + '</button></div>' +
    '<div class="alm-mom-relived" aria-live="polite"></div>';
}
// A latitude or longitude box with its name over it: a filled number box shows no placeholder, so the name is a label of its own.
function _momCoordField(cls, key, v) {
  return '<label class="alm-mom-fld"><span>' + _almEsc(_aeT(key)) + '</span><input type="number" step="any" class="' + cls + '" value="' + _almEsc(v.toFixed(4)) + '"></label>';
}
function _momItemRow(it, i) {
  var tz = _almTzForLocation(it.moment.lat, it.moment.lon);
  return '<div class="alm-mom-row" data-rl="' + i + '"><button type="button" class="alm-mom-go" data-act="rl-go"><span class="alm-mom-nm">' + _almEsc(it.title) + '</span><small>' +
    _almEsc(_momDateText(it.t, tz)) + (it.detail ? ' · ' + _almEsc(it.detail) : '') + '</small></button></div>';
}
// The result under the entry: the sky itself first (always there), then the ranked items, or one line when nothing stood out.
function _momRelivedHtml(res) {
  var esc = _almEsc, sky = { kind: 'sky', t: res.win.at, title: _aeT('alm_mom_rl_sky'), detail: '', moment: res.moment };
  sky.moment.t = res.win.at;
  var all = [sky].concat(res.items), h = (res.night ? '<div class="alm-mom-h">' + esc(_aeT('alm_mom_night', { date: _momDayText(res.night) })) + '</div>' : '') + all.map(_momItemRow).join('');
  if (!res.items.length) h += '<p class="alm-mom-note">' + esc(_aeT('alm_mom_rl_none')) + '</p>';
  _mom.relived = all;
  return h;
}
function _momMineRow(m) {
  var esc = _almEsc;
  return '<div class="alm-mom-row" data-id="' + esc(m.id) + '"><button type="button" class="alm-mom-go" data-act="go"><span class="alm-mom-nm">' + esc(m.name) + '</span><small>' +
    esc(m.place) + ' · ' + esc(_momDateText(m.t, _almTzForLocation(m.lat, m.lon))) + '</small></button>' +
    '<button type="button" class="alm-mom-aux" data-act="rename" aria-label="' + esc(_aeT('alm_mom_rename')) + '" title="' + esc(_aeT('alm_mom_rename')) + '">✎</button>' +
    '<button type="button" class="alm-mom-aux" data-act="delete" aria-label="' + esc(_aeT('alm_mom_delete')) + '" title="' + esc(_aeT('alm_mom_delete')) + '">×</button></div>';
}
function _momEclipseRows() {
  if (!_mom.eclipses) return '<p class="alm-mom-note">' + _almEsc(_aeT('alm_mom_loading')) + '</p>';
  return _mom.eclipses.map(function (e, i) {
    return '<div class="alm-mom-row" data-eclipse="' + i + '"><button type="button" class="alm-mom-go" data-act="eclipse"><span class="alm-mom-nm">' + _almEsc(e.type) + '</span><small>' +
      _almEsc(_momDateText(e.t, 'UTC')) + ' UTC · ' + _almEsc(_aeT('alm_mom_greatest', { place: _momEclipsePlace(e) })) + '</small></button></div>';
  }).join('');
}
// One launch's row: its title, the date, the pad and what it carried; a release and a train over the person's place where it made one.
function _momLaunchRow(L) {
  var esc = _almEsc, lost = _momLost(L), notes = [esc(_momDateText(L.ms, 'UTC')) + (L.timeEstimated ? '' : ' UTC'), esc(L.padName)];
  if (L.n > 0) notes.push(esc(_aeT('alm_mom_n_sats', { n: L.n })));
  if (lost) notes.push(esc(_aeT('alm_mom_lost')));
  else if (L.failed) notes.push(esc(_aeT('alm_mom_rl_failed')));
  else if (L.kind === 'starlink' && L.orbit === MOM_ORBIT_STANDIN) notes.push(esc(_aeT('alm_mom_standin')));
  var train = _momTrainable(L) && !lost;
  return '<div class="alm-mom-row" data-launch="' + esc(L.id) + '"><button type="button" class="alm-mom-go" data-act="launch"><span class="alm-mom-nm">' + esc(_momTitle(L)) + '</span><small>' + notes.join(' · ') + '</small></button>' +
    (train ? '<button type="button" class="alm-mom-btn alm-mom-over" data-act="release">' + esc(_aeT('alm_mom_release')) + '</button><button type="button" class="alm-mom-btn alm-mom-over" data-act="over">' + esc(_aeT('alm_mom_over_me')) + '</button>' : '') + '</div>';
}
// A mission whose ride is left out of the list until it looks right: Perseverance's landing (the sky crane's frame, and the Mars ground a flat slab) does not yet.
// Its pad stays: the launch watched from there is fine, so its row keeps the name as a plain label beside the pad pill.
var MOM_RIDE_HIDDEN = ['perseverance'];
// A mission to ride along (its launch and flight: almanac-missions.js), with a way to stand at its pad where one can be watched from there.
function _momRideRow(id) {
  var esc = _almEsc, pad = AE_PAD_IDS.indexOf(id) >= 0, name = '<span class="alm-mom-nm">' + esc(_aeT('alm_ms_' + id)) + '</span>';
  return '<div class="alm-mom-row alm-mom-ride">' + (MOM_RIDE_HIDDEN.indexOf(id) < 0 ? '<button type="button" class="alm-mom-go" data-ae-go="' + AE_GO_MS + id + '">' + name + '</button>' : '<span class="alm-mom-go alm-mom-still">' + name + '</span>') +
    (pad ? '<button type="button" class="alm-mom-btn alm-mom-pad" data-ae-go="' + AE_GO_PAD + id + '">' + esc(_aeT('alm_go_at_pad')) + '</button>' : '') + '</div>';
}
// The lists under the entry: their own Moments (when there are some), the missions to ride along, the latest launches and the eclipses.
function _momListsHtml() {
  var esc = _almEsc, h = '', mine = _momRead();
  if (mine.length) h += _momHead('mine', 'alm_mom_mine') + mine.map(_momMineRow).join('');
  h += _momHead('ride', 'alm_go_ride') + AE_MISSION_IDS.filter(function (id) { return MOM_RIDE_HIDDEN.indexOf(id) < 0 || AE_PAD_IDS.indexOf(id) >= 0; }).map(_momRideRow).join('');
  h += _momHead('launches', 'alm_go_launches');
  if (!_mom.launches) h += '<p class="alm-mom-note">' + esc(_aeT(_mom.loadFailed ? 'alm_mom_launches_failed' : 'alm_mom_loading')) + '</p>';
  else {
    var now = Date.now(), past = _mom.launches.filter(function (L) { return L.ms <= now; }), shown = past.slice(0, _momR.recentLaunches + _mom.more);
    h += shown.map(_momLaunchRow).join('');
    if (shown.length < past.length) h += '<div class="alm-mom-make"><button type="button" class="alm-mom-btn" data-act="more">' + esc(_aeT('alm_mom_more')) + '</button></div>';
  }
  h += _momHead('eclipses', 'alm_mom_eclipses') + '<div class="alm-mom-eclipses">' + _momEclipseRows() + '</div>';
  return h;
}
// The tab: the entry, then the lists (drawn again by themselves as the launches and the eclipses arrive), and the line that says what is modelled.
function _momTabHtml() {
  return _momReliveForm() + '<div class="alm-mom-lists">' + _momListsHtml() + '</div>' +
    '<p class="alm-mom-note">' + _almEsc(_aeT('alm_mom_modelled')) + '</p><p class="alm-mom-note alm-mom-msg" role="status"></p>';
}
function _momMsg(text) {
  var line = _momSheet && _momSheet.sheet.querySelector('.alm-mom-msg');
  if (line) line.textContent = text || '';
}
// The tab drawn in `host` is up: its lists are drawn again as the launches and the eclipses come, and the sheet's pills follow them.
function _momMount(host) {
  var draw = function () {
    var box = host.querySelector('.alm-mom-lists');
    if (!box) return;
    box.innerHTML = _momListsHtml();
    if (typeof _aeGoPaintPills === 'function') _aeGoPaintPills();
  };
  _momSheet = { sheet: host, draw: draw };
  _mom.loadFailed = false; _mom.more = 0;
  if (!_mom.launches) _momLoadLaunches().then(draw, function () { _mom.loadFailed = true; draw(); });
  if (!_mom.eclipses) setTimeout(function () {   // the greatest points take a moment to work out: after the tab is up
    try { _mom.eclipses = _momEclipses(Date.now() - _momR.eclipseBackDays * MS_PER_DAY); } catch (e) { _mom.eclipses = []; }
    var box = host.querySelector('.alm-mom-eclipses');
    if (box) box.innerHTML = _momEclipseRows();
  }, 0);
}
// What the sheet's search finds here, for what is typed: launches by name and date (best answer first), and the person's own Moments by
// name or place. [{ key, match }], match as _aePlaceMatch's.
function _momFoundKeys(typed) {
  var out = [], words = typed.toLowerCase().split(/[\s,]+/).filter(Boolean);
  _momRead().filter(function (m) { return words.every(function (w) { return (m.name + ' ' + m.place).toLowerCase().indexOf(w) >= 0; }); }).forEach(function (m) {
    var r = _aePlaceMatch(typed, m.name);
    out.push({ key: AE_GO_MINE + m.id, match: r < 0 ? AE_PLACE_MATCH.inside : r });
  });
  if (_mom.launches) _momSearch(_mom.launches, typed).slice(0, _momR.searchMax).forEach(function (L) {
    var r = _aePlaceMatch(typed, L.name);
    out.push({ key: AE_GO_MOM + L.id, match: r < 0 ? AE_PLACE_MATCH.inside + 1 : r });
  });
  return out;
}
// A found launch or Moment as a row of the sheet: its name, when and where, and the tab it belongs to.
function _momFoundRow(k) {
  var mine = k.indexOf(AE_GO_MINE) === 0, id = k.slice((mine ? AE_GO_MINE : AE_GO_MOM).length), name, sub;
  if (mine) {
    var m = _momRead().filter(function (x) { return x.id === id; })[0];
    if (!m) return '';
    name = m.name; sub = m.place + ' · ' + _momDateText(m.t, _almTzForLocation(m.lat, m.lon));
  } else {
    var L = _momLaunchOf(id);
    if (!L) return '';
    name = _momTitle(L); sub = _momDateText(L.ms, 'UTC') + (L.timeEstimated ? '' : ' UTC') + ' · ' + L.padName;
  }
  return '<button type="button" class="ae-go-row ae-sent-row" data-ae-go="' + k + '"><i class="ae-sent-sil">' + AE_GLYPHS.pad + '</i><span class="ae-sent-text"><b>' + _almEsc(name) + '</b><small>' + _almEsc(sub) + '</small></span>' + _aeGoTag(k) + '</button>';
}
// A found launch or Moment picked: the clock and the place go to it (the sheet is already put away).
function _momFoundPick(k) {
  var mine = k.indexOf(AE_GO_MINE) === 0, id = k.slice((mine ? AE_GO_MINE : AE_GO_MOM).length), L = mine ? null : _momLaunchOf(id);
  var m = mine ? _momRead().filter(function (x) { return x.id === id; })[0] : L && _momLaunchMoment(L);
  if (m) _momSet(m);
}
function _momFromRow(row) { return _momRead().filter(function (m) { return m.id === row.getAttribute('data-id'); })[0]; }
function _momLaunchOf(id) { return (_mom.launches || []).filter(function (L) { return L.id === id; })[0]; }
// What the entry's fields say: { lat, lon, date, time, at } or null (with the line shown).
function _momReadForm(q) {
  var lat = parseFloat(q('.alm-mom-lat').value), lon = parseFloat(q('.alm-mom-lon').value), date = q('.alm-mom-date').value, time = q('.alm-mom-span').value === 'time' ? q('.alm-mom-time').value : '';
  if (!_almValidLatLon(lat, lon)) { _momMsg(_aeT('alm_mom_bad_place')); return null; }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || (q('.alm-mom-span').value === 'time' && !time)) { _momMsg(_aeT('alm_mom_bad_time')); return null; }
  return { lat: lat, lon: lon, date: date, time: time };
}
function _momClick(e, draw) {
  var b = e.target.closest && e.target.closest('[data-act]');
  if (!b) return;
  var act = b.getAttribute('data-act'), row = b.closest('.alm-mom-row'), q = function (s) { return _momSheet.sheet.querySelector(s); };
  if (act === 'relive' || act === 'pick-save') {
    var f = _momReadForm(q);
    if (!f) return;
    var place = { lat: f.lat, lon: f.lon }, win = _momNightWindow(f.lat, f.lon, f.date, f.time);
    if (!win) { _momMsg(_aeT('alm_mom_bad_time')); return; }
    if (act === 'pick-save') {
      var nm = _momPlaceName(place) + ' · ' + _momDateText(win.at, _almTzForLocation(f.lat, f.lon));
      _momAdd({ name: nm, place: _momPlaceName(place), lat: f.lat, lon: f.lon, t: win.at }); _momMsg(''); draw();
      return;
    }
    _momMsg(_aeT('alm_mom_searching_night'));
    _momRelive(place, f.date, f.time).then(function (res) {
      if (!_momSheet) return;
      _momMsg('');
      res.night = f.time ? '' : f.date;
      res.moment = { name: _momPlaceName(place) + ' · ' + f.date, place: _momPlaceName(place), lat: f.lat, lon: f.lon, t: res.win.at };
      q('.alm-mom-relived').innerHTML = _momRelivedHtml(res);
    }, function () { _momMsg(_aeT('alm_mom_launches_failed')); });
  } else if (act === 'rl-go') {
    var it = (_mom.relived || [])[+row.getAttribute('data-rl')];
    if (it) { _momClose(); _momSet(it.moment); }
  } else if (act === 'go') {
    var mine = _momFromRow(row);
    if (mine) { _momClose(); _momSet(mine); }
  } else if (act === 'delete') {
    _momDelete(row.getAttribute('data-id')); draw();
  } else if (act === 'rename') {
    var nmEl = row.querySelector('.alm-mom-nm'), item = _momFromRow(row);
    if (!nmEl || !item) return;
    var inp = document.createElement('input');
    inp.type = 'text'; inp.value = item.name; inp.maxLength = MOM_NAME_MAX; inp.className = 'alm-mom-rn'; inp.setAttribute('aria-label', _aeT('alm_mom_rename'));
    nmEl.replaceWith(inp); inp.focus();
    var done = function (keep) { if (keep) _momRename(item.id, inp.value); draw(); };
    inp.addEventListener('keydown', function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); done(true); } else if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); done(false); } });
    inp.addEventListener('blur', function () { if (inp.isConnected) done(true); });
  } else if (act === 'more') {
    _mom.more += _momR.recentLaunches * 2;
    draw();
  } else if (act === 'eclipse') {
    var ecl = (_mom.eclipses || [])[+row.getAttribute('data-eclipse')];
    if (ecl) { _momClose(); _momSet(_momEclipseMoment(ecl)); }
  } else if (act === 'launch' || act === 'release') {
    var L = _momLaunchOf(row.getAttribute('data-launch')), mm = L && (act === 'release' ? _momReleaseMoment(L) : _momLaunchMoment(L));
    if (mm) { _momClose(); _momSet(mm); }
  } else if (act === 'over') {
    var LL = _momLaunchOf(row.getAttribute('data-launch')), home = _momHere();
    if (!LL) return;
    _momMsg(_aeT('alm_mom_searching'));
    // The answer is this row's only while it is still on screen and nothing newer was asked or picked (the sheet put away,
    // its tab changed, another Over me or a Moment chosen): otherwise it comes too late to move the time and place.
    var ask = _mom.overAsk = {};
    var current = function () { return _mom.overAsk === ask && row.isConnected && !!row.getClientRects().length; };
    _momLibs().then(function () {
      if (!current()) return;
      var hit = _momSight(_mom.lib, LL, { lat: home.lat, lon: home.lon }, _asLook);
      if (!hit) { _momMsg(_aeT('alm_mom_over_none')); return; }
      _momClose();
      _momSet({ name: LL.name + ' ' + _aeT('alm_mom_train'), place: _momPlaceName(home), lat: home.lat, lon: home.lon, t: hit.t, launch: LL.id });
    }, function () { if (current()) _momMsg(_aeT('alm_mom_launches_failed')); });
  }
}
