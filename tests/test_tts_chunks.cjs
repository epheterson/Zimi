// Read aloud's chunks: a voice says nothing until a whole chunk is made, so
// the first is short (the reading starts sooner) and the rest are full size.
//
// Run: node tests/test_tts_chunks.cjs   (exit 0 = pass)

const fs = require('fs');
const path = require('path');

// Read aloud's reading is readaloud.js (fetched on first use), the rest app.js;
// readaloud.js first, so its functions are found before app.js's stand-ins.
const src = ['readaloud.js', 'app.js'].map((f) => fs.readFileSync(path.join(__dirname, '..', 'zimi', 'static', f), 'utf8')).join('\n').replace(/\r\n/g, '\n'); // a Windows checkout's line ends
const pick = (re, name) => { const m = src.match(re); if (!m) throw new Error('not found: ' + name); return m[0]; };
eval(pick(/var _TTS_BLOCK = [^\n]*/, '_TTS_BLOCK'));
const _langPrimary = (l) => String(l || '').split(/[-_]/)[0].toLowerCase();
eval(pick(/var _TTS_ABBREVS[\s\S]*?\nfunction _ttsSentenceSpans[\s\S]*?\n}\n/, 'the sentence splitter'));
for (const name of ['_ttsCutAfter', '_ttsPlanChunks', '_ttsChunkText']) {
  eval(pick(new RegExp('function ' + name + '\\([\\s\\S]*?\\n}'), name));
}
eval(pick(/var _TTS_CHUNK_MAX = [^\n]*/, '_TTS_CHUNK_MAX'));
eval(pick(/var _TTS_SMALL_WORDS = [^\n]*/, '_TTS_SMALL_WORDS'));
eval(pick(/var _TTS_UNITS = [^\n]*/, '_TTS_UNITS'));
eval(pick(/var _TTS_ASIDE = [^\n]*/, '_TTS_ASIDE'));
eval(pick(/var _TTS_SCRIPTS = [\s\S]*?\};/, '_TTS_SCRIPTS'));
eval(pick(/var _ttsOwnScripts = [^\n]*/, '_ttsOwnScripts'));
eval(pick(/function _ttsOwnScript\([\s\S]*?\n}/, '_ttsOwnScript'));
eval(pick(/function _ttsAsideMask\([\s\S]*?\n}/, '_ttsAsideMask'));
eval(pick(/function _ttsAsides\([\s\S]*?\n}/, '_ttsAsides'));
eval(pick(/function _ttsSpoken\([\s\S]*?\n}/, '_ttsSpoken'));

let failures = 0;

function ok(label, cond, got) { console.log((cond ? '  ok: ' : '  FAIL: ') + label + (cond ? '' : '  ' + JSON.stringify(got))); if (!cond) failures++; }

const text = 'The Family Man is a 2000 American romantic fantasy comedy-drama film directed by Brett Ratner. It stars Nicolas Cage and Tea Leoni. '.repeat(4);
const c = _ttsChunkText(text, _TTS_CHUNK_MAX, _TTS_FIRST_CHUNK_MAX);
ok('the first chunk is short', c[0].length <= _TTS_FIRST_CHUNK_MAX, c.map((x) => x.length));
ok('and ends where its sentence does', /\.$/.test(c[0]), c[0]);
ok('the rest are packed up to the full size', c.slice(1, -1).every((x) => x.length > _TTS_FIRST_CHUNK_MAX && x.length <= _TTS_CHUNK_MAX), c.map((x) => x.length));
ok('nothing is lost or repeated', c.join(' ') === text.replace(/\s+/g, ' ').trim());
const sectioned = 'His papacy was marked by reconciliation.' + _TTS_BLOCK + 'Early life' + _TTS_BLOCK + 'John was born in Antioch. He was named legate.';
ok('a chunk ends with its block: a heading is said alone, with its own stop', JSON.stringify(_ttsChunkText(sectioned, _TTS_CHUNK_MAX)) === JSON.stringify(['His papacy was marked by reconciliation.', 'Early life.', 'John was born in Antioch. He was named legate.']), _ttsChunkText(sectioned, _TTS_CHUNK_MAX));
ok('without a first cap every chunk is full size', _ttsChunkText(text, _TTS_CHUNK_MAX)[0].length > _TTS_FIRST_CHUNK_MAX);

// What is not said: names in another script, transliterations and pronunciation
// keys in a lead's parentheses (Eric, 2026-11-02, the Western Turkic Khaganate).
{
  const lead = 'The Western Turkic Khaganate (Chinese: \u897f\u7a81\u53a5; pinyin: X\u012b T\u016bju\u00e9) or Onoq Khaganate (Old Turkic: \ud800\udc00\ud803\udc06\ud803\udc23:\ud803\udc38:\ud803\udc09\ud803\udc06\ud803\udc11\ud803\udc23, romanized: On oq budun, lit. "Ten Arrows People") was an Asian empire.';
  const c = _ttsChunkText(lead, 400, null, 'en');
  ok('the lead keeps its words and drops both parentheses of names', c.join(' ') === 'The Western Turkic Khaganate or Onoq Khaganate was an Asian empire.', c);
  ok('a birth date in parentheses is read', _ttsChunkText('Ada Lovelace (born 1815) wrote notes.', 400, null, 'en')[0] === 'Ada Lovelace (born 1815) wrote notes.');
  ok('an English parenthetical with a pronunciation label goes, with no mark left', _ttsSpoken('Paris (pronounced like parry) is large.', 'en') === 'Paris is large.', _ttsSpoken('Paris (pronounced like parry) is large.', 'en'));
  ok('a Latin-script name is read in an English article', _ttsSpoken('Jos\u00e9 \u00c5ngstr\u00f6m met Zo\u00eb.', 'en') === 'Jos\u00e9 \u00c5ngstr\u00f6m met Zo\u00eb.');
  ok('a bare run of Han in an English sentence is left out', _ttsSpoken('The word \u8fa6\u516c\u5ba4 means office.', 'en') === 'The word means office.', _ttsSpoken('The word \u8fa6\u516c\u5ba4 means office.', 'en'));
  ok('a Chinese article reads its own script', _ttsSpoken('\u5317\u4eac\u662f\u4e2d\u56fd\u7684\u9996\u90fd\u3002', 'zh') === '\u5317\u4eac\u662f\u4e2d\u56fd\u7684\u9996\u90fd\u3002');
  ok('a Bengali article reads its own script', _ttsSpoken('\u0986\u09ae\u09be\u09b0 \u09b8\u09cb\u09a8\u09be\u09b0 \u09ac\u09be\u0982\u09b2\u09be\u0964', 'bn') === '\u0986\u09ae\u09be\u09b0 \u09b8\u09cb\u09a8\u09be\u09b0 \u09ac\u09be\u0982\u09b2\u09be\u0964', _ttsSpoken('\u0986\u09ae\u09be\u09b0 \u09b8\u09cb\u09a8\u09be\u09b0', 'bn'));
  ok('Georgian, Tamil and Amharic articles read their own scripts', ['\u10e1\u10d0\u10e5\u10d0\u10e0\u10d7\u10d5\u10d4\u10da\u10dd ka', '\u0ba4\u0bae\u0bbf\u0bb4\u0bcd ta', '\u12a2\u1275\u12ee\u1335\u12eb am'].every(function (t) { var p = t.split(' '); return _ttsSpoken(p[0], p[1]) === p[0]; }));
  { const long = 'The Western Turkic Khaganate (Chinese: \u897f\u7a81\u53a5; pinyin: X\u012b T\u016bju\u00e9) ruled the steppe for many long years and many more.';
    const parts = _ttsChunkText(long, 40, null, 'en');
    ok('a sentence cut for length still leaves its asides out of every part', parts.length > 1 && !parts.some((p) => /[\u4e00-\u9fff]|pinyin|Chinese:/.test(p)), parts); }
  ok('a Russian article reads Cyrillic and keeps a Latin name', _ttsSpoken('\u041c\u043e\u0441\u043a\u0432\u0430 \u2014 Python.', 'ru') === '\u041c\u043e\u0441\u043a\u0432\u0430 \u2014 Python.');
  ok('a sentence of nothing but asides makes no chunk', _ttsChunkText('\u897f\u7a81\u53a5', 400, null, 'en').length === 0, _ttsChunkText('\u897f\u7a81\u53a5', 400, null, 'en'));
}

// Sentences as people read them (Eric, 2026-10-20: "Dr. Smith isn't two
// sentences ... there's probably conventions"): the platform's sentence rules,
// then a cut after an abbreviation joined back.
const said = (t, lang) => _ttsSentenceSpans(t, 0, t.length, lang || 'en').map(([a, b]) => t.slice(a, b));
const tricky = 'Is that so? It is. Dr. Smith, who wrote it in 1801, was sure. The U.S. Army left at 5 p.m. on Jan. 3. ' +
  'J. R. R. Tolkien wrote it, e.g. in 1937. It cost $3.50 vs. $4. Mt. Everest is 8,849 m high. He said "Stop." Then he left... ' +
  'And so on! See Fig. 2 and No. 5. It was the end of the st. lawrence trip.';
const got = said(tricky);
const want = ['Is that so?', 'It is.', 'Dr. Smith, who wrote it in 1801, was sure.', 'The U.S. Army left at 5 p.m. on Jan. 3.',
  'J. R. R. Tolkien wrote it, e.g. in 1937.', 'It cost $3.50 vs. $4.', 'Mt. Everest is 8,849 m high.', 'He said "Stop."', 'Then he left...',
  'And so on!', 'See Fig. 2 and No. 5.', 'It was the end of the st. lawrence trip.'];
ok('titles, initials, dotted and listed abbreviations, a date and a decimal stay in their sentence', JSON.stringify(got) === JSON.stringify(want), got);
ok('"?", "!", "..." and a closing quote still end one', said('Why? Because! Wait... "Go." Now.').length === 5, said('Why? Because! Wait... "Go." Now.'));
ok('"I." ends an English sentence, not an initial', said('So did I. Then we left.').length === 2, said('So did I. Then we left.'));
ok('a German abbreviation is known in German', said('Das ist z.B. gut. Nr. 5 ist da.', 'de').length === 2, said('Das ist z.B. gut. Nr. 5 ist da.', 'de'));
ok('Hindi and Arabic sentence marks cut', said('यह एक है। यह दो है।', 'hi').length === 2 && said('ما هذا؟ هذا كتاب.', 'ar').length === 2,
  [said('यह एक है। यह दो है।', 'hi'), said('ما هذا؟ هذا كتاب.', 'ar')]);
ok('a spoken chunk never ends at "Dr."', _ttsChunkText('It is. Dr. Smith was sure. '.repeat(12), _TTS_CHUNK_MAX, _TTS_FIRST_CHUNK_MAX, 'en').every((x) => !/\bDr\.$/.test(x)));

// A first sentence longer than the first chunk's cap, but one chunk's worth,
// is said whole: the cap keeps a second sentence out, it never cuts one.
const longFirst = 'A widely reported anecdote about this eclipse, one of the earliest recorded in history, found in the Book of Documents, involves two Chinese court astronomers, named Hsi and Ho. They failed.';
const lf = _ttsChunkText(longFirst, _TTS_CHUNK_MAX, _TTS_FIRST_CHUNK_MAX, 'en');
ok('a long first sentence is not cut at the first cap', lf[0].endsWith('named Hsi and Ho.') && lf[1] === 'They failed.', lf);

// What a voice is given: capitals are words, "::" a pause, units said out (the World Factbook).
const spoken = (t) => _ttsChunkText(t, _TTS_CHUNK_MAX, _TTS_FIRST_CHUNK_MAX, 'en');
ok('an all-capitals heading is read as words, not letters', JSON.stringify(spoken('THE WORLD FACTBOOK ARCHIVE')) === JSON.stringify(['the world factbook archive.']), spoken('THE WORLD FACTBOOK ARCHIVE'));
ok('...an acronym in a sentence, a short one alone, and a mixed word are left', spoken('The FBI and NASA agree.')[0] === 'The FBI and NASA agree.' && spoken('FBI')[0] === 'FBI.' && spoken('FAQs')[0] === 'FAQs.', [spoken('The FBI and NASA agree.'), spoken('FBI'), spoken('FAQs')]);
ok('"::" is a pause, not two colons', spoken('Africa\n :: Mali')[0] === 'Africa, Mali.', spoken('Africa\n :: Mali'));
ok('a line break in the source is a space, not a sentence end', spoken('Africa\nMali')[0] === 'Africa Mali.', spoken('Africa\nMali'));
ok('English units are said out; other languages are left', spoken('Area: 1,240,192 sq km and 7 km.')[0] === 'Area: 1,240,192 square kilometers and 7 kilometers.' &&
  _ttsChunkText('Fläche: 7 km.', _TTS_CHUNK_MAX, _TTS_FIRST_CHUNK_MAX, 'de')[0] === 'Fläche: 7 km.', spoken('Area: 1,240,192 sq km and 7 km.'));

ok('a sentence with nothing to say (an anchor\'s zero-width space) is not a chunk', JSON.stringify(spoken('One.' + _TTS_BLOCK + '\u200b \u200b' + _TTS_BLOCK + 'Two.')) === JSON.stringify(['One.', 'Two.']), spoken('One.' + _TTS_BLOCK + '\u200b \u200b' + _TTS_BLOCK + 'Two.'));

ok('a dash left hanging at the end (a comment\'s \u201c\u2013 author\u201d) is dropped', spoken('Is it so? \u2013')[0] === 'Is it so?', spoken('Is it so? \u2013'));

// A long sentence is cut at its last comma, semicolon, colon or dash, never between a number and its word.
{
  const emperor = 'He was a member of the Nerva–Antonine dynasty, the last of the rulers later known as the Five Good Emperors and the last emperor of the Pax Romana, an age of relative peace, calm, and stability for the Roman Empire lasting from 27 BC to 180 AD. He served as Roman consul in 140, 145, and 161.';
  const c = _ttsChunkText(emperor, _TTS_CHUNK_MAX, null, 'en');
  ok('a long sentence is cut at a comma, not mid-phrase', c.length === 2 && /peace, calm,$/.test(c[0]) && /^and stability/.test(c[1]), c);
  ok('no cut falls between a number and the word after it', !c.some((x) => /\d$/.test(x)), c);
  ok('every part fits and nothing is lost', c.every((x) => x.length <= _TTS_CHUNK_MAX) && c.join(' ') === emperor, c);
  const nocomma = 'word '.repeat(46) + '27 BC and more words follow here to pass the limit.';
  const d = _ttsChunkText(nocomma, _TTS_CHUNK_MAX, null, 'en');
  ok('without punctuation it cuts at a word, still not after a number', d.length === 2 && !/\d$/.test(d[0]) && d.join(' ') === nocomma.trim(), d);
}

if (failures) { console.log(failures + ' failed'); process.exit(1); }
console.log('\nall chunk checks passed');
