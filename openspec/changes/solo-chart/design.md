# Design

## Context

`RealBook-App/server.py` is a single-file FastAPI + uvicorn + PyMuPDF service serving a no-build
vanilla-JS SPA (`static/index.html`). It already has: playback and an A→B loop (`Player`), a
pitch-preserving speed control, chart sync from a per-bar time map, a chord reader, and a voice
coach whose microphone is gated in the browser. The library contains **no audio** and **no
MusicXML for any tune** — the only MusicXML in the tree is what `homr` (OMR) writes for exercise
pages.

Constraints that shape this design:

- **No build step.** Anything in the browser loads as a plain or module `<script>`; no bundler.
- **Ships small.** The desktop app embeds the service as a PyInstaller **one-file sidecar**. The
  sidecar build runs in a clean venv and deliberately excludes `torch`, `tensorflow`, `scipy`,
  `sklearn`, `pandas`, `cv2`, `onnx` and `onnxruntime`. A transcription model has to justify its
  bytes.
- **Python is 3.14** on the owner's machine, where TensorFlow does not install at all.
- **Disk is tight**, so nothing heavy is downloaded or kept.

## Goals / Non-Goals

**Goals**

- Record a solo without touching the coach's microphone, transcribe it in the background, and notate
  it — additively, with every existing route and module unchanged.

**Non-Goals**

- Polyphonic transcription, drums, or chord detection from audio. The task is a monophonic horn line.
- A second audio transport, or any change to `Player`, `Anno`, `Metro`, `Tuner` or `Practice`.
- Sending the recording to any remote service. The model runs locally.

## Decisions

### D1 — The note model is Basic Pitch, Apache-2.0, on ONNX

**Decision:** monophonic pitch→notes is done with Spotify's **Basic Pitch** — its published
**`nmp.onnx`** model run through **`onnxruntime`**, with a numpy-only inference and note-decoding
port.

**Licence, verified against the model's OWN repository (primary source):**

- `https://raw.githubusercontent.com/spotify/basic-pitch/main/LICENSE` — the file is the **Apache
  License, Version 2.0**, first line `Copyright 2022 Spotify AB`.
- The project README (§ Copyright and License) states: *"`basic-pitch` is Copyright 2022 Spotify AB.
  This software is licensed under the Apache License, Version 2.0."*
- The model is part of that repository and is covered by the same licence: it is committed at
  `basic_pitch/saved_models/icassp_2022/` and `MANIFEST.in` ships `saved_models` with the package.
  The GitHub tree API reports `nmp.onnx` at **230,444 bytes**.

**Size, verified from the repository tree:** the ONNX model is **230,444 B (≈225 KB)**. The runtime
is `onnxruntime` (already present on the owner's machine, ~15–20 MB packaged) + `numpy`. So the whole
addition is a few tens of MB in the sidecar, not the ~2 GB a `torch` or `tensorflow` model would
cost — and neither of those installs on Python 3.14.

**The model takes raw audio, not a spectrogram.** Verified by loading it with `onnxruntime`:

```
input : serving_default_input_2:0   ['unk', 43844, 1]  tensor(float)
output: StatefulPartitionedCall:1   ['unk', 172, 88]   # note activation
        StatefulPartitionedCall:2   ['unk', 172, 88]   # onset activation
        StatefulPartitionedCall:0   ['unk', 172, 264]  # pitch contour
```

43844 = 22050×2 − 256, i.e. two seconds of 22 050 Hz audio. The harmonic CQT front-end is **inside**
the graph, so no `librosa`/`nnAudio` is needed to featurise.

**Verified end to end against the project's own ground truth.** `tests/resources/vocadito_10.wav`
(a 44.1 kHz solo) plus its committed `model_output.npz` and `note_events.npz` were used as a golden
reference. A numpy-only port (windowing, output unwrap, `argrelmax` peak-picking, onset inference,
the Melodia backward pass) run on the ONNX model reproduced:

- model outputs to **max abs error ≤ 3.9e-3**, and
- **all 28 reference note events exactly** (same count, and start/end/pitch/amplitude equal to three
  decimals),

in **0.10 s** for the 9-second take.

- *Alternatives considered:* **CREPE** (MIT) is excellent for monophonic f0, but there is no
  officially published ONNX/CoreML artifact — its runtimes are TensorFlow/Keras or torch, neither of
  which installs on Python 3.14 nor ships small. **libf0** (MIT) provides YIN/pYIN in 23 KB, but both
  drag in `numba` and `scipy` (YIN is `@njit`-decorated; pYIN uses `scipy.special`/`scipy.stats`),
  and it yields f0 frames rather than notes. **aubio** is GPL-3 and cannot ship. Basic Pitch is the
  one permissively-licensed, purpose-built, genuinely tiny note model whose runtime (`onnxruntime`)
  is already present.

### D2 — Transcription runs in-process, off the request thread

A module-level `ThreadPoolExecutor(max_workers=2)` in `server.py`. `POST /api/solo/start` writes the
recording and a job record, submits the job, and returns an id; `GET /api/solo/status/{id}` reports
`queued | running | done | error`. The player keeps practising throughout. Each job is a JSON file
under `solo/` so a finished solo survives a restart.

- *Alternatives considered:* a separate worker process or a queue adds an IPC surface and a second
  lifecycle for one short CPU job (≈0.1 s per 9 s of audio). A thread is the right size.

### D3 — The capture is a second, independent microphone stream

A dedicated `getUserMedia({audio: …})` stream owned by the solo recorder. It never reads or writes
the coach's stream or `micTrack.enabled`. Recording uses `MediaRecorder`; the take is decoded with
`AudioContext.decodeAudioData` and **resampled to 22 050 Hz mono in the browser** with an
`OfflineAudioContext`, then encoded as a 16-bit PCM WAV. Doing the resample in the browser means the
server never has to ship a resampler.

- *Alternatives considered:* uploading webm/opus and resampling on the server would need
  `librosa`/`soundfile`/`soxr` in the sidecar. The browser already has a correct resampler.

### D4 — Quantisation is a choice, stated honestly

Two modes travel with the job: **"in time"** snaps each onset to the nearest 16th of the beat grid
(bar-aligned through the player's bar map when one exists, else from the tune's tempo and beats per
bar) and fills the gaps with rests; **"free time"** keeps the played onsets and notates the relative
durations on a fine grid without forcing them onto the tune's bars. The mode is recorded on the
result and printed on the notation, so the player is never told a free take was metrical.

### D5 — There was no existing MusicXML writer; this change adds one

The proposal said "reuse the existing writer". **Verified:** there is none. A repo-wide search for
`score-partwise` / `partwise` / `<!DOCTYPE score` finds nothing but the OMR *output* under
`Library/musicxml/` and `Library/convert.py`'s cache paths; `static/index.html` does not reference
OSMD at all. So this change adds a small MusicXML 3.1 partwise writer (monophonic, one part) in
`server.py`, and loads the already-vendored `opensheetmusicdisplay.min.js` lazily in the browser. The
writer emits ties across barlines and rests for the gaps, which is what makes OSMD render a real
line instead of a string of disconnected noteheads.

### D6 — Playback reuses `Player`, one additive method

`Player` owns the `<audio>` element and the loop/speed logic. The solo pane needs it to point at the
solo recording instead of `/api/audio/<tune>`. This is done with **one new method**,
`Player.playUrl(url)`, that sets `audio.src` and nothing else — the existing `open`, `load`, `stop`,
`setSpeed`, `setLoop` and the sync machinery are untouched. The recorded solo is served from
`GET /api/solo/audio/{id}` with byte-range support so seeking and looping stay clean.

### D7 — No coach tool for this change

The coach's tool surface is a fixed menu kept in lockstep between `COACH_TOOLS` on the server and
`case '…':` in `window.Coach.act`. This change adds nothing to it, so that invariant is untouched.

## Risks / Trade-offs

- **Free-time notation is approximate rhythm.** Durations are rounded to a fine grid; a rubato take
  will not be engraved to the millisecond. This is stated on the pane rather than hidden.
- **A monophonic assumption.** Basic Pitch is polyphonic-capable, but a horn solo is monophonic; if
  two notes sound at once the decoder may merge them. The result says it is a single line.
- **Browser capture needs a microphone.** The end-to-end proof here uses a synthesised signal; a real
  horn is not available to the verifier (see VERIFICATION.md).
