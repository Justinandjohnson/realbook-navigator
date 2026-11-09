#!/opt/homebrew/bin/python3
"""OCR the practice books that have no text layer.

Writes the same sidecar format the native extractor uses, so the FTS5 index can
treat OCR'd books and native-text books identically:

    ###PAGE 1
    <text of page 1>
    ###PAGE 2
    ...

Usage:
    ocr.py list                 # books that still need OCR
    ocr.py <cat> <file> [...]   # OCR these books
    ocr.py all                  # OCR every missing book (long)

Renders at 300 dpi with PyMuPDF, runs tesseract --psm 6, deletes the temp image.
Only writes inside Library/text/.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path("/Users/jjohnson/Jazz")
EX = BASE / "Exercises"
LIB = BASE / "Library"
TEXT = LIB / "text"
TESS = "/opt/homebrew/bin/tesseract"
DPI = int(os.environ.get("OCR_DPI") or 300)
CATS = ["tone", "scales", "modes", "triads", "intervals", "rhythm", "theory"]


def shelf():
    """[(cat, file, title, path)] for every book on the shelf."""
    out = []
    for cat in CATS:
        man = EX / cat / f"manifest_{cat}.json"
        if not man.exists():
            continue
        try:
            items = json.loads(man.read_text(encoding="utf-8"))
        except Exception:
            continue
        for it in items:
            f = it.get("file")
            p = EX / cat / str(f)
            if f and p.exists():
                out.append((cat, f, it.get("title") or f, p))
    return out


def sidecar(cat, file):
    return TEXT / f"{cat}__{Path(file).stem}.txt"


def has_text(cat, file):
    p = sidecar(cat, file)
    return p.exists() and p.stat().st_size > 40


def missing():
    return [r for r in shelf() if not has_text(r[0], r[1])]


def ocr_page(doc, n):
    """Render page n (1-based) and OCR it."""
    import fitz
    page = doc[n - 1]
    pix = page.get_pixmap(dpi=DPI)
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
        tmp = tf.name
    try:
        pix.save(tmp)
        r = subprocess.run([TESS, tmp, "stdout", "--psm", "6"],
                           capture_output=True, text=True, timeout=120)
        return (r.stdout or "").strip()
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def page_text(doc, n):
    """Use the page's own text layer when it has one (exact, instant);
    fall back to OCR only for image-only pages. Per page, so a book that is
    mostly scans with a few digital pages is handled correctly."""
    t = doc[n - 1].get_text().strip()
    if len(t) > 200:
        return t
    return ocr_page(doc, n)


def book_kind(doc):
    """'native' if the PDF carries its own text layer, else 'image'.

    Decided once per book, not per page: OCR-ing a book that already has a
    text layer is redundant, and running tesseract over a notation page only
    recovers headers while costing ~2s a page. A book counts as native when at
    least a third of sampled pages carry real text."""
    n = len(doc)
    step = max(1, n // 12)
    hits = total = 0
    for i in range(0, n, step):
        total += 1
        if len(doc[i].get_text().strip()) > 50:
            hits += 1
    return "native" if hits >= max(1, total // 3) else "image"


def extract_page(doc, n, kind):
    """Native text for a native book; OCR for an image-only book."""
    if kind == "native":
        return doc[n - 1].get_text().strip()
    return ocr_page(doc, n)


def ocr_book(cat, file, path):
    import fitz
    dest = sidecar(cat, file)
    with fitz.open(str(path)) as doc:
        n = len(doc)
        kind = book_kind(doc)
        parts = []
        for i in range(1, n + 1):
            try:
                t = extract_page(doc, i, kind)
            except Exception as e:
                t = ""
                print(f"    page {i}: {e}", file=sys.stderr)
            parts.append(f"###PAGE {i}\n{t}")
    dest.write_text("\n".join(parts), encoding="utf-8")
    return n, dest, kind


def main():
    TEXT.mkdir(parents=True, exist_ok=True)
    args = sys.argv[1:]
    if not args or args[0] == "list":
        miss = missing()
        print(f"{len(miss)} books need OCR")
        for cat, f, title, _ in miss:
            print(f"  {cat:10s} {title[:52]:52s} {f}")
        return
    if args[0] == "all":
        todo = missing()
    else:
        want = set(args)
        todo = [r for r in shelf() if r[0] in want or r[1] in want]
    for cat, file, title, path in todo:
        print(f"[{cat}] {title[:60]}", flush=True)
        try:
            n, dest, kind = ocr_book(cat, file, path)
            print(f"  -> {n} pages ({kind}) -> {dest.name}", flush=True)
        except Exception as e:
            print(f"  FAILED: {e}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
