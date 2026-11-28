#!/opt/homebrew/bin/python3
"""Mono pitch -> notes with Basic Pitch (Apache-2.0), ONNX + numpy only.

This is a deliberately small derivative of Spotify's Basic Pitch
(https://github.com/spotify/basic-pitch, Apache-2.0, (c) 2022 Spotify AB):
only the ONNX inference path and the note decoder are kept. Upstream's
librosa / pretty_midi / mir_eval / resampy / tensorflow dependencies are NOT
used, because the app has to ship this inside a PyInstaller sidecar.

The model takes raw 22 050 Hz audio (the harmonic CQT is inside the graph), so
no audio-feature library is needed. The upstream `LICENSE` and `NOTICE` sit
beside this file.

Public surface:
    MODEL_PATH            the ONNX model's path
    available()           True when the model and onnxruntime are present
    transcribe(samples, sample_rate) -> list of notes
"""
from __future__ import annotations

import pathlib

# Upstream constants (basic_pitch/constants.py), kept verbatim.
AUDIO_SAMPLE_RATE = 22050
FFT_HOP = 256
ANNOTATIONS_FPS = AUDIO_SAMPLE_RATE // FFT_HOP          # 86
ANNOT_N_FRAMES = ANNOTATIONS_FPS * 2                    # 172
AUDIO_N_SAMPLES = AUDIO_SAMPLE_RATE * 2 - FFT_HOP       # 43844
MIDI_OFFSET = 21
MAX_FREQ_IDX = 87
MAGIC_ALIGNMENT_OFFSET = 0.0018
N_FREQ_BINS_NOTES = 88
N_FREQ_BINS_CONTOURS = 264

# Upstream defaults (basic_pitch/inference.py), kept verbatim.
DEFAULT_OVERLAPPING_FRAMES = 30
DEFAULT_ONSET_THRESHOLD = 0.5
DEFAULT_FRAME_THRESHOLD = 0.3
DEFAULT_MINIMUM_NOTE_LENGTH_MS = 127.7
DEFAULT_ENERGY_TOLERANCE = 11

MODEL_PATH = pathlib.Path(__file__).resolve().parent / "nmp.onnx"

_ONNX_INPUT = "serving_default_input_2:0"
# Basic Pitch's ONNX export names, mapped to the meaning upstream uses
# (inference.py: "note", "onset", "contour").
_ONNX_OUTPUTS = ["StatefulPartitionedCall:1", "StatefulPartitionedCall:2", "StatefulPartitionedCall:0"]

_session = None


def available() -> bool:
    """True when the model file and onnxruntime are both present."""
    if not MODEL_PATH.exists():
        return False
    try:
        import onnxruntime  # noqa: F401
    except Exception:
        return False
    return True


def _session_for(model_path: pathlib.Path):
    global _session
    if _session is None:
        import onnxruntime as ort
        _session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
    return _session


def _windows(x, overlap_len, hop_size):
    for i in range(0, x.shape[0], hop_size):
        w = x[i:i + AUDIO_N_SAMPLES]
        if len(w) < AUDIO_N_SAMPLES:
            w = _pad(w, AUDIO_N_SAMPLES - len(w))
        yield w.reshape(1, AUDIO_N_SAMPLES, 1)


def _pad(a, n):
    import numpy as np
    return np.pad(a, (0, n))


def _unwrap(out, audio_original_length, n_overlapping_frames, hop_size):
    """Upstream `unwrap_output`, verbatim in behaviour."""
    import numpy as np
    n_olap = int(0.5 * n_overlapping_frames)
    if n_olap > 0:
        out = out[:, n_olap:-n_olap, :]
    shape = out.shape
    out = out.reshape(shape[0] * shape[1], shape[2])
    n_expected = audio_original_length / hop_size
    n_per = (2 * ANNOTATIONS_FPS) - n_overlapping_frames
    return out[: int(n_expected * n_per), :]


def _hz_to_midi_idx(freq):
    import numpy as np
    midi = 69.0 + 12.0 * np.log2(freq / 440.0)
    return int(np.round(midi - MIDI_OFFSET))


def _constrain(onsets, frames, min_freq, max_freq):
    n = onsets.shape[1]
    lo = _hz_to_midi_idx(min_freq) if min_freq else 0
    hi = _hz_to_midi_idx(max_freq) if max_freq else n
    onsets[:, :lo] = 0
    frames[:, :lo] = 0
    onsets[:, hi:] = 0
    frames[:, hi:] = 0
    return onsets, frames


def _argrelmax_axis0(a):
    """scipy.signal.argrelmax(a, axis=0) with order=1, in numpy."""
    import numpy as np
    left = np.empty_like(a)
    left[0] = -np.inf
    left[1:] = a[:-1]
    right = np.empty_like(a)
    right[-1] = -np.inf
    right[:-1] = a[1:]
    return np.where((a > left) & (a > right))


def _infer_onsets(onsets, frames, n_diff=2):
    """Upstream `get_infered_onsets`, verbatim in behaviour."""
    import numpy as np
    diffs = []
    for n in range(1, n_diff + 1):
        appended = np.concatenate([np.zeros((n, frames.shape[1])), frames])
        diffs.append(appended[n:, :] - appended[:-n, :])
    frame_diff = np.min(diffs, axis=0)
    frame_diff[frame_diff < 0] = 0
    frame_diff[:n_diff, :] = 0
    fmax = float(np.max(frame_diff)) if frame_diff.size else 0.0
    omax = float(np.max(onsets)) if onsets.size else 0.0
    if fmax > 0.0:
        frame_diff = omax * frame_diff / fmax
    return np.max([onsets, frame_diff], axis=0)


def _output_to_notes(frames, onsets, onset_thresh, frame_thresh, min_note_len,
                     min_freq=None, max_freq=None, energy_tol=DEFAULT_ENERGY_TOLERANCE):
    """Upstream `output_to_notes_polyphonic`, verbatim in behaviour.

    Returns [(start_frame, end_frame, midi, amplitude), ...].
    """
    import numpy as np
    n_frames = frames.shape[0]
    onsets, frames = _constrain(onsets, frames, min_freq, max_freq)
    onsets = _infer_onsets(onsets, frames)

    peak_thresh_mat = np.zeros(onsets.shape)
    peaks = _argrelmax_axis0(onsets)
    peak_thresh_mat[peaks] = onsets[peaks]

    onset_idx = np.where(peak_thresh_mat >= onset_thresh)
    onset_time_idx = onset_idx[0][::-1]
    onset_freq_idx = onset_idx[1][::-1]

    remaining_energy = frames.copy()
    notes = []
    for note_start_idx, freq_idx in zip(onset_time_idx, onset_freq_idx):
        if note_start_idx >= n_frames - 1:
            continue
        i = note_start_idx + 1
        k = 0
        while i < n_frames - 1 and k < energy_tol:
            if remaining_energy[i, freq_idx] < frame_thresh:
                k += 1
            else:
                k = 0
            i += 1
        i -= k
        if i - note_start_idx <= min_note_len:
            continue
        remaining_energy[note_start_idx:i, freq_idx] = 0
        if freq_idx < MAX_FREQ_IDX:
            remaining_energy[note_start_idx:i, freq_idx + 1] = 0
        if freq_idx > 0:
            remaining_energy[note_start_idx:i, freq_idx - 1] = 0
        notes.append((note_start_idx, i, freq_idx + MIDI_OFFSET,
                      float(np.mean(frames[note_start_idx:i, freq_idx]))))

    # The Melodia trick: pull out any energy the onset pass left behind.
    shape = remaining_energy.shape
    while np.max(remaining_energy) > frame_thresh:
        i_mid, freq_idx = np.unravel_index(np.argmax(remaining_energy), shape)
        remaining_energy[i_mid, freq_idx] = 0
        i = i_mid + 1
        k = 0
        while i < n_frames - 1 and k < energy_tol:
            if remaining_energy[i, freq_idx] < frame_thresh:
                k += 1
            else:
                k = 0
            remaining_energy[i, freq_idx] = 0
            if freq_idx < MAX_FREQ_IDX:
                remaining_energy[i, freq_idx + 1] = 0
            if freq_idx > 0:
                remaining_energy[i, freq_idx - 1] = 0
            i += 1
        i_end = i - 1 - k
        i = i_mid - 1
        k = 0
        while i > 0 and k < energy_tol:
            if remaining_energy[i, freq_idx] < frame_thresh:
                k += 1
            else:
                k = 0
            remaining_energy[i, freq_idx] = 0
            if freq_idx < MAX_FREQ_IDX:
                remaining_energy[i, freq_idx + 1] = 0
            if freq_idx > 0:
                remaining_energy[i, freq_idx - 1] = 0
            i -= 1
        i_start = i + 1 + k
        if i_end - i_start <= min_note_len:
            continue
        notes.append((i_start, i_end, freq_idx + MIDI_OFFSET,
                      float(np.mean(frames[i_start:i_end, freq_idx]))))
    return notes


def model_frames_to_time(n_frames):
    """Upstream `model_frames_to_time`, verbatim in behaviour."""
    import numpy as np
    original_times = np.arange(n_frames) * (FFT_HOP / AUDIO_SAMPLE_RATE)
    window_numbers = np.floor(np.arange(n_frames) / ANNOT_N_FRAMES)
    window_offset = (FFT_HOP / AUDIO_SAMPLE_RATE) * (
        ANNOT_N_FRAMES - (AUDIO_N_SAMPLES / FFT_HOP)
    ) + MAGIC_ALIGNMENT_OFFSET
    return original_times - (window_offset * window_numbers)


def transcribe(samples, sample_rate=AUDIO_SAMPLE_RATE, onset_threshold=DEFAULT_ONSET_THRESHOLD,
               frame_threshold=DEFAULT_FRAME_THRESHOLD,
               minimum_note_length_ms=DEFAULT_MINIMUM_NOTE_LENGTH_MS,
               min_freq=None, max_freq=None):
    """Turn a mono float32 signal in [-1, 1] into note events.

    Returns a list of dicts: {start, end, midi, amplitude, seconds}.
    `sample_rate` MUST be 22 050 Hz - the browser resamples the take; this
    module has one input contract and refuses anything else cleanly.
    """
    import numpy as np

    if sample_rate != AUDIO_SAMPLE_RATE:
        raise ValueError(
            f"the solo transcriber takes {AUDIO_SAMPLE_RATE} Hz mono audio, got {sample_rate} Hz")
    if not available():
        raise RuntimeError("the Basic Pitch model is not installed")

    x = np.asarray(samples, dtype=np.float32).reshape(-1)
    if x.size == 0:
        return []
    hop = AUDIO_N_SAMPLES - DEFAULT_OVERLAPPING_FRAMES * FFT_HOP
    overlap_len = DEFAULT_OVERLAPPING_FRAMES * FFT_HOP
    original_length = x.shape[0]
    padded = np.concatenate([np.zeros(int(overlap_len / 2), dtype=np.float32), x])

    sess = _session_for(MODEL_PATH)
    acc = {k: [] for k in ("note", "onset", "contour")}
    names = dict(zip(("note", "onset", "contour"), _ONNX_OUTPUTS))
    for w in _windows(padded, overlap_len, hop):
        out = sess.run(_ONNX_OUTPUTS, {_ONNX_INPUT: w})
        for key, val in zip(("note", "onset", "contour"), out):
            acc[key].append(val)

    unwrapped = {k: _unwrap(np.concatenate(v), original_length,
                            DEFAULT_OVERLAPPING_FRAMES, hop) for k, v in acc.items()}

    min_note_len = int(np.round(minimum_note_length_ms / 1000 * (AUDIO_SAMPLE_RATE / FFT_HOP)))
    raw = _output_to_notes(unwrapped["note"], unwrapped["onset"], onset_threshold,
                           frame_threshold, min_note_len, min_freq=min_freq, max_freq=max_freq)

    times = model_frames_to_time(unwrapped["contour"].shape[0])
    events = []
    for start_idx, end_idx, midi, amp in raw:
        start = float(times[start_idx])
        end = float(times[min(end_idx, len(times) - 1)])
        events.append({"start": start, "end": end, "midi": int(midi),
                       "amplitude": float(amp), "seconds": max(0.0, end - start)})
    events.sort(key=lambda e: e["start"])
    return events


if __name__ == "__main__":
    import sys
    import wave
    import numpy as np
    path = sys.argv[1]
    with wave.open(path) as w:
        sr = w.getframerate()
        raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    for e in transcribe(raw, sr):
        print(f"{e['start']:8.3f}  {e['end']:8.3f}  midi {e['midi']:3d}  amp {e['amplitude']:.3f}")
