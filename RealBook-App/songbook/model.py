"""The bar-gridded chart model.

A chart is a flat, JSON-friendly structure:

    {id, title, composer, style, key, minor, tempo, time, sections[], bars[]}

and every bar is

    {section, cells[], repeat, ending, final, rehearsal}

where a cell is

    {beat, chord, alternate}      (and `unclear: true` on a cell the codec
                                   could not recognise as a chord)

This is the frozen shape. It is deliberately plain data - no behaviour, no
methods beyond dict conversion - so it can be stored as JSON, handed to an
arrangement engine, or rendered as a DOM grid without a translation layer.

`beat` is the position of the cell inside its bar, counting the whitespace
separated positions of the written chart from zero. Two cells may share a beat
when the chart packs several chords into one position with a comma, which is
exactly what the iReal Pro format does.

One model, no fallback: a chart either converts cleanly or raises.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Cell:
    """One chord position inside a bar."""

    beat: int = 0
    chord: str = ""
    alternate: Optional[str] = None
    # Set only when the codec met a token it does not recognise as a chord; the
    # raw token is kept in `chord` and this flag is the visible marking.
    unclear: bool = False

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {"beat": self.beat, "chord": self.chord,
                             "alternate": self.alternate}
        if self.unclear:
            d["unclear"] = True
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Cell":
        return cls(beat=int(d.get("beat") or 0),
                   chord=str(d.get("chord") or ""),
                   alternate=(d.get("alternate") or None),
                   unclear=bool(d.get("unclear")))


@dataclass
class Bar:
    """One bar of the chart."""

    section: Optional[str] = None
    cells: List[Cell] = field(default_factory=list)
    # None | "start" | "end" | "both"  (the repeat barlines around this bar)
    repeat: Optional[str] = None
    # 0..3 for N0/N1/N2/N3, else None
    ending: Optional[int] = None
    # True for the final thick double bar (Z)
    final: bool = False
    # Any non-chord marking printed at this bar: staff text such as "Fine" or
    # "D.C. al Coda", and the segno/coda/fermata markers.
    rehearsal: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {"section": self.section,
                "cells": [c.to_dict() for c in self.cells],
                "repeat": self.repeat,
                "ending": self.ending,
                "final": self.final,
                "rehearsal": self.rehearsal}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Bar":
        return cls(section=(d.get("section") or None),
                   cells=[Cell.from_dict(c) for c in (d.get("cells") or [])],
                   repeat=(d.get("repeat") or None),
                   ending=(None if d.get("ending") is None else int(d["ending"])),
                   final=bool(d.get("final")),
                   rehearsal=(d.get("rehearsal") or None))


@dataclass
class Chart:
    """A whole bar-gridded chart."""

    id: Optional[str] = None
    title: str = ""
    composer: str = ""
    style: str = ""
    key: str = ""
    minor: bool = False
    tempo: int = 0
    time: str = "4/4"
    sections: List[Dict[str, Any]] = field(default_factory=list)
    bars: List[Bar] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "title": self.title, "composer": self.composer,
                "style": self.style, "key": self.key, "minor": self.minor,
                "tempo": self.tempo, "time": self.time,
                "sections": [dict(s) for s in self.sections],
                "bars": [b.to_dict() for b in self.bars]}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Chart":
        return cls(id=(d.get("id") or None),
                   title=str(d.get("title") or ""),
                   composer=str(d.get("composer") or ""),
                   style=str(d.get("style") or ""),
                   key=str(d.get("key") or ""),
                   minor=bool(d.get("minor")),
                   tempo=int(d.get("tempo") or 0),
                   time=str(d.get("time") or "4/4"),
                   sections=[dict(s) for s in (d.get("sections") or [])],
                   bars=[Bar.from_dict(b) for b in (d.get("bars") or [])])

    def chord_sequence(self) -> List[str]:
        """Every chord in reading order - the flat list the grid must match."""
        return [c.chord for b in self.bars for c in b.cells if c.chord]


# The frozen sample shape written to disk by the store and shown in the README.
SAMPLE: Dict[str, Any] = Chart(
    id="sample",
    title="SAMPLE TUNE",
    composer="ANON",
    style="Medium Swing",
    key="C",
    minor=False,
    tempo=120,
    time="4/4",
    sections=[{"label": "A", "bar": 0}],
    bars=[
        Bar(section="A", repeat="start",
            cells=[Cell(0, "C^7"), Cell(1, "A-7"), Cell(2, "D-7"), Cell(3, "G7")]),
        Bar(section="A", cells=[Cell(0, "C^7")]),
        Bar(section="A", cells=[Cell(0, "x")]),
        Bar(section="A", repeat="end", final=True,
            cells=[Cell(0, "C6"), Cell(2, "G7")]),
    ],
).to_dict()
