#!/opt/homebrew/bin/python3
"""
MusicXML -> something a language model can actually reason about.

`parse()` gives the structure, `text()` gives a compact bar-by-bar reading, and
`summary()` gives the one line that goes into the search index. Every answer is
anchored to a bar number, which is how the coach points at the page.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

ACC = {"1": "#", "-1": "b", "-2": "bb", "2": "##"}

_FIFTHS = {
    0: "C", 1: "G", 2: "D", 3: "A", 4: "E", 5: "B", 6: "F#", 7: "C#",
    -1: "F", -2: "Bb", -3: "Eb", -4: "Ab", -5: "Db", -6: "Gb", -7: "Cb",
}

_LEN = {"whole": "1", "half": "2", "quarter": "4", "eighth": "8",
        "16th": "16", "32nd": "32", "64th": "64"}
# "2 halfs" is not a thing anyone says, and a coach repeating it sounds broken.
_PLURAL = {"half": "halves", "whole": "wholes"}

# homr already writes the time signature, the clef, the articulations and the
# slurs into the MusicXML, and this file used to read only the pitches - so the
# coach could not say "4/4, treble clef, staccato" about a page the reader had
# already worked out. These two maps are the whole of that recovery.
_CLEF = {("G", "2"): "treble", ("F", "4"): "bass",
         ("C", "3"): "alto", ("C", "4"): "tenor"}
_ART = {"staccato": "staccato", "staccatissimo": "staccato",
        "accent": "accent", "strong-accent": "accent", "tenuto": "tenuto",
        "marcato": "marcato", "fermata": "fermata", "spiccato": "spiccato",
        "breath-mark": "breath mark", "detached-legato": "detached legato"}


def _beats(m, divisions) -> float:
    """How many quarter notes the reader put in this bar, from its durations.

    homr sometimes emits two bars' worth of notes into one measure (a drum book
    with two voices, a misread barline). Knowing the measured length lets the
    caller stay quiet about a rhythm that cannot be true, instead of repeating
    it as fact.
    """
    total = 0
    for n in m.findall("note"):
        d = n.findtext("duration")
        if d and d.strip().isdigit():
            total += int(d.strip())
    return total / (divisions or 1)


def _rhythm(notes) -> str:
    """One bar's note values, in order and run-length compressed."""
    runs = []
    for n in notes:
        t = n.get("dur") or ""
        if not t:
            continue
        key = ("rest " + t) if n.get("rest") else t
        if runs and runs[-1][0] == key:
            runs[-1][1] += 1
        else:
            runs.append([key, 1])
    parts = []
    for key, c in runs:
        if c == 1:
            parts.append(key)
        elif key.startswith("rest "):
            parts.append(f"{c} rests ({key[5:]})")
        else:
            parts.append(f"{c} {_PLURAL.get(key, key + 's')}")
    return ", ".join(parts)


def _marks(notes) -> list:
    """The articulation words printed in one bar, once each."""
    out = []
    for n in notes:
        for a in n.get("articulations") or []:
            if a not in out:
                out.append(a)
        if n.get("slur") and "slur" not in out:
            out.append("slur")
    return out


def key_name(fifths):
    return _FIFTHS.get(fifths) if fifths is not None else None


def parse(path) -> dict:
    root = ET.parse(Path(path)).getroot()
    title = (root.findtext(".//work/work-title")
             or root.findtext(".//movement-title") or "").strip()

    measures = []
    time_sig, clef, divisions = "", "", 1
    for i, m in enumerate(root.findall(".//part/measure"), 1):
        fifths = None
        for att in m.findall("attributes"):
            f = att.findtext("key/fifths")
            if f is not None:
                fifths = int(f)
            d = att.findtext("divisions")
            if d and d.strip().isdigit():
                divisions = int(d.strip())
            beats, unit = att.findtext("time/beats"), att.findtext("time/beat-type")
            if beats and unit:
                time_sig = f"{beats.strip()}/{unit.strip()}"
            sign, line = att.findtext("clef/sign"), att.findtext("clef/line")
            if sign and line:
                clef = _CLEF.get((sign.strip(), line.strip()), "")
        notes = []
        for n in m.findall("note"):
            dots = len(n.findall("dot"))
            arts = [_ART.get(a.tag, a.tag)
                    for group in n.findall("notations/articulations")
                    for a in group]
            slurs = [s.get("type") for s in n.findall("notations/slur") if s.get("type")]
            if n.find("rest") is not None:
                notes.append({"name": "rest", "rest": True, "dots": dots,
                              "dur": n.findtext("type") or ""})
                continue
            pitch = n.find("pitch")
            if pitch is None:
                continue
            step = pitch.findtext("step") or ""
            octave = pitch.findtext("octave") or ""
            alter = pitch.findtext("alter") or "0"
            notes.append({
                "name": f"{step}{ACC.get(alter, '')}{octave}",
                "step": step,
                "octave": int(octave) if octave.isdigit() else 0,
                "alter": int(alter),
                "dur": n.findtext("type") or "",
                "dots": dots,
                "articulations": arts,
                "slur": slurs,
                "chord": n.find("chord") is not None,
                "voice": n.findtext("voice") or "",
                "staff": n.findtext("staff") or "",
            })
        measures.append({"n": i, "key": key_name(fifths),
                         "key_fifths": fifths, "notes": notes,
                         "time": time_sig, "clef": clef,
                         "beats": round(_beats(m, divisions), 2),
                         "rhythm": _rhythm(notes), "marks": _marks(notes)})

    return {"title": title, "bars": len(measures), "measures": measures,
            "time": next((x["time"] for x in measures if x["time"]), ""),
            "clefs": list(dict.fromkeys(x["clef"] for x in measures if x["clef"]))}


def _bar_line(m: dict) -> str:
    names, last = [], None
    for n in m["notes"]:
        if n.get("rest"):
            continue
        if n["name"] == last and n.get("chord"):
            continue
        names.append(n["name"])
        last = n["name"]
    durs = {n["dur"] for n in m["notes"] if n.get("dur")}
    d = "/".join(sorted(durs)) if durs else ""
    head = f"bar {m['n']}"
    if m.get("key"):
        head += f" [{m['key']}]"
    line = f"{head}: {' '.join(names) or '(no notes read)'}" + (f"  ({d})" if d else "")
    if m.get("marks"):
        line += "  [" + ", ".join(m["marks"]) + "]"
    return line


def text(parsed: dict, limit: int | None = None) -> str:
    """A bar-by-bar reading — what the coach sees."""
    lines = []
    if parsed.get("title"):
        lines.append(f"Title read from the page: {parsed['title']}")
    head = []
    if parsed.get("time"):
        head.append(f"time signature {parsed['time']}")
    if parsed.get("clefs"):
        head.append(" and ".join(parsed["clefs"]) + " clef")
    if head:
        lines.append(", ".join(head) + ".")
    lines.append(f"{parsed['bars']} bars.")
    for m in parsed["measures"][: limit or len(parsed["measures"])]:
        lines.append(_bar_line(m))
    return "\n".join(lines)


def summary(parsed: dict) -> str:
    """One line for the search index: keys + the first bar's shape."""
    keys = [m["key"] for m in parsed["measures"] if m.get("key")]
    uniq = list(dict.fromkeys(keys))
    first = next((m for m in parsed["measures"] if any(not n.get("rest") for n in m["notes"])), None)
    bits = [f"{parsed['bars']} bars"]
    if uniq:
        bits.append("key of " + (uniq[0] if len(uniq) == 1 else " → ".join(uniq)))
    if first:
        names = [n["name"] for n in first["notes"] if not n.get("rest")]
        bits.append("bar 1: " + " ".join(names[:12]))
    if parsed.get("title"):
        bits.insert(0, parsed["title"])
    return "; ".join(bits)


def staff_boxes(path) -> list:
    """homr's `--write-staff-positions` output: one normalised box per system."""
    boxes = []
    try:
        lines = Path(path).read_text().splitlines()
    except OSError:
        return boxes
    for line in lines:
        parts = line.split()
        if len(parts) != 5:
            continue
        grand, cx, cy, w, h = parts
        try:
            boxes.append({"grand": grand == "1", "cx": float(cx),
                          "cy": float(cy), "w": float(w), "h": float(h)})
        except ValueError:
            continue
    return boxes


def staff_of_bar(bars: int, n_staffs: int, bar: int) -> int:
    """0-based index of the system that holds `bar` (systems split evenly)."""
    if bars <= 0 or n_staffs <= 0:
        return 0
    per = bars / n_staffs
    return min(n_staffs - 1, max(0, int((bar - 1) / per)))


def bars_on_staff(bars: int, n_staffs: int, idx: int) -> tuple:
    """The 1-based bar range drawn on system `idx`."""
    per = bars / n_staffs
    lo = int(idx * per) + 1
    hi = max(lo, int((idx + 1) * per))
    return lo, hi


def bar_range(parsed: dict, measure: int, pad: int = 0) -> dict:
    """The notes of one bar (plus optional padding) — what a crop shows."""
    lo = max(1, measure - pad)
    hi = min(parsed["bars"], measure + pad)
    return {"from": lo, "to": hi,
            "bars": [m for m in parsed["measures"] if lo <= m["n"] <= hi]}


if __name__ == "__main__":
    import json
    import sys

    for arg in sys.argv[1:]:
        p = parse(arg)
        print(f"=== {arg}")
        print(summary(p))
        print(text(p))
        print(json.dumps(bar_range(p, 1), ensure_ascii=False)[:400])
