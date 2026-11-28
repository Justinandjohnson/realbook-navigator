# Verification report — change `instrument-aware-coach`

## 1. Platform

macOS on Apple silicon, `/opt/homebrew/bin/python3`, the live launch agent
`com.jjohnson.realbook` on port 8900 with `REALBOOK_HOME=/Users/jjohnson/Jazz`.
Nothing was verified on Windows or Linux, and no check was driven through the
installed `.app` bundle's window.

## 2. What this change is

A new player opens **Coach**, names their actual instrument, and starts a guided
lesson; a returning player resumes a saved step. The checkpoint lives in the app
data root, one per physical instrument, not in browser storage. Guided drills
listen through one microphone stream, show the written note for the selected
horn, credit a target only for a fresh stable detection near its beat, and store
the recording together with those observations under one take id.

## 3. What was proved

| Check | Result |
| --- | --- |
| `py_compile` on `server.py`, `learner.py`, `audition.py`, `tools/catalog.py`, `test_app.py` | OK |
| `git diff --check` | clean |
| `test_app.py` on the final tree | **ALL PASS**, 0 lines beginning `FAIL` |
| `eval/coach_learner_persistence.py` | checkpoints persist across app processes and stay independent per instrument |
| `eval/coach_chart_replay.py` | concert *Blue Bossa* resolves to the E♭ source page 56; the colliding page-64 record is rejected |
| `eval/live_practice_persistence.py` | recorded audio, live measurements and transcription reopen together |
| `eval/live_practice_browser.js` against an isolated instance on port 8961 | "Synthetic browser integration: live cue, held-note rejection, exact upload and stop passed." |
| `openspec validate --strict`, every change | valid |
| `/api/coach/learner` on the live server | 200, keys `active_instrument`, `instruments`, `checkpoint` |
| `/api/coach/tools` on the live server | 59 (58 + `save_lesson_checkpoint`) |
| Browser, Coach tab, 1280×800 | hub renders, 11 instruments, `alto_sax` persists server-side and Start lesson / Save checkpoint appear, `errs: []` |
| Browser, voice dock | one tap opens the microphone and it stays open; a second tap sends the turn; `errs: []` |

The synthetic browser run used Chromium's fake input and controlled pitch
callbacks. It is labelled synthetic everywhere it appears.

## 4. What was NOT verified

- **Real microphone capture and speaker playback.** No human played an
  instrument into the app during this verification. The microphone path is
  proved by synthetic input and by the persistence test, not by a horn.
- **A fresh Realtime lesson review of a saved take.** Three `gpt-realtime`
  lessons ran earlier in the change (two passed, one partial); no new one was
  driven here, and no transcript was re-read for it.
- **Exact printed bars.** The machine harmony comes from the E♭ edition and
  carries no bar boundaries, so a claim about the printed first four bars of a
  concert edition is not supported by evidence yet. This is why task 5 stays
  open.
- **Hardware timing.** Whether rapid notes, very soft playing, or backing-track
  bleed produce false confidence was not measured.
- **The packaged app.** `/Applications/RealBook Navigator.app` is rebuilt by the
  release script, but its native window and microphone permission were not
  driven by hand.

## 5. How to run the checks

```sh
cd /Users/jjohnson/Jazz/RealBook-App
/opt/homebrew/bin/python3 eval/coach_learner_persistence.py
/opt/homebrew/bin/python3 eval/coach_chart_replay.py
/opt/homebrew/bin/python3 eval/live_practice_persistence.py
# isolated instance, then:
node eval/live_practice_browser.js http://127.0.0.1:PORT/
```

`test_app.py` needs `REALBOOK_HOME`, `OPENAI_API_KEY` and `OPENROUTER_API_KEY`
exported from the launch-agent plist. Those are live secrets: export them into
the process, never print them, never copy one into a file or a commit.
