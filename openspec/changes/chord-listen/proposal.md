# Proposal

## Why

The app can already turn a recorded solo into notation (the `solo-on-chart` and
`solo-loop-align` changes: Basic Pitch for the notes, the songbook bar grid for
the bars, the chart editor's MusicXML writer and the vendored renderer for the
page). What it cannot do is hear **chords**. That is the one P7 wall the licence
analysis names: the strong chord models are not shippable (SLASH has no public
code or weights; the MERT and MuQ weights are CC BY-NC-4.0), so the licence-safe
route is our own small recogniser rather than somebody else's encoder.

There is also a plain product gap. A player transcribes a solo, or hears a
progression on a record and wants it written down, and today there is no way to
get the changes out of audio at all: they must type them.

This change adds a chord recogniser that is our own code, runs in the existing
server process, and needs **no new dependency and no non-permissive weight**:
deterministic DSP (a numpy FFT spectrogram, a harmonic/percussive split of our
own, a chromagram, chord templates and a Viterbi pass), constrained to the
songbook bar grid so a bar of audio means the same bar as the printed chart.

## What Changes

- A new `RealBook-App/listen/` package: `spectrum.py` (the FFT front end and a
  median-filter harmonic/percussive split), `chroma.py` (log-frequency mapping,
  chroma, and a bass-range chroma), and `chords.py` (the chord vocabulary,
  template matching, a key estimate, and a Viterbi decode over the bars).
- A new route set mirroring the solo one: `POST /api/listen/start` (the raw WAV
  as the body, the tune's identity in an `X-Listen-Meta` header), a background
  job, and `GET /api/listen/status|result|chart`. The result carries one chord
  per bar with a confidence, the estimated key, and a MusicXML chord chart.
- The chart is written with the **existing** `chartexport` MusicXML writer and
  rendered by the **existing** vendored renderer, and it opens in the **existing**
  chart editor so a wrong chord is fixed by hand rather than re-recorded.
- A **Listen** pane beside the solo pane in `static/index.html`: record (or use
  the recording already loaded for the tune), watch the job, see the chords land
  on the chart, and send the result to the editor.
- When a grid exists the chords are reported against the grid's bars; when it
  does not, against the recogniser's own bar count, and it says which it used. A
  bar it cannot judge is reported **unclear**, never guessed.

## Capabilities

### New Capabilities

- `listen-chords`: hear the chords of a recording with our own recogniser and
  write them onto the tune's bars.

### Modified Capabilities

- None. (`openspec/specs/` is empty — no change has been archived into canonical
  specs — so a delta here can only ADD a requirement set.)

## Impact

- New: `RealBook-App/listen/` (`__init__.py`, `spectrum.py`, `chroma.py`,
  `chords.py`, `README.md`), `RealBook-App/eval/listen_fixtures.py`, this
  change's artifacts.
- Modified: `RealBook-App/server.py` (a new listen section beside the solo one),
  `RealBook-App/static/index.html` (the Listen pane), `RealBook-App/test_app.py`,
  `RealBook-App/eval/listen_adversarial.py`, `RealBook-App/src-tauri/scripts/build-sidecar.sh`
  (the new package must be a hidden import and must ship).
- Dependencies: **none added.** The recogniser runs on `numpy`, which the sidecar
  already carries for the solo transcriber. No PyTorch, no new model file, no
  CC BY-NC weight, so the bundle does not grow and the licence position does not
  change.
- Not touched: the player, the band engine, the songbook store, the editor's own
  commands, the harmony records under `Library/harmony_ai/`.
