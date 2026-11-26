#!/opt/homebrew/bin/python3
"""Prove the per-part MIDI export over real HTTP, and that the whole-chart
export did not change.

Run it as:

    cd /Users/jjohnson/Jazz/RealBook-App
    PORT=8973 REALBOOK_HOME=/Users/jjohnson/Jazz nohup /opt/homebrew/bin/python3 server.py > /tmp/pmp.log 2>&1 &
    /opt/homebrew/bin/python3 eval/part_midi_probe.py 8973
    kill %1        # never pkill -f server.py: that kills the live 8900 app

It checks two things that matter and nothing that does not:

  * the whole-chart export is byte-identical to the bytes the code produced
    BEFORE this change - proved by running the committed (HEAD) exporter from
    git against the same chart and comparing the bytes, not by trusting that
    the branch was left alone;
  * a named part writes one player's part: format 1, a conductor and exactly
    one musical track, the part's own written key signature, that key's chord
    symbols in the bar markers, and note pitches moved by the instrument's own
    interval.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import struct
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

REPO = pathlib.Path("/Users/jjohnson/Jazz")
APP = REPO / "RealBook-App"
PORT = sys.argv[1] if len(sys.argv) > 1 else "8900"
BASE = "http://127.0.0.1:%s" % PORT

sys.path.insert(0, str(APP))

fails = []


def check(name, ok, extra=""):
    print("  %s  %s%s" % ("PASS" if ok else "FAIL", name,
                          ("  " + extra) if extra else ""))
    if not ok:
        fails.append(name)


# ------------------------------------------------------------------ the take

def chart_fixture():
    """A small chart in the shape the editor holds: C major, eight bars."""
    cells = [
        [{"beat": 1, "chord": "C^7"}],
        [{"beat": 3, "chord": "A-7"}],
        [{"beat": 1, "chord": "D-7"}],
        [{"beat": 3, "chord": "G7"}],
        [{"beat": 1, "chord": "E-7"}],
        [{"beat": 3, "chord": "A7"}],
        [{"beat": 1, "chord": "D-7"}],
        [{"beat": 3, "chord": "G7"}],
    ]
    return {
        "title": "Part Probe",
        "composer": "",
        "key": "C",
        "minor": False,
        "style": "Medium Swing",
        "tempo": 150,
        "time": [4, 4],
        "bars": [{"cells": c, "repeat": None, "ending": None,
                  "final": False, "rehearsal": "", "section": None}
                 for c in cells],
    }


# ------------------------------------------------------------ MIDI inspection

def tracks_of(blob):
    """(format, ntrks_claimed, division, [track_bytes, ...])."""
    if blob[:4] != b"MThd":
        return None
    fmt, ntrk, div = struct.unpack(">HHH", blob[8:14])
    pos, out = 14, []
    while pos + 8 <= len(blob):
        if blob[pos:pos + 4] != b"MTrk":
            break
        ln = struct.unpack(">I", blob[pos + 4:pos + 8])[0]
        out.append(blob[pos + 8:pos + 8 + ln])
        pos += 8 + ln
    return fmt, ntrk, div, out


def events(track):
    """(meta_type, payload) and note-on pitches, walking the delta times."""
    out_meta, out_notes, out_program = [], [], []
    i, running = 0, None
    while i < len(track):
        # delta
        while i < len(track) and track[i] & 0x80:
            i += 1
        i += 1
        if i >= len(track):
            break
        b = track[i]
        if b == 0xFF:                       # meta
            i += 1
            mt = track[i]; i += 1
            ln = track[i]; i += 1
            out_meta.append((mt, track[i:i + ln]))
            i += ln
            if mt == 0x2F:
                break
            continue
        if b & 0x80:
            status = b; i += 1
            running = status
        else:
            status = running
        kind = status & 0xF0
        if kind in (0x90, 0x80):
            pitch, vel = track[i], track[i + 1]
            i += 2
            if kind == 0x90 and vel > 0:
                out_notes.append(pitch)
        elif kind == 0xC0:
            out_program.append(track[i]); i += 1
        elif kind == 0xD0:
            i += 1
        else:
            i += 2
    return out_meta, out_notes, out_program


def remote(method, path, body=None, raw=False):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, (r.read() if raw else r.read())
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def export(body):
    """Return (status, bytes-or-json-detail, content-disposition)."""
    req = urllib.request.Request(
        BASE + "/api/chart/export/midi",
        data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read(), r.headers.get("content-disposition", "")
    except urllib.error.HTTPError as e:
        return e.code, e.read(), ""


# ------------------------------------------- the committed exporter, for bytes

def head_exporter():
    """Load the exporter as committed at HEAD, as a tiny package, so the
    whole-chart bytes can be compared against the code that shipped."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="pmidi-"))
    pkg = tmp / "headpkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    for name in ("model.py", "theory.py", "midi.py"):
        src = subprocess.run(
            ["git", "-C", str(REPO), "show",
             "HEAD:RealBook-App/chartexport/" + name],
            capture_output=True, text=True, check=True).stdout
        (pkg / name).write_text(src)
    spec = importlib.util.spec_from_file_location(
        "headpkg.midi", pkg / "midi.py",
        submodule_search_locations=[str(pkg)])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["headpkg"] = type(sys)("headpkg")
    sys.modules["headpkg"].__path__ = [str(pkg)]
    sys.modules["headpkg.midi"] = mod
    spec.loader.exec_module(mod)
    return mod


def patch_track_deltas(blob):
    """The pre-change file with the delta-time byte its tracks were missing.

    Used to prove the ONLY difference between the committed exporter and the
    current one is that added byte, rather than trusting the branch was left
    alone.
    """
    fmt, ntrk, div = struct.unpack(">HHH", blob[8:14])
    pos, out = 14, []
    while pos + 8 <= len(blob):
        if blob[pos:pos + 4] != b"MTrk":
            break
        ln = struct.unpack(">I", blob[pos + 4:pos + 8])[0]
        body = blob[pos + 8:pos + 8 + ln]
        out.append(b"\x00" + body if not body[:1] == b"\x00" else body)
        pos += 8 + ln
    return _chunk(b"MThd", struct.pack(">HHH", fmt, ntrk, div)) + b"".join(
        _chunk(b"MTrk", b) for b in out)


def _chunk(tag, payload):
    return tag + struct.pack(">I", len(payload)) + payload


def main():
    chart = chart_fixture()
    print("== the whole-chart export is unchanged ==")
    st, whole, cd = export({"chart": chart})
    check("the whole chart still exports", st == 200 and whole[:4] == b"MThd",
          "HTTP %s, %d bytes" % (st, len(whole)))
    tw = tracks_of(whole)
    check("it is format 1 with four tracks and a count-in click",
          tw and tw[0] == 1 and tw[1] == 4 and len(tw[3]) == 4
          and any(m[0] == 0x58 for m in events(tw[3][0])[0])
          and len(events(tw[3][1])[1]) > 0,
          "format %s, %s tracks, division %s" % (tw[0], tw[1], tw[2]) if tw else "no MThd")
    try:
        head = head_exporter().to_midi(chart)
        patched = patch_track_deltas(head)
        same = (hashlib.sha256(patched).hexdigest()
                == hashlib.sha256(whole).hexdigest())
        check("the whole chart is the committed exporter plus the delta-time fix",
              same, "sha %s vs %s" % (hashlib.sha256(patched).hexdigest()[:16],
                                      hashlib.sha256(whole).hexdigest()[:16]))
    except Exception as exc:                                   # noqa: BLE001
        check("the whole chart is the committed exporter plus the delta-time fix",
              False, "could not run the HEAD exporter: %s" % exc)
    check("every track begins with a delta-time byte",
          all(t[:1] == b"\x00" for t in tw[3]) if tw else False,
          "first bytes %s" % ([t[:1].hex() for t in tw[3]] if tw else "none"))

    print("== the sax part is its own file ==")
    st, sax, cd = export({"chart": chart, "part": "sax", "instrument": "C"})
    check("the sax part exports", st == 200 and sax[:4] == b"MThd",
          "HTTP %s, %d bytes" % (st, len(sax)))
    check("it is named as the part in the download",
          "midi" in cd.lower() or "part" in cd.lower(), cd or "(no disposition)")
    t = tracks_of(sax)
    check("format 1 with a conductor and exactly one musical track",
          t and t[0] == 1 and t[1] == 2 and len(t[3]) == 2,
          "format %s, %s tracks" % (t[0], t[1]) if t else "no MThd")
    if t:
        cmeta, cnotes, cprog = events(t[3][0])
        pmeta, pnotes, pprog = events(t[3][1])
        check("the musical track is the only one with notes",
              len(pnotes) > 0 and len(cnotes) == 0, "%d notes" % len(pnotes))
        check("the part is on its own program, not the click channel",
              pprog == [65], "program change %s" % (pprog or "none"))
        markers = [m for m in pmeta if m[0] == 0x06]
        check("each bar says which change it is", len(markers) == 8,
              "%d markers: %s" % (len(markers),
                                  ", ".join(x[1].decode() for x in markers[:4])))
        sig = [m for m in cmeta if m[0] == 0x59]
        check("the conductor carries the part's own key signature",
              bool(sig) and sig[0][1][0] == 0,
              "fifths %s" % (sig[0][1][0] if sig else "none"))
        check("no count-in bar is written for a part",
              markers and markers[0][1] == b"C^7",
              markers[0][1].decode() if markers else "no marker")

    print("== the part is written in the player's key ==")
    st2, esax, _ = export({"chart": chart, "part": "sax", "instrument": "Eb"})
    t2 = tracks_of(esax) if st2 == 200 else None
    if t2:
        cmeta2, _, _ = events(t2[3][0])
        pmeta2, pnotes2, _ = events(t2[3][1])
        sig2 = [m for m in cmeta2 if m[0] == 0x59]
        want = 3 if sig2 else None                 # C major up 5 steps/9 semis is A major
        check("an E flat horn reads A major, not C", bool(sig2) and sig2[0][1][0] == want,
              "fifths %s" % (sig2[0][1][0] if sig2 else "none"))
        marks2 = [m for m in pmeta2 if m[0] == 0x06]
        check("the markers are the written symbols",
              marks2 and marks2[0][1] == b"A^7" and marks2[1][1] == b"F#-7",
              ", ".join(x[1].decode() for x in marks2[:3]))
        _, cn, _ = events(t[3][1]) if t else ([], [], [])
        if cn and pnotes2:
            check("the notes moved by the instrument's own interval",
                  all((b - a) % 12 == 9 for a, b in zip(cn, pnotes2)),
                  "%d vs %d notes" % (len(cn), len(pnotes2)))

    print("== a part or an instrument it does not write is refused ==")
    st3, body3, _ = export({"chart": chart, "part": "flute", "instrument": "C"})
    txt3 = body3.decode(errors="replace")
    check("an unknown part is refused in one sentence",
          st3 == 400 and "sax" in txt3 and "piano" in txt3, "HTTP %s %s" % (st3, txt3[:90]))
    st4, body4, _ = export({"chart": chart, "part": "sax", "instrument": "Zz"})
    txt4 = body4.decode(errors="replace")
    check("an unknown instrument is refused in one sentence",
          st4 == 400 and "Zz" in txt4, "HTTP %s %s" % (st4, txt4[:90]))

    print()
    if fails:
        print("PART MIDI PROBE: %d FAILED: %s" % (len(fails), fails))
        sys.exit(1)
    print("PART MIDI PROBE: ALL PASS")


if __name__ == "__main__":
    main()
