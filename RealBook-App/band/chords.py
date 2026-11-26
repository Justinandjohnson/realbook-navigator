"""Chord symbols to pitches.

A chart cell carries a chord token (``Cmaj7``, ``F#m7b5``, ``Bb7/Ab`` …). The engine
needs pitches, so this module turns a token into a root, a set of intervals and an
optional slash bass, then voices them to MIDI notes. An unrecognised token returns
``None`` — the caller skips the cell, the bar is left as it was, and the render still
completes. It never invents a chord.

Everything is our own content: the interval tables are the ordinary music theory of a
lead sheet, not any vendor's style or voicing data.
"""

import re

SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
_LETTER = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

# Quality keyword -> intervals (semitones from the root). Curated for lead-sheet jazz;
# the generic parse below covers numbered extensions such as 9/11/13 and alterations.
_QUALITY = {
    "": (0, 4, 7), "maj": (0, 4, 7), "major": (0, 4, 7), "M": (0, 4, 7),
    "m": (0, 3, 7), "min": (0, 3, 7), "minor": (0, 3, 7), "-": (0, 3, 7),
    "5": (0, 7),
    "dim": (0, 3, 6), "o": (0, 3, 6), "°": (0, 3, 6),
    "dim7": (0, 3, 6, 9), "o7": (0, 3, 6, 9),
    "aug": (0, 4, 8), "+": (0, 4, 8),
    "sus": (0, 5, 7), "sus4": (0, 5, 7), "sus2": (0, 2, 7),
    "6": (0, 4, 7, 9), "maj6": (0, 4, 7, 9),
    "m6": (0, 3, 7, 9), "min6": (0, 3, 7, 9),
    "7": (0, 4, 7, 10), "dom7": (0, 4, 7, 10),
    "maj7": (0, 4, 7, 11), "M7": (0, 4, 7, 11), "Δ": (0, 4, 7, 11), "Δ7": (0, 4, 7, 11),
    "m7": (0, 3, 7, 10), "min7": (0, 3, 7, 10), "-7": (0, 3, 7, 10),
    "m7b5": (0, 3, 6, 10), "m7-5": (0, 3, 6, 10), "min7b5": (0, 3, 6, 10), "ø": (0, 3, 6, 10),
    "mM7": (0, 3, 7, 11), "mmaj7": (0, 3, 7, 11), "mΔ7": (0, 3, 7, 11),
    "7sus4": (0, 5, 7, 10), "7sus": (0, 5, 7, 10),
    "9": (0, 4, 7, 10, 14), "maj9": (0, 4, 7, 11, 14), "M9": (0, 4, 7, 11, 14),
    "m9": (0, 3, 7, 10, 14), "min9": (0, 3, 7, 10, 14),
    "6/9": (0, 4, 7, 9, 14), "69": (0, 4, 7, 9, 14),
    "11": (0, 4, 7, 10, 14, 17), "m11": (0, 3, 7, 10, 14, 17),
    "13": (0, 4, 7, 10, 14, 21), "maj13": (0, 4, 7, 11, 14, 21), "m13": (0, 3, 7, 10, 14, 21),
    "7b9": (0, 4, 7, 10, 13), "7#9": (0, 4, 7, 10, 15),
    "7b5": (0, 4, 6, 10), "7#5": (0, 4, 8, 10), "7+5": (0, 4, 8, 10),
    "7#11": (0, 4, 7, 10, 18), "maj7#11": (0, 4, 7, 11, 18), "M7#11": (0, 4, 7, 11, 18),
    "7b13": (0, 4, 7, 10, 20), "9#11": (0, 4, 7, 10, 14, 18),
    "alt": (0, 4, 8, 10, 13), "7alt": (0, 4, 8, 10, 13),
    "add9": (0, 4, 7, 14), "madd9": (0, 3, 7, 14),
    "maj7#5": (0, 4, 8, 11), "7#9b13": (0, 4, 7, 10, 15, 20),
}

_UNICODE = {"♯": "#", "♭": "b", "−": "-", "–": "-", "Δ": "Δ", "ø": "ø", "°": "°",
            "△": "Δ", "dom": "7"}
_TOKEN = re.compile(r"^\s*([A-Ga-g])([#b]?)(.*?)\s*$")
_ROOT_OK = re.compile(r"^([A-Ga-g])([#b]?)$")


class Chord:
    __slots__ = ("root", "intervals", "bass", "token")

    def __init__(self, root, intervals, bass=None, token=""):
        self.root = root            # pitch class 0..11
        self.intervals = tuple(intervals)
        self.bass = bass            # pitch class of a slash bass, or None
        self.token = token

    def __repr__(self):
        name = SHARP[self.root % 12]
        return f"<Chord {name} {self.intervals}{'/' + SHARP[self.bass] if self.bass is not None else ''}>"


def note_pc(name):
    """'Bb' -> 10, 'F#' -> 6, 'C' -> 0. None if it is not a note name."""
    m = _ROOT_OK.match(name or "")
    if not m:
        return None
    pc = _LETTER[m.group(1).upper()]
    if m.group(2) == "#":
        pc += 1
    elif m.group(2) == "b":
        pc -= 1
    return pc % 12


def _normalise(s):
    for a, b in _UNICODE.items():
        s = s.replace(a, b)
    return s.strip()


def _quality_intervals(rest):
    rest = _normalise(rest)
    if rest in _QUALITY:
        return _QUALITY[rest]
    # Generic: a quality keyword, then optional extension digits and alterations.
    for key in ("maj", "min", "dim", "aug", "sus", "m", "M", "-", "o", "+", "Δ"):
        if rest.startswith(key) and key:
            base = _QUALITY.get(key)
            tail = rest[len(key):]
            if base is None:
                continue
            extra = _extras(tail)
            if extra is None:
                continue
            return tuple(base) + extra
    return None


def _extras(tail):
    """Turn a trailing '7', '9', '7b9', '13' … into extra interval semitones."""
    if tail == "":
        return ()
    out = []
    m = re.match(r"^(\d*)", tail)
    ext = m.group(1)
    tail = tail[len(ext):]
    if ext:
        n = int(ext)
        table = {6: 9, 7: 10, 9: 14, 11: 17, 13: 21, 2: 2, 4: 5}
        if n in (5,):
            pass
        elif n in table:
            # a bare 7 after maj/min is the seventh; 6 is the sixth
            out.append(table[n])
        else:
            return None
    # alterations: b5 #5 b9 #9 b13 #11 b6 etc.
    for a in re.findall(r"([#b])(\d+)", tail):
        acc, deg = a[0], int(a[1])
        base = {5: 6, 6: 8, 7: 9, 9: 1, 11: 6, 13: 8}.get(deg)
        if base is None:
            return None
        out.append(base if acc == "b" else base + (1 if deg not in (7,) else 0))
    return tuple(out)


def parse(token):
    """A chord token -> Chord, or None when it cannot be read."""
    if token is None:
        return None
    t = _normalise(str(token))
    if not t or t in ("-", "N.C.", "NC", "n.c.", "%"):
        return None
    bass = None
    if "/" in t:
        head, tail = t.rsplit("/", 1)
        bass = note_pc(tail)
        if bass is None:
            # not a slash chord (e.g. "6/9") — put it back and try as a quality
            head, tail = t, ""
            if _quality_intervals(t) is None:
                return None
        t = head
    m = _TOKEN.match(t)
    if not m:
        return None
    root = note_pc(m.group(1) + m.group(2))
    if root is None:
        return None
    iv = _quality_intervals(m.group(3))
    if iv is None:
        return None
    return Chord(root, iv, bass, token=str(token))


# ---- voicing -----------------------------------------------------------------------

def _place(pcs, low, high):
    """One MIDI note per pitch class, close position in [low, high]."""
    notes = []
    for pc in pcs:
        m = low + ((pc - low) % 12)
        while m <= high:
            notes.append(m)
            break
    notes = sorted(set(notes))
    return notes


def voice(chord, low=55, high=79, rootless=True):
    """Chord tones as MIDI notes in [low, high].

    Rootless by default (a bass is playing the root): for a chord of four or more
    tones the root is dropped so the third and seventh carry the harmony.
    """
    iv = list(chord.intervals)
    pcs = []
    for i in iv:
        pc = (chord.root + i) % 12
        if pc not in pcs:
            pcs.append(pc)
    if rootless and len(pcs) >= 4:
        r = chord.root % 12
        if pcs and pcs[0] == r:
            pcs = pcs[1:]
        elif r in pcs and pcs.count(r) == 1 and len(pcs) >= 4:
            pcs = [p for p in pcs if p != r] or pcs
    return _place(pcs, low, high)


def bass_note(chord, degree, low=28, high=52):
    """A bass note for a chord: degree 0 = root, 7 = fifth, -1 = a semitone below the
    root (a walking approach), -2 = a whole tone below; or the slash bass on beat 1."""
    if degree == "bass":
        pc = chord.root if chord.bass is None else chord.bass
    elif degree == "approach":
        pc = (chord.root + (chord.intervals[1] if len(chord.intervals) > 1 else 4) - 1) % 12
    elif degree == "fifth":
        pc = (chord.root + 7) % 12
    else:
        pc = (chord.root + int(degree)) % 12
    return low + ((pc - low) % 12)


def chord_tones(chord):
    """The pitch classes of a chord, root first."""
    out = []
    for i in chord.intervals:
        pc = (chord.root + i) % 12
        if pc not in out:
            out.append(pc)
    return out
