# Verification report — change `chord-listen`

## 1. Platform

- macOS on Apple silicon, `aarch64-apple-darwin`. Python is `/opt/homebrew/bin/python3` (`/usr/local/bin/python3` is broken on this machine). Nothing here was run on Windows or Linux.
- The recogniser is pure `numpy`; there is no third-party model, no weight file and no PyTorch. The live app is the LaunchAgent `com.jjohnson.realbook` on port **8900** with `REALBOOK_HOME=/Users/jjohnson/Jazz`.
- Server-side proofs ran against a spare instance started as `PORT=8967 REALBOOK_HOME=/Users/jjohnson/Jazz nohup /opt/homebrew/bin/python3 server.py` and stopped by PID (never `pkill -f server.py`, which would kill the live launch agent).

## 2. What the change is

Getting the changes out of a recording. It is the one part of P7 with nothing permissive to ship: the strong public chord models are walled (SLASH has no public code or weights; MERT and MuQ weights are CC BY-NC-4.0), so this is the project's own recogniser — a Hanning STFT with a median-filter harmonic/percussive split, a log-frequency chromagram plus a bass-range chromagram for the root, 133 chord templates over eleven qualities and twelve roots plus a no-chord state, a Krumhansl key estimate and a Viterbi decode over the bars. A bar it cannot judge comes back unnamed rather than guessed, and the chart is written with the chart editor's own MusicXML writer so the existing editor is the fix loop.

## 3. What was proved, and how

| Proof | Result |
|---|---|
| `openspec validate chord-listen --strict` | **valid**, and printed before any `listen/` file existed |
| the recogniser on a synthesised fixture | **75 %** over 12 bars: `BLUES` (ii–V–I–IV in Bb) 3 of 4 bars with the key **Bb major**; `LONG` (8 chords) 6 of 8 with the key **F major**. Every miss is a quality confusion whose right chord is among the reported `candidates` (bar 4 `Eb^7` heard as `Dsus4`) |
| runtime | **0.23 s** for 8 s of audio (341 frames) and **0.46 s** for 16 s (686 frames), inside the existing background worker |
| routes over real HTTP (spare port 8967) | `LISTEN ROUTE PROOF: ALL PASS` — a 4-bar take heard as concert `['C-7','F7','BbMA7','Dsus4']` and printed in the E-flat written pitch `['A-7','D7','GMA7','Bsus4']` (+9 semitones), the key in both pitches, the MusicXML chart 1,439 b with 4 `<harmony>` elements, in the C part the written chords equal the heard chords, every refusal right, a 44 100 Hz take refused cleanly, three concurrent takes all finished with distinct job ids |
| adversarial (in-process `TestClient`) | `eval/listen_adversarial.py` → **`ADVERSARIAL PASS`**, 26 checks (silent take → `named == 0` with every symbol `None`; unreadable metadata 400; unknown instrument 400; empty 400; a corrupt body → a job reporting `state == error`, never a traceback; 44 100 Hz refused; bad id 400; unknown job 404 for status, result and chart; oversize 413 with `MAX_LISTEN` patched; two concurrent takes → two distinct jobs) |
| the pane, in a browser | 402×874 (`?v=li3`) and 1280×800 (`?v=li4`), **`errs: []` at both**: 40 search hits, the pane opens (`sheet open can-play listen` on the phone, `sheet open split can-play listen` at 563 px on the desktop), a take is submitted and heard (`key: A minor`, `named 1 / total 1`, `chords ['FMA7']`), the pane reads `Heard 1 of 1 bars.` / `Key: A minor` / one chord row, and the vendored OSMD draws the chart (svg 538 px) |
| the suite and every change | `test_app.py` → **`ALL PASS`**, 0 FAIL, with a new listen block; every change under `openspec/changes/` valid under `--strict` |

Two defects were found by running things rather than reading them: `_listen_run` needed a **local** `import numpy as np` (`server.py` imports numpy only inside functions, so the first run raised `name 'np' is not defined`), and the adversarial script's wrong-rate check read `note` where an errored job carries the reason in `error` — a harness bug, fixed.

## 4. What was NOT verified

- **No real recording was ever measured.** Every take here is synthesised — `eval/listen_fixtures.py` tones in the tests, and the 6 s `iso_test.wav` (a synthesised saw "horn" plus a bass sine, a piano-ish chord and drum clicks) in the browser pass. Accuracy on a real jazz mix with drums, reverb and a bass line is **UNMEASURED**, and that is the case that matters. The 75 % figure is on clean synthesised tones and must be quoted that way.
- **A drum-only take was not separately exercised** (the silent take and the corrupt take were; the drum-only case in the task list is unproven).
- **Only one page has a cached grid** (`rb1/40` = AUTUMN IN NEW YORK, 32 bars / 54 cells), so the grid path was proved against that one page; other pages and books were not measured end to end.
- **A first-time vision grid build inside a listen job was not timed** — the proof uses the cached grid.
- **The browser take read only one bar** (the energy envelope reported 1 bar for a 6 s synthesised take), so the multi-bar pane path is proved at the API level rather than through a long real take in the browser.
- **The chord spelling is OSMD's** where the chart is drawn (e.g. `Gm7`, `Bbmaj6`), confirmed by looking at the rendered chart, not unit-tested.
- **Not a load test**: two to three concurrent takes only, and macOS only.
- **The packaged proof is now DONE** (task 3.5): the 0.7.0 application was built and `/Applications/RealBook Navigator.app/Contents/MacOS/realbook-server`, run with `env -i PATH=/usr/bin:/bin`, answered `/api/listen/info` (`runtime: numpy`), heard a synthesised four-bar take (`state=done`, `named=4 of 4`, written-key chords, both-pitch key, MusicXML 1,384 b) — part of **`PACKAGED SMOKE: ALL PASS`**. What remains unproved is accuracy on a real recording, not presence in the frozen binary.

## 5. How to run the checks yourself

```sh
export REALBOOK_HOME=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:REALBOOK_HOME" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENAI_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENAI_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)
export OPENROUTER_API_KEY=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:OPENROUTER_API_KEY" ~/Library/LaunchAgents/com.jjohnson.realbook.plist)

cd /Users/jjohnson/Jazz/RealBook-App && /opt/homebrew/bin/python3 test_app.py
cd /Users/jjohnson/Jazz/RealBook-App && REALBOOK_HOME=/Users/jjohnson/Jazz /opt/homebrew/bin/python3 eval/listen_adversarial.py
cd /Users/jjohnson/Jazz && openspec validate chord-listen --strict
```

The three values are live secrets: export them into the process, never print them, never copy one into a file, a commit or a message.
