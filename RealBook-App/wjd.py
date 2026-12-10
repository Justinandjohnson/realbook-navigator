"""The Weimar Jazz Database, used as evidence about a take.

The take judge already hears the recording. What it could not say before is
whether a phrase the player just made is common jazz vocabulary or close to one
specific solo. The Weimar Jazz Database (Jazzomat Research Project, 456
hand-transcribed solos, ODbL) answers exactly that, and only that: matching is on
interval sequences, so it is independent of the key the player is reading in.

Nothing here invents a player, a tune or a bar. If a phrase has no match, it says
so. If the database has not been downloaded, it says that instead of pretending.
"""

import json
import os
import pickle
import sqlite3
import time
import urllib.request
from pathlib import Path

WJD_URL = "https://jazzomat.hfm-weimar.de/download/downloads/wjazzd.db"
MIN_N = 5           # shortest window, in notes (4 intervals)
MAX_N = 10          # longest window, in notes (9 intervals)
INDEX_VERSION = 2   # bump when the index shape changes
BUCKET_CAP = 60          # an interval shared by more solos than this is not a quote
MAX_LOOKUPS = 1500


def _root(base):
    return Path(base) / "wjd"


def db_path(base):
    return _root(base) / "wjazzd.db"


def index_path(base):
    return _root(base) / ("wjd_index_%d_%d_v%d.pkl" % (MIN_N, MAX_N, INDEX_VERSION))


def _solos(conn):
    try:
        return int(conn.execute("select count(*) from solo_info").fetchone()[0])
    except Exception:
        return 0


def ensure(base, timeout=180):
    """Download the database once. Returns (state, error) - never raises."""
    root = _root(base)
    path = db_path(base)
    if path.exists() and path.stat().st_size > 1_000_000:
        try:
            conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
            n = _solos(conn)
            conn.close()
            if n:
                return {"available": True, "solos": n, "bytes": path.stat().st_size,
                        "path": str(path)}, None
        except Exception:
            pass
    try:
        root.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        with urllib.request.urlopen(WJD_URL, timeout=timeout) as got, open(part, "wb") as out:
            while True:
                chunk = got.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
        if part.stat().st_size <= 1_000_000:
            part.unlink(missing_ok=True)
            return {"available": False}, "the download was too small to be the database"
        os.replace(part, path)
        conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
        n = _solos(conn)
        conn.close()
        if not n:
            return {"available": False}, "the database downloaded but has no solos in it"
        return {"available": True, "solos": n, "bytes": path.stat().st_size,
                "path": str(path)}, None
    except Exception as e:
        return {"available": False}, str(e)


def _notes_of(conn, melid):
    rows = conn.execute(
        "select onset, pitch, bar, beat from melody where melid = ? order by onset",
        (melid,)).fetchall()
    return rows


def build_index(base):
    """Interval n-grams over every transcribed solo, cached next to the db."""
    path = db_path(base)
    out = index_path(base)
    if not path.exists():
        return None, "no database yet"
    try:
        if out.exists() and out.stat().st_mtime >= path.stat().st_mtime:
            with open(out, "rb") as fh:
                return pickle.load(fh), None
    except Exception:
        pass
    try:
        conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
        melids = [r[0] for r in conn.execute("select distinct melid from melody").fetchall()]
        index = {}
        for melid in melids:
            rows = _notes_of(conn, melid)
            if len(rows) < MIN_N:
                continue
            pitch = [int(r[1]) for r in rows]
            for n in range(MIN_N, MAX_N + 1):
                if len(pitch) < n:
                    break
                for i in range(len(pitch) - n + 1):
                    key = tuple(pitch[i + k + 1] - pitch[i + k] for k in range(n - 1))
                    bucket = index.setdefault(key, [])
                    if len(bucket) < BUCKET_CAP:
                        bucket.append((melid, i, n))
        conn.close()
        tmp = out.with_suffix(".tmp")
        with open(tmp, "wb") as fh:
            pickle.dump(index, fh, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, out)
        return index, None
    except Exception as e:
        return None, str(e)


def _where(conn, melid, note_index):
    """The solo, the bar, and the chord under that moment."""
    info = conn.execute(
        "select performer, title, instrument, style, key from solo_info where melid = ?",
        (melid,)).fetchone()
    row = conn.execute(
        "select onset, bar, beat from melody where melid = ? order by onset limit 1 offset ?",
        (melid, note_index)).fetchone()
    chord = ""
    if row:
        got = conn.execute(
            "select chord from beats where melid = ? and onset <= ? order by onset desc limit 1",
            (melid, row[0])).fetchone()
        chord = (got[0] or "") if got else ""
    performer, title, instrument, style, key = (info or ("", "", "", "", ""))
    return {"performer": performer or "", "title": title or "", "instrument": instrument or "",
            "style": style or "", "key": key or "", "bar": row[1] if row else None,
            "beat": row[2] if row else None, "chord": chord}


def match(notes, base, limit=5):
    """Match the take's own notes against the corpus. Never raises."""
    try:
        path = db_path(base)
        if not path.exists():
            return {"available": False, "phrases": [],
                    "note": "The Weimar Jazz Database is not downloaded yet."}
        index, err = build_index(base)
        if index is None:
            return {"available": False, "phrases": [],
                    "note": "The Weimar Jazz Database could not be indexed: %s" % (err or "")}
        midi = [int(n["midi"]) for n in notes if n.get("midi") is not None]
        midi = [m for m in midi if 0 < m < 128]
        if len(midi) < MIN_N:
            return {"available": True, "phrases": [],
                    "note": "The take was shorter than five notes, so there was nothing to match."}
        conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
        found, lookups, i = [], 0, 0
        while i <= len(midi) - MIN_N and lookups < MAX_LOOKUPS:
            hit = None
            for n in range(min(MAX_N, len(midi) - i), MIN_N - 1, -1):
                key = tuple(midi[i + k + 1] - midi[i + k] for k in range(n - 1))
                lookups += 1
                if len(set(key)) < 2:
                    # One repeated pitch (or one repeated interval) is not a phrase;
                    # it would match thousands of solos for the wrong reason.
                    continue
                bucket = index.get(key)
                if bucket:
                    hit = (n, key, bucket)
                    break
            if hit:
                n, key, bucket = hit
                seen = set()
                for melid, idx, length in bucket:
                    if melid in seen:
                        continue
                    seen.add(melid)
                    where = _where(conn, melid, idx)
                    found.append({"notes": n, "occurrences": len(bucket),
                                  "at_least": len(bucket) >= BUCKET_CAP, "melid": melid,
                                  "rarity": ("rare - close to a specific solo" if len(bucket) <= 2
                                             else "common - shared jazz vocabulary"),
                                  **where})
                i += max(2, n // 2)
            else:
                i += 1
        conn.close()
        found.sort(key=lambda p: (p["occurrences"], -p["notes"]))
        return {"available": True, "phrases": found[:limit],
                "note": "" if found else "No phrase in this take matched the corpus."}
    except Exception as e:
        return {"available": False, "phrases": [], "note": "The corpus could not be read: %s" % e}


def block(result, horn="", key_sig=""):
    """The few lines a judge is allowed to quote, or a plain sentence."""
    if not result or not result.get("available"):
        return "CORPUS: unavailable. %s" % ((result or {}).get("note") or "")
    phrases = result.get("phrases") or []
    if not phrases:
        return ("CORPUS: available (Weimar Jazz Database, 456 solos). No phrase in this take "
                "matched it, so nothing may be claimed about what it echoes.")
    lines = ["CORPUS: Weimar Jazz Database matches for the notes this take determined%s:" %
             (" (read on %s)" % horn if horn else "")]
    for p in phrases:
        where = "bar %s" % p["bar"] if p.get("bar") is not None else "somewhere"
        lines.append("  %d notes, %s (%s%d occurrence%s in corpus)%s%s%s - %s, %s, %s" % (
            p["notes"], p["rarity"],
            "at least " if p.get("at_least") else "", p["occurrences"],
            "" if p["occurrences"] == 1 else "s",
            ", chord %s" % p["chord"] if p.get("chord") else "",
            ", %s" % where, ", beat %s" % p["beat"] if p.get("beat") is not None else "",
            p.get("performer") or "unknown player", p.get("title") or "unknown tune",
            p.get("instrument") or "unknown horn"))
    lines.append("Only these phrases may be named, and only as interval matches. Do not claim "
                 "the player quoted anyone else.")
    return "\n".join(lines)


def status(base):
    path = db_path(base)
    out = {"available": False, "solos": 0, "bytes": 0, "indexed": False,
           "url": WJD_URL, "license": "ODbL (Jazzomat Research Project)"}
    if path.exists():
        try:
            conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
            out["solos"] = _solos(conn)
            conn.close()
            out["available"] = bool(out["solos"])
            out["bytes"] = path.stat().st_size
            out["indexed"] = index_path(base).exists()
        except Exception:
            pass
    return out
