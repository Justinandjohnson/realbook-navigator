#!/usr/bin/env python3
"""RealBook bridge: an MCP server (stdio, standard library only) that lets an
agent use RealBook Navigator - 1517 jazz standards across the Real Books, each
with the chord changes machine-read off the printed page.

By default it talks to the public app at https://realbook.lyokoandco.com, so it
works on any machine with nothing installed. Set REALBOOK_URL to the app on your
own Mac (http://127.0.0.1:8900) to also drive its window: opening it, running
the app's own coach actions on it, and attaching a recording from this Mac.

It only talks to the app over HTTP. It never edits the app's files, so it keeps
working while the app itself is being developed; new GET endpoints the app adds
are reachable through realbook_api_get without changing this file.
"""
import base64
import json
import mimetypes
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get("REALBOOK_URL", "https://realbook.lyokoandco.com").rstrip("/")
VERSION = "0.12.0"
AUDIO_EXT = {".mp3", ".m4a", ".wav", ".aif", ".aiff", ".flac", ".ogg", ".aac",
             ".mp4", ".mov", ".m4v", ".webm"}
MAX_UPLOAD = 200 * 1024 * 1024
INSTRUMENTS = ["Eb", "Bb", "C", "BassClef"]

# A window can only be driven on the machine running the app. Everything that
# reads the books works from anywhere, which is the point of the public default.
_HERE = urllib.parse.urlsplit(BASE).hostname or ""
LOCAL = _HERE in ("127.0.0.1", "localhost", "::1")
_NOT_LOCAL = (
    "this bridge is pointed at %s, which is not the app on this Mac, so there is no "
    "window to open or drive. Reading works as it is: realbook_status, realbook_find_tune, "
    "realbook_changes, realbook_chart_image, realbook_song_plan, realbook_lesson_plan, "
    "realbook_jam_essentials, realbook_curriculum, realbook_library_search and "
    "realbook_api_get. To drive a window, install RealBook Navigator and set "
    "REALBOOK_URL=http://127.0.0.1:8900." % BASE)


class AppError(Exception):
    pass


# Cloudflare in front of the public app refuses urllib's default user agent
# with a 403 (error code 1010), so every request names itself.
UA = "realbook-mcp/" + VERSION


def _open(url, data=None, headers=None, timeout=30):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h,
                                 method="POST" if data is not None else "GET")
    return urllib.request.urlopen(req, timeout=timeout)


def _get(path, params=None, raw=False, timeout=30):
    q = {k: v for k, v in (params or {}).items() if v not in (None, "")}
    url = BASE + path + (("?" + urllib.parse.urlencode(q)) if q else "")
    try:
        with _open(url, timeout=timeout) as r:
            body = r.read()
            ctype = r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        try:
            detail = json.loads(detail).get("detail", detail)
        except Exception:
            pass
        raise AppError(f"the app answered {e.code}: {detail}")
    except (urllib.error.URLError, OSError) as e:
        raise AppError(
            f"can't reach RealBook Navigator at {BASE} ({getattr(e, 'reason', e)}). "
            "Is it running? Start it with: launchctl kickstart -k gui/$(id -u)/com.jjohnson.realbook")
    if raw:
        return body, ctype
    try:
        return json.loads(body)
    except Exception:
        return {"text": body.decode("utf-8", "replace")[:4000]}


def _post_file(path, data, name, timeout=120):
    req_headers = {"X-File-Name": name, "Content-Type": "application/octet-stream"}
    try:
        with _open(BASE + path, data=data, headers=req_headers, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise AppError(f"the app answered {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")
    except (urllib.error.URLError, OSError) as e:
        raise AppError(f"can't reach RealBook Navigator at {BASE} ({getattr(e, 'reason', e)})")


def _post_json(path, body, timeout=70):
    req_headers = {"Content-Type": "application/json", "X-RealBook-Remote": "1"}
    try:
        with _open(BASE + path, data=json.dumps(body).encode(), headers=req_headers, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        try:
            detail = json.loads(detail).get("detail", detail)
        except Exception:
            pass
        if e.code == 404 and path.startswith("/api/remote"):
            raise AppError("this version of the app has no remote control yet - merge the feat/claude-remote "
                           "branch (RealBook Navigator v0.3.0+) and restart the app")
        raise AppError(f"the app answered {e.code}: {detail}")
    except (urllib.error.URLError, OSError) as e:
        raise AppError(f"can't reach RealBook Navigator at {BASE} ({getattr(e, 'reason', e)})")


def tune_key(title):
    """Same rule as the app's own tuneKey(): the key a tune's recording is filed under."""
    s = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")[:63]
    return s or "untitled"


def _inst(v):
    v = v or "Eb"
    if v not in INSTRUMENTS:
        raise AppError(f"instrument must be one of {INSTRUMENTS} (alto sax = Eb)")
    return v


def _first_match(title, instrument):
    res = _get("/api/search", {"q": title, "inst": instrument, "limit": 5}).get("results") or []
    if not res:
        raise AppError(f"no tune matching {title!r} in the books")
    return res[0], res


# ------------------------------------------------- start the app, open its window
LAUNCH_LABEL = os.environ.get("REALBOOK_LAUNCHD", "com.jjohnson.realbook")
_NO_WINDOW = ("isn't open in a window", "didn't answer", "can't reach")
_FOCUS = """tell application "Google Chrome"
  set found to false
  repeat with w in windows
    set i to 0
    repeat with t in tabs of w
      set i to i + 1
      if URL of t starts with "%(base)s" then
        set active tab index of w to i
        set index of w to 1
        if %(reload)s then tell t to reload
        set found to true
        exit repeat
      end if
    end repeat
    if found then exit repeat
  end repeat
  if %(open)s and not found then open location "%(base)s/"
  activate
end tell"""


def _reachable():
    try:
        _get("/api/index", timeout=3)
        return True
    except AppError:
        return False


def _start_app(wait=45):
    """Start RealBook (its LaunchAgent) if it isn't answering; wait until it is."""
    if _reachable():
        return False
    try:
        subprocess.run(["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/{LAUNCH_LABEL}"],
                       capture_output=True, timeout=20)
    except Exception:
        pass
    t0 = time.time()
    while time.time() - t0 < wait:
        if _reachable():
            return True
        time.sleep(1)
    raise AppError(f"RealBook Navigator didn't start (launchd label {LAUNCH_LABEL}); "
                   f"check ~/Library/LaunchAgents/{LAUNCH_LABEL}.plist")


def _browser(reload, open_new=True):
    try:
        r = subprocess.run(["osascript", "-e", _FOCUS % {"base": BASE, "reload": "true" if reload else "false", "open": "true" if open_new else "false"}],
                           capture_output=True, timeout=20)
        if r.returncode == 0:
            return
    except Exception:
        pass
    if open_new:
        subprocess.run(["open", BASE + "/"], capture_output=True, timeout=20)


def _wait_ready(wait):
    t0 = time.time()
    rs = _remote_status()
    while not rs.get("ready") and time.time() - t0 < wait:
        time.sleep(1)
        rs = _remote_status()
    return rs


def _open_window(wait=25):
    """Make sure the app runs AND a window is open and connected: start it, then
    bring its Chrome tab to the front (or open one), reloading a stale tab."""
    if not LOCAL:
        raise AppError(_NOT_LOCAL)
    started = _start_app()
    rs = _remote_status()
    if rs.get("ready") and not started:
        _browser(reload=False, open_new=False)
        return {**rs, "started": False}
    _browser(reload=started)
    rs = _wait_ready(wait // 2)
    if not rs.get("ready"):
        _browser(reload=True)
        rs = _wait_ready(wait)
    if not rs.get("ready"):
        raise AppError(f"opened {BASE} in the browser but the page never connected; "
                       "check the tab for an error, then try again")
    return {**rs, "started": started}


def t_open(_):
    return _open_window()


# ---------------------------------------------------------------- tools

def _remote_status():
    try:
        return _get("/api/remote/status")
    except AppError as e:
        return {"ready": False, "detail": str(e)}


def t_status(_):
    opened = None
    try:
        opened = _open_window()
    except AppError as e:
        opened = {"error": str(e)}
    idx = _get("/api/index")
    out = {"app": BASE, "running": True, "instrument": idx.get("instrument"),
           "tunes_indexed": idx.get("total"), "books": idx.get("books"),
           "instruments": idx.get("instruments")}
    # Which horn the player says they play, and where they got to. The app is
    # instrument-first now: this is the choice the shelf and the drills follow,
    # so an outside agent reads it rather than inferring a key from the edition.
    try:
        out["learner"] = _get("/api/coach/learner")
    except AppError as e:
        out["learner"] = str(e)
    try:
        out["chord_reads"] = _get("/api/harmony")
    except AppError as e:
        out["chord_reads"] = str(e)
    try:
        tools = _get("/api/coach/tools").get("tools") or []
        out["app_coach_tools"] = [t["name"] for t in tools]
        rs = _remote_status()
        out["remote_control"] = rs
        out["note"] = ("app_coach_tools drive the app's screen. Call them with realbook_do when "
                       "remote_control.ready is true (an app window is open); realbook_actions gives their arguments.")
    except AppError:
        pass
    return out


def t_find(a):
    inst = _inst(a.get("instrument"))
    res = _get("/api/search", {"q": a["title"], "inst": inst, "limit": a.get("limit", 8)})
    for r in res.get("results") or []:
        r["tune_key"] = tune_key(r["title"])
    return res


def t_changes(a):
    inst = _inst(a.get("instrument"))
    book, page = a.get("book"), a.get("page")
    hit = None
    if not (book and page):
        if not a.get("title"):
            raise AppError("give a title, or book + page")
        hit, _ = _first_match(a["title"], inst)
        book, page = hit["book"], hit["pdf_page"]
    params = {"instrument": inst, "key": a.get("key")}
    if inst != "Eb":
        params["title"] = a.get("title") or (hit or {}).get("title")
    d = _get(f"/api/changes/{book}/{int(page)}", params)
    d["chart"] = {"book": book, "pdf_page": int(page), "instrument": inst,
                  "printed_page": (hit or {}).get("printed_page"),
                  "book_label": (hit or {}).get("book_label")}
    d["caution"] = ("Machine-read chord list (unique chords in reading order, not bar by bar). "
                    "Look at the chart image (realbook_chart_image) to get bars, form and "
                    "repeats before treating it as a bar-by-bar layout. key_detected is the app's "
                    "guess from that list and can be wrong; trust the chart.")
    return d


def t_chart_image(a):
    inst = _inst(a.get("instrument"))
    book, page = a.get("book"), a.get("page")
    hit = None
    if not (book and page):
        hit, _ = _first_match(a["title"], inst)
        book, page = hit["book"], hit["pdf_page"]
    dpi = max(80, min(int(a.get("dpi") or 110), 300))
    body, ctype = _get(f"/api/chart/{inst}/{book}/{int(page)}", {"dpi": dpi}, raw=True)
    saved = None
    if a.get("save_to"):
        p = os.path.expanduser(a["save_to"])
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        with open(p, "wb") as f:
            f.write(body)
        saved = p
    meta = {"book": book, "pdf_page": int(page), "instrument": inst, "dpi": dpi,
            "title": (hit or {}).get("title"), "printed_page": (hit or {}).get("printed_page"),
            "saved_to": saved, "bytes": len(body)}
    return [{"type": "text", "text": json.dumps(meta)},
            {"type": "image", "data": base64.b64encode(body).decode(), "mimeType": ctype or "image/png"}]


def t_songplan(a):
    return _get("/api/songplan", {"title": a.get("title"), "book": a.get("book"),
                                  "page": a.get("page"), "part": a.get("part"),
                                  "instrument": _inst(a.get("instrument"))})


def t_plan(a):
    # An empty plan is not an answer: say what the plan is built from, so a
    # caller that guessed a title is told to pass a key or a topic instead.
    if not (a.get("topic") or a.get("key")):
        raise ValueError("give a topic (a style or skill, e.g. 'bebop') or a key "
                         "(e.g. 'F minor') - the plan is built from one of them")
    out = _get("/api/plan", {"topic": a.get("topic"), "key": a.get("key"),
                             "level": a.get("level"), "instrument": a.get("instrument")})
    if isinstance(out, dict) and not (out.get("songs") or out.get("scales") or out.get("steps")):
        raise ValueError("%r matched nothing in the app's plan - try a key like "
                         "'F minor', or a topic like 'bebop' or 'ballad'"
                         % (a.get("topic") or a.get("key")))
    return out


def t_jam(_):
    return _get("/api/jam")


def t_curriculum(_):
    return _get("/api/coach/curriculum")


def t_library(a):
    return _get("/api/library/search", {"q": a["query"], "cat": a.get("cat"),
                                        "book": a.get("book"), "limit": a.get("limit", 8)})


def t_recording(a):
    return _get("/api/audio/" + urllib.parse.quote(tune_key(a["title"])))


def t_attach(a):
    # A recording is the player's own file. Against the public app this would
    # upload it to somebody else's machine, so it only runs on your own.
    if not LOCAL:
        raise AppError(_NOT_LOCAL)
    path = os.path.expanduser(a["file_path"])
    if not os.path.isfile(path):
        raise AppError(f"no file at {path} on this Mac")
    ext = os.path.splitext(path)[1].lower()
    if ext not in AUDIO_EXT:
        raise AppError(f"{ext or 'that file'} isn't an audio or video file the player can use")
    size = os.path.getsize(path)
    if size > MAX_UPLOAD:
        raise AppError("the app takes recordings up to 200 MB")
    key = tune_key(a["title"])
    before = _get("/api/audio/" + urllib.parse.quote(key))
    if before.get("present") and not a.get("replace"):
        return {"attached": False, "tune_key": key, "existing": before,
                "note": "This tune already has a recording. Ask the user, then call again with replace=true."}
    with open(path, "rb") as f:
        data = f.read()
    res = _post_file("/api/audio/" + urllib.parse.quote(key), data, os.path.basename(path))
    res["replaced"] = bool(before.get("present"))
    res["open_in_app"] = f"{BASE}  (Find a tune: {a['title']})"
    return res


def t_actions(a):
    tools = _get("/api/coach/tools").get("tools") or []
    want = a.get("names")
    if want:
        tools = [t for t in tools if t["name"] in want]
    return {"remote_control": _remote_status(), "actions": tools,
            "how": "Run any of these on the open app window with realbook_do(tool, args)."}


def t_do(a):
    tool = a["tool"]
    args = a.get("args") or {}
    if not isinstance(args, dict):
        raise AppError("args must be an object")
    body = {"tool": tool, "args": args, "timeout": a.get("timeout") or 20}
    try:
        return _post_json("/api/remote/command", body)
    except AppError as e:
        if not any(m in str(e) for m in _NO_WINDOW):
            raise
    _open_window()
    return _post_json("/api/remote/command", body)


def t_do_many(a):
    out = []
    for step in a["steps"]:
        try:
            r = t_do({"tool": step["tool"], "args": step.get("args") or {}, "timeout": step.get("timeout")})
            out.append({"tool": step["tool"], "result": r.get("result")})
            res = r.get("result")
            if a.get("stop_on_error") and isinstance(res, dict) and res.get("ok") is False:
                break
        except AppError as e:
            out.append({"tool": step["tool"], "error": str(e)})
            break
    return {"steps": out}


def t_api_get(a):
    path = a["path"]
    if not path.startswith("/api/") or ".." in path:
        raise AppError("path must start with /api/")
    body, ctype = _get(path, a.get("params") or {}, raw=True)
    if ctype.startswith("image/"):
        return [{"type": "image", "data": base64.b64encode(body).decode(), "mimeType": ctype}]
    if "json" in ctype:
        return json.loads(body)
    return {"content_type": ctype, "bytes": len(body),
            "text": body[:6000].decode("utf-8", "replace") if ctype.startswith("text") else None}


def t_openapi(_):
    spec = _get("/openapi.json")
    paths = spec.get("paths") or {}
    return {"endpoints": [
        {"path": p, "methods": sorted(m.upper() for m in ops),
         "summary": next(((op.get("summary") or op.get("description") or "")[:160]
                          for op in ops.values()), "")}
        for p, ops in sorted(paths.items())]}


S = lambda **p: {"type": "object", "properties": p}
STR = {"type": "string"}
INT = {"type": "integer"}
INST = {"type": "string", "enum": INSTRUMENTS, "description": "Book edition / written pitch. Alto sax = Eb (default)."}

TOOLS = [
    ("realbook_open", "Start RealBook Navigator if it isn't running and bring its window to the front in Chrome (opening or reloading the tab as needed), then wait until Claude can drive it. realbook_do and realbook_status do this on their own when the window is missing.", S(), t_open),
    ("realbook_status", "Start RealBook Navigator and open its window if needed, then report what it holds (books, chord reads, the app's own coach tools).", S(), t_status),
    ("realbook_find_tune", "Find a tune in the Real Books (RB1-2, New Real Book 1-3). Returns book, printed page, pdf_page and tune_key.",
     {**S(title=STR, instrument=INST, limit=INT), "required": ["title"]}, t_find),
    ("realbook_changes", "A tune's chord changes as machine-read from the user's own Real Book page, in the written pitch of an instrument (alto = Eb), with the key worked out from the chords. Give a title, or book + page (pdf_page).",
     S(title=STR, book=STR, page=INT, instrument=INST, key={"type": "string", "description": "optional concert key to move the changes into"}), t_changes),
    ("realbook_chart_image", "The printed Real Book page as an image, to read bars, form, repeats and endings yourself. Optional save_to writes the PNG to a path on this Mac.",
     S(title=STR, book=STR, page=INT, instrument=INST, dpi=INT, save_to=STR), t_chart_image),
    ("realbook_song_plan", "The app's lesson for one tune (key, scale, fingerings, drills); part narrows it (e.g. 'bridge').",
     S(title=STR, book=STR, page=INT, part=STR, instrument=INST), t_songplan),
    ("realbook_lesson_plan", "The app's lesson plan for a key or topic: songs in that key, scales, exercises and book pages.",
     S(topic=STR, key=STR, level=STR, instrument=STR), t_plan),
    ("realbook_jam_essentials", "The tiered list of tunes most called at jam sessions.", S(), t_jam),
    ("realbook_curriculum", "The app's learning path: levels, skills (why/how/check) and songs.", S(), t_curriculum),
    ("realbook_library_search", "Full-text search of the practice library books; returns quoted passages with book and page.",
     {**S(query=STR, cat=STR, book=STR, limit=INT), "required": ["query"]}, t_library),
    ("realbook_recording_status", "Whether a tune already has a recording attached in the app.",
     {**S(title=STR), "required": ["title"]}, t_recording),
    ("realbook_attach_recording", "Attach an audio/video file that is on this Mac as a tune's practice recording in the app (one per tune; slow-down, loops and bar maps then work on it). Refuses to replace an existing recording unless replace=true - ask the user first.",
     {**S(title=STR, file_path={"type": "string", "description": "absolute path on this Mac"}, replace={"type": "boolean"}),
      "required": ["title", "file_path"]}, t_attach),
    ("realbook_actions", "The app's own coach actions (open tunes, play/loop/slow the recording, band, metronome, tuner, chart notes and highlights, practice log, lesson views...) with their arguments, and whether an app window is open to run them.",
     S(names={"type": "array", "items": STR, "description": "optional: only these actions"}), t_actions),
    ("realbook_do", "Run one coach action on the user's open RealBook window, live - the same actions the app's voice coach has (see realbook_actions for names and args). The window shows 'Claude: <action>' each time. Returns the app's own answer; ok:false answers say what's missing (e.g. no bar map yet).",
     {**S(tool=STR, args={"type": "object"}, timeout=INT), "required": ["tool"]}, t_do),
    ("realbook_do_steps", "Run several coach actions in order on the open window (e.g. set up a lesson: open_tune, set_speed, count_in, metronome). Stops at a connection error, or at the first ok:false if stop_on_error.",
     {**S(steps={"type": "array", "items": {"type": "object"}}, stop_on_error={"type": "boolean"}),
      "required": ["steps"]}, t_do_many),
    ("realbook_api_endpoints", "List every endpoint the running app exposes (picks up new features as the app grows).", S(), t_openapi),
    ("realbook_api_get", "Call any read-only GET endpoint of the app, e.g. /api/keydrill with params {key:'D minor'}. Use realbook_api_endpoints to see what exists.",
     {**S(path=STR, params={"type": "object"}), "required": ["path"]}, t_api_get),
]
BY_NAME = {t[0]: t for t in TOOLS}


def _tool_list():
    return [{"name": n, "description": d, "inputSchema": s} for n, d, s, _ in TOOLS]


def _content(result):
    if isinstance(result, list):
        return result
    return [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=1)[:60000]}]


def handle(msg):
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": params.get("protocolVersion", "2024-11-05"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "realbook", "version": VERSION},
            "instructions": (
                "RealBook Navigator: 1517 jazz standards across the Real Books (RB1-2, "
                "New Real Book 1-3), each with chord changes read off the printed page, "
                "in an instrument's own edition. Alto sax reads the Eb edition. "
                + ("The app is on this Mac, so its window can also be driven with realbook_do."
                   if LOCAL else
                   "This bridge is on the public app, so every reading tool works and the "
                   "window tools say plainly why they cannot."))}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": _tool_list()}}
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if name not in BY_NAME:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {name}"}}
        try:
            return {"jsonrpc": "2.0", "id": mid, "result": {"content": _content(BY_NAME[name][3](args))}}
        except AppError as e:
            return {"jsonrpc": "2.0", "id": mid, "result": {"isError": True, "content": [{"type": "text", "text": str(e)}]}}
        except KeyError as e:
            return {"jsonrpc": "2.0", "id": mid, "result": {"isError": True, "content": [{"type": "text", "text": f"missing argument {e}"}]}}
        except Exception as e:  # keep the server alive on any one bad call
            return {"jsonrpc": "2.0", "id": mid, "result": {"isError": True, "content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}]}}
    if mid is None:  # notification
        return None
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        out = handle(msg)
        if out is not None:
            sys.stdout.write(json.dumps(out) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
