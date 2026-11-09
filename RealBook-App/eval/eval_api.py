#!/opt/homebrew/bin/python3
"""eval_api.py - exercises EVERY HTTP endpoint of the RealBook Navigator app and
reports correctness + latency.

Why this exists: the app grew a lot of endpoints quickly. This harness walks all
of them on every run, with a warmup and repeated timings, so a regression shows
up as a FAIL or a slow p95 instead of being noticed by hand weeks later.

Usage
  /opt/homebrew/bin/python3 eval/eval_api.py
  /opt/homebrew/bin/python3 eval/eval_api.py --reps 5 --slow 900
  /opt/homebrew/bin/python3 eval/eval_api.py --json out.json
  /opt/homebrew/bin/python3 eval/eval_api.py --external   # also hit OpenAI/OpenRouter

Exit code is 1 if anything failed or returned a 5xx.
"""

import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

DEFAULT_BASE = "http://127.0.0.1:8900"


# ---------------------------------------------------------------- transport

def request(method, url, params=None, body=None, timeout=120):
    """Return (status, bytes, seconds). Never raises on HTTP status."""
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = r.read()
            return r.status, payload, time.perf_counter() - t0
    except urllib.error.HTTPError as e:
        return e.code, e.read(), time.perf_counter() - t0
    except Exception as e:  # noqa: BLE001 - connection refused etc.
        return 0, str(e).encode(), time.perf_counter() - t0


# ------------------------------------------------------------------- checks

def _is_png(b):
    return b[:4] == b"\x89PNG"


def _is_pdf(b):
    return b[:4] == b"%PDF"


def _is_svg(b):
    return b[:5] == b"<svg " or b[:4] == b"<svg"


def _json(b):
    try:
        return json.loads(b)
    except Exception:  # noqa: BLE001
        return None


def _nested(d, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


# (name, method, path, params, body, expected_status, predicate, slow_ms, external)
CASES = [
    # ---- shell / index
    ("GET / (app html)", "GET", "/", None, None, 200,
     lambda b, h: b"RealBook" in b, 900, False),
    ("GET /api/index", "GET", "/api/index", None, None, 200,
     lambda b, h: (_json(b) or {}).get("total", 0) > 0, 900, False),
    ("GET /api/index?inst=C", "GET", "/api/index", {"inst": "C"}, None, 200,
     lambda b, h: (_json(b) or {}).get("instrument") == "C", 900, False),
    ("GET /api/index?inst=Bb", "GET", "/api/index", {"inst": "Bb"}, None, 200,
     lambda b, h: (_json(b) or {}).get("instrument") == "Bb", 900, False),
    ("GET /api/index?inst=BassClef", "GET", "/api/index", {"inst": "BassClef"}, None, 200,
     lambda b, h: (_json(b) or {}).get("instrument") == "BassClef", 900, False),
    ("GET /api/index?inst=ZZ (fallback)", "GET", "/api/index", {"inst": "ZZ"}, None, 200,
     lambda b, h: bool((_json(b) or {}).get("instrument")), 900, False),

    # ---- tunes
    ("GET /api/search blue bossa", "GET", "/api/search",
     {"q": "blue bossa", "inst": "Eb"}, None, 200,
     lambda b, h: bool((_json(b) or {}).get("results")), 900, False),
    ("GET /api/search fuzzy autumn leav", "GET", "/api/search",
     {"q": "autumn leav", "inst": "Eb"}, None, 200,
     lambda b, h: bool((_json(b) or {}).get("results")), 1200, False),
    ("GET /api/search empty q", "GET", "/api/search", {"q": ""}, None, 200,
     lambda b, h: (_json(b) or {}).get("results") == [], 900, False),
    ("GET /api/chart Eb/rb1/60", "GET", "/api/chart/Eb/rb1/60", None, None, 200,
     lambda b, h: _is_png(b), 2500, False),
    ("GET /api/chart C/rb1/60", "GET", "/api/chart/C/rb1/60", None, None, 200,
     lambda b, h: _is_png(b), 2500, False),
    ("GET /api/chart Bb/rb1/60", "GET", "/api/chart/Bb/rb1/60", None, None, 200,
     lambda b, h: _is_png(b), 2500, False),
    ("GET /api/chart BassClef/rb1/60", "GET", "/api/chart/BassClef/rb1/60", None, None, 200,
     lambda b, h: _is_png(b), 2500, False),
    ("GET /api/chart page out of range", "GET", "/api/chart/Eb/rb1/99999", None, None, 404,
     None, 1200, False),
    ("GET /api/chart unknown instrument", "GET", "/api/chart/ZZ/rb1/1", None, None, 404,
     None, 1200, False),
    ("GET /api/pdf Eb/rb1/60", "GET", "/api/pdf/Eb/rb1/60", None, None, 200,
     lambda b, h: _is_pdf(b), 2500, False),
    ("GET /api/tracks", "GET", "/api/tracks", {"title": "Autumn Leaves"}, None, 200,
     lambda b, h: bool((_json(b) or {}).get("links")), 900, False),
    ("GET /api/jam", "GET", "/api/jam", None, None, 200,
     lambda b, h: bool((_json(b) or {}).get("tiers")), 900, False),

    # ---- practice shelf
    ("GET /api/exercises", "GET", "/api/exercises", None, None, 200,
     lambda b, h: (_json(b) or {}).get("total", 0) > 0, 900, False),
    ("GET /api/exercises?cat=tone", "GET", "/api/exercises", {"cat": "tone"}, None, 200,
     lambda b, h: (_json(b) or {}).get("total", 0) > 0, 900, False),
    ("GET /api/exercises?q=long tones", "GET", "/api/exercises", {"q": "long tones"}, None, 200,
     None, 900, False),
    ("GET /api/exercise/chart tone/0/1", "GET", "/api/exercise/chart/tone/0/1", None, None, 200,
     lambda b, h: _is_png(b), 3000, False),
    ("GET /api/exercise/chart out of range", "GET", "/api/exercise/chart/tone/0/99999", None, None, 404,
     None, 1200, False),
    ("GET /api/exercise/chart unknown shelf", "GET", "/api/exercise/chart/nope/0/1", None, None, 404,
     None, 1200, False),
    ("GET /api/exercise/pdf tone/0/1", "GET", "/api/exercise/pdf/tone/0/1", None, None, 200,
     lambda b, h: _is_pdf(b), 3000, False),
    ("GET /api/exercise/contents tone/0", "GET", "/api/exercise/contents/tone/0", None, None, 200,
     lambda b, h: isinstance((_json(b) or {}).get("sections"), list), 900, False),
    ("GET /api/exercise/contents unknown", "GET", "/api/exercise/contents/nope/0", None, None, 404,
     None, 1200, False),
    ("GET /api/exercise/find minor scale", "GET", "/api/exercise/find", {"q": "minor scale"}, None, 200,
     lambda b, h: "coverage" in (_json(b) or {}), 1500, False),
    ("GET /api/exercise/find nonsense", "GET", "/api/exercise/find", {"q": "zzzqqxnope"}, None, 200,
     lambda b, h: (_json(b) or {}).get("matches") == [], 1500, False),

    # ---- library text
    ("GET /api/library/search tritone", "GET", "/api/library/search",
     {"q": "tritone substitution"}, None, 200,
     lambda b, h: bool((_json(b) or {}).get("matches")), 1500, False),
    ("GET /api/library/search natural question", "GET", "/api/library/search",
     {"q": "how do I practise long tones and overtones"}, None, 200,
     lambda b, h: bool((_json(b) or {}).get("matches")), 3000, False),
    ("GET /api/library/search nonsense", "GET", "/api/library/search",
     {"q": "zzzqqxnope"}, None, 200,
     lambda b, h: (_json(b) or {}).get("matches") == [], 1500, False),
    ("GET /api/library/page tone/0/1", "GET", "/api/library/page/tone/0/1", None, None, 200,
     lambda b, h: "text" in (_json(b) or {}), 900, False),
    ("GET /api/library/page past the end", "GET", "/api/library/page/tone/0/99999", None, None, 404,
     None, 1200, False),
    ("GET /api/library/page unknown book", "GET", "/api/library/page/nope/0/1", None, None, 404,
     None, 1200, False),

    # ---- notation (cached OMR)
    ("GET /api/notation scales/4/254", "GET", "/api/notation/scales/4/254", None, None, 200,
     lambda b, h: (_json(b) or {}).get("bars", 0) > 0, 3000, False),
    ("GET /api/notation tone/0/1", "GET", "/api/notation/tone/0/1", None, None, 200,
     lambda b, h: (_json(b) or {}).get("bars", 0) > 0, 3000, False),
    ("GET /api/notation page out of range", "GET", "/api/notation/scales/4/99999", None, None, 404,
     None, 1200, False),
    ("GET /api/exercise/chart zoom to bar", "GET", "/api/exercise/chart/scales/4/254",
     {"measure": 7}, None, 200, lambda b, h: _is_png(b), 3000, False),
    ("GET /api/exercise/chart bar out of range", "GET", "/api/exercise/chart/scales/4/254",
     {"measure": 99999}, None, 404, None, 1500, False),

    # ---- fingering
    ("GET /api/fingering", "GET", "/api/fingering", None, None, 200,
     lambda b, h: len((_json(b) or {}).get("notes", [])) > 0, 900, False),
    ("GET /api/fingering/C4", "GET", "/api/fingering/C4", None, None, 200,
     lambda b, h: _is_svg(b), 900, False),
    ("GET /api/fingering/Bb3", "GET", "/api/fingering/Bb3", None, None, 200,
     lambda b, h: _is_svg(b), 900, False),
    ("GET /api/fingering/F#6", "GET", "/api/fingering/F%236", None, None, 200,
     lambda b, h: _is_svg(b), 900, False),
    ("GET /api/fingering unknown note", "GET", "/api/fingering/Zz9", None, None, 404,
     None, 1200, False),

    # ---- lesson plan
    ("GET /api/plan Bb blues", "GET", "/api/plan", {"topic": "Bb blues"}, None, 200,
     lambda b, h: (_json(b) or {}).get("root") == "Bb", 2500, False),
    ("GET /api/plan Gm", "GET", "/api/plan", {"key": "Gm"}, None, 200,
     lambda b, h: (_json(b) or {}).get("minor") is True, 2500, False),
    ("GET /api/plan free text", "GET", "/api/plan", {"topic": "autumn leaves"}, None, 200,
     lambda b, h: (_json(b) or {}).get("root") is None, 2500, False),
    ("GET /api/plan empty", "GET", "/api/plan", None, None, 200,
     lambda b, h: "steps" in (_json(b) or {}), 1500, False),

    # ---- composers / artists
    ("GET /api/creators", "GET", "/api/creators", {"inst": "Eb"}, None, 200,
     lambda b, h: (_json(b) or {}).get("total", 0) > 0, 2500, False),
    ("GET /api/creators filtered", "GET", "/api/creators", {"inst": "Eb", "q": "shorter"},
     None, 200, lambda b, h: len((_json(b) or {}).get("creators", [])) > 0, 900, False),
    ("GET /api/creator Miles Davis", "GET", "/api/creator/Miles%20Davis", {"inst": "Eb"},
     None, 200, lambda b, h: len((_json(b) or {}).get("tunes", [])) > 0, 2500, False),
    ("GET /api/creator unknown", "GET", "/api/creator/NoSuchComposerXyz", {"inst": "Eb"},
     None, 404, None, 900, False),
    ("GET /api/creator bass clef has no credits", "GET", "/api/creator/Miles%20Davis",
     {"inst": "BassClef"}, None, 404, None, 2500, False),

    # ---- coach metadata
    ("GET /api/coach/scales", "GET", "/api/coach/scales", None, None, 200,
     lambda b, h: len((_json(b) or {}).get("scales", [])) > 0, 900, False),
    ("GET /api/coach/curriculum", "GET", "/api/coach/curriculum", None, None, 200,
     lambda b, h: len((_json(b) or {}).get("levels", [])) > 0, 900, False),
    ("GET /api/coach/tools", "GET", "/api/coach/tools", None, None, 200,
     lambda b, h: len((_json(b) or {}).get("tools", [])) >= 25, 900, False),
    ("GET /api/coach/status", "GET", "/api/coach/status", None, None, 200,
     lambda b, h: "voice_ready" in (_json(b) or {}), 900, False),
    ("GET /api/coach/jev", "GET", "/api/coach/jev", None, None, 200,
     lambda b, h: (_json(b) or {}).get("engine") in ("jev", "heuristic"), 900, False),

    # ---- key drill + song plan
    ("GET /api/keydrill", "GET", "/api/keydrill", {"key": "E flat"}, None, 200,
     lambda b, h: len((_json(b) or {}).get("notes") or []) == 7, 900, False),
    ("GET /api/keydrill nonsense", "GET", "/api/keydrill", {"key": "zzz"}, None, 404, None, 900, False),
    ("GET /api/songplan", "GET", "/api/songplan", {"title": "autumn leaves"}, None, 200,
     lambda b, h: bool((_json(b) or {}).get("title")), 1500, False),
    # ---- machine-read changes (chord reader folded into the index)
    ("GET /api/harmony", "GET", "/api/harmony", None, None, 200,
     lambda b, h: isinstance((_json(b) or {}).get("read"), int), 900, False),
    ("GET /api/harmony page", "GET", "/api/harmony/rb1/60", None, None, 200,
     lambda b, h: (_json(b) or {}).get("page") == 60
                  and "machine read" in str((_json(b) or {}).get("source", "")).lower(),
     900, False),
    ("GET /api/harmony missing page", "GET", "/api/harmony/rb1/99999", None, None, 404,
     None, 900, False),
    ("GET /api/library/search offers changes", "GET", "/api/library/search",
     {"q": "DMAJ7", "limit": 3}, None, 200,
     lambda b, h: "changes" in (_json(b) or {}), 1200, False),

    # ---- turn gate (silence path is local + instant)
    ("POST /api/coach/turn silence", "POST", "/api/coach/turn", None,
     {"transcript": "", "state": {}}, 200,
     lambda b, h: (_json(b) or {}).get("addressed_to_agent") is False, 900, False),

    # ---- external (OpenAI / OpenRouter) - off unless --external
    ("POST /api/coach/turn real question", "POST", "/api/coach/turn", None,
     {"transcript": "what scale goes over a D minor seven", "state": {}}, 200,
     lambda b, h: (_json(b) or {}).get("addressed_to_agent") is True, 6000, True),
    ("POST /api/coach/turn lone note", "POST", "/api/coach/turn", None,
     {"transcript": "Bb", "state": {}}, 200,
     lambda b, h: (_json(b) or {}).get("addressed_to_agent") is False, 6000, True),
    ("POST /api/realtime/session", "POST", "/api/realtime/session", None, {}, 200,
     lambda b, h: str((_json(b) or {}).get("client_secret", "")).startswith("ek_"), 6000, True),
]


# -------------------------------------------------------------------- runner

def run_case(base, case, reps):
    name, method, path, params, body, expect, pred, slow_ms, external = case
    url = base + path
    # warmup (cache fill) - not timed
    status, payload, _ = request(method, url, params, body)
    if status != expect and expect != "any":
        return {"name": name, "verdict": "FAIL", "detail": f"warmup got {status}, want {expect}",
                "times": [], "ms": None, "external": external}
    times = []
    last = None
    for _ in range(reps):
        st, pl, el = request(method, url, params, body)
        last = (st, pl)
        if st != expect:
            return {"name": name, "verdict": "FAIL", "detail": f"got {st}, want {expect}",
                    "times": times, "ms": None, "external": external}
        times.append(el * 1000.0)
    st, pl = last
    if pred is not None:
        try:
            ok = bool(pred(pl, {}))
        except Exception as e:  # noqa: BLE001
            ok = False
            return {"name": name, "verdict": "FAIL", "detail": f"predicate raised {e}",
                    "times": times, "ms": stats(times), "external": external}
        if not ok:
            return {"name": name, "verdict": "FAIL", "detail": "body check failed",
                    "times": times, "ms": stats(times), "external": external}
    if st >= 500:
        return {"name": name, "verdict": "FAIL", "detail": f"server error {st}",
                "times": times, "ms": stats(times), "external": external}
    s = stats(times)
    verdict = "SLOW" if s["max"] > slow_ms else "ok"
    if external:
        verdict = "ok(ext)" if verdict == "ok" else f"{verdict}(ext)"
    return {"name": name, "verdict": verdict, "detail": "", "times": times,
            "ms": s, "external": external}


def stats(times):
    if not times:
        return None
    return {"min": min(times), "med": statistics.median(times), "max": max(times)}


def concurrency_probe(base, n=8, path="/api/chart/Eb/rb1/60"):
    """Does a burst of renders serialise badly, or does the app still answer fast?"""
    url = base + path
    request("GET", url)  # warm
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=n) as ex:
        futs = [ex.submit(request, "GET", url) for _ in range(n)]
        results = [f.result() for f in futs]
    wall = time.perf_counter() - t0
    ok = sum(1 for st, _, _ in results if st == 200)
    return {"n": n, "wall_s": round(wall, 2), "ok": ok,
            "avg_s": round(wall / n, 3) if n else 0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--slow", type=int, default=1200, help="flag anything slower than this (ms)")
    ap.add_argument("--external", action="store_true", help="also hit OpenAI/OpenRouter")
    ap.add_argument("--json", default="")
    ap.add_argument("--no-concurrency", action="store_true")
    args = ap.parse_args()

    st, payload, _ = request("GET", args.base + "/api/index")
    if st != 200:
        print(f"!! app not reachable at {args.base} (GET /api/index -> {st})")
        print(f"   {payload[:200]!r}")
        return 2
    idx = _json(payload) or {}
    print(f"eval_api  base={args.base}  reps={args.reps}  slow>{args.slow}ms")
    print(f"app says: {idx.get('total')} tunes, instrument {idx.get('instrument')}")
    print()

    cases = [c for c in CASES if args.external or not c[8]]
    results = []
    for c in cases:
        r = run_case(args.base, c, args.reps)
        results.append(r)
        m = r["ms"]
        ms = f"{m['med']:7.1f} med / {m['max']:7.1f} max" if m else " " * 25
        flag = "" if r["verdict"].startswith("ok") else f"   <-- {r['verdict']}"
        print(f"  {r['verdict']:<9} {ms} ms  {r['name']}{flag}")
        if r["detail"]:
            print(f"            {r['detail']}")

    conc = None
    if not args.no_concurrency:
        conc = concurrency_probe(args.base)
        print()
        print(f"  concurrency: {conc['ok']}/{conc['n']} ok, wall {conc['wall_s']}s "
              f"({conc['avg_s']}s each)")

    fails = [r for r in results if not r["verdict"].startswith("ok")]
    slow = [r for r in results if r["verdict"].startswith("SLOW")]
    print()
    print(f"  {len(results) - len(fails)}/{len(results)} cases ok"
          f"{f', {len(slow)} slow' if slow else ''}"
          f"{f', {len(fails)} FAILED' if fails else ''}")
    if fails:
        print("  failed:")
        for r in fails:
            print(f"    - {r['name']}: {r['detail'] or r['verdict']}")

    # bucket latencies so the shape of the app is visible at a glance
    buckets = {}
    for r in results:
        if r["ms"]:
            buckets.setdefault(round(r["ms"]["med"] / 100), []).append(r["name"])
    print("  latency buckets (median):")
    for k in sorted(buckets):
        print(f"    {k*100:>5}-{k*100+99:>5} ms  {len(buckets[k])} endpoints")

    if args.json:
        with open(args.json, "w") as f:
            json.dump({"base": args.base, "results": results, "concurrency": conc}, f, indent=2)
        print(f"  wrote {args.json}")

    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())