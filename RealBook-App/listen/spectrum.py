"""The audio front end: a short-time Fourier transform and a harmonic /
percussive split, both written here against numpy alone.

Why the split: a chord lives in the harmonic part of a spectrogram. Kick and
snare hits are broadband and transient, and left in place they smear every
chroma frame. The usual answer (Fitzgerald's median-filter HPSS) is about
fifteen lines: a median across TIME leaves the sustained tones, a median across
FREQUENCY leaves the hits, and a soft mask divides the two. We do exactly that,
so nothing here has to be licensed.
"""

from __future__ import annotations

import numpy as np

SAMPLE_RATE = 22050          # the rate the whole app uses for a take
N_FFT = 2048                 # ~93 ms at 22 050 Hz: long enough to resolve a bass root
HOP = 512                    # ~23 ms: fine enough to follow a change mid-bar
FPS = SAMPLE_RATE / float(HOP)


def frame_count(n_samples: int) -> int:
    """How many frames :func:`stft` will return for this many samples."""
    if n_samples < N_FFT:
        return 1
    return 1 + (n_samples - N_FFT) // HOP


def stft(x) -> np.ndarray:
    """Magnitude spectrogram of mono float audio, shaped ``[bins, frames]``."""
    x = np.asarray(x, dtype=np.float32).reshape(-1)
    if x.size == 0:
        return np.zeros((N_FFT // 2 + 1, 1), dtype=np.float32)
    if x.size < N_FFT:                      # pad a very short take up to one frame
        x = np.pad(x, (0, N_FFT - x.size))
    window = np.hanning(N_FFT).astype(np.float32)
    starts = HOP * np.arange(frame_count(x.size))
    frames = x[starts[:, None] + np.arange(N_FFT)[None, :]] * window
    return np.abs(np.fft.rfft(frames, axis=1)).T.astype(np.float32)


def freqs() -> np.ndarray:
    """The centre frequency of every row of :func:`stft`."""
    return np.fft.rfftfreq(N_FFT, 1.0 / SAMPLE_RATE).astype(np.float32)


def _median_along(a: np.ndarray, width: int, axis: int) -> np.ndarray:
    """A sliding median of ``width`` along one axis, edge-padded."""
    if width < 3:
        return a.astype(np.float32)
    pad = width // 2
    padded = np.pad(a, [(pad, pad) if i == axis else (0, 0)
                        for i in range(a.ndim)], mode="edge")
    win = np.lib.stride_tricks.sliding_window_view(padded, width, axis=axis)
    return np.median(win, axis=-1).astype(np.float32)


def hpss(mag: np.ndarray, k_time: int = 17, k_freq: int = 17):
    """Split a magnitude spectrogram into (harmonic, percussive) parts.

    ``k_time`` is the median length across time (in frames, ~0.4 s here) and
    ``k_freq`` across frequency. The soft mask keeps a bin that is strong in
    *both* (a chord played staccato) reasonable rather than all-or-nothing.
    """
    h = _median_along(mag, k_time, axis=1)
    p = _median_along(mag, k_freq, axis=0)
    mask = (h * h) / (h * h + p * p + 1e-9)
    return mag * mask, mag * (1.0 - mask)
