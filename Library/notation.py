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


def key_name(fifths):
    return _FIFTHS.get(fifths) if fifths is not None else None


def parse(path) -> dict:
    root = ET.parse(Path(path)).getroot()
    title = (root.findtext(".//work/work-title")
             or root.findtext(".//movement-title") or "").strip()

    measures = []
    for i, m in enumerate(root.findall(".//part/measure"), 1):
        fifths = None
        for att in m.findall("attributes"):
            f = att.findtext("key/fifths")
            if f is not None:
                fifths = int(f)
        notes = []
        for n in m.findall("note"):
            if n.find("rest") is not None:
                notes.append({"name": "rest", "rest": True,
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
                "chord": n.find("chord") is not None,
            })
        measures.append({"n": i, "key": key_name(fifths),
                         "key_fifths": fifths, "notes": notes})

    return {"title": title, "bars": len(measures), "measures": measures}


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
    return f"{head}: {' '.join(names) or '(no notes read)'}" + (f"  ({d})" if d else "")


def text(parsed: dict, limit: int | None = None) -> str:
    """A bar-by-bar reading — what the coach sees."""
    lines = []
    if parsed.get("title"):
        lines.append(f"Title read from the page: {parsed['title']}")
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
