"""Chord vocabulary, template matching, a key estimate, and a Viterbi pass.

The method is the classic one, because the classic one is what works when you
cannot ship a trained model:

1. score every (root, quality) template against each bar's chroma,
2. guess the key from the whole take (Krumhansl profiles) — it is what a player
   hears, and it decides how a chord is *spelled*,
3. walk the bars with a Viterbi so the progression is chosen as a whole: staying
   on a chord is free, moving is cheap along the circle of fifths and dear
   otherwise,
4. refuse to name a bar it cannot judge — ``None`` means *unclear*, and the
   chart prints nothing over that bar rather than inventing a chord.
"""

from __future__ import annotations

import numpy as np

from . import chroma as _chroma
from .spectrum import FPS, SAMPLE_RATE, hpss, stft

# --- the vocabulary -------------------------------------------------------
# weights: root and third carry the identity, the fifth is often left out, the
# seventh is what tells a m7 from a 6.
QUALITIES = {
    "maj":   {0: 1.0, 4: 0.9, 7: 0.6},
    "min":   {0: 1.0, 3: 0.9, 7: 0.6},
    "7":     {0: 1.0, 4: 0.8, 7: 0.5, 10: 0.6},
    "MA7":   {0: 1.0, 4: 0.8, 7: 0.5, 11: 0.6},
    "-7":    {0: 1.0, 3: 0.8, 7: 0.5, 10: 0.6},
    "-7b5":  {0: 1.0, 3: 0.7, 6: 0.6, 10: 0.6},
    "o7":    {0: 1.0, 3: 0.8, 6: 0.8, 9: 0.8},
    "o":     {0: 1.0, 3: 0.9, 6: 0.9},
    "sus4":  {0: 1.0, 5: 0.9, 7: 0.7},
    "6":     {0: 1.0, 4: 0.9, 7: 0.6, 9: 0.6},
    "-6":    {0: 1.0, 3: 0.9, 7: 0.6, 9: 0.6},
}
QUALITY_NAMES = tuple(QUALITIES)

# the app writes changes in iReal's spelling: E-7, DMA7, G6, B7b9, F#-7b5
SUFFIX = {"maj": "", "min": "-", "7": "7", "MA7": "MA7", "-7": "-7",
          "-7b5": "-7b5", "o7": "o7", "o": "o", "sus4": "sus4", "6": "6", "-6": "-6"}

_SHARP = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
_FLAT = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
_FIFTHS_MAJ = {0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6,
               5: -1, 10: -2, 3: -3, 8: -4, 1: -5}

MOVE_SCALE = 0.25                            # evidence beats smoothing
BASS_WEIGHT = 0.55                           # how much the bass note names the root

NONE = "N"                                   # no chord state
UNCLEAR = 0.30                               # below this a bar is left unnamed
ENERGY_FLOOR = 0.015                         # ... and so is a silent bar

# how dear a move is between chords, by root distance in semitones
_MOVE_COST = {0: 0.0, 5: 0.35, 7: 0.35, 2: 0.7, 10: 0.7, 3: 1.0, 9: 1.0,
              4: 1.3, 8: 1.3, 1: 1.6, 6: 1.6, 11: 1.6}
_TEMPLATES = None                            # built lazily: [states, 12]


def _templates():
    """The normalised template of every (root, quality) state, once."""
    global _TEMPLATES
    if _TEMPLATES is None:
        rows = []
        for q in QUALITY_NAMES:
            for root in range(12):
                v = np.zeros(12, dtype=np.float32)
                for interval, weight in QUALITIES[q].items():
                    v[(root + interval) % 12] = weight
                rows.append(v / np.linalg.norm(v))
        rows.append(np.full(12, 1.0 / np.sqrt(12), dtype=np.float32))   # NONE
        _TEMPLATES = np.asarray(rows, dtype=np.float32)
    return _TEMPLATES


def state_of(index: int):
    """``(root, quality)`` for a state index, or ``None`` for the no-chord state."""
    if index >= len(QUALITY_NAMES) * 12:
        return None
    return index % 12, QUALITY_NAMES[index // 12]


def index_of(root: int, quality: str) -> int:
    return QUALITY_NAMES.index(quality) * 12 + (int(root) % 12)


# --- key ------------------------------------------------------------------
# Krumhansl & Kessler's profiles: the weights listeners give each scale degree
_MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09,
                           2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53,
                           2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def estimate_key(chroma_mean: np.ndarray):
    """``(root pc, minor, correlation)`` from a take's average chroma."""
    v = np.asarray(chroma_mean, dtype=np.float64).reshape(12)
    if v.sum() <= 0:
        return 0, False, 0.0
    v = v - v.mean()
    best = (0, False, -2.0)
    for minor, profile in ((False, _MAJOR_PROFILE), (True, _MINOR_PROFILE)):
        p = profile - profile.mean()
        for root in range(12):
            r = float(np.dot(v, np.roll(p, root)) /
                      (np.linalg.norm(v) * np.linalg.norm(p) + 1e-9))
            if r > best[2]:
                best = (root, minor, r)
    return best


def fifths_of(root: int, minor: bool) -> int:
    """The key signature of a key, in fifths (negative = flats)."""
    maj = (root + 3) % 12 if minor else root % 12
    return _FIFTHS_MAJ.get(maj, 0)


def spell(root: int, quality: str, fifths: int) -> str:
    """The chord symbol as the app writes it (``Bb6``, ``E-7``, ``F#-7b5``)."""
    names = _FLAT if fifths <= 0 else _SHARP
    return names[int(root) % 12] + SUFFIX.get(quality, quality)


def key_name(root: int, minor: bool) -> str:
    fifths = fifths_of(root, minor)
    names = _FLAT if fifths <= 0 else _SHARP
    return "%s %s" % (names[int(root) % 12], "minor" if minor else "major")


# --- the pass over the bars -----------------------------------------------
def _bar_frames(starts, n_frames: int):
    """Which frame indices belong to each bar, from the bars' start seconds."""
    frames = np.arange(n_frames) / FPS
    edges = list(starts) + [float("inf")]
    out = []
    for i in range(len(starts)):
        lo, hi = edges[i], edges[i + 1]
        out.append(np.nonzero((frames >= lo) & (frames < hi))[0])
    return out


def _emissions(bar_chroma: np.ndarray, bar_bass: np.ndarray) -> np.ndarray:
    """Score every state for every bar: chroma match + a bonus for the bass root."""
    t = _templates()                                          # [states, 12]
    sim = bar_chroma @ t.T                                    # [bars, states]
    bass_root = np.concatenate(
        [np.tile(bar_bass, (1, len(QUALITY_NAMES))),           # a bass note is the root
         np.zeros((bar_bass.shape[0], 1), dtype=np.float32)], axis=1)
    return (sim + BASS_WEIGHT * bass_root).astype(np.float32)


def _viterbi(emit: np.ndarray) -> np.ndarray:
    """The most likely state per bar, moving along the circle of fifths cheaply.

    The emissions are standardised across the states of each bar first: the
    absolute cosine scores span a narrow band (0.6-0.95), so a penalty of a few
    tenths would otherwise outweigh the actual evidence and every bar would come
    out as the same chord. Z-scoring turns "this bar clearly prefers one chord"
    into a number larger than any move penalty.
    """
    z = (emit - emit.mean(axis=1, keepdims=True)) / (emit.std(axis=1, keepdims=True) + 1e-6)
    n_bars, n_states = z.shape
    back = np.zeros((n_bars, n_states), dtype=np.int32)
    score = z[0].copy()
    roots = np.array([-1 if state_of(s) is None else state_of(s)[0]
                      for s in range(n_states)])
    for i in range(1, n_bars):
        # cost[a, b] = how dear it is to be on b after a
        dist = np.abs(roots[None, :] - roots[:, None])
        dist = np.minimum(dist, 12 - dist)
        move = np.zeros_like(dist, dtype=np.float32)
        for d, c in _MOVE_COST.items():
            move[dist == d] = c
        move[roots[:, None] == roots[None, :]] = 0.0
        move[roots[:, None] != roots[None, :]] += 0.55        # a change costs extra
        move[roots == -1, :] = 0.25                           # in or out of no-chord
        move[:, roots == -1] = 0.25
        total = score[:, None] - move * MOVE_SCALE
        back[i] = np.argmax(total, axis=0)
        score = z[i] + total[back[i], np.arange(n_states)]
    path = np.zeros(n_bars, dtype=np.int32)
    path[-1] = int(np.argmax(score))
    for i in range(n_bars - 1, 0, -1):
        path[i - 1] = back[i][path[i]]
    return path


def recognise(x, sample_rate: int = SAMPLE_RATE, bars=None) -> dict:
    """Hear the changes of a take.

    ``bars`` is the list of bar start times in seconds (the app passes the
    tune's own bar map). Returns the estimated key, and one entry per bar with
    the chord symbol, a confidence 0-1, and the runner-up candidates. A bar
    whose best score is too low, or that carries no energy, comes back with
    ``chord=None`` — unnamed, never guessed.
    """
    x = np.asarray(x, dtype=np.float32).reshape(-1)
    mag = stft(x)
    harmonic, _percussive = hpss(mag)
    cr = _chroma.chroma(harmonic)
    bass = _chroma.bass_chroma(harmonic)
    en = _chroma.energy(harmonic)
    n_frames = cr.shape[1]

    if not bars:
        # No chart to lean on: one chord a bar, read from the energy envelope.
        # A take with no bars at all is one bar, so it still says something.
        bars = [0.0]
    starts = [max(0.0, float(b)) for b in bars]
    groups = _bar_frames(starts, n_frames)

    bar_chroma, bar_bass, bar_energy = [], [], []
    for idx in groups:
        if idx.size:
            bar_chroma.append(cr[:, idx].mean(axis=1))
            bar_bass.append(bass[:, idx].mean(axis=1))
            bar_energy.append(float(en[idx].mean()))
        else:
            bar_chroma.append(np.zeros(12, dtype=np.float32))
            bar_bass.append(np.zeros(12, dtype=np.float32))
            bar_energy.append(0.0)
    bar_chroma = np.asarray(bar_chroma, dtype=np.float32)
    bar_bass = np.asarray(bar_bass, dtype=np.float32)

    root, minor, corr = estimate_key(cr.mean(axis=1) if n_frames else np.zeros(12))
    fifths = fifths_of(root, minor)

    emit = _emissions(bar_chroma, bar_bass)
    path = _viterbi(emit)

    out_bars = []
    for i, state in enumerate(path):
        row = emit[i]
        order = np.argsort(row)[::-1]
        best = float(row[order[0]])
        margin = best - float(row[order[1]]) if order.size > 1 else best
        confidence = float(np.clip(best - 0.55, 0.0, 1.0) * 0.6 +
                           np.clip(margin * 1.4, 0.0, 1.0) * 0.4)
        who = state_of(int(state))
        if who is None or best < UNCLEAR or bar_energy[i] < ENERGY_FLOOR:
            out_bars.append({"bar": i + 1, "chord": None, "confidence": 0.0,
                             "candidates": []})
            continue
        cands = []
        for s in order[:3]:
            rq = state_of(int(s))
            if rq is not None:
                cands.append(spell(rq[0], rq[1], fifths))
        out_bars.append({"bar": i + 1,
                         "chord": spell(who[0], who[1], fifths),
                         "confidence": round(confidence, 2),
                         "candidates": [c for c in cands if c != spell(who[0], who[1], fifths)][:2]})

    return {
        "key": {"root": int(root), "minor": bool(minor), "name": key_name(root, minor),
                "correlation": round(float(corr), 3)},
        "bars": out_bars,
        "frames": int(n_frames),
        "named": sum(1 for b in out_bars if b["chord"]),
        "total": len(out_bars),
    }
