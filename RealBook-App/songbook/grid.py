"""A bar grid for the app's own scanned tunes.

The app's machine-read harmony records are a flat list of chord symbols with no
bar, beat or section field. This module asks the SAME vision path the app
already uses to read a page's chords (`Library/chordai.py`: the hosted OpenAI
vision model, its key resolution and its page renderer) two things it can read
reliably off the page - the number of printed measures and the way the chords
group into those measures - and lays the page's own machine-read chord list out
into a bar grid.

The chord sequence is always the machine-read flat list, byte for byte, so the
grid can never disagree with the record it came from: the vision read only says
where the bar lines are. The result is cached in `Library/grid_ai/<book>.json`,
a NEW file; the existing `Library/harmony_ai/*.json` records are only ever read.

One method, no fallback: a page with no machine-read chords, or a vision read
that does not yield a usable bar count, is refused with a plain reason
(`NoGrid`). An empty grid is never returned as if it were a reading.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SOURCE = "openai vision - bars read from the page, chords from the machine read"


class NoGrid(ValueError):
    """This page cannot be gridded, with a plain reason."""


_COUNT_PROMPT = (
    "Count the measures (bars) of music printed on this handwritten jazz lead "
    "sheet, top staff to bottom, left to right. Return ONLY a JSON object: "
    '{"time": "<the time signature, e.g. 4/4>", "measures": <the number>}.'
)

_GROUPS_PROMPT = (
    "This is a handwritten jazz lead sheet. Here are the chords on the page in "
    "reading order as index=chord:\n{numbered}\n\n"
    "Read where the printed vertical bar lines fall and group these chord "
    "indices into printed measures, in order. Return ONLY JSON "
    '{{"groups": [[0, 1], [2, 4], ...], "sections": [{{"label": "A", "bar": 1}}]}}. '
    "Each inner array lists the chord indices in one printed measure, in order; "
    "a measure may hold 1, 2, 3 or 4 chords. Together the inner arrays must "
    "contain every index from 0 to {last} exactly once, in order. \"sections\" "
    "names each printed rehearsal letter or form section at the measure it "
    "begins (1-based), or [] if none are printed."
)


def _vision_chordai():
    """The existing vision path - `Library/chordai.py`, already on sys.path."""
    try:
        import chordai  # noqa: WPS433
    except Exception as e:  # pragma: no cover - only when the path is missing
        raise NoGrid(f"the vision path (Library/chordai.py) is unavailable: {e}")
    return chordai


def _ask(png: Path, prompt: str, max_tokens: int) -> Dict[str, Any]:
    """One vision call via the existing path's transport and key."""
    import urllib.request
    chordai = _vision_chordai()
    key = chordai.api_key()
    if not key:
        raise NoGrid("no OPENAI_API_KEY for the vision path")
    body = json.dumps({
        "model": chordai.MODEL, "temperature": 0, "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {
                "url": "data:image/png;base64," + _b64(png), "detail": "high"}},
        ]}],
    }).encode()
    req = urllib.request.Request(chordai.URL, data=body, headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json"})
    last = None
    for wait in (0, 6, 15, 30):
        if wait:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            txt = data["choices"][0]["message"]["content"]
            if not (txt or "").strip():
                raise NoGrid("the vision read came back empty - the page was not read")
            break
        except Exception as e:      # retry only rate limits
            if getattr(e, "code", None) != 429 and "429" not in str(e):
                raise
            last = e
    else:
        raise last
    try:
        got = json.loads(txt)
    except Exception as e:
        raise NoGrid(f"the vision read was not JSON: {e}")
    if not isinstance(got, dict):
        raise NoGrid("the vision read was not a JSON object")
    return got


def read_structure(pdf: Path, page: int, chords: List[str]) -> Dict[str, Any]:
    """Ask the vision path for the bar structure of one page.

    Two readings off one page image, each a question the model answers
    reliably: the printed measure count (and the sections), and how the given
    chord list groups into measures. Returns {time, measures, groups, sections};
    raises NoGrid when either read is not usable.
    """
    chordai = _vision_chordai()
    png = chordai.render(pdf, page, dpi=300)
    try:
        head = _ask(png, _COUNT_PROMPT, 800)
        numbered = ", ".join(f"{i}={c}" for i, c in enumerate(chords))
        grouped = _ask(png, _GROUPS_PROMPT.format(numbered=numbered,
                                                  last=len(chords) - 1), 2000)
    finally:
        try:
            png.unlink()
        except Exception:
            pass
    measures = head.get("measures")
    if not isinstance(measures, int) or measures < 1:
        raise NoGrid("the vision read did not give a positive bar count")
    groups = _as_index_groups(grouped.get("groups"), len(chords))
    if groups is None:
        raise NoGrid("the vision read did not partition the chords into bars")
    return {"time": str(head.get("time") or "4/4"), "measures": measures,
            "groups": groups, "sections": grouped.get("sections") or []}


def _b64(path: Path) -> str:
    import base64
    return base64.b64encode(path.read_bytes()).decode()


def _as_index_groups(raw: Any, n: int) -> Optional[List[List[int]]]:
    """Validate a partition of 0..n-1; None when it is not one."""
    if not isinstance(raw, list) or not raw:
        return None
    flat: List[int] = []
    for item in raw:
        if not isinstance(item, list) or not item:
            return None
        for x in item:
            if not isinstance(x, int):
                return None
            flat.append(x)
    if flat != list(range(n)):
        return None
    return [list(g) for g in raw]


def _reconcile(groups: List[List[int]], n_bars: int) -> List[List[int]]:
    """Make the vision partition exactly `n_bars` bars, deterministically.

    The chord sequence never changes - only where the bar lines sit. When the
    partition is longer than the bar count the shortest adjacent pair is merged;
    when shorter, the longest bar is split in two. Ties go to the leftmost.
    """
    parts = [list(g) for g in groups]
    while len(parts) > n_bars:
        best = min(range(len(parts) - 1),
                   key=lambda i: (len(parts[i]) + len(parts[i + 1]), i))
        parts[best] = parts[best] + parts[best + 1]
        del parts[best + 1]
    while len(parts) < n_bars:
        best = max(range(len(parts)), key=lambda i: (len(parts[i]), -i))
        if len(parts[best]) < 2:
            break
        half = len(parts[best]) // 2
        left, right = parts[best][:half], parts[best][half:]
        parts[best:best + 1] = [left, right]
    return parts


def build_grid(book: str, page: int, pdf: Path, flat: Dict[str, Any],
               root: Path) -> Dict[str, Any]:
    """The bar grid for one page, cached under `root/<book>.json`."""
    chords = list(flat.get("chords") or [])
    if not chords:
        raise NoGrid("there is no machine-read chord list for this page")
    fingerprint = f"{len(chords)}:{'|'.join(chords)}"
    cache = root / f"{book}.json"
    if cache.exists():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        rec = (data.get("pages") or {}).get(str(page))
        # A record written before the printed count was carried is rebuilt: the
        # view states that count when it disagrees with the chord read, so a
        # record that cannot say is a record the grid cannot be honest with.
        if (rec and rec.get("fingerprint") == fingerprint
                and "printed_bars" in rec):
            return rec
    if not pdf.exists():
        raise NoGrid(f"the page image for {book}/{page} is not on disk")
    struct = read_structure(pdf, page, chords)
    bars_parts = _reconcile(struct["groups"], struct["measures"])
    # The bar lines and the chord read are two separate readings and they can
    # disagree: a page of 32 printed bars may carry only 25 written chords, and
    # no amount of merging or splitting invents the missing ones. The chords are
    # never moved or guessed at, so the grid shows them grouped exactly as they
    # were read and CARRIES the printed bar count, which the view states when
    # the two disagree - a grid that refuses to draw is no use at the piano.
    printed_bars = struct["measures"]

    sections = _sections(struct["sections"], len(bars_parts))
    sec_at = {s["bar"]: s["label"] for s in sections}
    bars: List[Dict[str, Any]] = []
    cells: List[Dict[str, Any]] = []
    for i, idxs in enumerate(bars_parts):
        bcells = []
        for beat, ci in enumerate(idxs):
            c = {"beat": beat, "chord": chords[ci]}
            bcells.append(c)
            cells.append({"bar": i + 1, "beat": beat, "chord": chords[ci]})
        bars.append({"n": i + 1, "section": sec_at.get(i + 1), "cells": bcells})

    rec = {"book": book, "page": page, "key": flat.get("key") or "",
           "title": flat.get("title") or "", "time": struct["time"],
           "bars": bars, "cells": cells, "sections": sections,
           "chords": chords, "source": SOURCE, "fingerprint": fingerprint,
           "printed_bars": printed_bars, "generated": int(time.time())}
    root.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(cache.read_text(encoding="utf-8"))
    except Exception:
        data = {"book": book, "pages": {}}
    data.setdefault("pages", {})[str(page)] = rec
    tmp = cache.with_name(f"{cache.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(cache)
    return rec


def _sections(raw: Any, n_bars: int) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if not isinstance(raw, list):
        return out
    for s in raw:
        if not isinstance(s, dict):
            continue
        label = str(s.get("label") or "").strip()
        try:
            bar = int(s.get("bar") or 1)
        except Exception:
            bar = 1
        if label and 1 <= bar <= n_bars:
            out.append({"label": label, "bar": bar})
    out.sort(key=lambda s: s["bar"])
    return out
