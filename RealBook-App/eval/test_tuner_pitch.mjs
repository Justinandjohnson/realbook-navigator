// Real test of the tuner's detection: the vendored pitchy 4.1.0 is fed
// synthesized tones at real sample rates, exactly the way the browser tuner
// feeds it microphone frames. Run with:
//   node /Users/jjohnson/Jazz/RealBook-App/eval/test_tuner_pitch.mjs
//
// It checks the whole chain the panel depends on: findPitch returns Hz and a
// clarity, the clarity gate really separates a played note from noise, and the
// cents maths lands where the meter draws it. Note names are compared by PITCH
// (so Bb and A# both pass) because a player may set the tuner to flats or
// sharps; the two naming tables are checked separately at the end.

import { PitchDetector } from '/Users/jjohnson/Jazz/RealBook-App/static/vendor/pitchy.js';

const PC = {
  C: 0, 'C#': 1, Db: 1, D: 2, 'D#': 3, Eb: 3, E: 4, F: 5, 'F#': 6, Gb: 6,
  G: 7, 'G#': 8, Ab: 8, A: 9, 'A#': 10, Bb: 10, B: 11,
};
const CLARITY = 0.9;

let fails = 0;
const ok = (cond, msg) => {
  if (!cond) { fails++; console.log('  FAIL  ' + msg); }
  else console.log('  PASS  ' + msg);
};

// A sax-like tone: sine plus two harmonics, which is what a detector has to
// cope with (a pure sine is the easy case).
function tone(hz, sr, n, harmonics = [1, 0.4, 0.2]) {
  const buf = new Float32Array(n);
  const norm = harmonics.reduce((a, b) => a + b, 0);
  for (let i = 0; i < n; i++) {
    let v = 0;
    harmonics.forEach((a, k) => { v += a * Math.sin(2 * Math.PI * hz * (k + 1) * i / sr); });
    buf[i] = v / norm;
  }
  return buf;
}

function detect(buf, sr, a4 = 440) {
  const det = PitchDetector.forFloat32Array(buf.length);
  const [hz, clarity] = det.findPitch(buf, sr);
  if (!(hz > 0)) return { hz: 0, clarity, octave: null, pc: null, cents: null, raw: '—' };
  const midi = 69 + 12 * Math.log2(hz / a4);
  const m = Math.round(midi);
  const names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
  return {
    hz, clarity,
    pc: ((m % 12) + 12) % 12,
    octave: Math.floor(m / 12) - 1,
    cents: Math.round((midi - m) * 100),
    raw: names[((m % 12) + 12) % 12] + (Math.floor(m / 12) - 1),
  };
}

const FFT = 2048;

console.log('pitchy 4.1.0 detection, fftSize ' + FFT + ', clarity gate > ' + CLARITY);
console.log('\n1. named notes at 48 and 44.1 kHz (sax harmonics)');
const cases = [
  ['A4', 440.0], ['Bb3', 233.08], ['Eb4', 311.13], ['F#5', 739.99],
  ['C4', 261.63], ['G5', 783.99], ['A5', 880.0], ['D3', 146.83],
];
for (const [want, hz] of cases) {
  for (const sr of [48000, 44100]) {
    const d = detect(tone(hz, sr, FFT), sr);
    const wpc = PC[want.replace(/-?\d+$/, '')], woct = parseInt(want.match(/-?\d+$/)[0], 10);
    const good = d.pc === wpc && d.octave === woct && Math.abs(d.cents) <= 3 && d.clarity > CLARITY;
    ok(good, `${want} at ${sr} Hz  ->  ${d.raw} ${d.cents >= 0 ? '+' : ''}${d.cents}¢ clarity ${d.clarity.toFixed(3)}`);
  }
}

console.log('\n2. the clarity gate rejects what is not a note');
const silence = new Float32Array(FFT);
ok(detect(silence, 48000).clarity <= CLARITY, 'silence  -> clarity below the gate');
const noise = new Float32Array(FFT);
for (let i = 0; i < FFT; i++) noise[i] = (Math.random() * 2 - 1) * 0.5;
const nd = detect(noise, 48000);
ok(!(nd.hz > 0) || nd.clarity <= CLARITY,
   `white noise  -> hz ${nd.hz.toFixed(1)}, clarity ${nd.clarity.toFixed(3)} (gate holds)`);

console.log('\n3. cents land where the meter draws them');
for (const cents of [-30, -10, 0, 12, 35]) {
  const f = 440 * Math.pow(2, cents / 1200);
  const d = detect(tone(f, 48000, 4096), 48000);
  const got = d.pc === 9 && d.octave === 4 && Math.abs(d.cents - cents) <= 4;
  ok(got, `${cents >= 0 ? '+' : ''}${cents}¢  ->  ${d.raw} ${d.cents >= 0 ? '+' : ''}${d.cents}¢ (within 4¢)`);
}

console.log('\n4. the A4 reference moves the whole scale');
const d440 = detect(tone(440, 48000, FFT), 48000, 440);
const d442 = detect(tone(440, 48000, FFT), 48000, 442);
ok(d440.pc === 9 && d442.pc === 9 && d442.cents < d440.cents,
   `A4 tone: at A4=440 -> ${d440.cents}¢, at A4=442 -> ${d442.cents}¢ (flat, as it should be)`);

// The two naming tables the app toggles between, mirrored from index.html.
console.log('\n5. flat / sharp naming (the ♭/♯ button)');
const NAMES_SHARP = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
const NAMES_FLAT  = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B'];
const tableOf = (hz, table) => table[((Math.round(69 + 12 * Math.log2(hz / 440)) % 12) + 12) % 12];
ok(tableOf(233.08, NAMES_FLAT) === 'Bb' && tableOf(233.08, NAMES_SHARP) === 'A#',
   'Bb3 shown as Bb with flats, A# with sharps');
ok(tableOf(311.13, NAMES_FLAT) === 'Eb' && tableOf(311.13, NAMES_SHARP) === 'D#',
   'Eb4 shown as Eb with flats, D# with sharps');

console.log('\n' + (fails ? `RESULT: FAIL (${fails})` : 'RESULT: PASS'));
process.exit(fails ? 1 : 0);
