#!/opt/homebrew/bin/python3
"""Build a searchable FTS5 table of the machine-read chord changes.

One row per page that was actually read, so the coach can search harmony the
same way it searches the books' text:

    changes(book, page UNINDEXED, title, composer, key, chords)

Run it after the chord batch advances. It is a full rebuild - it is cheap
(one row per page) and it keeps the table exactly in step with harmony_ai/.
"""
import json
import sqlite3
from pathlib import Path

LIB = Path("/Users/jjohnson/Jazz/Library")
HARMONY = LIB / "harmony_ai"
DB = LIB / "library.db"
BOOKS = ["rb1", "rb2", "nrb1", "nrb2", "nrb3"]


def rows():
    for book in BOOKS:
        p = HARMONY / f"{book}.json"
        if not p.exists():
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        for page, rec in (d.get("pages") or {}).items():
            if not rec.get("ok"):
                continue
            chords = rec.get("chords") or []
            if not chords:
                continue
            yield (book, int(page), rec.get("title") or "",
                   rec.get("composer") or "", rec.get("key") or "",
                   " ".join(chords))


def main():
    conn = sqlite3.connect(DB)
    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS changes USING fts5("
                 "book, page UNINDEXED, title, composer, key, chords, "
                 "tokenize='unicode61')")
    conn.execute("DELETE FROM changes")
    n = 0
    for r in rows():
        conn.execute("INSERT INTO changes(book,page,title,composer,key,chords) "
                     "VALUES (?,?,?,?,?,?)", r)
        n += 1
    conn.execute("INSERT INTO changes(changes) VALUES ('optimize')")
    conn.commit()
    conn.close()
    print(f"indexed {n} pages with changes")


if __name__ == "__main__":
    main()
