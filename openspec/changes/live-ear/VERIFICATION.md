# Verification

## What was measured, and how

The ear was tested with real audio through the real device path, not with a stub:
Chromium was launched with `--use-file-for-fake-audio-capture` and a synthesised
WAV (concert Bb3, C4, D4, Eb4 — 450 ms each, 250 ms apart) and the page's own
`window.Ear` was started.

- one phrase, four notes: `G4 A4 B4 C5`, 2 566 ms, with `setInstrument(-9)` —
  the written key of an alto.
- one device with two consumers: `Ear.start()` + `Tuner.start()` →
  `Mic.using = "ear,tuner"`, one live track. `Tuner.stop()` → `"ear"`, track
  still `live`, ear still running. `Ear.stop()` → `""`.
- the drill and the ear on the same stream: `MediaRecorder` recorded 46 728
  bytes while the ear still emitted a phrase, and the device stayed `live` after
  the drill released its hold.
- the page, at 390×844: `selects 0`, `inputs 0`, `chips 12`, one dock row,
  `#vrec` hidden, `backdrop-filter: blur(30px) saturate(1.8)` on the card, last
  card bottom 692 px against a dock top of 750 px.
- no page errors in any of those runs.

## What was NOT proved

- **The live model answering a `HEARD` line.** Sending a phrase to OpenAI costs
  a real session and needs a real key and a player; the message path is the
  existing `requestText` that the lesson button already uses, and the text
  format is asserted by the suite, but "the coach replies sensibly to a phrase"
  has not been observed end to end.
- **A real saxophone.** Every pitch test used synthesised tones with clean
  harmonics. Attack transients, key clicks, growl, slap tongue and breath noise
  have not been tried, so the clarity and RMS thresholds may still be tuned too
  loose or too tight for a horn in a room.
- **Two notes close in pitch on a legato line.** The segmenter needs 50 cents of
  separation or a clarity dip to split; a slurred semitone has not been tested.
- **Barge-in while playing.** The gate closes the outgoing track while a phrase
  sounds, so talking and playing at the same time is deliberately not sent. What
  happens if the player plays *while* asking a question has not been tried.
- **Long listening sessions.** Nothing has run for more than a few minutes, so
  drift between the ear's clock and the session's turn timing is unmeasured.
- **Light-mode contrast on the chosen chip.** It was checked by eye after the
  fix, not by a contrast measurement.

## Known limits by design

- The phrase policy is deliberately conservative: 2.5 s between comments on a
  phrase with a missed target, 15 s on a clean one. A player who wants an answer
  sooner can just ask.
- `TARGETS` counts target *pitches* heard in the phrase — it never claims
  timing. The drill's own per-beat credit remains the only timed judgement.
- Only take files named `<16 hex>.json`/`.wav` are ever pruned or parsed; nothing
  else in `solo_takes/` is touched.

## Still open from earlier passes

- **Notarisation**: the bundle is ad-hoc signed; another Mac's Gatekeeper will
  refuse it. Needs a Developer ID certificate and `notarytool`.
- **Fresh-clone test run**: the suite needs the gitignored book corpus and
  `Library/library.db`.
