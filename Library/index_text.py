#!/opt/homebrew/bin/python3
"""Rebuild the FTS5 `pages` table in library.db from the text sidecars.

Sidecars live at Library/text/<cat>__<stem>.txt and look like:

    ###PAGE 1
    <text>
    ###PAGE 2
    <text>

We index one row per page: (cat, file, page, text). `page` is UNINDEXED so it
comes back verbatim. Rebuild is a full DELETE + re-insert, so run it whenever
new sidecars land (native extraction or OCR).

Run:  /opt/homebrew/bin/python3 index_text.py
"""
import re
import sqlite3
import sys
from pathlib import Path

BASE = Path("/Users/jjohnson/Jazz")
TEXT = BASE / "Library" / "text"
DB = BASE / "Library" / "library.db"

PAGE_RE = re.compile(r"^###PAGE\s+(\d+)\s*$")


def parse_sidecar(path):
    """[(page_no, text)] for one sidecar."""
    out = []
    cur = None
    buf = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = PAGE_RE.match(line)
        if m:
            if cur is not None:
                out.append((cur, "\n".join(buf).strip()))
            cur = int(m.group(1))
            buf = []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        out.append((cur, "\n".join(buf).strip()))
    return out


def main():
    files = sorted(TEXT.glob("*.txt"))
    if not files:
        print("no sidecars found", file=sys.stderr)
        return 1
    con = sqlite3.connect(str(DB))
    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS pages "
                "USING fts5(cat, file, page UNINDEXED, text, tokenize='unicode61')")
    con.execute("DELETE FROM pages")
    rows = 0
    books = 0
    for f in files:
        stem = f.stem
        if "__" not in stem:
            continue
        cat, book = stem.split("__", 1)
        pdf = book + ".pdf"
        pages = parse_sidecar(f)
        if not pages:
            continue
        books += 1
        for n, t in pages:
            con.execute("INSERT INTO pages(cat, file, page, text) VALUES (?,?,?,?)",
                        (cat, pdf, n, t))
            rows += 1
    con.commit()
    con.execute("INSERT INTO pages(pages) VALUES ('optimize')")
    con.commit()
    n = con.execute("SELECT COUNT(DISTINCT cat || '/' || file) FROM pages").fetchone()[0]
    con.close()
    print(f"indexed {rows} pages from {books} sidecars ({n} distinct books)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
