# Tasks

## 1. Find it on the running system

- [x] 1.1 Sweep every live GET route and record the answers that look wrong
  - Evidence: the sweep flagged `/api/fingering/Bb` -> 404 `no fingering for 'Bb'` while the chart draws `Bb3/Bb4/Bb5`, and the page's refusal claimed a range of "Bb3 up to F#6" when `/api/fingering` reports `high: F6`. A second probe of the editor showed a C# minor tune seeding as key `C`.
- [x] 1.2 Author this change and pass `openspec validate fingering-and-keys --strict`
  - Evidence: valid. Recorded honestly: the two fixes were made while sweeping (before this file existed), which is the sequence the `ear-and-map` change also recorded; the record is written now rather than pretending otherwise.

## 2. The fingering answer

- [x] 2.1 `Library/fingering.py` gains `octaves_for(note)` - the drawn spellings of a bare note's pitch class, in octave order, `[]` when the note already has an octave
  - Evidence: `octaves_for('Bb')` -> `['Bb3','Bb4','Bb5']`, `octaves_for('Eb')` -> `['Eb4','Eb5','Eb6']`, `octaves_for('Bb4')` -> `[]`, `octaves_for('Zz')` -> `[]`.
- [x] 2.2 `GET /api/fingering/{note}` names the octaves instead of a blanket refusal
  - Evidence: live `GET /api/fingering/Bb` -> 404 `{"detail":"'Bb' is drawn as Bb3, Bb4, Bb5 - a fingering depends on the octave, so say which one"}`; `Bb3`, `Bb4`, `Bb5`, `C4`, `F6` -> 200 `image/svg+xml` with **distinct** schematics (sha `9cc6228e…`, `f82af8ce…`, `18189545…`), which is why no octave is guessed.
- [x] 2.3 The page's `show_fingering` explains it in the player's words and reads the range from the chart
  - Evidence: browser `Coach.act('show_fingering',{note:'Bb'})` -> `{ok:false, error:'"Bb" - a saxophone fingering depends on the octave, and this chart draws it as Bb3, Bb4, Bb5. Say which one.'}`; `{note:'Bb4'}` -> `{ok:true, note:'Bb4', shown:true}`.

## 3. The editor's key

- [x] 3.1 Every key spelling the model accepts is offered, and the chart's own key is always present
  - Evidence: `KEYS` widened to `C, C#, Db, D, D#, Eb, E, F, F#, Gb, G, G#, Ab, A, A#, Bb, B`; `keyOpts` appends `chart.key` if absent. Browser: the select holds **17** options and includes `C#`.
- [x] 3.2 A tune's own written key survives the seed, with its mode
  - Evidence: AUTUMN LEAVES (rb1 page 41, Eb instrument) - `/api/changes` reports `written_key: "C# minor"`; the editor now reads key `C#`, minor ticked, 32 bars, 25 chords seeded (`F#-7, B7, EMAJ7, AMAJ7 …`); before the fix it read `C`, minor.

## 4. Prove it

- [x] 4.1 The suite and the probes still pass
  - Evidence: `test_app.py` -> `ALL PASS`, 0 FAIL, 58 coach tools (389 checks); all twenty `eval/` probes green (`PART MIDI PROBE: ALL PASS`, `GRID ALL PASS`, `ADVERSARIAL PASS` x4, `SMOKE + ADVERSARIAL: ALL PASS`, `INTEROP OK` 300/300).
- [x] 4.2 A browser pass at both sizes with no console errors
  - Evidence: 1280x800 and 402x874 - chart opens with every pane closed, editor seeds and is full width on the phone (447 of 446), opening the grid closes the editor, the map opens with 7 sections / 21 items; `errs: []`.
- [x] 4.3 `VERIFICATION.md` names the platform, the proofs and what was not verified
  - Evidence: written.
