#!/opt/homebrew/bin/python3
"""eval_cold.py - measures the COLD path of every cached endpoint, and checks that
a long job does not freeze the rest of the app.

The warm harness (eval_api.py) fills the caches first, so it never sees a first
render. This one deletes the cache entry, times the rebuild, and reports the
worst-case a real user can hit.

Usage
  /opt/homebrew/bin/python3 eval/eval_cold.py
  /opt/homebrew/bin/python3 eval/eval_cold.py --omr        # also time a fresh OMR conversion
  /opt/homebrew/bin/python3 eval/eval_cold.py --json cold.json
"""

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

APP = "/Users/jjohnson/Jazz/RealBook-App"
CACHE = os.path.join(APP, "cache")
DEFAULT_BASE = "http://127.0.0.1:8900"


def request(method, url, params=None, timeout=300):
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read()
            return r.status, time.perf_counter() - t0
    except urllib.error.HTTPError as e:  # noqa: F821 - imported below
        e.read()
        return e.code, time.perf_counter() - t0
    except Exception:  # noqa: BLE001
        return 0, time.perf_counter() - t0


def drop(cache_file):
    p = os.path.join(CACHE, cache_file)
    if os.path.exists(p):
        os.remove(p)
        return True
    return False


def time_cold(base, name, path, params, cache_file, budget_ms, timeout=300):
    """Delete the cache entry, then time the request that has to rebuild it."""
    dropped = drop(cache_file)
    st, s = request("GET", base + path, params, timeout=timeout)
    ms = s * 1000.0
    verdict = "ok" if (st == 200 and ms <= budget_ms) else (
        "FAIL" if st != 200 else "SLOW")
    return {"name": name, "status": st, "ms": round(ms, 1),
            "budget_ms": budget_ms, "cache_dropped": dropped, "verdict": verdict}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--omr", action="store_true",
                    help="also time a fresh homr conversion (~20s, warns if it hangs)")
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    st, _ = request("GET", args.base + "/api/index")
    if st != 200:
        print(f"!! app not reachable at {args.base} ({st})")
        return 2

    print(f"eval_cold  base={args.base}")
    print("(each row deletes the cache entry first, so this is a real first-time user)\n")
    results = []

    cases = [
        ("chart Eb/rb1/100 @150dpi", "/api/chart/Eb/rb1/100", None,
         "Eb_rb1_100_150.png", 4000),
        ("chart Eb/rb1/101 @400dpi", "/api/chart/Eb/rb1/101", {"dpi": 400},
         "Eb_rb1_101_400.png", 8000),
        ("chart C/rb2/200 @150dpi", "/api/chart/C/rb2/200", None,
         "C_rb2_200_150.png", 4000),
        ("exercise page tone/0/19 @170", "/api/exercise/chart/tone/0/19",
         {"dpi": 170}, "ex_tone_0_19_170.png", 8000),
        ("exercise page triads/0/1 @150", "/api/exercise/chart/triads/0/1",
         {"dpi": 150}, "ex_triads_0_1_150.png", 12000),
        ("pdf Eb/rb2/50", "/api/pdf/Eb/rb2/50", None, "Eb_rb2_50.pdf", 6000),
        ("exercise pdf tone/0/2", "/api/exercise/pdf/tone/0/2", None,
         "ex_tone_0_p2.pdf", 6000),
        ("bar zoom scales/4/254 m7", "/api/exercise/chart/scales/4/254",
         {"measure": 7}, "ex_scales_4_254_m7.png", 6000),
    ]
    for name, path, params, cf, budget in cases:
        r = time_cold(args.base, name, path, params, cf, budget)
        results.append(r)
        print(f"  {r['verdict']:<5} {r['ms']:8.1f} ms  (budget {budget})  {name}"
              f"{'' if r['cache_dropped'] else '  [no cache file existed]'}")

    # --- long job must not freeze the app (threadpool check)
    print()
    print("  liveness during a long job:")
    slow_path = "/api/exercise/chart/triads/0/2"
    drop("ex_triads_0_2_150.png")
    with ThreadPoolExecutor(max_workers=2) as ex:
        long_job = ex.submit(request, "GET", args.base + slow_path, {"dpi": 350})
        time.sleep(0.05)
        samples = []
        for _ in range(5):
            st2, s2 = request("GET", args.base + "/api/index")
            samples.append(round(s2 * 1000, 1))
            time.sleep(0.05)
        lst, ls = long_job.result()
    print(f"    long job -> {lst}, {ls*1000:.0f} ms")
    print(f"    /api/index answered meanwhile: {samples} ms  "
          f"({'responsive' if max(samples) < 500 else 'BLOCKED'})")

    if args.omr:
        print()
        print("  settling a fresh OMR conversion (homr). This is the slowest path in the app.")
        # tone/1 = Rascher Top-Tones; pick a page that has no musicxml yet
        candidates = [(1, 5), (1, 6), (2, 3), (3, 2)]
        done = False
        for cat, idx in [("tone", 1), ("tone", 2), ("scales", 5)]:
            for pg in range(2, 8):
                body = _peek_notation(args.base, cat, idx, pg)
                if body and not body.get("cached"):
                    t0 = time.perf_counter()
                    st3, s3 = request("GET", f"{args.base}/api/notation/{cat}/{idx}/{pg}",
                                      {"convert": 1}, timeout=600)
                    ms = (time.perf_counter() - t0) * 1000
                    print(f"    {cat}/{idx} p{pg}: status {st3}, {ms:.0f} ms "
                          f"({'SLOW - first-touch' if ms > 5000 else 'fast'})")
                    results.append({"name": f"omr {cat}/{idx}/p{pg}", "status": st3,
                                    "ms": round(ms, 1), "verdict": "ok" if st3 == 200 else "FAIL",
                                    "note": "cold OMR conversion"})
                    done = True
                    break
            if done:
                break
        if not done:
            print("    (no unconverted page found near the front - skipped)")

    bad = [r for r in results if r["verdict"] != "ok"]
    print()
    print(f"  {len(results) - len(bad)}/{len(results)} cold paths ok"
          f"{f', {len(bad)} need a look' if bad else ''}")
    for r in bad:
        print(f"    - {r['name']}: {r['verdict']} ({r['ms']} ms)")

    if args.json:
        with open(args.json, "w") as f:
            json.dump(results, f, indent=2)
        print(f"  wrote {args.json}")

    return 1 if any(r["verdict"] == "FAIL" for r in results) else 0


def _peek_notation(base, cat, idx, page):
    try:
        with urllib.request.urlopen(f"{base}/api/notation/{cat}/{idx}/{page}?convert=0",
                                    timeout=10) as r:
            return json.loads(r.read())
    except Exception:  # noqa: BLE001
        return None


if __name__ == "__main__":
    import urllib.error  # noqa: F401 - used inside request()
    sys.exit(main())