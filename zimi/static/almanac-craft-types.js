// ── Almanac: type models ──
// A craft with no model of its own is drawn from the model of its kind: a telescope, a deep-space probe, an orbiter, a lander, a rover, a station,
// an impactor, a ball. The kinds are a few hundred triangles each (earth/craft-type-<type>-v1.bin, scripts/build_craft_types.py) and shared:
// earth/craft-types-v1.json names each Sent object's kind, its real span in metres and its two colours, and the mesh is scaled to that span and
// painted with them when it loads. It loads with the Sent list (almanac-sent.js), never with the view. Shares the Almanac's global scope; every
// name here is _aeCtype* or AE_CTYPE_*.

var AE_CTYPE_URL = _almAsset('/static/earth/craft-types-v1.json');
var AE_CTYPE_PREFIX = 'ct:';                                // a type model's key in the craft table: ct:<Sent id>
// The colours a row names, as the viewer paints them (linear rgb, roughness, metalness, and the surface drawn over it: scripts/craftmesh.py KIND_*).
var AE_CTYPE_LOOK = {
  gold: { rgb: [0.93, 0.62, 0.24], rough: 0.3, metal: 1, kind: 2 },       // foil
  white: { rgb: [0.8, 0.8, 0.8], rough: 0.6, metal: 0, kind: 3 },          // a quilted blanket or paint
  black: { rgb: [0.05, 0.05, 0.055], rough: 0.42, metal: 0.25, kind: 2 },  // kapton
  silver: { rgb: [0.78, 0.79, 0.82], rough: 0.38, metal: 0.55, kind: 5 },  // bare metal
  grey: { rgb: [0.4, 0.4, 0.42], rough: 0.55, metal: 0.2, kind: 0 }
};
var AE_CTYPE_BUS = 0, AE_CTYPE_DISH = 2, AE_CTYPE_ACCENT = 5;   // the palette entries a row's colours replace (scripts/build_craft_types.py)
var AE_CTYPE_ROW = { type: 0, span: 1, bus: 2, dish: 3 };       // a row: [type, span in metres, body colour, dish colour]
var AE_CTYPE_TWEEN_MS = 1600;                                    // the zoom from the world down to a craft on its ground
var AE_CTYPE_HEADING = 6.2832;
var _aeCtype = { rows: null, typed: {}, bases: {}, promise: null };   // the table, the ids with no model of their own, each kind's parsed mesh, the table's request
var AE_CTYPE_OF = {};                                            // a probe's key -> its type model, for the probes that have no other
var AE_CTYPE_SHOW = false;                                       // off: a craft with no model of its own is left out (no row, no dot, no mesh); on: it is drawn as its kind
var AE_CTYPE_HIDE = {};                                          // a probe's key -> true while its only model would be its kind's and AE_CTYPE_SHOW is off

function _aeCtypeTable() {
  var C = _aeCtype;
  if (!C.promise) {
    C.promise = typeof fetch !== 'function' ? Promise.resolve(null) : fetch(AE_CTYPE_URL).then(function (r) { if (!r.ok) throw new Error('ctypes'); return r.json(); })
      .then(function (j) { C.rows = j.rows; (j.typed || []).forEach(function (id) { C.typed[id] = true; }); return C.rows; }, function () { C.promise = null; return null; });
  }
  return C.promise;
}
// What a Sent object is drawn as: its kind, its real span (metres) and colours; null for one the table lacks.
function _aeCtypeRow(id) { return _aeCtype.rows && _aeCtype.rows[id] || null; }
// The probes of the Sent list that the view tracks but has no model for are drawn as their kind (a dot no more); the HD pack's own model, where it has one, comes first.
function _aeCtypeJoin(sent) {
  return _aeCtypeTable().then(function (rows) {
    if (!rows || !sent) return;
    sent.objects.forEach(function (o) {
      var track = o.where && o.where.track;
      if (!track || !rows[o.id] || AE_CRAFT_MODEL[track] && AE_CRAFT_MODEL[track].indexOf(AE_CTYPE_PREFIX) !== 0 && (!AE_CRAFT_HD_MODEL[track] || AE_CRAFT_MODEL[track] === AE_CRAFT_HD_MODEL[track])) return;
      if (!AE_CTYPE_SHOW) { AE_CTYPE_HIDE[track] = true; delete AE_CRAFT_MODEL[track]; return; }
      delete AE_CTYPE_HIDE[track];
      AE_CTYPE_OF[track] = AE_CRAFT_MODEL[track] = AE_CTYPE_PREFIX + o.id;
    });
  });
}
// Whether a Sent object is left out for want of a model of its own (the list, the search, the scene): one drawn only as its kind, while AE_CTYPE_SHOW is off.
// A probe the HD pack models is kept (the join leaves it out of AE_CTYPE_HIDE).
function _aeCtypeOnly(o) {
  if (AE_CTYPE_SHOW || !_aeCtype.typed[o.id]) return false;
  var track = o.where && o.where.track;
  return !(track && !AE_CTYPE_HIDE[track]);
}
function _aeCtypeBase(type) {
  var C = _aeCtype;
  if (!C.bases[type]) {
    C.bases[type] = fetch(_almAsset('/static/earth/craft-type-' + type + '-v1.bin')).then(function (r) { if (!r.ok) throw new Error(type); return r.arrayBuffer(); })
      .then(function (buf) { return _aeCraftParse(buf); });
    C.bases[type].catch(function () { delete C.bases[type]; });
  }
  return C.bases[type];
}
function _aeCtypePaint(look, name) {
  var c = AE_CTYPE_LOOK[name] || AE_CTYPE_LOOK.grey;
  return Object.assign({}, look, { rgb: c.rgb.slice(), rough: c.rough, metal: c.metal, kind: c.kind });
}
// The model data for key ct:<id> (the loader's, almanac-craft.js _aeCraftLoadNow): the kind's mesh at the craft's span in its colours.
function _aeCtypeData(model) {
  var id = model.slice(AE_CTYPE_PREFIX.length);
  return _aeCtypeTable().then(function (rows) {
    var row = rows && rows[id];
    if (!row) throw new Error(model);
    return _aeCtypeBase(row[AE_CTYPE_ROW.type]).then(function (base) {
      var d = Object.assign({}, base), pal = base.look.slice();
      pal[AE_CTYPE_BUS] = _aeCtypePaint(base.look[AE_CTYPE_BUS], row[AE_CTYPE_ROW.bus]);
      pal[AE_CTYPE_ACCENT] = _aeCtypePaint(base.look[AE_CTYPE_ACCENT], row[AE_CTYPE_ROW.bus]);
      pal[AE_CTYPE_DISH] = _aeCtypePaint(base.look[AE_CTYPE_DISH], row[AE_CTYPE_ROW.dish]);
      d.look = pal;
      d.metres = row[AE_CTYPE_ROW.span] / base.span;
      return d;
    });
  });
}

// ── A craft on the ground where it ended ──
// Flying to a thing that came down at a place (the Sent list's "spot") goes to the place and then comes down to the craft: the camera looks at
// the point on the world and closes from the map's height to a few spans from the craft, which stands there in its true size.
function _aeCtypeUp(dir) { return _aeNorm(dir); }
function _aeCtypeHash(s) { var h = 0; for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0; return h; }
function _aeCtypeSpotGo(s) {
  var model = AE_CTYPE_PREFIX + s.o.id;
  if (!_aeCraftData(model)) { _aeCraftLoad(model, function () { if (_ae && _ae.sent === s) _aeCtypeSpotGo(s); }); return; }
  var body = s.spot.body, t = AE_TARGETS[body];
  if (!t) return;
  if (t.floor === undefined) t.floor = t.min;   // the world's own limit, kept for when the visit ends (_aeCloseStop)
  _ae.spotCraft = { s: s, body: body, model: model, key: 'sent:' + s.o.id, t0: 0, from: 0 };
}
function _aeCtypeSpotEnd(sc) {
  var t = AE_TARGETS[sc.body];
  if (sc.I) sc.I.root.visible = false;
  if (t && t.floor !== undefined) t.min = t.floor;
  if (_ae.pan && _ae.pan.t === sc.body) _ae.pan = null;
  _ae.spotCraft = null;
}
// Each frame (almanac-earth.js _aePlaceCrafts): the craft on its ground, and the camera's descent to it.
function _aeCtypeSpot() {
  var sc = _ae.spotCraft, S = _ae.gl;
  if (!sc) return;
  if (_ae.sent !== sc.s || _ae.target !== sc.body || !_aeCraftData(sc.model)) { _aeCtypeSpotEnd(sc); return; }
  var b = _aeLmBodies(true).filter(function (x) { return x.key === sc.body; })[0], t = AE_TARGETS[sc.body], c = _aeBodyPos(sc.body);
  if (!b || !t || !c) return;
  var d = _aeCraftData(sc.model), dir = _aeCtypeUp(_aeLmRowDir(b, sc.s.spot.row)), spanRe = _aeCraftSpanRe(sc.model);
  if (sc.zmin === undefined) { sc.zmin = 0; for (var i = 2; i < d.pos.length; i += 3) sc.zmin = Math.min(sc.zmin, d.pos[i]); }
  var lift = -sc.zmin * d.metres / 1000 / AE_EARTH_RADIUS_KM, at = _aeAdd(c, _aeScale(dir, t.surface + lift));
  if (!sc.I || sc.I.root.parent !== S.scene) sc.I = _aeCraftBuild(S, sc.model);
  var I = sc.I, V = S.THREE.Vector3, ref = Math.abs(dir[2]) > 0.99 ? [1, 0, 0] : [0, 0, 1];
  var east = _aeNorm(_aeCross(ref, dir)), north = _aeCross(dir, east), a = _aeCtypeHash(sc.s.o.id) / 4294967296 * AE_CTYPE_HEADING;
  var ex = _aeAdd(_aeScale(east, Math.cos(a)), _aeScale(north, Math.sin(a))), ny = _aeCross(dir, ex);
  I.root.position.set(at[0], at[1], at[2]);
  I.root.quaternion.setFromRotationMatrix(new S.THREE.Matrix4().makeBasis(new V(ex[0], ex[1], ex[2]), new V(ny[0], ny[1], ny[2]), new V(dir[0], dir[1], dir[2])));
  I.show = 1; I.root.visible = true;
  _aeCraftLight(I, at, null, 1);
  // The camera: looking at the craft's point once the flight to the world is over, from the height it stood at, coming down.
  t.min = spanRe * 0.5;
  if (_ae.fly) return;
  var goal = _aeCraftViewDist(spanRe), reach = _ae.pan && _ae.pan.t === sc.body ? 1 : 0;
  _ae.pan = { t: sc.body, v: _aeScale(dir, t.surface) };
  if (!reach) { sc.from = Math.max(goal, _ae.dist - t.surface); sc.t0 = performance.now(); _ae.dist = sc.from; }
  var k = _aeReduceMotion() ? 1 : _aeSmoother(Math.min(1, (performance.now() - sc.t0) / AE_CTYPE_TWEEN_MS));
  _ae.dist = Math.exp(Math.log(sc.from) + (Math.log(goal) - Math.log(sc.from)) * k);
  _ae.dirty = true;
  if (k < 1) _aeRedraw();
}
