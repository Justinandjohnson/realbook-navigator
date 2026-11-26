#!/opt/homebrew/bin/python3
"""Adversarial pass over the /api/solo/* routes.

Hostile input, out-of-range ids, concurrency and failure injection, run against
the real service in-process. Kept as a deliverable, not scratch.

    REALBOOK_HOME=/Users/jjohnson/Jazz python3 eval/solo_adversarial.py
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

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
wav_path = tmp / "_adv.wav"
sig.write_wav(wav_path)
WAV = wav_path.read_bytes()
BASE = {"tune": "ADV", "instrument": "C", "tempo": 120, "beats": 4, "mode": "time", "key": "Bb"}


def post(meta, body=None):
    return c.post("/api/solo/start", content=(WAV if body is None else body),
                  headers={"X-Solo-Meta": json.dumps(meta)})


def wait(jid, limit=500):
    for _ in range(limit):
        s = c.get(f"/api/solo/status/{jid}").json()
        if s.get("state") in ("done", "error"):
            return s
        time.sleep(0.02)
    return {"state": "timeout"}


# ---- hostile ids and bodies
check("an id with a path is refused (not read as a file)",
      c.get("/api/solo/status/..%2f..%2fetc%2fpasswd").status_code in (400, 404)
      and c.get("/api/solo/audio/..%2f..%2fetc%2fpasswd").status_code in (400, 404))


def _id_guard_rejects(value):
    try:
        server._solo_get(value)
        return False
    except Exception:
        return True


check("the id guard rejects a path at the source",
      _id_guard_rejects("../../etc/passwd") and _id_guard_rejects("a/b") and _id_guard_rejects("ABC"))
check("a non-hex id is refused", c.get("/api/solo/status/AAAAAAAAAAAAAAAA").status_code == 400)
check("the longest non-matching id is refused",
      c.get("/api/solo/status/" + "z" * 32).status_code == 400)

server.MAX_SOLO = 1000
_oversize = post(BASE, body=b"x" * 2000).status_code
server.MAX_SOLO = 120 * 1024 * 1024
check("an oversized body is refused", _oversize == 413, f"HTTP {_oversize}")

_r = post(BASE, body=b"not a wav file, not even close" * 20)
_s = wait(_r.json()["id"]) if _r.status_code == 200 else {"state": "?"}
check("a garbage body fails cleanly, not with a traceback",
      _r.status_code == 200 and _s.get("state") == "error"
      and "traceback" not in (_s.get("error") or "").lower(),
      str(_s.get("error"))[:60])

check("a header that is not URI-encoded JSON is refused",
      c.post("/api/solo/start", content=WAV, headers={"X-Solo-Meta": "%zz%"}).status_code == 400)

_r = post({**BASE, "tempo": 99999})
check("an absurd tempo is clamped, not rejected",
      _r.status_code == 200 and wait(_r.json()["id"]).get("state") == "done")
_r = post({**BASE, "beats": -4})
check("an absurd beats count is clamped, not rejected",
      _r.status_code == 200 and wait(_r.json()["id"]).get("state") == "done")
_r = post({**BASE, "bars": [0, "x", None, 1.0, -5, 2.0]})
check("a bar map with junk entries is tolerated",
      _r.status_code == 200 and wait(_r.json()["id"]).get("state") == "done")

# ---- concurrency: eight takes at once, all identical, no lock errors
with cf.ThreadPoolExecutor(max_workers=8) as pool:
    got = list(pool.map(lambda _: post(BASE), range(8)))
ids = [r.json()["id"] for r in got if r.status_code == 200]
states = [wait(i).get("state") for i in ids]
check("eight concurrent takes all finish",
      len(ids) == 8 and len(set(ids)) == 8 and all(s == "done" for s in states),
      f"{len(ids)} distinct ids, states {sorted(set(states))}")

# ---- reads are consistent under repetition
one = ids[0]
a = c.get(f"/api/solo/result/{one}").json()
b = c.get(f"/api/solo/result/{one}").json()
check("a repeated read is identical", a == b)

# ---- a finished job survives an in-memory wipe (it is on disk)
with server._SOLO_LOCK:
    server._SOLO_JOBS.pop(one, None)
check("a finished solo is reloaded from disk, not lost",
      c.get(f"/api/solo/result/{one}").json().get("id") == one)

print()
if fails:
    print(f"{len(fails)} FAILING: {fails}")
    sys.exit(1)
print("ADVERSARIAL PASS")
