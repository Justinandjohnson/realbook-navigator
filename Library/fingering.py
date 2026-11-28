#!/usr/bin/env python3
"""Saxophone fingering dataset + schematic SVG renderer.

Standard library + PIL only.  Data comes from fingerings/sax.json.

CLI:
    fingering.py <note>          -> print the SVG for one note
    fingering.py --json <note>   -> print the JSON entry for one note
    fingering.py --chart         -> print the SVG for the whole chart grid
    fingering.py --list          -> print all covered notes
"""
import json
import os
import sys

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "fingerings", "sax.json")

_LETTERS = "CDEFGAB"
_ACC = {"": 0, "#": 1, "b": -1}


def load(path=None):
    """Load and return the parsed fingering JSON."""
    if path is None:
        path = DEFAULT_PATH
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def normalize(note):
    """Return the canonical note name for a case-insensitive input.

    Tolerates 'b'/'#' and unicode flat/sharp, e.g. 'bb3', 'c4', 'f#6', 'D♭6'.
    """
    s = note.strip()
    s = s.replace("♭", "b").replace("♯", "#")
    s = s.replace("flat", "b").replace("sharp", "#")
    if not s:
        return None
    letter = s[0].upper()
    if letter not in "ABCDEFG":
        return None
    i = 1
    acc = ""
    while i < len(s) and s[i] in "#b":
        acc += s[i]
        i += 1
    oct_ = s[i:]
    if not oct_.lstrip("-").isdigit():
        return None
    octv = int(oct_)
    # canonical accidental spelling (single)
    semis = _PC[letter] + sum(_ACC.get(c, 0) for c in acc)
    # pick the spelling that is in the data set where possible
    data = load()
    canon = letter + acc + str(octv)
    if canon in data["notes"]:
        return canon
    # try enharmonic respellings
    for c in data["notes"]:
        cl, cacc = c[0], c[1:-1]
        if _PC.get(cl, 99) + sum(_ACC.get(x, 0) for x in cacc) == semis and int(c[-1]) == octv:
            return c
    # fall back to normalized spelling
    if semis % 12 == _PC[letter] % 12 and not acc:
        return letter + acc + str(octv)
    return letter + acc + str(octv)


def fingering(note, instrument="saxophone"):
    """Return the dict entry for a written note (case-insensitive)."""
    data = load()
    canon = normalize(note)
    if canon is None or canon not in data["notes"]:
        raise KeyError("unknown note: %r" % (note,))
    return data["notes"][canon]


def octaves_for(note):
    """Every drawn note spelling the same pitch class, e.g. 'Bb' -> Bb3, Bb4, Bb5.

    A bare note cannot be answered with one guess: a saxophone fingering is not
    the same in every octave (low Bb uses the whole tube, Bb4 the bis key, Bb5 a
    side key), so the caller names the octaves instead of drawing the wrong one.
    Returns [] when the note already carries an octave, or is not a note at all.
    """
    s = str(note or "").strip().replace("\u266d", "b").replace("\u266f", "#")
    if not s or s[0].upper() not in "ABCDEFG":
        return []
    letter = s[0].upper()
    i = 1
    acc = ""
    while i < len(s) and s[i] in "#b":
        acc += s[i]
        i += 1
    if s[i:].lstrip("-").isdigit():
        return []
    semis = (_PC[letter] + sum(_ACC.get(c, 0) for c in acc)) % 12
    out = []
    for name in load()["notes"]:
        cl, cacc = name[0], name[1:-1]
        if (_PC.get(cl, 99) + sum(_ACC.get(x, 0) for x in cacc)) % 12 == semis:
            out.append(name)
    return sorted(out, key=lambda n: int("".join(ch for ch in n if ch.isdigit())))


def covered_notes():
    return list(load()["notes"].keys())


# ---------------------------------------------------------------------------
# Schematic rendering
# ---------------------------------------------------------------------------
# Every key is drawn at a fixed place in a stylised saxophone schematic:
#   palm keys across the top, left-hand column down the left,
#   right-hand column down the right, side keys along the right edge,
#   left/right pinky tables across the bottom.
# A pressed key is filled; an unpressed key is a hollow outline.

# keyId -> (x, y, shape)  shape: 'circle' | 'rect' | 'oval'
_LAYOUT = {
    "pEb": (60, 34, "oval"),
    "pD":  (100, 30, "oval"),
    "pF":  (140, 40, "oval"),

    "L1":  (70, 92, "circle"),
    "L2":  (70, 128, "circle"),
    "L3":  (70, 164, "circle"),
    "bis": (98, 110, "rect"),

    "R1":  (170, 128, "circle"),
    "R2":  (170, 164, "circle"),
    "R3":  (170, 200, "circle"),

    "sideE":  (206, 118, "oval"),
    "sideC":  (206, 144, "oval"),
    "sideBb": (206, 170, "oval"),
    "sideF#": (206, 196, "oval"),

    "G#":  (46, 224, "rect"),
    "C#":  (74, 224, "rect"),
    "B":   (102, 224, "rect"),
    "Bb":  (130, 224, "rect"),

    "Eb":  (150, 246, "rect"),
    "C":   (178, 246, "rect"),
}

# the octave thumb key is drawn as its own labelled glyph
_OCT = (16, 92, "rect")


def _key_xy(key):
    if key == "OCT":
        return _OCT
    return _LAYOUT.get(key)


def render_svg(note, instrument="saxophone", width=520):
    """Return a standalone SVG string drawing the schematic key diagram."""
    entry = fingering(note, instrument)
    pressed = set(entry["keys"])

    # scale from the ~240x290 schematic box to the requested width
    box_w, box_h = 240, 300
    scale = float(width) / box_w
    height = int(round(box_h * scale))

    parts = []
    parts.append(
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %.1f %.1f">' % (width, height, box_w, box_h)
    )
    parts.append('<rect x="0" y="0" width="%.1f" height="%.1f" fill="#ffffff"/>'
                 % (box_w, box_h))

    def draw(key):
        xy = _key_xy(key)
        if xy is None:
            return
        x, y, shape = xy
        on = key in pressed
        fill = "#111111" if on else "#ffffff"
        stroke = "#111111"
        if shape == "circle":
            parts.append('<circle cx="%.1f" cy="%.1f" r="11" fill="%s" '
                         'stroke="%s" stroke-width="2"/>' % (x, y, fill, stroke))
        elif shape == "rect":
            parts.append('<rect x="%.1f" y="%.1f" width="22" height="13" rx="4" '
                         'fill="%s" stroke="%s" stroke-width="2"/>'
                         % (x - 11, y - 6.5, fill, stroke))
        else:  # oval
            parts.append('<ellipse cx="%.1f" cy="%.1f" rx="13" ry="9" fill="%s" '
                         'stroke="%s" stroke-width="2"/>' % (x, y, fill, stroke))

    # draw OCT first (it is a special thumb key)
    draw("OCT")
    for k in _LAYOUT:
        draw(k)

    # small labels
    lbl = "#888888"
    parts.append('<text x="6" y="272" font-family="Helvetica,Arial,sans-serif" '
                 'font-size="11" fill="%s">holes filled = pressed</text>' % lbl)
    # caption with the note name
    parts.append('<text x="%.1f" y="290" text-anchor="middle" '
                 'font-family="Helvetica,Arial,sans-serif" font-size="16" '
                 'font-weight="bold" fill="#111111">%s</text>'
                 % (box_w / 2.0, _caption(entry)))
    parts.append('</svg>')
    return "".join(parts)


def _caption(entry):
    return entry["label"]


def chart_svg(instrument="saxophone"):
    """Return an SVG string laying out every covered note as a labelled grid."""
    data = load()
    notes = list(data["notes"].keys())
    cell_w, cell_h = 150.0, 210.0
    cols = 6
    rows = (len(notes) + cols - 1) // cols
    gap = 8.0
    width = cols * (cell_w + gap) + gap
    height = rows * (cell_h + gap) + gap + 34

    parts = []
    parts.append('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
                 'viewBox="0 0 %.1f %.1f">' % (int(width), int(height), width, height))
    parts.append('<rect x="0" y="0" width="%.1f" height="%.1f" fill="#ffffff"/>'
                 % (width, height))
    parts.append('<text x="%.1f" y="24" text-anchor="middle" '
                 'font-family="Helvetica,Arial,sans-serif" font-size="18" '
                 'font-weight="bold" fill="#111111">Saxophone — written fingerings '
                 '(Bb3–F6)</text>' % (width / 2.0,))

    for i, n in enumerate(notes):
        cx = gap + (i % cols) * (cell_w + gap)
        cy = 34 + gap + (i // cols) * (cell_h + gap)
        parts.append('<g transform="translate(%.1f,%.1f)">' % (cx, cy))
        parts.append('<rect x="0" y="0" width="%.1f" height="%.1f" fill="#fafafa" '
                     'stroke="#dddddd" stroke-width="1"/>' % (cell_w, cell_h))
        # inner mini-diagram
        parts.append(_mini_diagram(n, cell_w, cell_h))
        parts.append('</g>')
    parts.append('</svg>')
    return "".join(parts)


def _mini_diagram(note, cell_w, cell_h):
    entry = load()["notes"][note]
    pressed = set(entry["keys"])
    s = 0.5  # schematic is ~240 wide -> ~120 wide; centre it
    ox = (cell_w - 240 * s) / 2.0 + 6
    oy = 18
    out = ['<g transform="translate(%.1f,%.1f) scale(%.2f)">' % (ox, oy, s)]
    for key in ["OCT"] + list(_LAYOUT):
        xy = _key_xy(key)
        if xy is None:
            continue
        x, y, shape = xy
        on = key in pressed
        fill = "#111111" if on else "#ffffff"
        if shape == "circle":
            out.append('<circle cx="%.1f" cy="%.1f" r="11" fill="%s" stroke="#111" stroke-width="2"/>' % (x, y, fill))
        elif shape == "rect":
            out.append('<rect x="%.1f" y="%.1f" width="22" height="13" rx="4" fill="%s" stroke="#111" stroke-width="2"/>' % (x - 11, y - 6.5, fill))
        else:
            out.append('<ellipse cx="%.1f" cy="%.1f" rx="13" ry="9" fill="%s" stroke="#111" stroke-width="2"/>' % (x, y, fill))
    out.append('<text x="120" y="292" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" font-size="15" font-weight="bold" fill="#111">%s</text>' % entry["label"])
    out.append('</g>')
    return "".join(out)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv):
    if not argv:
        print(__doc__)
        return 1
    arg = argv[0]
    if arg == "--chart":
        sys.stdout.write(chart_svg())
        return 0
    if arg == "--list":
        for n in covered_notes():
            print(n)
        return 0
    if arg == "--json":
        if len(argv) < 2:
            print("usage: fingering.py --json <note>")
            return 1
        print(json.dumps(fingering(argv[1]), indent=2, ensure_ascii=False))
        return 0
    sys.stdout.write(render_svg(arg))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
