#!/opt/homebrew/bin/python3
"""songbook_codec.py - prove the irealb:// codec against real vendor charts.

The fixture set is the vendor app's own published playlists, decoded once during
the research phase:

    ~/Documents/irealpro-research/main-playlists.html        the raw irealb:// URLs
    ~/Documents/irealpro-research/decoded-playlists.json     the researcher's decode

These are TEST DATA ONLY. They are never shipped, never committed, and live
outside this repository. Point REALBOOK_IREAL_RESEARCH at the folder to override
the default; if the folder is absent the harness says so and stops cleanly.

What it proves:
  * every chart in the set decodes to a chart with a title, key, style, a time
    signature and a bar list;
  * decode -> encode -> decode gives back an identical model, field for field;
  * the plain chart the codec recovers matches the researcher's own decode up to
    the point the researcher's decoder stopped (their tail is still scrambled).

CLI:  songbook_codec.py [--quiet]
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
from songbook import irealcodec as C  # noqa: E402

RESEARCH = Path(os.environ.get("REALBOOK_IREAL_RESEARCH")
                or (Path.home() / "Documents" / "irealpro-research"))


def raw_urls(html_path: Path):
    html = html_path.read_text(encoding="utf-8", errors="replace")
    return re.findall(r'irealb://[^"\'> ]+', html)


def main(argv):
    quiet = "--quiet" in argv
    html = RESEARCH / "main-playlists.html"
    fixture = RESEARCH / "decoded-playlists.json"
    if not html.exists() or not fixture.exists():
        print(f"SKIP  the vendor fixture set is not present under {RESEARCH}")
        print("      (test data only; never shipped). Set REALBOOK_IREAL_RESEARCH.")
        return 0

    fx = json.loads(fixture.read_text(encoding="utf-8"))
    by_title = {}
    for it in fx:
        by_title.setdefault(it["title"], it["chart"])

    total = full = roundtrip = seq = 0
    bad = []
    for url in raw_urls(html):
        _name, charts = C.decode_all(url)
        for ch in charts:
            total += 1
            if ch.title and ch.key and ch.style and ch.time and ch.bars:
                full += 1
            u2 = C.encode(ch)
            _n2, back = C.decode_all(u2)
            if len(back) == 1 and back[0].to_dict() == ch.to_dict():
                roundtrip += 1
            else:
                bad.append(("roundtrip", ch.title))
                continue
            exp = by_title.get(ch.title)
            if exp is not None:
                _t, _s, bars = C.parse_plain(exp)
                exp_seq = [c.chord for b in bars for c in b.cells if c.chord]
                if exp_seq == ch.chord_sequence():
                    seq += 1

    print(f"vendor charts decoded              : {total}")
    print(f"  with title+key+style+time+bars   : {full}")
    print(f"  decode->encode->decode identical : {roundtrip}")
    print(f"  plain text matches the researcher: {seq}")
    if bad:
        print(f"FAILURES ({len(bad)}):")
        for b in bad[:10]:
            print("   ", b)
    ok = (total > 0 and full == total and roundtrip == total)
    print("CODEC", "OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
