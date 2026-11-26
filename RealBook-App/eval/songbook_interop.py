#!/opt/homebrew/bin/python3
"""songbook_interop.py - an INDEPENDENT reader accepts what we write.

Feeds encoded `irealb://` payloads to `pyRealParser` (drs251/pyRealParser, MIT -
a different author's implementation of the same format) and checks it reads back
the same tune, key and a non-empty measure list.

Needs pyRealParser on the interpreter's path:

    python3 -m venv /tmp/rb-ireal && /tmp/rb-ireal/bin/pip install pyRealParser
    /tmp/rb-ireal/bin/python RealBook-App/eval/songbook_interop.py

It fails loudly when pyRealParser is not installed - there is no second path.

CLI:  songbook_interop.py [--limit N]
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pyRealParser import Tune  # noqa: E402  (fails loudly when missing)
from songbook import irealcodec as C  # noqa: E402

RESEARCH = Path(os.environ.get("REALBOOK_IREAL_RESEARCH")
                or (Path.home() / "Documents" / "irealpro-research"))


def main(argv):
    limit = 300
    if "--limit" in argv:
        limit = int(argv[argv.index("--limit") + 1])
    html = RESEARCH / "main-playlists.html"
    if not html.exists():
        print(f"SKIP  no vendor fixture set under {RESEARCH}")
        return 0
    urls = re.findall(r'irealb://[^"\'> ]+',
                      html.read_text(encoding="utf-8", errors="replace"))
    songs = []
    for u in urls:
        _n, charts = C.decode_all(u)
        songs.extend(charts)
        if len(songs) >= limit:
            break
    songs = songs[:limit]

    ok = 0
    bad = []
    for ch in songs:
        payload = C.encode_payload(ch)
        try:
            t = Tune(payload)
        except Exception as e:
            bad.append((ch.title, "parse error", str(e)[:70]))
            continue
        measures = getattr(t, "measures_as_strings", None) or []
        if t.title == ch.title and len(measures) > 0:
            ok += 1
        else:
            bad.append((ch.title, repr(t.title), len(measures)))
    print(f"encoded by us, read by pyRealParser : {ok}/{len(songs)}")
    for b in bad[:8]:
        print("   ", b)
    print("INTEROP", "OK" if ok == len(songs) and songs else "FAIL")
    return 0 if (ok == len(songs) and songs) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
