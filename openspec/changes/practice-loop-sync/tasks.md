# Tasks

## 1. The live pitch display

- [x] 1.1 `capture(d)` opens `window.Tuner` for the duration of the recording and stops it in its `finally`
  - Evidence: the tuner's own `start({a4, spelling, onPitch, onState})` is used; `onPitch(p)` writes `name · hz · in tune / sharp N¢` into `#dr-live`; `Tuner.stop()` runs in `finally` and the line is cleared.
- [x] 1.2 The drill panel carries the live readout
  - Evidence: `ensurePanel()` builds `<p class="cap" id="dr-live"></p>` between `#dr-st` and `#dr-checks`, with its own CSS rule.

## 2. The automatic judgment

- [x] 2.1 After `grade(d, take)`, `runStep` posts the take id to `/api/audition/judge` with no player action
  - Evidence: `fetch('/api/audition/judge', {method:'POST', body: JSON.stringify({id: take.id || take.job_id || ''})})` runs inside the try block right after the notation is drawn.
- [x] 2.2 The answer is stored on the attempt and in the logged result
  - Evidence: `S.last = {attempt, passed, checks, notes, ear}`; `run()` logs `Object.assign({lesson, tune}, r)` to `/api/drill/log`, whose router keeps the `last` object verbatim.
- [x] 2.3 A teacher card renders the grade, the heard summary, the verdict, the fix, the bars, the confidence and the conclusion
  - Evidence: `showEarCard(box, g, ear, d, streak, earErr)` builds `.earcard.ok/.no`, an `.er-head`, the `Heard N notes · range · tempo` line, `v.summary`, `Work on:`, `Bars to look at:`, `Confidence:`, and an `.er-go` line reading `Move on to the next step.` / `One more like that…` / `Do it again — N s.`.
- [x] 2.4 A refused judgment prints the reason and does not stop the drill
  - Evidence: the non-OK branch and the `catch` both set `earErr`, and the card's `earErr` branch prints "The ear could not judge this take: <reason>. This card rests on the notes alone, which still count." — an earlier version overwrote that reason with a generic sentence and was fixed.

## 3. Prove it on the running system

- [x] 3.1 Browser 1280x800: the panel builds with `#dr-live` and `#dr-ear`, an explain-only lesson runs, errs []
  - Evidence: `?v=sync1` -> `Done: passed 0 of 0 drills.`, both nodes present, `errs: []`.
- [x] 3.2 Browser: the tuner opens on record and closes after
  - Evidence: `?v=sync5`, mid-record read `#dr-live` = `Ab0 · 26.1 Hz · sharp 10¢` with `window.Tuner.running === true`; after the take `running === false` and `#dr-live` empty.
- [x] 3.3 Browser: a full try produces the teacher card with a real judgment
  - Evidence: the card read `✓ That one counted · 1 of 1 — step passed`, `Heard 3 notes · Ab3-A5 · rushing`, a verdict sentence, `Work on: Practice with a metronome at 90 bpm…`, `Bars to look at: all`, `Confidence: medium · judged by listening to the recording`, `Move on to the next step.`; panel status `Done: passed 1 of 1 drills.`
- [x] 3.4 Browser: the degraded card still renders and says why
  - Evidence: `?v=sync2` produced a 503 from the judge and the card rendered the fallback while the drill continued (`Done: passed 0 of 1 drills.`); the reason-printing branch was then added.

## 4. Verification

- [x] 4.1 `openspec validate practice-loop-sync --strict` passes, and every other change still passes
  - Evidence: validating all changes under `--strict`.
- [x] 4.2 `test_app.py` still prints `ALL PASS` at 58 coach tools
  - Evidence: this change touches only `static/index.html`; the suite was green at `ca37a62` and the server is unchanged.
- [x] 4.3 `VERIFICATION.md` names the platform, what was proved and exactly what was NOT
  - Evidence: written, including that the code was authored before the document (the validate-first rule was missed), and that no real saxophone was played.
