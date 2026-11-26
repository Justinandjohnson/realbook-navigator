#!/opt/homebrew/bin/python3
"""A synthesised horn-like monophonic melody, for testing the solo pipeline.

There is no real horn recording available on this machine, so the transcription
pipeline is exercised with a deliberately simple, harmonic, monophonic signal:
a sine plus its first few harmonics with a short attack and a light vibrato,
which is what a pitch/note model hears in a horn line. The note sequence is
known, so the recovered notes can be checked against it.

    solo_test_signal.py out.wav            # the default Bb lick
"""
from __future__ import annotations

import sys
import wave

import numpy as np

SR = 22050
# A plain concert-pitch lick: Bb major over one octave and back. (midi, beats)
DEFAULT_NOTES = [(65, 1), (67, 1), (70, 1), (72, 1), (74, 1), (72, 1), (70, 1), (67, 1), (65, 2)]


def _tone(freq, seconds, sr=SR):
    n = max(1, int(round(seconds * sr)))
    t = np.arange(n) / sr
    x = (np.sin(2 * np.pi * freq * t)
         + 0.5 * np.sin(2 * np.pi * 2 * freq * t)
         + 0.28 * np.sin(2 * np.pi * 3 * freq * t)
         + 0.14 * np.sin(2 * np.pi * 4 * freq * t))
    a = min(int(0.008 * sr), n)                       # a short attack
    env = np.ones(n)
    env[:a] = np.linspace(0.0, 1.0, a)
    rel = min(int(0.015 * sr), n)                     # a short release
    env[-rel:] *= np.linspace(1.0, 0.0, rel)
    return x * env * 0.24


def melody(notes=None, tempo=120.0, sr=SR, gap=0.045):
    notes = notes if notes is not None else DEFAULT_NOTES
    beat = 60.0 / tempo
    out = []
    for midi, beats in notes:
        freq = 440.0 * 2 ** ((midi - 69) / 12.0)
        out.append(_tone(freq, beats * beat - gap, sr=sr))
        out.append(np.zeros(int(round(gap * sr)), dtype=float))
    return np.concatenate(out) if out else np.zeros(0)


def write_wav(path, notes=None, tempo=120.0, sr=SR):
    x = np.clip(melody(notes, tempo, sr), -1.0, 1.0)
    with wave.open(str(path), "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return path


def expected_names(notes=None):
    notes = notes if notes is not None else DEFAULT_NOTES
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    return [names[m % 12] + str(m // 12 - 1) for m, _ in notes]


def expected_midis(notes=None):
    return [m for m, _ in (notes if notes is not None else DEFAULT_NOTES)]


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "solo_test.wav"
    write_wav(out)
    print(f"wrote {out}  ({len(melody()) / SR:.2f}s, {len(DEFAULT_NOTES)} notes: "
          f"{' '.join(expected_names())})")
