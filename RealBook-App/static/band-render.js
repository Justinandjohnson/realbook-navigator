// The band renderer, off the main thread.
//
// A whole arrangement is synthesised in a tight loop — for a 32-bar tune that is
// tens of seconds of audio produced in one go — and doing that on the main
// thread froze the page for about a second. Here it runs in a worker instead, so
// the interface keeps drawing while the band is being rendered.
//
// It is the same synthesis the page used to do inline: the vendored SpessaSynth
// build and the General User GS bank, a sequencer over the arrangement's MIDI,
// then a WAV. The only thing that changed is where the loop runs.
//
// Protocol: the page posts { id, midi, opts } with the MIDI as a transferred
// ArrayBuffer; this posts back { id, ok: true, wave } (the WAV as a transferred
// ArrayBuffer) or { id, ok: false, error }. There is no fallback path: if this
// cannot run, the render fails and the page says so.

import * as synth from '/static/vendor/spessasynth_core.min.js';

let bankP = null;

function loadBank(){
  if (!bankP){
    bankP = fetch('/static/vendor/GeneralUserGS.sf3').then(r => {
      if (!r.ok) throw new Error('the sound bank could not be loaded (HTTP ' + r.status + ')');
      return r.arrayBuffer();
    });
  }
  return bankP;
}

async function render(midiArrayBuffer, opts){
  opts = opts || {};
  const sampleRate = opts.sampleRate || 44100;
  const sf = await loadBank();
  const midi = synth.BasicMIDI.fromArrayBuffer(midiArrayBuffer);
  const bank = synth.SoundBankLoader.fromArrayBuffer(sf);
  const processor = new synth.SpessaSynthProcessor(sampleRate, { eventsEnabled: false });
  processor.soundBankManager.addSoundBank(bank, 'main');
  await processor.ready;
  try { processor.setSystemParameter('autoAllocateVoices', true); } catch (e) {}
  const seq = new synth.SpessaSynthSequencer(processor);
  seq.loadNewSongList([midi]);
  seq.play();
  const dur = Math.max(Number(opts.seconds) || 0, Number(midi.duration) || 0) + 1.5;
  const count = Math.ceil(sampleRate * dur);
  const left = new Float32Array(count), right = new Float32Array(count);
  const BS = 128;
  let filled = 0;
  while (filled < count){
    seq.processTick();
    const n = Math.min(BS, count - filled);
    processor.process(left, right, filled, n);
    filled += n;
  }
  return synth.audioToWav([left, right], sampleRate);
}

function bytesOf(wave){
  // the WAV as a stand-alone ArrayBuffer we can transfer
  if (wave instanceof ArrayBuffer) return wave;
  if (ArrayBuffer.isView(wave)) return wave.buffer.slice(wave.byteOffset, wave.byteOffset + wave.byteLength);
  return new Uint8Array(wave).buffer;
}

self.onmessage = async (e) => {
  const msg = e.data || {};
  const id = msg.id;
  try {
    const wave = await render(msg.midi, msg.opts);
    const buf = bytesOf(wave);
    self.postMessage({ id: id, ok: true, wave: buf }, [buf]);
  } catch (err) {
    self.postMessage({ id: id, ok: false, error: String((err && err.message) || err) });
  }
};
