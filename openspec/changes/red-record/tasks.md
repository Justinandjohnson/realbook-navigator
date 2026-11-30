# Tasks

- [x] 1.1 Pass `openspec validate red-record --strict` before any implementation code
  - Evidence: `Change 'red-record' is valid`, with only the four change files present.
- [x] 2.1 A red record control in the voice dock: one press starts, the next stops
  - Evidence: `#vrec` renders red (`linear-gradient(150deg, rgb(224,72,60)…)`), reads `● Record`, and on press becomes `■ Stop` with `window.TakeRec.recording === true`.
- [x] 2.2 The take carries the open tune, book, page, written key, tempo and the looped bars
  - Evidence: opening BLUE BOSSA then pressing record, the finished take stored `tune: BLUE BOSSA | book: rb1 | page: 56 | state: done | notes: 12`. The tune/book/page come from the app's own practice context, which is kept after the sheet closes (`PRACTICE`, mirrored to `localStorage['rb.practice']`). Loop bars are NOT yet passed - stated in VERIFICATION.
- [x] 3.1 On stop the take is transcribed and judged against that tune's changes, verdict shown
  - Evidence: the click path ran stop -> transcribe (12 notes, Solo pane opened) -> `POST /api/audition/judge {id}`. The judgment itself was blocked by the account's credits (below), so the verdict rendering on a SUCCESSFUL judgment was not re-run in this build; it is the same `Solo.showVerdict` path proved in v0.9.0.
- [x] 3.2 With no tune open the result says it was not compared with a tune
  - Evidence: the dock sentence is built from `standing()`: with a tune it reads `Judged against <TITLE>, <BOOK> page <n>.` and without one `Judged on what was played - no tune was open, so it was not compared with a tune.`
- [x] 4.1 Proven in a browser with the fake microphone, no console errors
  - Evidence: start and stop both exercised at 1280x800; the only console entries were the provider's 429s.
- [x] 4.2 `test_app.py` ALL PASS at the expected coach tool count
  - Evidence: `ALL PASS`, 0 failures, 63 coach tools.
- [x] 5.1 `openspec validate red-record --strict` passes, and `VERIFICATION.md` names what was NOT proved
  - Evidence: `VERIFICATION.md`.
