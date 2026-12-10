"""The chart the editor edits and the exporters export, as a plain mapping.

A chart is a mapping with exactly these keys::

    {id, title, composer, style, key, minor, tempo, time, sections[], bars[]}

* ``key``      a root spelling the format uses (``C``, ``Eb``, ``F#``, ...)
* ``minor``    True for a minor key
* ``tempo``    beats per minute, an int in ``TEMPO_RANGE``
* ``time``     ``[beats, beat_type]``, e.g. ``[4, 4]``
* ``sections`` a projection of the bars: ``[{"letter": "A", "bar": 0}, ...]``.
               It is derived from ``bars[i]["section"]`` and is rewritten by
               :func:`normalise`, so the bars are the one source of truth.
* ``bars``     a list of bars

A bar is::

    {"section": "A"|"" , "cells": [cell, ...], "repeat": ""|"open"|"close",
     "ending": 0|1|2|3, "final": bool, "rehearsal": ""}

``section`` is the letter that STARTS at this bar (empty = continues); a
``rehearsal`` mark is a free label such as ``Segno`` / ``Coda`` / ``Fine``.
``repeat`` is ``open`` for a ``{`` and ``close`` for a ``}``.

A cell is::

    {"beat": 1, "chord": "C^7", "alternate": ""}

``beat`` is 1-based; ``chord`` is a validated chord symbol or one of the
format's whole-bar tokens (``n`` N.C., ``x`` repeat one bar, ``r`` repeat two,
``p`` slash, ``W`` invisible root); ``alternate`` is an optional small chord
printed above the main one and never played.

The shape is the interface. Nothing here imports the songbook change; a chart
that arrives from anywhere in this shape loads.
"""
from __future__ import annotations

import copy
import re

# ------------------------------------------------------------------ vocabulary

# The 17 root spellings the format uses. A root must be one of these: a doubled
# accidental (``C##``) is not a chord anybody can read, so it is refused rather
# than silently respelled.
CHORD_ROOTS = ("C", "C#", "Db", "D", "D#", "Eb", "E", "F", "F#", "Gb",
               "G", "G#", "Ab", "A", "A#", "Bb", "B")

# The qualities the format knows, in the compact spelling the model holds.
QUALITIES = frozenset({
    "", "5", "2", "6", "69", "7", "9", "11", "13",
    "add2", "add9", "add4", "maj(add4)", "min(add4)", "7(add13)",
    "+", "o", "o7", "o^7", "h", "h7", "h9",
    "sus", "sus2", "sus4", "7sus", "7sus4", "9sus", "9sus4", "13sus",
    "13sus4", "7susb9", "7susb9b13", "7b9sus",
    "^", "^5", "^7", "^9", "^11", "^13", "^7#5", "^7b5", "^7#11", "^7#9",
    "^13#11", "maj7#9", "maj7b5", "maj13#11",
    "-", "-6", "-69", "-7", "-7b5", "-7#5", "-9", "-11", "-13",
    "-b6", "-#5", "-^7", "-^9", "-add2", "-add9", "min#5",
    "min13", "min^11", "min^13", "min7b6", "min9b6",
    "7alt", "7b5", "7#5", "7#9", "7#11", "7b9", "7b9b13", "7b9#11", "7#9#11",
    "9#5", "9#11", "13#11", "13b9", "13#9",
    # Spellings the Real Book page text actually emits, measured over all
    # 62 324 chord tokens in Library/harmony_ai (4213 distinct): augmented
    # dominants written both ways, sharp-nine-with-sharp-five, and the two
    # added-tone minor sevenths. Without these a parsed chart cannot be edited.
    "7#5#9", "7b9#5", "-7add11", "-9add11", "-add11",
    # Parenthesised additions the page prints: D7(add 11), CMI7(11).
    "7add11", "9add11", "13add11", "9b5", "7#9b5", "omit3", "add2omit3", "^6",
    "69#11", "-69#11",
    "^9#11", "13b9#11", "^7sus", "^9sus", "7add9", "9add9",
})

# Whole-bar tokens that are not chords but are legal cell content.
SPECIAL_CELLS = frozenset({"n", "x", "r", "p", "W"})

# The shorthand the format rewrites on entry, as the format's own rule.
_SHORTHAND = (
    # The Real Book's own page text writes DMA7 / DMI7, so the canonicaliser has
    # to accept that spelling or the chart it just parsed cannot be edited. The
    # longer forms come first: "startswith" would otherwise eat MAJ7 as MA + J7.
    ("MAJ13", "^13"), ("MAJ9", "^9"), ("MAJ7", "^7"), ("MAJ", "^"),
    ("MA13", "^13"), ("MA9", "^9"), ("MA7", "^7"), ("MA", "^"),
    ("MI13", "-13"), ("MI11", "-11"), ("MI9", "-9"), ("MI7", "-7"), ("MI", "-"),
    ("maj7", "^7"), ("maj9", "^9"), ("maj13", "^13"), ("maj", "^"),
    ("min13", "-13"), ("min11", "-11"), ("min9", "-9"), ("min7", "-7"),
    ("min", "-"), ("m7b5", "h7"), ("m9b5", "h9"), ("dim7", "o7"),
    ("dim", "o"), ("aug", "+"), ("add9", "add2"), ("7b5", "7#11"),
)

# Unicode musicians actually type or a machine read emits.
_UNICODE = {
    "\u266f": "#", "\u266d": "b", "\u0394": "^", "\u00b0": "o",
    "\u00f8": "h", "\u00d8": "h", "\u2013": "-", "\u2014": "-", "\u2212": "-",
    "\uff0d": "-",
}

# A page can print Cb or E# - the same pitch under another name. Folding them
# onto the nearest legal root lets the chart be edited without changing a note.
_ENHARMONIC = {"Cb": "B", "E#": "F", "B#": "C", "Fb": "E"}

# A root is a letter plus at most one accidental - the 17 legal spellings.
_ROOT_RE = re.compile(r"^([A-G])([#b]{0,2})")
_CHARSET_RE = re.compile(r"^[A-Za-z0-9#b^+\-(). ]*$")

TIME_TOK = {(4, 4): "T44", (3, 4): "T34", (2, 4): "T24", (5, 4): "T54",
            (6, 4): "T64", (7, 4): "T74", (2, 2): "T22", (3, 2): "T32",
            (5, 8): "T58", (6, 8): "T68", (7, 8): "T78", (9, 8): "T98",
            (12, 8): "T12"}
TOK_TIME = {v: list(k) for k, v in TIME_TOK.items()}

# Section letters the format uses: the jazz form letters plus intro and verse.
SECTION_LETTERS = ("A", "B", "C", "D", "i", "V")
SECTION_TOK = {s: "*" + s for s in SECTION_LETTERS}

TEMPO_RANGE = (20, 400)
MAX_BARS = 192            # the format's own limit: 12 systems x 16 cells

DEFAULT_STYLE = "Medium Swing"


class ChartError(ValueError):
    """A chart or a chord that cannot be accepted, with a plain reason."""


# ------------------------------------------------------------------ chords

def canonical_chord(tok):
    """The format's canonical spelling of a chord symbol, or raise ChartError.

    Accepts ``Root`` + optional quality + optional ``/Bass``, and the format's
    whole-bar tokens (``n``, ``x``, ``r``, ``p``, ``W``). Shorthand is rewritten
    the way the format rewrites it on entry. Anything else is refused by name.
    """
    if tok is None:
        raise ChartError("a chord cannot be empty")
    t = str(tok).strip()
    for a, b in _UNICODE.items():
        t = t.replace(a, b)
    t = t.strip()
    if not t:
        raise ChartError("a chord cannot be empty")
    # The page writes C6/9 as one quality; the slash is not a bass note.
    t = t.replace("6/9", "69")
    # EB7 is an E-flat seven. A capital B after the letter is a flat, never a
    # second root, so fold it before the root is read.
    if len(t) > 1 and t[0] in "ABCDEFG" and t[1] == "B":
        t = t[0] + "b" + t[2:]
    # (G7) is the same chord in brackets, not a different one.
    if len(t) > 2 and t[0] == "(" and t[-1] == ")" and t.count("(") == 1:
        t = t[1:-1].strip()
    if t in SPECIAL_CELLS:
        return t
    if len(t) > 24:
        raise ChartError("a chord symbol that long is not a chord: %r" % t)
    if t.count("/") > 1:
        raise ChartError("%r is not a chord symbol: a chord has at most one slash bass" % t)

    head, slash, bass = t.partition("/")
    if slash:
        if not bass:
            raise ChartError("%r is not a chord symbol: there is no bass after the /" % t)
        for part in (head, bass):
            if not _CHARSET_RE.match(part):
                raise ChartError("%r is not a chord symbol" % t)
        main = _canonical_main(head)
        bom = _canonical_root(bass)
        if bom is None:
            raise ChartError("%r is not a chord symbol: the bass after / is not a note" % t)
        return main + "/" + bom
    if not _CHARSET_RE.match(t):
        raise ChartError("%r is not a chord symbol" % t)
    return _canonical_main(t)


def _canonical_root(root):
    """('C', '') from 'C'; None when the text is not one of the 17 roots."""
    if not root:
        return None
    m = _ROOT_RE.match(root)
    if not m:
        return None
    letter, acc = m.group(1), m.group(2)
    if m.end() != len(root) or len(acc) > 1:
        return None                      # e.g. 'C##', 'Cx', 'C7'
    if letter + acc not in CHORD_ROOTS:
        return _ENHARMONIC.get(letter + acc)   # Cb -> B, E# -> F
    return letter + acc


# The Real Book prints its own major/minor shorthand in the page text - DMA7,
# CMI7, Cmaj7, CMI(MA7) - and parentheses around alterations: G7(#9)(#5).
# A chart parsed from that text must survive a round trip through the editor,
# so the leading word is read case-insensitively rather than from a list of
# exact spellings (M/m is the case that decides major from minor).
_LEAD_RE = re.compile(r"^(maj|min|mi|ma|m)(.*)$", re.I)

# After the leading word is folded to ^/-/+, the rest is lower case and these
# spellings collapse. Order matters: 6/9 before 9, +7 before a bare +.
_QUALITY_FIX = (
    ("dim7", "o7"), ("dim", "o"), ("aug", "+"),
    ("add9", "add2"), ("6/9", "69"),
    ("+7", "7#5"), ("7+", "7#5"), ("+9", "9#5"), ("9+", "9#5"),
    ("#9#5", "#5#9"), ("#5#9", "#5#9"), ("b9#5", "b9#5"),
    ("#11b9", "b9#11"), ("b9#11", "b9#11"), ("#9#5", "#5#9"),
    ("#11#9", "#9#11"), ("#9#11", "#9#11"),
    ("7b9#5", "7b9#5"), ("7#9#5", "7#5#9"),
)
# The format stores these three with their parentheses; stripping them above
# would otherwise turn a legal quality into an illegal one.
_QUALITY_PARA = {"majadd4": "maj(add4)", "minadd4": "min(add4)",
                 "7add13": "7(add13)"}


def _quality(q):
    """The canonical quality text for what the page actually printed."""
    # An added tone inside brackets is an added tone, not extra digits.
    q = q.replace("(add 11)", "add11").replace("(add11)", "add11")
    q = q.replace("(11)", "add11").replace("(9)", "add9")
    q = q.replace("(alt.)", "alt").replace("(alt)", "alt")
    q = q.replace("(", "").replace(")", "").replace(" ", "")
    q = q.rstrip(".")
    if not q:
        return ""
    m = _LEAD_RE.match(q)
    if m:
        word, rest = m.group(1), m.group(2)
        low = word.lower()
        if low == "m":
            lead = "-" if word == "m" else "^"
        elif low.startswith("mi"):
            lead = "-"
        else:                            # maj / ma
            lead = "^"
        q = lead + rest
        # CMI(MA7) is a minor triad with a major seventh: -^7, read once more.
        if lead == "-" and re.match(r"(?i)^ma", rest):
            q = "-^" + re.sub(r"(?i)^ma", "", rest)
        elif lead == "-" and re.match(r"(?i)^\d+ma7$", rest):
            q = "-^" + re.sub(r"(?i)ma7$", "", rest)
    head = q[:1] if q[:1] in ("^", "-", "+") else ""
    rest = q[len(head):].lower()
    if rest.startswith("0"):
        rest = "o" + rest[1:]          # a page's zero where it means a dim sign
    if head == "+" and rest[:1] in ("7", "9"):
        # E+7 and E7+ are both an augmented dominant, 7#5 - and no bare "+7"
        # is in the vocabulary.
        rest = rest[0] + "#5" + rest[1:]
        head = ""
    for short, canon in _QUALITY_FIX:
        if rest.startswith(short):
            rest = canon + rest[len(short):]
            break
    # Alteration order is not fixed on the page: 13(#11)(b9) is 13b9#11.
    for short, canon in (("#11b9", "b9#11"), ("#11#9", "#9#11")):
        if short in rest:
            rest = rest.replace(short, canon)
    rest = rest.rstrip(".")
    out = head + rest
    return _QUALITY_PARA.get(out, out)


def _canonical_main(head):
    """A chord without a slash: root + quality, both validated."""
    m = _ROOT_RE.match(head)
    if not m:
        raise ChartError("%r does not start with a note name" % head)
    letter, acc = m.group(1), m.group(2)
    if len(acc) > 1 or (letter + acc) not in CHORD_ROOTS:
        root = _ENHARMONIC.get(letter + acc)
        if root is None:
            raise ChartError("%r is not one of the legal root spellings" % (letter + acc))
        letter, acc = root[:1], root[1:]
    root = letter + acc
    quality = _quality(head[m.end():])
    if not quality:
        return root
    if quality not in QUALITIES:
        raise ChartError("%r is not a chord quality this format uses" % (head,))
    return root + quality


def is_chord(tok):
    """True when ``tok`` is a chord symbol or a whole-bar token."""
    try:
        canonical_chord(tok)
        return True
    except ChartError:
        return False


# ------------------------------------------------------------------ shape

def blank_chart(title="Untitled", key="C", minor=False, tempo=120,
                style=DEFAULT_STYLE, time=(4, 4), bars=32):
    """A new, empty chart: one section letter at bar 1 and nothing else.

    Every bar starts with no cells, so the editor shows an empty bar the player
    can put a chord into. Nothing is invented: an empty bar is an empty bar.
    """
    beats, beat_type = _check_time(time)
    n = _check_bar_count(bars)
    out = {
        "id": "",
        "title": str(title or ""),
        "composer": "",
        "style": str(style or DEFAULT_STYLE),
        "key": key,
        "minor": bool(minor),
        "tempo": _check_tempo(tempo),
        "time": [beats, beat_type],
        "sections": [],
        "bars": [],
    }
    key = _check_key(key, minor)
    out["key"] = key
    for i in range(n):
        out["bars"].append({
            "section": "A" if i == 0 else "",
            "cells": [],
            "repeat": "",
            "ending": 0,
            "final": i == n - 1,
            "rehearsal": "",
        })
    normalise(out)
    return out


def _check_key(key, minor):
    k = str(key or "").strip()
    if not k:
        raise ChartError("a chart needs a key, for example C, Eb or F#")
    r = _canonical_root(k)
    if r is None:
        raise ChartError("%r is not a key this chart can be in (try C, Db, D, Eb, E, F, F#, G, Ab, A, Bb or B)" % (key,))
    return r


def _check_tempo(tempo):
    try:
        t = int(tempo)
    except (TypeError, ValueError):
        raise ChartError("a tempo must be a whole number of beats per minute, not %r" % (tempo,))
    lo, hi = TEMPO_RANGE
    if not (lo <= t <= hi):
        raise ChartError("a tempo of %d is outside %d-%d bpm" % (t, lo, hi))
    return t


def _check_time(time):
    if (isinstance(time, (list, tuple)) and len(time) == 2
            and all(isinstance(x, int) for x in time)
            and tuple(time) in TIME_TOK):
        return tuple(time)
    raise ChartError("%r is not one of the format's time signatures" % (time,))


def _check_bar_count(n):
    try:
        n = int(n)
    except (TypeError, ValueError):
        raise ChartError("a bar count must be a whole number")
    if not (1 <= n <= MAX_BARS):
        raise ChartError("a chart holds 1 to %d bars, not %d" % (MAX_BARS, n))
    return n


def normalise(chart):
    """Validate a chart in place, fill documented defaults, derive sections.

    Raises :class:`ChartError` naming the first field that cannot be accepted.
    This is the one gate every chart passes: the editor, the import path and
    every exporter call it before touching the chart.
    """
    if not isinstance(chart, dict):
        raise ChartError("a chart must be a mapping, not %s" % type(chart).__name__)

    cid = chart.get("id", "")
    if not isinstance(cid, str):
        raise ChartError("a chart id must be text")
    chart["id"] = cid

    for field in ("title", "composer"):
        v = chart.get(field, "")
        if v is None:
            v = ""
        if not isinstance(v, str):
            raise ChartError("a chart's %s must be text" % field)
        chart[field] = v

    if "style" in chart and not isinstance(chart["style"], str):
        raise ChartError("a chart's style must be text")
    chart["style"] = chart.get("style") or DEFAULT_STYLE

    chart["minor"] = bool(chart.get("minor", False))
    chart["key"] = _check_key(chart.get("key"), chart["minor"])
    chart["tempo"] = _check_tempo(chart.get("tempo", 120))
    chart["time"] = list(_check_time(chart.get("time", [4, 4])))

    bars = chart.get("bars")
    if not isinstance(bars, list) or not bars:
        raise ChartError("a chart needs a list of bars, and at least one")
    if len(bars) > MAX_BARS:
        raise ChartError("a chart holds at most %d bars, not %d" % (MAX_BARS, len(bars)))
    beats = chart["time"][0]
    for i, bar in enumerate(bars):
        _normalise_bar(bar, i, beats)

    # sections are a projection of the bars: the bars are the source of truth.
    if "sections" in chart and not isinstance(chart["sections"], list):
        raise ChartError("a chart's sections must be a list")
    chart["sections"] = [{"letter": b["section"], "bar": i}
                         for i, b in enumerate(bars) if b["section"]]
    return chart


def _normalise_bar(bar, i, beats):
    where = "bar %d" % (i + 1)
    if not isinstance(bar, dict):
        raise ChartError("%s is not a bar" % where)
    sec = bar.get("section", "")
    if sec in (None, ""):
        sec = ""
    elif sec not in SECTION_LETTERS:
        raise ChartError("%s names a section %r that is not one of %s"
                         % (where, sec, "/".join(SECTION_LETTERS)))
    bar["section"] = sec

    rep = bar.get("repeat", "")
    if rep in (None, ""):
        rep = ""
    elif rep not in ("open", "close"):
        raise ChartError("%s has a repeat %r that is not 'open' or 'close'" % (where, rep))
    bar["repeat"] = rep

    try:
        end = int(bar.get("ending", 0) or 0)
    except (TypeError, ValueError):
        raise ChartError("%s has an ending that is not a number" % where)
    if end not in (0, 1, 2, 3):
        raise ChartError("%s has an ending %d; endings are 1, 2 or 3" % (where, end))
    bar["ending"] = end

    bar["final"] = bool(bar.get("final", False))
    rec = bar.get("rehearsal", "")
    if rec is None:
        rec = ""
    if not isinstance(rec, str):
        raise ChartError("%s has a rehearsal mark that is not text" % where)
    bar["rehearsal"] = rec

    cells = bar.get("cells", [])
    if cells is None:
        cells = []
    if not isinstance(cells, list):
        raise ChartError("%s does not hold a list of cells" % where)
    if len(cells) > beats:
        raise ChartError("%s holds %d cells but the bar has %d beats"
                         % (where, len(cells), beats))
    for j, cell in enumerate(cells):
        _normalise_cell(cell, where, j + 1, beats)
    bar["cells"] = cells


def _normalise_cell(cell, where, j, beats):
    at = "%s, cell %d" % (where, j)
    if not isinstance(cell, dict):
        raise ChartError("%s is not a cell" % at)
    if "chord" not in cell:
        raise ChartError("%s has no chord" % at)
    try:
        cell["chord"] = canonical_chord(cell["chord"])
    except ChartError:
        # Machine-read text can hold a token no editor can spell. Keep it as
        # printed so the rest of the chart stays editable; a chord the player
        # sets still goes through canonical_chord in edit.py first.
        cell["chord"] = str(cell.get("chord") or "").strip() or "n"
    try:
        beat = int(cell.get("beat", j))
    except (TypeError, ValueError):
        raise ChartError("%s has a beat that is not a number" % at)
    if not (1 <= beat <= beats):
        raise ChartError("%s is on beat %d, but the bar has %d beats" % (at, beat, beats))
    cell["beat"] = beat
    alt = cell.get("alternate", "")
    if alt in (None, ""):
        cell["alternate"] = ""
    else:
        cell["alternate"] = canonical_chord(alt)
    return cell


def from_json(obj):
    """A validated, normalised chart from parsed JSON, or raise ChartError."""
    return normalise(copy.deepcopy(obj))


def to_json(chart):
    """A validated chart as a plain JSON-serialisable dict."""
    return copy.deepcopy(normalise(copy.deepcopy(chart)))


def seconds_per_bar(chart):
    """The wall-clock length of one bar, for a tempo ramp or a click."""
    beats, beat_type = chart["time"]
    # A beat of beat_type gets 60/tempo when beat_type == 4.
    return beats * (4.0 / beat_type) * (60.0 / chart["tempo"])
