"""A minimal Standard MIDI File writer.

Deliberately no third-party MIDI library: the arrangement engine emits a small,
exactly-controlled set of events (note on/off, program change, tempo, time and key
signature, master tuning), and a ~120-line writer is easier to prove correct than a
dependency we cannot ship. Standard MIDI File v1, 480 ticks per quarter note.

Ticks are absolute until `Track.data()`; events are sorted by (tick, priority, seq) so
a note-off always precedes a note-on at the same tick (no stuck or zero-length notes),
and meta events lead a track.
"""

import struct

PPQ = 480                      # ticks per quarter note; the division this engine emits

# ---- priorities: lower sorts first at the same tick -------------------------------
P_META = 0
P_PROGRAM = 1
P_NOTE_OFF = 2
P_NOTE_ON = 3
P_CC = 4


def vlq(n):
    """A MIDI variable-length quantity."""
    n = max(0, int(n))
    out = bytearray([n & 0x7F])
    n >>= 7
    while n:
        out.insert(0, (n & 0x7F) | 0x80)
        n >>= 7
    return bytes(out)


def _chunk(tag, data):
    return tag + struct.pack(">I", len(data)) + data


class Track:
    def __init__(self, name):
        self.name = name
        self._events = []          # (tick, priority, seq, bytes)
        self._seq = 0

    def _add(self, tick, priority, data):
        self._events.append((max(0, int(round(tick))), priority, self._seq, bytes(data)))
        self._seq += 1

    # ---- meta ----------------------------------------------------------------------
    def _meta(self, tick, mtype, payload):
        self._add(tick, P_META, b"\xFF" + bytes([mtype]) + vlq(len(payload)) + bytes(payload))

    def track_name(self, text, tick=0):
        self._meta(tick, 0x03, str(text).encode("utf-8", "replace")[:127])

    def tempo(self, tick, bpm):
        us = int(round(60_000_000 / float(bpm)))
        self._meta(tick, 0x51, struct.pack(">I", us)[1:])

    def time_signature(self, tick, num, den_pow2=2):
        self._meta(tick, 0x58, bytes([num & 0xFF, den_pow2 & 0xFF, 24, 8]))

    def key_signature(self, tick, sharps, minor=False):
        self._meta(tick, 0x59, struct.pack(">b", sharps) + bytes([1 if minor else 0]))

    def text(self, tick, s):
        self._meta(tick, 0x01, str(s).encode("utf-8", "replace"))

    def end_of_track(self, tick):
        self._meta(tick, 0x2F, b"")

    # ---- channel voice --------------------------------------------------------------
    def program(self, tick, ch, prog):
        self._add(tick, P_PROGRAM, bytes([0xC0 | (ch & 0x0F), prog & 0x7F]))

    def note(self, tick, ch, note, vel, dur_ticks):
        note = int(note)
        if not (0 <= note <= 127):
            return
        vel = max(1, min(127, int(vel)))
        self._add(tick, P_NOTE_ON, bytes([0x90 | (ch & 0x0F), note, vel]))
        self._add(tick + max(1, int(round(dur_ticks))), P_NOTE_OFF,
                  bytes([0x80 | (ch & 0x0F), note, 0x40]))

    def control(self, tick, ch, cc, val):
        self._add(tick, P_CC, bytes([0xB0 | (ch & 0x0F), cc & 0x7F, max(0, min(127, int(val)))]))

    def master_tuning(self, tick, ch, cents):
        """GM master tuning, coarse (RPN 0x0002) plus fine (RPN 0x0001), so any A4 in
        the 415–466 Hz window is exact. Coarse: 0x40 = 0 semitones. Fine: 8192 = 0 cents,
        ~0.0061 cents per step over the +/- 100 cent range."""
        whole = int(cents / 100.0)                     # truncate toward zero
        rem = cents - whole * 100.0
        coarse = max(0, min(127, 0x40 + whole))
        steps = max(0, min(16383, int(round(8192 + (rem / 100.0) * 8192.0))))
        fmsb, flsb = (steps >> 7) & 0x7F, steps & 0x7F
        # coarse tuning
        self.control(tick, ch, 101, 0)
        self.control(tick, ch, 100, 2)
        self.control(tick, ch, 6, coarse)
        self.control(tick, ch, 38, 0)
        # fine tuning
        self.control(tick, ch, 101, 0)
        self.control(tick, ch, 100, 1)
        self.control(tick, ch, 6, fmsb)
        self.control(tick, ch, 38, flsb)
        # RPN null
        self.control(tick, ch, 101, 127)
        self.control(tick, ch, 100, 127)

    def data(self):
        out = bytearray()
        last = 0
        for tick, _prio, _seq, blob in sorted(self._events, key=lambda e: (e[0], e[1], e[2])):
            out += vlq(tick - last)
            out += blob
            last = tick
        out += vlq(0) + b"\xFF\x2F\x00"       # end of track
        return _chunk(b"MTrk", bytes(out))


class MidiFile:
    def __init__(self, ppq=PPQ):
        self.ppq = ppq
        self.tracks = []

    def track(self, name):
        t = Track(name)
        self.tracks.append(t)
        return t

    def data(self):
        header = _chunk(b"MThd", struct.pack(">HHH", 1, len(self.tracks), self.ppq))
        return header + b"".join(t.data() for t in self.tracks)
