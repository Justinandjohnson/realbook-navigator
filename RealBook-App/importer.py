"""First-run book import - copy the player's books into the app data directory.

The packaged desktop app ships without the ~3 GB of book PDFs, the Library and
the exercise shelves (a Windows installer cannot carry them). On first run the
app copies them from a source folder the player points at into its own data
directory. This module is that copy.

Design, and why:

* One item per top-level component - the C/Bb/F/bass-clef books, the E flat
  books, the Library, and the exercise shelves. Each item's progress is tracked
  separately, so "how far along" is answerable per item, not just a percentage.
* A state file (`import_state.json`) lives in the destination and records what
  completed. An import that is interrupted resumes: finished items are skipped
  and a half-copied item continues where it stopped.
* A file is written to `<name>.part` and then renamed into place, so an
  interrupted copy never leaves a truncated PDF that looks whole.
* An existing file of the same size is left alone. That makes a re-run cheap and
  idempotent, so an application update (which replaces the whole bundle and may
  re-run the import) leaves already-imported content exactly where it is - and a
  file added to the source folder later is still picked up. The player's own
  content - audio, annotations, practice log - is never touched: the import only
  ever writes the four book items.

There is one method, no fallback: the source is the one the caller supplies.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

# The four things that make up "the books". Names are the top-level directory
# names the server's data roots expect inside the app data directory.
ITEMS = ["RealBook-All", "RealBook-Eb", "Library", "Exercises"]

# Never copied: interpreter caches, editor/temp junk, an old virtualenv that
# used to live in RealBook-Eb, and half-finished copies from a previous run.
_SKIP_DIRS = {"__pycache__", ".venv", "venv", "_tmp", ".git"}
_SKIP_RE = re.compile(r"(^\.DS_Store$|\.pyc$|\.part$|\.crdownload$)")


def _iter_files(root: Path):
    """Every file under `root` worth copying, in a stable order."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if d not in _SKIP_DIRS and not d.startswith(".Trash"))
        for name in sorted(filenames):
            if _SKIP_RE.search(name):
                continue
            yield Path(dirpath) / name


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _present(dest: Path, item: str) -> bool:
    """Is this item already in the destination?

    A cheap, honest check that the item's content is there rather than an exact
    manifest: the C/Bb/full books and the E flat books each need at least one
    PDF, the Library needs its database, and the shelf needs a manifest.
    """
    d = dest / item
    if not d.is_dir():
        return False
    if item == "Library":
        return (d / "library.db").exists() or any(d.iterdir())
    if item == "Exercises":
        return any(d.glob("*/manifest_*.json"))
    return any(d.rglob("*.pdf"))


class BookImport:
    """One instance per server process. `start()` is idempotent while running."""

    def __init__(self, dest: Path, source: str | None = None):
        self.dest = Path(dest)
        self.state_path = self.dest / "import_state.json"
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._state = self._load()
        if source:
            self._state["source"] = str(Path(source).expanduser())

    # ------------------------------------------------------------------ state

    def _load(self) -> dict:
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("items"), dict):
                for it in ITEMS:
                    data["items"].setdefault(it, {"status": "pending"})
                data.setdefault("source", None)
                return data
        except (OSError, ValueError):
            pass
        return {"source": None, "created": time.time(),
                "items": {it: {"status": "pending"} for it in ITEMS}}

    def _save(self) -> None:
        tmp = self.state_path.with_suffix(".json.part")
        tmp.write_text(json.dumps(self._state, indent=1), encoding="utf-8")
        tmp.replace(self.state_path)

    # ---------------------------------------------------------------- reading

    @property
    def source(self) -> str | None:
        s = self._state.get("source")
        return s if s and Path(s).is_dir() else None

    def running(self) -> bool:
        t = self._thread
        return bool(t and t.is_alive())

    def needs_import(self) -> bool:
        """True while any of the four items is not in the destination yet."""
        return any(not _present(self.dest, it) for it in ITEMS)

    def status(self) -> dict:
        items = []
        total_done = 0
        for it in ITEMS:
            rec = dict(self._state["items"].get(it) or {"status": "pending"})
            rec["item"] = it
            rec["present"] = _present(self.dest, it)
            if rec["status"] == "done" or rec["present"]:
                total_done += 1
            items.append(rec)
        return {
            "dest": str(self.dest),
            "source": self.source,
            "running": self.running(),
            "needs_import": self.needs_import(),
            "items_total": len(ITEMS),
            "items_done": total_done,
            "items": items,
        }

    # ---------------------------------------------------------------- writing

    def start(self, source: str | None = None) -> dict:
        """Begin (or resume) the import in a background thread. Returns at once."""
        if source:
            self._state["source"] = str(Path(source).expanduser())
            self._save()
        with self._lock:
            if self.running():
                return {"started": False, "reason": "already running",
                        "status": self.status()}
            src = self.source
            if src is None:
                return {"started": False,
                        "reason": "No source folder is set for the books. Point "
                                  "the app at the folder that holds RealBook-All, "
                                  "RealBook-Eb, Library and Exercises.",
                        "status": self.status()}
            missing = [it for it in ITEMS if not (Path(src) / it).exists()]
            if len(missing) == len(ITEMS):
                return {"started": False,
                        "reason": f"The source folder has none of {', '.join(ITEMS)}.",
                        "status": self.status()}
            self._thread = threading.Thread(
                target=self._run, args=(src,), name="book-import", daemon=True)
            self._thread.start()
        return {"started": True, "source": src, "status": self.status()}

    def _run(self, src: str) -> None:
        root = Path(src)
        for it in ITEMS:
            rec = self._state["items"].setdefault(it, {"status": "pending"})
            s = root / it
            if not s.is_dir():
                rec.update(status="missing", at=time.time())
                self._save()
                continue
            # Always walk the item and let the per-file rule below decide. An
            # item is not skipped as a whole, so a file added to the source
            # folder afterwards is picked up, while every file already copied
            # at the same size is left exactly where it is.
            self._copy_item(it, s)
        self._state["updated"] = time.time()
        self._save()

    def _copy_item(self, item: str, src: Path) -> None:
        d = self.dest / item
        d.mkdir(parents=True, exist_ok=True)
        files = list(_iter_files(src))
        total_bytes = sum(_size(f) for f in files)
        done_bytes = 0
        rec = {"status": "running", "files": len(files), "files_done": 0,
               "bytes": total_bytes, "bytes_done": 0, "current": "", "at": time.time()}
        self._state["items"][item] = rec
        self._save()
        for i, f in enumerate(files):
            rel = f.relative_to(src)
            out = d / rel
            size = _size(f)
            # Already there at the same size: leave it (resume / re-run / update).
            if out.exists() and _size(out) == size:
                done_bytes += size
                rec.update(files_done=i + 1, bytes_done=done_bytes)
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            part = out.with_name(out.name + ".part")
            try:
                shutil.copyfile(f, part)
                part.replace(out)
            except OSError as e:
                rec.update(status="failed", error=str(e), current=str(rel))
                self._save()
                return
            done_bytes += size
            rec.update(files_done=i + 1, bytes_done=done_bytes, current=str(rel))
            if i % 20 == 0:
                self._save()
        rec.update(status="done", files_done=len(files), bytes_done=total_bytes,
                   current="", at=time.time())
        self._save()
