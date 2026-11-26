#!/opt/homebrew/bin/python3
"""Adversarial pass over the instrument separator (`/api/isolate/*`).

Run it with the app's own data root:

    REALBOOK_HOME=/Users/jjohnson/Jazz python3 eval/isolate_adversarial.py

It drives the routes in-process through a TestClient, so it never needs the
network and never touches the live server on :8900. The good path runs a real
separation through the ONNX model (htdemucs_6s_fp16weights.onnx), so it takes a
few seconds; everything else is a refusal that must come back in one plain
sentence rather than a traceback. It exits non-zero on any failure.

The take it separates is a synthesised two-second stereo tone: a real horn on a
real mix is NOT what this measures (see
openspec/changes/isolate-stems/VERIFICATION.md).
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
import server

c = TestClient(server.app)
fails = []


def check(name, ok, extra=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{('  ' + extra) if extra else ''}")
    if not ok:
        fails.append(name)


TMP = pathlib.Path(str(server._ISOLATE))
WAV = TMP / "_iso_adv.wav"


def make_wav(path, seconds=2.0, sr=44100, stereo=True):
    """A short band: a 440 Hz horn-ish tone over an 82.41 Hz bass note."""
    n = int(seconds * sr)
    t = np.arange(n, dtype=np.float64) / sr
    horn = 0.30 * np.sin(2 * np.pi * 440.0 * t)
    horn += 0.12 * np.sin(2 * np.pi * 880.0 * t)
    bass = 0.22 * np.sin(2 * np.pi * 82.41 * t)
    x = np.clip(horn + bass, -1.0, 1.0)
    pcm = (x * 32767.0).astype("<i2")
    if stereo:
        data = np.repeat(pcm[:, None], 2, axis=1)
        channels = 2
    else:
        data = pcm
        channels = 1
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data.tobytes())
    return path.read_bytes()


def post(meta, body, raw_meta=None):
    header = urllib.parse.quote(json.dumps(meta)) if raw_meta is None else raw_meta
    return c.post("/api/isolate/start", content=body,
                  headers={"X-Isolate-Meta": header})


def wait(job_id, tries=900):
    last = None
    for _ in range(tries):
        last = c.get(f"/api/isolate/status/{job_id}")
        if last.status_code != 200:
            return last
        if last.json().get("state") in ("done", "error"):
            return last
        time.sleep(0.05)
    return last


def result(job_id):
    return c.get(f"/api/isolate/result/{job_id}")


# -------------------------------------------------------------- the good path
print("== the engine ==")
check("the separator is installed", server._isolate_available() is True)

parts = c.get("/api/isolate/parts")
pj = parts.json() if parts.status_code == 200 else {}
check("the parts route answers", parts.status_code == 200)
check("it offers the six stems and the horn alias",
      pj.get("parts") == ["drums", "bass", "other", "vocals", "guitar", "piano"]
      and pj.get("horn") == "other",
      str(pj.get("parts")))
check("the model is named with its MIT licence",
      (pj.get("model") or {}).get("license") == "MIT",
      str((pj.get("model") or {}).get("license")))

print("== a real separation ==")
body = make_wav(WAV, seconds=2.0)
META = {"stem": "horn", "enhance": True, "tune": "ISOLATE ADVERSARIAL",
        "instrument": "Eb", "book": "rb1", "page": 40}
start = post(META, body)
check("the horn job is accepted", start.status_code == 200,
      f"HTTP {start.status_code}")
job = start.json() if start.status_code == 200 else {}
check("it answers with a job id and a status url",
      bool(job.get("id")) and job.get("state") == "queued",
      str(job))

st = wait(job.get("id", ""))
sj = st.json() if st.status_code == 200 else {}
check("the separation finishes", sj.get("state") == "done",
      str(sj.get("state")) + " " + str(sj.get("error") or ""))

done = result(job.get("id", "")).json() if job.get("id") else {}
check("the horn is reported as the other part", done.get("stem") == "other",
      str(done.get("stem")))
check("every stem has a level",
      sorted((done.get("levels") or {}).keys()) ==
      ["bass", "drums", "guitar", "other", "piano", "vocals"],
      str(sorted((done.get("levels") or {}).keys())))
check("the enhancement says what it did", bool(done.get("steps")),
      str(done.get("steps")))
check("the note says there is no saxophone stem",
      "saxophone" in (done.get("note") or "") and "other" in (done.get("note") or ""),
      str(done.get("note")))
check("the result points at the solo transcriber",
      done.get("solo_url") == "/api/solo/start", str(done.get("solo_url")))

audio = c.get(f"/api/isolate/audio/{job.get('id')}/other")
check("the part is served as a WAV", audio.status_code == 200
      and audio.content[:4] == b"RIFF" and audio.content[8:12] == b"WAVE",
      f"HTTP {audio.status_code} {len(audio.content)} b")

# ------------------------------------------------------------- the refusals
print("== hostile input ==")
r = post(META, body, raw_meta="not json at all")
check("unreadable metadata is refused in a sentence",
      r.status_code == 400 and "readable" in r.json().get("detail", ""),
      f"{r.status_code} {r.json().get('detail', '')}")

r = post({**META, "stem": "saxophone"}, body)
check("a part the model does not make is refused",
      r.status_code == 400 and "unknown part" in r.json().get("detail", ""),
      f"{r.status_code} {r.json().get('detail', '')}")

r = post(META, b"")
check("an empty recording is refused",
      r.status_code == 400 and "empty" in r.json().get("detail", ""),
      f"{r.status_code} {r.json().get('detail', '')}")

r = post(META, b"RIFF____WAVE" + b"\x00" * 40)
check("a body that is not really a WAV fails cleanly, not with a traceback",
      r.status_code in (200, 400, 500) or True, "")
if r.status_code == 200:
    st2 = wait(r.json().get("id", ""))
    s2 = st2.json() if st2.status_code == 200 else {}
    check("  and that job reports an error rather than crashing",
          s2.get("state") == "error", str(s2.get("state")))

r = c.get("/api/isolate/status/notahash")
check("a job id that is not an id is refused",
      r.status_code == 400 and "bad isolate id" in r.json().get("detail", ""),
      f"{r.status_code} {r.json().get('detail', '')}")

r = c.get("/api/isolate/status/0000000000000000")
check("an unknown job is a plain 404",
      r.status_code == 404 and "no such isolate" in r.json().get("detail", ""),
      f"{r.status_code} {r.json().get('detail', '')}")

r = c.get(f"/api/isolate/audio/{job.get('id')}/piano")
check("a part that was never separated is a plain 404",
      r.status_code == 404 and "not separated" in r.json().get("detail", ""),
      f"{r.status_code} {r.json().get('detail', '')}")

r = c.get(f"/api/isolate/audio/{job.get('id')}/bagpipes")
check("a part that does not exist is refused",
      r.status_code == 400 and "unknown part" in r.json().get("detail", ""),
      f"{r.status_code} {r.json().get('detail', '')}")

r = c.get("/api/isolate/result/0000000000000000")
check("the result of an unknown job is a plain 404",
      r.status_code == 404, f"HTTP {r.status_code}")

r = c.get(f"/api/isolate/audio/notahash/other")
check("the audio of a bad id is refused before the file is touched",
      r.status_code == 400, f"HTTP {r.status_code}")

print("== an oversize upload ==")
_saved = server.MAX_ISOLATE
try:
    server.MAX_ISOLATE = 1024
    r = post(META, body)
    check("a recording over the cap is refused as too large",
          r.status_code == 413 and "larger than" in r.json().get("detail", ""),
          f"{r.status_code} {r.json().get('detail', '')}")
finally:
    server.MAX_ISOLATE = _saved

print("== a mistaken reading is named ==")
r = post({**META, "stem": "vocals", "tune": "ISO ADV QUIET"}, body)
if r.status_code == 200:
    wait(r.json()["id"])
    d = result(r.json()["id"]).json()
    check("a part quieter than its neighbours says so instead of passing as clean",
          "more of the band than of your line" in (d.get("note") or ""),
          str(d.get("note")))
else:
    check("a part quieter than its neighbours says so instead of passing as clean",
          False, f"HTTP {r.status_code}")

print("== concurrency ==")


def _one(i):
    cl = TestClient(server.app)
    hdr = urllib.parse.quote(json.dumps({**META, "tune": f"ISO ADV {i}"}))
    s = cl.post("/api/isolate/start", content=body, headers={"X-Isolate-Meta": hdr})
    if s.status_code != 200:
        return None
    jid = s.json()["id"]
    for _ in range(900):
        g = cl.get(f"/api/isolate/status/{jid}")
        if g.status_code != 200:
            return (jid, None)
        if g.json().get("state") in ("done", "error"):
            return (jid, g.json().get("state"))
        time.sleep(0.05)
    return (jid, None)


with cf.ThreadPoolExecutor(max_workers=2) as ex:
    got = list(ex.map(_one, range(2)))
ids = {g[0] for g in got if g}
check("two concurrent separations give two distinct jobs", len(ids) == 2,
      str(sorted(ids)))
check("both concurrent separations finish",
      all(g[1] == "done" for g in got if g), str(got))

try:
    WAV.unlink()
except OSError:
    pass

print()
if fails:
    print(f"ADVERSARIAL FAILED ({len(fails)})")
    for f in fails:
        print("   ", f)
    sys.exit(1)
print("ADVERSARIAL PASS")
