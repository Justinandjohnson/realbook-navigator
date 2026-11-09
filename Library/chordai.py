#!/opt/homebrew/bin/python3
"""Read the chord changes off a lead-sheet page.

Why this exists
---------------
Every local model we tried (SmolDocling/granite_docling via docling, dots.ocr 3B,
tesseract, RapidOCR, Apple Vision, the mlx paths) was *inconsistent*: correct on
some pages, silent or looping on others, and useless on the handwritten classic
Real Books.  A hosted frontier vision model reads every page we have tested --
typeset New Real Book pages AND handwritten classic Real Book pages -- correctly,
in about 3.5 s, for well under a cent a page.

The contract
------------
Nothing here is allowed to guess.  The prompt asks for UNCLEAR when a symbol
cannot be read, and every result is stamped with its book and page and returned
with the note that it is machine-read.  The app shows it as a clearly-labelled
"changes read from the page" aid, never as the authority.

Output shape (per page)
-----------------------
    {book, page, title, composer, key, handwritten, chords: [...],
     unclear: n, notes, seconds, chars, source}

CLI
---
    chordai.py one <pdf> <page>     read a single page, print JSON
    chordai.py test <pdf> <a> <b>   read a few pages in one process
"""
from __future__ import annotations

import base64
import json
import os
import re
import sys
import time
import pathlib
import plistlib
import urllib.request

BASE = pathlib.Path("/Users/jjohnson/Jazz")
LIB = BASE / "Library"
CACHE = LIB / "chordai"                 # raw JSON answers, one file per page
PLIST = pathlib.Path.home() / "Library/LaunchAgents/com.jjohnson.realbook.plist"

MODEL = os.environ.get("CHORD_MODEL") or "gpt-4o"
DPI = int(os.environ.get("CHORD_DPI") or 200)
URL = "https://api.openai.com/v1/chat/completions"
SOURCE = "openai vision - machine read, check the chart"

PROMPT = (
    "You are reading one page of a jazz lead sheet. Read it exactly as printed.\n"
    "Return ONLY a JSON object with these keys:\n"
    '  "title": the tune title as printed (empty string if absent)\n'
    '  "composer": the composer/credit line as printed (empty string if absent)\n'
    '  "key": the key signature, e.g. "E flat", "C", "B flat minor" (empty if unclear)\n'
    '  "handwritten": true if the music is handwritten, else false\n'
    '  "chords": an array of every chord symbol on the page, in reading order:\n'
    "       top to bottom by system, left to right within a system.\n"
    "       Write each symbol as printed, e.g. \"Am6\", \"Dm7\", \"Bm7(b5)\",\n"
    "       \"E7(#9)\", \"BbMA7\", \"(G7)\" for a bracketed alternate.\n"
    "       One entry per symbol. If a symbol is unreadable write \"UNCLEAR\".\n"
    "       Do NOT invent chords, do not repeat a chord that is not printed.\n"
    '  "notes": one short sentence about anything else notable, or ""\n'
    "Never guess. If the changes cannot be read, say so in notes and use UNCLEAR."
)


# --------------------------------------------------------------- api key

def api_key() -> str:
    """The OpenAI key: the environment first, then the launchd plist."""
    k = (os.environ.get("OPENAI_API_KEY") or "").strip()
    if k:
        return k
    try:
        with open(PLIST, "rb") as fh:
            env = plistlib.load(fh).get("EnvironmentVariables") or {}
        return (env.get("OPENAI_API_KEY") or "").strip()
    except Exception:
        return ""


# --------------------------------------------------------------- helpers

def render(pdf, page, dpi=DPI, out=None):
    """One page -> PNG (temp file), returns the path."""
    import fitz
    tmpdir = CACHE / "_tmp"
    tmpdir.mkdir(parents=True, exist_ok=True)
    out = pathlib.Path(out) if out else (tmpdir / f"{pathlib.Path(pdf).stem}__p{page}.png")
    with fitz.open(pdf) as doc:
        pix = doc[page - 1].get_pixmap(dpi=dpi)
        pix.save(out)
    return out


def _post(png, key, model=MODEL, timeout=120):
    """One vision call.  Returns (text, seconds)."""
    b64 = base64.b64encode(pathlib.Path(png).read_bytes()).decode()
    body = json.dumps({
        "model": model,
        "max_tokens": 900,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": PROMPT},
                {"type": "image_url",
                 "image_url": {"url": "data:image/png;base64," + b64}},
            ],
        }],
    }).encode()
    req = urllib.request.Request(URL, data=body, headers={
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
    })
    # The batch can outrun the account's rate limit, so back off and retry
    # rather than burning a page. Only 429s are retried.
    last = None
    for wait in (0, 6, 15, 30, 60, 120):
        if wait:
            time.sleep(wait)
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            txt = data["choices"][0]["message"]["content"]
            return txt, round(time.time() - t0, 1)
        except Exception as e:
            code = getattr(e, "code", None)
            if code != 429 and "429" not in str(e):
                raise
            last = e
    raise last


def parse_answer(txt):
    """The model's JSON -> the fields we store (never fails hard)."""
    got = {}
    try:
        got = json.loads(txt)
    except Exception:
        m = re.search(r"\{.*\}", txt or "", re.S)
        if m:
            try:
                got = json.loads(m.group(0))
            except Exception:
                got = {}
    chords = got.get("chords") or []
    if isinstance(chords, str):
        chords = [c.strip() for c in re.split(r"[,\n|]", chords) if c.strip()]
    chords = [str(c).strip() for c in chords if str(c).strip()]
    return {
        "title": (got.get("title") or "").strip(),
        "composer": (got.get("composer") or "").strip(),
        "key": (got.get("key") or "").strip(),
        "handwritten": bool(got.get("handwritten")),
        "chords": chords,
        "unclear": sum(1 for c in chords if "UNCLEAR" in c.upper()),
        "notes": (got.get("notes") or "").strip(),
    }


# --------------------------------------------------------------- the reader

def read_page(pdf, page, force=False, dpi=DPI, model=MODEL, verbose=False):
    """Read one page.  Cached: a page is only ever sent to the API once."""
    CACHE.mkdir(parents=True, exist_ok=True)
    stem = pathlib.Path(pdf).stem
    dest = CACHE / f"{stem}__p{page}.json"
    book = stem.replace("New_Real_Book_Vol", "nrb").replace("Real_Book_Vol", "rb")
    book = re.sub(r"_(Eb|Bb|C|BassClef|F)$", "", book).lower()

    if dest.exists() and not force:
        try:
            return json.loads(dest.read_text())
        except Exception:
            pass

    key = api_key()
    if not key:
        raise RuntimeError("no OPENAI_API_KEY in the environment or the launchd plist")

    png = render(pdf, page, dpi=dpi)
    try:
        txt, secs = _post(png, key, model=model)
    finally:
        try:
            png.unlink()
        except Exception:
            pass

    out = {"book": book, "page": page, "dpi": dpi, "model": model,
           "seconds": secs, "chars": len(txt or ""), "source": SOURCE}
    out.update(parse_answer(txt))
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    if verbose:
        print(f"  p{page}: {len(out['chords'])} chords, {secs}s, "
              f"key={out['key']!r}, title={out['title']!r}", flush=True)
    return out


def chord_line(chords):
    return " | ".join(chords)


def main(argv):
    if len(argv) < 2 or argv[0] not in ("one", "test"):
        print(__doc__)
        return 2
    cmd = argv[0]
    pdf = argv[1]
    if cmd == "one":
        pages = [int(argv[2])]
    else:
        pages = [int(p) for p in argv[2:]]
    for p in pages:
        out = read_page(pdf, p, verbose=False)
        print(json.dumps(out, ensure_ascii=False, indent=1))
        print("  " + chord_line(out["chords"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
