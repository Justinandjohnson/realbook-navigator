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

from .model import ChartError, canonical_chord, normalise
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
    """A track from ``(tick, bytes)`` events, delta-encoded, closed with EOT.

    The track name meta carries its own delta-time byte. It was written without
    one - the file opened with 0xff where a delta-time belongs - which is not a
    legal SMF track and is what a strict importer (Logic, a DAW) would refuse.
    The first event of a track must be preceded by its delta, so it is here.
    """
    body = bytearray(b"\x00" + _meta(0x03, name.encode("utf-8")))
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


# The parts a player can ask for by name. "sax" and "horn" are the same part:
# the tune's changes voiced as guide tones where a horn reads, in the player's
# own written key. A chart carries changes, not a horn line, so the part IS the
# changes - which is what a player loads into a DAW to solo over or build on.
PARTS = ("sax", "horn", "piano", "bass")
_PARTS_WRITTEN = "sax (or horn), piano and bass"

# A part plays in the register its player reads: guide tones around C5 for a
# horn or a piano, the root down where a bass reads it.
_PART_PROGRAM = {"sax": 65, "horn": 65, "piano": 0, "bass": 32}
_PART_OCTAVE = {"sax": 4, "horn": 4, "piano": 4, "bass": 2}


def _move_for(instrument):
    """The (steps, semitones) a player's instrument reads above concert pitch."""
    name = instrument or "C"
    if name not in theory.INSTRUMENT_INTERVAL:
        raise ChartError(
            "%r is not an instrument this app writes for (it knows %s)"
            % (name, ", ".join(sorted(theory.INSTRUMENT_INTERVAL))))
    return theory.INSTRUMENT_INTERVAL[name]


def _groups(bar):
    """A bar's cells grouped by beat, in order, as [(beat, [cell, ...]), ...]."""
    groups = []
    for cell in sorted(bar["cells"], key=lambda c: c["beat"]):
        if groups and groups[-1][0] == cell["beat"]:
            groups[-1][1].append(cell)
        else:
            groups.append((cell["beat"], [cell]))
    return groups


def _root_of(chord):
    """The root spelling of a chord symbol, accidentals included ('Bb', 'F#')."""
    head = chord.split("/")[0]
    return head[:1] + (head[1:2] if head[1:2] in ("#", "b") else "")


def _marker_text(symbol):
    """A written chord symbol as canonical text, or the symbol as it came."""
    try:
        return canonical_chord(symbol)
    except Exception:
        return symbol


def _part_midi(chart, part, instrument):
    """One player's part: a conductor track and exactly one musical track.

    The part is the tune's changes in the named instrument's written key, with
    a marker on each bar holding that bar's written chord symbol so the file
    reads in a DAW. No count-in and no other instrument: nothing to mute.
    """
    name = (part or "").strip().lower()
    if name not in PARTS:
        raise ChartError(
            "%r is not a part this app writes (it writes %s)"
            % (part, _PARTS_WRITTEN))
    steps, semis = _move_for(instrument)
    tpb = _beats_per_bar(chart)
    written_key = theory.shift_symbol(chart["key"], steps, semis)
    fifths = theory.fifths(written_key, chart["minor"])

    beats, beat_type = chart["time"]
    conductor = [
        (0, _meta(0x51, struct.pack(">I", int(round(60_000_000 / chart["tempo"])))[1:])),
        (0, _meta(0x58, bytes([beats, {1: 0, 2: 1, 4: 2, 8: 3}[beat_type], 24, 8]))),
        (0, _meta(0x59, bytes([fifths & 0xFF, 1 if chart["minor"] else 0]))),
    ]
    tracks = [_track(conductor, "Conductor")]

    channel = CH_HARMONY
    octave = _PART_OCTAVE[name]
    unit = int(round((4.0 / beat_type) * TPQ))
    events = [(0, bytes([0xC0 | channel, _PART_PROGRAM[name]]))]
    for i, bar in enumerate(chart["bars"]):
        bar0 = i * tpb                      # bar 1 is the first bar, no count-in
        for beat, grp in _groups(bar):
            start = bar0 + (beat - 1) * unit
            written = theory.shift_symbol(grp[0]["chord"], steps, semis)
            events.append((start, _meta(0x06, _marker_text(written).encode("utf-8"))))
            root = _root_of(written)
            if theory.pitch_class(root) is None:
                continue
            nxt = _next_beat(bar, beat, beats)
            length = max(1, nxt - beat) * unit
            # Written pitch is the concert note moved UP by the instrument's own
            # interval, so an E flat horn reads a major sixth above the piano rather
            # than the same pitch class an octave down. The marker already carries the
            # respelled symbol; the notes are the concert voicing raised by ``semis``.
            raw_chord = grp[0]["chord"]
            concert_root = _root_of(raw_chord)
            if name == "bass":
                bass_root = concert_root
                if "/" in raw_chord:
                    _, _, bpart = raw_chord.rpartition("/")
                    cand = _root_of(bpart)
                    if theory.pitch_class(cand) is not None:
                        bass_root = cand
                base = theory.midi_note(bass_root, -12, 2) or 36
                note = base + semis
                if 0 <= note <= 127:
                    events.append((start, bytes([0x90 | channel, note, 84])))
                    events.append((start + length - 6, bytes([0x80 | channel, note, 0])))
            else:
                for off in theory.voicing(raw_chord):
                    base = theory.midi_note(concert_root, off, octave)
                    if base is None:
                        continue
                    note = base + semis
                    if not 0 <= note <= 127:
                        continue
                    events.append((start, bytes([0x90 | channel, note, 80])))
                    events.append((start + length - 6, bytes([0x80 | channel, note, 0])))
    tracks.append(_track(events, name.capitalize()))
    header = _chunk(b"MThd", struct.pack(">HHH", 1, len(tracks), TPQ))
    return header + b"".join(tracks)


def _next_beat(bar, beat, beats):
    """The beat after `beat` in this bar, or the bar's end (beats + 1)."""
    later = [c["beat"] for c in bar["cells"] if c["beat"] > beat]
    return min(later) if later else beats + 1


def to_midi(chart, part=None, instrument=None):
    """The chart as Standard MIDI File bytes.

    With no `part` this is the whole chart, as it has always been: a conductor
    track, a count-in bar of clicks, and a harmony and a bass track over the
    written bars. Naming a `part` returns that one player's part instead, so it
    drops into another program with nothing to mute.
    """
    chart = normalise(chart)
    if part:
        return _part_midi(chart, part, instrument)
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
        unit = int(round((4.0 / beat_type) * TPQ))
        for k, (beat, grp) in enumerate(groups):
            start = bar0 + (beat - 1) * unit
            nxt = groups[k + 1][0] if k + 1 < len(groups) else beats + 1
            length = max(1, (nxt - beat)) * unit
            chord = grp[0]["chord"]
            root = chord.split("/")[0][:1] + (chord.split("/")[0][1:2]
                                              if chord.split("/")[0][1:2] in ("#", "b") else "")
            bass_root = root
            if "/" in chord:
                _, _, bpart = chord.rpartition("/")
                cand = bpart[:1] + (bpart[1:2] if bpart[1:2] in ("#", "b") else "")
                if theory.pitch_class(cand) is not None:
                    bass_root = cand
            offsets = theory.voicing(chord)
            if offsets and theory.pitch_class(root) is not None:
                for off in offsets:
                    note = theory.midi_note(root, off, 4)
                    if note is None:
                        continue
                    harmony.append((start, bytes([0x90 | CH_HARMONY, note, 72])))
                    harmony.append((start + length - 6, bytes([0x80 | CH_HARMONY, note, 0])))
                bass.append((start, bytes([0x90 | CH_BASS,
                                           theory.midi_note(bass_root, -12, 2) or 36, 84])))
                bass.append((start + length - 6, bytes([0x80 | CH_BASS,
                                                        theory.midi_note(bass_root, -12, 2) or 36, 0])))
    tracks.append(_track(harmony, "Harmony"))
    tracks.append(_track(bass, "Bass"))

    header = _chunk(b"MThd", struct.pack(">HHH", 1, len(tracks), TPQ))
    return header + b"".join(tracks)
