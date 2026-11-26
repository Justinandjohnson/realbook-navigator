#!/opt/homebrew/bin/python3
"""TEST-ONLY: read a chart back out of an exported ``irealb://`` or its plain text.

This module is test evidence. It is NOT part of the app: the app's own reader
for the format is the ``songbook`` change's codec, and this exists so the
exporter can be proved by re-reading what it wrote. It lives in ``eval/`` and is
never shipped.

Two entries:

* :func:`from_plain` - the format's plain chord-progression text -> a chart.
* :func:`decode`     - an ``irealb://`` URL (or a bare payload) -> a chart.

Rhythmic placement: the format carries a chord's length as *space*, so a decoded
bar's chords take the format's own even spacing (the spacing the editor writes
and the spacing the format's own rule implies). Chord order, the tune's key,
style, time signature, sections, repeats and endings are all read back exactly.
"""
from __future__ import annotations

import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chartexport import irealb, model  # noqa: E402
from chartexport.edit import distribute  # noqa: E402

_SPECIAL = ("T\\d{2}", r"\*[A-Za-z]", "N[0-9]", "<[^>]*>", r"[|\[\]{}Z]")
_TOKEN_RE = re.compile("|".join(_SPECIAL))
_CELL_RE = re.compile(r"[^ |\[\]{}Z<>]+")

_REHEARSAL = {"S": "Segno", "Q": "Coda", "<Fine>": "Fine", "<D.C.>": "D.C."}


def _split_record(text):
    parts = text.split("=")
    music_at = None
    for i, f in enumerate(parts):
        if f.startswith(irealb.SENTINEL):
            music_at = i
            break
    if music_at is None:
        raise model.ChartError("this is not a chart: no sentinel was found")
    if music_at < 6:
        raise model.ChartError("this is not a chart: the record is too short")
    if music_at + 3 > len(parts) - 1:
        raise model.ChartError("this is not a chart: the record is cut short")
    head = parts[music_at - 6:music_at]
    tail = parts[music_at + 1:music_at + 4]
    return head, parts[music_at], tail


def plain_of(url):
    """The plain chart text inside an ``irealb://`` URL or a bare payload."""
    text = str(url or "").strip()
    if text.startswith("irealb://"):
        text = text[len("irealb://"):]
    text = urllib.parse.unquote(text)
    _head, music, _tail = _split_record(text)
    if not music.startswith(irealb.SENTINEL):
        raise model.ChartError("this is not a chart: no sentinel was found")
    body = music[len(irealb.SENTINEL):]
    unshuffled = irealb.obfusc50(body)
    return (unshuffled.replace("XyQ", "   ")
            .replace("LZ", " |")
            .replace("Kcl", "| x"))


def decode(url):
    """An ``irealb://`` URL (or a bare payload) -> a chart."""
    text = str(url or "").strip()
    if text.startswith("irealb://"):
        text = text[len("irealb://"):]
    # a bare payload may still be percent-encoded; a plain record is not.
    if "%" in text and irealb.SENTINEL not in text:
        text = urllib.parse.unquote(text)
    elif irealb.SENTINEL in text:
        text = urllib.parse.unquote(text) if "%" in text.split("=")[0] else text
    head, _music, tail = _split_record(text)
    chart = from_plain(plain_of(url))
    chart["title"] = urllib.parse.unquote(head[0])
    chart["composer"] = urllib.parse.unquote(head[1])
    chart["style"] = urllib.parse.unquote(head[3]) or model.DEFAULT_STYLE
    key = urllib.parse.unquote(head[4])
    if key.endswith("-"):
        chart["minor"] = True
        key = key[:-1]
    chart["key"] = key or chart["key"]
    if tail:
        try:
            if int(tail[1] or 0) > 0:
                chart["tempo"] = int(tail[1])
        except (ValueError, IndexError):
            pass
    return model.normalise(chart)


def from_plain(plain):
    """The format's plain chord text -> a chart."""
    if not isinstance(plain, str) or not plain.strip():
        raise model.ChartError("this is not a chart: the plain text is empty")
    s = plain
    time = [4, 4]
    bars = []
    cur = _new_bar()
    open_bar = False

    def close(repeat=None, final=False):
        nonlocal cur, open_bar
        if repeat:
            cur["repeat"] = repeat
        if final:
            cur["final"] = True
        bars.append(cur)
        cur = _new_bar()
        open_bar = False

    i = 0
    n = len(s)
    pending = {"section": "", "ending": 0}

    def open_new(tok):
        nonlocal cur, open_bar
        cur = _new_bar()
        cur["section"] = pending["section"]
        cur["ending"] = pending["ending"]
        pending["section"], pending["ending"] = "", 0
        if tok == "{":
            cur["repeat"] = "open"
        open_bar = True

    i = 0
    while i < n:
        m = _TOKEN_RE.match(s, i)
        if m:
            tok = m.group(0)
            if tok in "|[{":
                if open_bar:
                    close()
                open_new(tok)
            elif tok in "]}":
                if open_bar:
                    close(repeat="close" if tok == "}" else None)
                elif tok == "]":
                    pass
            elif tok == "Z":
                if open_bar:
                    close(final=True)
                elif bars:
                    bars[-1]["final"] = True
            elif tok.startswith("T"):
                try:
                    time = model.TOK_TIME[tok]
                except KeyError:
                    raise model.ChartError("%r is not a time signature this reader knows" % tok)
            elif tok.startswith("*"):
                _ltr = tok[1:2]
                _ltr = "V" if _ltr.lower() == "v" else _ltr
                if open_bar:
                    cur["section"] = _ltr
                else:
                    pending["section"] = _ltr
            elif tok.startswith("N"):
                if open_bar:
                    cur["ending"] = int(tok[1])
                else:
                    pending["ending"] = int(tok[1])
            elif tok.startswith("<"):
                cur["rehearsal"] = _REHEARSAL.get(tok, "")
            i = m.end()
            continue
        cm = _CELL_RE.match(s, i)
        if cm:
            _add_token(cur, cm.group(0))
            i = cm.end()
            continue
        i += 1

    if open_bar:
        close()
    if not bars:
        raise model.ChartError("this is not a chart: no bars were found")

    beats = time[0]
    for bar in bars:
        for cell, beat in zip(bar["cells"], distribute(len(bar["cells"]), beats)):
            cell["beat"] = beat
    chart = {
        "id": "", "title": "", "composer": "", "style": model.DEFAULT_STYLE,
        "key": "C", "minor": False, "tempo": 120, "time": list(time),
        "sections": [], "bars": bars,
    }
    return model.normalise(chart)


def _new_bar():
    return {"section": "", "cells": [], "repeat": "", "ending": 0,
            "final": False, "rehearsal": ""}


_SKIP = frozenset({"Y", "YY", "YYY", "U", "S", "f", "Q", "pp", "T", ""})


def _add_token(bar, text):
    tok = str(text or "").strip()
    if tok in _SKIP:
        return
    # the format's own non-chord furniture inside a cell
    if tok[0] in ("s", "l") and len(tok) > 1 and tok[1:2] not in ("", " ", "u"):
        tok = tok[1:]                     # a chord-size toggle, not music
    if "*" in tok:
        tok = tok.split("*", 1)[0]        # a custom quality wrapper
    tok = tok.strip("()")
    parts = tok.split(",")
    prim = parts[0].strip().strip("()")
    if not prim:
        return
    try:
        prim = model.canonical_chord(prim)
        alt = model.canonical_chord(parts[1].strip().strip("()")) if len(parts) > 1 \
            and parts[1].strip().strip("()") else ""
    except model.ChartError:
        return                            # an unknown token is skipped, never invented
    bar["cells"].append({"beat": 1, "chord": prim, "alternate": alt})
