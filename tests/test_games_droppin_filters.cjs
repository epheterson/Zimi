// Drop Pin takes the asked-for name off a map's label layers (builtin/games/droppin-frame.js). The map library refuses a filter that
// mixes its two forms (["==", "class", "city"] and ["==", ["get", "class"], "city"]) with "string expected, array found", which left
// the labels and the map as the viewer wrote them. The filter set must be in the form the layer already uses.
//
// Run: node tests/test_games_droppin_filters.cjs   (exit 0 = pass)

const path = require('path');
const fs = require('fs');
const vm = require('vm');

let failures = 0;
const check = (ok, label) => { if (!ok) { failures++; console.log('FAIL ' + label); } };
const src = fs.readFileSync(path.join(__dirname, '..', 'zimi', 'builtin', 'games', 'droppin-frame.js'), 'utf8');
const sb = {};
sb.globalThis = sb; sb.window = sb;
vm.createContext(sb);
vm.runInContext(src, sb);
const Frame = sb.DropPinFrame;

const COMPARE = ['==', '!=', '<', '<=', '>', '>='];
const GROUP = ['all', 'any', 'none'];
// The form of every comparison in a filter: "legacy" when its key is a string, "expression" when it is an expression.
function forms(f, out) {
  out = out || [];
  if (!Array.isArray(f)) return out;
  if (GROUP.includes(f[0])) f.slice(1).forEach((c) => forms(c, out));
  else if (COMPARE.includes(f[0])) out.push(Array.isArray(f[1]) ? 'expression' : 'legacy');
  return out;
}
const mentions = (f, name) => JSON.stringify(f).includes(JSON.stringify(name));

function mapOf(layers) {
  const set = {};
  return {
    set,
    getStyle: () => ({ layers }),
    setFilter: (id, f) => { set[id] = f; }
  };
}

const LEGACY = ['==', 'class', 'city'];
const EXPRESSION = ['==', ['get', 'class'], 'city'];
const layers = [
  { id: 'place-legacy', type: 'symbol', filter: LEGACY },
  { id: 'place-expression', type: 'symbol', filter: EXPRESSION },
  { id: 'place-none', type: 'symbol' },
  { id: 'land', type: 'fill', filter: LEGACY }
];
const map = mapOf(layers);
check(Frame.labels(map, 'Tacos Zarate') === true, 'a map with a style is handled');
['place-legacy', 'place-expression', 'place-none'].forEach((id) => {
  const f = map.set[id];
  check(f && mentions(f, 'Tacos Zarate'), id + ': the name is taken off');
  check(new Set(forms(f)).size === 1, id + ': one form throughout (' + JSON.stringify(forms(f)) + ')');
});
check(forms(map.set['place-legacy']).every((x) => x === 'legacy'), 'a layer filtered in the older form stays in it');
check(forms(map.set['place-expression']).every((x) => x === 'expression'), 'a layer filtered with expressions stays in them');
check(!('land' in map.set), 'a layer that draws no labels is left alone');

Frame.labels(map, null);
check(JSON.stringify(map.set['place-legacy']) === JSON.stringify(LEGACY) && JSON.stringify(map.set['place-expression']) === JSON.stringify(EXPRESSION) && map.set['place-none'] === null,
  'the answer brings the layers\' own filters back');

if (failures) { console.log(failures + ' failed'); process.exit(1); }
console.log('ok');
