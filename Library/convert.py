#!/opt/homebrew/bin/python3
"""
Page -> MusicXML, cached.

homr reads a *rendered image* of a page and writes MusicXML beside it. We render
with PyMuPDF at 300 dpi and cache the result keyed by book + page, so any given
page is converted at most once and every later request is instant.

    convert.py <book.pdf> <page> [<page> ...]

Install the engine once with:  uv tool install 'homr[cpu]'
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import fitz

BASE = Path(os.environ.get("REALBOOK_HOME", "/Users/jjohnson/Jazz"))
EXERCISES = BASE / "Exercises"
LIBRARY = BASE / "Library"
XMLDIR = LIBRARY / "musicxml"
TMP = LIBRARY / "_tmp"
HOMR = str(Path.home() / ".local/bin/homr")
DPI = 300


def key(pdf: Path, page: int) -> str:
    return f"{pdf.parent.name}__{pdf.stem}__p{page}"


def cache_path(pdf: Path, page: int) -> Path:
    return XMLDIR / (key(Path(pdf), page) + ".musicxml")


def staff_path(pdf: Path, page: int) -> Path:
    return XMLDIR / (key(Path(pdf), page) + ".staffs.txt")


def nomusic_path(pdf: Path, page: int) -> Path:
    """Marker written when homr found no music on the page at all.

    Not every page of a method book is music - the front matter is a biography,
    a preface, a fingering table. homr exits non-zero on those ("No noteheads
    found") after a full inference pass. Recording that fact means the second
    request for the same page answers instantly instead of burning another pass.
    """
    return XMLDIR / (key(Path(pdf), page) + ".nomusic")


class NoNotation(Exception):
    """The page was read successfully but carries no notation to transcribe."""


def render(pdf, page: int, dpi: int = DPI) -> "fitz.Pixmap":
    doc = fitz.open(pdf)
    try:
        n = doc.page_count
        if not 1 <= page <= n:
            raise ValueError(f"{Path(pdf).name} has {n} pages; asked for {page}")
        return doc[page - 1].get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72))
    finally:
        doc.close()


def convert(pdf, page: int, force: bool = False, dpi: int = DPI) -> Path:
    """Render 1-based `page` of `pdf`, run homr, cache and return the MusicXML path.

    Also caches homr's staff positions (normalised system boxes) next to it, which
    is what lets us crop the page to the line a bar sits on.
    """
    pdf = Path(pdf)
    out = cache_path(pdf, page)

    if out.exists() and not force and out.stat().st_size > 200:
        return out
    if not force and nomusic_path(pdf, page).exists():
        raise NoNotation(f"{pdf.name} p{page} has no notation")

    XMLDIR.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)

    png = TMP / (key(pdf, page) + ".png")
    render(pdf, page, dpi=dpi).save(png)

    proc = subprocess.run(
        [HOMR, "--write-staff-positions", str(png)], cwd=TMP,
        capture_output=True, text=True, timeout=240,
    )
    if proc.returncode != 0:
        blob = (proc.stderr or "") + (proc.stdout or "")
        png.unlink(missing_ok=True)
        # homr says "No noteheads found" / "Found 0 staff line fragments" when
        # the page is prose, a table, or a photo. That is a real answer, not a
        # crash, so remember it and report it as such.
        if "No noteheads" in blob or "Found 0 staff line fragments" in blob:
            nomusic_path(pdf, page).write_text("no notation on this page\n")
            raise NoNotation(f"{pdf.name} p{page} has no notation")
        tail = " / ".join(ln for ln in blob.strip().splitlines()[-3:] if ln.strip())
        raise RuntimeError(f"homr failed on {pdf.name} p{page}: {tail or proc.returncode}")

    made = TMP / (png.stem + ".musicxml")
    if not made.exists() or made.stat().st_size < 200:
        raise RuntimeError(f"homr produced no MusicXML for {pdf.name} p{page}")
    made.replace(out)

    positions = TMP / (png.stem + ".txt")
    if positions.exists():
        positions.replace(staff_path(pdf, page))

    png.unlink(missing_ok=True)
    for junk in TMP.glob(png.stem + "_*"):
        junk.unlink(missing_ok=True)
    return out


def crop_bar(pdf, page: int, bar: int):
    """The image band holding `bar`: the system (line) it sits on, cropped.

    Returns a PIL image, or None if homr found no staff positions (caller then
    falls back to the whole page).
    """
    from PIL import Image

    import notation

    xml = convert(pdf, page)
    parsed = notation.parse(xml)
    if not 1 <= bar <= parsed["bars"]:
        return None
    boxes = notation.staff_boxes(staff_path(pdf, page))
    if not boxes or parsed["bars"] <= 0:
        return None

    idx = notation.staff_of_bar(parsed["bars"], len(boxes), bar)
    s = boxes[idx]

    png = TMP / (key(Path(pdf), page) + "_crop.png")
    TMP.mkdir(parents=True, exist_ok=True)
    render(pdf, page).save(png)
    im = Image.open(png).convert("RGB")
    W, H = im.size
    pad = 0.014
    top = max(0, int((s["cy"] - s["h"] / 2 - pad) * H))
    bottom = min(H, int((s["cy"] + s["h"] / 2 + pad) * H))
    cropped = im.crop((0, top, W, bottom))
    png.unlink(missing_ok=True)
    return cropped


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    book = Path(sys.argv[1]).resolve()
    for arg in sys.argv[2:]:
        path = convert(book, int(arg))
        print(f"{path.name}  {path.stat().st_size} bytes")
