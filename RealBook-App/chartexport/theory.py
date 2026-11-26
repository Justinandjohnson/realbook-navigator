"""The little bit of music theory the exporters need, from the symbols alone.

No table of vendor data, no sound bank - just the note names the format uses,
the key signature a key implies, and a plain chord voicing for a MIDI or a
MusicXML stab.
"""
from __future__ import annotations

_PC = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5,
       "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10,
       "Bb": 10, "B": 11}

_STEP = {"C": 0, "D": 1, "E": 2, "F": 3, "G": 4, "A": 5, "B": 6}
_ALTER = {"C#": 1, "Db": -1, "D#": 1, "Eb": -1, "F#": 1, "Gb": -1, "G#": 1,
          "Ab": -1, "A#": 1, "Bb": -1}


def pitch_class(root):
    """0-11 for a root spelling, or None when the text is not a note name."""
    return _PC.get(root)


def split_root(root):
    """('C', 0) / ('E', -1) / ('F', 1); (None, 0) when it is not a note."""
    if not root:
        return None, 0
    return root[0], _ALTER.get(root, 0)


def step_alter(root):
    """('E', -1) for 'Eb' - the step letter and its accidental."""
    letter, alter = split_root(root)
    return letter, alter


def fifths(key, minor=False):
    """The key-signature count a MusicXML ``<fifths>`` and a MIDI meta need."""
    pc = pitch_class(key)
    if pc is None:
        return 0
    maj = (pc + 3) % 12 if minor else pc
    return ((maj * 7 + 6) % 12) - 6


def quality_kind(quality):
    """A coarse family for a chord quality: major, minor, dim, aug, sus, dom."""
    q = quality or ""
    if q.startswith("sus") or "sus" in q:
        return "sus"
    if q.startswith("o") or q in ("h", "h7", "h9"):
        return "dim"
    if q.startswith("+") or q.endswith("#5") or q.endswith("7#5"):
        return "aug"
    if q.startswith("-") or q.startswith("min"):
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
    if "7" in q or "^7" in q or "h7" in q or "o7" in q or "9" in q or "13" in q:
        if q.startswith("^"):
            out.append(11)                      # a major seventh
        else:
            out.append(10)                      # a dominant/minor seventh
    return sorted(set(out))


def midi_note(root, offset, octave=4):
    """MIDI number for a root at ``octave`` transposed by ``offset`` semitones."""
    pc = pitch_class(root)
    if pc is None:
        return None
    return 12 * (octave + 1) + pc + offset
