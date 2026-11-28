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
    "^": (0, 4, 7, 11), "^7": (0, 4, 7, 11), "MA7": (0, 4, 7, 11), "Ma7": (0, 4, 7, 11),
    "m7": (0, 3, 7, 10), "min7": (0, 3, 7, 10), "-7": (0, 3, 7, 10), "mi7": (0, 3, 7, 10), "MI7": (0, 3, 7, 10),
    "m7b5": (0, 3, 6, 10), "m7-5": (0, 3, 6, 10), "min7b5": (0, 3, 6, 10), "ø": (0, 3, 6, 10), "ø7": (0, 3, 6, 10),
    "h": (0, 3, 6, 10), "h7": (0, 3, 6, 10), "h9": (0, 3, 6, 10, 14), "-7b5": (0, 3, 6, 10), "mi7b5": (0, 3, 6, 10),
    "mM7": (0, 3, 7, 11), "mmaj7": (0, 3, 7, 11), "mΔ7": (0, 3, 7, 11), "-^7": (0, 3, 7, 11), "m^7": (0, 3, 7, 11), "-maj7": (0, 3, 7, 11), "-MA7": (0, 3, 7, 11), "o^7": (0, 3, 6, 11),
    "7sus4": (0, 5, 7, 10), "7sus": (0, 5, 7, 10), "sus7": (0, 5, 7, 10), "9sus": (0, 5, 7, 10, 14), "9sus4": (0, 5, 7, 10, 14), "13sus": (0, 5, 7, 10, 14, 21), "13sus4": (0, 5, 7, 10, 14, 21), "7sus2": (0, 2, 7, 10),
    "9": (0, 4, 7, 10, 14), "maj9": (0, 4, 7, 11, 14), "M9": (0, 4, 7, 11, 14), "^9": (0, 4, 7, 11, 14), "MA9": (0, 4, 7, 11, 14),
    "m9": (0, 3, 7, 10, 14), "min9": (0, 3, 7, 10, 14), "-9": (0, 3, 7, 10, 14), "mi9": (0, 3, 7, 10, 14), "-^9": (0, 3, 7, 11, 14), "m^9": (0, 3, 7, 11, 14),
    "6/9": (0, 4, 7, 9, 14), "69": (0, 4, 7, 9, 14), "-6": (0, 3, 7, 9), "m6/9": (0, 3, 7, 9, 14), "-6/9": (0, 3, 7, 9, 14), "m69": (0, 3, 7, 9, 14), "-69": (0, 3, 7, 9, 14),
    "11": (0, 4, 7, 10, 14, 17), "m11": (0, 3, 7, 10, 14, 17), "-11": (0, 3, 7, 10, 14, 17), "mi11": (0, 3, 7, 10, 14, 17), "^11": (0, 4, 7, 11, 14, 17), "maj11": (0, 4, 7, 11, 14, 17),
    "13": (0, 4, 7, 10, 14, 21), "maj13": (0, 4, 7, 11, 14, 21), "^13": (0, 4, 7, 11, 14, 21), "MA13": (0, 4, 7, 11, 14, 21), "m13": (0, 3, 7, 10, 14, 21), "-13": (0, 3, 7, 10, 14, 21),
    "7b9": (0, 4, 7, 10, 13), "7#9": (0, 4, 7, 10, 15),
    "7b5": (0, 4, 6, 10), "7#5": (0, 4, 8, 10), "7+5": (0, 4, 8, 10), "+7": (0, 4, 8, 10), "aug7": (0, 4, 8, 10),
    "7#11": (0, 4, 7, 10, 18), "maj7#11": (0, 4, 7, 11, 18), "M7#11": (0, 4, 7, 11, 18), "^7#11": (0, 4, 7, 11, 18), "MA7#11": (0, 4, 7, 11, 18),
    "7b13": (0, 4, 7, 10, 20), "9#11": (0, 4, 7, 10, 14, 18), "13#11": (0, 4, 7, 10, 14, 18, 21), "13b9": (0, 4, 7, 10, 13, 21), "9b5": (0, 4, 6, 10, 14), "9#5": (0, 4, 8, 10, 14),
    "alt": (0, 4, 8, 10, 13), "7alt": (0, 4, 8, 10, 13),
    "add9": (0, 4, 7, 14), "madd9": (0, 3, 7, 14), "-add9": (0, 3, 7, 14),
    "maj7#5": (0, 4, 8, 11), "^7#5": (0, 4, 8, 11), "7#9b13": (0, 4, 7, 10, 15, 20), "7b9b13": (0, 4, 7, 10, 13, 20), "7b9#9": (0, 4, 7, 10, 13, 15), "7b9#11": (0, 4, 7, 10, 13, 18), "7#9#11": (0, 4, 7, 10, 15, 18), "7#9#5": (0, 4, 8, 10, 15), "7b9#5": (0, 4, 8, 10, 13), "7b9b5": (0, 4, 6, 10, 13), "7#9b5": (0, 4, 6, 10, 15),
}

_UNICODE = {"♯": "#", "♭": "b", "−": "-", "–": "-", "Δ": "Δ", "ø": "ø", "°": "°",
            "△": "Δ", "dom": "7"}
_TOKEN = re.compile(r"^\s*([A-Ga-g])([#bBb]?)(.*?)\s*$")
_ROOT_OK = re.compile(r"^([A-Ga-g])([#bBb]?)$")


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
    elif m.group(2) in ("b", "B"):
        pc -= 1
    return pc % 12


def _normalise(s):
    for a, b in _UNICODE.items():
        s = s.replace(a, b)
    s = s.strip()
    # Normalise MI(MA7) / m(maj7) / -(MA7) before stripping parentheses
    s = re.sub(r"(?i)(?:mi|min|m|-)\s*\(\s*(?:ma|maj|M|\^|Δ)\s*(7|9|13)?\s*\)", lambda m: "mM" + (m.group(1) or "7"), s)
    # Normalise 7(11) -> 11, 7(9) -> 9, 7(13) -> 13, (alt.) -> alt
    s = re.sub(r"(?i)\(\s*alt\.?\s*\)", "alt", s)
    s = re.sub(r"7\(\s*(9|11|13)\s*\)", r"\1", s)
    # Strip parentheses around alterations like 7(#9), 7(b9,b13), m7(b5)
    s = re.sub(r"\(([^()]*)\)", lambda m: m.group(1).replace(",", "").replace(" ", ""), s)
    return s


def _quality_intervals(rest):
    rest = _normalise(rest)
    if rest in _QUALITY:
        return _QUALITY[rest]
    # Normalise Real Book / iReal Pro shorthand before fallback prefix matching:
    canon = rest
    canon = re.sub(r"^(?i:ma|maj)(?=[0-9#b]|$)", "maj", canon)
    canon = re.sub(r"^(?i:mi|min)(?=[0-9#b^ΔM]|$)", "m", canon)
    canon = re.sub(r"\^(\d+)", r"maj\1", canon)
    canon = re.sub(r"\^$", "maj7", canon)
    if canon in _QUALITY:
        return _QUALITY[canon]
    # Generic: a quality keyword, then optional extension digits and alterations.
    for src in (rest, canon):
        for key in ("mmaj", "mM", "-maj", "-^", "m^", "maj", "min", "dim", "aug", "sus", "m", "M", "-", "o", "°", "+", "Δ", "^", "h", "ø", ""):
            if src.startswith(key):
                if key in ("mmaj", "mM", "-maj", "-^", "m^"):
                    base = (0, 3, 7)
                    is_maj7 = True
                elif key in ("maj", "M", "Δ", "^"):
                    base = (0, 4, 7)
                    is_maj7 = True
                elif key in ("h", "ø"):
                    base = (0, 3, 6)
                    is_maj7 = False
                elif key in ("dim", "o", "°"):
                    base = (0, 3, 6)
                    is_maj7 = "dim"
                else:
                    base = _QUALITY.get(key)
                    is_maj7 = False
                tail = src[len(key):]
                if base is None:
                    continue
                extra = _extras(tail, is_maj7=is_maj7)
                if extra is None:
                    continue
                # If an alteration in extra modifies the 5th (6 or 8), drop the natural 5th (7)
                if (6 in extra or 8 in extra) and 7 in base:
                    base = tuple(x for x in base if x != 7)
                return tuple(base) + extra
    return None


def _extras(tail, is_maj7=False):
    """Turn a trailing '7', '9', '7b9', '13' … into extra interval semitones."""
    if tail == "":
        return (11,) if is_maj7 is True else ()
    out = []
    if tail.startswith("sus4") or tail.startswith("sus"):
        tail = re.sub(r"^sus4?", "", tail)
        out.append(5)
    m = re.match(r"^(\d+)", tail)
    ext = m.group(1) if m else ""
    tail = tail[len(ext):]
    if tail.startswith("sus4") or tail.startswith("sus"):
        tail = re.sub(r"^sus4?", "", tail)
        out.append(5)
    if ext:
        n = int(ext)
        sev = 11 if is_maj7 is True else (9 if is_maj7 == "dim" else 10)
        table = {6: (9,), 7: (sev,), 9: (sev, 14), 11: (sev, 14, 17), 13: (sev, 14, 21), 69: (9, 14), 2: (2,), 4: (5,)}
        if n in (5,):
            pass
        elif n in table:
            out.extend(table[n])
        else:
            return None
    # alterations: b5 #5 +5 -5 b9 #9 +9 -9 b13 #11 b6 add9 etc.
    rest_tail = re.sub(r"add9", "#14", tail)
    rest_tail = re.sub(r"alt", "b9#5", rest_tail)
    for a in re.findall(r"([#b+\-])(\d+)", rest_tail):
        acc, deg = a[0], int(a[1])
        if deg == 14:
            out.append(14)
            continue
        base = {5: 7, 6: 9, 7: 10, 9: 14, 11: 17, 13: 21}.get(deg)
        if base is None:
            return None
        out.append(base - 1 if acc in ("b", "-") else base + 1)
    # Reject truly unknown garbage letters that weren't alterations/sus/add/alt
    cleaned = re.sub(r"(?:add9|alt|sus4?|sus2|[#b+\-]\d+|/6/9|/9)", "", tail).strip()
    if cleaned:
        return None
    return tuple(out)


def parse(token):
    """A chord token -> Chord, or None when it cannot be read."""
    if token is None:
        return None
    t = _normalise(str(token))
    if not t or t in ("-", "N.C.", "NC", "n.c.", "%"):
        return None
    bass = None
    if "/" in t and not t.endswith("6/9"):
        head, tail = t.rsplit("/", 1)
        bass = note_pc(tail)
        if bass is None:
            # not a slash chord (e.g. "6/9") — put it back and try as a quality
            m0 = _TOKEN.match(t)
            if not m0 or _quality_intervals(m0.group(3)) is None:
                return None
            head = t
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
