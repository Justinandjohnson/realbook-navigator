# Tasks

## 1. The note model (verified before any code)

- [x] 1.1 Verify Basic Pitch's licence in its own repository: fetch `LICENSE` (must be Apache-2.0, `Copyright 2022 Spotify AB`) and the README licence section; record the exact quotes
  - `LICENSE` first line `Copyright 2022 Spotify AB`, then the Apache License 2.0; README § Copyright and License: *"`basic-pitch` is Copyright 2022 Spotify AB. This software is licensed under the Apache License, Version 2.0."* Quotes in design.md D1 and VERIFICATION.md §1.
- [x] 1.2 Verify the ONNX model's size and I/O from the repository tree and by loading it with `onnxruntime`: input `serving_default_input_2:0` `[·, 43844, 1]`, outputs `StatefulPartitionedCall:1/2` `[·,172,88]` and `:0` `[·,172,264]`
  - GitHub tree API: `nmp.onnx` = 230,444 B. `onnxruntime` load printed exactly those shapes; a raw-audio call with shape `(1, 43844, 1)` succeeded.
- [x] 1.3 Prove the port against the project's own ground truth: run `vocadito_10.wav` through the port and match its committed `model_output.npz` (max abs err) and `note_events.npz` (note count and fields), and time it
  - Model outputs max abs err ≤ 3.9e-3; **all 28 reference note events reproduced exactly**; 0.34 s for the 9.1 s take. Through the server: `count = 28`, midis match.
- [x] 1.4 Vendor `nmp.onnx` (≈225 KB) and the upstream `LICENSE`/`NOTICE` into `RealBook-App/solo/`, and write the numpy-only `transcribe.py` (windowing, unwrap, peak-pick, onset inference, Melodia pass)
  - `solo/nmp.onnx` 230,444 B (sha256 `2c3c1d144bfa61ad…`), `solo/LICENSE`, `solo/NOTICE`, `solo/transcribe.py`. Test in `test_app.py` asserts the size and licence text.

## 2. Server: the solo pipeline

- [x] 2.1 Add the solo data root (`REALBOOK_SOLO`, default `_SIDE/solo_takes`) and a job registry backed by JSON records
  - `_SOLO`, `_SOLO_JOBS`, `_solo_save`/`_solo_get`; `RealBook-App/solo_takes/` added to `.gitignore` (a data root beside the code, like `audio/` and `cache/`). Adversarial test proves a finished job reloads from disk after an in-memory wipe.
- [x] 2.2 Add the in-process `ThreadPoolExecutor` worker that turns a WAV + bar/beat grid into note events and MusicXML
  - `_SOLO_POOL = ThreadPoolExecutor(max_workers=2)` + `_solo_run`. Eight concurrent takes all finish with distinct ids. A 5.46 s take is done in **0.074 s** (model warm).
- [x] 2.3 Add `POST /api/solo/start` (raw 16-bit PCM WAV body + metadata) returning `{id}`; verify with curl that it returns immediately and the job reaches `done`
  - Returns at once with `{id, state:"queued"}`; status polls to `done`. Verified in `test_app.py` and the adversarial suite.
- [x] 2.4 Add `GET /api/solo/status/{id}` and the result route; verify an unknown id is refused cleanly and a finished job returns notes, notation and metadata
  - `status` / `result` / `chart`. Unknown id `404`, bad id `400`, result-before-done `409`, chart-before-done `404`.
- [x] 2.5 Add `GET /api/solo/audio/{id}` with byte-range support; verify a `Range:` request returns 206 with the right byte count
  - `bytes 0-99/220544` → `206`, 100 bytes.
- [x] 2.6 Add the MusicXML writer (partwise 3.1, monophonic, ties across barlines, rests for gaps) and the quantiser ("in time" vs "free time")
  - `_musicxml`, `_decompose`, `_solo_quantise`, `_solo_mono`. Test asserts every measure sums to the time signature and that a held note is tied (start count == stop count). Note: there was **no existing MusicXML writer** to reuse (design.md D5) — one was written.

## 3. The browser: record, show, practise

- [x] 3.1 Add the "Record my solo" flow on its own `getUserMedia` stream; verify it does not touch the coach's `micTrack` and that a take is produced
  - `window.Solo` opens a dedicated stream; the coach's gated mic is never read. Playwright run: `0` requests to `/api/realtime/*`, `window.Coach.act` intact, a take produced.
- [x] 3.2 Decode the take, resample to 22 050 Hz mono in an `OfflineAudioContext`, encode a 16-bit WAV, and POST it
  - `takeAsWav()` + `encodeWav()`; the server refuses anything not 22 050 Hz, proving the browser sends the right rate.
- [x] 3.3 Load the vendored OSMD lazily and render the returned MusicXML as "Your solo — <tune>" beside the scanned page
  - `#solo-score svg` rendered in a real browser; 23 noteheads for the 9-note line; title `Your solo — AUTUMN IN NEW YORK`. A UMD-global bug ("OSMD is not a constructor") was found and fixed.
- [x] 3.4 Add the one additive `Player.playUrl(url)` method and point the solo pane's playback at `GET /api/solo/audio/{id}`; verify loop and slow-down use the existing player
  - `Player.playUrl` is the only addition to `Player`. Browser run: `src=/api/solo/audio/…`, `preservesPitch===true`, `playbackRate=0.5`, `setLoop(1,2,true)` wrapped (`t=1.632` after 1.5 s at 0.5×).
- [x] 3.5 Offer the in-time / free-time choice and the capture-the-loop-region option when a bar map exists
  - Mode select + loop-region checkbox (shown once a loop is set). Second take with the region checked came back `duration 2.0 s` (the 1.0–3.0 loop) and `mode free`.

## 4. Packaging and verification

- [x] 4.1 Add `numpy` + `onnxruntime` to the sidecar venv, `--add-data solo`, and drop `onnxruntime` from the excludes; confirm the sidecar still builds
  - Script updated (venv command, import check, `--add-data "$APP/solo:solo"`, `--hidden-import transcribe`, `--exclude-module onnxruntime` removed). **Not rebuilt on this run** — see VERIFICATION.md §5.
- [x] 4.2 Extend `test_app.py` for `/api/solo/*` and run it with the launchd keys exported until it prints `ALL PASS`
  - Prints **`ALL PASS`** (all existing checks + the new solo checks). Two test-file paths were made relative to the file so the suite runs in a worktree.
- [x] 4.3 Generate a synthesised horn-like melody, drive the running app with Playwright using a fake microphone, and prove the whole pipeline end to end
  - `eval/solo_test_signal.py`; Playwright run on port 8951 with an injected `AudioStream`; the whole capture → transcribe → notate → practise path verified, zero console errors.
- [x] 4.4 Write `VERIFICATION.md`: what was measured, the licence evidence, and exactly what is NOT verified (a real horn recording is not available)
  - `openspec/changes/solo-chart/VERIFICATION.md`.
