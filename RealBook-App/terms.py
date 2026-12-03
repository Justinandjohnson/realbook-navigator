"""The terminology ladder: what the player has met, and how well.

Stage 1 is a term the player has never seen, so the coach may not use the word at
all. Stage 2 is a term that has been introduced, so the coach may use it but must
define it in the same breath. Stage 3 is a term the player has demonstrated, so the
coach may use it plainly.

Nothing here advances on a nod. Stage 3 is written only when the caller says the
player demonstrated the thing - played it back - and the store never decides that
for itself.
"""

import json
import os
from datetime import datetime
from tempfile import NamedTemporaryFile
from threading import Lock

NEW, INTRODUCED, DEMONSTRATED = 1, 2, 3
_LOCK = Lock()


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _key(name):
    return " ".join(str(name or "").split()).lower()


def _entry(stage):
    return {"stage": stage, "times": 0, "first": None, "last": None}


class TermStore:
    def __init__(self, root):
        self.path = root / "coach_terms.json"

    def _read(self):
        try:
            with self.path.open(encoding="utf-8") as stream:
                state = json.load(stream)
        except FileNotFoundError:
            state = {}
        except (ValueError, TypeError):
            state = {}
        if not isinstance(state, dict):
            state = {}                          # a list or a number is not a store
        state.setdefault("terms", {})
        state.setdefault("concepts", {})
        return state

    def _write(self, state):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self.path.parent, delete=False
        ) as stream:
            temporary = stream.name
            try:
                json.dump(state, stream, ensure_ascii=False, indent=2, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
                stream.close()
                os.replace(temporary, self.path)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)

    @staticmethod
    def _touch(bucket, name, stage, label=None):
        key = _key(name)
        if not key:
            return
        entry = bucket.get(key) or _entry(NEW)
        if label:
            entry["label"] = str(label)
        entry.setdefault("label", str(name))
        entry["times"] = int(entry.get("times") or 0) + 1
        entry["first"] = entry.get("first") or _now()
        entry["last"] = _now()
        entry["stage"] = max(int(entry.get("stage") or NEW), stage)
        bucket[key] = entry

    def record(self, topic=None, terms=(), understood=()):
        """Write what was explained, and what the player showed they understood."""
        with _LOCK:
            state = self._read()
            for name in terms or ():
                self._touch(state["terms"], name, INTRODUCED)
            for name in understood or ():
                self._touch(state["terms"], name, DEMONSTRATED, label=name)
            if topic:
                self._touch(state["concepts"], topic, INTRODUCED)
                if understood:
                    self._touch(state["concepts"], topic, DEMONSTRATED)
            self._write(state)
            return self._response(state, understood)

    def stage(self, name):
        with _LOCK:
            entry = self._read()["terms"].get(_key(name)) or {}
        return int(entry.get("stage") or NEW)

    @staticmethod
    def _list(bucket):
        rows = [
            {"term": entry.get("label") or key, "key": key,
             "stage": int(entry.get("stage") or NEW),
             "times": int(entry.get("times") or 0),
             "first": entry.get("first"), "last": entry.get("last")}
            for key, entry in bucket.items()
        ]
        rows.sort(key=lambda row: (-row["stage"], -(row["times"] or 0), row["term"].lower()))
        return rows

    def _response(self, state, understood=()):
        known = [row["term"] for row in self._list(state["terms"]) if row["stage"] >= DEMONSTRATED]
        return {
            "terms": self._list(state["terms"]),
            "concepts": self._list(state["concepts"]),
            "now_known": sorted({str(name) for name in understood or ()}),
            "known": known,
            "counts": {
                "new": sum(1 for row in self._list(state["terms"]) if row["stage"] == NEW),
                "introduced": sum(1 for row in self._list(state["terms"]) if row["stage"] == INTRODUCED),
                "known": len(known),
            },
        }

    def all(self):
        with _LOCK:
            return self._response(self._read())
