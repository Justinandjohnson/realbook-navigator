#!/opt/homebrew/bin/python3
"""Adversarial pass over the solo-on-chart alignment.

The take is laid out on the tune's OWN bar grid with the tune's changes printed
above the stave, and a take that does not fit the chart is refused in a sentence,
never squashed. This exercises the alignment, every honest refusal, hostile
metadata, nonsense takes and concurrency, against the real service in-process.
Kept as a deliverable, not scratch.

The suite stays hermetic: it uses the grid cached for rb1/40 and pages with no
machine-read chords, so it never calls the vision path.

    REALBOOK_HOME=/Users/jjohnson/Jazz python3 eval/solo_on_chart_adversarial.py
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import pathlib
import sys
import time
import wave

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
import solo_test_signal as sig  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402

c = TestClient(server.app)
fails = []


def check(name, ok, extra=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{('  ' + extra) if extra else ''}")
    if not ok:
        fails.append(name)


tmp = pathlib.Path(str(server._SOLO))
LICK = (tmp / "_sc_lick.wav")
sig.write_wav(LICK)
LICK = LICK.read_bytes()


def gapped(path, n_bars, tempo=120.0, gap=0.2):
    """Four quarter notes a bar for `n_bars` bars, with a gap wide enough that the
    snapped notes do not touch (the quantiser's no-overlap rule is existing
    behaviour and not what this pass is testing)."""
    x = np.clip(sig.melody([(65, 1)] * (4 * n_bars), tempo, sig.SR, gap), -1.0, 1.0)
    with wave.open(str(path), "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sig.SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return path.read_bytes()


GRID_PAGE = {"tune": "AUTUMN IN NEW YORK", "instrument": "C", "book": "rb1", "page": 40,
             "tempo": 120, "beats": 4, "mode": "time", "key": "F"}
PAGE_ONLY = {**GRID_PAGE, "tune": ""}          # no title: the page is read as given
NO_GRID = {**PAGE_ONLY, "instrument": "Eb", "page": 99999}   # no chords recorded, no vision


def post(meta, wav, raw_meta=None):
    h = {"X-Solo-Meta": raw_meta if raw_meta is not None else
         json.dumps(meta, ensure_ascii=False)}
    return c.post("/api/solo/start", content=wav, headers=h)


def wait(jid, tries=800):
    for _ in range(tries):
        s = c.get(f"/api/solo/status/{jid}").json()
        if s.get("state") in ("done", "error"):
            return s
        time.sleep(0.02)
    return {"state": "timeout"}


def run(meta, wav, raw_meta=None):
    r = post(meta, wav, raw_meta)
    if r.status_code != 200:
        return {"http": r.status_code, "text": r.text[:120]}
    jid = r.json()["id"]
    s = wait(jid)
    if s.get("state") == "error":
        return {"state": "error", "error": s.get("error")}
    return c.get(f"/api/solo/result/{jid}").json()


# ---- the grid the route serves is the grid the solo aligns to
grid = c.get("/api/grid/rb1/40").json()
N_BARS = len(grid.get("bars") or [])
N_CELLS = len(grid.get("cells") or [])
# The bar count comes from the machine vision read and can move between reads
# (rb1/40 has read both 32 and 36), so the grid's stable properties are checked
# and the take is sized from the route rather than a pinned number.
check("the chart under test is the cached rb1/40 grid",
      N_BARS > 0 and N_CELLS == 54, f"{N_BARS} bars, {N_CELLS} cells")

FULL = gapped(tmp / "_sc_full.wav", N_BARS)

# ---- a take the length of the chart aligns, and every cell is printed
res = run(GRID_PAGE, FULL)
check("a take the length of the chart aligns to the chart's own bars",
      res.get("align") == "grid" and res.get("grid_bars") == N_BARS == res.get("take_bars"),
      f"align={res.get('align')} grid_bars={res.get('grid_bars')} take_bars={res.get('take_bars')}")
check("the notation has one measure per chart bar",
      res.get("measures") == N_BARS, f"{res.get('measures')} measures")
check("every grid cell is printed above the stave",
      res.get("harmonies") == N_CELLS, f"{res.get('harmonies')} harmonies")
check("the chords are the chords /api/changes shows for the page",
      res.get("chords") == c.get("/api/changes/rb1/40?instrument=C").json().get("chords"),
      f"first {res.get('chords', [None])[0]!r}")
check("the chords are in the key the player reads, not the E flat book",
      res.get("chords", [None])[0] == "G-7", res.get("chords", [None])[0])

# ---- a take that does not fit the chart is refused, not squashed
res = run(GRID_PAGE, LICK)
check("a take that does not fit the chart is refused, not squashed",
      res.get("align") != "grid" and res.get("harmonies") == 0
      and str(N_BARS) in (res.get("align_note") or "")
      and str(res.get("take_bars")) in (res.get("align_note") or ""),
      (res.get("align_note") or "")[:70])
check("a refused take is still notated on its own bars",
      res.get("chart_url") and c.get(res["chart_url"]).status_code == 200)

# ---- a page with no grid is refused in one sentence and still notated
res = run(NO_GRID, LICK)
check("a page with no grid says so, with the reason, and still notates the take",
      res.get("grid") is None and "No bar grid could be read" in (res.get("align_note") or "")
      and "no changes were read" in (res.get("align_note") or "")
      and res.get("count") == len(sig.expected_names()),
      (res.get("align_note") or "")[:70])

res = run({**PAGE_ONLY, "book": "nope", "page": 1}, LICK)
check("an unknown book is not gridded and the take is still notated",
      res.get("grid") is None and "unknown book" in (res.get("align_note") or ""))

# ---- free time keeps the played rhythm and says the alignment is approximate
res = run({**GRID_PAGE, "mode": "free"}, LICK)
check("free time says the chart alignment is approximate",
      res.get("align") == "free" and "approximate" in (res.get("align_note") or ""))

# ---- a take recorded over a loop is placed on the bars the loop covers
LOOP_BARS = [float(2 * k) for k in range(8)]
LOOP8 = gapped(tmp / "_sc_loop8.wav", 8)
res = run({**GRID_PAGE, "loop": {"from": 9, "to": 16}, "bars": LOOP_BARS}, LOOP8)
check("a looped take aligns to the bars the loop covers",
      res.get("align") == "grid" and res.get("loop_from") == 9
      and res.get("loop_to") == 16 and res.get("grid_bars") == N_BARS,
      f"align={res.get('align')} loop={res.get('loop_from')}-{res.get('loop_to')}")
check("the looped take is written with one measure per looped bar",
      res.get("measures") == 8, f"{res.get('measures')} measures")
_LOOP_CELLS = [x["chord"] for x in (grid.get("cells") or [])
               if 9 <= int(x.get("bar") or 0) <= 16]
_WHOLE = c.get("/api/changes/rb1/40?instrument=C").json().get("chords") or []
# The loop covers bars 9-16, whose cell count the grid gives; the CHANGES route
# speaks the player's written key (the grid stores the page's own), so the loop's
# expected changes are that run of the flat list. Bar 9 can begin on the same
# chord as bar 1, so "not bar 1's" is proved by the RUN, not the first chord.
_LOOP_RUN = _WHOLE[8:8 + len(_LOOP_CELLS)]
check("the looped take prints the looped bars' changes, not bar 1's",
      (res.get("chords") or []) == _LOOP_RUN
      and (res.get("chords") or []) != _WHOLE[:len(_LOOP_CELLS)],
      f"{(res.get('chords') or [])[:3]} vs loop {_LOOP_RUN[:3]}")

res = run({**GRID_PAGE, "loop": {"from": 9, "to": 16}, "bars": LOOP_BARS},
          gapped(tmp / "_sc_loop16.wav", 16))
check("a take past the loop is refused, not squashed into it",
      res.get("align") != "grid" and res.get("harmonies") == 0
      and "9-16" in (res.get("align_note") or ""),
      (res.get("align_note") or "")[:70])

for meta, why in [({**GRID_PAGE, "loop": {"from": 30, "to": 40}}, "past the chart"),
                  ({**GRID_PAGE, "loop": {"from": 12, "to": 5}}, "inverted"),
                  ({**GRID_PAGE, "loop": {"from": "abc", "to": 16}}, "not whole numbers")]:
    res = run(meta, LICK)
    check(f"a loop that is {why} is refused in a sentence",
          res.get("state") == "done" and res.get("align") != "grid"
          and res.get("loop_from") is None, (res.get("align_note") or "")[:60])

# ---- hostile metadata must answer honestly, never 500
r = post({**GRID_PAGE, "key": "%%% "}, LICK)
check("a key that is not a key does not crash the route", r.status_code == 200,
      f"HTTP {r.status_code}")
check("  ...and the take still finishes",
      r.status_code == 200 and wait(r.json()["id"]).get("state") == "done")

r = post({**PAGE_ONLY, "page": "abc"}, LICK)
res = run({**PAGE_ONLY, "page": "abc"}, LICK)
check("a page that is not a number says so and still notates the take",
      r.status_code == 200 and "must be a number" in (res.get("align_note") or ""),
      (res.get("align_note") or "")[:60])

for meta, why in [({**PAGE_ONLY, "page": 999999}, "far out of range"),
                  ({**PAGE_ONLY, "page": -3}, "below range"),
                  ({**GRID_PAGE, "key": "E flat"}, "a key with a space"),
                  ({**GRID_PAGE, "tempo": -5}, "a nonsense tempo"),
                  ({**GRID_PAGE, "beats": 999}, "nonsense beats"),
                  ({**GRID_PAGE, "mode": "sideways"}, "a mode that is a lie")]:
    res = run(meta, LICK)
    check(f"hostile metadata ({why}) answers with a done take",
          res.get("state") == "done", str(res.get("state")))

# ---- nonsense takes
check("an empty take is refused",
      post(GRID_PAGE, b"").status_code == 400)
check("a 43-byte take is refused",
      post(GRID_PAGE, b"\x00" * 43).status_code == 400)
check("an unknown instrument is refused",
      post({**GRID_PAGE, "instrument": "Kazoo"}, LICK).status_code == 400)
check("metadata that is not JSON is refused",
      post(GRID_PAGE, LICK, raw_meta="not json").status_code == 400)

with wave.open(str(tmp / "_sc_rate.wav"), "w") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100); w.writeframes(b"\x00\x00" * 44100)
res = run(GRID_PAGE, (tmp / "_sc_rate.wav").read_bytes())
check("a take at the wrong rate is a plain answer, not a traceback",
      res.get("state") == "error" and "22 050" in (res.get("error") or ""),
      (res.get("error") or "")[:50])

rng = np.random.default_rng(3)
with wave.open(str(tmp / "_sc_noise.wav"), "w") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
    w.writeframes((np.clip(rng.normal(0, 0.2, 22050 * 2), -1, 1) * 32767).astype("<i2").tobytes())
res = run(GRID_PAGE, (tmp / "_sc_noise.wav").read_bytes())
check("garbage notes (white noise) do not crash and invent no chord",
      res.get("state") == "done" and res.get("harmonies") == 0
      and isinstance(res.get("count"), int),
      f"count={res.get('count')} harmonies={res.get('harmonies')}")

# ---- the writer rules, on the functions themselves
check("the one harmony writer draws a machine-read seventh as a seventh",
      "major-seventh" in server._harmony_xml("DMA7") and "minor-seventh" in server._harmony_xml("E-7"))
check("an unreadable cell prints no harmony, so no chord is invented",
      all(server._harmony_xml(x) == "" for x in ("", "n", "x", "?", "/O", "(b9)")))

# ---- concurrency: six identical takes at once, all identical, no lock errors
with cf.ThreadPoolExecutor(max_workers=6) as pool:
    got = list(pool.map(lambda _: post(GRID_PAGE, LICK), range(6)))
ids = [r.json()["id"] for r in got if r.status_code == 200]
reses = [c.get(f"/api/solo/result/{i}").json() for i in ids]
sigs = {(r.get("count"), r.get("align"), r.get("measures"), r.get("harmonies"),
         r.get("align_note")) for r in reses}
check("six concurrent takes all finish with identical results",
      len(ids) == 6 and len(set(ids)) == 6 and len(sigs) == 1,
      f"{len(ids)} distinct ids, {len(sigs)} distinct result")

# ---- concurrency over LOOP takes: the loop path has no shared state either
with cf.ThreadPoolExecutor(max_workers=6) as pool:
    got = list(pool.map(
        lambda _: post({**GRID_PAGE, "loop": {"from": 9, "to": 16}, "bars": LOOP_BARS}, LOOP8),
        range(6)))
ids = [r.json()["id"] for r in got if r.status_code == 200]
reses = [c.get(f"/api/solo/result/{i}").json() for i in ids]
sigs = {(r.get("loop_from"), r.get("loop_to"), r.get("measures"), r.get("harmonies"))
        for r in reses}
check("six concurrent loop takes all finish with identical results",
      len(ids) == 6 and len(set(ids)) == 6 and len(sigs) == 1,
      f"{len(ids)} distinct ids, {len(sigs)} distinct result")

print()
if fails:
    print(f"{len(fails)} FAILING: {fails}")
    sys.exit(1)
print("ADVERSARIAL PASS")
