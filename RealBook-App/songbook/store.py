"""The user chart store.

Charts the player imports live in the app data directory, one JSON file per
chart, under a `charts/` folder. They never live under the scanned-library tree
(`Library/`), because the app's own first-run import rewrites files there and
compares sizes - a user chart placed there would be clobbered by a re-import.

An id is a slug derived from the tune, so importing the same chart twice lands
on the same file and replaces it rather than creating a duplicate. An id from a
URL is never trusted: anything that is not a plain slug is refused before a path
is built, so `../../x` can never climb out of the folder.

One method, no fallback: a bad id raises `BadId`, a missing chart raises
`Missing`, and a chart either saves whole or not at all.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import irealcodec
from .model import Chart

_ID_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")


class BadId(ValueError):
    """An id that is not a plain slug, or that tries to leave the folder."""


class Missing(KeyError):
    """No chart is stored under that id."""


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:60] or "chart"


def chart_id(title: str, composer: str) -> str:
    """A stable id for a tune: a readable slug plus a short content hash."""
    digest = hashlib.sha1(((title or "") + "\0" + (composer or "")).encode(
        "utf-8")).hexdigest()[:8]
    return f"{_slug(title)}-{digest}"


def safe_id(raw: str) -> str:
    """Validate an id from outside and return it, or raise BadId."""
    cid = (raw or "").strip()
    if not _ID_OK.match(cid) or ".." in cid:
        raise BadId(f"not a chart id: {raw!r}")
    return cid


def _path(root: Path, cid: str) -> Path:
    cid = safe_id(cid)
    p = root / f"{cid}.json"
    # Defence in depth: the resolved path must still sit inside the folder.
    if root.resolve() not in p.resolve().parents:
        raise BadId(f"not a chart id: {cid!r}")
    return p


def save(root: Path, chart: Chart) -> Dict[str, Any]:
    """Write a chart, deriving its id and replacing any chart of the same id.

    The write goes through a temp file unique to this process and thread, then
    an atomic replace, so two writers landing on the same chart never collide
    and a reader never sees a half-written file.
    """
    chart.id = chart_id(chart.title, chart.composer)
    root.mkdir(parents=True, exist_ok=True)
    p = _path(root, chart.id)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(chart.to_dict(), ensure_ascii=False, indent=1),
                   encoding="utf-8")
    tmp.replace(p)
    return chart.to_dict()


def load(root: Path, cid: str) -> Dict[str, Any]:
    p = _path(root, cid)
    if not p.exists():
        raise Missing(cid)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise Missing(f"{cid} (unreadable: {e})") from e
    if not isinstance(data, dict):
        raise Missing(f"{cid} (not a chart record)")
    return data


def delete(root: Path, cid: str) -> bool:
    p = _path(root, cid)
    if p.exists():
        p.unlink()
        return True
    return False


def listing(root: Path) -> List[Dict[str, Any]]:
    """Every stored chart, as a light summary. Reads what is actually there."""
    out: List[Dict[str, Any]] = []
    if not root.is_dir():
        return out
    for p in sorted(root.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(d, dict):
            continue
        out.append({"id": p.stem, "title": d.get("title") or "",
                    "composer": d.get("composer") or "",
                    "style": d.get("style") or "", "key": d.get("key") or "",
                    "minor": bool(d.get("minor")), "time": d.get("time") or "",
                    "tempo": d.get("tempo") or 0,
                    "bars": len(d.get("bars") or [])})
    return out


def import_chart(root: Path, text: str) -> List[Dict[str, Any]]:
    """Import from an `irealb://` string or payload. Stores every song in it."""
    _name, charts = irealcodec.decode_all(text)
    return [save(root, c) for c in charts]


def export(root: Path, cid: str) -> str:
    """A stored chart back to an `irealb://` URL."""
    return irealcodec.encode(Chart.from_dict(load(root, cid)))
