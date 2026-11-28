# Tasks — `claude-remote`

Every task is done when its **evidence** line says what was measured against the running
system.

## 1. Server

- [x] 1.1 `remote.py`: a command hub with one queue per open page and one waiting slot per
      command. A router factory takes the coach's tool names as a callable, so `remote.py`
      imports nothing from `server`.
  - Evidence: `RealBook-App/remote.py`. `server.py` includes it with
    `make_router(lambda: [t["function"]["name"] for t in COACH_TOOLS])`.
- [x] 1.2 Refusals: unknown tool (400), args that are not an object (400), missing
      `X-RealBook-Remote` header (403), no page open (409), page never answers (504).
  - Evidence: `test_app.py` "remote: …" checks, all PASS. They drive a real uvicorn
    server on a free port, because an in-process test client may buffer a
    never-ending event stream.
- [x] 1.3 One controller: the visible page focused last receives each command.
  - Evidence: `test_app.py` "with two windows only the one used last acts" (a+1 b+0) and
    "focusing the other window moves control to it" (a+0 b+1).

## 2. Page

- [x] 2.1 The listener connects to `/api/remote/stream` with a random client id, reports
      focus and visibility, runs each command through `Coach.act`, and posts the answer.
      It reconnects with backoff (1 s up to 15 s).
  - Evidence: a headless Chromium run against the branch server (port 8911, real books)
    did all of the following through `/api/remote/command`: `open_tune` "Yes or No"
    (RB1 p412), `read_screen`, `get_changes`, `metronome` 120, `count_in` 1,
    `log_practice` (streak 1), `practice_log`, `what_to_play`, `go_tab`. No console
    errors came from the listener.
- [x] 2.2 A "Claude: <action>" notice for every action except `read_screen`.
  - Evidence: the same run read `#toast` = "Claude: what to play".

## 3. Not regressed

- [x] 3.1 The full `test_app.py` gives the same result as `master` (v0.3.0) apart from
      the new checks.
  - Evidence: on the same Linux test machine, `master` gave 274 PASS / 6 FAIL and this
    branch gave 284 PASS / the same 6 FAIL. The 6 are the page-of-music reader, which
    needs the Mac's notation model. They are environment-only, not caused by this
    change.
  - Re-based onto v0.6.0 and re-run in a cloud workspace without the book PDFs. The
    failures are exactly master's own (50, all book-data checks), and every new check
    passes (254 PASS).
- [x] 3.2 Run `test_app.py` on the Mac (Python 3.14, LaunchAgent environment) and expect
      ALL PASS.
  - Evidence: run on 2026-11-27 against the live LaunchAgent environment (REALBOOK_HOME,
    OPENAI_API_KEY and OPENROUTER_API_KEY exported from the plist). `test_app.py` printed
    `ALL PASS` with 0 lines beginning `FAIL`, and `the tool list and the page's actions
    agree in count  57 tools`.

## 4. Drills: the app teaches by itself

- [x] 4.1 `window.Drill`:
      - example notation (MusicXML into OpenSheetMusicDisplay) with "Hear it";
      - the mic opened before the count-in;
      - exactly N bars recorded and transcribed through `/api/solo/start`;
      - grading by targets, `end_on`, `only` and `min_notes`;
      - the take drawn with a tick or cross per check;
      - hands-free repeats and lessons.
  - Evidence (v0.6.0): headless Chromium with a synthetic sax fed in as the microphone,
    using the drill "E on B7sus4, then D# on BMaj7" at 80 bpm.
    - Correct take: passed 2 of 2 tries ("E5 at bar 1, beat 1.0", "D#5 at bar 2, beat 1.3").
    - Take that stays on E: failed, with "heard E5 there".
    - No page errors. `/api/drill/log` recorded both.
- [x] 4.2 Coach actions `run_drill`, `run_lesson`, `drill_status`, `stop_drill` and
      `last_take` (57 tools). The voice coach is told to use drills.
- [x] 4.3 `drills.py`: `POST/GET /api/drill/log`, checked by `test_app.py` "drills: …".
- [ ] 4.4 On the Mac: merge, restart the LaunchAgent, run `test_app.py` (expect ALL PASS),
      then run one drill with the real microphone.
  - Evidence: the merge, the LaunchAgent restart and `test_app.py` ALL PASS are done (see
    3.2), and the drill routes are covered by `test_app.py`'s drill block. The one drill
    with a REAL microphone has NOT been run: it needs a person and a mic, which this
    environment does not have. That single step is what keeps this task open.
