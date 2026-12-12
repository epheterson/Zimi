// Weight and height on foot (loaded with the ground: AE_STAND_SRCS). On any world one can walk, one short item in the info corner says how strong its
// gravity is, and a tap on it says more: m/s² and against the Earth's, and what the walker weighs there, as a scale set on the Earth would read it. Tapping the
// weight opens the person's own weight and height; they are kept with the person (SK.ALM_BODY, synced like the other 3D settings), the figure that walks a site is drawn to that height, and the
// jump is the same legs on every world (AE_WALK_JUMP_MS), so how high it goes and how long it hangs follow from the body's own gravity.
var AE_WEIGHT_DEFAULT = { kg: AE_PHEN.person[0], cm: AE_PHEN.person[1] };   // an adult's mass and height until the person says (almanac-earth.js)
var AE_WEIGHT_KG = [20, 300], AE_WEIGHT_CM = [90, 230];   // what is taken as a person's: anything outside is clamped
var AE_WALKER_FIGURE_M = AE_PHEN.figureM;      // the figure the walker is built as (almanac-standhost.js AE_WALKER_BOX: crown to boot)
var AE_CM_PER_IN = 2.54;

// The person's {kg, cm}, read from storage (clamped; the default where nothing sensible is kept). Kept in memory: the walker reads it every frame on foot,
// so storage is parsed once, and again only after a save here or a change from elsewhere (_aeWeightApplied).
var _aeBodyKept = null;
function _aeBodyProfile() {
  if (_aeBodyKept) return _aeBodyKept;
  var d = AE_WEIGHT_DEFAULT, v = null;
  try { v = JSON.parse(_rawGet(SK.ALM_BODY) || 'null'); } catch (e) { v = null; }
  var kg = v && +v.kg, cm = v && +v.cm;
  return (_aeBodyKept = { kg: kg > 0 ? _aeClamp(kg, AE_WEIGHT_KG[0], AE_WEIGHT_KG[1]) : d.kg, cm: cm > 0 ? _aeClamp(cm, AE_WEIGHT_CM[0], AE_WEIGHT_CM[1]) : d.cm });
}
function _aeBodySave(kg, cm) {
  var p = _aeBodyProfile(), r = { kg: kg > 0 ? _aeClamp(+kg, AE_WEIGHT_KG[0], AE_WEIGHT_KG[1]) : p.kg, cm: cm > 0 ? _aeClamp(+cm, AE_WEIGHT_CM[0], AE_WEIGHT_CM[1]) : p.cm };
  _prefWrite(SK.ALM_BODY, r.kg === AE_WEIGHT_DEFAULT.kg && r.cm === AE_WEIGHT_DEFAULT.cm ? null : JSON.stringify(r));
  _aeBodyKept = null;
  return r;
}
// How much bigger or smaller than the drawn figure the walker is.
function _aeWalkerScale() { return _aeBodyProfile().cm / 100 / AE_WALKER_FIGURE_M; }
// How much higher or lower than Stand here's eye (AE_STAND_EYE_M, an adult's of the default height) this person's eye is: exactly 1 for the default person,
// so walking from the ground one stood on keeps the picture where it was.
function _aeEyeScale() { return _aeBodyProfile().cm / AE_WEIGHT_DEFAULT.cm; }
// What a body's gravity is and what the person weighs in it: g (m/s²), its ratio to the Earth's standard, and the weight as a scale set on the Earth reads it (kg).
function _aeWeightOn(key, prof) {
  var f = AE_BODY_FACTS[key], g = f && f.gravity;
  if (!(g > 0)) return null;
  var p = prof || _aeBodyProfile();
  return { g: g, ratio: g / AE_G0, kg: p.kg * g / AE_G0, lb: p.kg * g / AE_G0 / AE_KG_PER_LB };
}
// A standing jump from the same take-off speed on any world: how high it rises (m) and how long it hangs (s), in gravity g.
function _aeJumpOn(g) { return { rise: AE_WALK_JUMP_MS * AE_WALK_JUMP_MS / (2 * g), air: 2 * AE_WALK_JUMP_MS / g }; }


// ── The readout: one short item in the info corner (its own line, _aeHudOwn) ──
// Closed it is the person's weight on this world once they have said what they weigh, else the gravity against the Earth's ("0.17 g").
// A tap opens the rest above it: the gravity in m/s², and the weight as a tap that opens the person's own weight and height.
var AE_WEIGHT_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round" aria-hidden="true"><path d="M9 8a3 3 0 1 1 6 0"/><path d="M5.5 8h13l2 12h-17z"/></svg>';
function _aeWeightMass(kg, imp) { return _orrNum(imp ? kg / AE_KG_PER_LB : kg, imp ? 'pound' : 'kilogram', kg < 10 ? 1 : 0); }
function _aeWeightEl() { return _aeById('ae-weight'); }
function _aeWeightHide() { var el = _aeWeightEl(); if (el) el.remove(); }
function _aeWeightShow(key) {
  if (!_ae || !_ae.el || _ae.ship || !_aeWeightOn(key)) { _aeWeightHide(); return; }   // (on foot only: none in the craft)
  var el = _aeWeightEl();
  if (!el) {
    el = document.createElement('div');
    el.id = 'ae-weight'; el.className = 'ae-weight';
    ['pointerdown', 'mousedown', 'touchstart', 'click', 'keydown'].forEach(function (ev) { el.addEventListener(ev, function (e) { e.stopPropagation(); }); });   // (never a look, a walk or the corner's own tap under the finger)
  }
  if (el.parentNode !== _aeById('ah-own')) _aeHudOwn(el);
  if (el.dataset.key !== key) el.classList.remove('ae-weight-open');   // (another world: closed again)
  el.dataset.key = key;
  _aeWeightPaint(el);
}
function _aeWeightPaint(el) {
  var w = _aeWeightOn(el.dataset.key), imp = _aeImperial();
  if (!w) { el.remove(); return; }
  var open = el.classList.contains('ae-weight-open'), say = _aeT('alm_wt_gravity', { g: _orrNum(w.g, '', 2), x: _orrNum(w.ratio, '', w.ratio < 0.1 ? 3 : 2) });
  var short = _rawGet(SK.ALM_BODY) ? _aeWeightMass(w.kg, imp) : _aeT('alm_wt_short', { x: _aeSigText(w.ratio, 2) });
  el.innerHTML = (open ? '<div class="ae-weight-more"><span>' + _almEsc(say) + '</span>' +
    '<button type="button" class="ae-weight-you" aria-label="' + _almEsc(_aeT('alm_wt_edit')) + '">' + _almEsc(_aeT('alm_wt_you', { w: _aeWeightMass(w.kg, imp) })) + '</button></div>' : '') +
    '<button type="button" class="ae-weight-short" aria-expanded="' + open + '" aria-label="' + _almEsc(say) + '">' + AE_WEIGHT_SVG + _almEsc(short) + '</button>';
  el.querySelector('.ae-weight-short').onclick = function () { el.classList.toggle('ae-weight-open'); _aeWeightPaint(el); _aeHudInfoPaint(true); };
  var you = el.querySelector('.ae-weight-you');
  if (you) you.onclick = function () { _aeWeightEdit(el); };
}
// The person's own weight and height, in the units they read (pounds and inches where the Almanac is in feet, else kilograms and centimetres).
function _aeWeightEdit(el) {
  var p = _aeBodyProfile(), imp = _aeImperial(), wv = imp ? p.kg / AE_KG_PER_LB : p.kg, hv = imp ? p.cm / AE_CM_PER_IN : p.cm, more = el.querySelector('.ae-weight-more');   // (its weight is the tap that came here)
  var input = function (id, label, v, lo, hi, unit) {
    return '<label>' + _almEsc(label) + '<input id="' + id + '" type="number" inputmode="decimal" min="' + lo + '" max="' + hi + '" step="any" value="' + (Math.round(v * 10) / 10) + '"><i>' + unit + '</i></label>';
  };
  more.classList.add('ae-weight-form');
  more.innerHTML = '<b>' + _almEsc(_aeT('alm_wt_edit')) + '</b>' +
    input('ae-weight-kg', _aeT('alm_wt_weight'), wv, imp ? AE_WEIGHT_KG[0] / AE_KG_PER_LB : AE_WEIGHT_KG[0], imp ? AE_WEIGHT_KG[1] / AE_KG_PER_LB : AE_WEIGHT_KG[1], imp ? 'lb' : 'kg') +
    input('ae-weight-cm', _aeT('alm_wt_height'), hv, imp ? AE_WEIGHT_CM[0] / AE_CM_PER_IN : AE_WEIGHT_CM[0], imp ? AE_WEIGHT_CM[1] / AE_CM_PER_IN : AE_WEIGHT_CM[1], imp ? 'in' : 'cm') +
    '<button type="button" class="ae-weight-done">' + _almEsc(_aeT('alm_wt_done')) + '</button>';
  var typed = function () { return [_aeById('ae-weight-kg').value, _aeById('ae-weight-cm').value]; }, shown = typed().join();
  var done = function () {   // (Done on the figures as they were keeps nothing: the person has said nothing of their own yet)
    var v = typed(), w = parseFloat(v[0]), h = parseFloat(v[1]);
    if (v.join() !== shown) _aeBodySave(w > 0 ? (imp ? w * AE_KG_PER_LB : w) : 0, h > 0 ? (imp ? h * AE_CM_PER_IN : h) : 0);
    _aeWeightPaint(el);
    _aeHudInfoPaint(true);
    _aeRedraw();
  };
  more.querySelector('.ae-weight-done').onclick = done;
  more.onkeydown = function (e) { if (e.key === 'Enter') done(); };
  _aeHudInfoPaint(true);
  var first = _aeById('ae-weight-kg'); if (first) first.focus();
}
// The person's weight or height changed elsewhere (the account's): drawn again.
function _aeWeightApplied() { _aeBodyKept = null; var el = _aeWeightEl(); if (el && !el.querySelector('input')) _aeWeightPaint(el); }
