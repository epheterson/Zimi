// The 3D debug log's lines and its viewer (loaded whenever the log is on: almanac-earth.js, `?debug3d=1` or the server's debug log). A small pill over the Almanac opens the log, with Copy and Clear.
// ── The log's lines: the view in one line, what changed since the last, and the whole log as text (almanac-earth.js keeps the
// flag, the list and the gates; this file is loaded whenever the log is on) ──
// What the log tells of the view now, in one line: whatever differs from the last line is logged with the function that was running.
function _aeDbgSnap() {
  var a = _ae, b = _aeById('ae-fly-btn'), sh = a.ship, cr = (sh && sh.craft) || (a.shipParked && a.shipParked.craft), mv = a.move, cam = a.gl && a.gl.camera, st = a.stand || a.standPending;
  return [
    'mode=' + _aeMode(), 'target=' + a.target, 'preset=' + a.preset,
    'ship=' + (sh ? 1 : 0), 'parked=' + (a.shipParked ? 1 : 0), 'landed=' + (a.shipLanded ? 1 : 0),
    'craft=' + (cr ? (cr.root.visible ? 'shown' : 'hidden') + (cr.root.parent ? '' : '/detached') : 'none'),
    'ufoBtn=' + (b ? (b.hidden ? 'hidden' : 'shown') : 'none') + '/can' + (_aeHudCanNow(AH_UFO_BTN) ? 1 : 0) + '/able' + (_aeFlyAble() ? 1 : 0),
    'stand=' + (st ? st.key + (st.mode ? ':' + st.mode : '') : '-'), 'site=' + (a.site ? a.site.body + ':' + a.site.phase + (a.site.drive ? ':drive' : '') + (a.site.outOf ? ':outOf' : '') + (a.site.calledUp ? ':calledUp' : '') + (a.site.atEye ? ':atEye' : '') + (a.site.rover ? (a.site.rover.airborne ? ':air' : ':grounded') : '') : '-'),
    'rate=' + (typeof _almRate === 'number' ? _almRate : '-'),
    'mission=' + (a.mission ? 1 : 0), 'hand=' + (a.hand ? 1 : 0), 'spin=' + (a.spin ? 1 : 0),
    'move=' + (mv ? mv.vehicle + '@' + Math.round(mv.speedMS) + 'm/s' : '-'),
    'cam=' + (cam ? [cam.position.x, cam.position.y, cam.position.z].map(function (v) { return v.toPrecision(3); }).join(',') : '-'),
    'time=' + new Date(_aeDisplayMs()).toISOString().slice(0, 19)
  ].join(' ');
}
function _adState(why) {
  if (!_aeDbgOn || typeof _ae === 'undefined' || !_ae) return;
  try {
    var s = _aeDbgSnap(), cur = s.split(' '), prev = _aeDbgLast ? _aeDbgLast.split(' ') : [], quiet = function (f) { return f.indexOf('cam=') === 0 || f.indexOf('time=') === 0; };
    var changed = cur.filter(function (f, i) { return f !== prev[i] && !quiet(f); });
    if (prev.length && !changed.length) return;   // (only the camera and the clock moved: that is the frame's business, not a change)
    var from = why === 'frame' ? '' : ' <' + String(new Error().stack || '').split('\n').slice(3, 6).map(function (l) { return l.trim().replace(/^at /, '').replace(/\(?https?:[^)]*\/([^/)]+)\)?/, '$1'); }).join(' < ');   // (what called: the log says why, not only what)
    _aeDbg('state', (why || '') + from + ' | ' + (prev.length ? changed.join(' ') + ' ' + cur.filter(quiet).join(' ') : s));
    _aeDbgLast = s;
  } catch (e) { _aeDbg('error', String(e && e.message)); }
}
function _aeDbgText() {
  return _aeDbgLog.map(function (e) { return new Date(e.t).toISOString().slice(11, 23) + ' ' + e.k + ' ' + e.n; }).join('\n') + (_aeDbgOn ? '\n' + _aeDbgSnap() : '');
}
var AD_PILL_Z = 100000;
function _aeDbgPill() {
  if (document.getElementById('ae-dbg-pill')) return;
  var pill = document.createElement('button'), sheet = null;
  pill.type = 'button'; pill.id = 'ae-dbg-pill'; pill.textContent = 'log';
  pill.style.cssText = 'position:fixed;left:50%;bottom:calc(2px + env(safe-area-inset-bottom));transform:translateX(-50%);z-index:' + AD_PILL_Z + ';padding:2px 10px;border-radius:10px;border:1px solid #777;background:rgba(0,0,0,.6);color:#ccc;font:11px monospace;opacity:.7';
  function close() { if (sheet) { sheet.remove(); sheet = null; } }
  function open() {
    close();
    sheet = document.createElement('div');
    sheet.style.cssText = 'position:fixed;inset:0;z-index:' + (AD_PILL_Z + 1) + ';display:flex;flex-direction:column;background:#000;color:#9f9;font:10px/1.35 monospace';
    var bar = document.createElement('div'), pre = document.createElement('pre');
    bar.style.cssText = 'display:flex;gap:8px;padding:8px;padding-top:calc(8px + env(safe-area-inset-top))';
    pre.style.cssText = 'flex:1;overflow:auto;margin:0;padding:8px;white-space:pre-wrap;word-break:break-all;-webkit-user-select:text;user-select:text';
    pre.textContent = _aeDbgText();
    function btn(label, run) { var b = document.createElement('button'); b.type = 'button'; b.textContent = label; b.style.cssText = 'padding:8px 14px;font:13px sans-serif'; b.onclick = run; bar.appendChild(b); return b; }
    var copy = btn('Copy', function () {
      var done = function () { copy.textContent = 'Copied'; };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(pre.textContent).then(done, function () { pre.focus(); });
      else { var r = document.createRange(); r.selectNodeContents(pre); var s = getSelection(); s.removeAllRanges(); s.addRange(r); try { document.execCommand('copy'); done(); } catch (e) {} }
    });
    btn('Refresh', function () { pre.textContent = _aeDbgText(); pre.scrollTop = pre.scrollHeight; });
    btn('Clear', function () { _aeDbgLog.length = 0; _aeDbgLast = ''; pre.textContent = _aeDbgText(); });
    btn('Close', close);
    sheet.appendChild(bar); sheet.appendChild(pre);
    document.body.appendChild(sheet);
    pre.scrollTop = pre.scrollHeight;
  }
  pill.onclick = open;
  document.body.appendChild(pill);
}
