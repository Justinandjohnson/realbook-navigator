"""The editor's operations: pure, one result each, no DOM, no side effects.

Every function takes a chart in the shape :mod:`chartexport.model` defines and
returns a NEW chart of the same shape (or raises
:class:`~chartexport.model.ChartError` with a plain reason). Nothing is mutated
in place, so a caller can keep the old chart for an undo, and the editor never
has to guess whether a call succeeded.

Structural edits (add, move, delete a cell) reflow the bar's beats so the chords
divide the bar the way the format's own rhythm allows - a chord lasts 1, 1.5, 2,
3 or 4 beats - rather than leaving a bar that sums to the wrong length.
"""
from __future__ import annotations

import copy

from .model import (MAX_BARS, SECTION_LETTERS, ChartError, _check_bar_count,
                    _check_key, _check_tempo, _check_time, blank_chart,
                    canonical_chord, normalise)


def _copy(chart):
    return normalise(copy.deepcopy(chart))


def _bar(chart, i):
    try:
        i = int(i)
    except (TypeError, ValueError):
        raise ChartError("a bar number must be a whole number, not %r" % (i,))
    bars = chart["bars"]
    if not (1 <= i <= len(bars)):
        raise ChartError("bar %s is not in this chart, which has %d bars" % (i, len(bars)))
    return i - 1


def _cell(bar, j):
    try:
        j = int(j)
    except (TypeError, ValueError):
        raise ChartError("a cell number must be a whole number, not %r" % (j,))
    cells = bar["cells"]
    if not (1 <= j <= len(cells)):
        raise ChartError("cell %s is not in that bar, which has %d cell(s)" % (j, len(cells)))
    return j - 1


def distribute(n, beats):
    """The beat each of ``n`` chords starts on in a bar of ``beats`` beats."""
    if n <= 0:
        return []
    if n > beats:
        raise ChartError("a %d-beat bar can hold at most %d chords" % (beats, n))
    base, rem = divmod(beats, n)
    out, b = [], 1
    for i in range(n):
        out.append(b)
        b += base + (1 if i < rem else 0)
    return out


def _reflow(bar, beats):
    """Re-space a bar's cells so their beats divide the bar evenly."""
    for cell, beat in zip(bar["cells"], distribute(len(bar["cells"]), beats)):
        cell["beat"] = beat


# ------------------------------------------------------------------ cells

def set_chord(chart, bar, cell, chord, alternate=None):
    """Set the chord in an existing cell (and optionally its alternate)."""
    out = _copy(chart)
    b = out["bars"][_bar(out, bar)]
    c = b["cells"][_cell(b, cell)]
    c["chord"] = canonical_chord(chord)
    if alternate is not None:
        c["alternate"] = "" if alternate in (None, "") else canonical_chord(alternate)
    return out


def set_alternate(chart, bar, cell, alternate):
    """Set only the small alternate chord above a cell's main chord."""
    out = _copy(chart)
    b = out["bars"][_bar(out, bar)]
    c = b["cells"][_cell(b, cell)]
    c["alternate"] = "" if alternate in (None, "") else canonical_chord(alternate)
    return out


def put_chord(chart, bar, chord, cell=None, alternate=None):
    """Put a chord in a cell, or ADD one when that cell does not exist yet.

    The one operation a coach or a tap needs: it never fails merely because the
    cell is not there, and it still refuses a chord that is not a chord.
    """
    out = _copy(chart)
    b = out["bars"][_bar(out, bar)]
    if cell is None:
        return add_cell(chart, bar, chord)
    try:
        j = int(cell)
    except (TypeError, ValueError):
        raise ChartError("a cell number must be a whole number, not %r" % (cell,))
    if not (1 <= j <= len(b["cells"])):
        return add_cell(chart, bar, chord)
    return set_chord(chart, bar, j, chord, alternate)


def add_cell(chart, bar, chord, at=None):
    """Insert a cell into a bar, at position ``at`` (1-based), or at the end."""
    out = _copy(chart)
    b = out["bars"][_bar(out, bar)]
    beats = out["time"][0]
    if len(b["cells"]) >= beats:
        raise ChartError("bar %s is full: it already holds %d chord(s) in %d beats"
                         % (bar, len(b["cells"]), beats))
    canon = canonical_chord(chord)
    if at is None:
        b["cells"].append({"beat": 1, "chord": canon, "alternate": ""})
    else:
        try:
            at = int(at)
        except (TypeError, ValueError):
            raise ChartError("an insert position must be a whole number, not %r" % (at,))
        if not (1 <= at <= len(b["cells"]) + 1):
            raise ChartError("there is no position %d in a bar with %d cell(s)"
                             % (at, len(b["cells"])))
        b["cells"].insert(at - 1, {"beat": 1, "chord": canon, "alternate": ""})
    _reflow(b, beats)
    return out


def del_cell(chart, bar, cell):
    """Delete a cell from a bar and re-space what is left."""
    out = _copy(chart)
    b = out["bars"][_bar(out, bar)]
    del b["cells"][_cell(b, cell)]
    _reflow(b, out["time"][0])
    return out


def move_cell(chart, bar, cell, delta):
    """Move a cell left (``delta`` -1) or right (+1) within its bar."""
    out = _copy(chart)
    b = out["bars"][_bar(out, bar)]
    j = _cell(b, cell)
    try:
        delta = int(delta)
    except (TypeError, ValueError):
        raise ChartError("a move must be -1 or +1")
    if delta not in (-1, 1):
        raise ChartError("a cell moves one place left (-1) or right (+1), not %r" % (delta,))
    k = j + delta
    if not (0 <= k < len(b["cells"])):
        raise ChartError("that cell is already at the %s of the bar"
                         % ("start" if delta < 0 else "end"))
    b["cells"][j], b["cells"][k] = b["cells"][k], b["cells"][j]
    _reflow(b, out["time"][0])
    return out


def clear_bar(chart, bar):
    """Empty a bar of its chords."""
    out = _copy(chart)
    b = out["bars"][_bar(out, bar)]
    b["cells"] = []
    return out


# ------------------------------------------------------------------ the tune

def set_key(chart, key, minor=None):
    """Set the chart's key, and its major/minor quality."""
    out = _copy(chart)
    if minor is None:
        minor = out["minor"]
    out["minor"] = bool(minor)
    out["key"] = _check_key(key, out["minor"])
    return normalise(out)


def set_tempo(chart, tempo):
    out = _copy(chart)
    out["tempo"] = _check_tempo(tempo)
    return out


def set_style(chart, style):
    if not isinstance(style, str) or not style.strip():
        raise ChartError("a style must be some words, not %r" % (style,))
    out = _copy(chart)
    out["style"] = style.strip()[:60]
    return out


def set_time(chart, time):
    """Set the time signature; a bar that no longer fits loses its extra cells."""
    out = _copy(chart)
    beats, beat_type = _check_time(time)
    out["time"] = [beats, beat_type]
    for b in out["bars"]:
        if len(b["cells"]) > beats:
            b["cells"] = b["cells"][:beats]
        _reflow(b, beats)
    return normalise(out)


def set_title(chart, title):
    out = _copy(chart)
    out["title"] = str(title or "")[:200]
    return out


def set_composer(chart, composer):
    out = _copy(chart)
    out["composer"] = str(composer or "")[:200]
    return out


# ------------------------------------------------------------------ bars

def set_section(chart, bar, letter):
    """Start a section (A/B/C/D, i for intro, V for verse) at a bar, or clear it."""
    out = _copy(chart)
    i = _bar(out, bar)
    if letter in (None, ""):
        out["bars"][i]["section"] = ""
    elif letter in SECTION_LETTERS:
        out["bars"][i]["section"] = letter
    else:
        raise ChartError("a section is one of %s, not %r"
                         % ("/".join(SECTION_LETTERS), letter))
    return normalise(out)


def set_repeat(chart, bar, repeat):
    out = _copy(chart)
    i = _bar(out, bar)
    if repeat in (None, ""):
        out["bars"][i]["repeat"] = ""
    elif repeat in ("open", "close"):
        out["bars"][i]["repeat"] = repeat
    else:
        raise ChartError("a repeat is 'open' or 'close', not %r" % (repeat,))
    return out


def set_ending(chart, bar, ending):
    out = _copy(chart)
    i = _bar(out, bar)
    try:
        ending = int(ending or 0)
    except (TypeError, ValueError):
        raise ChartError("an ending is 0, 1, 2 or 3, not %r" % (ending,))
    if ending not in (0, 1, 2, 3):
        raise ChartError("an ending is 1, 2 or 3 (0 clears it), not %d" % ending)
    out["bars"][i]["ending"] = ending
    return out


def set_final(chart, bar, final=True):
    out = _copy(chart)
    i = _bar(out, bar)
    out["bars"][i]["final"] = bool(final)
    return out


def set_rehearsal(chart, bar, mark):
    out = _copy(chart)
    i = _bar(out, bar)
    out["bars"][i]["rehearsal"] = str(mark or "")[:20]
    return out


def add_bar(chart, at=None, section=""):
    """Insert an empty bar, at position ``at`` (1-based) or at the end."""
    out = _copy(chart)
    if len(out["bars"]) >= MAX_BARS:
        raise ChartError("a chart holds at most %d bars" % MAX_BARS)
    if at is None:
        at = len(out["bars"]) + 1
    i = _bar_count_insert(out, at)
    out["bars"].insert(i, {"section": section if section in SECTION_LETTERS else "",
                           "cells": [], "repeat": "", "ending": 0,
                           "final": False, "rehearsal": ""})
    return normalise(out)


def del_bar(chart, bar):
    """Delete a bar, refusing to leave a chart with no bars."""
    out = _copy(chart)
    i = _bar(out, bar)
    if len(out["bars"]) <= 1:
        raise ChartError("a chart cannot be left with no bars")
    del out["bars"][i]
    return normalise(out)


def _bar_count_insert(chart, at):
    try:
        at = int(at)
    except (TypeError, ValueError):
        raise ChartError("an insert position must be a whole number, not %r" % (at,))
    if not (1 <= at <= len(chart["bars"]) + 1):
        raise ChartError("there is no bar position %d" % at)
    return at - 1


__all__ = [
    "blank_chart", "set_chord", "put_chord", "set_alternate", "add_cell", "del_cell",
    "move_cell", "clear_bar", "set_key", "set_tempo", "set_style", "set_time",
    "set_title", "set_composer", "set_section", "set_repeat", "set_ending",
    "set_final", "set_rehearsal", "add_bar", "del_bar", "distribute",
]
