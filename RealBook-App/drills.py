"""Drill results: every drill the app runs (on its own, for the player, the voice
coach or Claude) appends one line here, so progress outlives the browser and the
teacher can read it back. JSON lines, newest last, capped so it never grows huge."""
import json
import threading
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException

KEEP = 5000
FIELDS = ("lesson", "tune", "step", "type", "passed", "tries", "streak", "needed", "skipped", "done", "last")


def make_router(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "drill_log.jsonl"
    lock = threading.Lock()
    r = APIRouter()

    @r.post("/api/drill/log")
    def drill_log_add(payload: dict):
        if not isinstance(payload, dict) or not payload.get("step"):
            raise HTTPException(400, "a drill result needs at least a step")
        row = {k: payload.get(k) for k in FIELDS if k in payload}
        row["at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        line = json.dumps(row)[:20000]
        with lock:
            lines = path.read_text().splitlines() if path.exists() else []
            lines.append(line)
            path.write_text("\n".join(lines[-KEEP:]) + "\n")
        return {"ok": True, "saved": row}

    @r.get("/api/drill/log")
    def drill_log_list(limit: int = 50):
        limit = max(1, min(int(limit), 500))
        with lock:
            lines = path.read_text().splitlines() if path.exists() else []
        rows = []
        for ln in lines[-limit:]:
            try:
                rows.append(json.loads(ln))
            except Exception:
                pass
        drills = [x for x in rows if x.get("type") == "drill"]
        return {"results": rows, "count": len(rows),
                "passed": sum(1 for x in drills if x.get("passed")), "drills": len(drills)}

    return r
