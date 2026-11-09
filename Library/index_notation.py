#!/opt/homebrew/bin/python3
"""
Index every cached MusicXML page into library.db, so the coach can search music
the same way it searches prose.

    index_notation.py            # reindex everything found in Library/musicxml

The `notation` table is FTS5, so `reading` (the bar-by-bar text) is searchable.
Re-running is safe: the table is rebuilt from the cache on every run.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import notation  # noqa: E402

LIB = Path("/Users/jjohnson/Jazz/Library")
XML = LIB / "musicxml"
DB = LIB / "library.db"


def split_key(stem: str):
    """`<cat>__<book>__p<page>` -> (cat, book, page)."""
    cat, rest = stem.split("__", 1)
    book, page = rest.rsplit("__p", 1)
    return cat, book, int(page)


def main() -> None:
    con = sqlite3.connect(DB)
    con.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS notation USING fts5("
        "cat, file, page UNINDEXED, title, reading, tokenize='unicode61')"
    )
    con.execute("DELETE FROM notation")

    n = 0
    skipped = 0
    for f in sorted(XML.glob("*.musicxml")):
        try:
            cat, book, page = split_key(f.stem)
            parsed = notation.parse(f)
        except Exception:
            skipped += 1
            continue
        con.execute(
            "INSERT INTO notation(cat, file, page, title, reading) VALUES(?,?,?,?,?)",
            (cat, book + ".pdf", page, parsed.get("title") or "", notation.text(parsed)),
        )
        n += 1

    con.commit()
    total = con.execute("SELECT count(*) FROM notation").fetchone()[0]
    print(f"indexed {n} notation pages (skipped {skipped}); notation table now holds {total}")
    con.close()


if __name__ == "__main__":
    main()
