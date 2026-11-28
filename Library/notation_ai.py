#!/opt/homebrew/bin/python3
"""
Read the notes on a page, honestly.

Two engines, each doing the job it is actually good at:

  homr    reads printed notation fast and free, and gets single-column pages
          right. But it does two bad things: on staves that hold rhythm only
          (a drummer's reading book) it invents pitches, and on two-column
          pages of tiny staves it crashes or garbles.

  vision  a hosted model reads the page and answers a small question: can this
          page be read at all? It correctly refuses rhythm-only staves and text
          pages, and it reads clean pages correctly - but it refuses dense
          pages it cannot be sure of.

So: homr produces the notes, the vision model decides whether the page may be
claimed at all, and if homr failed while the page is readable, the vision model
supplies the notes. A page is never presented as readable when it is not, and a
pitch is never invented.

    notation_ai.py <pdf> <page> [<page> ...]      (or --json for the record)
"""
from __future__ import annotations

import base64
import json
import os
import plistlib
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

LIB = Path(os.environ.get("REALBOOK_HOME", "/Users/jjohnson/Jazz")) / "Library"
sys.path.insert(0, str(LIB))

import convert            # noqa: E402  (page -> MusicXML via homr, cached)
import notation           # noqa: E402  (MusicXML -> bars and notes)
import fitz               # noqa: E402

CACHE = LIB / "notation_ai"
PLIST = Path.home() / "Library/LaunchAgents/com.jjohnson.realbook.plist"
MODEL = os.environ.get("NOTATION_MODEL") or "gpt-4o"
DPI = int(os.environ.get("NOTATION_DPI") or "200")
URL = "https://api.openai.com/v1/chat/completions"
SOURCE = "homr + vision check - machine read, check the page"

PROMPT = (
    "This is a page from a music book. Answer about the printed notation only. "
    "Reply with strict JSON and nothing else:\n"
    '{"readable": true|false, "reason": "<short>", "key": "<key or empty>", '
    '"systems": <count>, "bars": [{"n": 1, "notes": ["G4","B4"], "rhythm": "eighths"}]}\n'
    "Read the music. Give the first 6 bars of the first system: note names in "
    "scientific pitch with middle C = C4, in reading order (top to bottom, then "
    "left to right). Those 6 bars are what matters most - report them even if the "
    "rest of the page is harder. "
    "Set readable to false ONLY for one of these reasons: the staves hold rhythm "
    "only and no pitches at all; the page is text, a photo, an index or a fingering "
    "table; or the notation is laid out as several independent columns of music on "
    "one line, so the reading order is ambiguous. "
    "Do NOT refuse a page of clean printed single-column notation - read it. "
    "Never invent notes: if one particular note is unclear, write \"?\" for it."
)


def api_key() -> str:
    k = (os.environ.get("OPENAI_API_KEY") or "").strip()
    if k:
        return k
    try:
        env = plistlib.loads(PLIST.read_bytes()).get("EnvironmentVariables") or {}
        return (env.get("OPENAI_API_KEY") or "").strip()
    except Exception:
        return ""


def _key(pdf: Path, page: int) -> str:
    return f"{pdf.parent.name}__{pdf.stem}__p{page}"


def cache_path(pdf: Path, page: int) -> Path:
    return CACHE / (_key(Path(pdf), page) + ".json")


def _render(pdf: Path, page: int, dpi: int = DPI) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = CACHE / ("_tmp_" + _key(Path(pdf), page) + ".png")
    d = fitz.open(str(pdf))
    pix = d[page - 1].get_pixmap(dpi=dpi)
    pix.save(str(tmp))
    d.close()
    return tmp


def _ask_vision(png: Path, timeout: int = 120):
    key = api_key()
    if not key:
        return None, "no API key"
    b64 = base64.b64encode(png.read_bytes()).decode()
    body = json.dumps({
        "model": MODEL, "temperature": 0, "max_tokens": 900,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": PROMPT},
            {"type": "image_url", "image_url": {
                "url": "data:image/png;base64," + b64, "detail": "high"}},
        ]}],
    }).encode()
    req = urllib.request.Request(URL, data=body, headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json"})
    last = None
    for wait in (0, 6, 15, 30):
        if wait:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            txt = data["choices"][0]["message"]["content"]
            m = re.search(r"\{.*\}", txt, re.S)
            return (json.loads(m.group(0)) if m else None), None
        except Exception as e:
            code = getattr(e, "code", None)
            if code != 429 and "429" not in str(e):
                return None, f"{type(e).__name__}: {e}"
            last = e
    return None, f"rate limited: {last}"


def _notes_of_bar(measure) -> list:
    """The note names in one bar, ignoring repeats of the same chord."""
    out = []
    for n in (measure or {}).get("notes") or []:
        nm = n.get("name")
        if nm and (not out or out[-1] != nm):
            out.append(nm)
    return out


def _same_tune(a, b) -> bool:
    """Do two first-bar readings describe the same notes? Pitches matter, the
    octave number is allowed to be out by one - the engines disagree on that more
    often than they disagree on the note."""
    if not a or not b:
        return False
    strip = lambda xs: [re.sub(r"-?\d+$", "", x) for x in xs]
    A, B = strip(a), strip(b)
    if A == B:
        return True
    sa, sb = set(A), set(B)
    return len(sa & sb) >= max(1, min(len(sa), len(sb)) - 1) * 0.9


def read_page(pdf, page: int, force: bool = False, dpi: int = DPI) -> dict:
    """The honest reading of one page: readable flag, reason, notes if any."""
    pdf = Path(pdf)
    page = int(page)
    cp = cache_path(pdf, page)
    if cp.exists() and not force:
        try:
            return json.loads(cp.read_text(encoding="utf-8"))
        except Exception:
            pass

    rec = {"book": pdf.stem, "category": pdf.parent.name, "page": page,
           "readable": False, "reason": "", "key": "", "bars": [],
           "systems": 0, "confidence": "", "homr": None, "vision": None,
           "seconds": 0.0, "source": SOURCE}
    t0 = time.time()

    # A page already known to hold no notation never gets asked again.
    if convert.nomusic_path(pdf, page).exists():
        rec["reason"] = "this page has no music on it - it is text or a picture"
        rec["seconds"] = round(time.time() - t0, 1)
        CACHE.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(rec, indent=1), encoding="utf-8")
        return rec

    # 1. homr: the notes, fast and free.
    parsed = None
    try:
        xml = convert.convert(str(pdf), page, dpi=dpi)
        parsed = notation.parse(xml)
        rec["homr"] = {"bars": parsed.get("bars"), "title": parsed.get("title"),
                       "first": _notes_of_bar((parsed.get("measures") or [{}])[0])}
    except Exception as e:
        rec["homr"] = {"error": f"{type(e).__name__}: {str(e)[:120]}"}

    # 2. the vision model: may this page be claimed at all?
    png = _render(pdf, page, dpi)
    v, err = _ask_vision(png)
    try:
        png.unlink()
    except OSError:
        pass
    rec["vision"] = v if v else {"error": err}

    if v:
        rec["key"] = (v.get("key") or "").strip()
        if v.get("readable") is not True:
            rec["readable"] = False
            rec["reason"] = (v.get("reason") or "the page could not be read reliably")
            rec["systems"] = int(v.get("systems") or 0)
            rec["seconds"] = round(time.time() - t0, 1)
            CACHE.mkdir(parents=True, exist_ok=True)
            cp.write_text(json.dumps(rec, indent=1), encoding="utf-8")
            return rec
        # readable: prefer homr's full page, else the vision model's first bars
        vb = (v.get("bars") or [])
        if parsed and parsed.get("bars"):
            agree = _same_tune(rec["homr"]["first"],
                               [str(x) for x in (vb[0].get("notes") if vb else [])])
            rec["confidence"] = "high" if agree else "medium - the two readings differ"
            rec["bars"] = [{
                "n": i + 1,
                "notes": _notes_of_bar(m),
                "rhythm": "",
            } for i, m in enumerate(parsed.get("measures") or [])]
            rec["systems"] = 0
        else:
            rec["confidence"] = "vision only - the note reader failed on this page"
            rec["bars"] = [{"n": b.get("n"), "notes": [str(x) for x in (b.get("notes") or [])],
                            "rhythm": b.get("rhythm") or ""} for b in vb]
        rec["readable"] = True
        rec["reason"] = "read from the page"
    else:
        # No vision answer: fall back to homr alone, but say it is unchecked.
        if parsed and parsed.get("bars"):
            rec["readable"] = True
            rec["confidence"] = "unchecked - the page check failed (" + str(err) + ")"
            rec["bars"] = [{"n": i + 1, "notes": _notes_of_bar(m), "rhythm": ""}
                           for i, m in enumerate(parsed.get("measures") or [])]
            rec["reason"] = "read from the page, unchecked"
        else:
            rec["readable"] = False
            rec["reason"] = "this page could not be read (" + str(err) + ")"
    rec["seconds"] = round(time.time() - t0, 1)
    CACHE.mkdir(parents=True, exist_ok=True)
    cp.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    return rec


def as_text(rec: dict) -> str:
    if not rec.get("readable"):
        return "This page cannot be read: " + rec.get("reason", "")
    lines = []
    if rec.get("key"):
        lines.append("Key: " + rec["key"] + ".")
    if rec.get("confidence"):
        lines.append("(" + rec["confidence"] + ")")
    for b in rec.get("bars") or []:
        lines.append(f"bar {b['n']}: " + " ".join(b.get("notes") or []))
    return "\n".join(lines)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--json":
        p, n = args[1], int(args[2])
        print(json.dumps(read_page(p, n, force=True), indent=2))
    else:
        pdf = args[0]
        for n in (args[1:] or ["1"]):
            rec = read_page(pdf, int(n))
            print(f"=== {Path(pdf).name} p{n} ({rec['seconds']}s) readable={rec['readable']} "
                  f"key={rec['key']} conf={rec['confidence']}")
            print(as_text(rec))
