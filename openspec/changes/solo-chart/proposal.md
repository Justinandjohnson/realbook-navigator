# Proposal

## Why

The app can now play a tune, loop it, slow it down and show the changes — but the thing a jazz
player actually does with a tune is **play a solo over it**, and the app forgets that solo the
moment the player stops. There is no way to keep it, hear it back, see what was played, or work on
it. This change adds a "Record my solo" capture and a background transcription that turns the
horn line into notation, so a solo becomes a document the player can practise from.

## What Changes

- **Record a solo.** A microphone capture in the browser, **separate from the coach's gated
  microphone** (the coach's `micTrack.enabled` gate is never touched). The player can record freely,
  or capture just the A→B loop region when a bar map exists.
- **Transcribe it in the background.** A worker **inside the existing server process** (a
  `ThreadPoolExecutor`), a job record, and a new route namespace — `POST /api/solo/start` and
  `GET /api/solo/status/{id}` — so the player keeps practising while the horn line is turned into
  notes.
- **One verified note model.** Monophonic pitch→notes is done by **Basic Pitch** (Spotify,
  Apache-2.0), its published **ONNX** model (225 KB) run on `onnxruntime` — small enough to ship
  inside the PyInstaller sidecar, and permissively licensed. No polyphonic pipeline, no second
  model, no fallback.
- **Quantise.** Snap the line to the tune's bar/beat grid when the player has one ("in time"), or
  keep the played rhythm with no bar snapping ("free time").
- **Notate.** Write MusicXML and render it with the already-vendored OSMD, shown as
  "Your solo — <tune>" beside the scanned page.
- **Practise it.** The **existing `Player`** plays the recorded solo back — A→B loop,
  pitch-preserving slow-down, transpose — with no second transport built.

## Capabilities

### New Capabilities
- `solo-chart`: recording a solo, transcribing it to notes in the background, quantising it to the
  tune's grid, notating it as MusicXML rendered by OSMD, and practising it through the existing
  player.

### Modified Capabilities
None. Every existing route keeps its behaviour; the coach microphone, the realtime coach, `Player`,
`Anno`, `Metro`, `Tuner` and `Practice` are not modified.

## Impact

- `RealBook-App/server.py` — a new "solo" section: the job registry and `ThreadPoolExecutor`, the
  `/api/solo/*` routes, a MusicXML writer, and the quantiser. Existing routes are untouched.
- `RealBook-App/solo/` — **new**: the vendored Basic Pitch ONNX model (`nmp.onnx`, 225 KB), the
  numpy-only inference + note decoder (`transcribe.py`, derived from Basic Pitch, Apache-2.0), and
  the upstream `LICENSE`/`NOTICE`.
- `RealBook-App/static/index.html` — a "Record my solo" flow (a second `getUserMedia` stream, never
  the coach's), a lazy OSMD loader, the "Your solo" pane, and one additive `Player` method to play a
  URL. `Player`'s existing behaviour is unchanged.
- `RealBook-App/src-tauri/scripts/build-sidecar.sh` — add `numpy` and `onnxruntime` to the clean
  venv, ship `solo/` with `--add-data`, and stop excluding `onnxruntime`.
- New local data under the app data directory: `solo/` (job records, recordings, MusicXML). **No new
  secrets.**
