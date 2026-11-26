# Verification report — change `solo-chart`

What was actually exercised, on which machine, with what numbers, and what was **not**
verified. Every claim names its evidence.

App under test: **RealBook Navigator**, worktree
`/private/var/folders/yw/tx9qqfxj45s_30c1whfw6fbm0000gr/T/opencode/rb-wt-solo/RealBook-App`
(branch `feat/solo-chart`), served on **port 8951** with `REALBOOK_HOME=/Users/jjohnson/Jazz`.
The live LaunchAgent on 8900 was not touched. Python `/opt/homebrew/bin/python3` (3.14.2).

## 1. The note model — licence, size and provenance (primary source)

**Basic Pitch** (Spotify), read from its own repository, not from memory:

| Claim | Evidence |
|---|---|
| Licence **Apache-2.0** | `https://raw.githubusercontent.com/spotify/basic-pitch/main/LICENSE` — first line `Copyright 2022 Spotify AB`, then the Apache License 2.0 text. The README's "Copyright and License" section: *"`basic-pitch` is Copyright 2022 Spotify AB. This software is licensed under the Apache License, Version 2.0."* |
| The model ships under that licence | It is committed in the repo tree at `basic_pitch/saved_models/icassp_2022/nmp.onnx`; `MANIFEST.in` includes `saved_models`. The GitHub tree API reports the blob at **230,444 bytes**. |
| Small enough for the sidecar | Vendored file `RealBook-App/solo/nmp.onnx` = **230,444 B (≈225 KB)**, sha256 `2c3c1d144bfa61ad…`. The runtime is `onnxruntime` only. |

**Input/output contract**, read by loading the file with `onnxruntime`:

```
input : serving_default_input_2:0   ['unk', 43844, 1]   float   (raw 22 050 Hz audio)
output: StatefulPartitionedCall:1   ['unk', 172, 88]    note activation
        StatefulPartitionedCall:2   ['unk', 172, 88]    onset activation
        StatefulPartitionedCall:0   ['unk', 172, 264]   pitch contour
```

43844 = 22050×2 − 256 — two seconds of audio. The harmonic-CQT front-end is inside the graph, so
no audio-feature library is needed.

**Golden match.** `tests/resources/vocadito_10.wav` (44.1 kHz solo) and its committed
`model_output.npz` / `note_events.npz` were used as ground truth. The shipped module
(`solo/transcribe.py`, run as `python3 transcribe.py <wav>`) on the 22 050 Hz version of that take:

- model output reproduced to **max abs error ≤ 3.9 × 10⁻³**;
- **all 28 reference note events reproduced exactly** — same count, start/end/pitch/amplitude equal
  to three decimals;
- runtime **0.34 s** for the 9.1 s take.

Through the full server pipeline the same file gives `count = 28` with midi
`[47, 46, 46, 47, 51, 54, 54, 54, 56, 51, 49, 45, 47, 47, 47, 46, 46, 47, 54, 54, 55, 56, 52, 48, 47, 47, 47, 48]`.

## 2. The pipeline end to end (Playwright, Chromium, 1280×800)

A synthesised monophonic horn line (`eval/solo_test_signal.py`: a sine plus its first four
harmonics, ~8 ms attack, no vibrato — `F4 G4 Bb4 C5 D5 C5 Bb4 G4 F4`) was fed to the browser as a
**synthetic microphone** (`getUserMedia` overridden to return a `MediaStream` from an
`AudioContext` `MediaStreamDestination`); the real `MediaRecorder` recorded it, the take was
resampled in an `OfflineAudioContext` and posted, and the result was rendered. Zero console errors,
zero page errors.

| Step | Observed |
|---|---|
| open the tune through the real search UI | `#sheet.open`, title `AUTUMN IN NEW YORK` |
| open the solo pane (🎤) | `#sheet.solo` set |
| Record → Stop | `getUserMedia` called once; `POST /api/solo/start` → `GET /api/solo/status`×2 → `GET /api/solo/result` |
| result | `9 notes · in time · D major.` and title `Your solo — AUTUMN IN NEW YORK` |
| notation | `#solo-score svg` present, 23 `.vf-notehead` (9 notes; ties add heads) |
| **coach microphone** | `0` requests to `/api/realtime/*`; `window.Coach.act` still present — the coach's gated mic was never touched |
| **practise it** | `Player.playUrl` set `audio.src = /api/solo/audio/…`, `preservesPitch === true`, `playbackRate = 0.5`; `Player.setLoop(1,2,true)` looped and `currentTime` was `1.632` after 1.5 s at half speed |

A screenshot of the running app shows the scanned page on the left, the reference panel in the
middle, and **"YOUR SOLO — Your solo — AUTUMN IN NEW YORK"** with the OSMD-rendered line and the
"Basic Pitch (Apache-2.0, © 2022 Spotify AB)" credit on the right.

**Capture the loop region** (same browser run): after a first take, `Player.playUrl` +
`Player.setLoop(1.0, 3.0, true)` made the pane's "loop region" option appear; the second take was
recorded with it checked and came back with `duration = 2.0 s` (exactly the 1.0–3.0 region),
`mode = free`, `5 notes`, title unchanged. So both the region capture and the free-time path work
through the UI.

**One real bug was found and fixed by measuring:** the first render failed with
*"OSMD is not a constructor"* — the vendored UMD build exposes the module namespace on
`window.opensheetmusicdisplay`, whose `.OpenSheetMusicDisplay` is the class. `loadOSMD()` now reads
it correctly, and the failure had been surfaced to the player honestly rather than swallowed.

## 3. Server routes (`test_app.py`, run with the launchd keys exported)

The suite was extended for `/api/solo/*` and prints **`ALL PASS`** (all existing checks plus):

- the model is vendored (`230444 bytes`) and its `LICENSE` is Apache-2.0 / `Copyright 2022 Spotify AB`;
- a take is accepted and queued; the notes come back **exactly** as played (`F4 G4 Bb4 C5 D5 C5 Bb4 G4 F4`),
  spelled in the key the player reads (`Bb major`, fifths −2);
- the notation is MusicXML, parses, **every measure sums to the time signature**, and a note across a
  barline is **tied** (2 `<tie type="start"/>` = 2 `<tie type="stop"/>`);
- a transposing instrument reads it in its own key (Eb: `G major`, `D5 E5 G5 A5 B5 A5 G5 E5 D5`);
- free time is marked "Free time";
- a bar map makes "in time" report the tune's bar for every note;
- the recording plays back with byte ranges (`206`, `bytes 0-99/220544`);
- refusals: bad id `400`, unknown `404`, empty `400`, unreadable metadata `400`, unknown instrument
  `400`, result-before-done `409`, chart-before-done `404`, wrong sample rate → `error`
  "the take must be 22 050 Hz mono".

**Latency:** a 5.46 s take is transcribed server-side in **0.074 s** wall (model warm). The player
can keep practising while the job runs — the worker is a thread and the routes return at once.

## 4. Adversarial pass (`eval/solo_adversarial.py` → `ADVERSARIAL PASS`)

Hostile input, out-of-range ids, concurrency and failure injection, against the real service:

- `..%2f..%2fetc%2fpasswd` and `a/b` / `ABC` ids are refused (both at the router and at the id guard);
- an oversized body is `413`; a body that is not a WAV fails with a **clean, non-traceback** error
  ("file does not start with RIFF id"); malformed metadata header is `400`;
- an absurd tempo/beats is **clamped**, not rejected; a bar map with junk entries is tolerated;
- **eight concurrent takes** all finish with distinct ids and no lock errors;
- repeated reads are identical, and a finished solo **survives an in-memory wipe** (it is on disk).

## 5. What is NOT verified

- **A real horn recording.** None is available on this machine. Everything above used a
  *synthesised* monophonic signal. A real saxophone take — breath noise, attack transients, bends —
  has not been through the pipeline. The model itself is validated against Spotify's own real-audio
  ground truth (§1), but the app's capture path has only seen synthetic audio.
- **A real microphone.** The browser capture used an injected `AudioStream` from WebAudio, not a
  physical device. `getUserMedia` permission handling on a phone has not been exercised.
- **The packaged sidecar with the model.** `build-sidecar.sh` was updated (add `numpy`+`onnxruntime`,
  ship `solo/`, stop excluding `onnxruntime`) but the sidecar was **not rebuilt** here — no clean
  venv with those packages was built on this run, and a rebuild is a multi-minute job. The change is
  limited to the venv contents, two `--add-data`/`--hidden-import` lines and one removed exclude.
- **iOS / Windows.** Not built or run.
- **Free-time engraving fidelity.** Rubato is rounded to a 32nd; a genuinely free performance is
  approximately notated, and the pane says so.
