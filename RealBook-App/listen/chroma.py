"""Chroma: fold a spectrogram onto the twelve pitch classes.

Two mappings are built once, as matrices, so a chromagram is a single matmul:

* ``PITCH_MAP``  every bin from ~55 Hz to ~2 kHz, weighted so a bin lands on the
  two pitch classes it sits between (and faded out above ~1.5 kHz, where a
  saxophone's fourth harmonic says more about the room than about the chord).
* ``BASS_MAP``   55-330 Hz only, used to decide which note is the chord's root.
  A root is nearly always the lowest sounding tone, and the whole chroma cannot
  say that; the bass register can.
"""

from __future__ import annotations

import numpy as np

from .spectrum import SAMPLE_RATE, N_FFT, freqs

FMIN = 55.0                  # A1: below the lowest root worth hearing
FMAX = 2000.0                # above this a harmonic is mostly a timbre cue
BASS_FMAX = 330.0            # E4: the top of a walking bass line
FADE_START = 1500.0          # where the weight begins to fall away


def _midi(f):
    return 69.0 + 12.0 * np.log2(np.asarray(f, dtype=np.float64) / 440.0)


def _make_map(fmin: float, fmax: float, fade_from: float) -> np.ndarray:
    """A ``[bins, 12]`` weight matrix that spreads energy over pitch classes."""
    f = freqs().astype(np.float64)
    out = np.zeros((f.size, 12), dtype=np.float32)
    ok = (f >= fmin) & (f <= fmax)
    if not ok.any():
        return out
    m = _midi(f[ok])
    pc = m % 12.0
    lo = np.floor(pc).astype(int) % 12
    hi = np.ceil(pc).astype(int) % 12
    frac = pc - np.floor(pc)
    weight = np.ones_like(pc)
    if fade_from < fmax:
        weight = np.where(f[ok] > fade_from,
                          1.0 - 0.8 * np.clip((f[ok] - fade_from) / (fmax - fade_from), 0, 1),
                          weight)
    rows = np.nonzero(ok)[0]
    np.add.at(out, (rows, lo), (weight * (1.0 - frac)).astype(np.float32))
    np.add.at(out, (rows, hi), (weight * frac).astype(np.float32))
    return out


PITCH_MAP = _make_map(FMIN, FMAX, FADE_START)
BASS_MAP = _make_map(FMIN, BASS_FMAX, BASS_FMAX)


def _normalise(c: np.ndarray, sharpen: bool = True) -> np.ndarray:
    """L2-normalise each column, then square it.

    The square is the sharpening: a chord's own tones stand well above the
    leakage from the clicks and from neighbouring semitones, and squaring pulls
    that gap open so the template match has something to bite on. Without it
    every chord matches every bar about equally.
    """
    norm = np.sqrt((c * c).sum(axis=0, keepdims=True))
    c = c / np.maximum(norm, 1e-8)
    if sharpen:
        c = c * c
        norm = np.sqrt((c * c).sum(axis=0, keepdims=True))
        c = c / np.maximum(norm, 1e-8)
    return c


def chroma(mag: np.ndarray) -> np.ndarray:
    """A ``[12, frames]`` chromagram of a magnitude spectrogram."""
    return _normalise(PITCH_MAP.T.astype(np.float32) @ mag)


def bass_chroma(mag: np.ndarray) -> np.ndarray:
    """A ``[12, frames]`` chromagram of the bass register only."""
    return _normalise(BASS_MAP.T.astype(np.float32) @ mag)


def energy(mag: np.ndarray) -> np.ndarray:
    """Per-frame energy, for spotting a bar that is silence."""
    return np.sqrt((mag * mag).sum(axis=0)) / float(mag.shape[0] or 1)
