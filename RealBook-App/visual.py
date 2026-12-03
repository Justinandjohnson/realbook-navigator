"""One deterministic picture of a chord, a scale or an interval.

The app already draws fingerings and opens notation, but a chord symbol, a scale
in a key, or an interval had no single picture, so it was explained in words.
This module draws one: EVERY visual carries both

* a **piano keyboard** - two octaves, middle C marked, the tones filled with the
  root in the accent colour; and
* a **staff** - five lines, a treble clef area, a note head for every tone placed
  at the height its diatonic step puts it, accidentals written beside the head.

Every note is labelled by name. The spelling is the movement the MIDI export
uses (``chartexport.theory``), so a picture and an exported part name the same
notes. The same input always produces the same bytes: nothing here reads the
clock or a random source, so identical arguments give an identical string.
"""
from __future__ import annotations

from chartexport import theory

KINDS = ("chord", "arpeggio", "scale", "interval", "notes")

# The plain word for each chord tone, keyed by how many LETTERS it sits above
# the root. This is the ELI15 layer: a player who does not read "C^7" still
# understands "root, 3rd, 5th, 7th".
_DEGREE_NAME = {0: "root", 1: "9th", 2: "3rd", 3: "11th", 4: "5th",
                5: "13th", 6: "7th", 7: "octave", 8: "9th"}

_LETTERS = ("C", "D", "E", "F", "G", "A", "B")
_LETTER_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

# How many LETTERS each chord tone sits above the root. A tone's offset (from
# ``theory.voicing``) maps to the degree that spells it: the third is two letters
# up, the fifth four, the seventh six, a ninth eight - so the note head lands on
# the right line or space and the accidental falls out of the pitch.
_CHORD_STEPS = {0: 0, 3: 2, 4: 2, 5: 3, 6: 4, 7: 4, 8: 4, 9: 5, 10: 6, 11: 6, 14: 8}

# A scale's semitone recipe from its root; one letter per degree.
_SCALES = {
    "major": (0, 2, 4, 5, 7, 9, 11, 12),
    "minor": (0, 2, 3, 5, 7, 8, 10, 12),
}

# An interval's (semitones, letters) above the root. Both the shorthand a player
# writes (P5, b3, #4) and the plain word are accepted.
_INTERVALS = {
    "P1": (0, 0), "1": (0, 0), "unison": (0, 0),
    "m2": (1, 1), "b2": (1, 1),
    "M2": (2, 1), "2": (2, 1),
    "m3": (3, 2), "b3": (3, 2),
    "M3": (4, 2), "3": (4, 2),
    "P4": (5, 3), "4": (5, 3),
    "A4": (6, 3), "#4": (6, 3), "tritone": (6, 3), "d5": (6, 4), "b5": (6, 4),
    "P5": (7, 4), "5": (7, 4),
    "A5": (8, 4), "#5": (8, 4), "m6": (8, 5), "b6": (8, 5),
    "M6": (9, 5), "6": (9, 5),
    "m7": (10, 6), "b7": (10, 6),
    "M7": (11, 6), "7": (11, 6),
    "P8": (12, 7), "8": (12, 7), "octave": (12, 7),
}

# A few plain-word spellings mapped onto the table above.
_INTERVAL_WORDS = {
    "minor second": "m2", "major second": "M2",
    "minor third": "m3", "major third": "M3",
    "perfect fourth": "P4", "augmented fourth": "A4", "tritone": "A4",
    "diminished fifth": "d5", "perfect fifth": "P5",
    "minor sixth": "m6", "major sixth": "M6",
    "minor seventh": "m7", "major seventh": "M7", "octave": "P8",
}

_ACCIDENTAL = {2: "##", 1: "#", 0: "", -1: "b", -2: "bb"}
_ACCIDENTAL_GLYPH = {2: "\u266f\u266f", 1: "\u266f", 0: "",
                     -1: "\u266d", -2: "\u266d\u266d"}

# White-key order within an octave, and where a black key sits (the white key it
# follows). Both by pitch class.
_WHITE_OFFSET = {0: 0, 2: 1, 4: 2, 5: 3, 7: 4, 9: 5, 11: 6}
_BLACK_AFTER = {1: 0, 3: 1, 6: 3, 8: 4, 10: 5}

_ACCENT = "#e08a00"      # the root
_TONE = "#2f6fed"        # the other tones
_LINE = "#333333"
_INK = "#111111"


def _esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _acc(alter):
    return _ACCIDENTAL.get(alter, "")


def _glyph(alter):
    return _ACCIDENTAL_GLYPH.get(alter, "")


def _spell(root, letters_up, semis, octave):
    """The written note ``letters_up`` letters and ``semis`` semitones above root.

    The letter is chosen first and the accidental then makes the pitch right, so
    a flat spells as a flat rather than a sharp. Returns ``(letter, alter,
    octave)`` or ``None`` when ``root`` is not a note name.
    """
    letter, _alter = theory.split_root(root)
    if letter is None:
        return None
    target = (theory.pitch_class(root) + semis) % 12
    li = (_LETTERS.index(letter) + letters_up) % 7
    up = (_LETTERS.index(letter) + letters_up) // 7
    new_letter = _LETTERS[li]
    alter = (target - _LETTER_PC[new_letter]) % 12
    if alter > 6:
        alter -= 12
    return new_letter, alter, octave + up


def _note(letter, alter, octave):
    name = "%s%s%d" % (letter, _acc(alter), octave)
    pc = (_LETTER_PC[letter] + alter) % 12
    return {"letter": letter, "alter": alter, "octave": octave, "name": name,
            "pc": pc, "midi": 12 * (octave + 1) + pc}


def _chord(value, move):
    sym = theory.shift_symbol(str(value).strip(), *move)
    head = sym.split("/")[0]
    root = head[:2] if len(head) > 1 and head[1] in "#b" else head[:1]
    if theory.pitch_class(root) is None:
        raise ValueError(
            "%r is not a chord I can draw - give a chord symbol like F#-7 or Bb^7." % (value,))
    offsets = theory.voicing(sym)
    if not offsets:
        raise ValueError(
            "%r is not a chord I can draw - give a chord symbol like F#-7 or Bb^7." % (value,))
    notes = []
    for off in offsets:
        steps = _CHORD_STEPS.get(off)
        if steps is None:
            steps = int(round(off * 7 / 12.0))
        sp = _spell(root, steps, off, 4)
        if sp is not None:
            notes.append(_note(*sp))
    if not notes:
        raise ValueError("%r is not a chord I can draw." % (value,))
    return notes, sym, offsets


def _degree(offset):
    """The plain word for a chord tone: root, 3rd, 5th, 7th, 9th."""
    steps = _CHORD_STEPS.get(offset)
    if steps is None:
        steps = int(round(offset * 7 / 12.0))
    return _DEGREE_NAME.get(steps, "%d semitones up" % offset)


def _arpeggio(value, move):
    """A chord's tones in order - the shape a player actually practises."""
    notes, sym, offsets = _chord(value, move)
    degrees = [_degree(off) for off in offsets[:len(notes)]]
    return notes, sym, degrees


def _notes(value):
    """An explicit list of written notes, kept exactly as the coach named them.

    No transposition here on purpose: these are already the player's written
    notes, so moving them again would show the wrong ones.
    """
    text = (str(value or "").replace(",", " ").replace("\u266f", "#")
            .replace("\u266d", "b"))
    toks = text.split()
    if not toks:
        raise ValueError("Give me notes to draw, like 'D4 F#4 A4 C5'.")
    out = []
    for tok in toks:
        root = tok[:2] if len(tok) > 1 and tok[1] in "#b" else tok[:1]
        if theory.pitch_class(root) is None:
            raise ValueError(
                "%r is not a note - give written notes like D4 F#4 A4 C5." % (tok,))
        rest = tok[len(root):]
        if rest == "":
            octave = 4
        else:
            try:
                octave = int(rest)
            except ValueError:
                raise ValueError(
                    "%r is not a note - give written notes like D4 F#4 A4 C5." % (tok,))
        letter, alter = theory.split_root(root)
        out.append(_note(letter, alter, octave))
    return out, " ".join(n["name"] for n in out)


def _scale(value, move, minor):
    toks = str(value).strip().replace(",", " ").split()
    if not toks:
        raise ValueError("Give a scale like 'Bb major' or 'F# minor'.")
    root = toks[0]
    if theory.pitch_class(root) is None:
        raise ValueError(
            "%r is not a scale I can draw - give a root and a mode, like 'Bb major'." % (value,))
    mode = None
    for t in toks[1:]:
        tl = t.lower()
        if tl.startswith("min") or tl == "moll" or tl == "m":
            mode = "minor"
        elif tl.startswith("maj"):
            mode = "major"
    if mode is None:
        mode = "minor" if minor else "major"
    offsets = _SCALES[mode]
    moved = theory.shift_symbol(root, *move)
    notes = []
    for i, semis in enumerate(offsets):
        sp = _spell(moved, i, semis, 4)
        if sp is not None:
            notes.append(_note(*sp))
    return notes, "%s %s" % (moved, mode)


def _interval(value, move):
    text = str(value).strip()
    toks = text.split()
    if len(toks) >= 2 and theory.pitch_class(toks[0]) is not None:
        root, token = toks[0], " ".join(toks[1:])
    else:
        root, token = "C", text
    key = None
    for cand in (token, token[:1].upper() + token[1:]):
        if cand in _INTERVALS:
            key = cand
            break
    if key is None:
        key = _INTERVAL_WORDS.get(token.lower()) or _INTERVAL_WORDS.get(text.lower())
    if key is None or theory.pitch_class(root) is None:
        raise ValueError(
            "%r is not an interval I can draw - try 'C P5', 'Bb m3' or 'major seventh'." % (value,))
    semis, letters_up = _INTERVALS[key]
    moved = theory.shift_symbol(root, *move)
    notes = [_note(*_spell(moved, 0, 0, 4)), _note(*_spell(moved, letters_up, semis, 4))]
    return notes, "%s %s" % (moved, key)


def _fold(midi):
    """A pitch folded into the two octaves the keyboard draws (C4..B5)."""
    while midi < 60:
        midi += 12
    while midi > 83:
        midi -= 12
    return midi


# ---- keyboard geometry -----------------------------------------------------
_KEY_X, _KEY_Y, _KEY_W, _KEY_H = 30, 74, 36, 88       # 14 white keys, C4..B5
_BLACK_W, _BLACK_H = 22, 54

# ---- staff geometry --------------------------------------------------------
# Five lines, bottom line E4. Each diatonic step is half a line space.
_LINE_X0, _LINE_X1 = 26, 534
_LINE0_Y, _LINE_GAP = 250, 10                        # E4 at y=250, F5 at y=210
_E4_DIATONIC = 4 * 7 + 2


def _staff_y(diatonic):
    return _LINE0_Y - (diatonic - _E4_DIATONIC) * (_LINE_GAP // 2)


def _wrap(text, width=92):
    """A caption broken into lines that fit the 560px picture."""
    words, lines, line = str(text).split(), [], ""
    for w in words:
        if line and len(line) + 1 + len(w) > width:
            lines.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    if line:
        lines.append(line)
    return lines or [""]


def _draw(kind, label, notes, instrument, degrees=None, caption=None):
    white_fill, white_name = {}, {}
    black_fill, black_name = {}, {}
    for j, n in enumerate(notes):
        colour = _ACCENT if j == 0 else _TONE
        midi = _fold(n["midi"])
        pc, oct_index = midi % 12, (midi - 60) // 12
        if pc in _WHITE_OFFSET:
            i = oct_index * 7 + _WHITE_OFFSET[pc]
            white_fill[i] = colour
            white_name[i] = n["name"]
        else:
            i = oct_index * 7 + _BLACK_AFTER[pc]
            black_fill[i] = colour
            black_name[i] = n["name"]

    cap_lines = _wrap(caption) if caption else []
    height = 344 + (20 + 16 * (len(cap_lines) - 1) if cap_lines else 0)
    parts = []
    parts.append(
        '<svg xmlns="http://www.w3.org/2000/svg" width="560" height="%d" '
        'viewBox="0 0 560 %d" font-family="Georgia, serif">' % (height, height))
    parts.append('<rect x="0" y="0" width="560" height="%d" fill="#ffffff"/>' % height)
    parts.append('<text x="28" y="34" font-size="19" fill="%s">%s</text>'
                 % (_INK, _esc(label)))
    parts.append('<text x="28" y="55" font-size="12" fill="#666666">%s for %s</text>'
                 % (_esc(kind), _esc(instrument)))

    # ---- the piano keyboard
    for i in range(14):
        x = _KEY_X + i * _KEY_W
        fill = white_fill.get(i, "#ffffff")
        stroke = _ACCENT if i == 0 else _LINE
        width = 2.5 if i == 0 else 1
        parts.append('<rect x="%d" y="%d" width="%d" height="%d" fill="%s" '
                     'stroke="%s" stroke-width="%s"/>'
                     % (x, _KEY_Y, _KEY_W, _KEY_H, fill, stroke, width))
        if i in white_name:
            parts.append('<text x="%d" y="%d" font-size="11" text-anchor="middle" '
                         'fill="#ffffff">%s</text>'
                         % (x + _KEY_W // 2, _KEY_Y + _KEY_H - 8,
                            _esc(white_name[i].replace("#", "\u266f").replace("b", "\u266d"))))
    for oct_index in (0, 1):
        for pc, after in _BLACK_AFTER.items():
            i = oct_index * 7 + after
            x = _KEY_X + (i + 1) * _KEY_W - _BLACK_W // 2
            fill = "#1f2937"
            name = ""
            if i in black_fill:
                fill = black_fill[i]
                name = black_name[i]
            parts.append('<rect x="%d" y="%d" width="%d" height="%d" fill="%s" '
                         'stroke="#000000" stroke-width="1"/>'
                         % (x, _KEY_Y, _BLACK_W, _BLACK_H, fill))
            if name:
                parts.append('<text x="%d" y="%d" font-size="10" text-anchor="middle" '
                             'fill="#ffffff">%s</text>'
                             % (x + _BLACK_W // 2, _KEY_Y + _BLACK_H - 6,
                                _esc(name.replace("#", "\u266f").replace("b", "\u266d"))))
    parts.append('<text x="%d" y="%d" font-size="11" text-anchor="middle" fill="%s">'
                 'middle C</text>' % (_KEY_X + _KEY_W // 2, _KEY_Y + _KEY_H + 15, _ACCENT))

    # ---- the staff
    for k in range(5):
        y = _LINE0_Y - k * _LINE_GAP
        parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" '
                     'stroke-width="1.2"/>' % (_LINE_X0, y, _LINE_X1, y, _LINE))
    parts.append('<text x="34" y="%d" font-size="82" fill="%s">\U0001D11E</text>'
                 % (_LINE0_Y + 8, _INK))

    n = len(notes)
    left, right = 96, 500
    spacing = (right - left) / (n - 1) if n > 1 else 0
    for i, note in enumerate(notes):
        x = left + i * spacing
        d = note["octave"] * 7 + _LETTERS.index(note["letter"])
        y = _staff_y(d)
        if y <= _LINE0_Y - 2 * _LINE_GAP or y >= _LINE0_Y + 2 * _LINE_GAP:
            parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" '
                         'stroke-width="1.2"/>'
                         % (x - 12, y, x + 12, y, _LINE))
        if note["alter"] != 0:
            parts.append('<text x="%d" y="%d" font-size="20" fill="%s">%s</text>'
                         % (x - 20, y + 7, _INK, _glyph(note["alter"])))
        colour = _ACCENT if i == 0 else _INK
        parts.append('<ellipse cx="%d" cy="%d" rx="6.5" ry="4.6" fill="%s" '
                     'transform="rotate(-18 %d %d)"/>' % (x, y, colour, x, y))
        # a stem, up when the note sits below the middle line, else down
        if y >= _LINE0_Y - 2 * _LINE_GAP:
            parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" '
                         'stroke-width="1.4"/>' % (x + 6, y, x + 6, y - 34, colour))
        else:
            parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" '
                         'stroke-width="1.4"/>' % (x - 6, y, x - 6, y + 34, colour))
        parts.append('<text x="%d" y="310" font-size="12" text-anchor="middle" '
                     'fill="%s">%s</text>'
                     % (x, colour, _esc(note["name"].replace("#", "\u266f").replace("b", "\u266d"))))
        if degrees and i < len(degrees):
            parts.append('<text x="%d" y="324" font-size="10" text-anchor="middle" '
                         'fill="#666666">%s</text>' % (x, _esc(degrees[i])))

    # The names are already under the notes when the degrees are drawn, so the
    # legend line is only needed for the pictures that do not carry degrees.
    if not degrees:
        legend = " \u00b7 ".join(n["name"].replace("#", "\u266f").replace("b", "\u266d")
                                 for n in notes)
        parts.append('<text x="28" y="336" font-size="12" fill="#444444">Notes: %s</text>'
                     % _esc(legend))

    for i, line in enumerate(cap_lines):
        y = (344 if degrees else 356) + i * 16
        parts.append('<text x="28" y="%d" font-size="11.5" fill="#333333">%s</text>'
                     % (y, _esc(line)))
    parts.append('</svg>')
    return "\n".join(parts)


def svg(kind, value, instrument="C", minor=False):
    """A standalone SVG for ``kind`` and ``value``, in the player's written key.

    ``kind`` is one of ``chord``, ``scale`` or ``interval``. ``value`` is a chord
    symbol (``F#-7``), a scale (``Bb major``) or an interval (``C P5``). The
    notes are moved by ``theory.INSTRUMENT_INTERVAL`` so they agree with the MIDI
    export. An unreadable value raises ``ValueError`` with a sentence to show.
    """
    kind = str(kind or "").strip().lower()
    if kind not in KINDS:
        raise ValueError(
            "I can draw a %s - %r is none of those. Try chord, scale or interval."
            % (", ".join(KINDS[:-1]) + " or " + KINDS[-1], kind))
    notes, label, degrees, caption = _build(kind, value, instrument, minor)
    return _draw(kind, label, notes, instrument, degrees, caption)


def _build(kind, value, instrument, minor=False):
    """The notes and the words for one drawing.

    `svg()` and `notes_for()` both come through here, so the picture and the
    sound can never disagree: whatever is drawn is exactly what is played.
    Returns ``(notes, label, degrees, caption)``.
    """
    instrument = str(instrument or "C")
    move = theory.INSTRUMENT_INTERVAL.get(instrument, (0, 0))
    if kind not in KINDS:
        raise ValueError(
            "I can draw a %s - %r is none of those. Try chord, scale or interval."
            % (", ".join(KINDS[:-1]) + " or " + KINDS[-1], kind))
    if not str(value or "").strip():
        raise ValueError("Give me something to draw, like 'F#-7', 'Bb major' or 'C P5'.")
    degrees, caption = None, None
    if kind == "chord":
        notes, label, offsets = _chord(value, move)
        names = [(n["name"].replace("#", "\u266f").replace("b", "\u266d"),
                  _degree(o)) for n, o in zip(notes, offsets)]
        caption = ("%s is %d notes stacked: %s. An arpeggio plays them one at a time."
                   % (label, len(names),
                      ", ".join("%s (%s)" % pair for pair in names)))
    elif kind == "arpeggio":
        notes, label, degrees = _arpeggio(value, move)
        names = [(n["name"].replace("#", "\u266f").replace("b", "\u266d"), d)
                 for n, d in zip(notes, degrees)]
        caption = ("Play these one at a time: %s \u2014 that is the %s arpeggio (%s)."
                   % (" \u00b7 ".join(n for n, _d in names), label,
                      ", ".join(d for _n, d in names)))
    elif kind == "scale":
        notes, label = _scale(value, move, bool(minor))
    elif kind == "interval":
        notes, label = _interval(value, move)
    else:
        notes, label = _notes(value)
    return notes, label, degrees, caption


def notes_for(kind, value, instrument="C", minor=False):
    """What the drawing sounds like: the written notes, in order.

    The client moves these to concert pitch with the player's own interval, so
    an E flat horn hears the pitch its written notes actually make.
    """
    notes, label, _degrees, _caption = _build(
        str(kind or "").strip().lower(), value, instrument, minor)
    return {"label": label,
            "notes": [{"name": n["name"], "midi": n["midi"]} for n in notes]}

