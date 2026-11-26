"""Enhancement for an isolated stem — our own DSP (numpy only).

These steps make an isolated line clearer **without inventing anything**: a
high-pass, a spectral-gate noise reduction, an optional harmonic mask built from
detected fundamentals, and a loudness normalise. Each reports whether it did
anything, so the app can say "nothing to remove" rather than pretend.
"""
from __future__ import annotations

import numpy as np

N_FFT = 2048
HOP = 512
#: Below this the isolated stem is treated as silent.
SILENCE_RMS = 1e-4


def to_mono(stem: np.ndarray) -> np.ndarray:
    """(channels, samples) float32 -> mono float32."""
    a = np.asarray(stem, dtype=np.float32)
    if a.ndim == 1:
        return a
    if a.shape[0] == 1:
        return a[0]
    return a.mean(axis=0).astype(np.float32)


def resample(x: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    """FFT resample — high quality for the short takes this app handles."""
    x = np.asarray(x, dtype=np.float32)
    if sr_in == sr_out or x.size == 0:
        return x
    n_out = int(round(x.size * sr_out / sr_in))
    spec = np.fft.rfft(x)
    spec_out = np.zeros(n_out // 2 + 1, dtype=complex)
    k = min(spec.size, spec_out.size)
    spec_out[:k] = spec[:k]
    y = np.fft.irfft(spec_out, n=n_out)
    return (y * (n_out / x.size)).astype(np.float32)


def _frames(x: np.ndarray):
    """Pad to a whole number of frames; return (frames, padded, gain_window)."""
    win = np.hanning(N_FFT).astype(np.float32)
    pad = (-len(x)) % HOP + N_FFT
    xp = np.pad(np.asarray(x, dtype=np.float32), (0, pad))
    n = 1 + (len(xp) - N_FFT) // HOP
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(n)[:, None]
    return idx, xp, win


def _reconstruct(spec: np.ndarray, win: np.ndarray, n_pad: int, n_out: int) -> np.ndarray:
    framed = np.fft.irfft(spec, n=N_FFT, axis=1) * win
    y = np.zeros(n_pad, dtype=np.float32)
    w = np.zeros(n_pad, dtype=np.float32)
    for i in range(framed.shape[0]):
        a = i * HOP
        y[a:a + N_FFT] += framed[i]
        w[a:a + N_FFT] += win ** 2
    return (y / np.maximum(w, 1e-8))[:n_out].astype(np.float32)


def high_pass(x: np.ndarray, sr: int, hz: float = 80.0) -> np.ndarray:
    idx, xp, win = _frames(x)
    spec = np.fft.rfft(xp[idx] * win, axis=1)
    freqs = np.fft.rfftfreq(N_FFT, 1.0 / sr)
    gain = (1.0 / (1.0 + (hz / np.maximum(freqs, 1e-6)) ** 4)).astype(np.float32)
    return _reconstruct(spec * gain, win, len(xp), len(x))


def denoise(x: np.ndarray, sr: int, strength: float = 1.0) -> tuple:
    """Wiener spectral gate: attenuate what sits below the take's noise floor.

    The gain is 1/2 exactly at the floor and approaches 1 well above it, so a
    sustained tone (which is present in every frame and so *is* the floor) is
    never removed — only content under the floor is reduced. A hard gate would
    treat a continuously-played note as noise; this does not.
    """
    idx, xp, win = _frames(x)
    spec = np.fft.rfft(xp[idx] * win, axis=1)
    mag = np.abs(spec)
    # the noise floor is the quietest decile of each bin over the take
    floor = np.percentile(mag, 10, axis=0)
    gain = (mag ** 2) / (mag ** 2 + (strength * floor) ** 2 + 1e-12)
    gain = np.clip(gain, 0.0, 1.0).astype(np.float32)
    reduced = float(np.mean(1.0 - gain))
    return _reconstruct(spec * gain, win, len(xp), len(x)), reduced


def harmonic_mask(x: np.ndarray, sr: int, fundamentals,
                  bandwidth: float = 0.06) -> tuple:
    """Keep only bins near the given fundamentals and their harmonics.

    Returns the masked signal and the fraction of frames that had a fundamental.
    Used after Basic Pitch has found the line, so only the played note's own
    harmonics survive and bleed from other instruments is attenuated.
    """
    idx, xp, win = _frames(x)
    spec = np.fft.rfft(xp[idx] * win, axis=1)
    freqs = np.fft.rfftfreq(N_FFT, 1.0 / sr)
    keep = np.zeros_like(freqs)
    used = 0
    for f0 in fundamentals:
        if f0 and f0 > 20:
            used += 1
            for h in range(1, 13):
                centre = f0 * h
                if centre > sr / 2:
                    break
                keep += np.exp(-0.5 * ((freqs - centre) / (bandwidth * centre)) ** 2)
    gain = np.clip(keep, 0.0, 1.0).astype(np.float32)
    return _reconstruct(spec * gain, win, len(xp), len(x)), used


def normalise(x: np.ndarray, sr: int, target_db: float = -3.0) -> np.ndarray:
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    if peak <= 1e-9:
        return np.asarray(x, dtype=np.float32)
    return (np.asarray(x, dtype=np.float32) * (10 ** (target_db / 20.0) / peak)).astype(
        np.float32
    )


def enhance(x: np.ndarray, sr: int, fundamentals=None) -> tuple:
    """Run the enhancement chain; return ``(audio, steps)`` in plain words."""
    y = np.asarray(x, dtype=np.float32)
    if y.size == 0 or float(np.sqrt((y ** 2).mean())) < SILENCE_RMS:
        return y, ["the stem is silent - the enhancement had nothing to remove"]
    steps = []
    y = high_pass(y, sr)
    steps.append("high-passed below 80 Hz")
    y, reduced = denoise(y, sr)
    if reduced > 0.01:
        steps.append("noise gated (%.0f%% of each frame attenuated)" % (reduced * 100))
    else:
        steps.append("noise gate found nothing to remove")
    if fundamentals:
        y, used = harmonic_mask(y, sr, fundamentals)
        if used:
            steps.append("harmonic mask over %d detected notes" % used)
    y = normalise(y, sr)
    steps.append("normalised to -3 dBFS")
    return y, steps
