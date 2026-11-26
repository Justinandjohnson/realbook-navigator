# Proposal

## Why

The app can already hear a single horn and turn it into notation (`solo-chart`,
`solo-on-chart`, `solo-loop-align`) and already prints, edits and exports that
chart as MIDI. What it cannot do is get one instrument out of a recording that
has a whole band in it — the player's own take over a backing track, or a
recorded solo they want to study. There is no isolation step, so the transcriber
is fed a mix and hears everything at once.

The P7 licence analysis left stem separation as the one job that looked like it
cost PyTorch in the bundle. That is now disproved at the primary source:
HT-Demucs is MIT and ships as an ONNX graph that runs in `onnxruntime` + numpy
with no PyTorch at inference (`StemSplitio/htdemucs-6s-onnx`, model card read
2026-11-26: `license: mit`, "This repo is MIT-licensed, matching the original
HT-Demucs", `htdemucs_6s_fp16weights.onnx` 136 MB, six stems, a pure-numpy
`infer.py`). That is the same ONNX-plus-numpy shape as Basic Pitch, which the app
already ships — so separation adds a weight file, not a new runtime.

So the missing piece is a front end: isolate, clean up, then hand the cleaned
take to the pipeline that already exists.

## What Changes

- A new `RealBook-App/isolate/` package: HT-Demucs 6-stem inference on
  `onnxruntime` + numpy (no PyTorch, no torchaudio, no third-party
  source-separation package), and our own enhancement DSP — a high-pass, a
  spectral-gate denoise, a harmonic mask built from the app's own Basic Pitch
  note detection, and a loudness normalisation — so an isolated line is as clear
  as it can be made.
- The model (`htdemucs_6s_fp16weights.onnx`, 136 MB, MIT) is fetched once by a
  documented script into a gitignored folder and bundled by `build-sidecar.sh`;
  the app never downloads at runtime.
- New routes mirroring the solo set: `POST /api/isolate/start` (the recording as
  the raw body plus an `X-Isolate-Meta` header naming the stem or "the horn"), a
  background job, `GET /api/isolate/status|result`, and
  `GET /api/isolate/audio/{id}/{stem}` for a separated stem.
- An **Isolate** pane: choose a recording, choose a stem (or *The horn —
  everything but the band*), enhance, and **Transcribe this** — which hands the
  cleaned WAV to the EXISTING `POST /api/solo/start`, so the notation, the
  MusicXML render and the in-place editor are the ones that already ship.
- Honest naming throughout: there is no saxophone stem, the app says which stem
  it took, an enhancement that cannot help says so, and a bar or note it cannot
  read is left out rather than invented.

## Capabilities

### New Capabilities

- `stem-isolation`: an instrument is separated from a mixed recording by our own
  ONNX inference and enhanced, then fed to the existing solo transcriber so the
  result is notation and MIDI the player can see and change.

### Modified Capabilities

None — this adds a new capability and reuses `solo-chart` / `solo-on-chart`
unchanged.

## Impact

- New: `RealBook-App/isolate/` (`__init__.py`, `demucs_onnx.py`, `enhance.py`,
  `README.md`), a model-fetch script, and this change's artifacts.
- Modified: `RealBook-App/server.py` (the `/api/isolate/*` routes),
  `RealBook-App/static/index.html` (the Isolate pane),
  `RealBook-App/test_app.py`, `RealBook-App/eval/isolate_adversarial.py`,
  `RealBook-App/src-tauri/scripts/build-sidecar.sh` (a hidden import and the
  model in `--add-data`), and `.gitignore` (the fetched model).
- Dependencies: `onnxruntime` and `numpy` only, both already in the sidecar for
  the solo transcriber — no PyTorch, no new runtime. The recordable cost is the
  model file: the app grows by about 136 MB.
- Not touched: the Player, the band engine, the songbook store, the chart
  editor's own commands, and `Library/harmony_ai/`.
