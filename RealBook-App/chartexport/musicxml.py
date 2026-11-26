"""MusicXML 3.1 for the chart, drawn by the app's own notation renderer.

One part, one staff: each bar carries its chord as a ``<harmony>`` above a
stemless whole note, so the vendored OpenSheetMusicDisplay (already used for the
exercise pages and the solo charts) draws a readable chord chart with no melody
to invent. The title, the key as ``<fifths>``, the time signature, the tempo and
the chord symbols are the chart's own.
"""
from __future__ import annotations

from xml.sax.saxutils import escape

from .model import ChartError, normalise
from . import theory

DIVISIONS = 4                      # divisions per quarter note

_KIND = (
    ("h", "half-diminished"), ("o7", "diminished-seventh"), ("o", "diminished"),
    ("+", "augmented"),
    ("^13", "major-seventh"), ("^11", "major-seventh"), ("^9", "major-seventh"),
    ("^7", "major-seventh"), ("^", "major-seventh"),
    ("-13", "minor-thirteenth"), ("-11", "minor-eleventh"), ("-9", "minor-ninth"),
    ("-7", "minor-seventh"), ("-6", "minor-sixth"), ("-", "minor"),
    ("13", "dominant-13th"), ("11", "dominant-11th"), ("9", "dominant-ninth"),
    ("7", "dominant"), ("69", "major-sixth"), ("6", "major-sixth"),
    ("sus", "suspended-fourth"),
    # The machine read (`Library/harmony_ai/*.json`) spells the seventh
    # qualities its own way - "MA7", "maj7", "m7", "min7", "ø" for the
    # half-diminished - and the grid's chord cells carry those spellings
    # straight onto the stave. Without these the writer would print a PLAIN
    # TRIAD above a seventh chord, which is a wrong chord, not a short one.
    # Longest prefix first; none of these shadows a spelling above it (no
    # spelling above begins with m, M or d, and the symbols stand alone).
    ("m7b5", "half-diminished"), ("mi7b5", "half-diminished"),
    ("min7b5", "half-diminished"), ("ø7", "half-diminished"),
    ("ø", "half-diminished"),
    ("dim7", "diminished-seventh"), ("dim", "diminished"),
    ("°7", "diminished-seventh"), ("°", "diminished"),
    ("MAJ13", "major-thirteenth"), ("MAJ11", "major-11th"),
    ("MAJ9", "major-ninth"), ("MAJ7", "major-seventh"),
    ("maj13", "major-thirteenth"), ("maj11", "major-11th"),
    ("maj9", "major-ninth"), ("maj7", "major-seventh"),
    ("Maj7", "major-seventh"),
    ("MA13", "major-thirteenth"), ("MA11", "major-11th"), ("MA9", "major-ninth"),
    ("MA7", "major-seventh"), ("ma13", "major-thirteenth"), ("ma11", "major-11th"),
    ("ma9", "major-ninth"), ("ma7", "major-seventh"),
    ("M13", "major-thirteenth"), ("M11", "major-11th"), ("M9", "major-ninth"),
    ("M7", "major-seventh"),
    ("\u03947", "major-seventh"), ("\u22067", "major-seventh"),
    ("\u0394", "major-seventh"), ("\u2206", "major-seventh"),
    ("min13", "minor-thirteenth"), ("min11", "minor-eleventh"),
    ("min9", "minor-ninth"), ("min7", "minor-seventh"), ("min6", "minor-sixth"),
    ("min", "minor"),
    ("mi13", "minor-thirteenth"), ("mi11", "minor-eleventh"),
    ("mi9", "minor-ninth"), ("mi7", "minor-seventh"), ("mi6", "minor-sixth"),
    ("mi", "minor"),
    ("m13", "minor-thirteenth"), ("m11", "minor-eleventh"), ("m9", "minor-ninth"),
    ("m7", "minor-seventh"), ("m6", "minor-sixth"), ("m", "minor"),
)

_TYPE_BY_QUARTERS = ((4, "whole"), (3, "half"), (2, "half"), (1.5, "quarter"),
                     (1, "quarter"), (0.5, "eighth"))


def _kind(quality):
    q = quality or ""
    for prefix, kind in _KIND:
        if q.startswith(prefix):
            return kind
    return "major"


def _type_for(quarters):
    """A complete MusicXML note type for a duration, never a mismatch."""
    for q, name in _TYPE_BY_QUARTERS:
        if abs(q - quarters) < 0.01:
            return name, ("<dot/>" if q in (3, 1.5) else "")
    _q, name = min(_TYPE_BY_QUARTERS, key=lambda t: abs(t[0] - quarters))
    return name, ""


def _root_of(chord):
    head = chord.split("/")[0]
    return head[:1] + (head[1:2] if head[1:2] in ("#", "b") else "")


def _harmony(chord):
    """A ``<harmony>`` for one chord symbol, carrying the symbol as its text."""
    root = _root_of(chord)
    quality = chord.split("/")[0][len(root):]
    xml = ["<harmony>"]
    letter, alter = theory.step_alter(root)
    xml.append("<root><root-step>%s</root-step>%s</root>"
               % (letter, ("<root-alter>%d</root-alter>" % alter) if alter else ""))
    if "/" in chord:
        bl, ba = theory.step_alter(chord.split("/", 1)[1])
        if bl:
            xml.append("<bass><bass-step>%s</bass-step>%s</bass>"
                       % (bl, ("<bass-alter>%d</bass-alter>" % ba) if ba else ""))
    xml.append('<kind text="%s">%s</kind>' % (escape(chord), _kind(quality)))
    xml.append("</harmony>")
    return "".join(xml)


def _beats_to_duration(beats, beat_type):
    """A duration in divisions for ``beats`` beats of ``beat_type``."""
    return int(round(beats * (4.0 / beat_type) * DIVISIONS))


def _groups(bar):
    out = []
    for cell in sorted(bar["cells"], key=lambda c: c["beat"]):
        if out and out[-1][0] == cell["beat"]:
            out[-1][1].append(cell)
        else:
            out.append((cell["beat"], [cell]))
    return out


def to_musicxml(chart):
    """The chart as MusicXML 3.1 text."""
    chart = normalise(chart)
    beats, beat_type = chart["time"]
    fifths = theory.fifths(chart["key"], chart["minor"])
    minor = chart["minor"]
    rest_dur = _beats_to_duration(beats, beat_type)
    rest_type, _ = _type_for(beats * 4.0 / beat_type)

    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 Partwise//EN" '
           '"http://www.musicxml.org/dtds/partwise.dtd">',
           '<score-partwise version="3.1">',
           "<work><work-title>%s</work-title></work>" % escape(chart["title"]),
           '<identification><creator type="composer">%s</creator>'
           "<encoding><software>RealBook Navigator</software></encoding>"
           "</identification>" % escape(chart["composer"]),
           '<part-list><score-part id="P1"><part-name>Chords</part-name>'
           "</score-part></part-list>",
           '<part id="P1">']

    for i, bar in enumerate(chart["bars"]):
        out.append('<measure number="%d">' % (i + 1))

        # left barline: a forward repeat and/or the start of an ending
        left = []
        if bar.get("ending"):
            left.append('<ending number="%d" type="start"/>' % bar["ending"])
        if bar.get("repeat") == "open":
            left.append('<repeat direction="forward"/>')
        if left:
            out.append('<barline location="left">%s</barline>' % "".join(left))

        if i == 0:
            key_el = "<key><fifths>%d</fifths>%s</key>" % (
                fifths, "<mode>minor</mode>" if minor else "")
            out.append("<attributes><divisions>%d</divisions>%s"
                       "<time><beats>%d</beats><beat-type>%d</beat-type></time>"
                       "<clef><sign>G</sign><line>2</line></clef></attributes>"
                       % (DIVISIONS, key_el, beats, beat_type))
            out.append('<direction placement="above"><direction-type>'
                       '<words>%s</words></direction-type>'
                       '<sound tempo="%d"/></direction>'
                       % (escape(chart["style"]), chart["tempo"]))
        if bar.get("section"):
            out.append('<direction placement="above"><direction-type>'
                       '<rehearsal>%s</rehearsal></direction-type></direction>'
                       % escape(bar["section"]))
        if bar.get("rehearsal"):
            out.append('<direction placement="above"><direction-type>'
                       '<words>%s</words></direction-type></direction>'
                       % escape(bar["rehearsal"]))

        groups = _groups(bar)
        if not groups:
            out.append('<note><rest measure="yes"/><duration>%d</duration>'
                       "<type>%s</type></note>" % (rest_dur, rest_type))
        else:
            for k, (beat, grp) in enumerate(groups):
                chord = grp[0]["chord"]
                nxt = groups[k + 1][0] if k + 1 < len(groups) else beats + 1
                span_q = max(1, nxt - beat) * 4.0 / beat_type
                dur = _beats_to_duration(max(1, nxt - beat), beat_type)
                kind, mark = _type_for(span_q)
                if chord in ("n", "x", "r", "p", "W"):
                    out.append("<note><rest/><duration>%d</duration><type>%s</type>%s</note>"
                               % (dur, kind, mark))
                    continue
                out.append(_harmony(chord))
                alt = grp[0].get("alternate")
                if alt:
                    out.append('<harmony print-frame="no">'
                               '<kind text="%s">%s</kind></harmony>'
                               % (escape(alt), _kind(alt[len(_root_of(alt)):])))
                root = _root_of(chord)
                letter, alter = theory.step_alter(root)
                pc = theory.pitch_class(root)
                octave = 4 if pc is None or pc < 8 else 5
                out.append("<note><pitch><step>%s</step>%s<octave>%d</octave></pitch>"
                           "<duration>%d</duration><type>%s</type>%s<stem>none</stem></note>"
                           % (letter or "C",
                              ("<alter>%d</alter>" % alter) if alter else "",
                              octave, dur, kind, mark))

        # right barline: the close of an ending, and a backward repeat
        right = []
        if bar.get("ending") == 2:
            right.append('<ending number="2" type="stop"/>')
        if bar.get("repeat") == "close":
            right.append('<bar-style>light-heavy</bar-style>'
                         '<repeat direction="backward"/>')
        if bar.get("final"):
            right.append("<bar-style>light-heavy</bar-style>")
        if right:
            out.append('<barline location="right">%s</barline>' % "".join(right))
        out.append("</measure>")

    out.append("</part></score-partwise>")
    return "".join(out)
