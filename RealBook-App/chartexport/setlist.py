"""The chart as a plain setlist, for reading off a music stand.

One line per tune, carrying what a band needs to call the tune: the title, the
key, the tempo, and the composer when the chart has one.
"""
from __future__ import annotations

from .model import ChartError, normalise


def setlist_line(chart, index=None):
    """One tune's line: ``1.  Title                                    C   120``."""
    chart = normalise(chart)
    key = chart["key"] + ("m" if chart["minor"] else "")
    title = chart["title"] or "Untitled"
    prefix = "%d.  " % index if index else ""
    edge = "%s  %s  %d bpm" % (title, key, chart["tempo"])
    if chart["composer"]:
        edge += "  (%s)" % chart["composer"]
    return prefix + edge


def to_setlist(charts):
    """One chart or a list of charts as a plain-text setlist."""
    if isinstance(charts, dict):
        charts = [charts]
    if not isinstance(charts, (list, tuple)) or not charts:
        raise ChartError("a setlist needs at least one chart")
    lines = []
    for i, chart in enumerate(charts, 1):
        lines.append(setlist_line(chart, i))
    return "\n".join(lines) + "\n"
