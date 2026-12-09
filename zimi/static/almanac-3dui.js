// ── The 3D view's sheets and cards, fetched the first time a tap needs one ──
// The builders for what only a tap reaches: the Go to sheet and its search, the place card, and the cards for a tapped satellite, landmark or
// thing sent. almanac-earth.js keeps a one-line stub under each name (`_aeUiThen`): the first call fetches this file, and the same call then runs
// the real function declared here, which replaces the stub in the shared global scope. Nothing here is read to paint the first frame.


function _aeGoView() {
  var v = _rawGet(AE_GO_VIEW_KEY);
  return AE_GO_VIEWS.indexOf(v) >= 0 ? v : AE_GO_VIEWS[0];
}
// The name a body has in English whatever the language: what is typed in one language still finds it by the other.
function _aeGoEnglish(key) {
  if (key.indexOf(AE_SENT) === 0) return _aeSentObj(key).name;
  if (key.indexOf(AE_GO_MS) === 0) return key.slice(AE_GO_MS.length);
  if (_aeGoPadId(key)) return _aeGoPadId(key) + ' launch pad';
  if (key.indexOf(AE_GO_LM) === 0) return _aeGoName(key);
  var b = _aePlanetBody(key);
  return b ? b.eph || key : key === 'iss' ? 'ISS' : key;
}
// Every landing site by name (the Moon's first, then Mars's, Venus's and Titan's): no tab lists them (the craft that stand at them are
// Missions'), and a search and the Landmarks layer still reach each one.
function _aeGoLandingKeys() {
  var out = [];
  if (_aeLm) _aeLmBodyKeys().forEach(function (k) {
    _aeLm[k].forEach(function (r, i) { if (r[3] === 'landing') out.push(AE_GO_LM + k + ':' + i); });
  });
  return out;
}
// The Moments file (the launches, the relive form) and its table: asked for the first time the Moments tab is shown or a search is typed.
var _aeMomWanted = { asked: false };
function _aeMomentsStart() {
  var then = function () { if (typeof _momLoadLaunches === 'function') _momLoadLaunches().then(function () { _aeGoRender(); }, function () {}); };   // (the answers for what is typed need the table)
  if (!_aeMomWanted.asked && typeof _momTabHtml === 'function') { _aeMomWanted.asked = 'ok'; then(); return; }   // (the 2D Almanac brought it already)
  _aeGoTabLoad(_aeMomWanted, AE_MOMENTS_JS, then);
}
// The rows (keys) that answer what is typed, from all three tabs, best match first: by the name in the language shown or the English one.
function _aeGoFind(typed) {
  _aeSentStart(); _aeMomentsStart();
  var hits = [], add = function (k, m) { hits.push({ key: k, match: m, at: hits.length }); };
  var nameMatch = function (k) { return Math.min.apply(null, [_aeGoName(k), _aeGoEnglish(k)].map(function (n) { var r = _aePlaceMatch(typed, n); return r < 0 ? 99 : r; })); };
  var take = function (k) {
    if (k === AE_GO_LOADING) return;
    var m = nameMatch(k);
    if (m < 99) add(k, m);
  };
  _aeGoGroups().forEach(function (g) { g[1].forEach(take); });
  ['sun', AE_SPIN_KEY].forEach(take);
  if (_aeSent) _aeSentFind(typed).forEach(function (k) { add(k, Math.min(nameMatch(k), AE_PLACE_MATCH.inside)); });   // (a craft by its year or world too)
  _aeGoLandingKeys().forEach(take);
  AE_MISSION_IDS.map(function (id) { return AE_GO_MS + id; }).concat(AE_PAD_IDS.map(function (id) { return AE_GO_PAD + id; })).forEach(take);
  if (typeof _momFoundKeys === 'function') _momFoundKeys(typed).forEach(function (f) { add(f.key, f.match); });   // launches by name and date, and the person's own Moments
  hits.sort(function (a, b) { return a.match - b.match || a.at - b.at; });
  var keys = hits.map(function (h) { return h.key; });
  return keys.filter(function (k) {   // one row a mission: its Missions row stands for the mission to ride, and the ride for its pad (the pad is the ride's own button in Moments)
    if (k.indexOf(AE_GO_PAD) === 0) return keys.indexOf(AE_GO_MS + _aeGoPadId(k)) < 0 && keys.indexOf(AE_SENT + (AE_GO_MS_SENT[_aeGoPadId(k)] || '')) < 0;
    return k.indexOf(AE_GO_MS) !== 0 || !AE_GO_MS_SENT[k.slice(AE_GO_MS.length)] || keys.indexOf(AE_SENT + AE_GO_MS_SENT[k.slice(AE_GO_MS.length)]) < 0;
  });
}
// A found row: a launch or a Moment of the person's is drawn by the Moments file, the rest by the sheet's own rows.
function _aeGoHitRow(k) {
  return k.indexOf(AE_GO_MOM) === 0 || k.indexOf(AE_GO_MINE) === 0 ? _momFoundRow(k) : _aeGoRow(k, true);
}
// The Sun, the Solar system (the overview the little orrery opened) and Side by side lead Masses, in both views: cells in the grid, rows in the list.
function _aeGoTop3Html(list) {
  var cells = [
    ['sun', _aeGoName('sun'), _aeGoThumb('sun')],
    ['planets', _aeT('alm_earth_view_planets'), '<span class="ae-go-thumb ae-go-orrery">' + AE_ORRERY_SVG + '</span>'],
    [AE_SPIN_KEY, _aeT('alm_spin_view'), '<span class="ae-go-thumb ae-go-three">' + ['mercury', 'earth', 'jupiter'].map(function (b) { return '<span class="ae-go-thumb">' + _aeGoDisc(b) + '</span>'; }).join('') + '</span>']
  ];
  return '<div class="' + (list ? 'ae-go-list' : 'ae-go-top3') + '">' + cells.map(function (c) {
    return '<button type="button" class="ae-go-row' + (list ? '' : ' ae-go-cell') + '" data-ae-go="' + c[0] + '" aria-current="' + (c[0] === _ae.target) + '">' + c[2] + '<span>' + _almEsc(c[1]) + '</span></button>';
  }).join('') + '</div>';
}
// A section's head: its pill is `data-pill`, in the words of `data-label`.
function _aeGoHead(group, pill) {
  return '<h4 data-g="' + group + '"' + (pill ? ' data-pill="' + pill + '" data-label="' + _almEsc(_aeT(AE_GO_PILL_LABEL[pill])) + '"' : '') + '><span>' + _almEsc(_aeT(group)) + '</span></h4>';
}
function _aeGoMasses() {
  return _aeGoGroups().map(function (g) {
    return _aeGoHead(g[0], AE_GO_SECTION_PILL[g[0]]) + '<div class="ae-go-list">' + g[1].map(function (k) { return _aeGoRow(k); }).join('') + '</div>';
  }).join('');
}
function _aeGoMissions(grid) {
  _aeSentStart();
  return _aeSent && typeof _aeSentMissions === 'function' ? _aeSentMissions(grid) : _aeGoTabWait(_aeSentScript);
}
function _aeGoRender() {
  var sheet = _aeById('ae-go'), host = _aeById('ae-go-groups');
  if (!sheet || sheet.hidden || !host) return;
  var typed = _aeGoTyped(), tab = _aeGoTab, view = _aeGoView(), grid = view === 'grid' && !typed && tab !== 'moments', html = '', drawn = tab, mount = false;
  host.className = grid ? 'ae-go-grid' : '';   // (a stepped-down device draws the worlds from the same sprite as the row: flat colours read as pictures lost)
  sheet.classList.toggle('ae-go-seeking', !!typed);   // typing: the answers are from all three tabs, as a list
  sheet.classList.toggle('ae-go-noseg', !!typed || tab === 'moments');   // (there is nothing to grid: the switch's place stays, empty)
  _ae.goHits = [];
  if (typed) {
    _ae.goHits = _aeGoFind(typed);
    drawn = 'found';
    html = _ae.goHits.length ? '<div class="ae-go-list ae-go-hits">' +_ae.goHits.map(_aeGoHitRow).join('') + '</div>' : '';
  } else if (tab === 'masses') html = _aeGoMasses();
  else if (tab === 'missions') html = _aeGoMissions(grid);
  else if (typeof _momTabHtml === 'function') {   // Moments keeps what is in it (the form's fields) unless something else was drawn since
    mount = host.getAttribute('data-tab') !== 'moments';
    html = mount ? _momTabHtml() : null;
  } else { _aeMomentsStart(); drawn = 'wait'; html = _aeGoTabWait(_aeMomWanted); }
  if (html !== null) { host.innerHTML = html; host.setAttribute('data-tab', drawn); }
  if (mount) _momMount(host);
  var top = _aeById('ae-go-top'), showTop = !typed && tab === 'masses';
  if (top) { top.hidden = !showTop; top.innerHTML = showTop ? _aeGoTop3Html(view !== 'grid') : ''; }
  Array.prototype.forEach.call(sheet.querySelectorAll('[data-ae-tab]'), function (b) { b.setAttribute('aria-selected', String(!typed && b.getAttribute('data-ae-tab') === tab)); });
  _aeBandPaint();
  _aeGoNone();
  _aeGoPaintPills();
  _aeGoLight(_aeGoSectionNow());
  Array.prototype.forEach.call(sheet.querySelectorAll('[data-ae-gomode]'), function (b) { b.setAttribute('aria-pressed', String(!typed && tab !== 'moments' && b.getAttribute('data-ae-gomode') === view)); });
  if (_aeGoHold && !typed) _aeGoScrollTo(_aeGoHold);   // a table arrived above the section the sheet opened on: it stays at the top
}
// The pills are the tab's section heads, in the list's order: one each, nothing else (redrawn only when the sections change).
function _aeGoPaintPills() {
  var row = _aeById('ae-go') && _aeById('ae-go').querySelector('.ae-go-pills'), host = _aeById('ae-go-groups');
  if (!row || !host || _aeGoTyped()) return;   // (a search draws no sections: the row keeps the tab's, hidden, so the head keeps its height)
  var seen = {}, secs = [];
  Array.prototype.forEach.call(host.querySelectorAll('h4[data-pill]'), function (h) {
    var id = h.getAttribute('data-pill');
    if (!seen[id]) { seen[id] = 1; secs.push([id, h.getAttribute('data-label')]); }
  });
  var sig = JSON.stringify(secs);
  if (row.getAttribute('data-sig') === sig) return;
  row.setAttribute('data-sig', sig);
  row.innerHTML = secs.map(function (s) { return '<button type="button" class="pill" data-ae-pill="' + s[0] + '" aria-pressed="false">' + _almEsc(s[1]) + '</button>'; }).join('');
  row.scrollLeft = 0;
}
function _aeGoBody() { var sheet = _aeById('ae-go'); return sheet ? sheet.querySelector('.ae-go-body') : null; }
// Where the list shows from: under the pills where they stick, else the body's top.
function _aeGoUnder(body) { var h = body.querySelector('.ae-go-head'), b = body.getBoundingClientRect().top; return h ? Math.max(b, h.getBoundingClientRect().bottom) : b; }
function _aeGoHeads(body) { return Array.prototype.slice.call(body.querySelectorAll('#ae-go-groups h4[data-pill]')); }
function _aeGoPillOf(h) { return h.getAttribute('data-pill'); }
// The pill of the section under the head: the heading that last crossed the line (the first section's, before any has).
function _aeGoSectionNow() {
  var body = _aeGoBody(), heads = body && !_aeGoTyped() ? _aeGoHeads(body) : [];
  if (!heads.length) return '';
  var line = _aeGoUnder(body) + AE_GO_LINE_PX, pill = _aeGoPillOf(heads[0]);
  heads.forEach(function (h) { if (h.getBoundingClientRect().top <= line) pill = _aeGoPillOf(h); });
  if (body.scrollTop + body.clientHeight >= body.scrollHeight - 1) pill = _aeGoPillOf(heads[heads.length - 1]);   // the end reached: its section, however short
  return pill;
}
function _aeGoLight(pill) {
  var sheet = _aeById('ae-go'), typed = _aeGoTyped();
  if (!sheet) return;
  Array.prototype.forEach.call(sheet.querySelectorAll('[data-ae-pill]'), function (b) {
    var on = b.getAttribute('data-ae-pill') === pill && !typed;
    if (b.classList.contains('active') === on) return;
    b.classList.toggle('active', on);
    b.setAttribute('aria-pressed', String(on));
    if (on) { var row = b.parentNode, l = b.offsetLeft - row.offsetLeft; if (l < row.scrollLeft || l + b.offsetWidth > row.scrollLeft + row.clientWidth) row.scrollLeft = l - (row.clientWidth - b.offsetWidth) / 2; }   // the lit pill kept in the row's sight
  });
}
// A pill's own jump keeps its pill lit until a finger moves the list: a jump to a short section near the foot meets the list's end, which
// would otherwise light the last section's pill.
function _aeGoTrack() { _aeGoLight(_aeGoHold && !_aeGoTyped() ? _aeGoHold : _aeGoSectionNow()); }
// A pill taken: its section of the tab's list to the top (the field and the tabs stay above it).
function _aeGoJump(pill) {
  var q = _aeGoField();
  if (q && q.value) { q.value = ''; _aePlaceShow([]); _aeGoRender(); }   // a pill taken ends the search
  _aeGoHold = pill;   // kept in place until a finger moves the list: tables arriving above it redraw the sheet
  _aeGoScrollTo(pill);
}
// A tab taken: its list from the top; a search ends.
function _aeGoSetTab(tab) {
  var q = _aeGoField();
  if (q && q.value) { q.value = ''; _aePlaceShow([]); }
  _aeGoTab = tab;
  _aeGoHold = null;
  _aeGoRender();
  var body = _aeGoBody();
  if (body) body.scrollTop = 0;
  _aeGoTrack();
}
// The pill's section to the top of the list.
function _aeGoScrollTo(pill) {
  var body = _aeGoBody();
  if (!body) return;
  var to = _aeGoHeads(body).filter(function (h) { return _aeGoPillOf(h) === pill; })[0];
  if (!to) { body.scrollTop = 0; _aeGoLight(pill); return; }
  body.scrollTop += to.getBoundingClientRect().top - body.getBoundingClientRect().top;   // its heading to the top, then out from under the pills that stick there
  body.scrollTop += to.getBoundingClientRect().top - _aeGoUnder(body) - AE_GO_JUMP_GAP_PX;   // (a little air between the sticky head and the heading)
  _aeGoLight(pill);
}
var _aeGoHold = null;   // the pill whose section a jump put at the top, while nothing has moved the list since
// A body or landing or mission picked: the sheet put away, the view flies there.
function _aeGoPick(key) {
  _aeShowGo(false);
  _aeHudLeaveGround();
  var lmRow = _aeGoLmRow(key);
  if (key.indexOf(AE_SENT) === 0) { _aeSentPick(key); return; }
  if (key.indexOf(AE_GO_MOM) === 0 || key.indexOf(AE_GO_MINE) === 0) { _momFoundPick(key); return; }
  if (key.indexOf(AE_GO_MS) === 0) { _aeMissionStart(key.slice(AE_GO_MS.length)); return; }
  if (_aeGoPadId(key)) { _aeGoPad(_aeGoPadId(key)); return; }
  if (lmRow) { _aeGoVisit(lmRow); return; }
  _aePreset(key);
}
// A landing site picked: the view comes to its world with the site in the middle and its card up ("give me context
// even showing the entire body would be fine I can always zoom in myself or pop to surface in one click"): the card's Visit is the one tap down.
function _aeGoVisit(lmRow) {
  _aeLmOpen(lmRow.body, lmRow.row);
  _aeLmFly(lmRow.body, lmRow.row, 'wide');
}
// `group`: open on that group's tab and pill (the Moon's Landings chip: Missions at the Moon), now or as soon as its table is there. `focus`: the field is raised at once (a tap on the search pill is a touch on a field).
function _aeShowGo(on, group, focus) {
  var sheet = _aeById('ae-go'), q = _aeGoField();
  if (!sheet) return;
  if (on) { _aeSheetClaim('go'); _aeGoTabRetry(); } else _aeDrawerShut();   // (the drawer hangs under the band: it goes with it; opened again, a tab whose file failed asks again)
  sheet.hidden = !on;
  _aeBandShow(!!on);
  _aeHudRender();
  _aeMeasureFoot();
  _ae.dirty = true; _aeKick();   // (the picture glides to the room above the sheet, or back)
  if (on) _aeBare(false); else _ae.sheetShutAt = performance.now();
  if (!on) {
    _aeFootDown();
  }
  if (on) {
    _aeGoShell(sheet);
    q = _aeGoField();   // (the field is made with the sheet, the first time)
    var at = group && AE_GO_GROUP_PILL[group];
    if (at) _aeGoTab = at[0];
    _aeGoHold = null;
    // A sheet opened afresh shows the tab it was left on, not the last search.
    if (q && q.value) { q.value = ''; _aePlaceShow([]); }
    if (_aeGoTab === 'moments') _aeMomentsStart();
    _aeTracksLoad(); _aeLmLoad(); _aeGoRender();
    if (at && at[1]) _aeGoJump(at[1]);
    // The keyboard is the phone's to raise: on a touch screen the sheet never focuses the field (not even for the search pill); only a finger on it does.
    if (q && !(window.matchMedia && matchMedia('(pointer:coarse)').matches) && document.activeElement !== q) q.focus();
  }
}
function _aeGoInput() {
  var typed = _aeGoTyped();
  if (typed && _aeById('ae-go') && _aeById('ae-go').hidden) _aeShowGo(true);
  clearTimeout(_aeGoTimer);
  // The landmarks show with the keystroke; the towns after a short pause. An answer still coming for what was typed
  // before is dropped now, not when the next question goes.
  _ae.placeTowns = null;
  _ae.placeSeq = (_ae.placeSeq || 0) + 1;
  if (_ae.placeAbort) _ae.placeAbort.abort();
  _aePlaceShow(_aePlaceMerge(typed, _aePlaceLocal(typed), []));
  _aeGoRender();
  _aeGoTimer = setTimeout(function () { _aePlaceSearch(typed); }, AE_PLACE_DELAY_MS);
}
// Enter takes the best answer; Escape (with the sheet up) puts it away. True when the key was spent here.
function _aeGoKey(e) {
  var sheet = _aeById('ae-go');
  if (e.key === 'Escape' && sheet && !sheet.hidden) { _aeShowGo(false); return true; }
  if (e.key !== 'Enter') return false;
  e.preventDefault();
  if (_ae.goHits && _ae.goHits.length) _aeGoPick(_ae.goHits[0]);   // a body by that name first, then a place
  else if (_ae.placeFound && _ae.placeFound.length) _aePlacePick(_ae.placeFound[0]);
  return true;
}
function _aeGoTyping(on) {
  clearTimeout(_aeTypingTimer);
  var set = function () { if (_ae.el) _ae.el.classList.toggle('ae-typing', !!on); _ae.dirty = true; _aeKick(); };
  if (on) set(); else _aeTypingTimer = setTimeout(set, AE_TYPING_HOLD_MS);
}
function _aeGoFieldFocus() {
  var sheet = _aeById('ae-go');
  _aeGoBarTap();   // (the field is the bar's heart: a finger on it under a drawer brings the sheet back)
  _aeGoTyping(true);
  if (sheet && typeof _sheetAboveKeyboard === 'function' && !_ae.placeUnfit) {
    var off = _sheetAboveKeyboard(sheet);
    _ae.placeUnfit = function () { off(); sheet.style.bottom = ''; sheet.style.maxHeight = ''; };   // the sheet back to the foot
  }
}
// How `name` meets what was typed (both folded: no accents, no case), or -1.
function _aePlaceMatch(typed, name) {
  var q = _aePlaceNorm(typed), n = _aePlaceNorm(name);
  if (!q || !n) return -1;
  if (n === q) return AE_PLACE_MATCH.exact;
  if (n.indexOf(q) === 0) return AE_PLACE_MATCH.prefix;
  if (n.indexOf(' ' + q) >= 0) return AE_PLACE_MATCH.word;
  return n.indexOf(q) >= 0 ? AE_PLACE_MATCH.inside : -1;
}
// The Earth's landmarks that answer `typed`, as places: { name, label, lat, lon, kind: 'landmark', qid, match }.
function _aePlaceLandmarks(typed) {
  var out = [];
  if (_aePlaceNorm(typed)) _aeLmEarthLoad();
  ((_aeLm && _aeLm.earth) || []).forEach(function (r, i) {
    var m = _aePlaceMatch(typed, r[0]);
    if (m >= 0) out.push({ name: r[0], label: r[0], lat: r[1], lon: r[2], kind: 'landmark', qid: r[4], match: m, at: i });
  });
  return out;
}
// The world's big cities the Almanac carries for its place picker (almanac.js _MAP_CITIES), as places: found with no map
// installed ("Los Angeles, California, United States" answers "Los Angeles").
function _aePlaceCities(typed) {
  var out = [];
  (typeof _MAP_CITIES !== 'undefined' ? _MAP_CITIES : []).forEach(function (c, i) {
    var name = c.name.split(',')[0], m = _aePlaceMatch(typed, name);
    if (m >= 0) out.push({ name: name, label: c.name, lat: c.lat, lon: c.lon, kind: 'town', match: m, at: i });
  });
  return out;
}
// What answers `typed` without asking the server: the Earth's landmarks, then the big cities.
function _aePlaceLocal(typed) { return _aePlaceLandmarks(typed).concat(_aePlaceCities(typed)); }
// A town the server offered, as a place. A name the typed words reach through where it is ("Springfield, IL") has no
// match of its own: the server's answer stands for it as a prefix.
function _aePlaceTown(typed, p, i) {
  var m = _aePlaceMatch(typed, p.name);
  return { name: p.name, label: p.label, lat: p.lat, lon: p.lng, kind: 'town', match: m < 0 ? AE_PLACE_MATCH.prefix : m, at: i };
}
// Landmarks and towns together: best match first; at an equal match a landmark first; then each list's own order (the
// towns largest first, as the server gives them). Two of one name and spot are one.
function _aePlaceMerge(typed, landmarks, towns) {
  var all = landmarks.concat(towns.map(function (p, i) { return _aePlaceTown(typed, p, i); }));
  all.sort(function (a, b) {
    return a.match - b.match || (a.kind === b.kind ? 0 : a.kind === 'landmark' ? -1 : 1) || a.at - b.at;
  });
  var out = [];
  all.forEach(function (p) {
    var same = null;
    out.forEach(function (q) { if (!same && _aePlaceNorm(q.name) === _aePlaceNorm(p.name) && _aePlaceKm(q, p) < AE_PLACE_ARTICLE_KM) same = q; });
    if (!same) out.push(p);
    else if (p.label.length > same.label.length) out[out.indexOf(same)] = p;   // a city the landmarks also list: the town, in the landmark's place (its name says where it is, its card previews its article)
  });
  return out.slice(0, AE_PLACE_MAX);
}
// What is typed: the landmarks at once, the towns when the server has answered (none: no map, offline, or none by that name).
function _aePlaceSearch(typed) {
  var seq = _ae.placeSeq = (_ae.placeSeq || 0) + 1;
  if (_ae.placeAbort) _ae.placeAbort.abort();
  typed = typed.replace(/\s+/g, ' ').trim();
  if (!typed) { _aePlaceShow([]); return; }
  _aePlaceShow(_aePlaceMerge(typed, _aePlaceLocal(typed), []));
  _ae.placeAbort = typeof AbortController === 'function' ? new AbortController() : null;
  _aeFetch(AE_PLACE_SUGGEST_URL + '?q=' + encodeURIComponent(typed) + '&limit=' + AE_PLACE_MAX, _ae.placeAbort ? { signal: _ae.placeAbort.signal } : undefined)
    .then(_aeJson).then(function (d) {
      if (seq !== _ae.placeSeq) return;
      _ae.placeTowns = (d.places || []).filter(function (p) { return _almValidLatLon(p.lat, p.lng); });
      _aePlaceRefresh();
    }).catch(function (e) {
      if (seq !== _ae.placeSeq || (e && e.name === 'AbortError')) return;
      _ae.placeTowns = [];   // no answer (offline, no maps): what was found here is all there is
      _aePlaceRefresh();
    });
}
// What is found for what is in the field now, from the landmarks and the towns last offered (the landmarks' file may
// arrive after the first keys).
function _aePlaceRefresh() {
  var typed = _aeGoTyped();
  if (typed) _aePlaceShow(_aePlaceMerge(typed, _aePlaceLocal(typed), _ae.placeTowns || []));
}
function _aePlaceShow(list) {
  _ae.placeFound = list;
  var box = _aeById('ae-go-found');
  if (!box) return;
  box.hidden = !list.length;
  box.innerHTML = list.map(function (p, i) {
    var dot = '<i class="ae-go-dot ae-go-probe' + (p.kind === 'landmark' ? '' : ' ae-go-town') + '"></i>';
    return '<span class="ae-go-item"><button type="button" class="ae-go-row" data-ae-place="' + i + '">' + dot + '<span>' + _almEsc(p.label) + '</span></button>' + _aeGoMapBtn(i) + '</span>';
  }).join('');
  _aeGoNone();
}
// Nothing by that name, once the towns have answered too (no body, landmark, city or town): one line says so, not a
// blank sheet. While something is typed the groups give way to what it finds (_aeGoRender).
function _aeGoNone() {
  var none = _aeById('ae-go-none'), typed = _aeGoTyped();
  if (none) none.hidden = !typed || !_ae.placeTowns || !!(_ae.placeFound && _ae.placeFound.length) || !!(_ae.goHits && _ae.goHits.length);
}
// A place's map (mapflow.js through the app shell: its installed map, or the one worth downloading), as an icon beside
// the row; absent where the shell is (the Almanac ZIM on its own).
function _aeGoMapBtn(i) {
  return _aeMapsShell() ? '<button type="button" class="ae-go-map" data-ae-map="' + i + '" aria-label="' + _almEsc(_aeT('map_here')) + '">' + AE_MAP_SVG + '</button>' : '';
}
function _aePlaceSpot(p) { return { lat: p.lat, lng: p.lon, label: p.name }; }
// The place card's map button: added once the shared flow is in, shown once the place has a map to open or offer.
function _aeCardMapBtn(card, p) {
  if (!_aeMapsShell()) return;
  _mapHere().then(function (m) {
    if (!m || _ae.place !== p || card.querySelector('.ae-card-map')) return;
    card.insertAdjacentHTML('afterbegin', m.buttonHtml('ae-card-map'));
    m.bind(card.querySelector('.ae-card-map'), _aePlaceSpot(p));
  });
}
// The sheet's two places (what was found; the groups) and the search field under them: made once, the groups drawn
// afresh by _aeGoRender without taking the field's focus.
function _aeGoShell(sheet) {
  if (_aeById('ae-go-groups')) return;
  var tabs = AE_GO_TABS.map(function (t) {
    return '<button type="button" class="ae-go-tab" role="tab" data-ae-tab="' + t[0] + '" aria-selected="' + (t[0] === _aeGoTab) + '">' + _almEsc(_aeT(t[1])) + '</button>';
  }).join('');
  var seg = [['grid', AE_GRID_SVG, 'go_view_grid'], ['list', AE_LIST_SVG, 'go_view_list']].map(function (v) {
    return '<button type="button" data-ae-gomode="' + v[0] + '" aria-pressed="false" aria-label="' + _almEsc(_aeT(v[2])) + '">' + v[1] + '</button>';
  }).join('');
  var own = AE_SEARCH_SVG + '<input type="search" id="ae-go-q" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="go" placeholder="' + _almEsc(_aeT('search')) + '" aria-label="' + _almEsc(_aeT('search')) + '">';
  var segHtml = '<div class="ae-go-seg" role="group">' + seg + '</div>';   // Grid or List, at the search field's end: with the field it scrolls away, and it is never half under the pills that stick
  // Top to bottom: where you are, the search, the three tabs right under it, and the tab's pills right under them (all stay at the top once the list scrolls under them, so the place, the search and the tab are always in view, in that order), the rows.
  sheet.innerHTML = '<div class="ae-go-body"><div class="ae-go-head"><div class="ae-go-find">' + own + segHtml + '</div><div class="ae-go-nav"><div class="ae-go-tabs" role="tablist">' + tabs + '</div><div class="pills-row ae-go-pills"></div></div></div>' +
    '<div id="ae-go-top" hidden></div><div class="ae-go-wait" id="ae-go-none" role="status" hidden>' + _almEsc(_aeT('no_results')) + '</div><div id="ae-go-groups"></div><div class="ae-go-list ae-go-found" id="ae-go-found" hidden></div></div>';
  var q = _aeById('ae-go-q');
  var gobody = sheet.querySelector('.ae-go-body');
  gobody.addEventListener('scroll', _aeGoTrack, { passive: true });
  ['wheel', 'touchstart', 'pointerdown', 'keydown'].forEach(function (ev) { gobody.addEventListener(ev, function () { _aeGoHold = null; }, { passive: true }); });   // (a pill's own tap sets it again after)
  _aeSwipeShut(sheet, function () { return gobody.scrollTop > 0 || (document.activeElement && document.activeElement.id === 'ae-go-q'); }, function () { _aeShowGo(false); });
  if (!q) return;
  q.oninput = _aeGoInput;
  q.onkeydown = function (e) { _aeGoKey(e); };
  q.onfocus = _aeGoFieldFocus;
  q.onblur = _aeFootDown;
  gobody.querySelector('.ae-go-head').addEventListener('click', _aeGoBarTap);
  gobody.querySelector('.ae-go-tabs').addEventListener('click', function (e) {
    var t = e.target.closest && e.target.closest('[data-ae-tab]');
    if (t) _aeGoSetTab(t.getAttribute('data-ae-tab'));
  });
  var host = _aeById('ae-go-groups');   // the Moments tab's own buttons, fields and rows (almanac-moments.js)
  host.addEventListener('click', function (e) { if (_aeGoTab === 'moments' && typeof _momClick === 'function') _momClick(e, _momSheet && _momSheet.draw); });
  host.addEventListener('change', function (e) { if (e.target.classList.contains('alm-mom-span')) host.querySelector('.alm-mom-time').hidden = e.target.value !== 'time'; });}
// Under a drawer the sheet is only its search bar: a tap on it puts the drawer away and the whole sheet is back.
function _aeGoBarTap() { if (_aeGoDrawerUp()) _aeDrawerShut(); }
// The foot back at the bottom: the field left, or the sheet put away with the field still focused (a hidden field is
// not always told it lost the focus, and the foot stayed raised over a keyboard that had gone).
function _aeFootDown() {
  _aeGoTyping(false);
  var foot = _ae.el && _ae.el.querySelector ? _ae.el.querySelector('.ae-bottom') : null;
  if (_ae.placeUnfit) { _ae.placeUnfit(); _ae.placeUnfit = null; }
  if (foot) { foot.style.bottom = ''; foot.style.maxHeight = ''; }
}
// The view lands on a body from a chosen side (`azel`), out of whatever mode it was in (the ground, a mission, side by side); the card is the
// `place`'s, or none.
function _aeLandOn(body, dist, azel, place) {
  _aeHudLeaveGround();
  _ae.place = place || null;
  _ae.lm = null; _ae.sent = null; _ae.selected = null; _ae.arrived = null; _ae.pick = null;
  if (_ae.spin) _aeLeaveSpin();
  _ae.preset = body;
  _aeFlyTo(body, dist, azel);
  _aeMarkViews();
  _aeRenderCard();
}
// A place picked: down over it, marked, its card up.
function _aePlacePick(p) {
  _aeShowGo(false);
  if (_aeHudGroundKey() && typeof _aeStandHop === 'function') { _aeStandHop(p); return; }   // on the ground: one jump, and stand there
  var sc = _ae.scene || _aeSceneAt(_aeDisplayMs());
  _aeLandOn('earth', AE_PLACE_DIST, _aeAzElOf(_aeFixedToScene(_aeGeodeticToFixed(p.lat, p.lon), sc.gast)),
    { name: p.name, label: p.label, lat: p.lat, lon: p.lon, kind: p.kind, qid: p.qid || null, article: null });
  _aePlaceArticle(_ae.place);
}
// The place's article in the library: a landmark's by its Q-ID (the Almanac's own links), a town's by its name among the
// search's first answers, the one whose page says it stands near the place. { zim, path, title, snippet, thumbnail }
// into place.article, the card drawn again. None (no library, no such page, one about another place) is no preview.
function _aePlaceArticle(place) {
  var done = function (a) { if (_ae.place === place) { place.article = a || false; _aeRenderCard(); } };
  var snippet = function (hit) {
    return _aeFetch(AE_PLACE_SNIPPET_URL + '?zim=' + encodeURIComponent(hit.zim) + '&path=' + encodeURIComponent(hit.path)).then(_aeJson).then(function (s) {
      return { zim: hit.zim, path: hit.path, title: hit.title, snippet: s.snippet || '', thumbnail: s.thumbnail || '', position: s.position || null };
    });
  };
  var found;
  if (place.qid && window.AlmanacLinks && AlmanacLinks.resolve) {
    found = AlmanacLinks.resolve([place.qid]).then(function (links) { return links[place.qid] ? snippet(links[place.qid]) : null; });
  } else {
    found = _aeFetch(AE_PLACE_SEARCH_URL + '?q=' + encodeURIComponent(place.name) + '&limit=' + AE_PLACE_CANDIDATES * 2).then(_aeJson).then(function (d) {
      var want = _aePlaceNorm(place.name);
      // Pages named for the place (the name alone, or with what tells it from others: "Paris (Texas)"), each looked into.
      var named = (d.results || []).filter(function (r) { var n = _aePlaceNorm(r.title); return n === want || n.indexOf(want + ' (') === 0 || n.indexOf(want + ',') === 0; })
        .slice(0, AE_PLACE_CANDIDATES);
      return Promise.all(named.map(function (r) { return snippet(r).catch(function () { return null; }); })).then(function (list) {
        return _aePlaceBest(place, list.filter(Boolean));
      });
    });
  }
  found.then(done).catch(function () { done(null); });
}
// Of the candidate articles, the one that stands nearest the place within AE_PLACE_ARTICLE_KM; if none says where it
// stands, the first, unless another says it is elsewhere.
function _aePlaceBest(place, list) {
  var best = null, bestKm = Infinity, unplaced = null;
  list.forEach(function (a) {
    if (!a.position) { unplaced = unplaced || a; return; }
    var km = _aePlaceKm(place, { lat: a.position.lat, lon: a.position.lng });
    if (km < AE_PLACE_ARTICLE_KM && km < bestKm) { best = a; bestKm = km; }
  });
  return best || (list.every(function (a) { return !a.position; }) ? unplaced : null);
}
function _aeRenderPlaceCard(card) {
  var p = _ae.place, a = p.article;
  // A town's label is its name and where it is: the name is the heading, where it is the line under it.
  var where = p.kind === 'landmark' ? '' : p.label.slice(p.name.length).replace(/^,\s*/, '');
  var head = '<h3>' + (a ? '<a href="#" class="ae-place-open" data-ae-place-open>' + _almEsc(p.name) + '</a>' : _almEsc(p.name)) + '</h3>' + (where ? '<p class="ae-lm-line"><span>' + _almEsc(where) + '</span></p>' : '');
  // The preview: its picture and the start of the article (its title too, when it is not the place's own name).
  var named = a && _aePlaceNorm(a.title) !== _aePlaceNorm(p.name);
  var body = a && (a.thumbnail || a.snippet) ? '<a href="#" class="ae-place-open ae-place-preview" data-ae-place-open>' + (a.thumbnail ? '<img src="' + _almEsc(a.thumbnail) + '" alt="" loading="lazy">' : '') +
    '<span>' + (named ? '<b>' + _almEsc(a.title) + '</b>' : '') + (a.snippet ? '<span class="ae-place-snip">' + _almEsc(a.snippet) + '</span>' : '') + '</span></a>' : '';
  card.innerHTML = '<button type="button" class="ae-card-x" id="ae-card-x" aria-label="' + _almEsc(_aeT('alm_tm_close')) + '">×</button>' + head + body + _aeSeeItHtml('earth');
  card.hidden = false;
  _aeById("ae-card-x").onclick = _aeCardClear;
  _aeSeeItBind('earth', p.lat, p.lon);
  _aeCardMapBtn(card, p);
  Array.prototype.forEach.call(card.querySelectorAll('[data-ae-place-open]'), function (open) {
    open.onclick = function (e) { e.preventDefault(); AlmanacLinks.openHit(a); };
  });
}


// Any place on a world one can stand on (a landmark's card, a place found in Go to) has the site card's one verb: See it
// takes the view down to the place (Stand here's drone stop). The button's style comes with the sites' file, which
// re-draws the card once in.
function _aeSeeItHtml(body) {
  if (typeof _aeStandable !== 'function' || !_aeStandable(body)) return '';
  if (typeof _asStyle !== 'function') { _aeSitesLoad(); return ''; }
  _asStyle();
  return '<div class="as-go"><button type="button" class="ae-btn as-visit-main" id="ae-lm-see">' + _almEsc(_aeT('alm_site_visit')) + '</button></div>';
}
function _aeSeeItBind(body, lat, lon) {
  var btn = _aeById('ae-lm-see');
  if (btn) btn.onclick = function () { _aeStandAt(body, lat, lon, null, true); };
}

function _aeRenderLmCard(card) {
  var lm = _ae && _ae.lm, row = lm && lm.row;
  if (!row) return;   // (a call held while this file came: the place has been put away since)
  var kind = _aeT('alm_lm_kind_' + (AE_LM_KINDS[row[3]] || 'other'));
  var line = row[5] ? kind + ' · ' + _aeT('alm_lm_size', { km: _orrNum(row[5], null, 0) }) : kind;
  var name = _almEsc(row[0]);
  var now = _aeDisplayMs();
  if (lm.morning === undefined && lm.body === 'moon') {   // (the night and its morning come with the sites' file, which re-draws this card once in)
    if (typeof _aeLmMorning === 'function') lm.morning = _aeLmSunAt(row, now) < 0 ? _aeLmMorning(row, now) : null;
    else _aeSitesLoad();
  }
  // The card says what the place is, and the night (with sunrise as the link, which goes there then) if it is dark.
  var morningLine = lm.morning ? _aeT('alm_lm_night_until', { date: _aeFmtWhenAt(lm.morning, lm.body, row[1], row[2]) }) : '';
  var night = '';
  var site = typeof _aeSiteCardHtml === 'function' ? _aeSiteCardHtml(lm) : '';   // a landing's date, and the way down to it (almanac-sites.js)
  if (!site && (row[3] === 'landing' || row[3] === 'launch')) _aeSitesLoad();   // a launch pad has its way down too (Cape Canaveral)
  var sites = !!site;
  aeCaption('night', morningLine, { prio: AE_CAP_PRIO_SUN, action: morningLine ? _aeT('alm_lm_to_sunrise') : '', onTap: morningLine ? function () { var at = lm.morning; lm.morning = null; _aeGoTo(at); _aeLmFly(lm.body, row); _aeRenderCard(); } : null });   // the night is said above the card, not in it
  var title = lm.hit ? '<a href="#" id="ae-lm-read">' + name + '</a>' : name;   // the name is its article, where the library has one
  if (sites) {
    // A site: its face, its name and year, and the two verbs. No X and no long date: the rim or a tap on the picture puts it away.
    var face = typeof _aeSentFaceFor === 'function' ? _aeSentFaceFor(lm) : '';
    card.innerHTML = '<div class="ae-sitecard as-go"><span class="ae-sc-face">' + (face || _aeGoDisc(lm.body)) + '</span><span class="ae-sc-text"><b>' + title + '</b><small>' + _almEsc(typeof _aeSiteYear === 'function' ? _aeSiteYear(lm) : '') + '</small></span>' + site + '</div>' + (typeof _aeLmSibsHtml === 'function' ? _aeLmSibsHtml(lm) : '');
    card.classList.add('ae-card-site');
  } else {
    card.classList.remove('ae-card-site');
    // Any place on a world one can stand on has the site card's one verb: See it takes the view down to the place (Stand here's drone stop). The button's style comes with the sites' file.
    var see = _aeSeeItHtml(lm.body);
    card.innerHTML = '<button type="button" class="ae-card-x" id="ae-card-x" aria-label="' + _almEsc(_aeT('alm_tm_close')) + '">×</button>' +
      '<h3>' + title + '</h3>' +
      '<p class="ae-lm-line"><span>' + _almEsc(line) + '</span></p>' + see + (typeof _aeLmSibsHtml === 'function' ? _aeLmSibsHtml(lm) : '') + (lm.note ? '<p class="ae-lm-line"><span>' + _almEsc(lm.note) + '</span></p>' : '');
  }
  card.hidden = false;
  if (site) _aeSiteCardBind(card, lm);
  if (typeof _aeLmSibsBind === 'function') _aeLmSibsBind(card, lm);
  var cardX = _aeById('ae-card-x');
  if (cardX) cardX.onclick = function () { _ae.lm = null; _aeRenderCard(); };
  _aeSeeItBind(lm.body, row[1], row[2]);
  var read = _aeById('ae-lm-read');
  if (read) read.onclick = function (e) { e.preventDefault(); AlmanacLinks.openHit(lm.hit); };
}
function _aeRenderSettings() {
  var panel = _aeById('ae-set-body');
  if (!panel || !_ae.setOpen) return;
  var m = _ae.satMeta || {};
  var editable = !!m.canChange && !m.locked && !_ae.setBusy, admin = !!m.canChange, hd = _ae.hdSt && _ae.hdSt.can_change ? _aeHdRowHtml() : '';   // data and downloads are the owner's (Manage); anyone else sees the display rows only
  var html = (typeof _almDismissX === 'function' ? _almDismissX() : '') +
    (hd ? hd + '<div class="ae-set-sep" aria-hidden="true"></div>' : '') +
    (admin ? '<h3 id="ae-set-title">' + _almEsc(_aeT('alm_earth_sat_setting')) + '</h3>' +
    '<div role="radiogroup" aria-labelledby="ae-set-title">' : '<div hidden>');
  (admin ? AE_SAT_MODES : []).forEach(function (mode) {
    var key = AE_SAT_MODE_KEY + mode;
    html += '<label class="ae-set-choice' + (editable ? '' : ' ae-off') + '" title="' + _almEsc(_aeSetHint(key + '_hint')) + '">' +
      '<input type="radio" name="ae-sat-mode" value="' + mode + '"' +
        (m.mode === mode ? ' checked' : '') + (editable ? '' : ' disabled') + '>' +
      _aeSatIcon(mode) + '<b>' + _almEsc(_aeT(key)) + '</b></label>';
  });
  html += '</div>' + (admin ? '<p class="ae-set-why"><a href="' + AE_SAT_SOURCE_URL + '" target="_blank" rel="noopener">' + AE_SAT_SOURCE_NAME + '</a></p>' : '');
  var why = admin ? _aeSettingsWhy(m) : '';
  if (why) html += '<p class="ae-set-why">' + _almEsc(why) + '</p>';
  html += _aeCraftLightHtml();
  if (typeof ZimiCap !== 'undefined') html += ZimiCap.gearHtml();   // Auto / Light / Full, and what the network adds (capability.js)
  html += '<p class="ae-set-why ae-set-credit">' + _almEsc(_aeCreditLine()) + '</p>';
  panel.innerHTML = html;
  if (typeof ZimiCap !== 'undefined') ZimiCap.gearBind(panel);
  if (panel.querySelectorAll) Array.prototype.forEach.call(panel.querySelectorAll('input[name="ae-craft-light"]'), function (r) { r.onchange = function () { _aeCraftSetLightMode(r.value); }; });
  var get = _aeById('ae-set-hd-get');
  if (get) get.onclick = _aeHdGet;
  var stop = _aeById('ae-set-hd-cancel');
  if (stop) stop.onclick = _aeHdCancel;
  if (panel.querySelectorAll) {
    Array.prototype.forEach.call(panel.querySelectorAll('.ae-hd-rm'), function (b) { b.onclick = function () { _aeHdRemoveAsk(b.getAttribute('data-kind')); }; });
    Array.prototype.forEach.call(panel.querySelectorAll('.ae-hd-rm-yes'), function (b) { b.onclick = function () { _aeHdRemoveDo(b.getAttribute('data-kind')); }; });
    Array.prototype.forEach.call(panel.querySelectorAll('.ae-hd-rm-no'), function (b) { b.onclick = _aeHdRemoveNo; });
  }
  if (panel.querySelectorAll) Array.prototype.forEach.call(panel.querySelectorAll('.ae-hd-kind'), function (r) { r.onchange = function () { _aeHdKind(r); }; });
}
