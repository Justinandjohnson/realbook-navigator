#!/opt/homebrew/bin/python3
"""Batch-read the changes off every Eb Real Book page and keep them on disk.

Reads all five Eb books page by page with Library/chordai.py, writing one JSON
per book into Library/harmony_ai/<book>.json.  Safe to interrupt and re-run:

  * chordai caches each page's answer, so a page is never paid for twice;
  * the per-book file is rewritten after EVERY page (atomic replace);
  * pages already present are skipped on the next run.

The result is a durable record of what each page actually says -- the raw input
for the coach.  Every page carries its own book, page, key, title and the
machine-read warning; nothing is invented.

CLI
---
    harmony_ai_batch.py                 every book, resume where we left off
    harmony_ai_batch.py nrb1            one book
    harmony_ai_batch.py nrb1 8 40       an inclusive page range
    harmony_ai_batch.py --status        how far along each book is
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import chordai  # noqa: E402

BASE = pathlib.Path("/Users/jjohnson/Jazz")
EB = BASE / "RealBook-Eb"
OUT = BASE / "Library" / "harmony_ai"
LOG = BASE / "Library" / "harmony_ai.log"

BOOKS = {
    "rb1": "Real_Book_Vol1_Eb.pdf",
    "rb2": "Real_Book_Vol2_Eb.pdf",
    "nrb1": "New_Real_Book_Vol1_Eb.pdf",
    "nrb2": "New_Real_Book_Vol2_Eb.pdf",
    "nrb3": "New_Real_Book_Vol3_Eb.pdf",
}


def log(msg):
    line = f"{time.strftime('%H:%M:%S')}  {msg}"
    print(line, flush=True)
    try:
        with open(LOG, "a") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def out_path(book):
    OUT.mkdir(parents=True, exist_ok=True)
    return OUT / f"{book}.json"


def load_out(book):
    p = out_path(book)
    if p.exists():
        try:
            return json.loads(p.read_text())
        except Exception:
            pass
    return {"book": book, "pdf": BOOKS[book], "pages": {}}


def save_out(book, data):
    p = out_path(book)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    tmp.replace(p)


def page_count(pdf):
    import fitz
    with fitz.open(pdf) as d:
        return d.page_count


def run_book(book, start=None, end=None):
    pdf = EB / BOOKS[book]
    n = page_count(pdf)
    lo = start or 1
    hi = min(end or n, n)
    data = load_out(book)
    todo = [p for p in range(lo, hi + 1)
            if not (data["pages"].get(str(p)) or {}).get("ok")]
    log(f"{book}: pages {lo}-{hi} of {n}, {len(todo)} to read, "
        f"{len(data['pages'])} already done")
    done = 0
    import os as _os, time as _t
    pace = float(_os.environ.get("CHORD_PACE") or "0.6")
    for p in todo:
        try:
            _t.sleep(pace)
            r = chordai.read_page(pdf, p)
            data["pages"][str(p)] = {
                "ok": True,
                "title": r["title"],
                "composer": r["composer"],
                "key": r["key"],
                "handwritten": r["handwritten"],
                "chord_count": len(r["chords"]),
                "chords": r["chords"],
                "unclear": r["unclear"],
                "notes": r["notes"],
                "seconds": r["seconds"],
                "source": r["source"],
            }
            done += 1
            if done % 10 == 0 or r["chords"]:
                log(f"  {book} p{p}: {len(r['chords'])} chords"
                    f"{' (' + r['key'] + ')' if r['key'] else ''}"
                    f"{' [handwritten]' if r['handwritten'] else ''}"
                    f" {r['seconds']}s")
        except Exception as e:
            data["pages"][str(p)] = {"ok": False, "error": str(e)[:300]}
            log(f"  {book} p{p}: FAILED {e}")
        save_out(book, data)
    log(f"{book}: finished, {len(data['pages'])} pages on disk")


def status():
    for book in BOOKS:
        d = load_out(book)
        n = page_count(EB / BOOKS[book])
        got = len(d["pages"])
        withc = sum(1 for v in d["pages"].values() if v.get("chord_count"))
        fails = sum(1 for v in d["pages"].values() if not v.get("ok", True))
        print(f"  {book}: {got}/{n} read, {withc} with chords, {fails} failed")


def main(argv):
    if argv and argv[0] == "--status":
        status()
        return 0
    if not argv:
        for b in BOOKS:
            run_book(b)
        return 0
    book = argv[0]
    if book not in BOOKS:
        print("unknown book:", book, "- pick from", ", ".join(BOOKS))
        return 2
    start = int(argv[1]) if len(argv) > 1 else None
    end = int(argv[2]) if len(argv) > 2 else None
    run_book(book, start, end)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
