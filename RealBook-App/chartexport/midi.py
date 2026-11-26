"""A Standard MIDI File (format 1) rendered from the chart's bar grid.

Layout, in order:

* track 1 "Conductor" - tempo, time signature, key signature
* track 2 "Click"     - one measure of count-in, always first
* track 3 "Harmony"   - each bar's chords as sustained stabs
* track 4 "Bass"      - each bar's root on the beats the chords change

Deterministic for a fixed chart: no randomness is used anywhere, so exporting
the same chart twice gives byte-identical files. Repeat brackets are played out
once through the written bars (the same form the chart prints); a full
arrangement with styles and grooves is band-playback's job.
"""
from __future__ import annotations

import struct

from .model import ChartError, normalise
from . import theory

TPQ = 480                      # ticks per quarter note
CH_HARMONY, CH_BASS, CH_DRUM = 0, 1, 9
PROGRAM_PIANO, PROGRAM_BASS = 0, 32
NOTE_ACCENT, NOTE_CICK = 76, 77   # hi wood block / low wood block


def _vlq(n):
    """A MIDI variable-length quantity."""
    if n < 0:
        n = 0
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def _chunk(tag, payload):
    return tag + struct.pack(">I", len(payload)) + payload


def _meta(type_, data):
    return b"\xff" + bytes([type_]) + _vlq(len(data)) + data


def _track(events, name):
    """A track from ``(tick, bytes)`` events, delta-encoded, closed with EOT."""
    body = bytearray(_meta(0x03, name.encode("utf-8")))
    events = sorted(events, key=lambda e: e[0])
    last = 0
    for tick, data in events:
        body += _vlq(max(0, tick - last))
        body += data
        last = tick
    body += b"\x00\xff\x2f\x00"       # end of track
    return _chunk(b"MTrk", bytes(body))


def _beats_per_bar(chart):
    beats, beat_type = chart["time"]
    # ticks in one bar, counting a beat of beat_type as a quarter-note fraction
    return int(round(beats * (4.0 / beat_type) * TPQ))


def to_midi(chart):
    """The chart as Standard MIDI File bytes."""
    chart = normalise(chart)
    tpb = _beats_per_bar(chart)
    fifths = theory.fifths(chart["key"], chart["minor"])
    total_bars = len(chart["bars"])

    # ---- conductor
    beats, beat_type = chart["time"]
    conductor = [
        (0, _meta(0x51, struct.pack(">I", int(round(60_000_000 / chart["tempo"])))[1:])),
        (0, _meta(0x58, bytes([beats, {1: 0, 2: 1, 4: 2, 8: 3}[beat_type], 24, 8]))),
        (0, _meta(0x59, bytes([fifths & 0xFF, 1 if chart["minor"] else 0]))),
    ]
    tracks = [_track(conductor, "Conductor")]

    # ---- count-in: one bar of clicks before bar 1
    click = []
    ticks_per_click = tpb // max(1, beats)
    for b in range(beats):
        note = NOTE_ACCENT if b == 0 else NOTE_CICK
        t = b * ticks_per_click
        click.append((t, bytes([0x90 | CH_DRUM, note, 100])))
        click.append((t + ticks_per_click // 2, bytes([0x80 | CH_DRUM, note, 0])))
    tracks.append(_track(click, "Click"))

    # ---- harmony and bass: bar b of the tune starts after the count-in bar
    harmony, bass = [], []
    for i, bar in enumerate(chart["bars"]):
        bar0 = (1 + i) * tpb
        cells = sorted(bar["cells"], key=lambda c: c["beat"])
        groups = []
        for cell in cells:
            if groups and groups[-1][0] == cell["beat"]:
                groups[-1][1].append(cell)
            else:
                groups.append((cell["beat"], [cell]))
        for k, (beat, grp) in enumerate(groups):
            start = bar0 + (beat - 1) * TPQ
            nxt = groups[k + 1][0] if k + 1 < len(groups) else beats + 1
            length = max(1, (nxt - beat)) * TPQ
            chord = grp[0]["chord"]
            root = chord.split("/")[0][:1] + (chord.split("/")[0][1:2]
                                              if chord.split("/")[0][1:2] in ("#", "b") else "")
            offsets = theory.voicing(chord)
            if offsets and theory.pitch_class(root) is not None:
                for off in offsets:
                    note = theory.midi_note(root, off, 4)
                    if note is None:
                        continue
                    harmony.append((start, bytes([0x90 | CH_HARMONY, note, 72])))
                    harmony.append((start + length - 6, bytes([0x80 | CH_HARMONY, note, 0])))
                bass.append((start, bytes([0x90 | CH_BASS,
                                           theory.midi_note(root, -12, 2) or 36, 84])))
                bass.append((start + length - 6, bytes([0x80 | CH_BASS,
                                                        theory.midi_note(root, -12, 2) or 36, 0])))
    tracks.append(_track(harmony, "Harmony"))
    tracks.append(_track(bass, "Bass"))

    header = _chunk(b"MThd", struct.pack(">HHH", 1, len(tracks), TPQ))
    return header + b"".join(tracks)
