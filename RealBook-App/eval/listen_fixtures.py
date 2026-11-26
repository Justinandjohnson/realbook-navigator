#!/usr/bin/env python3
"""Synthesised takes with KNOWN changes, for measuring the recogniser.

A real mix is the case that matters and this is not one: this renders a chord
progression as clean harmonic tones (plus a click on each beat, so the
harmonic/percussive split has something to reject). That is deliberate — it
measures *the recogniser* without a licensed recording, and the number it
produces is reported as "on a synthesised progression", never as accuracy on a
real band. There is no real multi-instrument recording on this machine; saying
so is part of the result.

The interval tables and the symbol parser here are written independently of
``listen.chords`` so a test cannot pass by sharing the bug it is testing.
"""

from __future__ import annotations

import math
import struct
import wave

SR = 22050

# chord tones by quality, spelled out again on purpose (see the module docstring)
INTERVALS = {
    "maj": (0, 4, 7),
    "min": (0, 3, 7),
    "7": (0, 4, 7, 10),
    "MA7": (0, 4, 7, 11),
    "-7": (0, 3, 7, 10),
    "-7b5": (0, 3, 6, 10),
    "o7": (0, 3, 6, 9),
    "o": (0, 3, 6),
    "sus4": (0, 5, 7),
    "6": (0, 4, 7, 9),
    "-6": (0, 3, 7, 9),
}

_LETTER = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_PC = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5,
       "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10,
       "Bb": 10, "B": 11}
_SUFFIX = {"": "maj", "-": "min", "7": "7", "MA7": "MA7", "-7": "-7",
           "-7b5": "-7b5", "o7": "o7", "o": "o", "sus4": "sus4", "6": "6",
           "-6": "-6"}

# a ii-V-I-IV in Bb: C-7 | F7 | Bb^7 | Eb^7
BLUES = [(0, "-7"), (5, "7"), (10, "MA7"), (3, "MA7")]
# a longer, more chromatic one: C-7 | F7 | Bb^7 | E-7b5 | A7 | D-7 | G7 | C^7
LONG = [(0, "-7"), (5, "7"), (10, "MA7"), (4, "-7b5"),
        (9, "7"), (2, "-7"), (7, "7"), (0, "MA7")]


def parse_symbol(symbol: str):
    """``'Bb6' -> (10, '6')``. Written here, not imported, so it is a real check."""
    s = str(symbol).strip()
    if len(s) >= 2 and s[1] in "#b":
        root, rest = s[:2], s[2:]
    else:
        root, rest = s[:1], s[1:]
    if root not in _PC:
        raise ValueError("not a chord symbol this fixture knows: %r" % symbol)
    if rest not in _SUFFIX:
        raise ValueError("not a quality this fixture knows: %r" % symbol)
    return _PC[root], _SUFFIX[rest]


def midi_of(root_pc: int, semitone: int, octave: int = 3) -> float:
    """A frequency: root pitch class at ``octave`` plus a chord tone."""
    return 440.0 * 2.0 ** (((12 * (octave + 1) + root_pc + semitone) - 69) / 12.0)


def _tone(freq: float, seconds: float, sr: int) -> "list":
    n = int(seconds * sr)
    out = [0.0] * n
    for h in range(1, 7):                       # a small odd-ish harmonic stack
        amp = 0.22 / h
        if h > 1:
            amp *= 0.7
        w = 2.0 * math.pi * freq * h / sr
        for i in range(n):
            env = min(1.0, i / (0.01 * sr)) * min(1.0, (n - i) / (0.02 * sr))
            out[i] += amp * env * math.sin(w * i)
    return out


def render(path, chords, tempo: float = 120.0, beats: int = 4, sr: int = SR):
    """Write a mono 16-bit WAV of ``chords``, one a bar, and return bar starts."""
    bar_s = beats * 60.0 / tempo
    n_bar = int(bar_s * sr)
    total = n_bar * len(chords)
    mix = [0.0] * total
    for b, (root, quality) in enumerate(chords):
        base = b * n_bar
        for k, semitone in enumerate(INTERVALS[quality]):
            freq = midi_of(root, semitone, 3 if k else 2)   # root an octave lower
            for i, v in enumerate(_tone(freq, bar_s, sr)):
                if base + i < total:
                    mix[base + i] += v * (1.15 if k == 0 else 0.8)
        for beat in range(beats):                            # a click to reject
            at = base + int(beat * bar_s / beats * sr)
            for i in range(int(0.01 * sr)):
                if at + i < total:
                    mix[at + i] += 0.35 * (1.0 - i / (0.01 * sr)) * ((-1) ** i)
    peak = max(1e-6, max(abs(v) for v in mix))
    scale = 0.75 / peak
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1.0, min(1.0, v * scale)) * 32767))
                               for v in mix))
    return [b * bar_s for b in range(len(chords))]


if __name__ == "__main__":
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else "listen_fixture.wav"
    print(render(out, BLUES), "->", out)
