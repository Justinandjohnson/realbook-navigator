# Design

## One microphone, three consumers

`getUserMedia` is called in exactly one place after this change: `window.Mic`.

```js
window.Mic = {
  hold(reason)   // -> stream, opens the device on the first hold
  release()      // refcount down; the device closes after a 20 s grace
  stream()       // the live stream or null
  using()        // which reasons currently hold it
}
```

Constraints are always the music set — `echoCancellation: false`,
`noiseSuppression: false`, `autoGainControl: false` — because a saxophone
through noise suppression is not a saxophone. The coach's old all-true
constraints were a mistake on a music app; the half-duplex valve below is what
keeps the coach from hearing itself, not the browser's echo canceller.

Consumers: the voice session (`hold('voice')`), the tuner (`hold('tuner')`),
the drill recorder (`hold('drill')`), and the ear (`hold('ear')`). Two
`MediaStreamAudioSourceNode`s may read one `MediaStream`, so the ear and the
voice session can both listen without a second device.

## The ear: notes, then phrases

`window.Ear` runs one AnalysisContext and one RAF loop on the shared stream,
with its own `PitchDetector` (fft 2048). It does not use `Tuner.monitor`,
because the tuner holds a note for display (`HOLD_MS = 450`) and the ear needs
the raw decision.

A note starts after three consecutive frames agree within 50 cents and the
clarity is at or above 0.90. It ends on clarity below 0.82 for 60 ms, on a pitch
change of more than 50 cents, or on RMS below the noise floor for 80 ms. The
note carries midi, start, end and the mean clarity.

A **phrase** closes when no note has been sounding for 450 ms. It carries the
notes, the duration, and the written-key spelling (offset from the learner's
instrument), so what the coach reads matches the page the player is looking at.

## What the coach is told

A phrase becomes one short text item, not audio:

```
HEARD 2.4s alto written: Bb4:0.50 C5:0.25 D5:0.25 Eb5:1.00
TARGETS 4/5 in the phrase; missed G4 at bar 9 beat 1
```

Sent through the existing `conversation.item.create` path, then a
`response.create`. Nothing else about the transport changes.

A policy gate decides whether a phrase is worth a turn at all, and it lives in
the front end so it is deterministic:

- fewer than 2 notes, or shorter than 250 ms: never
- a phrase with misses: at most one turn every 2.5 s
- a clean phrase: at most one turn every 15 s
- never while a phrase is still sounding
- while the coach is speaking: keep only the newest phrase and send it when the
  reply finishes

## Half duplex

Two rules, one function:

```js
setTalkGate(open)  // sender.track.enabled = open
```

Closed while `Ear.playing` is true and while `speaking` is true. Open otherwise,
so a spoken question goes straight through. This is what makes a single session
safe: the coach hears speech, never the horn, never itself.

Because the gate is on the track and not on the session, closing it does not
disturb the VAD's state and does not leave the session thinking the player went
silent mid-sentence — the browser simply sends silence.

## Drill coexistence

`setPracticeCapture(true)` used to do three things: mute playback, unlock
listening and clear the buffer. It now does one: `setTalkGate(false)` and keep
the session. The drill keeps its own recorder and its own grading; the ear runs
in parallel and supplies the target comparison through `Ear.setContext()`.

## Surface

- Dock: one row while idle — `Listen` and `Read page`. `Record` joins it only
  when `body.practicing`. `.wrap` reserves the measured dock height (132 px)
  instead of 96 px, so nothing sits underneath it.
- Coach card: level is a chip row of the five levels; the practice step is a
  chip row drawn from `level.skills[].name`, with the current step marked. No
  `<select>`, no text input, nothing to type.
- Material: `--blur: blur(28px) saturate(180%)` applied to `.glass`, `.hit`,
  `.learner`, `.topbar` and `.vdock`, with `@supports` so a browser without
  `backdrop-filter` keeps the opaque gradient it has today.

## What is deliberately not in this release

- No server-side phrase analysis. Pitch happens in the browser, where the audio
  already is; sending raw audio for every phrase would pay twice.
- No new coach tool. The phrase arrives as a message, and the tool budget is at
  51 987 of 52 000 — a new tool would have to be paid for by deleting a real
  capability. The instructions describe the `HEARD` format instead.
