# isolate — hear one instrument out of a mixed recording

A front end for the transcriber the app already has. It separates a recording
into stems, enhances the stem that carries the line, and hands the cleaned take
to the **existing** solo route — so the notation, the MusicXML render, the MIDI
export and the in-place chart editor are the ones that already ship.

## The model

`htdemucs_6s_fp16weights.onnx` — the MIT-licensed ONNX export of Meta AI's
HT-Demucs `htdemucs_6s` (`StemSplitio/htdemucs-6s-onnx`).

- **Licence:** MIT. The model card states verbatim *"This repo is MIT-licensed,
  matching the original HT-Demucs"*; the architecture and pretrained weights are
  MIT (`facebookresearch/demucs`). Verified at the model card 2026-11-26.
- **Runtime:** `onnxruntime` + numpy only. **No PyTorch, no torchaudio, no
  third-party source-separation package** — the same ONNX-plus-numpy shape as
  Basic Pitch (`solo/nmp.onnx`), which the app already ships.
- **Size:** 136 MB (fp16-stored weights; parity vs PyTorch fp32 max abs diff
  1.06e-4). Fetched once by `src-tauri/scripts/fetch-models.sh`, gitignored, and
  bundled at build time. The app never downloads at runtime.
- **Input/output:** stereo 44.1 kHz, 7.8 s segments (`mix [1,2,343980]` →
  `stems [1,6,2,343980]`); longer audio is chunked with overlap-add.

## The six stems, and where a horn goes

`drums · bass · other · vocals · guitar · piano`

**There is no saxophone stem.** A lead melodic instrument lands in **`other`**.
Measured on this machine (a synthesised mix, 44.1 kHz stereo, separated in
2.76 s for 7.8 s): bass → `bass` (corr 0.99), drums → `drums` (0.98), a
sawtooth horn lead → `other` (0.78), a synth chord → `other` (0.62). So *The
horn — everything but the band* means: keep `other`, drop the other five.

Honest limits: the model's informal `other` SDR is ~5.5 dB (lower than the 4-stem
model's because 6-stem also predicts guitar+piano), the **piano stem is weak**
(the card says so, and upstream does too), and separation quality on a real jazz
mix is **not measured here** — the numbers above are on a synthesised mix.

## The enhancement (`enhance.py`, our own DSP)

Applied to the isolated stem before it is used: a high-pass below 80 Hz, a
spectral-gate noise reduction, an optional harmonic mask built from the
fundamentals Basic Pitch already detects (so only the played note's own
harmonics survive), and a loudness normalise. Every step reports whether it did
anything; a silent stem says "the enhancement had nothing to remove". The
enhancement never invents signal.

## Pipeline

```
recording ─▶ separate (ONNX HT-Demucs 6s) ─▶ keep `other` (drop the band)
          ─▶ enhance (high-pass · denoise · harmonic mask · normalise)
          ─▶ POST /api/solo/start  (the EXISTING transcriber)
          ─▶ notation · MusicXML · MIDI · in-place editor
```
