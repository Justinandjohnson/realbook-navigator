#!/opt/homebrew/bin/python3
"""songbook_adversarial.py - hostile input against the songbook codec and store.

Hostile input, unknown tokens, unicode, truncation, path climbing, concurrency
and out-of-range ids, run against the real modules. Kept as a deliverable, not
scratch. Every failure must be a plain message, never a traceback and never a
silently invented chart.

CLI:  songbook_adversarial.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
from songbook import irealcodec as C  # noqa: E402
from songbook import store as S  # noqa: E402
from songbook.model import Bar, Cell, Chart  # noqa: E402

fails = []


def check(name, ok, extra=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{('  ' + extra) if extra else ''}")
    if not ok:
        fails.append(name)


def _expect_refused(name, fn):
    try:
        fn()
        check(name, False, "did not refuse")
    except C.CodecError as e:
        check(name, True, str(e)[:60])
    except Exception as e:                      # a traceback is a defect
        check(name, False, f"{type(e).__name__}: {e}")


def good_url():
    return C.encode(Chart.from_dict({
        "id": None, "title": "Héllo Tune", "composer": "Ānon", "style": "Ballad",
        "key": "Eb", "minor": False, "tempo": 120, "time": "4/4",
        "sections": [{"label": "A", "bar": 0}],
        "bars": [{"section": "A", "cells": [{"beat": 0, "chord": "E-7"},
                                            {"beat": 1, "chord": "A7"}],
                  "repeat": "start", "ending": None, "final": True,
                  "rehearsal": "<Fine>"}]}))


print("codec - malformed input")
_expect_refused("empty payload is refused", lambda: C.decode(""))
_expect_refused("plain garbage is refused", lambda: C.decode("hello world, not a chart"))
_expect_refused("a wrong sentinel is refused", lambda: C.decode("irealb://AAAA=BBBB=CCCC"))
url = good_url()
_expect_refused("a truncated payload is refused", lambda: C.decode(url[:len(url) // 2]))
_expect_refused("irealbook:// is refused", lambda: C.decode("irealbook://a=b=c=d=e=f"))
_playlist = good_url() + "===" + good_url() + "===Demo"
_expect_refused("a playlist is refused by decode()",
                lambda: C.decode(_playlist))
check("a playlist decodes to its songs with decode_all",
      len(C.decode_all(_playlist)[1]) == 2)

print("codec - unicode, unknown tokens, empty-ish")
# unicode title round-trips
ch = C.decode(good_url())
check("unicode title survives decode", ch.title == "Héllo Tune", ch.title)
check("unicode composer survives decode", ch.composer == "Ānon", ch.composer)

# an unknown chord is marked unclear, not invented and not fatal
plain = "{*AT44Zz9   |C^7   |@#   }"
url2 = C.encode(Chart.from_dict({
    "id": None, "title": "U", "key": "C", "time": "4/4",
    "bars": [{"cells": [{"beat": 0, "chord": "Zz9", "unclear": True}]},
             {"cells": [{"beat": 0, "chord": "C^7"}]}]}))
ch2 = C.decode(url2)
unclear = [c for b in ch2.bars for c in b.cells if c.unclear]
check("an authored unclear cell survives the round trip", bool(unclear))
# decode a payload whose music field holds an unknown token by hand
hand = "X=Y==Z=C==1r34LbKcu7" + C.obfusc("T44Hm7   |C^7   Z")
try:
    ch3 = C.decode("irealb://" + hand)
    un = [c.chord for b in ch3.bars for c in b.cells if c.unclear]
    check("a foreign unknown token degrades visibly", "Hm7" in un, f"unclear={un}")
except Exception as e:
    check("a foreign unknown token degrades visibly", False, str(e)[:60])

print("codec - obfusc self-inverse on odd lengths")
for n in (0, 1, 2, 49, 50, 51, 52, 99, 100, 101, 251, 292):
    s = "".join(chr(65 + (i % 26)) for i in range(n))
    check(f"obfusc is self-inverse at len {n}", C.obfusc(C.obfusc(s)) == s)

print("store - ids and files")
root = Path(tempfile.mkdtemp()) / "charts"
for hostile in ("../../x", "../x", "a/../../b", "", "..", "a" * 200, "/etc/passwd"):
    try:
        S.safe_id(hostile)
        check(f"hostile id {hostile!r} is refused", False, "accepted")
    except S.BadId as e:
        check(f"hostile id {hostile!r} is refused", True, str(e)[:40])
    except Exception as e:
        check(f"hostile id {hostile!r} is refused", False, f"{type(e).__name__}: {e}")

saved = S.save(root, C.decode(good_url()))
cid = saved["id"]
check("a saved chart has a slug id", bool(cid) and "/" not in cid, cid)
check("loading it back works", S.load(root, cid)["title"] == "Héllo Tune")
check("exporting it back works", C.decode(S.export(root, cid)).title == "Héllo Tune")
# import twice replaces
S.import_chart(root, good_url())
S.import_chart(root, good_url())
check("importing twice keeps one chart", len(S.listing(root)) == 1, f"{len(S.listing(root))}")
# missing
try:
    S.load(root, "does-not-exist")
    check("a missing chart is refused", False, "returned")
except S.Missing:
    check("a missing chart is refused", True)

print("store - concurrency")
errors = []


def worker(i):
    try:
        for _ in range(20):
            S.save(root, C.decode(good_url()))
            S.load(root, cid)
            S.listing(root)
    except Exception as e:
        errors.append(f"{type(e).__name__}: {e}")


threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
for t in threads:
    t.start()
for t in threads:
    t.join()
check("24 concurrent operations do not corrupt the store", not errors,
      errors[0] if errors else "clean")

print("grid - refusals without a network")
from songbook import grid as G  # noqa: E402


def _no_grid(name, flat, pdf=None):
    try:
        G.build_grid("rb1", 1, pdf or Path("/nonexistent.pdf"), flat, root)
        check(name, False, "did not refuse")
    except G.NoGrid as e:
        check(name, True, str(e)[:55])
    except Exception as e:
        check(name, False, f"{type(e).__name__}: {e}")


_no_grid("a page with no chords is refused", {"chords": []})
_no_grid("a page with no chords key is refused", {})
_no_grid("a grid with no page image is refused",
         {"chords": ["C", "D"]}, Path("/nonexistent-page.pdf"))

print()
if fails:
    print(f"{len(fails)} FAILING: {fails}")
    sys.exit(1)
print("ADVERSARIAL ALL PASS")
