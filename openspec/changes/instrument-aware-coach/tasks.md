# Tasks

- [x] 1. Document app features, voice and lesson gaps.
- [x] 2. Implement durable instrument and checkpoint storage and open it through the Coach tab.
  - Evidence: `learner.py` + GET/PUT `/api/coach/learner` write `coach_learner.json` in the app data root atomically, one checkpoint per physical instrument. Live server returns 200 with `active_instrument`, `instruments`, `checkpoint`; the Coach tab renders the picker, 11 instruments, and Start lesson / Save checkpoint. `eval/coach_learner_persistence.py` reopens the store in a fresh process and shows independent state per instrument.
- [x] 3. Connect lesson turns and Realtime tools to learner context and update the teaching instructions.
  - Evidence: lesson requests carry the instrument and optional starting level; `save_lesson_checkpoint` is in the catalog (59 tools live) and the browser dispatcher; the metadata now distinguishes a machine read, a written key and verified printed bars.
- [x] 4. Verify API persistence, chart identity replay, Coach UI and fresh Realtime lessons.
  - Evidence: persistence and chart replay checks pass; the Coach UI was exercised at 1280×800 with `errs: []`; three fresh `gpt-realtime` lessons ran (two passed, one partial) as recorded in `RealBook-App/COACH.md`.
- [x] 6. Add live pitch and target feedback to the guided drill, keep it with the exact saved take, and exercise the capture and persistence boundaries.
  - Evidence: `livePractice` and `capture` share one microphone stream; the drill shows the written note for the selected instrument and credits only a fresh, stable, octave-specific detection near its beat. `eval/live_practice_persistence.py` proves the audio, the observations and the transcription reopen together, and `eval/live_practice_browser.js` against an isolated instance reported "live cue, held-note rejection, exact upload and stop passed".
- [ ] 5. Verify physical microphone capture and speaker playback, and establish reliable evidence for exact printed chart bars. See the acceptance results in `RealBook-App/COACH.md`.
  - Evidence so far: the microphone path is proved with synthetic input only. No player has played into the app during verification, and the machine harmony is read from the E♭ edition without bar boundaries, so a claim about the printed bars of a concert edition is still unsupported. Both parts of this task stay open until a real take is measured with `eval/real_sax_measure.py --take <id>` and the printed-bar question is answered from the selected edition.
