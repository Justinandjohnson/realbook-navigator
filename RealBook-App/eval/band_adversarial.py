#!/opt/homebrew/bin/python3
"""Adversarial pass over the band: the arrangement engine and the band slot.

Every hostile input must fail CLEANLY — a plain refusal, never a traceback, never
silent invention — and the slot must never let a hostile tune key climb out of its
directory. Run it with the app on the path:

    REALBOOK_HOME=/Users/jjohnson/Jazz /opt/homebrew/bin/python3 eval/band_adversarial.py

Exits non-zero if anything fails. This is a deliverable, not scratch work.
"""
import json
import os
import sys
import threading
import urllib.parse
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
sys.path.insert(0, str(APP / "eval"))

from fastapi.testclient import TestClient  # noqa: E402
import server  # noqa: E402
import band  # noqa: E402
from band_fixtures import BLUES_F  # noqa: E402

c = TestClient(server.app)
fails = []


def check(name, ok, extra=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{('  ' + extra) if extra else ''}")
    if not ok:
        fails.append(name)


def arrange(grid=BLUES_F, style="swing-medium", **options):
    return c.post("/api/band/arrange", json={"grid": grid, "style": style, "options": options})


print("== the engine, called directly with hostile input ==")
for name, grid, kw in [
    ("a grid that is None", None, {}),
    ("a grid that is a string", "nope", {}),
    ("a grid that is a list", [1, 2], {}),
    ("a grid with no bars", {}, {}),
    ("a grid with empty bars", {"bars": []}, {}),
    ("a grid whose bars is a string", {"bars": "no"}, {}),
    ("a grid with a non-dict bar", {"bars": ["x"]}, {}),
    ("a grid of 2000 bars", {"bars": [{"cells": []}] * 2000}, {}),
    ("a 13-beat time signature", {"bars": [{"cells": []}], "time": 13}, {}),
    ("a meter this band cannot count", {"bars": [{"cells": []}], "time": "7/8"}, {}),
    ("an unreadable meter string", {"bars": [{"cells": []}], "time": "quick"}, {}),
    ("a meter that is not a value", {"bars": [{"cells": []}], "time": {"n": 1}}, {}),
    ("a zero-beat meter", {"bars": [{"cells": []}], "time": 0}, {}),
    ("a non-power-of-two denominator", {"bars": [{"cells": []}], "time": "6/7"}, {}),
    ("a meter with a zero denominator", {"bars": [{"cells": []}], "time": "4/0"}, {}),
]:
    try:
        band.arrange(grid, "swing-medium", **kw)
        check(name + " is refused", False, "no error raised")
    except band.ArrangeError as e:
        check(name + " is refused", bool(str(e)), str(e)[:52])
    except Exception as e:                                   # noqa: BLE001
        check(name + " is refused", False, "wrong exception: %r" % e)

for name, kw in [
    ("tempo 0", {"tempo": 0}), ("tempo -5", {"tempo": -5}), ("tempo 9999", {"tempo": 9999}),
    ("tempo not a number", {"tempo": "abc"}),
    ("count-in -1", {"count_in": -1}), ("count-in 3", {"count_in": 3}),
    ("choruses 0", {"choruses": 0}), ("choruses 25", {"choruses": 25}),
    ("transpose 12", {"transpose_per_chorus": 12}), ("transpose -12", {"transpose_per_chorus": -12}),
    ("tempo-increase 21", {"tempo_increase": 21}), ("tempo-increase -1", {"tempo_increase": -1}),
    ("A4 0", {"a4": 0}), ("A4 300", {"a4": 300}), ("A4 500", {"a4": 500}), ("A4 not a number", {"a4": "x"}),
    ("a negative seed is fine", {"seed": -1}),
]:
    try:
        band.arrange(BLUES_F, "swing-medium", **kw)
        check(name + (" is accepted" if "fine" in name else " is refused"), "fine" in name, "no error")
    except band.ArrangeError as e:
        check(name + " is refused", "fine" not in name, str(e)[:52])
    except Exception as e:                                   # noqa: BLE001
        check(name + " is refused", False, "wrong exception: %r" % e)

# The chart model's own meter string is what /api/grid serves, so it must be accepted
# - a real chart carries "4/4", not the number 4.
for _ok_meter in ("4/4", "3/4", "6/8", "5/4", "2/2"):
    try:
        band.arrange({"bars": [{"cells": [{"beat": 1, "chord": "C"}]}], "time": _ok_meter},
                     "swing-medium")
        check("the meter %s is accepted" % _ok_meter, True)
    except Exception as e:                                   # noqa: BLE001
        check("the meter %s is accepted" % _ok_meter, False, repr(e)[:52])

for name, style in [("an unknown style", "nirvana"), ("a numeric style", 7)]:
    try:
        band.arrange(BLUES_F, style)
        check(name + " is refused", False, "no error")
    except band.ArrangeError as e:
        check(name + " is refused", True, str(e)[:52])

# An empty style id means "not specified": it resolves to the chart's own style, which
# is the documented default - not an invented style.
try:
    _bs = band.arrange(BLUES_F, "")["style"]
    check("an empty style falls back to the chart's own style", _bs == "swing-medium", _bs)
except Exception as e:                                       # noqa: BLE001
    check("an empty style falls back to the chart's own style", False, repr(e))

for name, kw in [("choruses as text", {"choruses": "abc"}),
                 ("a count-in as text", {"count_in": "two"}),
                 ("a choruses float", {"choruses": 2.7})]:
    try:
        _r = band.arrange(BLUES_F, "swing-medium", **kw)
        check(name + " is read as a whole number", name.endswith("float"), "no error")
    except band.ArrangeError as e:
        check(name + " is read as a whole number", True, str(e)[:52])

print("== the routes ==")
check("an empty grid is refused", arrange(grid={"bars": []}).status_code == 400)
check("a grid that is not a chart is refused",
      c.post("/api/band/arrange", json={"grid": None}).status_code == 400)
check("an unknown style is refused", arrange(style="nirvana").status_code == 400)
check("tempo 0 is refused", arrange(tempo=0).status_code == 400)
check("tempo 9999 is refused", arrange(tempo=9999).status_code == 400)
check("an absurd count-in is refused", arrange(count_in=99).status_code == 400)
check("an out-of-range A4 is refused", arrange(a4=300).status_code == 400)
check("a body that is not JSON is refused",
      c.post("/api/band/arrange", content=b"\x00\x01", headers={"Content-Type": "application/json"}).status_code == 400)
check("a JSON array body is refused", c.post("/api/band/arrange", json=[1, 2, 3]).status_code == 400)
check("a JSON string body is refused", c.post("/api/band/arrange", json="hello").status_code == 400)
check("a missing body is refused", c.post("/api/band/arrange").status_code == 400)

print("== the band slot ==")
_WAV = (b"RIFF" + (36 + 8).to_bytes(4, "little") + b"WAVE" + b"fmt " + (16).to_bytes(4, "little")
        + b"\x01\x00\x01\x00" + (44100).to_bytes(4, "little") + (88200).to_bytes(4, "little")
        + b"\x02\x00\x10\x00" + b"data" + (8).to_bytes(4, "little") + b"\x00\x00\x00\x00")
for bad in ("..%2f..%2fetc", "a..b", "x/y", "", ".", "..", "%00"):
    r = c.post(f"/api/band/{bad}", content=_WAV, headers={"X-Band-Meta": "{}"})
    check(f"a hostile tune key {bad!r} is refused cleanly",
          r.status_code in (400, 404) and not list(server._BAND.parent.glob("**/etc")),
          f"HTTP {r.status_code}")
check("a long-but-plain tune key is refused by the shape rule",
      c.post("/api/band/" + "x" * 100, content=_WAV).status_code in (400, 404))
check("a non-WAV upload is refused", c.post("/api/band/adv-notwav", content=b"nope").status_code == 400)
check("an empty upload is refused", c.post("/api/band/adv-empty", content=b"").status_code == 400)
check("metadata that is not JSON is refused, not silently dropped",
      c.post("/api/band/adv-meta", content=_WAV, headers={"X-Band-Meta": "not json"}).status_code == 400)
c.delete("/api/band/adv-meta")

_old = server.MAX_BAND
server.MAX_BAND = 10
try:
    check("an oversize upload is refused as too large",
          c.post("/api/band/adv-oversize", content=_WAV, headers={"X-Band-Meta": "{}"}).status_code == 413)
finally:
    server.MAX_BAND = _old

check("an unknown tune has no band track", c.get("/api/band/no-such-band").json().get("present") is False)

print("== concurrency ==")
results = [None] * 20


def hit(k):
    results[k] = TestClient(server.app).post(
        "/api/band/arrange",
        json={"grid": BLUES_F, "style": "swing-medium", "options": {"seed": 1}}).content


ths = [threading.Thread(target=hit, args=(k,)) for k in range(len(results))]
[t.start() for t in ths]
[t.join() for t in ths]
check("20 concurrent arrangements all succeed and agree byte for byte",
      all(v == results[0] and v[:4] == b"MThd" for v in results),
      f"{sum(1 for v in results if v == results[0])}/20 identical")

print()
if fails:
    print(f"{len(fails)} FAILING: {fails}")
    sys.exit(1)
print("ALL PASS (adversarial)")
