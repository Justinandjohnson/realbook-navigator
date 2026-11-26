#!/opt/homebrew/bin/python3
"""Adversarial pass over the chord recogniser (`/api/listen/*`).

Run it with the app's own data root:

    REALBOOK_HOME=/Users/jjohnson/Jazz python3 eval/listen_adversarial.py

It drives the routes in-process through a TestClient, so it never needs the
network and never touches the live server on :8900. The good path hears a real
synthesised four-bar progression through our own numpy recogniser, so it takes a
moment; everything else is a refusal that must come back in one plain sentence
rather than a traceback. It exits non-zero on any failure.

The takes here are synthesised tones with known changes. A real mix with drums
and reverb is NOT what this measures, and this pass cannot say how the
recogniser does on one (see openspec/changes/chord-listen/VERIFICATION.md).
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import pathlib
import sys
import time
import urllib.parse
import wave

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import numpy as np
from fastapi.testclient import TestClient
import listen_fixtures as fx
import server

c = TestClient(server.app)
fails = []


def check(name, ok, extra=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{('  ' + extra) if extra else ''}")
    if not ok:
        fails.append(name)


TMP = pathlib.Path(str(server._LISTEN))
WAV = TMP / "_listen_adv.wav"
SILENT = TMP / "_listen_silent.wav"
RATE44 = TMP / "_listen_44k.wav"

SR = server._listen_spec.SAMPLE_RATE          # 22 050, what the route demands
META = {"tune": "LISTEN ADVERSARIAL", "instrument": "C", "book": "rb1",
        "page": 40, "tempo": 120, "beats": 4}


def symbols(done):
    """The written chord per bar, from the record's own shape."""
    out = []
    for ch in (done.get("chords") or []):
        if isinstance(ch, dict):
            out.append(ch.get("chord"))
        else:
            out.append(ch)
    return out


def concerts(done):
    return [ch.get("concert") if isinstance(ch, dict) else None
            for ch in (done.get("chords") or [])]


def silence(path, seconds=8.0, sr=SR):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.zeros(int(seconds * sr), dtype="<i2").tobytes())
    return path.read_bytes()


def wrong_rate(path, seconds=4.0, sr=44100):
    t = np.arange(int(seconds * sr), dtype=np.float64) / sr
    x = np.clip(0.3 * np.sin(2 * np.pi * 261.63 * t), -1.0, 1.0)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((x * 32767.0).astype("<i2").tobytes())
    return path.read_bytes()


def post(meta, body, raw_meta=None):
    header = urllib.parse.quote(json.dumps(meta)) if raw_meta is None else raw_meta
    return c.post("/api/listen/start", content=body,
                  headers={"X-Listen-Meta": header})


def wait(job_id, tries=900):
    last = None
    for _ in range(tries):
        last = c.get(f"/api/listen/status/{job_id}")
        if last.status_code != 200:
            return last
        if last.json().get("state") in ("done", "error"):
            return last
        time.sleep(0.05)
    return last


def result(job_id):
    return c.get(f"/api/listen/result/{job_id}")


def hear(meta, body):
    """Start a job and return its result dict (or {})."""
    s = post(meta, body)
    if s.status_code != 200:
        return {}
    wait(s.json().get("id", ""))
    return result(s.json().get("id", "")).json()


# -------------------------------------------------------------- the engine
print("== the engine ==")
check("the recogniser is installed", server._listen_available() is True)

info = c.get("/api/listen/info")
ij = info.json() if info.status_code == 200 else {}
check("the info route answers", info.status_code == 200)
check("it is our own code, MIT, on numpy",
      (ij.get("model") or {}).get("license", "").startswith("MIT")
      and (ij.get("model") or {}).get("runtime") == "numpy",
      str((ij.get("model") or {}).get("license")))

# ------------------------------------------------------------- the good path
print("== a four-bar progression ==")
starts = fx.render(WAV, fx.BLUES, tempo=120.0, beats=4, sr=SR)
body = WAV.read_bytes()
meta = {**META, "bars": list(starts)}
start = post(meta, body)
check("the take is accepted", start.status_code == 200, f"HTTP {start.status_code}")
job = start.json() if start.status_code == 200 else {}
check("it answers with a job id and a status url",
      bool(job.get("id")) and job.get("state") == "queued", str(job))

st = wait(job.get("id", ""))
sj = st.json() if st.status_code == 200 else {}
check("the take is heard", sj.get("state") == "done",
      str(sj.get("state")) + " " + str(sj.get("error") or ""))

done = result(job.get("id", "")).json() if job.get("id") else {}
check("one bar comes back per bar of the take", done.get("total") == len(starts),
      f"total={done.get('total')} bars={len(starts)}")
check("most of the changes are named",
      (done.get("named") or 0) >= 3,
      f"named={done.get('named')} of {done.get('total')}  {symbols(done)}")
check("every bar carries its confidence and its candidates",
      all(isinstance(ch, dict) and "confidence" in ch and "candidates" in ch
          for ch in (done.get("chords") or [])),
      str((done.get("chords") or [{}])[0])[:120])
check("the key is reported in both pitches",
      (done.get("key") or {}).get("concert_name")
      and (done.get("key") or {}).get("written_name"),
      str(done.get("key")))
check("the note says an unjudged bar is left unnamed and which bars were used",
      "left unnamed" in (done.get("note") or "")
      and "bar map" in (done.get("note") or ""),
      str(done.get("note"))[:140])
check("the result names the model and its licence",
      (done.get("model") or {}).get("runtime") == "numpy"
      and (done.get("model") or {}).get("license", "").startswith("MIT"),
      str((done.get("model") or {}).get("license")))

# In the C part the written chords are the chords as heard.
check("in the C part the written chords are the heard chords",
      symbols(done) == concerts(done), str(symbols(done)))

chart = c.get(f"/api/listen/chart/{job.get('id')}")
ctext = chart.text if chart.status_code == 200 else ""
check("the result renders as a chord chart",
      chart.status_code == 200 and "<score-partwise" in ctext
      and ctext.count("<harmony") == (done.get("named") or 0),
      f"HTTP {chart.status_code} {len(ctext)} b, {ctext.count('<harmony')} harmonies")

# ------------------------------------------------------- the written-pitch move
print("== the move to the player's own key ==")
check("the E flat move is the changes view's own",
      server._shift_symbol("C-7", 5, 9) == "A-7"
      and server._shift_symbol("BbMA7", 5, 9) == "GMA7",
      f"C-7 -> {server._shift_symbol('C-7', 5, 9)}")
eb = hear({**meta, "instrument": "Eb", "tune": "LISTEN ADV EB"}, body)
check("the E flat part hears the same changes and prints them moved",
      (eb.get("named") or 0) >= 3
      and symbols(eb) != concerts(eb)
      and all(s is None or s != k for s, k in zip(symbols(eb), concerts(eb))),
      f"{concerts(eb)} -> {symbols(eb)}")
check("the E flat key is the concert key moved too",
      (eb.get("key") or {}).get("written_name")
      != (eb.get("key") or {}).get("concert_name"),
      str((eb.get("key") or {}).get("written_name")))

# --------------------------------------------------- a bar it cannot judge
print("== a bar it cannot judge is unnamed, never guessed ==")
silent = silence(SILENT)
quiet = hear({**meta, "tune": "LISTEN ADV SILENT"}, silent)
check("silence is not read as a progression",
      quiet.get("named") == 0 and all(s is None for s in symbols(quiet)),
      f"named={quiet.get('named')}  {symbols(quiet)}")
check("the silent take still says what it did in one sentence",
      "left unnamed" in (quiet.get("note") or ""), str(quiet.get("note"))[:140])

# ------------------------------------------------------------- the refusals
print("== hostile input ==")
r = post(meta, body, raw_meta="not json at all")
check("unreadable metadata is refused in a sentence",
      r.status_code == 400 and "readable" in r.json().get("detail", ""),
      f"{r.status_code} {r.json().get('detail', '')}")

r = post({**meta, "instrument": "Zz"}, body)
check("an instrument the app does not have is refused",
      r.status_code == 400 and "unknown instrument" in r.json().get("detail", ""),
      f"{r.status_code} {r.json().get('detail', '')}")

r = post(meta, b"")
check("an empty take is refused",
      r.status_code == 400 and "empty" in r.json().get("detail", ""),
      f"{r.status_code} {r.json().get('detail', '')}")

r = post(meta, b"RIFF____WAVE" + b"\x00" * 40)
check("a body that is not really a WAV fails cleanly, not with a traceback",
      r.status_code in (200, 400), f"HTTP {r.status_code}")
if r.status_code == 200:
    s2 = wait(r.json().get("id", ""))
    j2 = s2.json() if s2.status_code == 200 else {}
    check("  and that job reports an error rather than crashing",
          j2.get("state") == "error", str(j2.get("state")))

high = hear({**meta, "tune": "LISTEN ADV 44K"}, wrong_rate(RATE44))
_why = high.get("error") or high.get("note") or ""
check("a take at the wrong sample rate is refused in plain words",
      "22 050" in _why, _why[:90])

r = c.get("/api/listen/status/notahash")
check("a job id that is not an id is refused",
      r.status_code == 400 and "bad listen id" in r.json().get("detail", ""),
      f"{r.status_code} {r.json().get('detail', '')}")

r = c.get("/api/listen/status/0000000000000000")
check("an unknown job is a plain 404",
      r.status_code == 404 and "no such listen" in r.json().get("detail", ""),
      f"{r.status_code} {r.json().get('detail', '')}")

r = c.get("/api/listen/result/0000000000000000")
check("the result of an unknown job is a plain 404",
      r.status_code == 404, f"HTTP {r.status_code}")

r = c.get("/api/listen/chart/0000000000000000")
check("the chart of an unknown job is a plain 404",
      r.status_code == 404, f"HTTP {r.status_code}")

print("== an oversize upload ==")
_saved = server.MAX_LISTEN
try:
    server.MAX_LISTEN = 1024
    r = post(meta, body)
    check("a take over the cap is refused as too large",
          r.status_code == 413 and "larger than" in r.json().get("detail", ""),
          f"{r.status_code} {r.json().get('detail', '')}")
finally:
    server.MAX_LISTEN = _saved

# ------------------------------------------------------------- concurrency
print("== concurrency ==")


def _one(i):
    cl = TestClient(server.app)
    hdr = urllib.parse.quote(json.dumps({**meta, "tune": f"LISTEN ADV {i}"}))
    s = cl.post("/api/listen/start", content=body, headers={"X-Listen-Meta": hdr})
    if s.status_code != 200:
        return None
    jid = s.json()["id"]
    for _ in range(900):
        g = cl.get(f"/api/listen/status/{jid}")
        if g.status_code != 200:
            return (jid, None)
        if g.json().get("state") in ("done", "error"):
            return (jid, g.json().get("state"))
        time.sleep(0.05)
    return (jid, None)


with cf.ThreadPoolExecutor(max_workers=2) as ex:
    got = list(ex.map(_one, range(2)))
ids = {g[0] for g in got if g}
check("two concurrent takes give two distinct jobs", len(ids) == 2, str(sorted(ids)))
check("both concurrent takes finish", all(g[1] == "done" for g in got if g), str(got))

for p in (WAV, SILENT, RATE44):
    try:
        p.unlink()
    except OSError:
        pass

print()
if fails:
    print(f"ADVERSARIAL FAILED ({len(fails)})")
    for f in fails:
        print("   ", f)
    sys.exit(1)
print("ADVERSARIAL PASS")
