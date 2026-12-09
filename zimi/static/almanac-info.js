// A body's facts sheet (what it shows, its arrival and live rows), fetched with the first sheet opened (almanac-earth.js _aeRenderInfo asks):
// the rows of a world, a probe, a craft or the station, the replay from launch, and the page. The open, the close, the swipe and the
// formatters (lengths, speeds, masses) stay in almanac-earth.js, which the readouts and cards also use.
// Worlds whose sheet has a plumes row, and the words of each (Europa's are tentative: Hubble and Galileo hints, none confirmed).
var AE_PLUME_CARD = { io: 'alm_bi_plumes_io', europa: 'alm_bi_plumes_europa' };
// How long from ms until the satellite is out of the Earth's shadow (0 when it is in sunlight), or null when it is not within the look-ahead.
function _aeSunlightIn(s, ms) {
  var sc = _ae.scene;
  if (!s || !sc) return null;
  var eqeq = _aeEqEq(sc);
  for (var t = ms; t <= ms + AE_ISS_SUN_LOOK_MS; t += AE_ISS_SUN_STEP_MS) {
    var st = _aeSatAt(s, t, eqeq);
    if (!st) return null;
    if (!_aeInShadow(st.pos, _aeNorm(sc.sun), 1)) return t - ms;
  }
  return null;
}
// What a place's card says, compact on a phone (a third of the screen at most): its name, one line of what it is, one
// of where it is from here, and what to do there. Every name links to its article where the library has it.
function _aeArrival(k, ms) {
  var jd = ms / MS_PER_DAY + JD_UNIX_EPOCH, sc = _ae.scene, out = { fact: '', where: '', note: '', links: [] };
  var earthAU = typeof _ephBodyJ2000 === 'function' ? _ephBodyJ2000('Earth', jd) : null;
  var far = function (au) { return _aeT('alm_card_from_earth', { d: _aeAuText(au) }) + ' · ' + _aeT('alm_card_light', { t: _orrFmtSpan(_lightDelaySeconds(au)) }); };
  if (_aeIsProbe(k)) {
    var t = _aeTracks.tracks[k], h = _aeTrackAt(t, jd), last = (t.events || []).filter(function (e) { return e[0] <= jd; }).slice(-1)[0];
    if (last) out.fact = _aeT('alm_probe_ev_' + last[1], { body: last[2] ? (_tLookup('alm_planet_' + last[2].toLowerCase(), last[2])) : '' }) + ' · ' +
      _aeFmtDate((last[0] - JD_UNIX_EPOCH) * MS_PER_DAY);
    if (h) out.where = _aeT('alm_probe_from_sun', { au: _aeAuText(_aeLen(h)) });
    if (AE_ARRIVAL_EXTRA[k]) out.links.push(AE_ARRIVAL_EXTRA[k]);
    return out;
  }
  if (_aeIsEarthCraft(k)) {   // the station, or a craft round the Earth: how long a lap takes, how high it is, whether the Earth shades it
    var pos = k === 'iss' ? _ae.issPos : _aeCraftPosOf(k), sat = k === 'iss' ? _aeSatOf() : _aeSatOf(k);
    if (!pos) return out;
    var r = _aeLen(pos) * AE_EARTH_RADIUS_KM, period = _aeOrbitPeriodS(k, r, sat);
    out.fact = _aeT('alm_card_round_earth', { t: _orrFmtSpan(period) });
    out.where = _aeT('alm_card_up', { d: _aeKmText(r - AE_EARTH_RADIUS_KM) });
    if (sc && _aeInShadow(pos, _aeNorm(sc.sun), 1)) {
      var back = _aeSunlightIn(sat, ms);
      out.note = back == null ? _aeT('alm_card_shadow') : _aeT('alm_card_shadow_until', { t: _orrFmtSpan(back / 1000) });
    }
    return out;
  }
  if (k === 'moon') {
    out.fact = _aeT('alm_card_across', { d: _aeKmText(2 * AE_MOON_RADIUS_KM) }) + ' · ' +
      _aeT('alm_card_round_earth', { t: _orrFmtSpan(AE_MOON_SIDEREAL_DAYS * SECONDS_PER_DAY) });
    if (sc) {
      var km = _aeLen(sc.moon) * AE_EARTH_RADIUS_KM;
      out.where = _aeT('alm_card_from_earth', { d: _aeKmText(km) }) + ' · ' + _aeT('alm_card_light', { t: _orrFmtSpan(km / AU_KM * LIGHT_SECONDS_PER_AU) });
    }
    return out;
  }
  if (k === 'earth') {
    out.fact = _aeT('alm_card_across', { d: _aeKmText(2 * AE_EARTH_RADIUS_KM) }) + ' · ' +
      _aeT('alm_card_round_sun', { t: _orrFmtSpan(_aeYearDays('Earth') * SECONDS_PER_DAY) });
    if (earthAU) out.where = _aeT('alm_probe_from_sun', { au: _aeAuText(_aeLen(earthAU)) });
    return out;
  }
  if (k === 'sun') {
    out.fact = _aeT('alm_card_across', { d: _aeKmText(2 * AE_SUN_RADIUS_KM) });
    if (earthAU) out.where = far(_aeLen(earthAU));
    return out;
  }
  var b = _aePlanetBody(k);
  if (!b) return out;
  var parent = b.parent ? _aePlanetBody(b.parent) : null, orb = parent ? null : (typeof _PLANETS !== 'undefined' && _PLANETS[b.eph]);
  out.fact = _aeT('alm_card_across', { d: _aeKmText(2 * b.km) });
  if (parent) out.fact += ' · ' + _aeT('alm_card_circles', { body: _aeBodyName(parent), t: _orrFmtSpan(360 / Math.abs(b.orbit[2]) * SECONDS_PER_DAY) });
  else if (orb) out.fact += ' · ' + _aeT('alm_card_round_sun', { t: _orrFmtSpan(Math.pow(orb.a, 1.5) * SECONDS_PER_JULIAN_YEAR) });
  var hh = _aeHelioOf(parent || b)(jd);
  if (hh && earthAU) out.where = far(_aeLen(_aeSub(hh, earthAU)));
  return out;
}
// A place's own article key: the planets, moons, dwarf planets, the Sun and Moon under planet:, the probes under probe:.
function _aeArrivalKey(k) {
  if (k === 'iss') return 'term:iss';
  if (_aeIsOrbiter(k)) return AE_ORBITERS[k].link || 'probe:' + k;   // (its article, where the library has one)
  if (_aeIsProbe(k)) return 'probe:' + k;
  return 'planet:' + k;
}
// More to read from a card than its name: Voyager's record.
// More from a card than its name: Voyager's record opens the Almanac's own Golden Record (its pictures and sounds),
// the article only where that section is not here.
var AE_GOLDEN_RECORD = { key: 'ev:goldenrecord', label: 'alm_card_golden_record', open: '_scrollToGoldenRecord' };
var AE_ARRIVAL_EXTRA = { voyager1: AE_GOLDEN_RECORD, voyager2: AE_GOLDEN_RECORD };

function _aeInfoRows(k, ms) {
  var rows = [], jd = ms / MS_PER_DAY + JD_UNIX_EPOCH;
  var add = function (id, label, html, live) { if (html) rows.push({ id: id, label: label, html: html, live: !!live }); };
  var esc = _almEsc, line = function (t) { return '<span>' + esc(t) + '</span>'; };
  var far = function (km) { return esc(_aeFarText(km)); };
  // How far it is from the Earth now, and what that is in light.
  var fromEarth = function (au) {
    return esc(_aeAuText(au)) + ' · ' + far(au * AU_KM) + line(_aeT('alm_card_light', { t: _orrFmtSpan(_lightDelaySeconds(au)) }));
  };
  var earthH = typeof _ephBodyJ2000 === 'function' ? _ephBodyJ2000('Earth', jd) : null;
  if (_aeIsCraftOrIss(k)) { _aeProbeRows(k, jd, earthH, add, esc, line, far, fromEarth); return rows; }
  var b = _aeFactBase(k), parent = b.parent ? _aePlanetBody(b.parent) : null, f = AE_BODY_FACTS[k] || {};
  add('diameter', _aeT('alm_bi_diameter'), esc(_aeLenText(2 * b.km)));
  if (f.mass) add('mass', _aeT('alm_bi_mass'), _aeMassHtml(f.mass));
  if (f.gravity) add('gravity', _aeT('alm_bi_gravity'), esc(_aeSigText(f.gravity, 3) + ' m/s²') + line(_aeSigText(f.gravity / AE_G0, 3) + ' g'));
  if (f.escape) add('escape', _aeT('alm_bi_escape'), esc(_aeSpeedText(f.escape, 1)));
  // The day: the turn against the stars (a moon keeps one face to its planet: its orbit), and noon to noon where it differs.
  var dayS = b.pole ? 360 / Math.abs(b.pole[3]) * SECONDS_PER_DAY : b.siderealDays ? b.siderealDays * SECONDS_PER_DAY : b.orbit ? 360 / Math.abs(b.orbit[2]) * SECONDS_PER_DAY : 0;
  if (dayS) {
    var back = b.pole && b.pole[3] < 0;
    add('day', _aeT('alm_bi_day'), esc(_aeT('alm_bi_day_sidereal', { t: _aeDayText(dayS) })) +
      (f.solarDayH ? line(_aeT('alm_bi_day_solar', { t: _aeDayText(f.solarDayH * SECONDS_PER_HOUR) })) : '') + (back ? line(_aeT('alm_spin_retro')) : ''));
  }
  // The year, or for a moon its orbit: from the orrery's own elements, the table for the dwarfs.
  if (parent) add('year', _aeT('alm_bi_orbit_of', { body: _aeBodyName(parent) }), esc(_orrFmtSpan(360 / Math.abs(b.orbit[2]) * SECONDS_PER_DAY)));
  else if (k === 'moon') add('year', _aeT('alm_bi_orbit_of', { body: _tp('Earth') }), esc(_orrFmtSpan(AE_MOON_SIDEREAL_DAYS * SECONDS_PER_DAY)));
  else if (b.eph && typeof _PLANETS !== 'undefined' && _PLANETS[b.eph]) add('year', _aeT('alm_bi_year'), esc(_orrFmtSpan(_aeYearDays(b.eph) * SECONDS_PER_DAY)));
  else if (f.yearDays) add('year', _aeT('alm_bi_year'), esc(_orrFmtSpan(f.yearDays * SECONDS_PER_DAY)));
  // The tilt of the spin from the orbit's normal: worked out for the eight (the view's own, as Side by side), else the table's.
  var tilt = f.tilt;
  if (AE_SPIN_ORDER.indexOf(k) >= 0) { try { tilt = _aeSpinFacts(_aeSpinBody(k), jd).tiltDeg; } catch (e) {} }
  if (typeof tilt === 'number') add('tilt', _aeT('alm_bi_tilt'), esc(_orrNum(tilt, null, tilt < 1 ? 2 : 1) + '°'));
  // Where it is now. A moon is its planet's distance from the Sun and Earth, as its card says; its own is from the planet.
  var host = parent || b, hh = k === 'moon' || k === 'earth' ? earthH : k === 'sun' ? [0, 0, 0] : _aeHelioOf(host)(jd);
  if (parent) add('from_parent', _aeT('alm_bi_from_parent', { body: _aeBodyName(parent) }), esc(_aeLenText(b.orbit[0])));
  if (k === 'moon' && _ae.scene) {
    add('from_earth', _aeT('alm_bi_from_earth'), esc(_aeLenText(_aeLen(_ae.scene.moon) * AE_EARTH_RADIUS_KM)), true);
    if (f.periKm) add('range', _aeT('alm_bi_range_earth'), esc(_aeLenText(f.periKm) + ' – ' + _aeLenText(f.apoKm)));
  } else if (k === 'sun' && earthH) {
    add('from_earth', _aeT('alm_bi_from_earth'), fromEarth(_aeLen(earthH)), true);
  } else if (hh && k !== 'sun') {
    add('from_sun', _aeT('alm_bi_from_sun'), esc(_aeAuText(_aeLen(hh))) + ' · ' + far(_aeLen(hh) * AU_KM), true);
    if (f.periKm) add('range', _aeT('alm_bi_range_sun'), esc(_aeFarText(f.periKm) + ' – ' + _aeFarText(f.apoKm)));
    if (k !== 'earth' && earthH) add('from_earth', _aeT('alm_bi_from_earth'), fromEarth(_aeLen(_aeSub(hh, earthH))), true);
  }
  if (typeof f.moons === 'number') add('moons', _aeT('alm_bi_moons'), esc(_orrNum(f.moons, null, 0)));
  if (typeof f.tempC === 'number') add('temp', _aeT('alm_bi_temp'), esc(_aeTempText(f.tempC)));
  if (f.atmo) add('atmo', _aeT('alm_bi_atmo'), esc(_aeT('alm_bi_atmo_' + f.atmo)));
  if (AE_PLUME_CARD[k]) add('plumes', _aeT('alm_bi_plumes'), esc(_aeT(AE_PLUME_CARD[k])));
  if (k === 'saturn') add('rings', _aeT('alm_bi_rings'), esc(_aeT('alm_bi_rings_text')));
  if (f.found) add('found', _aeT('alm_bi_found'), esc(_aeT('alm_bi_found_by', { by: f.found.by, year: f.found.year })));
  return rows;
}
// A probe's or the station's rows: launch, mission, where it is and how fast it goes now.
function _aeProbeRows(k, jd, earthH, add, esc, line, far, fromEarth) {
  if (_aeIsEarthCraft(k)) {   // the station (a circle at its height) and the craft round the Earth (their own speed and lap)
    var iss = k === 'iss', orb = iss ? null : _aeOrbiter[k], at = iss ? _ae.issPos : orb && orb.pos, sat = iss ? _aeSatOf() : _aeSatOf(k);
    add('mission', _aeT('alm_bi_mission'), esc(_aeT('alm_bi_mission_' + k)));
    _aeCraftRows(k, iss ? AE_ISS_LAUNCH_MS : AE_ORBITERS[k].launchMs, jd, add, esc);
    if (at) {
      var r = _aeLen(at) * AE_EARTH_RADIUS_KM;
      add('height', _aeT('alm_bi_height'), esc(_aeLenText(r - AE_EARTH_RADIUS_KM)), true);
      add('speed', _aeT('alm_bi_speed'), esc(_aeSpeedText(iss ? Math.sqrt(AE_GM_EARTH_KM3_S2 / r) : orb.speed, 2)), true);
      add('orbit', _aeT('alm_bi_orbit_of', { body: _tp('Earth') }), esc(_orrFmtSpan(_aeOrbitPeriodS(k, r, sat))), true);
      if (sat) add('data', _aeT('alm_bi_iss_data'), esc(sat.standing === 'approximate' ? _aeT('alm_earth_approx', { date: _aeFmtDate(sat.epochMs) }) : _aeFmtDate(sat.epochMs)));   // (its row is already named "Orbital data": the date alone, not the words again)
    }
    return;
  }
  var t = _aeTracks.tracks[k], ev = (t.events || []).filter(function (e) { return e[1] === 'launch'; })[0];
  add('mission', _aeT('alm_bi_mission'), esc(_aeT('alm_bi_mission_' + k)));
  if (ev) _aeCraftRows(k, (ev[0] + 0.5 - JD_UNIX_EPOCH) * MS_PER_DAY, jd, add, esc);
  var h = _aeTrackAt(t, jd);
  if (h) {
    add('from_sun', _aeT('alm_bi_from_sun'), esc(_aeAuText(_aeLen(h))) + ' · ' + far(_aeLen(h) * AU_KM), true);
    if (earthH) add('from_earth', _aeT('alm_bi_from_earth'), fromEarth(_aeLen(_aeSub(h, earthH))), true);
    var st = _aeStateOf(function (x) { return _aeTrackAt(t, x); }, jd);
    if (st) add('speed', _aeT('alm_bi_speed'), esc(_aeSpeedText(_aeLen(st.v) * AU_KM / SECONDS_PER_DAY, 1)) + line(_aeT('alm_bi_speed_sun')), true);
  }
}

// What a craft's sheet says of the craft itself, as its Sent row has it (sent-v1.json: who flies it, its mass at launch): who, when
// it went up and how long it has been gone at the shown date, and its mass. The Sent index is fetched the first time a sheet wants it.
function _aeCraftRows(k, launchMs, jd, add, esc) {
  var o = _aeSent ? _aeGoCraftObj(k) : (_aeSentStart(), null), ms = (jd - JD_UNIX_EPOCH) * MS_PER_DAY;
  if (o) add('operator', _aeT('alm_bi_operator'), esc(o.agency));
  add('launched', _aeT('alm_bi_launched'), esc(_aeFmtDate(launchMs)));
  if (ms > launchMs) add('age', _aeT('alm_bi_age'), esc(_orrFmtSpan((ms - launchMs) / 1000)), true);
  if (o && o.kg) add('craft_mass', _aeT('alm_bi_mass'), esc(_aeImperial() ? _orrNum(o.kg / AE_KG_PER_LB, 'pound') : _orrNum(o.kg, 'kilogram')));
}
// A probe's flight from its launch, played: the clock goes to its launch day and runs a year in AE_REPLAY_YEAR_S seconds, the
// view stands over the whole system (the planets as they were and the probe on its real path, tables from JPL Horizons).
var AE_REPLAY_YEAR_S = 12;
function _aeLaunchMs(k) {
  var t = _aeTracks && _aeTracks.tracks[k], ev = t && (t.events || []).filter(function (e) { return e[1] === 'launch'; })[0];
  return ev ? (ev[0] + 0.5 - JD_UNIX_EPOCH) * MS_PER_DAY : null;
}
function _aeReplayLink(k) {
  if (!_aeIsProbe(k) || _aeLaunchMs(k) === null) return '';
  return '<p class="ae-info-read"><a href="#" data-ae-replay>' + _almEsc(_aeT('alm_probe_replay')) + '</a></p>';
}
// A probe with a mission (Voyager) replays from its launch phase, on the pad and followed; the others start at the first place of their
// track with the probe itself in view and followed, the clock slow enough to watch the departure, then at the replay's own pace.
var AE_REPLAY_START_RATE = 3600, AE_REPLAY_RAMP_MS = 20000;   // one hour a second to begin with, for twenty seconds
function _aeReplayFrom(k) {
  var ms = _aeLaunchMs(k);
  if (ms === null) return;
  _aeCloseInfo(true);
  if (AE_MISSION_IDS.indexOf(k) >= 0) { _aeMissionStart(k, 0, { paused: false }); return; }
  var t = _aeTracks.tracks[k];
  _aeGoTo(Math.max(ms, (t.jd0 - JD_UNIX_EPOCH) * MS_PER_DAY));
  _aePreset(k);
  if (typeof _almClockSetRate !== 'function') return;
  _almClockSetRate(AE_REPLAY_START_RATE);
  setTimeout(function () {
    if (_ae && _ae.target === k && _ae.preset === k && _almRate === AE_REPLAY_START_RATE) _almClockSetRate(AE_MS_PER_YEAR / 1000 / AE_REPLAY_YEAR_S);   // unless they have taken the clock since
  }, AE_REPLAY_RAMP_MS);
}

// The sheet itself. It follows the place whose card is up (another body tapped or flown to takes it there; the card's × or
// leaving for the satellites takes it away) and keeps its "now" rows up with the clock.
function _aeInfoHtml(k, rows) {
  var name = _almEsc(_aeInfoName(k)), a = _aeArrival(k, _aeDisplayMs()), blurb = _tLookup('alm_blurb_' + k, '');
  var p = function (cls, text) { return text ? '<p class="' + cls + '">' + _almEsc(text) + '</p>' : ''; };
  var links = a.links.map(function (l, i) {
    if (l.open && typeof window[l.open] === 'function') return '<p class="ae-info-read"><a href="#" data-ae-open="' + i + '">' + _almEsc(_aeT(l.label)) + '</a></p>';
    return _aeLinked(l.key) ? '<p class="ae-info-read">' + _aeLink(l.key, _almEsc(_aeT(l.label))) + '</p>' : '';
  }).join('');
  return '<button type="button" class="ae-card-x" id="ae-info-x" aria-label="' + _almEsc(_aeT('alm_tm_close')) + '">×</button>' +
    '<div class="ae-info-grab" aria-hidden="true"></div><div class="ae-info-body"><h2 id="ae-info-title">' + _aeLink(_aeArrivalKey(k), name) + '</h2>' +
    p('ae-info-blurb', blurb) + (_aeIsProbe(k) ? p('ae-info-now', a.fact) : '') + p('ae-info-now ae-card-note', a.note) + links + _aeReplayLink(k) + '<dl class="ae-info-dl">' +
    rows.map(function (r) {
      return '<div class="ae-info-row" data-bi="' + r.id + '"><dt>' + _almEsc(r.label) + '</dt><dd>' + r.html + '</dd></div>';
    }).join('') + '</dl>' +
    (_aeLinked(_aeArrivalKey(k)) ? '<p class="ae-info-read">' + _aeLink(_aeArrivalKey(k), _almEsc(_aeT('alm_bi_read', { body: _aeInfoName(k) }))) + '</p>' : '') +
    (k === 'jwst' ? p('ae-info-credit', _aeT('alm_earth_webb_lit')) : '') +
    p('ae-info-credit', _aeCreditLine()) + '</div>';
}
function _aeRenderInfoNow() {
  var el = _aeById('ae-info'), k = _ae && _ae.info;
  if (!el || !k) return;
  if (k === AE_INFO_SITE) { _aeRenderSiteInfo(el); return; }
  if (k !== 'iss' && _aeIsProbe(k) && !_aeTracks) return;
  var ms = _aeDisplayMs(), body = el.querySelector('.ae-info-body'), scroll = body ? body.scrollTop : 0;
  el.innerHTML = _aeInfoHtml(k, _aeInfoRows(k, ms));
  if (el.querySelector('.ae-info-body')) el.querySelector('.ae-info-body').scrollTop = scroll;
  _ae.infoAt = ms;
  _aeById('ae-info-x').onclick = function () { _aeCloseInfo(true); };
  var a = _aeArrival(k, ms);
  var replay = el.querySelector('[data-ae-replay]');
  if (replay) replay.onclick = function (e) { e.preventDefault(); _aeReplayFrom(k); };
  Array.prototype.forEach.call(el.querySelectorAll('[data-ae-open]'), function (x) {
    var l = a.links[+x.getAttribute('data-ae-open')];
    x.onclick = function (e) { e.preventDefault(); _aeClose(); window[l.open](); };
  });
}
// The visit's own sheet: drawn once (nothing in it moves with the clock), its article link opening the reader.
function _aeRenderSiteInfo(el) {
  var st = _ae.site;
  if (!st || typeof _asInfoHtml !== 'function') return;
  el.innerHTML = _asInfoHtml(st);
  _aeById('ae-info-x').onclick = function () { _aeCloseInfo(true); };
  Array.prototype.forEach.call(el.querySelectorAll('[data-as-read]'), function (read) {   // its name and the Read line
    read.onclick = function (e) { e.preventDefault(); AlmanacLinks.openHit(st.hit); };
  });
}
// The "now" rows redrawn in place (the focus and the scroll stay where they are).
function _aeUpdateInfoLive(ms) {
  var el = _aeById('ae-info');
  if (!el || !_ae.info || _ae.info === AE_INFO_SITE || Math.abs(ms - (_ae.infoAt || 0)) < AE_ARRIVAL_REFRESH_MS) return;
  _ae.infoAt = ms;
  var note = el.querySelector('.ae-card-note'), said = _aeArrival(_ae.info, ms).note;
  if (note ? note.textContent !== said : said) { _aeRenderInfo(); return; }
  _aeInfoRows(_ae.info, ms).forEach(function (r) {
    if (!r.live) return;
    var dd = el.querySelector('[data-bi="' + r.id + '"] dd');
    if (dd && dd.innerHTML !== r.html) dd.innerHTML = r.html;
  });
}
