"""The chart editor's exports: one pure function per format, over the chart dict.

Import nothing from here that reaches the network or the filesystem except
:mod:`chartexport.audio`, which only reads a band file that already exists. Every
exporter takes a chart in the shape :mod:`chartexport.model` defines and returns
bytes or text; each is testable on its own.
"""
from __future__ import annotations

from .model import ChartError, blank_chart, canonical_chord, from_json, normalise
from .edit import (add_bar, add_cell, clear_bar, del_bar, del_cell, distribute,
                   move_cell, put_chord, set_alternate, set_chord, set_composer,
                   set_ending, set_final, set_key, set_rehearsal, set_repeat,
                   set_section, set_style, set_tempo, set_time, set_title)
from .irealb import obfusc50, percent_encode, record_body, substitute, to_irealb, to_plain, wrap_plain
from .midi import to_midi
from .musicxml import to_musicxml
from .setlist import to_setlist

FORMATS = ("irealb", "midi", "musicxml", "setlist")

CONTENT_TYPES = {
    "irealb": "text/plain; charset=utf-8",
    "midi": "audio/midi",
    "musicxml": "application/vnd.recordare.musicxml+xml",
    "setlist": "text/plain; charset=utf-8",
}

FILE_EXT = {"irealb": "irealb.txt", "midi": "mid", "musicxml": "musicxml",
            "setlist": "txt"}


def export(fmt, chart, charts=None, part=None, instrument=None):
    """The bytes for one format.

    ``charts`` (a list) is for the setlist only. ``part`` and ``instrument``
    are for the MIDI export: naming a part writes that one player's part, in
    their own written key, on a single track rather than the whole band.
    """
    fmt = str(fmt or "").strip().lower()
    if fmt == "irealb":
        return to_irealb(chart).encode("utf-8")
    if fmt == "midi":
        return to_midi(chart, part=part, instrument=instrument)
    if fmt == "musicxml":
        return to_musicxml(chart).encode("utf-8")
    if fmt == "setlist":
        return to_setlist(charts if charts is not None else chart).encode("utf-8")
    raise ChartError("%r is not an export this app offers (try %s)"
                     % (fmt, ", ".join(FORMATS)))


__all__ = [
    "FORMATS", "CONTENT_TYPES", "FILE_EXT", "export",
    "ChartError", "blank_chart", "canonical_chord", "from_json", "normalise",
    "add_bar", "add_cell", "clear_bar", "del_bar", "del_cell", "distribute",
    "move_cell", "put_chord", "set_alternate", "set_chord", "set_composer",
    "set_ending", "set_final", "set_key", "set_rehearsal", "set_repeat",
    "set_section", "set_style", "set_tempo", "set_time", "set_title",
    "to_irealb", "to_plain", "to_midi", "to_musicxml", "to_setlist",
    "wrap_plain", "substitute", "obfusc50", "percent_encode", "record_body",
]
