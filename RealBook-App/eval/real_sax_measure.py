#!/opt/homebrew/bin/python3
"""Measure how well the app hears a REAL saxophone, against notes you know you played.

The transcriber has only ever been measured on synthesised tones. This compares a
real take, already recorded through the app, against a ground truth you supply,
and prints the only three numbers that matter:

  * did it find the notes you played (recall)
  * did it invent notes you did not play (precision)
  * were the pitches it found the right ones (pitch accuracy)

Usage
-----
Play the calibration scale into the app (Your solo, or the drill), then:

    cd /Users/jjohnson/Jazz/RealBook-App
    REALBOOK_HOME=/Users/jjohnson/Jazz /opt/homebrew/bin/python3 \
        eval/real_sax_measure.py --expect C4,D4,E4,F4,G4,A4,B4,C5,C4

The last argument is the newest finished take unless you pass --take <id>.

Options
    --expect   comma-separated written note names, in the order you played them
               (default: the one-octave C major scale, up and down, twice)
    --take     a take id from Library's solo_takes
    --ignore-octave   compare pitch classes only (for when the octave is unclear)
"""
from __future__ import annotations

import json
import os
import pathlib
import sys

_STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_SCALE = ["C4", "D4", "E4", "F4", "G4", "A4", "B4", "C5",
          "B4", "A4", "G4", "F4", "E4", "D4", "C4"]


def _split(name):
    """('C', 4, 0) from 'C4', 'Bb3', 'F#5'; None when it is not a note."""
    s = (name or "").strip()
    if not s or s[0].upper() not in _STEP:
        return None
    letter = s[0].upper()
    i, alter = 1, 0
    while i < len(s) and s[i] in "#b":
        alter += 1 if s[i] == "#" else -1
        i += 1
    octave_text = s[i:]
    if not octave_text.lstrip("-").isdigit():
        return None
    return letter, int(octave_text), alter


def _pc(name):
    got = _split(name)
    if not got:
        return None
    letter, _oct, alter = got
    return (_STEP[letter] + alter) % 12


def _midi(name):
    got = _split(name)
    if not got:
        return None
    letter, octave, alter = got
    return 12 * (octave + 1) + _STEP[letter] + alter


def _store():
    # The server writes takes beside the app (`_SIDE / "solo_takes"`) unless a
    # REALBOOK_SOLO override says otherwise - the same resolution it uses.
    solo = os.environ.get("REALBOOK_SOLO")
    if solo:
        return pathlib.Path(solo)
    return pathlib.Path(__file__).resolve().parent.parent / "solo_takes"


def _takes():
    out = []
    for p in _store().glob("*.json"):
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if rec.get("state") == "done" and (rec.get("notes") or rec.get("count")):
            out.append(rec)
    return sorted(out, key=lambda r: r.get("created") or 0)


def _rows(take):
    """The take's notes as written note names, in order."""
    rows = take.get("notes") or []
    out = []
    for r in rows:
        name = r.get("name") or r.get("written") or r.get("note") or ""
        # a bare pitch class with a separate octave field
        if name and not any(ch.isdigit() for ch in name):
            octave = r.get("octave")
            if octave is None and r.get("midi_written") is not None:
                octave = int(r["midi_written"]) // 12 - 1
            if octave is not None:
                name = "%s%s" % (name, int(octave))
                r = dict(r, name=name)
        out.append(name)
    return out


def _align(expect, got, ignore_octave):
    """Greedy monotonic alignment: which expected notes were found, in order."""
    def key(n):
        return _pc(n) if ignore_octave else _midi(n)

    pairs, j = [], 0
    for i, want in enumerate(expect):
        target = key(want)
        hit = None
        for k in range(j, len(got)):
            if got[k] is not None and key(got[k]) == target:
                hit = k
                break
        if hit is not None:
            pairs.append((i, hit))
            j = hit + 1
    return pairs


def report(take, expect, ignore_octave=False):
    got = _rows(take)
    print("take      %s  (%s)" % (take.get("id") or take.get("job_id"),
                                  take.get("tune") or "untitled"))
    print("           instrument %s, key %s, %s bpm, %s bars" % (
        take.get("instrument"), take.get("written_key"),
        take.get("tempo"), take.get("bars") or "?"))
    print("heard     %d notes: %s" % (len(got), ", ".join(got[:40])))
    print("expected  %d notes: %s" % (len(expect), ", ".join(expect[:40])))

    pairs = _align(expect, got, ignore_octave)
    found = {i for i, _ in pairs}
    used = {k for _, k in pairs}
    recall = len(pairs) / len(expect) if expect else 0.0
    precision = len(used) / len(got) if got else 0.0
    pitch_ok = 0
    for i, k in pairs:
        a, b = _split(expect[i]), _split(got[k])
        if a and b:
            exact = (a[0], a[1], a[2]) == (b[0], b[1], b[2])
            pc_same = _pc(expect[i]) == _pc(got[k])
            pitch_ok += 1 if (pc_same if ignore_octave else exact) else 0
    pitch_rate = pitch_ok / len(pairs) if pairs else 0.0

    print()
    print("recall      %.0f%%  (%d of %d expected notes were found)"
          % (recall * 100, len(pairs), len(expect)))
    print("precision   %.0f%%  (%d of %d heard notes were ones you played)"
          % (precision * 100, len(used), len(got)))
    print("pitch       %.0f%%  (%d of %d matched notes had the right pitch%s)"
          % (pitch_rate * 100, pitch_ok, len(pairs),
             ", pitch class only" if ignore_octave else ""))

    missing = [expect[i] for i in range(len(expect)) if i not in found]
    extra = [got[k] for k in range(len(got)) if k not in used]
    if missing:
        print("missed      %s" % ", ".join(missing[:20]))
    if extra:
        print("invented    %s" % ", ".join(str(x) for x in extra[:20]))

    worst = max(0.0, 1.0 - min(recall, precision))
    if not got:
        verdict = "Nothing came back at all - check the microphone, not the model."
    elif recall >= 0.9 and precision >= 0.85 and pitch_rate >= 0.85:
        verdict = "This is usable: the app heard what you played."
    elif recall >= 0.7:
        verdict = "Partly usable: most of it landed, some notes were lost or added."
    else:
        verdict = "Not usable yet on this take: the read does not follow what you played."
    print()
    print("VERDICT     %s" % verdict)
    print("SCORE       recall %.2f  precision %.2f  pitch %.2f  (gap %.2f)"
          % (recall, precision, pitch_rate, worst))
    return {"recall": recall, "precision": precision, "pitch": pitch_rate}


def main(argv):
    expect, take_id, ignore_octave = _SCALE, "", False
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == "--expect" and i + 1 < len(argv):
            expect = [s.strip() for s in argv[i + 1].split(",") if s.strip()]
            i += 2
        elif a == "--take" and i + 1 < len(argv):
            take_id = argv[i + 1]
            i += 2
        elif a == "--ignore-octave":
            ignore_octave = True
            i += 1
        else:
            print("unknown argument %r" % a)
            return 2
    takes = _takes()
    if not takes:
        print("there is no finished take in %s - record one in Your solo first"
              % _store())
        return 1
    if take_id:
        chosen = [t for t in takes if take_id in ((t.get("id") or ""),
                                                 (t.get("job_id") or ""))]
        if not chosen:
            print("no finished take with id %r" % take_id)
            return 1
        take = chosen[0]
    else:
        take = takes[-1]
    report(take, expect, ignore_octave)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
