// The panorama's pitch: without the GPU sky a Moment's pitch still shows, the drawn horizon sitting lower by that many degrees of the
// altitude scale, so the sky above reaches higher in the card. With no pitch nothing moves.
//
// Run: node tests/test_almanac_pano_pitch.cjs   (exit 0 = pass)
const { makeSky, check, done } = require('./sky_harness.cjs');

const { run } = makeSky();
run('var __pitch = null; _momPitch = function () { return __pitch; };');
run('var __s = { W: 400, H: 300, lat: 40, lon: -75, hosted: false, lens: null, center: 0, span: 120 };');
const yh = () => run('_skyYh(__s)'), at = (alt) => run('_skyY(__s, ' + alt + ')');
const apply = () => run('_skyApplyView(__s)');

check(run('_sgReady()') === false, 'the GPU sky is not ready here, so the panorama draws');
run('__pitch = null;'); apply();
const flat = yh(), flatAt30 = at(30);
check(Math.abs(flat - 300 * run('SKY_HORIZON_Y')) < 1e-9 && run('__s.pitch') === 0, 'with no Moment the horizon stands where it always did');
run('__pitch = 15;'); apply();
check(run('__s.pitch') === 15 && !run('__s.lens'), 'a Moment pitch is kept by the panorama, which has no lens');
check(yh() > flat + 1, 'the horizon is drawn lower (' + flat.toFixed(1) + ' to ' + yh().toFixed(1) + ' px)');
check(at(30) > flatAt30 && at(60) < at(30), 'so the whole altitude scale sits lower and the sky above the old top shows (30 degrees: ' + flatAt30.toFixed(0) + ' to ' + at(30).toFixed(0) + ' px)');
check(Math.abs(at(0) - yh()) < 1e-9, 'the altitude scale still starts at the drawn horizon');
const alt = run('(function () { var y = _skyY(__s, 20); return _skyYh(__s) - y; })()') / run('_skyPxPerDegY(__s)');
check(Math.abs(alt - 20) < 1e-9, 'a screen height converts back to the altitude it was drawn for');
run('__pitch = 80;'); apply();
check(yh() <= 300 * run('SKY_PANO_HORIZON_MAX_Y') + 1e-9, 'a very high pitch never pushes the horizon off the card');
run('__pitch = 0;'); apply();
check(Math.abs(yh() - flat) < 1e-9, 'a pitch of zero is the plain panorama');
done();
