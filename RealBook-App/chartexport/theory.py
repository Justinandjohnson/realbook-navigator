"""The little bit of music theory the exporters need, from the symbols alone.

No table of vendor data, no sound bank - just the note names the format uses,
the key signature a key implies, and a plain chord voicing for a MIDI or a
MusicXML stab.
"""
from __future__ import annotations

_PC = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "Fb": 4,
       "E#": 5, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9,
       "A#": 10, "Bb": 10, "B": 11, "Cb": 11, "B#": 0}

_STEP = {"C": 0, "D": 1, "E": 2, "F": 3, "G": 4, "A": 5, "B": 6}
_ALTER = {"C#": 1, "Db": -1, "D#": 1, "Eb": -1, "Fb": -1, "E#": 1,
          "F#": 1, "Gb": -1, "G#": 1, "Ab": -1, "A#": 1, "Bb": -1,
          "Cb": -1, "B#": 1}

_LETTER_FIFTHS = {"F": -1, "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5}


def pitch_class(root):
    """0-11 for a root spelling, or None when the text is not a note name."""
    if not root:
        return None
    if root in _PC:
        return _PC[root]
    letter = root[0]
    if letter in _LETTER_FIFTHS and len(root) > 1 and all(c in "#b" for c in root[1:]):
        acc = sum(1 if c == "#" else -1 for c in root[1:])
        return (_PC[letter] + acc) % 12
    return None


def split_root(root):
    """('C', 0) / ('E', -1) / ('F', 1); (None, 0) when it is not a note."""
    if not root:
        return None, 0
    if root in _ALTER:
        return root[0], _ALTER[root]
    letter = root[0]
    if letter in _LETTER_FIFTHS:
        if len(root) == 1:
            return letter, 0
        if all(c in "#b" for c in root[1:]):
            return letter, sum(1 if c == "#" else -1 for c in root[1:])
    return None, 0


def step_alter(root):
    """('E', -1) for 'Eb' - the step letter and its accidental."""
    letter, alter = split_root(root)
    return letter, alter


def fifths(key, minor=False):
    """The key-signature count a MusicXML ``<fifths>`` and a MIDI meta need."""
    letter, alter = split_root(key)
    if letter is None:
        return 0
    f = _LETTER_FIFTHS[letter] + 7 * alter - (3 if minor else 0)
    return max(-7, min(7, f))


def quality_kind(quality):
    """A coarse family for a chord quality: major, minor, dim, aug, sus, dom."""
    q = (quality or "").strip()
    if q.startswith("sus") or "sus" in q:
        return "sus"
    if (q.startswith("o") or q.startswith("dim") or q.startswith("°")
            or q in ("h", "h7", "h9", "ø", "ø7")
            or "7b5" in q and (q.startswith("-") or q.startswith("m"))):
        return "dim"
    if q.startswith("+") or q.startswith("aug") or q.endswith("#5") or q.endswith("7#5") or q.endswith("+5"):
        return "aug"
    if q.startswith("-") or q.startswith("m"):
        if not q.startswith("maj") and not q.startswith("MA") and not q.startswith("Ma"):
            return "minor"
    return "major"


def voicing(chord):
    """The semitone offsets above the root a stab plays: root, colour, fifth, 7th.

    Plain and honest: a triad plus the seventh when the symbol implies one.
    A style's real voicings and a synth's sound are band-playback's job, not
    this exporter's - this is the harmony the file carries so a DAW or a
    sequencer plays the right changes.
    """
    if not chord or chord in ("n", "x", "r", "p", "W"):
        return []
    head = chord.split("/")[0]
    root = head[:1] + (head[1:2] if head[1:2] in ("#", "b") else "")
    quality = head[len(root):]
    kind = quality_kind(quality)
    thirds = {"major": 4, "dom": 4, "minor": 3, "dim": 3, "aug": 4, "sus": 5}
    fifths_off = {"major": 7, "dom": 7, "minor": 7, "dim": 6, "aug": 8, "sus": 7}
    out = [0, thirds[kind], fifths_off[kind]]
    q = quality
    is_sixth = q in ("6", "-6", "m6", "min6", "69", "6/9", "-69", "m69", "-6/9", "m6/9")
    if is_sixth:
        out.append(9)
        if "9" in q:
            out.append(14)
    elif "o7" in q or "dim7" in q or "°7" in q:
        if "^7" in q:
            out.append(11)
        else:
            out.append(9)                       # a diminished seventh
    elif "7" in q or "^" in q or "Δ" in q or "h" in q or "ø" in q or "9" in q or "11" in q or "13" in q:
        if q.startswith("add") or q.startswith("madd") or q.startswith("-add"):
            out.append(14)
        elif ("^" in q or "Δ" in q or "maj" in q.lower() or "M7" in q or "M9" in q
              or "M13" in q or q.startswith("MA") or "-MA" in q or "mMA" in q):
            out.append(11)                      # a major seventh
        else:
            out.append(10)                      # a dominant/minor/half-dim seventh
    return sorted(set(out))


def midi_note(root, offset, octave=4):
    """MIDI number for a root at ``octave`` transposed by ``offset`` semitones."""
    pc = pitch_class(root)
    if pc is None:
        return None
    return 12 * (octave + 1) + pc + offset


# Which written key each player's instrument reads, as (diatonic steps,
# semitones) above concert pitch. This is the app's own table: the audio routes
# in server.py carry the same one, and a test asserts the two never drift.
# A horn in E flat reads a minor third up, a B flat horn a major second up, an
# F horn a perfect fifth up; a concert instrument (C, bass clef) does not move.
INSTRUMENT_INTERVAL = {
    "C": (0, 0),
    "BassClef": (0, 0),
    "Bb": (1, 2),
    "Eb": (5, 9),
    "F": (4, 7),
}

_LETTERS = ("C", "D", "E", "F", "G", "A", "B")
_LETTER_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def _shift_root(root, steps, semis):
    """One root spelling into the key ``steps`` letters and ``semis`` up.

    The new note is spelled by its LETTER first and then given whatever
    accidental lands on the right pitch, so E flat moves to a written E flat
    rather than to a D sharp. Anything that is not a note name is left alone.
    """
    letter, alter = step_alter(root)
    if letter is None:
        return root
    pc = (pitch_class(root) + semis) % 12
    li = (_LETTERS.index(letter) + steps) % 7
    new_letter = _LETTERS[li]
    acc = (pc - _LETTER_PC[new_letter]) % 12
    if acc > 6:
        acc -= 12
    if acc == 1:
        return new_letter + "#"
    if acc == -1:
        return new_letter + "b"
    if acc == 2:
        return new_letter + "##"
    if acc == -2:
        return new_letter + "bb"
    return new_letter


def shift_symbol(symbol, steps, semis):
    """One chord symbol into the key ``steps`` letters and ``semis`` up.

    The quality passes through verbatim; a slash bass note moves with the root.
    A symbol that is not a chord (an empty cell, a rest) comes back unchanged,
    so an exporter never invents a chord out of a blank.
    """
    if not symbol:
        return symbol
    head = symbol.split("/")[0]
    root = head[:1] + (head[1:2] if head[1:2] in ("#", "b") else "")
    quality = head[len(root):]
    if pitch_class(root) is None:
        return symbol
    out = _shift_root(root, steps, semis)
    if "/" in symbol:
        _, _, bass = symbol.rpartition("/")
        bhead = bass.split("/")[0]
        broot = bhead[:1] + (bhead[1:2] if bhead[1:2] in ("#", "b") else "")
        if pitch_class(broot) is None:
            return out + quality + "/" + bass
        return out + quality + "/" + _shift_root(broot, steps, semis) + bass[len(broot):]
    return out + quality
