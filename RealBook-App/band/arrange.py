"""The arrangement engine: a bar-gridded chart plus one of our styles becomes MIDI.

`arrange(grid, style_id, **options)` returns a dict holding the Standard MIDI File
bytes and an **exact, computed bar map** — one start time in seconds per rendered bar,
derived from the tempo map. Nothing is tapped; because we generate the track, every
bar's time is known.

The input is the `songbook` bar-gridded model as a **plain dict** — this module does not
import or require any `songbook` code. A chart is
``{key, minor, style, tempo, time, sections[], bars[]}``; a bar is
``{section, cells[], repeat, ending, final, rehearsal}``; a cell is ``{beat, chord}``.

Deterministic for a fixed seed: the only source of variation is a `random.Random(seed)`.
"""

import math

from . import chords as _chords
from . import midi as _midi
from . import styles as _styles

# The MIDI parts. Channels match the layout a lead-sheet backing track uses:
# harmony on 1, bass on 2, drums on 10 (channel 9), click on 7 (channel 6).
CH_HARMONY = 0
CH_BASS = 1
CH_DRUMS = 9
CH_CLICK = 6
PROG_HARMONY = 0        # Acoustic Grand Piano
PROG_BASS = 32          # Acoustic Bass
PROG_CLICK = 115        # Woodblock

TEMPO_MIN, TEMPO_MAX = 20, 400
A4_MIN, A4_MAX = 415.0, 466.0

_FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
_KEY_SHARPS = {
    "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7,
    "F": -1, "Bb": -2, "Eb": -3, "Ab": -4, "Db": -5, "Gb": -6, "Cb": -7,
}


class ArrangeError(ValueError):
    """A plain, user-facing refusal. Never a traceback to the caller."""


def _key_sharps(key, minor):
    if not key:
        return None
    k = str(key).strip().replace("♯", "#").replace("♭", "b")
    pc = _chords.note_pc(k)
    if pc is None:
        return None
    if minor:                       # a minor key shares its relative major's signature
        pc = (pc + 3) % 12
    for name in (_chords.SHARP[pc], _FLAT_NAMES[pc]):
        if name in _KEY_SHARPS:
            return _KEY_SHARPS[name]
    return None


def _num(v, default=None):
    try:
        if v is None or v == "":
            return default
        return float(v)
    except (TypeError, ValueError):
        return default


def _as_int(v, default, what):
    """A whole number option, or a plain refusal - never a silent default."""
    if v is None or v == "":
        return default
    try:
        return int(v)
    except (TypeError, ValueError):
        raise ArrangeError("the %s was not a whole number" % what)


def _time_signature(v):
    """(beats a bar, numerator, denominator) from the chart model's own meter.

    The `songbook` model stores the meter as a string — "4/4", "3/4", "6/8" — which is
    what a real chart carries and what `/api/grid` serves, so the band must read it.
    A whole number of beats is still accepted, because the engine's own fixture and
    older callers pass that. Beats are counted in quarter notes, the unit the rest of
    the engine uses, and the numerator/denominator ride along so the MIDI time
    signature is the chart's own rather than always /4. Anything else is refused in
    plain words — there is no default and no fallback.
    """
    if v is None or v == "":
        num, den = 4, 4
    elif isinstance(v, bool):
        raise ArrangeError("the chart's time signature was not readable")
    elif isinstance(v, int):
        num, den = v, 4
    elif isinstance(v, float):
        if v != int(v):
            raise ArrangeError("the chart's time signature was not readable")
        num, den = int(v), 4
    elif isinstance(v, str):
        head, sep, tail = v.strip().partition("/")
        try:
            num = int(head.strip())
            den = int(tail.strip()) if sep else 4
        except ValueError:
            raise ArrangeError("the chart's time signature %r was not readable" % v)
    else:
        raise ArrangeError("the chart's time signature was not readable")
    if den < 1 or (den & (den - 1)):
        raise ArrangeError("the chart's time signature was not readable")
    if (num * 4) % den:
        raise ArrangeError(
            "the chart's time signature %d/%d is not one this band can play - it counts "
            "whole quarter-note beats a bar (4/4, 3/4, 6/8, 5/4)" % (num, den))
    beats = num * 4 // den
    if not (2 <= beats <= 12):
        raise ArrangeError("the chart's time signature must be between 2 and 12 beats a bar")
    return beats, num, den


def validate_grid(grid):
    """Normalise and check the input chart. Raises ArrangeError with a plain message."""
    if not isinstance(grid, dict):
        raise ArrangeError("the chart was not readable (expected a chart object)")
    bars = grid.get("bars")
    if not isinstance(bars, list) or not bars:
        raise ArrangeError("the chart has no bars, so there is nothing to play")
    if len(bars) > 1024:
        raise ArrangeError("the chart is longer than 1024 bars")
    time, _tnum, _tden = _time_signature(grid.get("time"))
    meter = (_tnum, _tden)
    clean = []
    for b in bars:
        if not isinstance(b, dict):
            raise ArrangeError("a bar in the chart was not readable")
        cells = b.get("cells")
        cc = []
        if isinstance(cells, list):
            # songbook/grid.py emits 0-based cell indices (0, 1, ...) inside a bar;
            # space those evenly across the bar's 1..time beats so two chords in 4/4
            # land on beats 1 and 3 instead of both collapsing onto beat 1.
            zero_based = any(
                isinstance(x, dict) and x.get("beat") is not None
                and int(round(float(x.get("beat")))) == 0
                for x in cells
            )
            n_cells = max(1, len(cells))
            for idx, c in enumerate(cells):
                if not isinstance(c, dict):
                    continue
                try:
                    raw_b = c.get("beat")
                    if raw_b is None:
                        beat = 1
                    elif zero_based:
                        beat = 1 + (idx * time) // n_cells
                    else:
                        beat = int(round(float(raw_b))) or 1
                except (TypeError, ValueError):
                    beat = 1
                cc.append({"beat": beat, "chord": c.get("chord")})
            cc.sort(key=lambda x: x["beat"])
        clean.append({
            "cells": cc,
            "repeat": b.get("repeat"),
            "final": bool(b.get("final")),
            "rehearsal": b.get("rehearsal"),
            "section": b.get("section"),
        })
    return {
        "key": grid.get("key"),
        "minor": bool(grid.get("minor")),
        "style": grid.get("style"),
        "tempo": _num(grid.get("tempo")),
        "time": time,
        "meter": meter,
        "bars": clean,
    }


def _chord_at(cells, beat, prev):
    """The chord sounding at a beat (1-based). An empty or unknown cell carries the
    previous chord forward; an unknown token is skipped, never invented."""
    cur = prev
    for c in cells:
        if c["beat"] <= beat:
            ch = _chords.parse(c["chord"])
            if ch is not None:
                cur = ch
        else:
            break
    return cur


def arrange(grid, style_id=None, *, tempo=None, seed=0, choruses=1,
            transpose_per_chorus=0, tempo_increase=0, mute_bass=False,
            mute_drums=False, count_in=0, a4=440.0):
    """Grid + style -> a dict with the MIDI bytes and the computed bar map."""
    g = validate_grid(grid)
    sid = style_id or g["style"] or _styles.DEFAULT_STYLE
    style = _styles.get(sid)
    if style is None:
        raise ArrangeError("unknown style %r — choose one of: %s"
                           % (sid, ", ".join(_styles.style_ids())))

    beats = g["time"]
    if tempo is not None and tempo != "":
        base_tempo = _num(tempo)
        if base_tempo is None:
            raise ArrangeError("the tempo was not readable")
    else:
        base_tempo = g["tempo"] or style["tempo"] or 120.0
    if not (TEMPO_MIN <= base_tempo <= TEMPO_MAX):
        raise ArrangeError("the tempo must be between %d and %d BPM" % (TEMPO_MIN, TEMPO_MAX))

    choruses = _as_int(choruses, 1, "number of choruses")
    if not (1 <= choruses <= 24):
        raise ArrangeError("the number of choruses must be between 1 and 24")
    transpose_per_chorus = _as_int(transpose_per_chorus, 0, "per-chorus transpose")
    if not (-11 <= transpose_per_chorus <= 11):
        raise ArrangeError("the per-chorus transpose must be between -11 and 11 semitones")
    tempo_increase = _as_int(tempo_increase, 0, "per-chorus tempo increase")
    if not (0 <= tempo_increase <= 20):
        raise ArrangeError("the per-chorus tempo increase must be between 0 and 20 BPM")
    count_in = _as_int(count_in, 0, "count-in")
    if count_in not in (0, 1, 2):
        raise ArrangeError("the count-in must be 0, 1 or 2 bars")
    if a4 is None or a4 == "":
        a4 = 440.0
    else:
        a4 = _num(a4)
        if a4 is None:
            raise ArrangeError("the A4 reference was not a number")
    if not (A4_MIN <= a4 <= A4_MAX):
        raise ArrangeError("A4 must be between %d and %d Hz" % (A4_MIN, A4_MAX))

    cents = 1200.0 * math.log2(a4 / 440.0) if a4 else 0.0
    n = len(g["bars"])
    ppq = _midi.PPQ
    ticks_per_bar = beats * ppq

    mf = _midi.MidiFile(ppq)
    cond = mf.track("Conductor")
    harm = mf.track("Harmony")
    bass = None if mute_bass else mf.track("Bass")
    drums = None if mute_drums else mf.track("Drums")
    click = mf.track("Click")

    cond.track_name("RealBook band — %s" % style["name"])
    num, den = g["meter"]
    cond.time_signature(0, num, den.bit_length() - 1)
    ks = _key_sharps(g["key"], g["minor"])
    if ks is not None:
        cond.key_signature(0, ks, g["minor"])
    cond.text(0, "style=%s a4=%.1f" % (sid, a4))

    for tr, ch, prog in ((harm, CH_HARMONY, PROG_HARMONY),
                         (bass, CH_BASS, PROG_BASS),
                         (click, CH_CLICK, PROG_CLICK)):
        if tr is None:
            continue
        tr.program(0, ch, prog)
        if abs(cents) > 0.01:
            tr.master_tuning(0, ch, cents)

    hlow, hhigh = _styles.harmony_range(sid)

    # ---- count-in: clicks before bar 1 (never counted as a tune bar)
    for b in range(count_in):
        for beat in range(beats):
            tick = (b * beats + beat) * ppq
            note, vel = _styles.click_notes(beat == 0)
            click.note(tick, CH_CLICK, note, vel, ppq // 3)

    bar_map = []
    prev_chord = None
    start_tick = count_in * ticks_per_bar
    count_in_seconds = count_in * (beats * 60.0 / base_tempo)
    # Each chorus's own start time: a later, faster chorus must not re-price the bars
    # that came before it.
    chorus_starts = []
    _acc = count_in_seconds
    for c in range(choruses):
        chorus_starts.append(_acc)
        _acc += n * (beats * 60.0 / (base_tempo + c * tempo_increase))

    for c in range(choruses):
        tempo_c = base_tempo + c * tempo_increase
        bar_sec = beats * 60.0 / tempo_c
        semis = c * transpose_per_chorus
        cond.tempo(c * n * ticks_per_bar + start_tick, tempo_c)
        rng = _styles.make_rng(seed + c)          # each chorus varies independently
        for i, bar in enumerate(g["bars"]):
            gtick = (count_in + c * n + i) * ticks_per_bar
            t_sec = chorus_starts[c] + i * bar_sec
            bar_map.append({"t": round(t_sec, 6), "i": i + 1, "chorus": c + 1})
            is_fill = bool(bar["final"] or bar["repeat"] == "end")

            # ---- harmony comping for this bar
            hits = sorted(h for h in _styles.harmony_hits(sid, i, rng) if 0 <= h < beats)
            for idx, hit in enumerate(hits):
                chord = _chord_at(bar["cells"], int(math.floor(hit)) + 1, prev_chord)
                if chord is None:
                    continue
                nxt = hits[idx + 1] if idx + 1 < len(hits) else beats
                dur = max(ppq // 3, int(round((nxt - hit) * ppq * 0.9)))
                tick = gtick + int(round(hit * ppq))
                for note in _chords.voice(chord, hlow, hhigh, rootless=True):
                    harm.note(tick, CH_HARMONY, note + semis, 62, dur)

            # ---- bass
            if bass is not None:
                for bhit, degree in _styles.bass_hits(sid):
                    if not (0 <= bhit < beats):
                        continue
                    chord = _chord_at(bar["cells"], int(math.floor(bhit)) + 1, prev_chord)
                    if chord is None:
                        continue
                    note = _chords.bass_note(chord, degree, 28, 52) + semis
                    tick = gtick + int(round(bhit * ppq))
                    bass.note(tick, CH_BASS, note, 78, max(ppq // 3, ppq - ppq // 6))

            # ---- drums
            if drums is not None:
                for dhit, note, vel in _styles.drum_hits(sid, style, i, rng, is_fill):
                    if not (0 <= dhit < beats + 0.01):
                        continue
                    tick = gtick + int(round(dhit * ppq))
                    dur = ppq * 2 if note == _styles.CRASH else ppq // 3
                    drums.note(tick, CH_DRUMS, note, vel, dur)

            # ---- carry the bar's last known chord forward
            for cell in bar["cells"]:
                ch = _chords.parse(cell["chord"])
                if ch is not None:
                    prev_chord = ch

    last_tick = (count_in + choruses * n) * ticks_per_bar
    total_seconds = count_in_seconds + sum(
        n * (beats * 60.0 / (base_tempo + c * tempo_increase)) for c in range(choruses))

    return {
        "style": sid, "style_name": style["name"], "tempo": base_tempo, "beats": beats,
        "meter": list(g["meter"]), "key": g["key"], "minor": g["minor"],
        "count_in": count_in, "count_in_seconds": round(count_in_seconds, 6),
        "choruses": choruses, "transpose_per_chorus": transpose_per_chorus,
        "tempo_increase": tempo_increase, "a4": a4, "tuning_cents": round(cents, 3),
        "mute_bass": bool(mute_bass), "mute_drums": bool(mute_drums),
        "bars": bar_map, "seconds": round(total_seconds, 6),
        "ticks": last_tick, "midi": mf.data(),
    }
