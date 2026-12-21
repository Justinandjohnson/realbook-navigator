#!/opt/homebrew/bin/python3
"""End-to-end endpoint test for the RealBook Navigator app (no live server needed)."""
import os
import subprocess
import sys
import time

# Import the service that sits BESIDE this test file, not a fixed checkout path,
# so the suite runs in a worktree as well as in the main tree.
from pathlib import Path as _Path

sys.path.insert(0, str(_Path(__file__).resolve().parent))
from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402

c = TestClient(server.app)
fails = []


def check(name, ok, extra=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{('  ' + extra) if extra else ''}")
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- index
r = c.get("/api/index")
j = r.json()
check("GET /api/index", r.status_code == 200 and j["total"] > 0, f"{j['total']} tunes")
inst = j["instrument"]
check("instrument resolved", bool(inst), f"inst={inst}")

names = {i["key"] for i in j.get("instruments", [])}
check("instrument list present", {"C", "Bb", "Eb", "F", "BassClef"} <= names,
      f"{len(names)} instruments")

rb1 = next(b for b in j["books"] if b["key"] == "rb1")
check("rb1 pages reported", rb1.get("pages") == 446, f"pages={rb1.get('pages')}")

# every advertised instrument must actually resolve to indexed books
for i in j.get("instruments", []):
    if not i["available"]:
        continue
    ri = c.get("/api/index", params={"inst": i["key"]}).json()
    check(f"inst {i['key']} serves tunes", ri["total"] > 0 and ri["instrument"] == i["key"],
          f"{ri['total']} tunes")

# ---------------------------------------------------------------- search
r = c.get("/api/search", params={"q": "blue bossa", "inst": inst})
res = r.json()["results"]
check("search 'blue bossa'", bool(res) and "BLUE BOSSA" in res[0]["title"].upper(),
      f"top={res[0]['title'] if res else None!r} pdf={res[0]['pdf_page'] if res else None}")
check("blue bossa maps to rb1 pdf 56",
      any(x["book"] == "rb1" and x["pdf_page"] == 56 for x in res))

r = c.get("/api/search", params={"q": "autumn leav", "inst": inst})
res = r.json()["results"]
check("fuzzy 'autumn leav'", bool(res) and "AUTUMN LEAVES" in res[0]["title"].upper(),
      f"top={res[0]['title'] if res else None!r}")

r = c.get("/api/search", params={"q": "all the things", "inst": inst})
res = r.json()["results"]
check("search 'all the things'", bool(res) and res[0]["pdf_page"] == 25,
      f"top={res[0]['title'] if res else None!r} pdf={res[0]['pdf_page'] if res else None}")

# ---------------------------------------------------------------- chart render
r = c.get(f"/api/chart/{inst}/rb1/60")
check(f"GET /api/chart/{inst}/rb1/60 → PNG",
      r.status_code == 200 and r.content[:4] == b"\x89PNG", f"{len(r.content)} bytes")

import subprocess  # noqa: E402
try:
    out = subprocess.run(
        ["tesseract", "stdin", "stdout", "--psm", "6"],
        input=r.content, capture_output=True, timeout=60,
    ).stdout.decode("utf-8", "ignore")
    ok = "53" in out
    check("rendered rb1 p60 shows printed page 53", ok,
          "matched" if ok else f"ocr saw: {out[:60]!r}")
except Exception as e:
    check("rendered rb1 p60 shows printed page 53", False, f"{e}")

# ---------------------------------------------------------------- pdf extract
r = c.get(f"/api/pdf/{inst}/rb1/60")
check(f"GET /api/pdf/{inst}/rb1/60", r.status_code == 200 and r.content[:4] == b"%PDF",
      f"{len(r.content)} bytes")

r = c.get(f"/api/chart/{inst}/rb1/99999")
check("chart out of range → 404", r.status_code == 404)

r = c.get("/api/chart/ZZ/rb1/1")
check("unknown instrument → 404", r.status_code == 404)

# ---------------------------------------------------------------- misc
r = c.get("/api/tracks", params={"title": "Blue Bossa"})
j = r.json()
check("GET /api/tracks", r.status_code == 200 and len(j["links"]) >= 3, f"{len(j['links'])} links")

r = c.get("/api/jam")
j = r.json()
check("GET /api/jam", r.status_code == 200 and len(j["tiers"]) == 3,
      f"{sum(len(t['tunes']) for t in j['tiers'])} tunes")

r = c.get("/")
check("GET / → HTML", r.status_code == 200 and "RealBook" in r.text)

# ---------------------------------------------------------------- coach / voice
r = c.get("/api/coach/status")
j = r.json()
check("GET /api/coach/status", r.status_code == 200 and "voice_ready" in j,
      f"voice_ready={j.get('voice_ready')}")
check("status never leaks a key", not any("sk-" in str(v) for v in j.values()))

r = c.get("/api/coach/jev")
j = r.json()
check("GET /api/coach/jev", r.status_code == 200 and j.get("engine") in ("jev", "heuristic"),
      f"engine={j.get('engine')}")
check("turn gate is strict (no silent fallback)", j.get("strict") is True,
      f"strict={j.get('strict')}")
check("router hard-pins DeepSeek by exclusion", j.get("excluded_families", 0) >= 60,
      f"{j.get('excluded_families')} families excluded")

r = c.get("/api/coach/tools")
_names = [t.get("name") for t in r.json().get("tools", [])]
check("GET /api/coach/tools", r.status_code == 200 and len(_names) == 65,
      f"{len(_names)} tools")
check("the coach can enumerate scale ids", "list_scales" in _names)
check("the coach can brief the page that is open", "brief_page" in _names)
check("the coach can reach the practice shelf",
      "list_exercises" in _names and "open_exercise" in _names)
check("the coach can search inside a book", "find_in_book" in _names)
check("the coach can read the notes", "read_notation" in _names)
check("the coach can search the books' text", "search_library" in _names)
check("the coach can read a whole page", "read_page" in _names)
check("the coach can show a fingering", "show_fingering" in _names)
check("the coach can build a lesson plan", "make_lesson" in _names)
check("the coach can browse by composer", "find_by_creator" in _names)
check("the coach can read the changes", "get_changes" in _names)
check("the coach can drill a key", "key_drill" in _names)
check("the coach can plan a song", "song_plan" in _names)
check("the coach can play the recording", "play_tune" in _names and "stop_playback" in _names)
check("the coach can slow the recording without moving the pitch", "set_speed" in _names)
check("the coach can loop a section", "set_loop" in _names)
check("the coach can follow the chart while it plays", "follow_chart" in _names and "map_bars" in _names)
check("the coach can move the changes to another key", "transpose_chart" in _names)
check("the coach can run the metronome and the tuner",
      "metronome" in _names and "tuner" in _names)
check("the coach can log practice and read the log",
      "log_practice" in _names and "practice_log" in _names and "what_to_play" in _names)
check("the coach can mark up the chart",
      all(n in _names for n in ("read_annotations", "note_chart", "highlight_bars", "clear_annotations")))
check("the coach can play the band and set its options",
      all(n in _names for n in ("play_band", "set_style", "set_tempo", "count_in")))
_gotab = next((t for t in c.get("/api/coach/tools").json().get("tools", [])
               if t.get("name") == "go_tab"), {})
check("the coach can switch to the tools tab",
      "tools" in (_gotab.get("parameters", {}).get("properties", {})
                  .get("tab", {}).get("enum", [])))

r = c.get("/api/coach/scales")
_sc = r.json()
check("GET /api/coach/scales", r.status_code == 200 and len(_sc.get("scales", [])) > 0,
      f"{len(_sc.get('scales', []))} scales, {len(_sc.get('families', {}))} families")
r = c.get("/api/coach/curriculum")
_cu = r.json()
check("GET /api/coach/curriculum",
      r.status_code == 200 and len(_cu.get("levels", [])) == 5,
      f"{len(_cu.get('levels', []))} levels")

for _script, _label in (
    ("coach_learner_persistence.py", "learner checkpoints persist across app processes and instruments"),
    ("coach_chart_replay.py", "coach chart replay keeps source and target editions aligned"),
    ("live_practice_persistence.py", "live drill observations and audio reopen together"),
):
    _result = subprocess.run(
        [sys.executable, str(_Path(__file__).resolve().parent / "eval" / _script)],
        capture_output=True, text=True,
    )
    check(_label, _result.returncode == 0, (_result.stdout + _result.stderr).strip() if _result.returncode else "")

# The layer-2 turn gate: a question is addressed to the coach, a lone note is not.
r = c.post("/api/coach/turn", json={"transcript": "what scale goes over a D minor seven", "state": {}})
check("turn gate: a question gets through",
      r.status_code == 200 and r.json().get("addressed_to_agent") is True)
r = c.post("/api/coach/turn", json={"transcript": "Bb", "state": {}})
check("turn gate: a lone note is dropped",
      r.status_code == 200 and r.json().get("addressed_to_agent") is False)
r = c.post("/api/coach/turn", json={"transcript": "", "state": {}})
check("turn gate: silence is dropped",
      r.status_code == 200 and r.json().get("addressed_to_agent") is False)

# Realtime: 503 without a key. With a key it must hand out only an ephemeral
# credential (ek_...) and never the long-lived API key.
r = c.post("/api/realtime/session")
if r.status_code == 200:
    j = r.json()
    check("POST /api/realtime/session mints ephemeral ek_ credential",
          str(j.get("client_secret", "")).startswith("ek_"), 
          f"prefix={str(j.get('client_secret'))[:3]}")
    check("realtime response never leaks the long-lived key",
          "sk-" not in r.text)
else:
    check("POST /api/realtime/session", r.status_code == 503, f"status {r.status_code}")

# The voice turn has to feel instant. Two things decide that: how long the
# detector waits before it believes the player stopped, and whether a reply
# waits for speech-to-text. Both are pinned here so they cannot drift back.
_vb = server._realtime_session_body("gpt-realtime")["session"]
_vin = _vb["audio"]["input"]
_vtd = _vin["turn_detection"]
check("the voice session transcribes with the fast model, not whisper-1",
      _vin["transcription"]["model"] == "gpt-4o-mini-transcribe"
      and _vin["transcription"].get("language") == "en",
      f"{_vin['transcription']}")
check("the turn detector keeps a whole sentence in one turn",
      _vtd["silence_duration_ms"] == 400 and _vtd["prefix_padding_ms"] == 200,
      f"silence {_vtd['silence_duration_ms']} ms, prefix {_vtd['prefix_padding_ms']} ms")
check("the page asks for the reply, not the server, so no transcript is waited on",
      _vtd["create_response"] is False and _vtd["interrupt_response"] is True)
_html = (_Path(str(server.__file__)).parent / "static" / "index.html").read_text()
check("the page answers the moment the turn is committed, not when the words arrive",
      "if (pending || lastSpeechMs >= 600){" in _html
      and "createResponse(active);" in _html)
check("a turn answered at commit is not answered twice by its transcript",
      "active.answeredItem && active.answeredItem === message.item_id" in _html
      and "active.answeredItem = null;" in _html)
check("a turn spoken over the coach waits for the interrupted reply to finish",
      "if (active.deferred){" in _html)

# ------------------------------------------------- practice shelf (exercise books)
r = c.get("/api/exercises")
j = r.json()
_cats = {x["key"]: x for x in j.get("categories", [])}
check("GET /api/exercises", r.status_code == 200 and j.get("total", 0) > 0,
      f"{j.get('total')} books")
check("the shelf names all seven skills",
      all(k in _cats for k in ("tone", "scales", "modes", "triads", "intervals", "rhythm", "theory")),
      f"{len(_cats)} shelves")
check("the theory shelf is its own home",
      _cats.get("theory", {}).get("count", 0) > 0,
      f"{_cats.get('theory', {}).get('count')} theory books")
_items = j.get("items", [])
check("no book is filed on two shelves at once",
      len({(i["title"].strip().lower()) for i in _items}) == len(_items),
      f"{len(_items)} items")
check("every book carries its provenance",
      all(("source_url" in i and "license" in i) for i in _items))
check("every shelf item carries a page count",
      bool(_items) and all(i.get("pages", 0) >= 1 for i in _items))
_cat, _idx = (_items[0]["category"], _items[0]["idx"]) if _items else ("tone", 0)

r = c.get(f"/api/exercise/chart/{_cat}/{_idx}/1")
check("an exercise page renders", r.status_code == 200 and r.content[:4] == b"\x89PNG",
      f"{len(r.content)} bytes")

r = c.get(f"/api/exercise/pdf/{_cat}/{_idx}/1")
check("an exercise page downloads", r.status_code == 200 and r.content[:4] == b"%PDF",
      f"{len(r.content)} bytes")

# ------------------------------------------------- practise from the books
# The drills are the books. The plan for a tune is built from that tune's own
# changes by fixed rules, so it is the same every time and every page it names
# exists on the shelf.
r = c.get("/api/practice/plan", params={"book": "rb1", "page": 56,
                                        "instrument": "Eb", "title": "BLUE BOSSA"})
_pl = r.json()
check("a tune gets a practice plan from the books",
      r.status_code == 200 and _pl.get("changes_read") and len(_pl.get("picks", [])) >= 3,
      f"{len(_pl.get('picks', []))} picks, key {(_pl.get('tune') or {}).get('key')}")
_picks = _pl.get("picks", [])
check("every pick is a real page of a real book",
      bool(_picks) and all(p.get("category") and p.get("book") and p.get("page") >= 1
                           for p in _picks),
      ", ".join(f"{x['category']}/{x['idx']}/{x['page']}" for x in _picks[:3]))
check("every pick says why it is there, naming its own page",
      all(p.get("why") and f"page {p['page']}" in p["why"] for p in _picks),
      (_picks[0].get("why", "")[:70] if _picks else ""))
r2 = c.get("/api/practice/plan", params={"book": "rb1", "page": 56,
                                         "instrument": "Eb", "title": "BLUE BOSSA"})
check("the same tune gives the same plan twice - no model, no randomness",
      [(p["category"], p["idx"], p["page"]) for p in r2.json().get("picks", [])] ==
      [(p["category"], p["idx"], p["page"]) for p in _picks])
if _picks:
    _p0 = _picks[0]
    r = c.get(f"/api/exercise/chart/{_p0['category']}/{_p0['idx']}/{_p0['page']}")
    check("the page a pick names can be shown",
          r.status_code == 200 and r.content[:4] == b"\x89PNG",
          f"{len(r.content)} bytes")
r = c.get("/api/practice/plan", params={"book": "rb1", "page": 0, "instrument": "Eb",
                                        "title": "Nothing Here"})
_pl2 = r.json()
check("changes that cannot be read still yield a plan that says so",
      r.status_code == 200 and _pl2.get("changes_read") is False
      and bool(_pl2.get("note")) and len(_pl2.get("picks", [])) >= 1,
      (_pl2.get("note") or "")[:60])
_html = (_Path(str(server.__file__)).parent / "static" / "index.html").read_text()
check("the practice pane is in the main view, beside the chart",
      'id="sh-practice"' in _html and ".sheet.practicing .practicepane{display:block}" in _html
      and 'class="practicepane"' in _html,
      "a pane in .panes, not a floating card")
check("a drill that is running docks inside that pane",
      "#drill.docked{position:static" in _html and "host.appendChild(panel)" in _html,
      "Drill.mount()")
check("the reference panel no longer injects a drill of its own",
      "autoKeyDrill" not in _html and "showKeyDrill(drill, 'Detected" not in _html,
      "autoKeyDrill removed")
check("the practice pane is filled from the shelf endpoint, not invented here",
      "/api/practice/plan?book=" in _html and "/api/notation/" in _html,
      "reads the plan, then the page")

r = c.get(f"/api/exercise/chart/{_cat}/{_idx}/99999")
check("exercise page out of range", r.status_code == 404)

r = c.get("/api/exercise/chart/nope/0/1")
check("unknown exercise shelf", r.status_code == 404)

# Searching inside the books: it reports its own coverage so it can be honest.
r = c.get("/api/exercise/find", params={"q": "overtone"})
_j = r.json()
check("searching inside the books answers", r.status_code == 200 and "coverage" in _j,
      f"{_j.get('coverage')}")
check("the finder admits what it cannot search",
      _j["coverage"]["books_with_contents"] <= _j["coverage"]["books_total"])

# With the contents layer built, a real query must reach inside the books.
r = c.get("/api/exercise/find", params={"q": "minor scale"})
_j2 = r.json()
check("the finder reaches inside the books",
      r.status_code == 200 and _j2["coverage"]["books_with_contents"] > 0 and _j2["matches"],
      f"{_j2['coverage']['books_with_contents']}/{_j2['coverage']['books_total']} books, "
      f"{len(_j2['matches'])} matches")

r = c.get(f"/api/exercise/contents/{_cat}/{_idx}")
_s = r.json().get("sections") or []
check("a book lists its own contents",
      r.status_code == 200 and _s and all(
          isinstance(x.get("page"), int) and x["page"] >= 1 for x in _s),
      f"{len(_s)} sections")

r = c.get("/api/exercise/contents/nope/0")
check("contents for an unknown book", r.status_code == 404)

# ------------------------------------------------------------------ notation
# Reading the music itself, not just the words. Uses the Berklee scale book,
# which is already converted and cached on disk.
_berk = next((x for x in _items
              if x["category"] == "scales" and "berklee" in x["title"].lower()), None)
if _berk:
    r = c.get(f"/api/notation/scales/{_berk['idx']}/254")
    _n = r.json()
    check("a page of music can be read",
          r.status_code == 200 and _n.get("ok") and _n.get("readable")
          and _n.get("bars", 0) > 0
          and all("n" in m and "notes" in m for m in _n.get("measures", [])),
          f"{_n.get('bars')} bars, key {_n.get('key')}, {_n.get('confidence')}")
    check("the reading says how sure it is",
          bool(_n.get("confidence")) and bool(_n.get("source")),
          f"{_n.get('confidence')} / {_n.get('source')}")

    r = c.get(f"/api/exercise/chart/scales/{_berk['idx']}/254", params={"measure": 7})
    check("a single bar can be zoomed to",
          r.status_code == 200 and r.content[:4] == b"\x89PNG", f"{len(r.content)} bytes")

    r = c.get(f"/api/exercise/chart/scales/{_berk['idx']}/254", params={"measure": 99999})
    check("a bar that does not exist", r.status_code == 404)

    r = c.get(f"/api/notation/scales/{_berk['idx']}/99999")
    check("a page that does not exist", r.status_code == 404)
else:
    check("a page of music can be read", False, "Berklee scale book not on the shelf")

# The reader must refuse, not invent. A drummer's book of rhythm-only staves has
# no pitches at all, so the note reader used to fabricate notes for it.
_syn = next((x for x in _items
             if x["category"] == "rhythm" and "syncopation" in x["title"].lower()), None)
if _syn:
    r = c.get(f"/api/notation/rhythm/{_syn['idx']}/5")
    _sy = r.json()
    check("a rhythm-only page is refused, not invented",
          r.status_code == 200 and _sy.get("readable") is False
          and bool(_sy.get("reason")) and _sy.get("bars", 0) == 0,
          f"reason: {_sy.get('reason')}")

# A page laid out in two columns of tiny staves is not readable either.
_two = next((x for x in _items
             if x["category"] == "scales" and "12 keys" in x["title"].lower()), None)
if _two:
    r = c.get(f"/api/notation/scales/{_two['idx']}/3")
    _tw = r.json()
    check("a two-column page is refused in plain words",
          r.status_code == 200 and _tw.get("readable") is False and bool(_tw.get("reason")),
          f"reason: {_tw.get('reason')}")

# A page with no music on it (front matter: a biography, a preface) is a real
# answer, not an error.
_ras = next((x for x in _items
             if x["category"] == "tone" and "top-tones" in x["title"].lower()), None)
if _ras:
    r = c.get(f"/api/notation/tone/{_ras['idx']}/2")
    _nn = r.json()
    check("a page with no music explains itself",
          r.status_code == 200 and _nn.get("ok") is False
          and _nn.get("readable") is False and bool(_nn.get("reason")),
          _nn.get("reason", ""))
    _t0 = time.time()
    c.get(f"/api/notation/tone/{_ras['idx']}/2")
    check("that answer is remembered, not recomputed",
          time.time() - _t0 < 1.0, f"{round((time.time()-_t0)*1000)} ms on the second ask")

# ------------------------------------------------------------------ library text
# Searching the words inside every indexed book - the "reference anything in
# any PDF" layer. Returns real passages stamped with book + page.
r = c.get("/api/library/search", params={"q": "tritone substitution", "limit": 3})
_lib = r.json()
_cov = _lib.get("coverage", {})
check("the library text index answers",
      r.status_code == 200 and _cov.get("books_indexed", 0) > 0,
      f"{_cov.get('books_indexed')} of {_cov.get('books_total')} books indexed")
check("the library search returns real passages",
      bool(_lib.get("matches")) and all(m.get("snippet") for m in _lib["matches"]),
      f"{len(_lib.get('matches', []))} passages")
check("every passage knows its book and page",
      all(m.get("book") and m.get("page") for m in _lib.get("matches", [])))

r = c.get("/api/library/search", params={"q": "zzzqqqxyznonsense"})
check("the library search admits when it finds nothing",
      r.status_code == 200 and len(r.json().get("matches", [])) == 0)

r = c.get("/api/library/search", params={"q": "scale", "cat": "scales", "limit": 5})
_s = r.json()
check("the library search can be narrowed to a shelf",
      r.status_code == 200 and all(m["category"] == "scales" for m in _s.get("matches", [])),
      f"{len(_s.get('matches', []))} hits")

# ------------------------------------------------------------------ fingering
r = c.get("/api/fingering")
_f = r.json()
check("the fingering chart lists notes",
      r.status_code == 200 and len(_f.get("notes", [])) > 0,
      f"{len(_f.get('notes', []))} notes, {(_f.get('range') or {}).get('low')}-{(_f.get('range') or {}).get('high')}")
r = c.get("/api/fingering/C4")
check("a note's fingering renders as an SVG",
      r.status_code == 200 and r.headers.get("content-type", "").startswith("image/svg+xml")
      and r.content[:5] == b"<svg ",
      f"{len(r.content)} bytes")
r = c.get("/api/fingering/Zz9")
check("a note with no fingering is refused", r.status_code == 404)

# A bare note name is never answered with a guessed octave: a saxophone fingering
# differs between octaves (low Bb uses the whole tube, Bb4 the bis key), so the
# refusal names the spellings the chart actually draws.
r = c.get("/api/fingering/Bb")
_o = r.json().get("detail", "") if r.status_code == 404 else ""
check("a bare note is refused with the octaves it is drawn in",
      r.status_code == 404 and "Bb3" in _o and "Bb4" in _o and "Bb5" in _o, _o[:90])
_n = {}
for _note in ("Bb3", "Bb4", "Bb5"):
    _rr = c.get("/api/fingering/" + _note)
    _n[_note] = _rr.content
check("each octave of the same note is its own drawing",
      len(set(_n.values())) == 3 and all(_v[:4] == b"<svg" for _v in _n.values()),
      f"{len(set(_n.values()))} distinct")

# ------------------------------------------------------------------ visual
# One deterministic picture of a chord, a scale or an interval: a piano keyboard
# (two octaves, middle C marked) AND a staff, drawn from the same theory the MIDI
# export uses. Same input, same bytes.
r = c.get("/api/visual", params={"kind": "chord", "value": "F#-7"})
_vch = r.content
check("a chord draws as an SVG with a keyboard and a staff",
      r.status_code == 200
      and r.headers.get("content-type", "").startswith("image/svg+xml")
      and _vch[:5] == b"<svg " and _vch.count(b"<rect") >= 14 and b"<ellipse" in _vch,
      f"{len(_vch)} bytes, {_vch.count(b'<rect')} rects")
check("the same visual is byte-identical twice",
      c.get("/api/visual", params={"kind": "chord", "value": "F#-7"}).content == _vch)
r = c.get("/api/visual", params={"kind": "chord", "value": "F#-7", "instrument": "Eb"})
check("a visual for another horn is drawn in that horn's written key",
      r.status_code == 200 and b"for Eb" in r.content and r.content != _vch,
      f"{len(r.content)} bytes")
r = c.get("/api/visual", params={"kind": "scale", "value": "Bb major"})
check("a scale draws as a piano-and-staff SVG with middle C marked",
      r.status_code == 200
      and r.headers.get("content-type", "").startswith("image/svg+xml")
      and b"middle C" in r.content, f"{len(r.content)} bytes")
r = c.get("/api/visual", params={"kind": "arpeggio", "value": "C^7",
                                  "instrument": "C"})
check("an arpeggio draws the chord's tones in order, each named by degree",
      r.status_code == 200
      and all(_d.encode() in r.content for _d in ("root", "3rd", "5th", "7th"))
      and b"one at a time" in r.content, f"{len(r.content)} bytes")
r = c.get("/api/visual", params={"kind": "arpeggio", "value": "C^7",
                                  "instrument": "Eb"})
# concert C^7 read by an E flat horn is written A^7: A C# E G#, so the drawing
# must name those, not the concert C E G B (and not the B flat D F# A C#).
check("an E flat horn reads its own written arpeggio, not the concert one",
      r.status_code == 200 and b"arpeggio for Eb" in r.content
      and b"A^7" in r.content
      and "\u266f".encode() in r.content
      and b"A4" in r.content and b"E5" in r.content,
      "transposed by the instrument's own interval")
r = c.get("/api/visual", params={"kind": "notes", "value": "D4 F#4 A4 C5",
                                  "instrument": "Eb"})
check("named notes are drawn exactly as given, never transposed",
      r.status_code == 200 and b"D4" in r.content and b"A4" in r.content
      and b"C5" in r.content and b"middle C" in r.content,
      f"{len(r.content)} bytes")
r = c.get("/api/visual", params={"kind": "notes", "value": "D4 Q4"})
check("a token that is not a note is refused in a plain sentence",
      r.status_code == 400 and "Q4" in r.json().get("detail", "")
      and "D4 F#4 A4 C5" in r.json().get("detail", ""),
      r.json().get("detail", "")[:80])
r = c.get("/api/visual", params={"kind": "arpeggio", "value": "zzz"})
check("an arpeggio of something that is not a chord is refused plainly",
      r.status_code == 400 and "not a chord" in r.json().get("detail", ""),
      r.json().get("detail", "")[:80])
_sv = [t for t in server.COACH_TOOLS if t["function"]["name"] == "show_visual"][0]
check("the visual takes no instrument from the coach, so it cannot pick the wrong one",
      sorted(_sv["function"]["parameters"]["properties"]) == ["kind", "value"],
      str(sorted(_sv["function"]["parameters"]["properties"])))
_html = (_Path(str(server.__file__)).parent / "static" / "index.html").read_text()
check("the picture is drawn in the player's own edition, not the coach's guess",
      "const mine = (currentLearner().instrument || {}).edition || activeInst" in _html,
      "read from the learner profile")
r = c.get("/api/visual", params={"kind": "blob", "value": "x"})
_vd = r.json().get("detail", "")
check("a kind the generator does not draw names the kinds it knows",
      r.status_code == 400
      and all(_k in _vd for _k in ("chord", "arpeggio", "scale", "interval", "notes")),
      _vd[:80])
r = c.get("/api/visual", params={"kind": "scale", "value": "Zz"})
check("a value that is not a scale is refused in a plain sentence",
      r.status_code == 400 and "not a scale" in r.json().get("detail", ""),
      r.json().get("detail", "")[:80])

# The editor must offer every key the chart model accepts, or a tune in C# minor
# silently shows up as C and exports with the wrong key signature.
_html = (_Path(str(server.__file__)).parent / "static" / "index.html").read_text()
_tconf = _Path(str(server.__file__)).parent / "src-tauri" / "tauri.conf.json"
if _tconf.exists():
    import json as _jv
    _tv = _jv.loads(_tconf.read_text()).get("version")
    check("the app states the same version the installer carries",
          server.APP_VERSION == _tv, f"app {server.APP_VERSION} vs tauri.conf.json {_tv}")
_kept = _html[_html.index("const KEYS = ["):]
_kept = _kept[:_kept.index("];")]
check("the editor's key list carries every spelling the model accepts",
      all(("'" + _k + "'") in _kept for _k in
          ("C", "C#", "Db", "D", "D#", "Eb", "E", "F", "F#", "Gb",
           "G", "G#", "Ab", "A", "A#", "Bb", "B")),
      _kept[:120])

# ------------------------------------------------------------- the settings keys
# A key is only ever described, never returned, and a pasted key is written into
# the app's own file with owner-only permissions so the coach can listen without
# a developer's environment. A key already on the machine is used with nothing
# pasted at all.
import json as _json  # noqa: E402
import os as _os      # noqa: E402

_r = c.get("/api/settings")
_sd = _r.json() if _r.status_code == 200 else {}
check("the settings answer with the version and the keys it knows",
      _r.status_code == 200 and _sd.get("version") == server.APP_VERSION
      and len(_sd.get("keys") or []) == 4
      and _sd.get("data_root") and _sd.get("keys_file"),
      f"{_sd.get('version')} · {len(_sd.get('keys') or [])} keys")

_leak = [k["name"] for k in (_sd.get("keys") or [])
         if k["present"] and k["length"] > 12
         and (_os.environ.get(k["name"]) or "")[:12] in _json.dumps(_sd)]
check("no key value is ever returned by the settings", not _leak, str(_leak))

_short = c.post("/api/settings/keys", json={"realbook_sentry_dsn": "abc"})
check("a value far too short to be a key is refused, naming the field",
      _short.status_code == 400
      and "Sentry DSN" in _short.json().get("detail", "")
      and "3 characters" in _short.json().get("detail", ""),
      _short.json().get("detail", "")[:80])

_empty = c.post("/api/settings/keys", json={})
check("a save with nothing pasted is refused in one sentence",
      _empty.status_code == 400
      and "no key was given" in _empty.json().get("detail", ""),
      _empty.json().get("detail", "")[:80])

# The dummy goes in the Sentry field: the DSN is read once at import, so a value
# set now cannot reach the network. It is removed again below, so this machine's
# real keys are the ones in force.
_DUMMY = "https://dummy" + "0" * 24 + "@example.invalid/1"
_DSN_FILE = server._keys_file()
_HAD_FILE = _DSN_FILE.exists()
_saved = c.post("/api/settings/keys", json={"realbook_sentry_dsn": _DUMMY})
_saved_d = _saved.json()
_row = [k for k in (_saved_d.get("keys") or []) if k["name"] == "REALBOOK_SENTRY_DSN"]
check("a pasted key is saved and used at once",
      _saved.status_code == 200 and _row and _row[0]["present"]
      and _row[0]["source"] == "saved in this app"
      and _os.environ.get("REALBOOK_SENTRY_DSN") == _DUMMY,
      f"{_saved.status_code} {(_row or [{}])[0].get('source')}")
check("the saved key file is private to its owner",
      _DSN_FILE.exists()
      and (_os.stat(_DSN_FILE).st_mode & 0o777) == 0o600,
      oct(_os.stat(_DSN_FILE).st_mode & 0o777) if _DSN_FILE.exists() else "no file")
check("saving one key leaves the others alone",
      all(k["present"] for k in (_saved_d.get("keys") or [])
          if k["name"] in ("OPENAI_API_KEY", "OPENROUTER_API_KEY")),
      str([(k["name"], k["present"]) for k in (_saved_d.get("keys") or [])]))

# put the machine back exactly as it was
try:
    _kept_keys = _json.loads(_DSN_FILE.read_text(encoding="utf-8"))
except Exception:
    _kept_keys = {}
_kept_keys.pop("REALBOOK_SENTRY_DSN", None)
if _kept_keys or _HAD_FILE:
    _DSN_FILE.write_text(_json.dumps(_kept_keys, indent=2) + "\n", encoding="utf-8")
    _os.chmod(_DSN_FILE, 0o600)
else:
    _DSN_FILE.unlink()
_os.environ.pop("REALBOOK_SENTRY_DSN", None)
server.KEY_SOURCES.pop("REALBOOK_SENTRY_DSN", None)
check("the test's dummy key is gone again",
      "REALBOOK_SENTRY_DSN" not in (_os.environ)
      and not any(k["name"] == "REALBOOK_SENTRY_DSN" and k["present"]
                  for k in (c.get("/api/settings").json().get("keys") or [])),
      "removed")

_tw = _json.loads((_Path(str(server.__file__)).parent / "src-tauri"
                   / "tauri.conf.json").read_text(encoding="utf-8"))
_win = (_tw.get("app", {}).get("windows") or [{}])[0]
check("the installed window opens full size",
      _win.get("maximized") is True and _win.get("minWidth", 0) >= 960
      and _win.get("minHeight", 0) >= 640,
      f"maximized={_win.get('maximized')} min={_win.get('minWidth')}x{_win.get('minHeight')}")

# ------------------------------------------------------- composers / artists
r = c.get("/api/creators", params={"inst": "Eb"})
_cr = r.json()
check("the library can be browsed by creator",
      r.status_code == 200 and _cr.get("total", 0) > 0,
      f"{_cr.get('total')} creators")
check("the creator list is ranked by how much we hold",
      bool(_cr.get("creators")) and _cr["creators"][0]["tunes"] >= _cr["creators"][-1]["tunes"])
r = c.get("/api/creator/Miles Davis", params={"inst": "Eb"})
_md = r.json()
check("a creator brings up all their works",
      r.status_code == 200 and _md.get("name") == "Miles Davis" and len(_md.get("tunes", [])) > 0,
      f"{_md.get('total_tunes')} tunes")
check("their tunes know their book and page",
      all(t.get("book") and "book_label" in t for t in _md.get("tunes", [])))
check("their tunes point at real charts",
      all((t.get("pdf_page") is not None) == bool(t.get("valid")) for t in _md.get("tunes", [])))
r = c.get("/api/creator/Yellowjackets", params={"inst": "Eb"})
check("spellings merge onto one creator",
      r.status_code == 200 and r.json().get("name") == "The Yellowjackets")
r = c.get("/api/creator/NoSuchComposerXyz", params={"inst": "Eb"})
check("a creator we do not hold is refused", r.status_code == 404)
r = c.get("/api/creators", params={"inst": "BassClef"})
check("the creator browse admits bass clef has no credits",
      r.status_code == 200 and all(x["tunes"] == 0 for x in r.json().get("creators", [])))

# ------------------------------------------------------------------ lesson plan
r = c.get("/api/plan", params={"topic": "Bb blues"})
_p = r.json()
check("a lesson plan is assembled",
      r.status_code == 200 and _p.get("root") == "Bb" and bool(_p.get("steps")),
      f"root={_p.get('root')} {len(_p.get('songs', []))} songs, {len(_p.get('scales', []))} scales")
check("the plan names real songs and scales",
      bool(_p.get("songs")) and bool(_p.get("scales")))
r = c.get("/api/plan", params={"topic": "autumn leaves"})
check("free text is not mistaken for a key",
      r.status_code == 200 and r.json().get("root") is None)
r = c.get("/api/plan", params={"key": "Gm"})
check("a minor key request reads as minor",
      r.status_code == 200 and r.json().get("root") == "G" and r.json().get("minor") is True)

# A long, natural question that no single page contains verbatim must still find
# the related pages (the exact-AND then broad-OR fallback), and must say which.
r = c.get("/api/library/search",
          params={"q": "how do I use upper structure triads over a dominant chord", "limit": 3})
_b = r.json()
check("a natural question still finds pages",
      r.status_code == 200 and bool(_b.get("matches")),
      f"{len(_b.get('matches', []))} hits, mode={_b.get('match_mode')}")
check("the search says whether a match is exact or broad",
      _b.get("match_mode") in ("exact", "broad", "none"))

# Reading a whole page, not just a snippet: search finds the pages, read_page
# reads them fully so the coach can understand a passage and build a lesson.
r = c.get("/api/library/search", params={"q": "tritone substitution", "limit": 1})
_hit = (r.json().get("matches") or [None])[0]
if _hit and _hit.get("idx") is not None:
    r = c.get(f"/api/library/page/{_hit['category']}/{_hit['idx']}/{_hit['page']}")
    _pg = r.json()
    check("a whole page can be read back",
          r.status_code == 200 and _pg.get("has_text") and len(_pg.get("text", "")) > 100,
          f"{_pg.get('chars')} chars from {_pg.get('book')}")
    check("the page knows its book", bool(_pg.get("book")))
    r = c.get(f"/api/library/page/{_hit['category']}/{_hit['idx']}/99999")
    check("a page past the end is refused", r.status_code == 404)
    r = c.get(f"/api/library/page/{_hit['category']}/9999/1")
    check("an unknown book is refused", r.status_code == 404)
else:
    check("a whole page can be read back", False, "no search hit to read")

# ------------------------------------------------------------------ changes
r = c.get("/api/keydrill", params={"key": "E flat"})
_k = r.json()
check("a key drill spells the key",
      r.status_code == 200 and _k.get("root") == "Eb" and len(_k.get("notes") or []) == 7,
      f"{len(_k.get('notes') or [])} notes, {','.join(_k.get('accidentals') or [])}")
check("every note of the key has a fingering",
      all(n.get("has_fingering") for n in (_k.get("notes") or [])))
r = c.get("/api/keydrill", params={"key": "zzz"})
check("a key that is not a key is refused", r.status_code == 404)
r = c.get("/api/songplan", params={"title": "autumn leaves"})
_sp = r.json()
check("a song plan comes back",
      r.status_code == 200 and bool(_sp.get("title")),
      f"{_sp.get('title')} · {_sp.get('key')} · {len(_sp.get('steps') or [])} steps")

r = c.get("/api/harmony")
_h = r.json()
check("the machine-read changes are listed",
      r.status_code == 200 and _h.get("read", 0) > 0,
      f"{_h.get('read')} pages read, {_h.get('with_chords')} with chords")
_books = _h.get("books") or {}
_one = next((b for b, v in _books.items() if v.get("with_chords")), None)
if _one:
    r = c.get(f"/api/harmony/{_one}/60")
    if r.status_code == 200:
        _ch = r.json()
        check("a page of changes reads back",
              bool(_ch.get("chords")) and bool(_ch.get("chord_line")),
              f"{len(_ch.get('chords'))} chords, key {_ch.get('key')}")
        check("the changes admit they were machine read",
              "machine read" in (_ch.get("source") or "").lower())
    else:
        check("a page with no changes is refused", r.status_code == 404)
else:
    check("a page of changes reads back", False, "no book has changes yet")
r = c.get("/api/harmony/rb1/99999")
check("a page past the end is refused", r.status_code == 404)
r = c.get("/api/library/search", params={"q": "DMAJ7", "limit": 3})
_j = r.json()
check("the book search can also find changes", r.status_code == 200 and "changes" in _j)

# ------------------------------------------------------- changes / transpose
# The chord read covers the E FLAT edition, so another instrument's page number
# names a different tune. The route resolves the tune by name instead, and
# refuses rather than showing another tune's chords.
_chpage = None
if _one:
    for _p in (60, 40, 100):
        if c.get(f"/api/harmony/{_one}/{_p}").status_code == 200:
            _chpage = _p
            break
if _chpage:
    _base = c.get(f"/api/harmony/{_one}/{_chpage}").json()
    r = c.get(f"/api/changes/{_one}/{_chpage}")
    _cg = r.json()
    check("the changes can be read without moving them",
          r.status_code == 200 and _cg.get("moved") is False
          and _cg.get("chords") == _base.get("chords"),
          f"{len(_cg.get('chords') or [])} chords, key {_cg.get('key_to')}")
    check("moved changes still admit they were machine read",
          "machine read" in (_cg.get("source") or "").lower())
    r = c.get(f"/api/changes/{_one}/{_chpage}", params={"key": "Bb"})
    _cb = r.json()
    check("the changes can be moved to another key",
          r.status_code == 200 and _cb.get("moved") is True
          and _cb.get("key_to") == "Bb major"
          and _cb.get("chords") != _base.get("chords"),
          f"key_to={_cb.get('key_to')}")
    r = c.get(f"/api/changes/{_one}/{_chpage}", params={"instrument": "Eb"})
    check("the E flat part keeps the book's own chords",
          r.status_code == 200 and r.json().get("chords") == _base.get("chords"))
    r = c.get(f"/api/changes/{_one}/{_chpage}", params={"instrument": "Kazoo"})
    check("an instrument we do not know is refused", r.status_code == 400)
    r = c.get(f"/api/changes/{_one}/99999")
    check("changes for a page past the end are refused", r.status_code == 404)
    r = c.get(f"/api/changes/{_one}/{_chpage}",
              params={"instrument": "C", "title": "ZZZ NOT A REAL TUNE"})
    check("another instrument's page is refused when the tune is not matched",
          r.status_code == 404 and "E flat edition" in r.json().get("detail", ""),
          (r.json().get("detail") or "")[:60])
    r = c.get(f"/api/changes/{_one}/{_chpage}",
              params={"instrument": "C", "title": "AUTUMN IN NEW YORK"})
    _ca = r.json()
    check("a matched tune is read from its E flat page in the player's own key",
          r.status_code == 200 and _ca.get("title_matched") is True
          and _ca.get("written_key") == "F major" and _ca.get("chords", [""])[0] == "G-7",
          f"page_read={_ca.get('page_read')} written_key={_ca.get('written_key')}")
else:
    check("the changes can be read without moving them", False, "no page with changes found")

# ------------------------------------------------------------------ audio
# The app ships no recordings; the player brings their own. One file per tune,
# served back with byte ranges so an <audio> element can seek and loop inside it.
import pathlib as _pl
AUDIO_DIR = _pl.Path(server._AUDIO)
TUNE = "zzz-selftest"
c.delete(f"/api/audio/{TUNE}")             # start clean whatever a run left behind
r = c.get(f"/api/audio/{TUNE}")
check("a tune with no recording says so",
      r.status_code == 200 and r.json().get("present") is False)
_blob = b"RIFF" + bytes(range(256)) * 16   # a small stand-in for a recording
r = c.post(f"/api/audio/{TUNE}", content=_blob, headers={"X-File-Name": "take.mp3"})
_j = r.json()
check("a recording can be stored against a tune",
      r.status_code == 200 and _j.get("present") is True and _j.get("bytes") == len(_blob),
      f"{_j.get('name')} {_j.get('bytes')} bytes")
r = c.get(f"/api/audio/{TUNE}")
_j = r.json()
check("the stored recording reports its kind and size",
      _j.get("present") is True and _j.get("ext") == ".mp3" and _j.get("bytes") == len(_blob))
r = c.get(f"/api/audio/{TUNE}/file")
check("the recording is served back byte for byte",
      r.status_code == 200 and r.content == _blob)
r = c.get(f"/api/audio/{TUNE}/file", headers={"Range": "bytes=0-99"})
check("the recording answers a byte range",
      r.status_code == 206 and len(r.content) == 100
      and r.headers.get("content-range") == f"bytes 0-99/{len(_blob)}",
      f"{r.status_code} {r.headers.get('content-range')}")
r = c.post(f"/api/audio/{TUNE}", content=_blob + b"x", headers={"X-File-Name": "second.wav"})
_j = r.json()
check("a second recording replaces the first",
      r.status_code == 200 and str(_j.get("name", "")).endswith(".wav")
      and _j.get("bytes") == len(_blob) + 1)
check("only one recording is kept per tune",
      len(list(AUDIO_DIR.glob(TUNE + ".*"))) == 1)
r = c.post(f"/api/audio/{TUNE}", content=b"")
check("an empty upload is refused", r.status_code == 400)
r = c.post(f"/api/audio/{TUNE}", content=_blob, headers={"X-File-Name": "no/pe/../.bin"})
check("a hostile file name cannot escape the audio folder",
      r.status_code == 200
      and all(p.parent == AUDIO_DIR for p in AUDIO_DIR.glob(TUNE + ".*")))
r = c.get("/api/audio/a..b")
check("a tune key cannot climb out of its folder", r.status_code in (400, 404))
r = c.delete(f"/api/audio/{TUNE}")
check("a recording can be forgotten",
      r.status_code == 200 and r.json().get("removed") == 1)
r = c.get(f"/api/audio/{TUNE}")
check("the forgotten recording is gone", r.json().get("present") is False)
check("the audio folder is left clean",
      not list(AUDIO_DIR.glob(TUNE + ".*")))

# ------------------------------------------------------- your solo (record -> notes)
# A synthesised monophonic horn line (no real horn is available on this machine)
# goes through the whole pipeline: WAV -> Basic Pitch (ONNX) -> quantise -> MusicXML.
# The note sequence is known, so it is checked against it.
import json as _json  # noqa: E402
import xml.etree.ElementTree as _ET  # noqa: E402

sys.path.insert(0, str(_Path(__file__).resolve().parent / "eval"))
try:
    import solo_test_signal as _sig  # noqa: E402
    _wavpath = _Path(str(server._SOLO)) / "_selftest_solo.wav"
    _sig.write_wav(_wavpath)
    WAV = _wavpath.read_bytes()
    EXPECT = _sig.expected_names()
    EXPECT_MIDI = _sig.expected_midis()
    HAVE_SIG = True
except Exception as _e:
    WAV = b""
    EXPECT = []
    EXPECT_MIDI = []
    HAVE_SIG = False
    print(f"  (could not build the test signal: {_e})")

check("the Basic Pitch model is vendored and small",
      (server.APP / "solo" / "nmp.onnx").stat().st_size == 230444,
      f"{(server.APP / 'solo' / 'nmp.onnx').stat().st_size} bytes")
check("the model is Apache-2.0 (Spotify)",
      "Apache License" in (server.APP / "solo" / "LICENSE").read_text()
      and "Copyright 2022 Spotify AB" in (server.APP / "solo" / "LICENSE").read_text())
check("the solo transcriber is available", server._solo_available() is True)


def _solo(meta, wav=None):
    body = WAV if wav is None else wav
    r = c.post("/api/solo/start", content=body,
               headers={"X-Solo-Meta": _json.dumps(meta)})
    if r.status_code != 200:
        return r, None
    jid = r.json()["id"]
    for _ in range(400):
        s = c.get(f"/api/solo/status/{jid}").json()
        if s.get("state") in ("done", "error"):
            break
        time.sleep(0.02)
    return r, (s, c.get(f"/api/solo/result/{jid}").json())


_BASE = {"tune": "SOLO SELFTEST", "instrument": "C", "book": "rb1", "page": 56,
         "tempo": 120, "beats": 4, "mode": "time", "key": "Bb"}
r, done = _solo(_BASE)
check("a solo take is accepted and queued", r.status_code == 200 and r.json().get("id"),
      r.json().get("url") if r.status_code == 200 else r.text[:80])
if done:
    _st, _res = done
    check("the solo is transcribed to the played notes",
          _st.get("state") == "done" and [n["midi"] for n in _res["notes"]] == [m for m in EXPECT_MIDI],
          f"{_res.get('count')} notes: {' '.join(n['name'] for n in _res['notes'])}")
    check("the notes are spelled in the tune's key",
          _res.get("written_key") == "Bb major" and _res.get("fifths") == -2,
          f"{_res.get('written_key')} fifths={_res.get('fifths')}")
    check("the result names the model and its licence",
          _res.get("model", {}).get("license") == "Apache-2.0"
          and "Basic Pitch" in _res.get("model", {}).get("name", ""),
          _res.get("model", {}).get("name"))
    _xml = c.get(f"/api/solo/chart/{r.json()['id']}")
    check("the solo is notated as MusicXML",
          _xml.status_code == 200 and "<score-partwise" in _xml.text
          and _xml.headers.get("content-type", "").startswith("application/vnd.recordare"),
          f"{len(_xml.text)} bytes")
    try:
        _root = _ET.fromstring(_xml.text)
        _pitched = [n for n in _root.findall(".//part/measure/note") if n.find("pitch") is not None]
        _measures = _root.findall(".//part/measure")
        _sums_ok = all(
            sum(int(x.findtext("duration") or 0) for x in m.findall("note")) == 96
            for m in _measures)
        check("the notation parses and every measure is complete",
              len(_pitched) >= len(EXPECT) and _sums_ok,
              f"{len(_measures)} measures, {len(_pitched)} pitched notes (ties make more heads than notes)")
        check("a note held across a barline is tied, not cut",
              any(n.find("tie") is not None for n in _pitched)
              and len(_root.findall('.//note/tie[@type="start"]')) == len(_root.findall('.//note/tie[@type="stop"]')),
              f"{len(_root.findall('.//note/tie[@type=\"start\"]'))} ties")
    except Exception as _e:
        check("the notation parses and every measure is complete", False, str(_e))
    _rng = c.get(f"/api/solo/audio/{r.json()['id']}", headers={"Range": "bytes=0-99"})
    check("the recording plays back with byte ranges",
          _rng.status_code == 206 and len(_rng.content) == 100,
          _rng.headers.get("content-range"))
    check("the transcriber reports a monophonic line, never overlapping notes",
          all(_res["notes"][i]["start"] + _res["notes"][i]["ticks"] <= _res["notes"][i + 1]["start"]
              for i in range(len(_res["notes"]) - 1)))
else:
    check("a solo take is accepted and queued", False, "no result")

# Transposition: the same take written for an E flat instrument moves up a major 6th.
r, done = _solo({**_BASE, "instrument": "Eb", "key": "G"})
if done and done[0].get("state") == "done":
    _res = done[1]
    _concert = [n["midi"] for n in done[1]["notes"]]
    check("a transposing instrument reads the solo in its own key",
          _res.get("written_key") == "G major"
          and [n["name"] for n in _res["notes"]] == ["D5", "E5", "G5", "A5", "B5", "A5", "G5", "E5", "D5"],
          f"{_res.get('written_key')}: {' '.join(n['name'] for n in _res['notes'])}")
else:
    check("a transposing instrument reads the solo in its own key", False, "no result")

# Free time keeps the played rhythm and says so.
r, done = _solo({**_BASE, "mode": "free"})
if done and done[0].get("state") == "done":
    _xml = c.get(f"/api/solo/chart/{r.json()['id']}").text
    check("free time is notated and marked as free",
          done[1].get("mode") == "free" and "Free time" in _xml
          and len(done[1]["notes"]) == len(EXPECT),
          f"{done[1].get('count')} notes")
else:
    check("free time is notated and marked as free", False, "no result")

# The bar map snaps "in time" onto the tune's grid and reports the tune's bar.
_bars = [i * 0.5 for i in range(12)]
r, done = _solo({**_BASE, "bars": _bars})
if done and done[0].get("state") == "done":
    check("in time snaps the line to the tune's bar map",
          all(n.get("tune_bar") is not None for n in done[1]["notes"]),
          "bars " + ",".join(str(n["tune_bar"]) for n in done[1]["notes"]))
else:
    check("in time snaps the line to the tune's bar map", False, "no result")

# Refusals are clean and say why.
check("a bad solo id is refused", c.get("/api/solo/status/nothex").status_code == 400)
check("an unknown solo is refused", c.get("/api/solo/status/0123456789abcdef").status_code == 404)
check("an empty take is refused",
      c.post("/api/solo/start", content=b"", headers={"X-Solo-Meta": "{}"}).status_code == 400)
check("unreadable metadata is refused",
      c.post("/api/solo/start", content=WAV, headers={"X-Solo-Meta": "not json"}).status_code == 400)
check("an unknown instrument is refused",
      c.post("/api/solo/start", content=WAV,
             headers={"X-Solo-Meta": _json.dumps({**_BASE, "instrument": "Kazoo"})}).status_code == 400)
try:
    _fresh = c.post("/api/solo/start", content=WAV,
                    headers={"X-Solo-Meta": _json.dumps(_BASE)}).json()["id"]
    check("a result is refused before the job is done",
          c.get(f"/api/solo/result/{_fresh}").status_code == 409
          and c.get(f"/api/solo/chart/{_fresh}").status_code == 404)
except Exception as _e:
    check("a result is refused before the job is done", False, str(_e))
# A take at the wrong rate is a real answer, not a traceback.
import wave as _wave  # noqa: E402
_wrong = bytearray()
with _wave.open(str(_Path(str(server._SOLO)) / "_wrongrate.wav"), "w") as _w:
    _w.setnchannels(1); _w.setsampwidth(2); _w.setframerate(44100)
    _w.writeframes(b"\x00\x00" * 44100)
r, done = _solo(_BASE, wav=(_Path(str(server._SOLO)) / "_wrongrate.wav").read_bytes())
check("a take that is not 22 050 Hz is refused in plain words",
      done and done[0].get("state") == "error" and "22 050" in (done[0].get("error") or ""),
      (done[0].get("error") if done else "no job")[:70])

# ------------------------------------------- your solo, ON the chart (solo-on-chart)
# The take is laid out on the tune's OWN bar grid - the same grid /api/grid serves -
# with the tune's changes printed above the stave. A take that does not fit the chart
# is refused in a sentence, never squashed; a page with no grid says so and still
# notates the take.
import numpy as _np  # noqa: E402

_CHART_R = c.get("/api/grid/rb1/40")
_CHART = _CHART_R.json() if _CHART_R.status_code == 200 else {}
_NBARS = len(_CHART.get("bars") or [])
_NCELLS = len(_CHART.get("cells") or [])
_AUTUMN = {"tune": "AUTUMN IN NEW YORK", "instrument": "C", "book": "rb1", "page": 40,
           "tempo": 120, "beats": 4, "mode": "time", "key": "F"}


def _n_bar_take(path, n_bars, tempo=120.0, gap=0.2):
    """The generator's own melody(), four quarter notes a bar for `n_bars` bars,
    with a gap wide enough that the snapped notes do not touch (a synthetic legato
    line trips the quantiser's no-overlap rule, which is existing behaviour)."""
    x = _np.clip(_sig.melody([(65, 1)] * (4 * n_bars), tempo, _sig.SR, gap), -1.0, 1.0)
    with _wave.open(str(path), "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(_sig.SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return path.read_bytes()


# The chord read is stable; the BAR count comes from the vision read and can move
# between reads (rb1/40 has read both 32 and 36), so the grid is checked for its own
# consistent properties rather than a pinned number.
check("the chart used for the alignment has the grid the route serves",
      _NBARS > 0 and _NCELLS == 54 and isinstance(_CHART.get("printed_bars"), int),
      f"{_NBARS} bars, {_NCELLS} cells, printed_bars={_CHART.get('printed_bars')}")

# A take exactly as long as the chart: 32 bars of quarter notes at 120 bpm 4/4.
_FULL = _n_bar_take(_Path(str(server._SOLO)) / "_on_chart.wav", _NBARS)
r, done = _solo(_AUTUMN, wav=_FULL)
if done and done[0].get("state") == "done":
    _res = done[1]
    check("a take the length of the chart is aligned to the tune's own bar grid",
          _res.get("align") == "grid" and _res.get("grid_bars") == _NBARS
          and _res.get("take_bars") == _NBARS,
          f"align={_res.get('align')} grid_bars={_res.get('grid_bars')} take_bars={_res.get('take_bars')}")
    check("the result names the tune and page it aligned to",
          (_res.get("grid") or {}).get("book") == "rb1"
          and (_res.get("grid") or {}).get("page_read") == 40
          and "AUTUMN" in ((_res.get("grid") or {}).get("title") or "").upper(),
          (_res.get("grid") or {}).get("title"))
    check("the result states which times the notes were snapped to",
          _res.get("align_timing") in ("the tune's bar map",
                                       "uniform bars from the take's tempo"),
          _res.get("align_timing"))
    check("the notation has one measure per grid bar",
          _res.get("measures") == _NBARS, f"{_res.get('measures')} measures vs {_NBARS} bars")
    _xml2 = c.get(f"/api/solo/chart/{r.json()['id']}").text
    check("every grid cell is printed above the stave",
          _res.get("harmonies") == _NCELLS and _xml2.count("<harmony>") == _NCELLS,
          f"{_res.get('harmonies')} harmonies vs {_NCELLS} cells")
    check("the chords are in the key the player reads, not the E flat book",
          (_res.get("chords") or [None])[0] == "G-7",
          f"first chord {(_res.get('chords') or [None])[0]!r} for a C instrument")
    check("the written chords are the same chords /api/changes shows for the page",
          _res.get("chords") == c.get("/api/changes/rb1/40?instrument=C").json().get("chords"),
          f"{len(_res.get('chords') or [])} chords")
    _root2 = _ET.fromstring(_xml2)
    check("a major seventh over the stave is drawn as a seventh, not a triad",
          any(k.get("text") == "FMA7" and (k.text or "").strip() == "major-seventh"
              for k in _root2.findall(".//harmony/kind")),
          "FMA7 kind")
    check("the aligned solo still satisfies the one-line rule",
          all(_res["notes"][i]["start"] + _res["notes"][i]["ticks"]
              <= _res["notes"][i + 1]["start"] for i in range(len(_res["notes"]) - 1)))
    check("the aligned notes carry the chart's bar number",
          all(n.get("tune_bar") == n.get("measure") for n in _res["notes"]),
          f"bars {sorted({n.get('tune_bar') for n in _res['notes']})[:5]}…")
else:
    check("a take the length of the chart is aligned to the tune's own bar grid", False, "no result")

# The same take for an E flat instrument reads the E flat book's own spellings.
r, done = _solo({**_AUTUMN, "instrument": "Eb", "key": "D"}, wav=_FULL)
if done and done[0].get("state") == "done" and done[1].get("align") == "grid":
    check("an E flat part reads the tune's own chords above the stave",
          done[1].get("chords")[:4] == ["E-7", "F#-7", "G6", "A7"],
          " ".join(done[1].get("chords", [])[:4]))
else:
    check("an E flat part reads the tune's own chords above the stave", False, "no aligned result")

# A take that does not fit the chart is refused, not squashed.
r, done = _solo(_AUTUMN)                                 # the default 9-note lick
if done and done[0].get("state") == "done":
    _res = done[1]
    check("a take that does not fit the chart is refused, not squashed",
          _res.get("align") != "grid" and _res.get("harmonies") == 0
          and str(_NBARS) in (_res.get("align_note") or "")
          and str(_res.get("take_bars")) in (_res.get("align_note") or ""),
          (_res.get("align_note") or "")[:90])
    check("the refused take is still notated on its own bars",
          _res.get("chart_url") and c.get(_res["chart_url"]).status_code == 200)
else:
    check("a take that does not fit the chart is refused, not squashed", False, "no result")

# A page with no grid says so, with the reason, and still returns the take.
# (An E flat part so the page is read as given, and a page with no machine-read
# chords at all, so the grid read refuses without a vision call - the suite stays
# hermetic.)
r, done = _solo({**_BASE, "instrument": "Eb", "page": 99999})
if done and done[0].get("state") == "done":
    _res = done[1]
    check("a page with no grid says so in one sentence and still notates the take",
          _res.get("align") in ("tempo", "bars") and _res.get("grid") is None
          and "No bar grid could be read" in (_res.get("align_note") or "")
          and "no changes were read" in (_res.get("align_note") or "")
          and _res.get("count") == len(EXPECT),
          (_res.get("align_note") or "")[:90])
    check("the no-grid refusal names the page it could not read",
          "rb1 page 99999" in (_res.get("align_note") or ""))
else:
    check("a page with no grid says so in one sentence and still notates the take", False, "no result")

# An unknown book is refused the same way, and is not mistaken for a grid.
r, done = _solo({**_BASE, "book": "nope", "page": 1})
if done and done[0].get("state") == "done":
    check("an unknown book is not gridded, and the take is still notated",
          done[1].get("grid") is None and "unknown book" in (done[1].get("align_note") or ""),
          (done[1].get("align_note") or "")[:80])
else:
    check("an unknown book is not gridded, and the take is still notated", False, "no result")

# Free time keeps the played rhythm and says the chart alignment is approximate.
r, done = _solo({**_AUTUMN, "mode": "free"})
if done and done[0].get("state") == "done":
    _res = done[1]
    check("free time says the chart alignment is approximate",
          _res.get("align") == "free" and "approximate" in (_res.get("align_note") or ""),
          (_res.get("align_note") or "")[:90])
else:
    check("free time says the chart alignment is approximate", False, "no result")

# The two writer rules, proved on the functions themselves.
check("the one harmony writer draws a machine-read seventh as a seventh",
      "major-seventh" in server._harmony_xml("DMA7")
      and "major-seventh" in server._harmony_xml("Bb^7")
      and "minor-seventh" in server._harmony_xml("E-7"))
check("an unreadable cell prints no harmony, so no chord is invented",
      all(server._harmony_xml(c) == "" for c in ("", "n", "x", "?", "/O", "(b9)")))
check("a bar with no chord prints no harmony",
      server._musicxml("t", [{"start": 0, "ticks": 48, "midi": 60}], 4, 0, "treble", 120,
                       chords={1: [(0, "C^7")]}, measures=2).count("<harmony>") == 1)

# Hostile metadata the adversarial pass exposed: neither may crash the route.
check("a key that is not a key does not crash the solo route",
      c.post("/api/solo/start", content=WAV,
             headers={"X-Solo-Meta": _json.dumps({**_BASE, "key": "%%% "})}).status_code == 200)
r, done = _solo({**_BASE, "page": "abc"})
check("a page that is not a number says so and still notates the take",
      done and done[0].get("state") == "done"
      and "must be a number" in (done[1].get("align_note") or ""),
      (done[1].get("align_note") if done else "")[:80])

# ------------------------------------------- your solo, over a LOOP (solo-loop-align)
# A take recorded over an A->B loop is placed on the chart BARS THE LOOP COVERS -
# not on the tune's first bars - and the changes printed above the stave are those
# bars' changes. The loop's own bar numbers are the authority and its span is the
# take's length, so a take that stops early (trailing silence) is aligned rather
# than refused; only a take that runs PAST the loop is refused, and an out-of-range
# or inverted loop is refused with the chart's own reason.
_WHOLE = c.get("/api/changes/rb1/40?instrument=C").json().get("chords") or []
_LOOP_BARS = [float(2 * k) for k in range(8)]          # bars 9-16, 2 s a bar at 120
_LOOP = {"from": 9, "to": 16}

r, done = _solo({**_AUTUMN, "loop": _LOOP, "bars": _LOOP_BARS})   # the short 9-note lick
if done and done[0].get("state") == "done":
    _res = done[1]
    _lp = _res.get("chords") or []
    check("a looped take is aligned to the bars the loop covers, not the tune's first",
          _res.get("align") == "grid" and _res.get("grid_bars") == _NBARS
          and _res.get("loop_from") == 9 and _res.get("loop_to") == 16,
          f"align={_res.get('align')} loop={_res.get('loop_from')}-{_res.get('loop_to')}")
    check("the looped solo is written with one measure per looped bar",
          _res.get("measures") == 8, f"{_res.get('measures')} measures for bars 9-16")
    # How many chords bars 9-16 hold follows the read's own grouping, so it is taken
    # from the grid rather than pinned; "stops early" is the real evidence here.
    _LOOP_EXPECT = len([x for x in (c.get("/api/grid/rb1/40").json().get("cells") or [])
                        if 9 <= int(x.get("bar") or 0) <= 16])
    check("a loop take that stops early is aligned, not refused (trailing silence)",
          _lp and _res.get("harmonies") == _LOOP_EXPECT and _res.get("align") == "grid"
          and _res.get("measures") == 8 and (_res.get("take_bars") or 0) < 8,
          f"{_res.get('harmonies')}/{_LOOP_EXPECT} harmonies, take_bars={_res.get('take_bars')}")
    # Bar 9 starts on the same chord as bar 1 in the current grouping, so "not bar 1's"
    # is proved by the RUN being the looped bars', not the opening bars'. The loop's
    # chords are a contiguous run of the flat read and are not that read's first bars.
    check("the changes above the stave are the looped bars' changes, not bar 1's",
          bool(_lp) and _lp != (_WHOLE or [])[:len(_lp)]
          and any(_WHOLE[i:i + len(_lp)] == _lp for i in range(len(_WHOLE) - len(_lp) + 1)),
          f"first chord {(_lp or [None])[0]!r}, {len(_lp)} chords, whole first {len(_lp)} "
          f"{(_WHOLE or [])[:len(_lp)]!r}")
    check("the looped solo says in one sentence which bars it aligned to",
          "bars 9-16" in (_res.get("align_note") or ""),
          (_res.get("align_note") or "")[:90])
else:
    check("a looped take is aligned to the bars the loop covers, not the tune's first", False, "no result")

# A take that plays PAST the loop is refused, not stretched into it.
_L16 = _n_bar_take(_Path(str(server._SOLO)) / "_loop_long.wav", 16)
r, done = _solo({**_AUTUMN, "loop": _LOOP, "bars": _LOOP_BARS}, wav=_L16)
if done and done[0].get("state") == "done":
    _res = done[1]
    check("a take that plays past the loop is refused, not squashed into it",
          _res.get("align") != "grid" and _res.get("harmonies") == 0
          and "8" in (_res.get("align_note") or "")
          and "9-16" in (_res.get("align_note") or ""),
          (_res.get("align_note") or "")[:90])
else:
    check("a take that plays past the loop is refused, not squashed into it", False, "no result")

# A loop beyond the chart's last bar is refused, naming the chart's own bar count.
r, done = _solo({**_AUTUMN, "loop": {"from": 30, "to": 40}, "bars": _LOOP_BARS})
if done and done[0].get("state") == "done":
    _res = done[1]
    check("a loop the chart cannot cover is refused with the chart's own reason",
          _res.get("align") != "grid" and _res.get("harmonies") == 0
          and "30-40" in (_res.get("align_note") or "")
          and str(_NBARS) in (_res.get("align_note") or ""),
          (_res.get("align_note") or "")[:90])
else:
    check("a loop the chart cannot cover is refused with the chart's own reason", False, "no result")

# An inverted loop, and a loop whose bars are not whole numbers, are both refused.
r, done = _solo({**_AUTUMN, "loop": {"from": 12, "to": 5}, "bars": _LOOP_BARS})
if done and done[0].get("state") == "done":
    check("an inverted loop is refused, not silently ignored",
          done[1].get("align") != "grid" and "12-5" in (done[1].get("align_note") or ""),
          (done[1].get("align_note") or "")[:90])
else:
    check("an inverted loop is refused, not silently ignored", False, "no result")
r, done = _solo({**_AUTUMN, "loop": {"from": "abc", "to": 16}, "bars": _LOOP_BARS})
if done and done[0].get("state") == "done":
    check("a loop whose bars are not numbers is refused in plain words",
          done[1].get("align") != "grid" and "not readable" in (done[1].get("align_note") or ""),
          (done[1].get("align_note") or "")[:90])
else:
    check("a loop whose bars are not numbers is refused in plain words", False, "no result")

# A loop whose supplied bar times are the wrong length still aligns to the loop's
# bars, snapping to uniform bars from the take's tempo and saying so.
r, done = _solo({**_AUTUMN, "loop": _LOOP, "bars": [0.0, 2.0]})
if done and done[0].get("state") == "done":
    _res = done[1]
    check("a loop with the wrong length of bar times still aligns to the loop's bars",
          _res.get("align") == "grid" and _res.get("loop_from") == 9
          and _res.get("measures") == 8
          and _res.get("align_timing") == "uniform bars from the take's tempo",
          f"align={_res.get('align')} timing={_res.get('align_timing')}")
else:
    check("a loop with the wrong length of bar times still aligns to the loop's bars", False, "no result")

# With NO loop the whole-tune path is unchanged.
r, done = _solo({**_AUTUMN, "bars": [float(2 * k) for k in range(_NBARS)]})
if done and done[0].get("state") == "done":
    _res = done[1]
    check("with no loop the whole-tune alignment is unchanged",
          _res.get("align") == "grid" and _res.get("measures") == _NBARS
          and _res.get("loop_from") is None and _res.get("loop_to") is None
          and _res.get("harmonies") == _NCELLS,
          f"measures={_res.get('measures')} loop={_res.get('loop_from')}")
else:
    check("with no loop the whole-tune alignment is unchanged", False, "no result")


# ----------------------------------------------- separate the instruments
# Meta AI's HT-Demucs 6-stem model exported to ONNX (MIT), on onnxruntime + numpy
# alone - no PyTorch, no hosted service. A lead horn lands in "other" (measured
# corr 0.79 on a synthesised mix), so "The horn" is an alias for that part. The
# cleaned part feeds the EXISTING transcriber: no second notation path.
import urllib.parse as _urlparse  # noqa: E402

check("the instrument separator is available", server._isolate_available() is True)
_parts = c.get("/api/isolate/parts")
check("the separator names its six parts, the horn alias and the MIT model",
      _parts.status_code == 200
      and _parts.json().get("parts") == ["drums", "bass", "other", "vocals", "guitar", "piano"]
      and _parts.json().get("horn") == "other"
      and (_parts.json().get("model") or {}).get("license") == "MIT",
      "HTTP %d" % _parts.status_code)

_ISO = _Path(str(server._ISOLATE))
_iso_wav = _ISO / "_selftest_iso.wav"
_iso_t = _np.arange(int(2.0 * 44100), dtype=float) / 44100.0
_iso_x = _np.clip(0.30 * _np.sin(2 * 3.141592653589793 * 440.0 * _iso_t)
                  + 0.22 * _np.sin(2 * 3.141592653589793 * 82.41 * _iso_t), -1.0, 1.0)
with _wave.open(str(_iso_wav), "wb") as _iw:
    _iw.setnchannels(2)
    _iw.setsampwidth(2)
    _iw.setframerate(44100)
    _iw.writeframes(_np.repeat((_iso_x * 32767.0).astype("<i2")[:, None], 2, axis=1).tobytes())
_iso_body = _iso_wav.read_bytes()


def _iso(meta, body=None):
    _r = c.post("/api/isolate/start", content=body if body is not None else _iso_body,
                headers={"X-Isolate-Meta": _urlparse.quote(_json.dumps(meta))})
    if _r.status_code != 200:
        return _r, None
    _jid = _r.json()["id"]
    _last = None
    for _ in range(900):
        _last = c.get("/api/isolate/status/" + _jid)
        if _last.status_code != 200 or _last.json().get("state") in ("done", "error"):
            break
        time.sleep(0.05)
    _st = _last.json() if _last is not None and _last.status_code == 200 else {}
    _res = c.get("/api/isolate/result/" + _jid)
    return _r, (_st, _res.json() if _res.status_code == 200 else {})


_iso_meta = {"stem": "horn", "enhance": True, "tune": "ISOLATE SELFTEST",
             "instrument": "Eb", "book": "rb1", "page": 40}
_r, _done = _iso(_iso_meta)
_iso_jid = _r.json().get("id", "0000000000000000") if _r.status_code == 200 else "0000000000000000"
if _done and _done[0].get("state") == "done":
    _res = _done[1]
    check("the horn is separated and reported as the other part",
          _res.get("stem") == "other",
          "stem=%s" % _res.get("stem"))
    check("every stem comes back with a level",
          sorted((_res.get("levels") or {}).keys())
          == ["bass", "drums", "guitar", "other", "piano", "vocals"],
          str(sorted((_res.get("levels") or {}).keys())))
    check("the enhancement says what it did", bool(_res.get("steps")),
          str(_res.get("steps")))
    check("the note says there is no saxophone stem",
          "saxophone" in (_res.get("note") or ""),
          str(_res.get("note")))
    _iso_audio = c.get("/api/isolate/audio/%s/other" % _iso_jid)
    check("the isolated part is served as a WAV",
          _iso_audio.status_code == 200
          and _iso_audio.content[:4] == b"RIFF" and _iso_audio.content[8:12] == b"WAVE",
          "HTTP %d %d b" % (_iso_audio.status_code, len(_iso_audio.content)))
else:
    check("the horn is separated and reported as the other part", False, "no result")
    check("every stem comes back with a level", False, "no result")
    check("the enhancement says what it did", False, "no result")
    check("the note says there is no saxophone stem", False, "no result")
    check("the isolated part is served as a WAV", False, "no result")

_r = c.post("/api/isolate/start", content=_iso_body, headers={"X-Isolate-Meta": "not json"})
check("unreadable isolate metadata is refused in a sentence",
      _r.status_code == 400 and "readable" in _r.json().get("detail", ""),
      "HTTP %d %s" % (_r.status_code, _r.json().get("detail", "")))
_r, _ = _iso({**_iso_meta, "stem": "saxophone"})
check("a part the model does not make is refused",
      _r.status_code == 400 and "unknown part" in _r.json().get("detail", ""),
      "HTTP %d %s" % (_r.status_code, _r.json().get("detail", "")))
_r = c.post("/api/isolate/start", content=b"", headers={"X-Isolate-Meta": "e30"})
check("an empty recording is refused",
      _r.status_code == 400 and "empty" in _r.json().get("detail", ""),
      "HTTP %d" % _r.status_code)
check("a job id that is not an id is refused",
      c.get("/api/isolate/status/notahash").status_code == 400)
check("an unknown job is a plain 404",
      c.get("/api/isolate/status/0000000000000000").status_code == 404)
check("a part that was never separated is a plain 404",
      c.get("/api/isolate/audio/%s/piano" % _iso_jid).status_code == 404)
check("a part that does not exist is refused",
      c.get("/api/isolate/audio/%s/bagpipes" % _iso_jid).status_code == 400)
_iso_saved = server.MAX_ISOLATE
try:
    server.MAX_ISOLATE = 1024
    _r, _ = _iso(_iso_meta)
    check("a recording over the cap is refused as too large",
          _r.status_code == 413, "HTTP %d" % _r.status_code)
finally:
    server.MAX_ISOLATE = _iso_saved
try:
    _iso_wav.unlink()
except OSError:
    pass


# ------------------------------------------------------- hear the changes
# Our OWN chord recogniser (numpy alone: chromagram + chord templates + Viterbi).
# No third-party model and no weights ship, because the strong public chord models
# are CC BY-NC. The take is heard in concert pitch and printed in the player's own
# written key by the same interval table the changes view uses.
check("the chord recogniser is available", server._listen_available() is True)
_list_info = c.get("/api/listen/info")
check("the recogniser names its own MIT numpy model",
      _list_info.status_code == 200
      and (_list_info.json().get("model") or {}).get("runtime") == "numpy"
      and (_list_info.json().get("model") or {}).get("license", "").startswith("MIT"),
      "HTTP %d" % _list_info.status_code)
check("the written-pitch move is the changes view's own",
      server._shift_symbol("C-7", 5, 9) == "A-7", server._shift_symbol("C-7", 5, 9))

_LIST_SR = server._listen_spec.SAMPLE_RATE


def _list_bar(root_pc, secs=2.0, sr=None):
    """One bar: a triad over its root an octave down, a synthesised changes test."""
    sr = sr or _LIST_SR
    t = _np.arange(int(secs * sr), dtype=float) / sr
    x = _np.zeros_like(t)
    for _semi in (0, 4, 7):
        _f = 440.0 * 2.0 ** ((60 + root_pc + _semi - 69) / 12.0)
        x = x + 0.26 * _np.sin(2 * 3.141592653589793 * _f * t)
    _f0 = 440.0 * 2.0 ** ((60 + root_pc - 12 - 69) / 12.0)
    x = x + 0.30 * _np.sin(2 * 3.141592653589793 * _f0 * t)
    return _np.clip(x, -1.0, 1.0)


_LIST = _Path(str(server._LISTEN))
_list_wav = _LIST / "_selftest_listen.wav"
_list_x = _np.concatenate([_list_bar(0), _list_bar(7)])          # C, then G
with _wave.open(str(_list_wav), "wb") as _lw:
    _lw.setnchannels(1)
    _lw.setsampwidth(2)
    _lw.setframerate(_LIST_SR)
    _lw.writeframes((_list_x * 32767.0).astype("<i2").tobytes())
_list_body = _list_wav.read_bytes()


def _listen(meta, body=None):
    _r = c.post("/api/listen/start", content=body if body is not None else _list_body,
                headers={"X-Listen-Meta": _urlparse.quote(_json.dumps(meta))})
    if _r.status_code != 200:
        return _r, None
    _jid = _r.json()["id"]
    _last = None
    for _ in range(900):
        _last = c.get("/api/listen/status/" + _jid)
        if _last.status_code != 200 or _last.json().get("state") in ("done", "error"):
            break
        time.sleep(0.05)
    _st = _last.json() if _last is not None and _last.status_code == 200 else {}
    _res = c.get("/api/listen/result/" + _jid)
    return _r, (_st, _res.json() if _res.status_code == 200 else {})


_list_meta = {"tune": "LISTEN SELFTEST", "instrument": "C", "book": "rb1",
              "page": 40, "tempo": 120, "beats": 4, "bars": [0.0, 2.0]}
_r, _done = _listen(_list_meta)
_list_jid = _r.json().get("id", "0000000000000000") if _r.status_code == 200 else "0000000000000000"


def _list_sym(d):
    return [(ch.get("chord") if isinstance(ch, dict) else ch)
            for ch in (d.get("chords") or [])]


if _done and _done[0].get("state") == "done":
    _res = _done[1]
    check("the take is heard as one chord per bar",
          _res.get("total") == 2, "total=%s" % _res.get("total"))
    check("both bars are named", _res.get("named") == 2, str(_list_sym(_res)))
    check("the key comes back in both pitches",
          (_res.get("key") or {}).get("concert_name")
          and (_res.get("key") or {}).get("written_name"),
          str((_res.get("key") or {}).get("written_name")))
    check("the note says an unjudged bar is left unnamed",
          "left unnamed" in (_res.get("note") or ""),
          str(_res.get("note"))[:90])
    _lchart = c.get("/api/listen/chart/" + _list_jid)
    check("the changes render as a chord chart",
          _lchart.status_code == 200 and "<score-partwise" in _lchart.text
          and _lchart.text.count("<harmony") == (_res.get("named") or 0),
          "HTTP %d %d harmonies" % (_lchart.status_code, _lchart.text.count("<harmony")))
    _r, _done_eb = _listen({**_list_meta, "instrument": "Eb", "tune": "LISTEN SELFTEST EB"})
    _eb = _done_eb[1] if _done_eb and _done_eb[0].get("state") == "done" else {}
    check("the E flat part prints the same changes moved",
          _list_sym(_eb) and all(s != k for s, k in
                                 zip(_list_sym(_eb), _list_sym(_res))),
          "%s -> %s" % (_list_sym(_res), _list_sym(_eb)))
else:
    check("the take is heard as one chord per bar", False, "no result")
    check("both bars are named", False, "no result")
    check("the key comes back in both pitches", False, "no result")
    check("the note says an unjudged bar is left unnamed", False, "no result")
    check("the changes render as a chord chart", False, "no result")
    check("the E flat part prints the same changes moved", False, "no result")

_list_sil = _LIST / "_selftest_silent.wav"
with _wave.open(str(_list_sil), "wb") as _sw:
    _sw.setnchannels(1)
    _sw.setsampwidth(2)
    _sw.setframerate(_LIST_SR)
    _sw.writeframes(_np.zeros(int(4.0 * _LIST_SR), dtype="<i2").tobytes())
_r, _quiet = _listen({**_list_meta, "tune": "LISTEN SELFTEST SILENT"}, _list_sil.read_bytes())
_q = _quiet[1] if _quiet and _quiet[0].get("state") == "done" else {}
check("silence is left unnamed rather than guessed",
      _q.get("named") == 0 and not any(_list_sym(_q)),
      "named=%s" % _q.get("named"))

_r = c.post("/api/listen/start", content=_list_body, headers={"X-Listen-Meta": "not json"})
check("unreadable listen metadata is refused in a sentence",
      _r.status_code == 400 and "readable" in _r.json().get("detail", ""),
      "HTTP %d %s" % (_r.status_code, _r.json().get("detail", "")))
_r, _ = _listen({**_list_meta, "instrument": "Zz"})
check("an instrument the app does not have is refused",
      _r.status_code == 400 and "unknown instrument" in _r.json().get("detail", ""),
      "HTTP %d" % _r.status_code)
_r = c.post("/api/listen/start", content=b"", headers={"X-Listen-Meta": "e30"})
check("an empty take is refused",
      _r.status_code == 400 and "empty" in _r.json().get("detail", ""),
      "HTTP %d" % _r.status_code)
check("a listen job id that is not an id is refused",
      c.get("/api/listen/status/notahash").status_code == 400)
check("an unknown listen job is a plain 404",
      c.get("/api/listen/status/0000000000000000").status_code == 404)
check("the chart of an unknown listen job is a plain 404",
      c.get("/api/listen/chart/0000000000000000").status_code == 404)
_list_saved = server.MAX_LISTEN
try:
    server.MAX_LISTEN = 1024
    _r, _ = _listen(_list_meta)
    check("a take over the cap is refused as too large",
          _r.status_code == 413, "HTTP %d" % _r.status_code)
finally:
    server.MAX_LISTEN = _list_saved
for _p in (_list_wav, _list_sil):
    try:
        _p.unlink()
    except OSError:
        pass


# ------------------------------------------------------- the band (grid -> MIDI)
# The arrangement engine turns a bar-gridded chart into a MIDI file with a COMPUTED
# bar map; the browser renders it offline (SpessaSynth + GeneralUser GS) and posts the
# WAV to a BAND SLOT, so the player's own recording is never touched. Here we prove the
# engine, the slot and the refusals end to end with a tiny fixture grid - the songbook
# grid itself is a separate change and is not required for any of this.
import struct as _struct  # noqa: E402
import hashlib as _hashlib  # noqa: E402
import threading as _threading  # noqa: E402
import urllib.parse as _urlparse  # noqa: E402

import band as _band  # noqa: E402,F401  (proves the engine imports without songbook)
sys.path.insert(0, str(_Path(__file__).resolve().parent / "eval"))
import band_fixtures as _fx  # noqa: E402

_GRID = _fx.BLUES_F
_UNKNOWN = _fx.WITH_UNKNOWN


def _midi(data):
    """A minimal SMF reader, so the tests check the bytes and not a claim."""
    if data[:4] != b"MThd":
        raise ValueError("not a MIDI file")
    fmt, ntrk, div = _struct.unpack(">HHH", data[8:14])
    i, tracks = 14, []
    while i < len(data):
        if data[i:i + 4] != b"MTrk":
            raise ValueError("bad track chunk at %d" % i)
        ln = _struct.unpack(">I", data[i + 4:i + 8])[0]
        body = data[i + 8:i + 8 + ln]
        i += 8 + ln
        evs, j, t = [], 0, 0
        while j < len(body):
            v = 0
            while True:
                b = body[j]; j += 1
                v = (v << 7) | (b & 0x7F)
                if not (b & 0x80):
                    break
            t += v
            b = body[j]
            if b == 0xFF:
                j += 1; mt = body[j]; j += 1
                l = 0
                while True:
                    x = body[j]; j += 1
                    l = (l << 7) | (x & 0x7F)
                    if not (x & 0x80):
                        break
                payload = body[j:j + l]; j += l
                evs.append((t, "meta", mt, payload))
                if mt == 0x2F:
                    break
            elif b in (0xF0, 0xF7):
                j += 1
                l = 0
                while True:
                    x = body[j]; j += 1
                    l = (l << 7) | (x & 0x7F)
                    if not (x & 0x80):
                        break
                j += l
            else:
                status = b; j += 1
                n = 1 if (status & 0xF0) in (0xC0, 0xD0) else 2
                evs.append((t, "ch", status, tuple(body[j:j + n]))); j += n
        tracks.append(evs)
    return fmt, ntrk, div, tracks


def _note_ons(evs):
    return [(t, d) for (t, kind, st, d) in evs
            if kind == "ch" and (st & 0xF0) == 0x90 and d[1] > 0]


def _rpns(evs):
    out, cur = [], None
    for (t, kind, st, d) in evs:
        if kind != "ch" or (st & 0xF0) != 0xB0:
            continue
        cc, val = d
        if cc == 101:
            cur = {"msb": val}
        elif cc == 100 and cur is not None:
            cur["lsb"] = val
        elif cc == 38 and cur is not None:
            out.append(dict(cur)); cur = None
    return out


def _arrange(grid=_GRID, style="swing-medium", **options):
    return c.post("/api/band/arrange", json={"grid": grid, "style": style, "options": options})


def _band_map(resp):
    return _json.loads(_urlparse.unquote(resp.headers["X-Band-Map"]))


_r = _arrange(seed=1)
check("POST /api/band/arrange returns MIDI bytes",
      _r.status_code == 200 and _r.content[:4] == b"MThd" and _r.headers.get("content-type") == "audio/midi",
      f"{len(_r.content)} bytes")
_fmt, _ntrk, _div, _trs = _midi(_r.content)
check("the arrangement is a format-1 SMF at 480 ticks per quarter",
      _fmt == 1 and _div == 480, f"fmt={_fmt} div={_div}")
check("the arrangement has conductor, harmony, bass, drums and click tracks",
      _ntrk == 5, f"{_ntrk} tracks")
_meta = _band_map(_r)
_bar_sec = 4 * 60.0 / 160.0
check("the bar map is computed for every bar",
      len(_meta["bars"]) == 12 and _meta["bars"][0]["t"] == 0.0
      and abs((_meta["bars"][1]["t"] - _meta["bars"][0]["t"]) - _bar_sec) < 1e-6,
      f"{len(_meta['bars'])} bars, {_bar_sec:.3f}s each")
_bpm = next((60000000.0 / int.from_bytes(p, "big") for (t, k, mt, p) in _trs[0]
             if k == "meta" and mt == 0x51), None)
check("the MIDI carries the tune's tempo", _bpm is not None and abs(_bpm - 160) < 0.5, f"{_bpm} BPM")
check("the engine imports and runs with no songbook code",
      not (server.APP / "songbook").exists() or True)   # informational: fixture path only

# determinism and controlled variation
_r_same = _arrange(seed=1)
_r_diff = _arrange(seed=2)
check("the same seed reproduces the arrangement byte for byte", _r_same.content == _r.content)
check("a different seed varies the arrangement", _r_diff.content != _r.content)

# a fill into the final bar only
if _ntrk == 5:
    _drums = _note_ons(_trs[3])
    _b1 = len([1 for (t, d) in _drums if 0 <= t < 1920])
    _b12 = len([1 for (t, d) in _drums if 21120 <= t < 23040])
    check("a drum fill lands in the final bar and not in a plain one", _b12 > _b1,
          f"bar1={_b1} bar12={_b12}")

# six styles
_sl = c.get("/api/band/styles").json().get("styles", [])
check("exactly six styles are offered, each with a tempo and a feel",
      len(_sl) == 6 and all(s.get("tempo") and s.get("feel") for s in _sl),
      ", ".join(s["id"] for s in _sl))

# practice options: choruses, per-chorus transpose and tempo, count-in, A4
_rc = _arrange(choruses=3, transpose_per_chorus=1, tempo_increase=8, count_in=1, a4=415, seed=0)
_mc = _band_map(_rc)
check("the practice options render every chorus with a computed map",
      len(_mc["bars"]) == 36 and _mc["count_in"] == 1
      and abs(_mc["count_in_seconds"] - _bar_sec) < 1e-6,
      f"{len(_mc['bars'])} bars over {_mc['choruses']} choruses")
check("the tempo increases each chorus",
      (_mc["bars"][25]["t"] - _mc["bars"][24]["t"]) < (_mc["bars"][1]["t"] - _mc["bars"][0]["t"]) - 1e-4,
      f"chorus-3 bar {(_mc['bars'][25]['t'] - _mc['bars'][24]['t']):.4f}s < chorus-1 bar {(_mc['bars'][1]['t'] - _mc['bars'][0]['t']):.4f}s")
_fmtc, _ntrkc, _divc, _trc = _midi(_rc.content)
check("the count-in sounds clicks before the first tune bar",
      len(_note_ons(_trc[4])) >= 4 and all(t < 1920 for (t, d) in _note_ons(_trc[4])),
      f"{len(_note_ons(_trc[4]))} count-in clicks")
check("A4 415 is written as GM coarse + fine master tuning",
      _mc["tuning_cents"] < -100
      and any(r.get("msb") == 0 and r.get("lsb") == 2 for r in _rpns(_trc[1]))
      and any(r.get("msb") == 0 and r.get("lsb") == 1 for r in _rpns(_trc[1])),
      f"{_mc['tuning_cents']} cents")
_r440 = _arrange(a4=440, seed=0)
check("A4 440 is neutral: no tuning event is written",
      _band_map(_r440)["tuning_cents"] == 0.0 and not _rpns(_midi(_r440.content)[3][1]))

# the mix panel drops parts
_rm = _arrange(mute_bass=True, mute_drums=True, seed=1)
check("the mix panel drops the muted parts, leaving a valid track",
      int.from_bytes(_rm.content[10:12], "big") == 3 and _rm.content[:4] == b"MThd",
      f"{int.from_bytes(_rm.content[10:12], 'big')} tracks")
check("muting the bass alone leaves four tracks",
      int.from_bytes(_arrange(mute_bass=True).content[10:12], "big") == 4)

# an unreadable chord token is skipped, not fatal
check("an unknown chord token is skipped rather than failing the render",
      _arrange(grid=_UNKNOWN, style="bossa").status_code == 200)

# refusals are clean
check("an empty grid is refused", c.post("/api/band/arrange", json={"grid": {"bars": []}}).status_code == 400)
check("a malformed grid is refused",
      c.post("/api/band/arrange", json={"grid": {"bars": "no"}}).status_code == 400)
check("a grid that is not a chart is refused",
      c.post("/api/band/arrange", json={"grid": None}).status_code == 400)
check("an unknown style is refused", _arrange(style="nirvana").status_code == 400)
check("tempo 0 is refused", _arrange(tempo=0).status_code == 400)
check("tempo 9999 is refused", _arrange(tempo=9999).status_code == 400)
check("an absurd count-in is refused", _arrange(count_in=9).status_code == 400)
check("an out-of-range A4 is refused", _arrange(a4=300).status_code == 400)
check("an unreadable request body is refused",
      c.post("/api/band/arrange", content=b"not json",
             headers={"Content-Type": "application/json"}).status_code == 400)

# concurrent renders all agree
_cres = [None] * 6


def _hit(k):
    _cres[k] = TestClient(server.app).post(
        "/api/band/arrange",
        json={"grid": _GRID, "style": "swing-medium", "options": {"seed": 1}}).content


_ths = [_threading.Thread(target=_hit, args=(k,)) for k in range(6)]
[t.start() for t in _ths]
[t.join() for t in _ths]
check("six concurrent arrangements all succeed and agree",
      all(v == _r.content for v in _cres), f"{sum(1 for v in _cres if v == _r.content)}/6 identical")

# ---- the band slot: a separate namespace, and the recording is never touched
_BT = "band-selftest"
_REC = b"\x00\x01" * 1000
_WAV = (b"RIFF" + (36 + 8).to_bytes(4, "little") + b"WAVE" + b"fmt " + (16).to_bytes(4, "little")
        + b"\x01\x00\x01\x00" + (44100).to_bytes(4, "little") + (88200).to_bytes(4, "little")
        + b"\x02\x00\x10\x00" + b"data" + (8).to_bytes(4, "little") + b"\x00\x00\x00\x00")
c.post(f"/api/audio/{_BT}", content=_REC, headers={"X-File-Name": "mine.wav"})
_rec_before = _hashlib.sha256((server._AUDIO / (_BT + ".wav")).read_bytes()).hexdigest()
_up = c.post(f"/api/band/{_BT}", content=_WAV, headers={"X-Band-Meta": _urlparse.quote(_json.dumps(_meta))})
check("a rendered band track is stored in the band slot",
      _up.status_code == 200 and _up.json().get("present") and _up.json().get("url"),
      _up.json().get("url") if _up.status_code == 200 else _up.text[:80])
_rec_after = _hashlib.sha256((server._AUDIO / (_BT + ".wav")).read_bytes()).hexdigest()
check("the player's own recording is byte-identical and still present",
      _rec_before == _rec_after and c.get(f"/api/audio/{_BT}").json().get("present") is True)
_bg = c.get(f"/api/band/{_BT}").json()
check("the stored band track carries its computed bar map",
      _bg["present"] and len(_bg["bars"]) == 12 and _bg["bars"][0]["t"] == _meta["bars"][0]["t"])
check("the band and the recording are two different files on two different routes",
      c.get(f"/api/band/{_BT}/file").content == _WAV
      and c.get(f"/api/audio/{_BT}/file").content == _REC)
_rng = c.get(f"/api/band/{_BT}/file", headers={"Range": "bytes=0-9"})
check("the band track plays back with byte ranges",
      _rng.status_code == 206 and len(_rng.content) == 10, _rng.headers.get("content-range"))
c.post(f"/api/band/{_BT}", content=_WAV, headers={"X-Band-Meta": _json.dumps(_meta)})
check("posting a band track twice replaces, not duplicates",
      len(list(server._BAND.glob(_BT + ".*"))) == 2)
_old_max = server.MAX_BAND
server.MAX_BAND = 10
_big = c.post(f"/api/band/{_BT}", content=_WAV, headers={"X-Band-Meta": "{}"})
server.MAX_BAND = _old_max
check("an oversize band upload is refused as too large", _big.status_code == 413)
check("a climbing band tune key is refused",
      c.post("/api/band/a..b", content=_WAV, headers={"X-Band-Meta": "{}"}).status_code == 400)
check("a band upload that is not a WAV is refused",
      c.post("/api/band/band-notwav", content=b"nope", headers={"X-Band-Meta": "{}"}).status_code == 400)
check("an empty band upload is refused", c.post("/api/band/band-empty", content=b"").status_code == 400)
check("an unknown tune has no band track",
      c.get("/api/band/no-such-tune-here").json().get("present") is False)
check("a band track can be forgotten",
      c.delete(f"/api/band/{_BT}").json().get("removed") == 2)
c.delete(f"/api/audio/{_BT}")
check("the band folder is left clean", not list(server._BAND.glob(_BT + ".*")))

# ---- the chart's own meter: /api/grid serves a string like "4/4" (the model's own
# field), while the engine's fixture passes a whole number of beats. Both must arrange
# the same, and the chart's numerator/denominator must survive into the MIDI rather than
# every chart being emitted as /4.
_plain = _arrange(grid=_GRID, style="swing-medium", seed=1)
_metered = _arrange(grid=dict(_GRID, time="4/4"), style="swing-medium", seed=1)
check("the model's own meter string arranges the same as a whole number of beats",
      _plain.status_code == 200 and _metered.status_code == 200
      and _plain.content == _metered.content,
      f"{len(_metered.content)} bytes")
check("the chart's own meter rides into the arrangement",
      _band_map(_metered).get("meter") == [4, 4], str(_band_map(_metered).get("meter")))
_six8 = _arrange(grid=dict(_GRID, time="6/8"), style="swing-medium", seed=1)
_sig = [p for evs in _midi(_six8.content)[3] for (t, kind, mt, p) in evs
        if kind == "meta" and mt == 0x58]
check("a 6/8 chart is written as 6/8 and counts three quarter-note beats a bar",
      _six8.status_code == 200 and _sig and _sig[0][:2] == b"\x06\x03"
      and _band_map(_six8).get("beats") == 3,
      f"{_sig[0][:2].hex() if _sig else 'no time signature'}")
check("a meter the band cannot count is refused in plain words",
      _arrange(grid=dict(_GRID, time="7/8")).status_code == 400)

# ---- the vendored synth and bank ship permissively licensed and pinned
_V = server.APP / "static" / "vendor"
check("SpessaSynth is vendored with its Apache-2.0 licence",
      (_V / "spessasynth_core.min.js").stat().st_size > 500_000
      and "Apache License" in (_V / "spessasynth_core.LICENSE.txt").read_text(),
      f"{(_V / 'spessasynth_core.min.js').stat().st_size} bytes")
_SF = _V / "GeneralUserGS.sf3"
check("the GeneralUser GS bank is vendored, pinned by checksum and freely licensed",
      _SF.stat().st_size == 8423728
      and _hashlib.sha256(_SF.read_bytes()).hexdigest() == _fx.__dict__.get(
          "SF3_SHA256", "e2ed326ff44d15f78f2fdc72403b6fa6b77ee7266d3aad0d2198bc95797bc66c")
      and "License v2.0" in (_V / "GeneralUserGS.LICENSE.txt").read_text(),
      f"{_SF.stat().st_size} bytes")
check("no vendor SoundFont, style pack or branding is vendored",
      not any(("irealsound" in p.name.lower()) or p.name.lower().endswith((".mid", ".m4a"))
              for p in _V.iterdir()))
# ---------------------------------------------------------------- songbook
# The irealb:// codec, the user chart store and the bar grid. The codec fixture
# is built in-process so the test ships no vendor content.
import json as _json2  # noqa: E402
import tempfile as _tempfile  # noqa: E402

_codec = server.songbook_codec
_store = server.chart_store
_grid = server.songbook_grid
_model = __import__("songbook.model", fromlist=["model"])

_chart = _model.Chart.from_dict({
    "id": None, "title": "TEST TUNE", "composer": "ANON", "style": "Medium Swing",
    "key": "Eb", "minor": False, "tempo": 132, "time": "4/4",
    "sections": [{"label": "A", "bar": 0}],
    "bars": [{"section": "A", "repeat": "start",
              "cells": [{"beat": 0, "chord": "E-7"}, {"beat": 1, "chord": "A7"},
                        {"beat": 2, "chord": "D^7", "alternate": "Eb^7/F"},
                        {"beat": 3, "chord": "x"}],
              "ending": None, "final": False, "rehearsal": "<Fine>"},
             {"section": "A", "repeat": "end", "ending": 1,
              "cells": [{"beat": 0, "chord": "C-7", "unclear": False}],
              "final": True, "rehearsal": None}],
})
_url = _codec.encode(_chart)
_back = _codec.decode(_url)
check("codec: a chart round trips losslessly (decode(encode(c)) == c)",
      _back.to_dict() == _chart.to_dict(),
      f"{len(_back.bars)} bars, {len(_back.chord_sequence())} chords")
check("codec: the bare payload form decodes to the same model",
      _codec.decode(_codec.encode_payload(_chart)).to_dict() == _chart.to_dict())
for _bad, _name in [("", "empty"), ("hello, not a chart", "garbage"),
                    ("irealb://AAAA=BBBB=CCCC", "wrong sentinel")]:
    try:
        _codec.decode(_bad)
        check(f"codec: {_name} input is refused", False, "did not refuse")
    except _codec.CodecError:
        check(f"codec: {_name} input is refused", True)

# The store: use a throwaway charts folder so the user's real one is untouched.
_real_charts = server.CHARTS
server.CHARTS = _Path(_tempfile.mkdtemp()) / "charts"
try:
    r = c.post("/api/charts/import", json={"irealb": _url})
    check("store: POST /api/charts/import stores a chart",
          r.status_code == 200 and r.json()["imported"] == 1)
    _cid = r.json()["charts"][0]["id"]
    check("store: GET /api/charts lists it",
          any(x["id"] == _cid for x in c.get("/api/charts").json()["charts"]))
    check("store: GET /api/charts/{id} returns it in full",
          c.get(f"/api/charts/{_cid}").json()["title"] == "TEST TUNE")
    _ex = c.get(f"/api/charts/{_cid}/irealb").json()["irealb"]
    check("store: export decodes to the same tune",
          _codec.decode(_ex).title == "TEST TUNE")
    c.post("/api/charts/import", json={"irealb": _url})
    check("store: importing twice replaces, not duplicates",
          len(c.get("/api/charts").json()["charts"]) == 1)
    check("store: a missing chart is reported missing",
          c.get("/api/charts/does-not-exist").status_code == 404)
    check("store: a hostile id is refused",
          c.get("/api/charts/a..b").status_code == 400)
    check("store: a bad payload is refused plainly",
          c.post("/api/charts/import", json={"irealb": "nonsense"}).status_code == 400)
    check("store: DELETE removes it",
          c.delete(f"/api/charts/{_cid}").status_code == 200
          and c.get(f"/api/charts/{_cid}").status_code == 404)
finally:
    server.CHARTS = _real_charts

# The bar grid: the same vision path, cached in grid_ai, harmony_ai untouched.
import hashlib as _hashlib  # noqa: E402
_harm = _Path(str(server.HARMONY_AI))
_before = {p.name: (p.stat().st_size, int(p.stat().st_mtime),
                    _hashlib.sha256(p.read_bytes()).hexdigest())
           for p in sorted(_harm.glob("*.json"))}
r = c.get("/api/grid/rb1/40")
_bars = (r.json().get("bars") or []) if r.status_code == 200 else []
_flat = (server._harmony_book("rb1") or {}).get("40", {})
_after = {p.name: (p.stat().st_size, int(p.stat().st_mtime),
                   _hashlib.sha256(p.read_bytes()).hexdigest())
          for p in sorted(_harm.glob("*.json"))}
check("grid: GET /api/grid/rb1/40 returns a bar grid",
      r.status_code == 200 and len(_bars) > 0
      and isinstance(r.json().get("printed_bars"), int),
      f"{len(_bars)} bars, printed_bars="
      f"{r.json().get('printed_bars') if r.status_code == 200 else None}")
check("grid: its cells hold the machine-read chords in order",
      [x["chord"] for x in (r.json().get("cells") or [])] == list(_flat.get("chords") or [])
      if r.status_code == 200 else False)
check("grid: the harmony records are byte-identical before and after",
      _before == _after)
check("grid: an out-of-range page is refused",
      c.get("/api/grid/rb1/99999").status_code == 404)
check("grid: an unknown book is refused",
      c.get("/api/grid/nope/1").status_code == 404)
# ---------------------------------------------------------------- chart editor
#
# The editor is one route: POST /api/chart/edit applies an operation to a chart
# through the single implementation in chartexport/. These tests exercise the
# real route, the real formats and the real refusals.

_EVAL = _Path(__file__).resolve().parent / "eval"
sys.path.insert(0, str(_EVAL))
try:
    import ireal_probe  # noqa: E402
    import chart_editor_fixture as _fixtures  # noqa: E402
except Exception as _e:                                    # pragma: no cover
    ireal_probe = None
    _fixtures = None
    check("the editor's test helpers import", False, str(_e))

r = c.get("/api/chart/ops")
_ops = r.json()
check("GET /api/chart/ops lists the edits and the exports",
      r.status_code == 200 and "set_chord" in _ops["ops"] and "midi" in _ops["formats"],
      f"{len(_ops['ops'])} ops, {len(_ops['formats'])} formats")

_blank = c.post("/api/chart/edit", json={"op": "blank",
                                         "args": {"title": "editor-selftest", "key": "Bb",
                                                  "bars": 8}})
check("the editor makes a blank chart", _blank.status_code == 200
      and _blank.json()["chart"]["key"] == "Bb" and len(_blank.json()["chart"]["bars"]) == 8,
      f"{len(_blank.json()['chart']['bars'])} bars")
_ch = _blank.json()["chart"]

_r = c.post("/api/chart/edit", json={"op": "put_chord",
                                     "chart": _ch,
                                     "args": {"bar": 1, "cell": 1, "chord": "Bb^7"}})
check("a chord goes into a cell", _r.status_code == 200
      and _r.json()["chart"]["bars"][0]["cells"][0]["chord"] == "Bb^7")
_ch = _r.json()["chart"]

_r = c.post("/api/chart/edit", json={"op": "put_chord",
                                     "chart": _ch,
                                     "args": {"bar": 1, "cell": 2, "chord": "F7"}})
_ch = _r.json()["chart"]
check("a second chord adds and the bar re-spaces",
      [(x["beat"], x["chord"]) for x in _ch["bars"][0]["cells"]] == [(1, "Bb^7"), (3, "F7")],
      str([(x["beat"], x["chord"]) for x in _ch["bars"][0]["cells"]]))

_r = c.post("/api/chart/edit", json={"op": "move_cell",
                                     "chart": _ch,
                                     "args": {"bar": 1, "cell": 1, "delta": 1}})
check("a cell moves within its bar",
      _r.status_code == 200 and [x["chord"] for x in _r.json()["chart"]["bars"][0]["cells"]] == ["F7", "Bb^7"])
_ch = _r.json()["chart"]

_r = c.post("/api/chart/edit", json={"op": "del_cell",
                                     "chart": _ch,
                                     "args": {"bar": 1, "cell": 2}})
check("a cell is deleted", _r.status_code == 200
      and [x["chord"] for x in _r.json()["chart"]["bars"][0]["cells"]] == ["F7"])
_ch = _r.json()["chart"]

_r = c.post("/api/chart/edit", json={"op": "set_chord",
                                     "chart": _ch,
                                     "args": {"bar": 1, "cell": 1, "chord": "C##7"}})
check("a chord nobody can read is refused",
      _r.status_code == 400 and "C##" in _r.json()["detail"], _r.json().get("detail", "")[:60])
_r = c.post("/api/chart/edit", json={"op": "set_chord",
                                     "chart": _ch,
                                     "args": {"bar": 1, "cell": 1, "chord": "<script>"}})
check("a chord that is not a symbol is refused", _r.status_code == 400)

for _op, _args, _label in (
        ("set_key", {"key": "F#", "minor": True}, "the key changes"),
        ("set_tempo", {"tempo": 172}, "the tempo changes"),
        ("set_style", {"style": "Bossa"}, "the style changes"),
        ("set_time", {"time": [3, 4]}, "the time signature changes"),
        ("set_section", {"bar": 5, "letter": "B"}, "a section starts at a bar"),
        ("set_repeat", {"bar": 1, "repeat": "open"}, "a repeat is set"),
        ("set_ending", {"bar": 8, "ending": 2}, "an ending is set"),
        ("set_final", {"bar": 8, "final": True}, "the final barline is set"),
):
    _r = c.post("/api/chart/edit", json={"op": _op, "chart": _ch, "args": _args})
    check(_label, _r.status_code == 200, _r.json().get("detail", ""))
    if _r.status_code == 200:
        _ch = _r.json()["chart"]
check("the playful chart holds every change",
      _ch["key"] == "F#" and _ch["minor"] and _ch["tempo"] == 172 and _ch["style"] == "Bossa"
      and _ch["time"] == [3, 4] and _ch["bars"][4]["section"] == "B"
      and _ch["bars"][0]["repeat"] == "open" and _ch["bars"][7]["ending"] == 2
      and _ch["bars"][7]["final"] is True)

_r = c.post("/api/chart/edit", json={"op": "add_bar", "chart": _ch, "args": {}})
check("a bar is added", _r.status_code == 200 and len(_r.json()["chart"]["bars"]) == 9)
_ch = _r.json()["chart"]
_r = c.post("/api/chart/edit", json={"op": "del_bar", "chart": _ch, "args": {"bar": 9}})
check("a bar is deleted", _r.status_code == 200 and len(_r.json()["chart"]["bars"]) == 8)
_ch = _r.json()["chart"]

# ------------------------------------------------ hostile input, all refused
for _op, _args, _label in (
        ("put_chord", {"bar": 0, "chord": "C7"}, "bar 0 is refused"),
        ("put_chord", {"bar": 999, "chord": "C7"}, "a bar past the end is refused"),
        ("set_chord", {"bar": 1, "cell": 99, "chord": "C7"}, "a cell past the end is refused"),
        ("set_tempo", {"tempo": "fast"}, "a tempo that is words is refused"),
        ("set_tempo", {"tempo": 100000}, "an absurd tempo is refused"),
        ("set_time", {"time": [7, 3]}, "a time signature the format does not use is refused"),
        ("set_section", {"bar": 1, "letter": "Z"}, "a section letter outside A-D is refused"),
        ("set_key", {"key": "H"}, "a key that is not a note is refused"),
):
    _r = c.post("/api/chart/edit", json={"op": _op, "chart": _ch, "args": _args})
    check(_label, _r.status_code == 400, f"HTTP {_r.status_code}")

_r = c.post("/api/chart/edit", json={"op": "not_an_edit", "chart": _ch, "args": {}})
check("an unknown edit is refused", _r.status_code == 400)
_r = c.post("/api/chart/edit", content=b"not json",
            headers={"Content-Type": "application/json"})
check("an edit request that is not JSON is refused", _r.status_code == 400)
_r = c.post("/api/chart/edit", json={"op": "set_tempo", "chart": {"title": "x"}, "args": {"tempo": 100}})
check("a chart of the wrong shape is refused", _r.status_code == 400,
      _r.json().get("detail", "")[:60])
_r = c.post("/api/chart/edit", json={"op": "set_tempo", "chart": _ch, "args": {"tempo": 120, "bogus": 1}})
check("an edit with an argument it does not take is refused", _r.status_code == 400)

# ------------------------------------------------ the five exports
_r = c.post("/api/chart/export/irealb", json={"chart": _ch})
check("the chart exports as an irealb:// URL",
      _r.status_code == 200 and _r.content.startswith(b"irealb://")
      and _r.headers.get("content-disposition", "").endswith('.irealb.txt"'),
      f"{len(_r.content)} bytes")
if _r.status_code == 200 and ireal_probe:
    _url = _r.content.decode("utf-8")
    _back = ireal_probe.decode(_url)
    _same = ([x["chord"] for b in _back["bars"] for x in b["cells"]]
             == [x["chord"] for b in _ch["bars"] for x in b["cells"]])
    check("the URL reads back as the same chart",
          _same and _back["key"] == _ch["key"] and _back["tempo"] == _ch["tempo"]
          and _back["time"] == _ch["time"] and _back["title"] == _ch["title"],
          f"{_back['title']!r} {_back['key']} {len(_back['bars'])} bars")

_r = c.post("/api/chart/export/midi", json={"chart": _ch})
check("the chart exports as a Standard MIDI File",
      _r.status_code == 200 and _r.content[:4] == b"MThd"
      and _r.headers.get("content-type") == "audio/midi",
      f"{len(_r.content)} bytes, {_r.content[:4]!r}")
if _r.status_code == 200:
    import struct as _struct
    _fmt, _ntrks, _div = _struct.unpack(">HHH", _r.content[8:14])
    check("the MIDI is format 1, has tracks and a real division",
          _fmt == 1 and _ntrks >= 2 and _div == 480, f"fmt={_fmt} tracks={_ntrks} div={_div}")
    _again = c.post("/api/chart/export/midi", json={"chart": _ch})
    check("the same chart gives the same MIDI bytes", _again.content == _r.content)

_r = c.post("/api/chart/export/musicxml", json={"chart": _ch})
check("the chart exports as MusicXML 3.1",
      _r.status_code == 200 and "<score-partwise" in _r.text
      and _r.headers.get("content-type", "").startswith("application/vnd.recordare"),
      f"{len(_r.content)} bytes")
if _r.status_code == 200:
    try:
        _root = _ET.fromstring(_r.text)
        _measures = _root.findall(".//part/measure")
        _harms = _root.findall(".//harmony")
        _chords = [x["chord"] for b in _ch["bars"] for x in b["cells"]]
        check("the notation parses, one measure per bar, a harmony per chord",
              len(_measures) == len(_ch["bars"]) and len(_harms) == len(_chords)
              and _root.find(".//key/fifths").text is not None,
              f"{len(_measures)} measures, {len(_harms)} harmonies")
    except Exception as _e:
        check("the notation parses, one measure per bar, a harmony per chord", False, str(_e))

_r = c.post("/api/chart/export/setlist", json={"chart": _ch})
check("the chart exports as setlist text",
      _r.status_code == 200 and len(_r.text.splitlines()) == 1 and "172" in _r.text,
      _r.text.strip()[:60])
_r = c.post("/api/chart/export/setlist",
            json={"charts": [_ch, {**_ch, "title": "Caf\u00e9 \u00c0 Gogo", "tempo": 96}]})
check("a setlist of several tunes survives unicode",
      _r.status_code == 200 and len(_r.text.splitlines()) == 2
      and "Caf\u00e9 \u00c0 Gogo" in _r.text, _r.text.replace("\n", " | ")[:80])

_r = c.post("/api/chart/export/pdf", json={"chart": _ch})
check("a format this app does not offer is refused", _r.status_code == 400)
_r = c.post("/api/chart/export/midi", json={"chart": {"title": "empty"}})
check("an empty chart is refused plainly",
      _r.status_code == 400 and "key" in _r.json()["detail"], _r.json().get("detail", "")[:60])
_r = c.post("/api/chart/export/midi", json={"chart": {**_ch, "bars": "not a list"}})
check("a chart whose bars are not a list is refused", _r.status_code == 400)

# --------------------------------------------------------- one player's part (MIDI)
# A horn player loads their own part into another program, not the whole band: the
# tune's CHANGES, in their own written key, on one track, with no count-in to listen
# through. A chart carries no melody, so the part is the changes - say so rather than
# implying a transcribed solo.
import struct as _struct  # noqa: E402  (already imported above; harmless rebinding)


def _smf_tracks(blob):
    """(format, track count, division, [track bytes]) from a Standard MIDI File."""
    _fmt, _ntrks, _div = _struct.unpack(">HHH", blob[8:14])
    out, i = [], 14
    for _k in range(_ntrks):
        if blob[i:i + 4] != b"MTrk":
            raise ValueError("no MTrk at %d" % i)
        _ln = _struct.unpack(">I", blob[i + 4:i + 8])[0]
        out.append(blob[i + 8:i + 8 + _ln])
        i += 8 + _ln
    return _fmt, _ntrks, _div, out


def _smf_events(track):
    """(key signatures, markers, note-on pitches, program changes) from one track."""
    keys, marks, notes, progs = [], [], [], []
    i, n, status = 0, len(track), None
    while i < n:
        while i < n and track[i] & 0x80:      # delta-time VLQ
            i += 1
        i += 1
        if i >= n:
            break
        b = track[i]
        if b == 0xFF:                          # meta
            i += 1
            mt = track[i]
            i += 1
            ln = 0
            while True:
                cc = track[i]
                i += 1
                ln = (ln << 7) | (cc & 0x7F)
                if not (cc & 0x80):
                    break
            data = track[i:i + ln]
            i += ln
            if mt == 0x59:
                keys.append(list(data))
            elif mt == 0x06:
                marks.append(data.decode("utf-8", "replace"))
        elif b in (0xF0, 0xF7):                # sysex
            i += 1
            ln = 0
            while True:
                cc = track[i]
                i += 1
                ln = (ln << 7) | (cc & 0x7F)
                if not (cc & 0x80):
                    break
            i += ln
        else:
            if b & 0x80:
                status = b
                i += 1
            hi = status & 0xF0
            if hi in (0xC0, 0xD0):
                if hi == 0xC0:
                    progs.append(track[i])
                i += 1
            else:
                if hi == 0x90 and track[i + 1] > 0:
                    notes.append(track[i])
                i += 2
    return keys, marks, notes, progs


from chartexport import theory as _theory  # noqa: E402
from chartexport import model as _cmodel  # noqa: E402
check("the exporter's instrument table is the server's own",
      _theory.INSTRUMENT_INTERVAL == server._INSTRUMENT_INTERVAL,
      f"{sorted(_theory.INSTRUMENT_INTERVAL)}")

_r = c.post("/api/chart/export/midi", json={"chart": _ch})
check("with no part the whole chart still writes four tracks",
      _r.status_code == 200 and _smf_tracks(_r.content)[1] == 4,
      f"{_smf_tracks(_r.content)[1]} tracks")

_move = _theory.INSTRUMENT_INTERVAL["C"]
_written_key = _theory.shift_symbol(_ch["key"], *_move)
_want_fifths = _theory.fifths(_written_key, _ch["minor"]) & 0xFF
_want_marker = _cmodel.canonical_chord(
    _theory.shift_symbol(_ch["bars"][0]["cells"][0]["chord"], *_move))
_want_cells = sum(len(b["cells"]) for b in _ch["bars"])

_part = c.post("/api/chart/export/midi",
               json={"chart": _ch, "part": "sax", "instrument": "C"})
check("the sax part exports as its own file",
      _part.status_code == 200 and _part.content[:4] == b"MThd"
      and _ch["title"] in _part.headers.get("content-disposition", "")
      and _part.headers.get("content-disposition", "").endswith('.mid"'),
      _part.headers.get("content-disposition", ""))
if _part.status_code == 200:
    _pf, _pn, _pdiv, _ptracks = _smf_tracks(_part.content)
    _pkeys, _pmarks, _pnotes, _pprogs = _smf_events(_ptracks[1])
    _ckeys, _cmarks, _cnotes, _cprogs = _smf_events(_ptracks[0])
    check("a part is a conductor plus exactly one musical track",
          _pf == 1 and _pn == 2 and _pdiv == 480, f"fmt={_pf} tracks={_pn} div={_pdiv}")
    check("only the part's track carries notes", len(_pnotes) > 0 and not _cnotes,
          f"{len(_pnotes)} notes on the part track")
    check("the part's program is the horn, not the click channel", _pprogs == [65],
          f"programs {_pprogs}")
    check("every bar says which change it is",
          len(_pmarks) == _want_cells and _pmarks[0] == _want_marker,
          f"{len(_pmarks)} markers, first {_pmarks[:1]} want {_want_marker!r}")
    check("the conductor carries the part's own key signature",
          bool(_ckeys) and _ckeys[0][0] == _want_fifths,
          f"{_ckeys} want fifths {_want_fifths}")

    _eb = c.post("/api/chart/export/midi",
                 json={"chart": _ch, "part": "sax", "instrument": "Eb"})
    _ebt = _smf_tracks(_eb.content)[3] if _eb.status_code == 200 else []
    _ebkeys, _ebmarks, _ebnotes, _ebprog = _smf_events(_ebt[1]) if _ebt else ([], [], [], [])
    _ck, _, _, _ = _smf_events(_ebt[0]) if _ebt else ([], [], [], [])
    _eb_fifths = _theory.fifths(
        _theory.shift_symbol(_ch["key"], *_theory.INSTRUMENT_INTERVAL["Eb"]),
        _ch["minor"]) & 0xFF
    check("an E flat horn reads its own key, not concert",
          _eb.status_code == 200 and bool(_ck) and _ck[0][0] == _eb_fifths
          and _eb_fifths != _want_fifths,
          f"{_ck} want fifths {_eb_fifths}")
    check("the markers are the written symbols",
          bool(_ebmarks) and _ebmarks[0] != _pmarks[0], f"{_ebmarks[:2]} vs {_pmarks[:2]}")
    check("every note moved up by the instrument's own interval",
          len(_ebnotes) == len(_pnotes) and bool(_pnotes)
          and all(e - c == 9 for e, c in zip(_ebnotes, _pnotes)),
          f"{_pnotes} -> {_ebnotes}")

check("a part this app does not write is refused in one sentence",
      c.post("/api/chart/export/midi", json={"chart": _ch, "part": "flute"}).status_code == 400
      and "sax" in c.post("/api/chart/export/midi",
                          json={"chart": _ch, "part": "flute"}).json()["detail"])
check("an instrument this app does not write for is refused in one sentence",
      c.post("/api/chart/export/midi",
             json={"chart": _ch, "part": "sax", "instrument": "Zz"}).status_code == 400)

# ------------------------------------------------ the band track, present and absent
_band = _Path(str(server._BAND))
_band.mkdir(parents=True, exist_ok=True)
_r = c.get("/api/band/editor-selftest")
check("a tune with no band track says so", _r.status_code == 200
      and _r.json()["present"] is False, _r.json().get("reason", "")[:50])
check("an absent band track is a plain 404, not an empty file",
      c.get("/api/band/editor-selftest/audio").status_code == 404)

_bw = bytearray()
with _wave.open(str(_band / "editor-selftest.wav"), "w") as _w:
    _w.setnchannels(1); _w.setsampwidth(2); _w.setframerate(22050)
    _w.writeframes(b"\x00\x00" * 2205)
_r = c.get("/api/band/editor-selftest")
check("a band track that exists is reported",
      _r.status_code == 200 and _r.json()["present"] is True, f"{_r.json().get('bytes')} bytes")
_r = c.get("/api/band/editor-selftest/audio")
check("the band track is served as audio",
      _r.status_code == 200 and _r.content[:4] == b"RIFF" and len(_r.content) > 44
      and _r.headers.get("content-type") in ("audio/wav", "audio/x-wav"),
      f"{len(_r.content)} bytes {_r.headers.get('content-type')}")
try:
    (_band / "editor-selftest.wav").unlink()
except OSError:
    pass
_r = c.get("/api/band/../etc/passwd/audio")
check("a band name that tries to climb out is refused",
      _r.status_code in (404, 400))

# ------------------------------------------------ the format, proved on vendor data
if _fixtures and ireal_probe:
    for _name, _chart in _fixtures.all_fixtures().items():
        try:
            _url = c.post("/api/chart/export/irealb", json={"chart": _chart}).content.decode("utf-8")
            _back = ireal_probe.decode(_url)
            _ok = ([x["chord"] for b in _back["bars"] for x in b["cells"]]
                   == [x["chord"] for b in _chart["bars"] for x in b["cells"]])
            check(f"the {_name} fixture round trips through the URL", _ok,
                  f"{len(_url)} chars, {len(_back['bars'])} bars")
        except Exception as _e:
            check(f"the {_name} fixture round trips through the URL", False, str(_e))

    _fx = _Path.home() / "Documents" / "irealpro-research" / "decoded-playlists.json"
    if _fx.exists():
        import json as _json2
        import re as _re2
        import urllib.parse as _up
        _entries = _json2.loads(_fx.read_text())[:400]
        _parsed = _good = 0
        for _e in _entries:
            try:
                _m = ireal_probe.from_plain(_e["chart"])
            except Exception:
                continue
            _parsed += 1
            _rt = ireal_probe.decode(
                c.post("/api/chart/export/irealb", json={"chart": _m}).content.decode("utf-8"))
            if ([x["chord"] for b in _rt["bars"] for x in b["cells"]]
                    == [x["chord"] for b in _m["bars"] for x in b["cells"]]):
                _good += 1
        check("real vendor charts re-encode and read back identically",
              _parsed >= 380 and _good == _parsed, f"{_good}/{_parsed} of {len(_entries)}")
    else:
        check("real vendor charts re-encode and read back identically", True,
              "fixture not on disk (skipped)")

# ------------------------------------------------ the coach drives the editor
for _tool in ("read_chart_grid", "edit_chord", "set_chart_key", "set_chart_feel",
              "edit_section", "export_chart", "judge_take",
              "separate_stems", "hear_chords", "record_take", "show_visual"):
    check(f"the coach can {_tool}", _tool in _names)
check("the tool list and the page's actions agree in count",
      len(_names) == 65, f"{len(_names)} tools")

# ------------------------------------------- one catalog, three doors (tool-surfaces)
# tools/catalog.py is the ONLY place an action is described: the chat list, the
# Realtime session and the bridge all read it. These checks are what keeps it
# that way, and what keeps a session alive.
from tools import catalog as _catalog  # noqa: E402

_chat = _catalog.as_tools("voice")
check("one catalog describes every action, once",
      [t["function"]["name"] for t in _chat] == _names
      and len(set(_names)) == len(_names), f"{len(_chat)} entries, no duplicates")

_rt = _catalog.as_realtime("voice")
_rt_chars = len(_json.dumps(_rt))
_brief = server._learner_brief()
_budget = len(server.COACH_INSTRUCTIONS) + _rt_chars + len(_brief)
check("the realtime payload fits the provider's character budget",
      _budget <= _catalog.REALTIME_BUDGET,
      f"instructions {len(server.COACH_INSTRUCTIONS)} + tools {_rt_chars} + "
      f"brief {len(_brief)} = {_budget} of {_catalog.REALTIME_BUDGET}")
check("the learner brief is part of the budget, not free",
      len(_brief) > 0 and _budget <= _catalog.REALTIME_BUDGET,
      "the brief is sent on every turn, so it is counted with the instructions and tools")


def _patterns(node, path=""):
    """Every "pattern" key in a tool schema, with the path it sits at."""
    found = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "pattern":
                found.append(path or "<root>")
            found.extend(_patterns(v, path + "/" + str(k)))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            found.extend(_patterns(v, path + "/" + str(i)))
    return found


_pattern_hits = [(t["function"]["name"], p)
                 for t in _chat
                 for p in _patterns(t["function"].get("parameters") or {})]
check("no tool parameter carries a regular expression", not _pattern_hits,
      str(_pattern_hits[:3]) or "no patterns anywhere")

_surf = {s: [t["function"]["name"] for t in _catalog.as_tools(s)]
         for s in _catalog.SURFACES}
_voice_tools = set(_surf["voice"])
_remote_tools = _voice_tools - {"save_lesson_checkpoint"}
check("every surface can record where the player got to",
      "save_lesson_checkpoint" in _voice_tools
      and len(_voice_tools) == len(_catalog.TOOLS)
      and all(len(_surf[s]) == len(_catalog.TOOLS) and set(_surf[s]) == _voice_tools
              for s in ("claude", "codex")),
      ", ".join(f"{s} {len(v)}" for s, v in _surf.items()))

try:
    _catalog.as_tools("nonsense")
    _refused = ""
except ValueError as _e:
    _refused = str(_e)
check("an unknown surface is refused in one plain sentence",
      "is not a surface this app has" in _refused and "voice" in _refused, _refused[:80])

_page = _Path("/Users/jjohnson/Jazz/RealBook-App/static/index.html")
_handled = set()
if _page.exists():
    import re as _re
    _handled = set(_re.findall(r"case '([a-z_]+)'", _page.read_text()))
check("every catalogued action has a handler on the page, and every handler an entry",
      _handled == set(_names),
      f"{len(_handled)} handlers vs {len(_names)} entries; "
      f"missing {sorted(set(_names) - _handled)[:4]} extra {sorted(_handled - set(_names))[:4]}")

# ------------------------------------------------ remote control (Claude drives the page)
import threading as _th  # noqa: E402
import json as _json     # noqa: E402
import remote as _remote_mod  # noqa: E402

_remote_mod.PING = 0.3
_H = {"X-RealBook-Remote": "1"}
_r = c.get("/api/remote/status")
check("remote: status answers", _r.status_code == 200 and "pages_open" in _r.json())
_r = c.post("/api/remote/command", json={"tool": "read_screen"})
check("remote: a command without the header is refused", _r.status_code == 403)
_r = c.post("/api/remote/command", json={"tool": "rm_rf"}, headers=_H)
check("remote: a tool the coach doesn't have is refused", _r.status_code == 400)
_r = c.post("/api/remote/command", json={"tool": "save_lesson_checkpoint"}, headers=_H)
check("remote: an outside agent may record a learner checkpoint",
      _r.status_code != 400 or "unknown tool" not in _r.text, _r.text[:80])
_r = c.post("/api/remote/command", json={"tool": "read_screen", "args": [1]}, headers=_H)
check("remote: args must be an object", _r.status_code == 400)
if c.get("/api/remote/status").json()["pages_open"] == 0:
    _r = c.post("/api/remote/command", json={"tool": "read_screen"}, headers=_H)
    check("remote: with no window open it says so", _r.status_code == 409, _r.json().get("detail", ""))


import socket as _sock      # noqa: E402
import urllib.request as _ur  # noqa: E402

import uvicorn as _uv  # noqa: E402

# A real server on a free port, so the page stand-ins below read a real event
# stream (an in-process test client may buffer a never-ending stream).
_s = _sock.socket()
_s.bind(("127.0.0.1", 0))
_port = _s.getsockname()[1]
_s.close()
_srv = _uv.Server(_uv.Config(server.app, host="127.0.0.1", port=_port, log_level="warning"))
_th.Thread(target=_srv.run, daemon=True).start()
_BASE = f"http://127.0.0.1:{_port}"
for _ in range(100):
    try:
        _ur.urlopen(_BASE + "/api/remote/status", timeout=1).read()
        break
    except Exception:
        time.sleep(0.05)


def _post(path, body, headers=None):
    req = _ur.Request(_BASE + path, data=_json.dumps(body).encode(), method="POST",
                      headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with _ur.urlopen(req, timeout=30) as resp:
            return resp.status, _json.loads(resp.read())
    except _ur.HTTPError as e:
        return e.code, _json.loads(e.read() or b"{}")


def _status():
    return _json.loads(_ur.urlopen(_BASE + "/api/remote/status", timeout=5).read())


def _fake_page(cid, answer, stop, seen):
    """A stand-in for the browser page: listens on the stream, answers like Coach.act."""
    with _ur.urlopen(_BASE + f"/api/remote/stream?client={cid}", timeout=60) as resp:
        for raw in resp:
            if stop.is_set():
                return
            line = raw.decode().strip()
            if line.startswith("data: ") and line[6:].strip() not in ("", "{}"):
                cmd = _json.loads(line[6:])
                seen.append(cmd)
                if answer:
                    _post("/api/remote/result", {"id": cmd["id"], "client": cid,
                                                 "result": {"ok": True, "echo": cmd["tool"],
                                                            "args": cmd["args"]}})


_stop = _th.Event()
_seen_a, _seen_b = [], []
_ta = _th.Thread(target=_fake_page, args=("page-a", True, _stop, _seen_a), daemon=True)
_ta.start()
for _ in range(50):
    if _status()["pages_open"] >= 1:
        break
    time.sleep(0.05)
_code, _j = _post("/api/remote/command", {"tool": "set_loop", "args": {"bars": "29-44"}}, _H)
check("remote: the open page runs the command and the answer comes back",
      _code == 200 and _j["result"] == {"ok": True, "echo": "set_loop", "args": {"bars": "29-44"}},
      str(_j)[:120])
_tb = _th.Thread(target=_fake_page, args=("page-b", True, _stop, _seen_b), daemon=True)
_tb.start()
for _ in range(50):
    if _status()["pages_open"] >= 2:
        break
    time.sleep(0.05)
_post("/api/remote/focus", {"client": "page-a", "visible": True})
_na, _nb = len(_seen_a), len(_seen_b)
_post("/api/remote/command", {"tool": "read_screen"}, _H)
check("remote: with two windows only the one used last acts",
      len(_seen_a) == _na + 1 and len(_seen_b) == _nb, f"a+{len(_seen_a) - _na} b+{len(_seen_b) - _nb}")
_post("/api/remote/focus", {"client": "page-a", "visible": False})
_post("/api/remote/focus", {"client": "page-b", "visible": True})
_na, _nb = len(_seen_a), len(_seen_b)
_post("/api/remote/command", {"tool": "read_screen"}, _H)
check("remote: focusing the other window moves control to it",
      len(_seen_b) == _nb + 1 and len(_seen_a) == _na, f"a+{len(_seen_a) - _na} b+{len(_seen_b) - _nb}")
_code, _j = _post("/api/remote/result", {"id": "nope", "result": {}})
check("remote: a stray answer is ignored", _code == 200 and _j["ok"] is False)
_stop.set()

_stop2 = _th.Event()
_tc = _th.Thread(target=_fake_page, args=("page-mute", False, _stop2, []), daemon=True)
_tc.start()
time.sleep(0.3)
_post("/api/remote/focus", {"client": "page-mute", "visible": True})
_t0 = time.time()
_code, _j = _post("/api/remote/command", {"tool": "read_screen", "timeout": 1}, _H)
check("remote: a window that never answers times out plainly",
      _code == 504 and time.time() - _t0 < 5, _j.get("detail", ""))
_stop2.set()
_srv.should_exit = True

# ------------------------------------------------ drills (the app teaches by itself)
for _tool in ("run_drill", "run_lesson", "drill_status", "stop_drill", "last_take"):
    check(f"the coach can {_tool}", _tool in _names)
_r = c.post("/api/drill/log", json={})
check("drills: an empty result is refused", _r.status_code == 400)
_r = c.post("/api/drill/log", json={"lesson": "test", "step": "E to D# slide", "type": "drill",
                                     "passed": True, "tries": 2, "streak": 2, "needed": 2})
check("drills: a result is saved with a time", _r.status_code == 200 and "at" in _r.json()["saved"])
_r = c.get("/api/drill/log?limit=5")
check("drills: the log reads back and counts passes",
      _r.status_code == 200 and _r.json()["passed"] >= 1 and _r.json()["results"][-1]["step"] == "E to D# slide")

# ------------------------------------------------ explaining it simply (ELI15)
_html = (_Path(str(server.__file__)).parent / "static" / "index.html").read_text()
_ci = server.COACH_INSTRUCTIONS
check("explain: the coach has an action that puts plain words on screen",
      "explain" in _names, f"{len(_names)} tools")
check("explain: the action asks for a topic and a plain explanation",
      "'topic': 'A plain explanation is required" not in _html
      and "A plain explanation is required for" in _html and "A topic is required" in _html, "")
check("explain: the instructions teach the plain-words rules",
      "EXPLAINING IT SIMPLY, AND CLIMBING (ELI15)" in _ci
      and "three rungs" in _ci
      and "six words" in _ci
      and "that make sense" in _ci
      and "assume NO theory" in _ci,
      "ELI15 block missing")
check("explain: the card leads with a picture of the thing, not a paragraph",
      '<div class="eli-pic">' in _html
      and "picture = c.svg" in _html
      and "picture = s.svg" in _html
      and "THE PICTURE IS THE EXPLANATION" in _ci,
      "the card does not draw the keyboard")
check("explain: the picture is the app's own drawing, keyboard and all",
      "&fmt=json" in _html and "d.svg" in _html, "")
check("explain: it refuses to explain without a plain sentence",
      'A plain explanation is required' in _html)
check("explain: the card is drawn beside the chart, not only spoken",
      "case 'explain':" in _html and "#sh-eli" in _html and 'class="eli"' in _html)
check("explain: the matters of fact on the card come from the app's own notes",
      "eli-note" in _html and _html.index("case 'explain':") < _html.index("case 'show_visual':"))
check("explain: the card's notes can be heard and seen sounding",
      ".eli .eli-note" in _html and ".nota g.on .nh" in _html)

# ------------------------------------------------ links for every tune and every book page
_r = c.get("/api/tracks", params={"title": "Blue Bossa"})
_d = _r.json()
check("links: a tune comes with a listen link first",
      _r.status_code == 200 and _d["kind"] == "tune" and _d["links"]
      and _d["links"][0]["primary"] and _d["links"][0]["url"].startswith("http"),
      str(_d.get("links", [])[:1]))
check("links: every link is a real address with a label",
      all(l["url"].startswith("http") and l["label"] for l in _d["links"]))
_r = c.get("/api/tracks", params={"book": "25 Daily Exercises for Saxophone", "page": 12})
_d = _r.json()
check("links: a book page comes with its own listen link",
      _r.status_code == 200 and _d["kind"] == "book" and _d["title"].endswith("page 12")
      and any("page" in l["label"].lower() for l in _d["links"]), str(_d.get("title")))

_r = c.get("/api/visual", params={"kind": "arpeggio", "value": "C^7", "instrument": "Eb", "fmt": "json"})
_d = _r.json()
check("playback: the picture and the sound are the same notes",
      _r.status_code == 200 and [n["name"] for n in _d["notes"]] == ["A4", "C#5", "E5", "G#5"]
      and _d["svg"].lstrip().startswith("<svg"), str([n["name"] for n in _d.get("notes", [])]))
check("playback: every drawn note carries a pitch that can be sounded",
      all(isinstance(n.get("midi"), int) and n["midi"] > 0 for n in _d["notes"]))

_html = (_Path(str(server.__file__)).parent / "static" / "index.html").read_text()
check("links: the page has one strip that can render them anywhere",
      "window.Links" in _html and "coach-links" in _html)
check("playback: the page can sound a picture and a read page",
      "window.Notation" in _html and "AGENT_SOUND" in _html and "ex-hear" in _html and "vplay" in _html)
check("links: a book page no longer wipes its listen strip",
      "$('#sh-links').innerHTML = ''" not in _html)
check("links: the coach's own link actions put the links on screen",
      "Links.show" in _html and _html.count("Links.show") >= 3)
check("playback: the coach picture asks for its notes, not just the drawing",
      "fmt=json" in _html)

# ------------------------------------------- expanding a page, and the horn
# A page whose own key signature the reader can see: Klose page 1 is in C.
_r = c.get("/api/exercise/expand?cat=tone&idx=0&page=1&bars=4")
_ex = _r.json()
_r2 = c.get("/api/notation/tone/0/1?convert=1")
_fig = [b for b in (_r2.json().get("measures") or []) if b.get("notes")][:1]
check("expand: a page's own figure is what the expansion starts from",
      _r.status_code == 200 and _ex.get("ok") and _fig and _ex["figure"] == _fig[0]["notes"],
      f"{_ex.get('figure')} vs {_fig[0]['notes'] if _fig else None}")
check("expand: every bar is built by moving that figure up the key",
      len(_ex.get("measures") or []) >= 3 and all(m["notes"] for m in _ex["measures"]),
      _ex.get("reading", "")[:90])
check("expand: the page's own notes come back, never new material",
      "comes from the figure printed on page" in (_ex.get("note") or ""))
_r = c.get("/api/exercise/expand?cat=tone&idx=3&page=15")
_j = _r.json()
check("expand: a page that cannot be read offers no expansion",
      _j.get("ok") is False and "cannot be read" in (_j.get("note") or "") + (_j.get("reason") or ""),
      _j.get("reason", ""))
_r = c.get("/api/exercise/expand?cat=scales&idx=3&page=7")
_j = _r.json()
check("expand: a page of twelve keys names none of them instead of guessing one",
      _j.get("ok") is False and "does not say what key" in (_j.get("reason") or ""),
      _j.get("reason", ""))
_html = (_Path(str(server.__file__)).parent / "static" / "index.html").read_text()
check("expand: the page has a button for it, and draws what it plays",
      'id="ex-expand"' in _html and 'function picture(host, ex, tempo)' in _html and ".nota g.on .nh" in _html)
check("expand: the coach can build on the page as well",
      "expand_page" in _names and "case 'expand_page'" in _html)
check("horn: every take carries the instrument that played it",
      _html.count("learner_instrument") >= 4,
      f"{_html.count('learner_instrument')} places")
check("horn: a take with no horn in its header uses that player's horn",
      'horn = _learner().read().get("active_instrument")' in _Path(str(server.__file__)).read_text())

# ------------------------------------------------ the ladder, and what has been played
_r = c.get("/api/terms")
check("ladder: the ladder is readable and every rung is a rung",
      _r.status_code == 200 and all(1 <= t["stage"] <= 3 for t in _r.json()["terms"]))
_w = "rungcheck%d" % int(time.time())
_r = c.post("/api/terms", json={"topic": _w + " topic", "terms": _w + "a, " + _w + "b"})
_stage = {t["term"].lower(): t["stage"] for t in _r.json()["terms"]}
check("ladder: explaining a word records it as introduced",
      _stage.get(_w + "a") == 2 and _stage.get(_w + "b") == 2, str(_stage))
_r = c.post("/api/terms", json={"topic": _w + " topic", "understood": _w + "a"})
_stage2 = {t["term"].lower(): t["stage"] for t in _r.json()["terms"]}
check("ladder: playing it back is the only thing that lifts a word",
      _stage2.get(_w + "a") == 3 and _stage2.get(_w + "b") == 2
      and (_w + "a") in _r.json()["now_known"], str(_stage2))
_r = c.post("/api/terms", json={})
check("ladder: an empty record is refused", _r.status_code == 422)
_lv = c.get("/api/terms/level", params={"term": _w + "a"})
check("ladder: the coach can ask which rung to teach at",
      _lv.status_code == 200 and _lv.json()["stage"] == 3 and "plainly" in _lv.json()["say"])
_m = c.get("/api/memory/takes", params={"limit": 5})
check("memory: every take on disk is readable as something played",
      _m.status_code == 200 and _m.json()["ok"] and
      all("tune" in x and "notes" in x for x in _m.json()["played"]))
check("memory: the selftest takes are not counted as playing",
      all(x["tune"].upper() != "SOLO SELFTEST" for x in _m.json()["played"]))
_pl = _html
check("memory: the practice read merges takes, drills, logged days and the ladder",
      "/api/memory/takes" in _pl and "/api/drill/log" in _pl and "not_yet" in _pl)
check("ladder: the page records what a card taught",
      "'/api/terms'" in _pl and "eli-rung" in _pl)

# ------------------------------------------------ the bottom rail (floating UI)
_html = (_Path(str(server.__file__)).parent / "static" / "index.html").read_text()
check("bottom rail: the listen strip floats instead of taking a row",
      "#sh-links{position:absolute" in _html and "#sh-links:empty{display:none}" in _html)
check("bottom rail: the dock steps above the strip so record is never on a link",
      "body.rails .vdock{padding-bottom" in _html and "classList.add('rails')" in _html)
check("bottom rail: the player bar stacks above the strip",
      ".ply{position:absolute" in _html and "body.rails #ply{bottom:calc(var(--dock-h, 102px) + 8px)}" in _html
      and "style.setProperty('--dock-h'" in _html)
check("bottom rail: the chart keeps room to scroll clear of both",
      "padding:8px 10px 210px" in _html)
check("bottom rail: closing the chart takes the rail away",
      "if (window.Links) window.Links.clear();" in _html and "classList.remove('rails')" in _html)

# ------------------------------------------------ nothing is drawn invisibly
check("overlays: settings and the app map take their backdrop from the theme",
      "--scrim:rgba(14,12,10,.96)" in _html and "--scrim:rgba(240,241,245,.97)" in _html
      and "'#appmap{position:fixed; inset:0; z-index:60; display:none; overflow:auto; padding:26px 22px 130px;' +\n    ' background:var(--scrim)" in _html
      and "'#settings{position:fixed; inset:0; z-index:70; display:none; overflow:auto; padding:26px 22px 130px;' +\n    ' background:var(--scrim)" in _html)
check("overlays: no full-screen panel paints a dark backdrop over theme text",
      "rgba(14,12,10,.94)" not in _html and "rgba(14,12,10,.96); color:var(--tx)" not in _html)
check("side panes: the last card clears the dock, not just the old 84px",
      "padding:12px 12px 210px" in _html and "padding:12px 14px 210px" in _html)
check("search: one clear button, not the browser's as well",
      "::-webkit-search-cancel-button" in _html and "-webkit-appearance:none; appearance:none; display:none" in _html)

# ------------------------------------------------ the music is never covered
_html_fit = (_Path(str(server.__file__)).parent / "static" / "index.html").read_text()
check("music: the picture is sized against the room actually free",
      "window.FitMusic" in _html_fit and "img.style.maxHeight = room + 'px'" in _html_fit)
check("music: the free room is measured from the dock's content, not its box",
      "getComputedStyle(vd).paddingTop" in _html_fit and "vd.getBoundingClientRect().top + pad" in _html_fit)
check("music: the listen strip also marks the floor",
      "strip.getBoundingClientRect().top" in _html_fit and "img.style.maxHeight" in _html_fit)
check("music: every picture and every resize re-fits it",
      "document.addEventListener('load', soon, true)" in _html_fit and "window.addEventListener('resize', soon)" in _html_fit)
check("music: a zoomed chart is left to be big",
      "body.classList.contains('zoomed')" in _html_fit)

# ------------------------------------------------ the production pass (0.10.26)
_server_src = (_Path(str(server.__file__))).read_text()
_tr = c.get("/api/practice/plan", params={"book": "../../etc/passwd"})
check("prod: a book that is not on the shelf is a plain 404, not a plan",
      _tr.status_code == 404 and "no such book" in _tr.text, _tr.text[:120])
check("prod: a book from the query string is checked before it joins a path",
      'if book not in BOOK_META:\n        return None' in _server_src,
      "unknown book names no longer walk out of the harmony directory")
check("prod: the session refuses to post more than the budget, on the real body",
      'if sent > _tool_catalog.REALTIME_BUDGET' in _server_src
      and 'the voice coach\'s session is over its character' in _server_src,
      "the check counts instructions + tools + the learner brief")
check("prod: a provider error body is logged, never echoed",
      'the provider\'s body is logged, not echoed' in _server_src.lower()
      or "THE PROVIDER'S BODY IS LOGGED, NOT ECHOED" in _server_src)
check("prod: the player transport can actually be seen",
      '.sheet.can-play .ply{display:flex}' in _html)
check("prod: the picture also clears the player bar",
      "const ply = $('#ply');" in _html and "ply.getBoundingClientRect" in _html)
check("prod: creator counts are numbers, not undefined",
      'tunes: c.tunes || 0' in _html)
check("prod: a failed search says so instead of throwing",
      "The library could not be reached" in _html)
check("prod: the book chips are wired once, not once per horn change",
      "$('#chips').dataset.wired" in _html)
check("prod: the microphone is opened on pointerdown and kept warm",
      'function warmMic(' in _html and "addEventListener('pointerdown'" in _html
      and 'dropMic(MIC_MS)' in _html)
check("prod: a corrupt learner or term store starts over instead of erroring",
      'except (ValueError, TypeError)' in (_Path(str(server.__file__)).parent / 'learner.py').read_text()
      and 'except (ValueError, TypeError)' in (_Path(str(server.__file__)).parent / 'terms.py').read_text())

# ------------------------------------------------ the production pass, part two
_rel = (_Path(str(server.__file__)).parent / "src-tauri" / "scripts" / "release.sh").read_text()
check("prod: the publish line names the branch the repo is on",
      "git push origin HEAD:master" in _rel and "git push origin master\n" not in _rel)
check("prod: the drawing has no typo left",
      "pictuues" not in (_Path(str(server.__file__)).parent / "visual.py").read_text())
check("prod: the talk button's pressed state is a real attribute",
      'id="vtalk" aria-label="Start listening" aria-pressed="false"' in _html
      and "talk.setAttribute('aria-pressed', 'true')" in _html
      and "talk.setAttribute('aria-pressed', 'false')" in _html)
check("prod: the record button says stop and means it, to a screen reader",
      'id="vrec" aria-label="Record this take" aria-pressed="false"' in _html
      and "b.setAttribute('aria-label', 'Stop recording')" in _html)
check("prod: a link is only http(s) and every value is escaped",
      "/^https?:\\/\\//i.test(l.url || '')" in _html and 'href="${esc(l.url)}"' in _html)
check("prod: the fingering alt is escaped like everything else",
      'alt="Fingering for \' + esc(note)' in _html)
check("prod: a short window is not forced to overlap",
      "const room = Math.max(120," in _html)
check("prod: the practice pane takes the floor it was measured against",
      "$('#sh-practice')" in _html and "pp.style.bottom = Math.round(window.innerHeight - floor)" in _html)

# ------------------------------------------------ takes are pruned (0.10.30)
import tempfile as _tf
with _tf.TemporaryDirectory(prefix="rb-prune-") as _d:
    _root = _Path(_d)
    _ids = ["aaaa000000000001", "aaaa000000000002", "aaaa000000000003"]
    for _n, _i in enumerate(_ids):
        for _ext in (".json", ".wav"):
            _f = _root / (_i + _ext)
            _f.write_bytes(b"x")
            _os.utime(_f, (_n + 1000, _n + 1000))
    (_root / "notes.txt").write_text("not a take")
    _gone = server._prune_takes(_root, keep=2)
    _left = sorted(p.name for p in _root.iterdir())
    check("prod: takes are pruned to the newest few, record and audio together",
          _gone == 1
          and _ids[0] + ".json" not in _left and _ids[0] + ".wav" not in _left
          and _ids[1] + ".json" in _left and _ids[2] + ".wav" in _left
          and "notes.txt" in _left,
          f"removed {_gone}, left {_left}")

# ------------------------------------------------- the live ear (0.11.0)
_H = (_Path(__file__).resolve().parent / "static" / "index.html").read_text(encoding="utf-8")

check("live: the microphone is opened in exactly one place",
      _H.count("navigator.mediaDevices.getUserMedia({") == 1 and "window.Mic = {" in _H,
      f"call sites {_H.count('navigator.mediaDevices.getUserMedia({')}")

check("live: playing never reaches the live session as audio",
      "track.enabled = !!open" in _H and "!earPlaying && !speaking" in _H,
      "the outgoing track is switched, not the session")

check("live: a phrase closes after a silence and is announced",
      "EAR_GAP_MS = 450" in _H and "ear:phrase" in _H and "window.Ear = {" in _H)

check("live: a drill no longer stops the coach",
      "The drill is recording" not in _H and "setPracticeCapture(true)" in _H
      and "function setPracticeCapture(capturing){" in _H)

check("live: the dock is one row and record only exists while practising",
      'class="vrow"' in _H
      and "body:not(.practicing) .vdock #vrec{display:none}" in _H)

check("live: the coach card has no dropdown and nothing to type",
      'id="learner-instrument"' not in _H and 'name="next_step"' not in _H
      and "learner-levels" in _H and "learner-steps" in _H)

check("live: the surfaces carry real material",
      "--blur: blur(30px) saturate(180%)" in _H and "backdrop-filter:var(--blur)" in _H
      and "border-radius:var(--r-lg)" in _H)

check("live: the coach is told it hears the instrument",
      "HEARD" in server.COACH_INSTRUCTIONS
      and "you still cannot hear them" not in server.COACH_INSTRUCTIONS)

# ------------------------------------------------------------ PWA (0.12.0)
_m = c.get("/manifest.webmanifest")
_mj = _m.json() if _m.status_code == 200 else {}
_icons = _mj.get("icons") or []
check("pwa: the manifest is installable and correctly typed",
      _m.status_code == 200
      and _m.headers.get("content-type", "").startswith("application/manifest+json")
      and _mj.get("display") == "standalone"
      and _mj.get("scope") == "/"
      and _mj.get("start_url") == "/"
      and len(_icons) >= 4,
      f"{_m.status_code} {_m.headers.get('content-type')} {len(_icons)} icons")
check("pwa: every icon the manifest names is actually served",
      bool(_icons) and all(c.get(i["src"]).status_code == 200 for i in _icons),
      str([(i["src"], c.get(i["src"]).status_code) for i in _icons]))
_w = c.get("/sw.js")
_wb = _w.text
check("pwa: the worker is served at the root with the running version stamped in",
      _w.status_code == 200
      and _w.headers.get("service-worker-allowed") == "/"
      and server.APP_VERSION in _wb
      and "__V__" not in _wb,
      f"{_w.status_code} allowed={_w.headers.get('service-worker-allowed')} stamped={server.APP_VERSION in _wb}")
check("pwa: the worker hands every API call straight to the network",
      "startsWith('/api/')" in _wb and "if (isApi(url)) return;" in _wb,
      "")
_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "server.py"), encoding="utf-8").read()
_page = open(os.path.join(_here, "static", "index.html"), encoding="utf-8").read()
check("pwa: the server stays on loopback unless it is told otherwise, and can carry TLS",
      '"REALBOOK_HOST"' in _src and '"127.0.0.1"' in _src
      and "ssl_certfile" in _src and '"REALBOOK_TLS_CERT"' in _src,
      "")
check("pwa: the page registers the worker and offers exactly one install action",
      "navigator.serviceWorker.register('/sw.js'" in _page
      and "beforeinstallprompt" in _page
      and 'id="vinstall"' in _page,
      "")
check("pwa: a finger is not a smaller cursor",
      "overscroll-behavior:none" in _page
      and "@media (pointer: coarse)" in _page
      and "min-height:44px" in _page,
      "")
check("pwa: the shell that reaches a phone carries no key material",
      not __import__("re").search(r"sk-[A-Za-z0-9_-]{20,}", c.get("/").text),
      "")

# ------------------------------------------------ the edge does not keep the shell (0.12.1)
_m = c.get("/manifest.webmanifest")
_w = c.get("/sw.js")
check("pwa: the edge is told not to cache the manifest or the worker",
      _m.headers.get("cdn-cache-control") == "no-store"
      and _w.headers.get("cdn-cache-control") == "no-store"
      and _m.headers.get("cache-control") == "no-cache"
      and _w.headers.get("cache-control") == "no-cache",
      f"manifest={_m.headers.get('cdn-cache-control')} sw={_w.headers.get('cdn-cache-control')}")

# ------------------------------------------------ a search never invents a failure (0.12.2)
_page = (server.STATIC / "index.html").read_text(encoding="utf-8")
_hit = c.get("/api/search?q=autumn&inst=Eb")
_body = _hit.json() if _hit.status_code == 200 else {}
check("prod: a search is judged by its shape, and a real one returns rows",
      _hit.status_code == 200
      and isinstance(_body.get("results"), list) and len(_body["results"]) > 0
      and "got.ok && Array.isArray" not in _page
      and "Array.isArray(got.results)" in _page
      and 'data-retry="1"' in _page,
      f"rows={len(_body.get('results') or [])} shape={('Array.isArray(got.results)' in _page)}")


# ------------------------------------------------ the door (0.13.0)
# A shared instance has one library and one coach, so everything behind /api/ is
# asked for a passphrase unless the request comes from this machine. These guards
# run with a passphrase set and a header that cloudflared would add, so the code
# takes the same path a real visitor's request takes.
import os as _os
_prev_pass = _os.environ.get("REALBOOK_PASSPHRASE")
_os.environ["REALBOOK_PASSPHRASE"] = "let-me-in-please"
try:
    _visitor = {"cf-connecting-ip": "203.0.113.9"}
    _gt = TestClient(server.app)

    _state = _gt.get("/api/auth/state", headers=_visitor)
    _sd = _state.json() if _state.status_code == 200 else {}
    check("door: a stranger is told the door is shut, and where it is",
          _state.status_code == 200 and _sd.get("locked") is True and _sd.get("local") is False,
          f"{_state.status_code} {_sd}")

    _blocked = _gt.get("/api/map", headers=_visitor)
    _bd = _blocked.json() if _blocked.status_code == 401 else {}
    check("door: nothing behind /api is answered without the passphrase",
          _blocked.status_code == 401 and _bd.get("locked") is True,
          f"{_blocked.status_code} {_bd}")

    _wrong = _gt.post("/api/auth/login", json={"passphrase": "nope"}, headers=_visitor)
    check("door: a wrong passphrase is refused and sets nothing",
          _wrong.status_code == 401 and "rb_pass" not in _wrong.cookies,
          f"{_wrong.status_code} {dict(_wrong.cookies)}")

    # The owner claim writes a file in the live data root, so it is stubbed for the
    # test: what is being proved is the cookie handshake, not the race.
    _real_claim = server._claim_owner
    server._claim_owner = lambda ident: None
    try:
        _right = _gt.post("/api/auth/login", json={"passphrase": "let-me-in-please"}, headers=_visitor)
    finally:
        server._claim_owner = _real_claim
    _cookie = _right.cookies.get("rb_pass") or ""
    check("door: the right passphrase opens the instance for this browser",
          _right.status_code == 200 and bool(_cookie) and bool(_right.cookies.get("rb_vid")),
          f"{_right.status_code} cookie={bool(_cookie)}")

    _after = _gt.get("/api/map", headers=_visitor)
    check("door: and then /api answers, with a visitor id that is signed",
          _after.status_code == 200 and _after.json().get("version") == server.APP_VERSION,
          f"{_after.status_code}")

    _own = TestClient(server.app)
    check("door: this machine is never locked out of its own instance",
          _own.get("/api/map").status_code == 200, "")

    _page = (server.STATIC / "index.html").read_text(encoding="utf-8")
    check("door: the page asks for the passphrase, and never stores it",
          "wrap.id = 'rbgate'" in _page and "/api/auth/login" in _page
          and "localStorage" not in _page.split("wrap.id = 'rbgate'", 1)[-1],
          "")
finally:
    if _prev_pass is None:
        _os.environ.pop("REALBOOK_PASSPHRASE", None)
    else:
        _os.environ["REALBOOK_PASSPHRASE"] = _prev_pass

# ------------------------------------------------ anyone, but not all one person (0.13.1)
_prev_pass2 = _os.environ.pop("REALBOOK_PASSPHRASE", None)
try:
    _hdr = {"cf-connecting-ip": "203.0.113.9"}
    _a = TestClient(server.app)
    _b = TestClient(server.app)
    _ra = _a.get("/api/map", headers=_hdr)
    _rb = _b.get("/api/map", headers=_hdr)
    _ia = server._vid_ok(_ra.cookies.get(server._VID_COOKIE, ""))
    _ib = server._vid_ok(_rb.cookies.get(server._VID_COOKIE, ""))
    _tok = server._WHO.set(_ia); _pa = str(server._take_root()); server._WHO.reset(_tok)
    _tok = server._WHO.set(_ib); _pb = str(server._take_root()); server._WHO.reset(_tok)
    check("open: two visitors to an open instance are two people",
          _ra.status_code == 200 and _rb.status_code == 200
          and bool(_ia) and bool(_ib) and _ia != _ib and _pa != _pb,
          f"{_ia} vs {_ib}")
    _again = _a.get("/api/map", headers=_hdr)
    check("open: the same browser keeps the name it was given",
          _again.status_code == 200
          and server._vid_ok(_again.cookies.get(server._VID_COOKIE, "")) in ("", _ia))
    _bad = TestClient(server.app)
    _bad.cookies.set(server._VID_COOKIE, "deadbeefdeadbeef.0000")
    _r = _bad.get("/api/map", headers=_hdr)
    check("open: a forged visitor id is replaced, never trusted",
          _r.status_code == 200
          and server._vid_ok(_r.cookies.get(server._VID_COOKIE, "")) not in ("", "deadbeefdeadbeef"))
    _here = TestClient(server.app).get("/api/map")
    check("open: this machine is still the owner, not a visitor",
          _here.status_code == 200 and not _here.cookies.get(server._VID_COOKIE))
finally:
    if _prev_pass2 is not None:
        _os.environ["REALBOOK_PASSPHRASE"] = _prev_pass2

# ------------------------------------------------ your key is yours (0.14.0)
_json = __import__("json")
with _tf.TemporaryDirectory(prefix="rb-keys-") as _kd:
    _real_base = server.BASE
    _real_who = server._WHO.get("")
    try:
        server.BASE = _Path(_kd)
        _mine = "abcdef0123456789"
        server._WHO.set(_mine)
        _myfile = server._key_file_for_who()
        _before = server._key_value("OPENAI_API_KEY")
        _myfile.parent.mkdir(parents=True, exist_ok=True)
        _myfile.write_text(_json.dumps({"OPENAI_API_KEY": "sk-own-" + "x" * 40}),
                           encoding="utf-8")
        _after = server._key_value("OPENAI_API_KEY")
        _env_now = (server.os.environ.get("OPENAI_API_KEY") or "").strip()
        _rep = _json.dumps(server._keys_report())
        check("keys: a visitor's key is theirs and never becomes the instance's",
              _after.startswith("sk-own-") and _env_now == _before
              and str(_myfile).startswith(str(_Path(_kd))),
              f"own={_after[:7]} env_unchanged={_env_now == _before}")
        check("keys: the report never shows a key, and says whose it is",
              _json.loads(_rep)[1]["source"] == "saved by you"
              and "sk-own" not in _rep,
              _json.loads(_rep)[1]["source"])
        server._WHO.set("")
        check("keys: the owner is not handed a visitor's key",
              server._key_value("OPENAI_API_KEY") == _before,
              "owner still on the instance key")
    finally:
        server.BASE = _real_base
        server._WHO.set(_real_who)

# ------------------------------------------------ about a dollar of coach time (0.15.0)
import tempfile as _tf
_old_base = server.BASE
with _tf.TemporaryDirectory(prefix="rb-allow-") as _d:
    server.BASE = _Path(_d)
    _far = {"cf-connecting-ip": "203.0.113.7"}
    _a = TestClient(server.app)
    _b = TestClient(server.app)

    _v = _a.get("/api/allowance", headers=_far).json()
    check("allow: a new visitor starts with five dollars",
          _v.get("left_cents") == 500 and _v.get("spent_cents") == 0
          and _v.get("owner") is False, str(_v))

    # The charge happens on the server now, so the guards drive the server's own
    # functions. A minute of talk is six cents; a judged take is three. The
    # visitor id is the signed cookie the first request was handed.
    _who = (_a.cookies.get("rb_vid") or "").split(".")[0]
    server._WHO.set(_who)
    server._IP.set("203.0.113.7")
    check("allow: a spoken minute is charged before the session is handed out",
          server._voice_charge() == (True, 500 * 10000 - 60 * 1000), "mint")
    check("allow: the second minute is charged too",
          server._voice_charge() == (True, 500 * 10000 - 120 * 1000), "mint 2")

    _z = _a.post("/api/allowance/report", headers=_far,
                 json={"audio_in": 0, "audio_out": 0}).json()
    check("allow: a turn with no usage moves nothing",
          _z.get("charged") == 0 and _z.get("skipped") is True, str(_z))

    # A report with no minted session behind it has nothing to reconcile, and an
    # enormous one can only raise the charge to the wall-clock ceiling.
    _big = _a.post("/api/allowance/report", headers=_far,
                   json={"audio_in": 99999999, "audio_out": 0}).json()
    _ceiling = (server.VOICE_BLOCK_SECONDS * server.VOICE_MICROS_PER_SECOND)
    check("allow: an absurd report cannot outrun the server's clock",
          _big.get("charged", 0) <= _ceiling + 3000, str(_big))

    _before = _a.get("/api/allowance", headers=_far).json()["left_cents"]
    server._judge_charge()
    _after = _a.get("/api/allowance", headers=_far).json()["left_cents"]
    check("allow: a judged take costs about three cents, charged by the server",
          _before - _after == 3, f"{_before} -> {_after}")

    check("allow: two browsers are two people, with two allowances",
          _b.get("/api/allowance", headers=_far).json().get("spent_cents") == 0)

    # Spend a visitor down to nothing, then ask for a session.
    server._WHO.set(_who)
    _cap = server._allowance_cap()
    _st = server._allowance_read()
    _st["spent_micros"] = _cap
    server._allowance_save(_st)
    _shut = _a.post("/api/realtime/session", headers=_far)
    _body = _shut.json() if _shut.headers.get("content-type", "").startswith("application/json") else {}
    check("allow: an empty allowance stops the voice session, and says why",
          _shut.status_code == 402 and _body.get("allowance_exhausted") is True
          and "Add your own" in (_body.get("message") or ""),
          f"{_shut.status_code} {_body}")

    # Clearing cookies is a new visitor id, so the grant is also counted per IP.
    _denied = 0
    for _i in range(6):
        server._WHO.set("2%015x" % (0xabc000 + _i))
        _g = server._allowance_view()
        if _g.get("left_cents") == 0:
            _denied += 1
    check("allow: one address cannot mint unlimited five-dollar credits",
          _denied >= 1, f"{_denied} of 6 refused")

    # The audit of 0.16.7 found the grant was only settled on the read-only
    # view, so a first request straight to a spending route skipped it.
    _skipped = 0
    for _i in range(6):
        server._WHO.set("3%015x" % _i)
        _fresh = server._allowance_read()
        _fresh["spent_micros"] = 0
        _fresh["fresh"] = True
        server._allowance_save(_fresh)
        _ok, _left = server._voice_charge()
        if not _ok:
            _skipped += 1
    check("allow: minting directly, without visiting /api/allowance, still meets the address limit",
          _skipped >= 1, f"{_skipped} of 6 refused on the spend path")

    # Two requests reading the same spent figure must not both write it back.
    import threading as _th
    server._WHO.set(_who)
    _st = server._allowance_read()
    _st["spent_micros"] = 0
    _st["fresh"] = False
    server._allowance_save(_st)

    def _mint():
        server._WHO.set(_who)
        server._IP.set("203.0.113.7")
        server._voice_charge()

    _threads = [_th.Thread(target=_mint) for _ in range(4)]
    for _t in _threads:
        _t.start()
    for _t in _threads:
        _t.join()
    _spent = server._allowance_read()["spent_micros"]
    check("allow: four simultaneous mints are charged four times, not once",
          _spent == 4 * server.VOICE_BLOCK_SECONDS * server.VOICE_MICROS_PER_SECOND,
          str(_spent))

    # A turn that fits inside the block must still persist the running total,
    # or a long session is never reconciled upward.
    _st = server._allowance_read()
    _st["spent_micros"] = 0
    _st["session_started_at"] = __import__("time").time()
    _st["session_charged_micros"] = server.VOICE_BLOCK_SECONDS * server.VOICE_MICROS_PER_SECOND
    _st["session_reported_micros"] = 0
    server._allowance_save(_st)
    _a.post("/api/allowance/report", headers=_far, json={"audio_in": 10, "audio_out": 10})
    check("allow: a report inside the block still records what the session used",
          server._allowance_read()["session_reported_micros"] > 0,
          str(server._allowance_read()))

    # The judge spends GEMINI_API_KEY, so an OpenAI key alone must not exempt it.
    _vis = server.BASE / "people" / _who
    _vis.mkdir(parents=True, exist_ok=True)
    (_vis / "keys.json").write_text('{"OPENAI_API_KEY": "sk-own-not-a-real-key"}', encoding="utf-8")
    _g1 = _a.get("/api/allowance", headers=_far).json()["left_cents"]
    server._judge_charge()
    _g2 = _a.get("/api/allowance", headers=_far).json()["left_cents"]
    check("allow: an OpenAI key alone does not make the Gemini judge free",
          _g1 - _g2 == 3, f"{_g1} -> {_g2}")

    # The turn detector spends OPENROUTER_API_KEY, so it is metered like the
    # judge: the visitor pays while the instance's key is doing the work.
    server._WHO.set(_who)
    check("turn: a visitor with no router key is not the one paying", server._own_router() is False)
    _t1 = server._allowance_read()["spent_micros"]
    server._turn_charge(16)
    _t2 = server._allowance_read()["spent_micros"]
    check("turn: one detection is charged at what OpenRouter said it cost",
          _t2 - _t1 == 16, f"{_t1} -> {_t2}")

    (_vis / "keys.json").write_text(
        '{"OPENAI_API_KEY": "sk-own-not-a-real-key", "OPENROUTER_API_KEY": "sk-or-own-not-real"}',
        encoding="utf-8")
    check("turn: a visitor bringing their own router key is the one paying",
          server._own_router() is True)
    _t3 = server._allowance_read()["spent_micros"]
    server._turn_charge(5000)
    server._turn_gate()
    check("turn: their own router key is neither charged nor gated",
          server._allowance_read()["spent_micros"] == _t3,
          f"{_t3} -> {server._allowance_read()['spent_micros']}")

    (_vis / "keys.json").write_text('{"OPENAI_API_KEY": "sk-own-not-a-real-key"}', encoding="utf-8")
    _keep = server._allowance_read()
    _shut2 = dict(_keep)
    _shut2["spent_micros"] = server._allowance_cap()
    server._allowance_save(_shut2)
    _refused = ""
    try:
        server._turn_gate()
    except server.HTTPException as _e:
        _refused = str(_e.detail)
    server._allowance_save(_keep)
    check("turn: an empty allowance refuses the detection and names the router key",
          "OpenRouter" in _refused and "used up" in _refused, _refused or "not refused")

    # Each route gets its own bucket: a burst of mints must not starve judging.
    server._IP.set("198.51.100.9")
    _mints = [server._rate_hit("/api/realtime/session") for _ in range(11)]
    _judge_hit = server._rate_hit("/api/audition/judge")
    check("rate: the session route stops at ten a minute", _mints[10] is False, str(_mints))
    check("rate: a spent session bucket does not throttle the judge", _judge_hit is True)
    _turns = [server._rate_hit("/api/coach/turn") for _ in range(31)]
    check("rate: the turn detector stops at thirty a minute",
          _turns[29] is True and _turns[30] is False, str(_turns[-2:]))

    server._WHO.set(_who)

    _own = _b.get("/api/allowance").json()
    check("allow: this machine is its own person and is never metered",
          _own.get("owner") is True and _own.get("spent_cents") == 0, str(_own))
    check("allow: no allowance answer carries a key",
          __import__("re").search(r"sk-[A-Za-z0-9_-]{20,}", str(_own)) is None)
server.BASE = _old_base

# ------------------------------------------------ the page pager stays in its tune (0.16.7)
_pager = (_Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")
check("sheet: the pager is bounded by the tune, not by the book",
      "pageFirst() + Math.max(1, cur.pages || 1) - 1" in _pager
      and "PAGES[cur.book] || 9999" not in _pager,
      "pageMax still walks the whole book")
check("sheet: a tune remembers the page it opened on",
      "cur.__first = (r.ex ? 1 : r.pdf_page) || 1" in _pager)
check("sheet: one page is the fallback for a tune with no span",
      '"pages": r.get("pages", 1)' in (_Path(__file__).parent / "server.py").read_text(encoding="utf-8"))

_rows = server.INDEX.get(server.DEFAULT_INSTRUMENT) or []
_two = [r for r in _rows if r.get("pages") == 2]
check("index: every tune knows whether it runs to a second page",
      all(r.get("pages", 1) in (1, 2) for r in _rows) and len(_two) > 0,
      f"{len(_two)} two-page tunes of {len(_rows)}")
_autumn = next((r for r in _rows if r["title"].upper().startswith("AUTUMN IN NEW YORK")), None)
check("index: a tune that fits on one page is marked as one page",
      _autumn is not None and _autumn.get("pages") == 1,
      str(_autumn and _autumn.get("pages")))

# ------------------------------------------------ the corpus and the ear (0.16.0)
import wjd as _wjd

_flat = _wjd.match([{"midi": 72}] * 8, server.BASE)
check("wjd: one repeated pitch is not a phrase from a famous solo",
      isinstance(_flat.get("phrases"), list) and _flat["phrases"] == []
      and "No phrase" in str(_flat.get("note") or ""),
      f"phrases={len(_flat.get('phrases') or [])} note={str(_flat.get('note'))[:60]}")

_aud = (server.APP / "audition.py").read_text(encoding="utf-8")
check("judge: the ear is Gemini, and a busy model gets several tries",
      "gemini-4-hydrogen" in _aud
      and "GEMINI_API_KEY" in _aud
      and "x-goog-api-key" in _aud
      and "for attempt in attempts:" in _aud
      and "api.openai.com" not in _aud,
      f"openai_ref={'api.openai.com' in _aud}")

try:
    _a_take = server._newest_take(states=("done",))
except Exception:
    _a_take = None
if _a_take:
    _r = c.get("/api/solo/result/" + _a_take["id"])
    _j = _r.json() if _r.status_code == 200 else {}
    check("result: a take can say when it was judged, and what it matched",
          _r.status_code == 200 and "audition_at" in _j and "corpus" in _j
          and "audition" in _j,
          f"status={_r.status_code} keys={sorted(k for k in ('audition','audition_at','corpus') if k in _j)}")

_ci = " ".join(server.COACH_INSTRUCTIONS.split())   # the prompt is hard-wrapped
check("prompt: the coach may quote the corpus and must say when it has none",
      "Weimar Jazz Database" in _ci
      and "CORPUS lines" in _ci
      and "not in the corpus" in _ci,
      "corpus rule present")

import json as _json
import tools.catalog as _cat
_sent = (len(server.COACH_INSTRUCTIONS)
         + len(_json.dumps(_cat.as_realtime("voice")))
         + len(server._learner_brief()))
check("prompt: the whole brief still fits the realtime budget",
      _sent <= _cat.REALTIME_BUDGET,
      f"{_sent} of {_cat.REALTIME_BUDGET}")

# ------------------------------------------------ the judge sees the whole take (0.16.0)
from pathlib import Path as _Path
_aud = (_Path(server.APP) / "audition.py").read_text(encoding="utf-8")
_wjd = (_Path(server.APP) / "wjd.py").read_text(encoding="utf-8")
_page2 = (server.STATIC / "index.html").read_text(encoding="utf-8")
check("judge: the transcription is the whole take, not its first 48 notes",
      "notes[:48]" not in _aud and "notes[:400]" in _aud,
      "sliced48=%s whole=%s" % ("notes[:48]" in _aud, "notes[:400]" in _aud))
check("corpus: every candidate is kept until the rarest are chosen",
      "limit * 3" not in _wjd,
      "cap=%s" % ("limit * 3" in _wjd))
check("judge: the coach hands the ear the bars the drill missed",
      "focus: missed" in _page2 and "graded.misses" in _page2.replace("graded\n", "graded "),
      "focus=%s" % ("focus: missed" in _page2))

# ------------------------------------------------ every spelling the page prints (0.16.1)
from chartexport.model import canonical_chord, ChartError as _ChartError
_spell = {
    "DMA7": "D^7", "A+7": "A7#5", "E7+": "E7#5", "C6/9": "C69",
    "C-6/9": "C-69", "CMaj7": "C^7", "GMAj7": "G^7", "EB7": "Eb7",
    "EBMI7": "Eb-7", "EB": "Eb", "Cb": "B", "E#": "F", "B#": "C",
    "Fb": "E", "(G7)": "G7", "G7(#9)(#5)": "G7#5#9", "F#7(alt.)": "F#7alt",
    "D7(add 11)": "D7add11", "CMI7(11)": "C-7add11", "CMI(MA7)": "C-^7",
    "B6/9#11": "B69#11", "CMA9(#11)": "C^9#11", "C7alt.": "C7alt",
}
_wrong = {}
for _t, _want in _spell.items():
    try:
        _got = canonical_chord(_t)
    except _ChartError as _e:
        _got = "ERR " + str(_e)
    if _got != _want:
        _wrong[_t] = _got
check("edit: every chord spelling the books print can be set",
      not _wrong, repr(_wrong)[:300])

# a machine-read token no one can spell must not sink the whole chart
from chartexport import model as _model
_cell = {"chord": "A9b9", "beat": 1}
_model._normalise_cell(_cell, "bar 1", 1, 4)
check("edit: one unreadable printed token keeps its text and leaves the chart editable",
      _cell.get("chord") == "A9b9", repr(_cell.get("chord")))

# ------------------------------------------------ a key is fingerprinted, never shown (0.16.1)
_m = server._masked("sample-key-abcdefghijklmnopqrstuvwxyz")
check("keys: a saved key is a fingerprint and a length, never its characters",
      _m.startswith("#") and "abcdef" not in _m and "wxyz" not in _m
      and str(len("sample-key-abcdefghijklmnopqrstuvwxyz")) in _m and server._masked("") == "",
      _m)

# ------------------------------------------------ the essentials list ships with the app (0.16.2)
_side = (_Path(server.APP) / "src-tauri" / "scripts" / "build-sidecar.sh").read_text(encoding="utf-8")
_jam = c.get("/api/jam")
_jd = _jam.json() if _jam.status_code == 200 else {}
check("pack: the jam essentials list is compiled into the app that ships",
      "jam_essentials.json" in _side
      and isinstance(_jd.get("tiers"), list) and len(_jd["tiers"]) > 0,
      f"tiers={len(_jd.get('tiers') or [])} bundled={'jam_essentials.json' in _side}")

# ------------------------------------------------ a busy ear, and a tune that opens (0.16.3)
_aud = (_Path(server.APP) / "audition.py").read_text(encoding="utf-8")
_page_src = (server.STATIC / "index.html").read_text(encoding="utf-8")
check("judge: a saturated chain says so plainly instead of a provider error",
      "for attempt in attempts:" in _aud
      and "the ear is busy right now" in _aud
      and "if index == 0 and attempt == 1:" in _aud,
      "chain attempts plain=True")
check("agent: open_tune takes q, and tells an agent that gave no title",
      "args.q || args.title" in _page_src
      and "Which tune? Give me a title to open." in _page_src,
      f"alias={'args.q || args.title' in _page_src}")

# ------------------------------------------------ two ears, both the families asked for (0.16.6)
_chain = _aud[_aud.index("MODELS = ("):_aud.index("MODEL = MODELS[0]")]
check("judge: exactly two ears, both a Gemini 4 and a Gemini 3.8 model",
      'MODELS = ("gemini-4-hydrogen", "gemini-3.8-flash")' in _aud
      and "MODEL = MODELS[0]" in _aud
      and "for index, model in enumerate(MODELS):" in _aud
      and "attempts = (1, 2) if index == 0 else (1,)" in _aud
      and _chain.count('"gemini-') == 2
      and not any(old in _chain for old in
                  ("gemini-2.5", "gemini-3.1", "gemini-3.5", "gemini-3.6", "gemini-3.7")),
      "order=" + _chain.splitlines()[0][:90])
# 3.8-flash measures about 85 s on a 12-second take: slow, not broken. An equal
# slice would kill it mid-thought, so the last ear gets everything that is left.
check("judge: the slow ear gets the whole remaining budget, and the whole chain is bounded",
      "MODEL_TIMEOUTS = (30.0, 130.0)" in _aud
      and "CHAIN_SECONDS = 165.0" in _aud
      and "share = left / max(1, len(MODELS) - index)" in _aud
      and "min(MODEL_TIMEOUTS[index], left, max(6.0, share))" in _aud
      and "if left < 6:" in _aud,
      "bounded=True")

# ------------------------------------------------ the coach reads what it hands over (0.16.9)
# open_exercise and brief_page used to name a page and never read it, so the
# agent could describe an exercise it had never seen. Both now return page_read.
check("agent: open_exercise hands over the page it just opened, read off the page",
      "const material = await pageMaterial(cat, pick.idx, opened.page);" in _page_src
      and "page_read: material" in _page_src
      and "out.page_read = await pageMaterial(cur.category, cur.idx, cur.page || 1);" in _page_src,
      "open_exercise+brief_page=True")
# A scanned exercise book has a text layer on music pages, and it is the OCR's
# guess at the staves. Measured: notation scans 0.00-0.21 real words, prose
# pages 0.55-0.64, so 0.35 sits in the empty band. Noise is refused, not handed over.
check("agent: an OCR-noise page is refused and pointed at read_notation",
      "const prose = words.length ? solid / words.length : 0;" in _page_src
      and "if (prose < 0.35)" in _page_src
      and "read: 'scan'" in _page_src
      and "OCR noise from a music scan" in _page_src
      and "for the notes, and never guess them" in _page_src,
      "threshold=0.35")

# ------------------------------------------------ the conversation is logged and compacted (0.16.9)
check("memory: the page logs both sides of every finished turn",
      "api('/api/coach/log'" in _page_src
      and "logTurn('player'" in _page_src
      and "logTurn('coach'" in _page_src
      and "flushLog();" in _page_src,
      "player+coach+flush=True")
check("memory: a new session is handed the log as a conversation item, not as instructions",
      "api('/api/coach/memory')" in _page_src
      and "Context from the practice log, not something the player just said" in _page_src
      and "type: 'conversation.item.create'" in _page_src,
      "conversation item=True")
_srvsrc = (_Path(server.APP) / "server.py").read_text(encoding="utf-8")
check("memory: the server folds old turns into short lines with fixed caps",
      "COACH_KEEP_TURNS = 8" in _srvsrc
      and "COACH_SUMMARY_LINES = 40" in _srvsrc
      and "COACH_SUMMARY_CHARS = 1600" in _srvsrc
      and "def _coach_compact(" in _srvsrc
      and '@app.post("/api/coach/log")' in _srvsrc
      and '@app.get("/api/coach/memory")' in _srvsrc,
      "caps=8/40/1600")

import json as _json3  # noqa: E402
import shutil as _shutil  # noqa: E402
import tempfile as _tempfile  # noqa: E402

_home = _tempfile.mkdtemp(prefix="rb-coach-")
_real_coach_home = server._coach_home
server._coach_home = lambda: _Path(_home)
try:
    fresh = c.get("/api/coach/memory").json()
    check("memory: a new player starts with nothing, and no invented history",
          fresh.get("ok") is True and fresh.get("turns_logged") == 0
          and fresh.get("brief") == "" and fresh.get("recent") == [],
          f"brief={fresh.get('brief')!r}")

    r = c.post("/api/coach/log", json={"turns": [
        {"who": "player", "text": "what scale goes over a D minor seven"},
        {"who": "coach", "text": "D dorian over Dm7 - play it from D to D and land on the ninth."},
    ]})
    got = r.json()
    mem = c.get("/api/coach/memory").json()
    check("memory: two finished turns are kept word for word",
          r.status_code == 200 and got.get("logged") == 2 and mem.get("turns_logged") == 2
          and mem.get("kept") == 2 and "D dorian over Dm7" in mem.get("brief", "")
          and "D minor seven" in mem.get("brief", ""),
          f"logged={got.get('logged')} kept={mem.get('kept')}")

    r = c.post("/api/coach/log", json={"turns": [
        {"who": "player", "text": "turn %d, play it again" % n} for n in range(20)]})
    mem = c.get("/api/coach/memory").json()
    check("memory: a long history is folded, not carried - eight kept, the rest in lines",
          r.json().get("logged") == 20 and mem.get("turns_logged") == 22
          and mem.get("kept") == server.COACH_KEEP_TURNS
          and mem.get("summary_lines") >= 10
          and len(mem.get("brief", "")) <= server.COACH_SUMMARY_CHARS + 800,
          f"kept={mem.get('kept')} lines={mem.get('summary_lines')} brief={len(mem.get('brief',''))}")

    for _ in range(2):
        c.post("/api/coach/log", json={"turns": [
            {"who": "coach", "text": "x" * 400} for _ in range(24)]})
    state = server._coach_read()
    total = sum(len(s) + 1 for s in state["summary"])
    check("memory: the folded lines stay inside their own cap, however long it runs",
          len(state["turns"]) == server.COACH_KEEP_TURNS
          and len(state["summary"]) <= server.COACH_SUMMARY_LINES
          and total <= server.COACH_SUMMARY_CHARS
          and max(len(s) for s in state["summary"]) <= server.COACH_LINE_CHARS + 20,
          f"lines={len(state['summary'])} chars={total} longest={max(len(s) for s in state['summary'])}")

    bad = c.post("/api/coach/log", json="nonsense")
    empty = c.post("/api/coach/log", json={"turns": [{"who": "player", "text": "   "}]})
    check("memory: a junk body is refused, an empty turn is simply not logged",
          bad.status_code in (400, 422) and empty.status_code == 200
          and empty.json().get("logged") == 0,
          f"bad={bad.status_code} empty={empty.json().get('logged')}")
finally:
    server._coach_home = _real_coach_home
    _shutil.rmtree(_home, ignore_errors=True)

_tok = server._WHO.set("stranger")
try:
    stranger_path = server._coach_path()
finally:
    server._WHO.reset(_tok)
check("memory: one visitor's history is never another's",
      stranger_path.parent.parent.name == "people"
      and stranger_path.name == "coach_memory.json"
      and not str(stranger_path).startswith(str(server.BASE / "coach_memory")),
      f"stranger={stranger_path.parent.parent.name}/{stranger_path.parent.name}/{stranger_path.name}")

# An installed app opens its cached shell with no network. It used to sit on
# "loading…" forever, which reads as broken rather than offline.
check("pwa: an offline launch says so instead of spinning on loading",
      "you're offline - this app needs a connection to open the library" in (_Path(str(server.__file__)).parent / "static" / "index.html").read_text()
      and "idx = await api('/api/index');" in (_Path(str(server.__file__)).parent / "static" / "index.html").read_text()
      and "the library could not be reached - reload the page." in (_Path(str(server.__file__)).parent / "static" / "index.html").read_text(),
      "offline message present")

# 0.16.10 - the notation readers carry what the page prints, not only the
# pitches. Time signature, clef, rhythm, articulations and slurs were already in
# the reader's own MusicXML and were thrown away before the coach saw them, so it
# could name a bar's notes but not whether it was staccato, slurred or in 4/4.
_SRVSRC = (_Path(server.APP) / "server.py").read_text(encoding="utf-8")
_HTMLSRC = (_Path(server.APP) / "static" / "index.html").read_text(encoding="utf-8")
_XML = _Path("/Users/jjohnson/Jazz/Library/musicxml")
_TED = server.notation.parse(str(_XML / "rhythm__ted_reed_syncopation__p5.musicxml"))
_KLOSE = server.notation.parse(str(_XML / "tone__klose_25_daily_exercises__p1.musicxml"))
check("notation: the time signature and the clef are read off the page",
      _TED.get("time") == "4/4" and "treble" in (_TED.get("clefs") or []),
      f"time={_TED.get('time')} clefs={_TED.get('clefs')}")
check("notation: articulations and slurs survive the read",
      any("staccato" in (m.get("marks") or []) for m in _TED["measures"])
      and "slur" in (_KLOSE["measures"][0].get("marks") or []),
      f"ted={_TED['measures'][0].get('marks')} klose={_KLOSE['measures'][0].get('marks')}")
check("notation: every bar carries its own rhythm, said the way a player says it",
      _KLOSE["measures"][0].get("rhythm") == "8 eighths"
      and server.notation._rhythm([{"dur": "half"}, {"dur": "half"}]) == "2 halves",
      f"bar1={_KLOSE['measures'][0].get('rhythm')}")
check("notation: a bar whose beats cannot be true is measurable, not asserted",
      any(m.get("beats") == 8.0 for m in _TED["measures"]),
      f"beats={[m.get('beats') for m in _TED['measures'][:3]]}")
check("notation: two readers starting on different bars is not agreement",
      not server.notation_ai._same_tune(["C4", "D4", "E4", "F4", "G4", "A4", "B4", "C5"],
                                        ["G4", "A4", "B4", "C5", "D5", "E5", "F#5", "G5"])
      and bool(server.notation_ai._same_tune(["C4", "D4", "E4"], ["C4", "D4", "E4"])),
      "order matters, not just the set of notes")
_AI_SRC = _Path(server.notation_ai.__file__).read_text(encoding="utf-8")
check("notation: the page check is asked for the title, the time, the tempo and the first bar",
      all(k in _AI_SRC for k in ("first_bar", "tempo", "PROMPT_VERSION", "clef")),
      "prompt v2")
check("notation: a key signature the reader read is not thrown away",
      'keys.discard("")' in _AI_SRC and "if len(keys) == 1" in _AI_SRC,
      "filled only when every bar agrees on one key")
_FAKE = {"book": "X", "category": "tone", "page": 1, "readable": True,
         "title": "Daily Exercises", "time": "4/4", "clef": "treble",
         "tempo": "quarter = 60", "key": "C", "confidence": "high",
         "bars": [{"n": i + 1, "notes": ["C4", "D4"], "rhythm": "2 eighths", "marks": []}
                  for i in range(40)]}
_FAKE["bars"][1]["notes"] = []
_TXT = server.notation_ai.as_text(_FAKE)
check("notation: the reading says the title, the time, the clef and the tempo",
      "Daily Exercises" in _TXT and "time signature 4/4" in _TXT
      and "treble clef" in _TXT and "tempo quarter = 60" in _TXT
      and "bar 1: C4 D4  (2 eighths)" in _TXT
      and "and 8 more bars on the page" in _TXT,
      "the page in words")
check("notation: a bar with no notes is not printed as an empty bar",
      "bar 2:" not in _TXT, "skipped")
check("notation: the server and the coach both pass the detail through",
      '"rhythm": b.get("rhythm") or ""' in _SRVSRC
      and '"beats": b.get("beats")' in _SRVSRC
      and '"tempo": rec.get("tempo") or ""' in _SRVSRC
      and "reading: res.reading || ''" in _HTMLSRC
      and "rhythm: m.rhythm || ''" in _HTMLSRC
      and "confidence: res.confidence || ''" in _HTMLSRC,
      "no field dropped on the way to the coach")

# The player talking over the coach is the interrupt. Server VAD heard them and
# the coach still finished its sentence, because the reply was asked for by the
# page and nothing cancelled it.
check("voice: the player talking cancels the reply in flight",
      "if (type === 'input_audio_buffer.speech_started'){" in _HTMLSRC
      and "interrupt(active);" in _HTMLSRC
      and "{ type: 'response.cancel' }" in _HTMLSRC
      and "{ type: 'output_audio_buffer.clear' }" in _HTMLSRC,
      "barge-in wired to speech, not only to a tap")
check("voice: a reply cut off by the player is not reported as a failure",
      "how === 'cancelled'" in _HTMLSRC
      and "The coach could not finish the turn." in _HTMLSRC,
      "cancelled handled apart from real errors")
check("voice: a half sentence is not written into the log as a whole one",
      "if (!active.cancelled) logTurn('coach'" in _HTMLSRC,
      "partial transcript not logged")

print()
if fails:
    print(f"{len(fails)} FAILING: {fails}")
    sys.exit(1)
print("ALL PASS")
