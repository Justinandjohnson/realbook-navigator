"""Remote control: lets a local agent (Claude, through the RealBook bridge) use the
same fixed menu of actions the voice coach has, on the page the player has open.

    agent --POST /api/remote/command--> server --SSE /api/remote/stream--> page
    page runs Coach.act(tool, args) --POST /api/remote/result--> server --> agent

Only the coach's own tool names are accepted, so the agent can do exactly what the
voice coach can do and nothing more. Commands go to ONE page: the one the player
focused last, so two open windows never both act. Writes need the
X-RealBook-Remote header, which a cross-site page cannot send without a CORS
preflight this server never grants.
"""
import json
import queue
import threading
import time
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

HEADER = "x-realbook-remote"
STALE = 35.0        # a page not heard from in this long is gone
PING = 10.0         # heartbeat on the stream so dead pages are noticed
MAX_WAIT = 60.0


class _Hub:
    def __init__(self):
        self.lock = threading.Lock()
        self.pages = {}       # client id -> {"q": Queue, "seen": t, "focus": t, "visible": bool}
        self.waiting = {}     # command id -> {"event": Event, "result": ..., "client": id}
        self.last = None      # last command summary

    def seen(self, cid):
        with self.lock:
            p = self.pages.get(cid)
            if p:
                p["seen"] = time.time()

    def live(self):
        now = time.time()
        with self.lock:
            for cid in [c for c, p in self.pages.items() if now - p["seen"] > STALE]:
                del self.pages[cid]
            return dict(self.pages)

    def controller(self):
        pages = self.live()
        if not pages:
            return None
        # the page the player used last; visible pages beat hidden ones
        return max(pages, key=lambda c: (pages[c]["visible"], pages[c]["focus"]))


def make_router(tool_names):
    """tool_names: a callable returning the coach's tool names (the server's COACH_TOOLS)."""
    hub = _Hub()
    r = APIRouter()

    def _guard(request):
        if request.headers.get(HEADER) != "1":
            raise HTTPException(403, f"remote control needs the {HEADER}: 1 header")

    @r.get("/api/remote/stream")
    def remote_stream(client: str):
        if not client or len(client) > 64:
            raise HTTPException(400, "bad client id")
        q = queue.Queue()
        now = time.time()
        with hub.lock:
            hub.pages[client] = {"q": q, "seen": now, "focus": now, "visible": True}

        def events():
            try:
                yield "event: hello\ndata: {}\n\n"
                while True:
                    try:
                        cmd = q.get(timeout=PING)
                    except queue.Empty:
                        hub.seen(client)
                        yield ": ping\n\n"
                        continue
                    hub.seen(client)
                    yield "data: " + json.dumps(cmd) + "\n\n"
            finally:
                with hub.lock:
                    p = hub.pages.get(client)
                    if p is not None and p["q"] is q:
                        del hub.pages[client]

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @r.post("/api/remote/focus")
    def remote_focus(payload: dict):
        cid = str(payload.get("client") or "")
        with hub.lock:
            p = hub.pages.get(cid)
            if p is None:
                return {"ok": False, "detail": "unknown page"}
            p["seen"] = time.time()
            p["visible"] = bool(payload.get("visible", True))
            if p["visible"]:
                p["focus"] = time.time()
        return {"ok": True}

    @r.post("/api/remote/command")
    def remote_command(payload: dict, request: Request):
        _guard(request)
        tool = str(payload.get("tool") or "")
        names = set(tool_names())
        if tool not in names:
            raise HTTPException(400, f"unknown tool {tool!r} - see GET /api/coach/tools")
        args = payload.get("args") or {}
        if not isinstance(args, dict):
            raise HTTPException(400, "args must be an object")
        wait = max(1.0, min(float(payload.get("timeout") or 20), MAX_WAIT))
        cid = hub.controller()
        if cid is None:
            raise HTTPException(409, "RealBook Navigator isn't open in a window - open the app (or "
                                     "http://127.0.0.1:8900) and try again")
        cmd_id = uuid.uuid4().hex
        slot = {"event": threading.Event(), "result": None, "client": cid}
        with hub.lock:
            hub.waiting[cmd_id] = slot
            page = hub.pages.get(cid)
        if page is None:
            raise HTTPException(409, "the app window closed")
        page["q"].put({"id": cmd_id, "tool": tool, "args": args})
        done = slot["event"].wait(wait)
        with hub.lock:
            hub.waiting.pop(cmd_id, None)
        hub.last = {"tool": tool, "at": time.time(), "answered": done}
        if not done:
            raise HTTPException(504, f"the app window didn't answer {tool} within {wait:.0f} s")
        return {"ok": True, "tool": tool, "result": slot["result"]}

    @r.post("/api/remote/result")
    def remote_result(payload: dict):
        cmd_id = str(payload.get("id") or "")
        with hub.lock:
            slot = hub.waiting.get(cmd_id)
        if slot is None:
            return {"ok": False, "detail": "no command waiting with that id"}
        if payload.get("client") and payload["client"] != slot["client"]:
            return {"ok": False, "detail": "answered by the wrong page"}
        slot["result"] = payload.get("result")
        slot["event"].set()
        hub.seen(slot["client"])
        return {"ok": True}

    @r.get("/api/remote/status")
    def remote_status():
        pages = hub.live()
        ctl = hub.controller()
        return {"pages_open": len(pages), "controller": ctl,
                "ready": ctl is not None, "tools": len(tool_names()), "last": hub.last}

    r.hub = hub
    return r
