#!/opt/homebrew/bin/python3
"""Real smoke + adversarial pass for the chart editor and the exports.

This talks to a REAL running server over REAL HTTP - the spare server, on its
own port - not to a TestClient. It edits a chart, exports it five ways, checks
each file's magic bytes and size, re-imports the ``irealb://`` URL, and then
tries to break it: hostile ids, garbage chords, an empty chart, a 192-bar grid,
unicode titles, concurrent exports and a malformed export.

TEST EVIDENCE. Never shipped.

Run:  /opt/homebrew/bin/python3 eval/chart_editor_smoke.py [port]
"""
from __future__ import annotations

import concurrent.futures
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import ireal_probe  # noqa: E402

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8917
BAND_DIR = Path(sys.argv[2]) if len(sys.argv) > 2 else None
BASE = f"http://127.0.0.1:{PORT}"
fails = []


def check(name, ok, extra=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{('  ' + str(extra)) if extra else ''}")
    if not ok:
        fails.append(name)


def req(method, path, body=None, raw=False):
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    r = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            blob = resp.read()
            return resp.status, (blob if raw else json.loads(blob or b"{}")), dict(resp.headers)
    except urllib.error.HTTPError as e:
        blob = e.read()
        try:
            j = json.loads(blob or b"{}")
        except Exception:
            j = {"detail": blob[:120].decode("utf-8", "replace")}
        return e.code, j, dict(e.headers)


def edit(op, chart=None, **args):
    body = {"op": op, "args": args}
    if chart is not None:
        body["chart"] = chart
    return req("POST", "/api/chart/edit", body)


def main():
    st, idx, _ = req("GET", "/api/index")
    check("the spare server is up", st == 200, f"{idx.get('total')} tunes")

    # ---- a real chart, edited over the wire
    st, d, _ = edit("blank", title="Smoke Tune", key="Eb", tempo=146, bars=8)
    TUNE_KEY = "smoke-tune"   # a tune key becomes a filename, so no spaces
    check("a blank chart is made over HTTP", st == 200 and len(d["chart"]["bars"]) == 8)
    ch = d["chart"]
    st, d, _ = edit("put_chord", ch, bar=1, cell=1, chord="Eb^7")
    ch = d["chart"]
    st, d, _ = edit("put_chord", ch, bar=1, cell=2, chord="C7")
    ch = d["chart"]
    st, d, _ = edit("put_chord", ch, bar=2, cell=1, chord="F-7")
    ch = d["chart"]
    st, d, _ = edit("set_section", ch, bar=3, letter="B")
    ch = d["chart"]
    st, d, _ = edit("set_repeat", ch, bar=1, repeat="open")
    ch = d["chart"]
    st, d, _ = edit("set_final", ch, bar=8, final=True)
    ch = d["chart"]
    check("the edits landed", [x["chord"] for x in ch["bars"][0]["cells"]] == ["Eb^7", "C7"]
          and ch["bars"][2]["section"] == "B" and ch["bars"][0]["repeat"] == "open")

    # ---- five exports, magic bytes and sizes
    st, blob, hdrs = req("POST", "/api/chart/export/irealb", {"chart": ch}, raw=True)
    check("irealb:// export", st == 200 and blob.startswith(b"irealb://"),
          f"{len(blob)} bytes {blob[:20]!r}")
    url = blob.decode()
    back = ireal_probe.decode(url)
    check("the exported URL re-imports to the same chord sequence",
          [x["chord"] for b in back["bars"] for x in b["cells"]]
          == [x["chord"] for b in ch["bars"] for x in b["cells"]],
          f"{len(url)} chars, {len(back['bars'])} bars, key {back['key']}")

    st, blob, hdrs = req("POST", "/api/chart/export/midi", {"chart": ch}, raw=True)
    check("MIDI export", st == 200 and blob[:4] == b"MThd" and hdrs.get("content-type") == "audio/midi",
          f"{len(blob)} bytes, header {blob[:4]!r}")

    st, blob, hdrs = req("POST", "/api/chart/export/musicxml", {"chart": ch}, raw=True)
    check("MusicXML export", st == 200 and blob[:5] == b"<?xml" and b"<score-partwise" in blob,
          f"{len(blob)} bytes, {blob[:15]!r}")

    st, blob, hdrs = req("POST", "/api/chart/export/setlist", {"chart": ch}, raw=True)
    check("setlist export", st == 200 and b"Smoke Tune" in blob and b"146" in blob,
          f"{len(blob)} bytes {blob[:46]!r}")

    st, probe, _ = req("GET", "/api/band/" + TUNE_KEY)
    check("the band track is honestly reported",
          st == 200 and probe["present"] in (True, False),
          f"present={probe.get('present')} {probe.get('reason', '')[:40]}")

    # The audio export: a real band track, put where the app looks for one, then
    # fetched over HTTP with its own content type - the "when present" half.
    if BAND_DIR is not None:
        BAND_DIR.mkdir(parents=True, exist_ok=True)
        import struct as _struct
        _n = 2205
        _wav = (b"RIFF" + _struct.pack("<I", 36 + _n * 2) + b"WAVEfmt "
                + _struct.pack("<IHHIIHH", 16, 1, 1, 22050, 44100, 2, 16)
                + b"data" + _struct.pack("<I", _n * 2) + b"\x00\x00" * _n)
        (BAND_DIR / (TUNE_KEY + ".wav")).write_bytes(_wav)
        st, probe, _ = req("GET", "/api/band/" + TUNE_KEY)
        check("a band track that exists is reported", st == 200 and probe["present"] is True
              and probe["bytes"] == len(_wav), f"{probe.get('bytes')} bytes")
        st, blob, hdrs = req("GET", "/api/band/" + TUNE_KEY + "/audio", raw=True)
        check("the audio export is the band track's own bytes",
              st == 200 and blob[:4] == b"RIFF" and blob == _wav
              and hdrs.get("content-type", "").startswith("audio/"),
              f"{len(blob)} bytes, {hdrs.get('content-type')}")
        (BAND_DIR / (TUNE_KEY + ".wav")).unlink()

    # ---- adversarial
    print("\n  adversarial")

    garbage = ["", "   ", "H7", "7", "C##7", "C7#11##", "<script>alert(1)</script>",
               "C" * 40, "'; DROP TABLE charts;--", "../../etc/passwd", "C\r\nC", "🎷7",
               "C^777", "F/G#/Bb"]
    bad_ok = 0
    for g in garbage:
        st, _d, _ = edit("put_chord", ch, bar=3, cell=1, chord=g)
        if st == 400:
            bad_ok += 1
    check("every garbage chord is refused with a plain 400", bad_ok == len(garbage),
          f"{bad_ok}/{len(garbage)}")

    legit = ["C", "C-", "C^7", "Bb^7", "F#-7b5", "D9", "F/G", "n", "x", "r", "E7#9",
             "A-7", "C6", "G7sus4", "Db^7#11", "Ab13"]
    good_ok = 0
    for g in legit:
        st, d2, _ = edit("put_chord", ch, bar=4, cell=1, chord=g)
        if st == 200:
            good_ok += 1
    check("every legal chord this format uses is accepted", good_ok == len(legit),
          f"{good_ok}/{len(legit)}")

    st, _d, _ = req("POST", "/api/chart/export/midi", {"chart": {}})
    check("an empty chart export is refused", st == 400)
    st, _d, _ = req("POST", "/api/chart/export/irealb", {"chart": {"title": "x", "bars": []}})
    check("a chart with no bars is refused", st == 400)
    st, _d, _ = req("POST", "/api/chart/export/irealb", {"chart": {"title": "x", "bars": "nope"}})
    check("a chart with bars that are not a list is refused", st == 400)
    st, _d, _ = req("POST", "/api/chart/export/json", {"chart": ch})
    check("an unknown export format is refused", st == 400)
    st, _d, _ = req("POST", "/api/chart/edit", {"op": "set_tempo", "chart": ch, "args": {"tempo": -5}})
    check("a negative tempo is refused", st == 400)
    st, _d, _ = req("POST", "/api/chart/edit",
                    {"op": "set_chord", "chart": ch, "args": {"bar": 7, "cell": 1, "chord": "C7"}})
    check("an edit on a cell that is not there is refused (set, not put)", st == 400)
    st, _d, _ = req("GET", "/api/band/" + urllib.parse.quote("../../etc/passwd") + "/audio")
    check("a band name that climbs out is refused", st in (400, 404))
    st, blob, _ = req("POST", "/api/chart/export/midi", {"chart": ch}, raw=True)
    check("a malformed body is a clean refusal, not a traceback",
          req("POST", "/api/chart/export/midi", {"nope": 1})[0] == 400)

    # a 192-bar grid - the format's maximum
    st, d, _ = edit("blank", title="The Whole Grid", key="C", bars=192)
    huge = d["chart"]
    for i in range(1, 193):
        st, d, _ = edit("put_chord", huge, bar=i, cell=1, chord="C^7" if i % 2 else "F^7")
        if st != 200:
            break
        huge = d["chart"]
    check("a 192-bar grid is accepted", st == 200 and len(huge["bars"]) == 192
          and all(b["cells"] for b in huge["bars"]), f"{len(huge['bars'])} bars")
    st, blob, _ = req("POST", "/api/chart/export/midi", {"chart": huge}, raw=True)
    check("the 192-bar grid exports as MIDI", st == 200 and blob[:4] == b"MThd", f"{len(blob)} bytes")
    st, blob, _ = req("POST", "/api/chart/export/irealb", {"chart": huge}, raw=True)
    check("the 192-bar grid exports as a URL and re-imports",
          st == 200 and [x["chord"] for b in ireal_probe.decode(blob.decode())["bars"]
                         for x in b["cells"]] == [x["chord"] for b in huge["bars"] for x in b["cells"]],
          f"{len(blob)} bytes")

    # unicode title
    st, d, _ = edit("blank", title="Caf\u00e9 \u00c0 Gogo \u3086\u3046\u306a\u308a", key="F#", bars=4)
    uni = d["chart"]
    st, d, _ = edit("put_chord", uni, bar=1, cell=1, chord="F#^7")
    uni = d["chart"]
    st, blob, _ = req("POST", "/api/chart/export/setlist", {"chart": uni}, raw=True)
    check("a unicode title survives the setlist export",
          st == 200 and "Caf\u00e9 \u00c0 Gogo \u3086\u3046\u306a\u308a" in blob.decode("utf-8"),
          blob.decode("utf-8").strip()[:48])
    st, blob, _ = req("POST", "/api/chart/export/irealb", {"chart": uni}, raw=True)
    check("a unicode title survives the URL export", st == 200
          and ireal_probe.decode(blob.decode())["title"].startswith("Caf\u00e9"),
          ireal_probe.decode(blob.decode())["title"])

    # a malformed import is refused, never a traceback
    malformed = ["irealb://", "irealb://garbage", "irealb://" + "A" * 40,
                 "irealbook://C=Composer=Style=C=n=C^7", url[:-25], url.replace("1r34LbKcu7", "XXXXXXXXXX")]
    refused = 0
    for m in malformed:
        try:
            ireal_probe.decode(m)
        except Exception as e:
            if type(e).__name__ == "ChartError" or "not a chart" in str(e):
                refused += 1
    check("a malformed export is refused plainly, never a traceback",
          refused == len(malformed), f"{refused}/{len(malformed)}")

    # concurrency: 12 simultaneous exports of the same chart
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        results = list(ex.map(lambda _: req("POST", "/api/chart/export/midi",
                                            {"chart": ch}, raw=True), range(12)))
    codes = {r[0] for r in results}
    blobs = {r[1] for r in results}
    check("12 concurrent exports all succeed and agree byte for byte",
          codes == {200} and len(blobs) == 1, f"codes={codes} distinct={len(blobs)}")

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(lambda i: edit("put_chord", ch, bar=5, cell=1,
                                             chord=["C7", "F7", "Bb^7", "A-7"][i % 4]), range(8)))
    check("8 concurrent edits all succeed", all(r[0] == 200 for r in results),
          f"{sorted({r[0] for r in results})}")

    print()
    if fails:
        print(f"{len(fails)} FAILING: {fails}")
        return 1
    print("SMOKE + ADVERSARIAL: ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
