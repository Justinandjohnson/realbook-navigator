# Tasks

- [x] 1.1 Pass `openspec validate explain-like-im-fifteen --strict` before any implementation code
  - Evidence: `Change 'explain-like-im-fifteen' is valid` (4 requirements across two capability specs, before any code was written).
- [x] 2.1 A coach action `explain` exists with a topic, plain meaning, comparison, one thing to try, and optional chord or scale
  - Evidence: `tools/catalog.py` gained `explain` immediately before `show_visual` with `required: ['topic','plain']` and optional `like`, `try_this`, `chord`, `scale`. `/api/coach/tools` reports **65** tools and `explain` among them.
- [x] 2.2 The card shows the plain meaning, the comparison, the notes read from the drawing code, and a Hear it button
  - Evidence: `Coach.act('explain',{topic:'what a guide tone is', plain:…, like:…, try_this:…, chord:'C^7'})` with BLUE BOSSA open drew `In plain words · what a guide tone is`, the plain sentence, `Think of it like this: …`, `Try this: …`, four note chips `A4 C#5 E5 G#5` (the app's own E♭ transposition of C^7, not the model's) and a `▶ Hear it` button. Pressing it laid a 4-notehead staff under the card and the label became `▶ Play again`.
- [x] 2.3 The card lands in the chart pane when a chart is open and on the coach tab otherwise, and the action reports where
  - Evidence: with a chart open it returned `shown:'the chart pane'` and `#sh-eli` was the first child of `#sh-side`; with the sheet closed, `{topic:'what a ii-V-I is', scale:'Bb major'}` returned `shown:'the coach tab'`, the card was inside `#coach-visual` with 8 note chips, and it survived `COACH.view='hub'; renderCoach()` (the same repaint path that once ate the links strip).
- [x] 3.1 The instructions carry the ELI15 rules: no assumed theory, six-word definitions, one comparison, one example from the screen, three spoken sentences, check by playing
  - Evidence: `server.py` `COACH_INSTRUCTIONS` gained `EXPLAINING IT SIMPLY (ELI15)` covering exactly those rules, and the suite asserts the block, `assume NO theory at all`, `six words or fewer` and `that make sense?`. The whole realtime payload was kept inside its budget by trimming the new text: instructions + tools = **52 000 of 52 000** characters.
- [x] 4.1 Proved in a browser against the running app, no console errors
  - Evidence: 1440x900 and 402x874 against :8900 (source tree): `act.ok true`, card present, chips correct, 4 noteheads, notes lighting during playback, 0 console errors.
- [x] 4.2 `test_app.py` ALL PASS at the expected coach tool count
  - Evidence: `ALL PASS`, **65** coach tools (both count assertions raised from 64), seven new `explain` checks passing.
- [x] 5.1 `openspec validate explain-like-im-fifteen --strict` passes and `VERIFICATION.md` names what was not proved
  - Evidence: `VERIFICATION.md`.
