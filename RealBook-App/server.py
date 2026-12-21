#!/opt/homebrew/bin/python3
"""
RealBook Navigator — local web app for jazz lead sheets.

Run:   /opt/homebrew/bin/python3 server.py
Then open http://127.0.0.1:8765

Multi-instrument: charts are served per transposition (C, Bb, Eb, F, BassClef).
An instrument is only offered once its book indexes exist on disk, so the UI
never shows a transposition it cannot actually deliver.

Serves:
  /                                  the app (single page)
  /api/index                         instruments + book + tune counts
  /api/search?q=&inst=&book=         fuzzy tune search
  /api/chart/{inst}/{book}/{p}       PNG render of a PDF page (cached)
  /api/pdf/{inst}/{book}/{p}         single-page PDF extract
  /api/tracks?title=                 backing-track links for a tune
  /api/jam                           the tiered jam-essentials list
"""
import json
import asyncio
import math
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path
from tempfile import NamedTemporaryFile


_DOTENV = {"present": False, "names": []}


def _load_dotenv(path: Path) -> None:
    """Populate os.environ from a simple KEY=VALUE file, without overwriting
    anything already present in the real environment.

    This exists so an API key the operator has dropped into `.env` reaches the
    server process on startup. Values are only ever written into this process's
    environment; they are never logged and never returned to a client.
    """
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    _DOTENV["present"] = True
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip()
        if name.startswith("export "):
            name = name[7:].strip()
        value = value.strip().strip('"').strip("'")
        if not name:
            continue
        _DOTENV["names"].append(name)
        if value and name not in os.environ:
            os.environ[name] = value


_load_dotenv(Path(__file__).resolve().parent / ".env")

# True inside the packaged desktop application (a PyInstaller bundle). The two
# data roots that would otherwise sit beside the code - the render cache and the
# player's audio - then live in the app data directory instead, because beside
# the code is a temporary directory that is thrown away when the app exits.
FROZEN = bool(getattr(sys, "frozen", False))

# The one place the app states its own version. The map screen reports it, and a
# test holds it equal to src-tauri/tauri.conf.json so the installer and the app
# can never disagree about which version is running.
APP_VERSION = "0.16.11"


def _app_data():
    """The per-user application data directory for this app."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "RealBook Navigator"
    if os.name == "nt":
        base = os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")
        return Path(base) / "RealBook Navigator"
    base = os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")
    return Path(base) / "realbook"


# The keys this app knows by name. A keys file may carry others (a person may
# keep a spare), and those are loaded too, but only these three are reported.
KEY_NAMES = ("OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY",
             "REALBOOK_SENTRY_DSN")

# Where each key came from, so the settings screen can say "already on this Mac"
# rather than letting the player think they pasted it. name -> (label, detail).
KEY_SOURCES = {}

_LAUNCH_AGENT = Path.home() / "Library" / "LaunchAgents" / "com.jjohnson.realbook.plist"


def _keys_file() -> Path:
    """The keys file this app writes: its own, in the per-user data directory."""
    return _app_data() / "keys.json"


def _keys_from_launch_agent():
    """The keys this Mac's launch agent carries, or {} when there are none.

    A machine that runs the app from a launch agent keeps its long-lived keys in
    that agent's plist. Reading them here is what lets an installed app run the
    coach on an already-configured Mac with nothing pasted. Only the three known
    names are taken, and a plist that is missing, unreadable or shaped otherwise
    is simply not a source - there is no second guess at where keys might be.
    """
    try:
        import plistlib
        with open(_LAUNCH_AGENT, "rb") as fh:
            environment = (plistlib.load(fh).get("EnvironmentVariables") or {})
        return {name: str(environment[name]).strip() for name in KEY_NAMES
                if str(environment.get(name) or "").strip()}
    except Exception:
        return {}


def _load_keys() -> None:
    """Populate os.environ from every place this app keeps its API keys.

    Order, each later source only filling a gap: the environment, a keys file
    beside the program (a developer's), the app data keys file (what the settings
    screen writes), the legacy directory, and last the launch agent's plist (what
    this Mac already has). Values are only ever written into this process's
    environment; they are never logged and never returned to a client. Anything
    already set wins, so an explicit choice is never overridden.
    """
    for p in (Path(__file__).resolve().parent / "keys.json",
              _keys_file(),
              Path.home() / "Library" / "Application Support" / "realbook" / "keys.json"):
        try:
            text = p.read_text(encoding="utf-8")
        except OSError:
            continue
        try:
            data = json.loads(text)
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        _DOTENV["present"] = True
        for name, value in data.items():
            name = str(name).strip()
            value = str(value or "").strip()
            if not name:
                continue
            if name not in _DOTENV["names"]:
                _DOTENV["names"].append(name)
            if value and name not in os.environ:
                os.environ[name] = value
                KEY_SOURCES.setdefault(
                    name, ("saved in this app", str(p))
                    if p == _keys_file() else ("already on this Mac", str(p)))
    for name, value in _keys_from_launch_agent().items():
        if name not in os.environ:
            os.environ[name] = value
            KEY_SOURCES.setdefault(
                name, ("already on this Mac", "the launch agent on this Mac"))
    # A key that was already in the environment when the process started is this
    # Mac's own configuration, not something saved from the settings screen.
    for name in KEY_NAMES:
        if name in os.environ and name not in KEY_SOURCES:
            KEY_SOURCES[name] = ("already on this Mac", "the environment")


_load_keys()

import fitz
from datetime import datetime
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from importer import BookImport
from learner import INSTRUMENTS as LEARNER_INSTRUMENTS, LearnerStore
from terms import TermStore
from songbook import grid as songbook_grid
from songbook import irealcodec as songbook_codec
from songbook import store as chart_store
import visual

# ------------------------------------------------------------- crash reporting
#
# Opt-in, additive crash/error reporting. The Sentry Python SDK is initialised
# only when REALBOOK_SENTRY_DSN is set to a non-empty value. When it is unset -
# the default, and how this app has always run - `sentry_sdk` is never imported,
# never initialised, and every code path below behaves exactly as before.
#
# Where the DSN comes from: create a project of platform "Python / FastAPI" in
# Sentry (sentry.io), then copy the project's "Client Keys (DSN)" value (it looks
# like https://<key>@o<orgId>.ingest.sentry.io/<projectId>). Set THAT value as
# REALBOOK_SENTRY_DSN in the environment (or in keys.json). It is a credential:
# it is never written into the repository and never printed.
#
# One method, no fallback: reporting is genuinely on when the DSN is set and
# genuinely off when it is not. If a DSN is set but the SDK is missing, the
# server fails loudly and names the missing package rather than silently running
# with reporting half-configured.
SENTRY_DSN = (os.environ.get("REALBOOK_SENTRY_DSN") or "").strip()
SENTRY_ACTIVE = False
if SENTRY_DSN:
    import sentry_sdk

    # FastAPI/Starlette instrumentation is enabled automatically by the SDK, so
    # an unhandled exception reaching a 5xx becomes a Sentry issue with the
    # request attached. Errors only: no performance tracing is wanted here.
    sentry_sdk.init(dsn=SENTRY_DSN, traces_sample_rate=0.0)
    SENTRY_ACTIVE = True

# ------------------------------------------------------------------- data paths
#
# The book PDFs, the practice Library and the exercise shelves are the player's
# own data, so they live in the per-user application data directory, and every
# root can be pointed somewhere else with an environment variable. The code that
# ships with the app (this file, static/, coach/) always stays beside the app.
# One method, no fallback: a root is either the environment override or the one
# documented default below.

def _data_root(env, default):
    """A data root: the environment override when it is set, else the default."""
    v = os.environ.get(env)
    return Path(v).expanduser() if v else default


APP = Path(__file__).resolve().parent
BASE = _data_root("REALBOOK_HOME", _app_data())
EB = _data_root("REALBOOK_EB", BASE / "RealBook-Eb")
ALL = _data_root("REALBOOK_BOOKS", BASE / "RealBook-All")
STATIC = APP / "static"
# Beside the code in a checkout; inside the app data directory in the packaged
# app, where `APP` is a throwaway extraction directory (see FROZEN above).
_SIDE = BASE if FROZEN else APP
CACHE = _data_root("REALBOOK_CACHE", _SIDE / "cache")
CACHE.mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------------ book catalog

# Book keys are shared across every transposition; only the PDF filename differs.
BOOK_META = {
    "rb1":  {"label": "Real Book Vol 1",     "short": "RB1"},
    "rb2":  {"label": "Real Book Vol 2",     "short": "RB2"},
    "nrb1": {"label": "New Real Book Vol 1", "short": "NRB1"},
    "nrb2": {"label": "New Real Book Vol 2", "short": "NRB2"},
    "nrb3": {"label": "New Real Book Vol 3", "short": "NRB3"},
}

# Book keys in the order we prefer to show a tune (classic Real Book first —
# that is what jam sessions actually read out of).
BOOK_PRIORITY = {"rb1": 0, "rb2": 1, "nrb1": 2, "nrb2": 3, "nrb3": 4}


def _books(trans):
    """Standard filename set for a transposition suffix, e.g. _C, _Eb."""
    return {
        "rb1":  f"Real_Book_Vol1{trans}.pdf",
        "rb2":  f"Real_Book_Vol2{trans}.pdf",
        "nrb1": f"New_Real_Book_Vol1{trans}.pdf",
        "nrb2": f"New_Real_Book_Vol2{trans}.pdf",
        "nrb3": f"New_Real_Book_Vol3{trans}.pdf",
    }


INSTRUMENTS = {
    "C":        {"label": "C",         "sub": "Concert · piano · guitar",  "dir": ALL / "C",        "files": _books("_C")},
    "Bb":       {"label": "B\u266d",   "sub": "Trumpet · tenor sax",       "dir": ALL / "Bb",       "files": _books("_Bb")},
    "Eb":       {"label": "E\u266d",   "sub": "Alto · baritone sax",       "dir": EB,               "files": _books("_Eb")},
    "F":        {"label": "F",         "sub": "French horn",               "dir": ALL / "F",        "files": _books("_F")},
    "BassClef": {"label": "Bass clef", "sub": "Trombone · bass",           "dir": ALL / "BassClef", "files": _books("_BassClef")},
}

DEFAULT_INSTRUMENT = "Eb"

app = FastAPI(title="RealBook Navigator")


def _log(line):
    """One line to stderr, where the LaunchAgent keeps it. Never a secret."""
    try:
        sys.stderr.write("[realbook] %s\n" % (line,))
        sys.stderr.flush()
    except Exception:
        pass


# ---------------------------------------------------------------- index loading

def _norm(s):
    s = (s or "").lower()
    s = s.replace("&", "and").replace("\u2019", "'")
    s = re.sub(r"[^a-z0-9' ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _interp(printed, anchors):
    """Piecewise-linear printed->PDF map through verified [printed, pdf] anchors."""
    pts = sorted(anchors)
    if printed <= pts[0][0]:
        return pts[0][1] + (printed - pts[0][0])
    if printed >= pts[-1][0]:
        return pts[-1][1] + (printed - pts[-1][0])
    for (p0, q0), (p1, q1) in zip(pts, pts[1:]):
        if p0 <= printed <= p1:
            if p1 == p0:
                return q0
            return q0 + (q1 - q0) * (printed - p0) / (p1 - p0)
    return None


def _map_printed(mapping, printed, title=None):
    """Convert a printed page number to a PDF page using a map_<book>.json dict.

    A map may declare `additions_titles` beside `additions_offset` for a
    back-of-book section that restarts its numbering (e.g. the classic Real
    Book "Additions" pages, which are numbered 1-13 independently).
    """
    if not mapping or printed is None:
        return None
    add = mapping.get("additions_titles")
    if add and title:
        norm = mapping.get("_addnorm")
        if norm is None:
            norm = {_norm(t) for t in add}
            mapping["_addnorm"] = norm
        if _norm(title) in norm:
            off = mapping.get("additions_offset")
            return printed + off if off is not None else None
    mode = mapping.get("mode")
    if mode == "offset" and mapping.get("offset") is not None:
        return printed + mapping["offset"]
    if mode == "anchors" and mapping.get("anchors"):
        val = _interp(printed, [tuple(a) for a in mapping["anchors"]])
        return int(round(val)) if val is not None else None
    return None


def _page_count(pdf):
    try:
        with fitz.open(str(pdf)) as d:
            return len(d)
    except Exception:
        return 0


def _load_instrument(inst):
    """Return (rows, pages_by_book) for one transposition, or ([], {}) if it has
    no indexes yet."""
    spec = INSTRUMENTS[inst]
    d = spec["dir"]
    rows = []
    pages = {}
    for key, fname in spec["files"].items():
        pdf = d / fname
        pages[key] = _page_count(pdf) if pdf.exists() else 0

    merged = d / "final_index.json"
    if merged.exists():
        for r in json.load(open(merged)):
            rows.append({
                "title": r["title"],
                "composer": r.get("composer"),
                "book": r["book"],
                "printed_page": r.get("printed_page"),
                "pdf_page": r.get("pdf_page"),
            })
    else:
        for key in spec["files"]:
            ip = d / f"index_{key}.json"
            if not ip.exists():
                continue
            mp = d / f"map_{key}.json"
            mapping = json.load(open(mp)) if mp.exists() else None
            for r in json.load(open(ip)):
                pp = r.get("printed_page")
                pdf_page = r.get("pdf_page")
                if pdf_page is None:
                    pdf_page = _map_printed(mapping, pp, r.get("title"))
                rows.append({
                    "title": r["title"],
                    "composer": r.get("composer"),
                    "book": key,
                    "printed_page": pp,
                    "pdf_page": pdf_page,
                })

    out = []
    for r in rows:
        b = r["book"]
        if b not in BOOK_META:
            continue
        n = pages.get(b, 0)
        pp = r.get("pdf_page")
        r["pdf_page"] = int(pp) if (pp and n and 1 <= int(pp) <= n) else None
        r["valid"] = r["pdf_page"] is not None
        r["norm"] = _norm(r["title"])
        if r["norm"]:
            out.append(r)
    # How many pages a tune occupies, read from the gap to the next tune in the
    # same book. One page is the norm and two is the most these books use; a
    # larger gap is a blank or an entry we cannot read, and letting the pager
    # walk into it would show a different tune under this tune's name.
    by_book = {}
    for r in out:
        if r["valid"]:
            by_book.setdefault(r["book"], []).append(r)
    for rows in by_book.values():
        rows.sort(key=lambda x: x["pdf_page"])
        for i, r in enumerate(rows):
            r["pages"] = 1
            if i + 1 < len(rows) and rows[i + 1]["pdf_page"] - r["pdf_page"] == 2:
                r["pages"] = 2
    return out, pages


# Load every instrument up front. An instrument counts as available when it has
# at least one indexed, renderable book.
INDEX = {}      # inst -> [rows]
BY_BOOK = {}    # inst -> {book -> [rows]}
PAGES = {}      # inst -> {book -> page count}
AVAILABLE = {}  # inst -> bool

for _inst in INSTRUMENTS:
    _rows, _pages = _load_instrument(_inst)
    INDEX[_inst] = _rows
    PAGES[_inst] = _pages
    _bb = {}
    for _r in _rows:
        _bb.setdefault(_r["book"], []).append(_r)
    BY_BOOK[_inst] = _bb
    AVAILABLE[_inst] = bool(_rows) and any(
        len(_bb.get(k, [])) and _pages.get(k) for k in INSTRUMENTS[_inst]["files"])


def _resolve_inst(inst):
    if inst in INSTRUMENTS and AVAILABLE.get(inst):
        return inst
    if AVAILABLE.get(DEFAULT_INSTRUMENT):
        return DEFAULT_INSTRUMENT
    for k, ok in AVAILABLE.items():
        if ok:
            return k
    return DEFAULT_INSTRUMENT


def _score(q, r):
    qn = _norm(q)
    if not qn:
        return 0.0
    t = r["norm"]
    if t == qn:
        return 1.0
    if t.startswith(qn):
        return 0.95
    if qn in t:
        return 0.85
    ratio = SequenceMatcher(None, qn, t).ratio()
    qw, tw = set(qn.split()), set(t.split())
    overlap = (len(qw & tw) / len(qw)) if qw else 0.0
    return max(ratio * 0.9, overlap * 0.8)


# ------------------------------------------------------------------ exercises
#
# A practice shelf that sits beside the charts: the sourced exercise books
# themselves (long tones, scales, modes, triads/arpeggios, intervals, rhythm),
# filed one folder per skill. Each folder carries a manifest_<cat>.json written
# when its files were sourced and verified, recording author, source and page
# count. Nothing here is generated - these are the books.

# The library side: the full-text index over the books, and the MusicXML cache
# that lets the coach read the notes rather than only the words. Both are
# optional - if they are missing the app still runs, just without notation.
LIBRARY = _data_root("REALBOOK_LIBRARY", BASE / "Library")
if str(LIBRARY) not in sys.path:
    sys.path.insert(0, str(LIBRARY))
try:
    import notation          # MusicXML -> notes a model can reason about
    import convert as omr    # page image -> MusicXML, cached
except Exception:
    notation = None
    omr = None
try:
    # The honest page reader: the note reader above, gated by a vision check
    # that refuses a page it cannot read instead of inventing notes.
    import notation_ai
except Exception:
    notation_ai = None
try:
    import fingering as fing  # written note -> saxophone fingering schematic (SVG)
except Exception:
    fing = None

EX_BASE = _data_root("REALBOOK_EXERCISES", BASE / "Exercises")

EXERCISE_CATEGORIES = [
    ("tone",      "Tone & long tones", "Air, sound, embouchure, overtones"),
    ("scales",    "Major scales",      "All 12 keys, circle of fifths"),
    ("modes",     "Modes",             "Dorian, Mixolydian, the three-scale system"),
    ("triads",    "Triads & arpeggios", "Major, minor, diminished, seventh arpeggios"),
    ("intervals", "Intervals & ear",   "Interval drilling and ear training"),
    ("rhythm",    "Rhythm & time",     "Subdivision, syncopation, sight-reading"),
    ("theory",    "Theory & harmony",  "How jazz works — theory, harmony, improvisation"),
]


def _ex_pages(path):
    try:
        with fitz.open(str(path)) as doc:
            return len(doc)
    except Exception:
        return 0


def _load_contents(d, cat):
    """Optional per-book contents: {pdf filename: [{label, page}, ...]}."""
    p = d / f"contents_{cat}.json"
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _load_exercises():
    rows = []
    for cat, label, blurb in EXERCISE_CATEGORIES:
        d = EX_BASE / cat
        man = d / f"manifest_{cat}.json"
        if not man.exists():
            continue
        try:
            items = json.loads(man.read_text(encoding="utf-8"))
        except Exception:
            continue
        contents = _load_contents(d, cat)
        for it in items:
            f = d / str(it.get("file") or "")
            if not f.exists() or f.suffix.lower() != ".pdf":
                continue
            pages = _ex_pages(f) or int(it.get("pages") or 0)
            if pages < 1:
                continue
            rows.append({
                "category": cat,
                "category_label": label,
                "title": it.get("title") or f.stem.replace("_", " ").title(),
                "author": it.get("author"),
                "pages": pages,
                "note": it.get("note"),
                "level": it.get("level") or "foundations",
                "source_url": it.get("source_url") or "",
                "license": it.get("license") or "",
                "file": f.name,
                "dir": d,
                "sections": contents.get(f.name) or [],
            })
    return rows


EXERCISES = _load_exercises()      # flat, in category order
EX_BY_CAT = {}                     # category -> [row]
for _r in EXERCISES:
    _r["idx"] = len(EX_BY_CAT.get(_r["category"], []))
    EX_BY_CAT.setdefault(_r["category"], []).append(_r)

EX_BY_FILE = {(_r["category"], _r["file"]): _r for _r in EXERCISES}


def _exercise_row(cat, idx):
    items = EX_BY_CAT.get(cat, [])
    if 0 <= idx < len(items):
        return items[idx]
    raise HTTPException(404, "no such exercise")


# ------------------------------------------------------------------------- API

# ------------------------------------------------------------ the settings keys

_KEY_FIELDS = (
    ("openai_api_key", "OPENAI_API_KEY", "OpenAI key"),
    ("gemini_api_key", "GEMINI_API_KEY", "Gemini key"),
    ("openrouter_api_key", "OPENROUTER_API_KEY", "OpenRouter key"),
    ("realbook_sentry_dsn", "REALBOOK_SENTRY_DSN", "Sentry DSN"),
)


def _masked(value):
    """A key reduced to a fingerprint, never to its characters.

    It used to show the first three and last four characters, which the agent
    reaches through the API proxy - enough of a live key to be worth protecting.
    A digest prefix and the length still tell a person which key is saved and
    whether it is whole, without handing out any of it.
    """
    if not value:
        return ""
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:8]
    return "#" + digest + " \u00b7 " + str(len(value)) + " chars"


def _key_file_for_who():
    """Which keys file the person asking owns: the instance's, or their own."""
    who = _WHO.get("")
    if not who or who == _owner_id():
        return _keys_file()
    return BASE / "people" / who / "keys.json"


def _key_value(name):
    """The key this player's work is spent on: theirs if they saved one."""
    who = _WHO.get("")
    if who and who != _owner_id():
        try:
            got = json.loads((BASE / "people" / who / "keys.json").read_text(encoding="utf-8"))
            mine = str(got.get(name) or "").strip()
            if mine:
                return mine
        except Exception:
            pass
    return (os.environ.get(name) or "").strip()


def _keys_report():
    """Every key this app knows, described but never revealed."""
    who_here = _WHO.get("")
    out = []
    for field, name, label in _KEY_FIELDS:
        value = _key_value(name)
        source, detail = KEY_SOURCES.get(name, ("", ""))
        if who_here and who_here != _owner_id() and value:
            source, detail = "saved by you", "only your own work uses it"
        out.append({"field": field, "name": name, "label": label,
                    "present": bool(value), "length": len(value),
                    "source": source if value else "",
                    "detail": detail if value else "",
                    "hint": _masked(value)})
    return out


@app.get("/api/settings")
def api_settings():
    """What this app is, where it keeps things, and which keys it can see.

    A key's value never appears here - only whether it is present, how long it
    is, where it came from and a hint. The settings screen renders this, and a
    person reading the JSON learns nothing they could spend.
    """
    keys_file = _key_file_for_who()
    try:
        writable = keys_file.parent.is_dir() and os.access(keys_file.parent, os.W_OK)
    except OSError:
        writable = False
    return {"ok": True, "version": APP_VERSION, "frozen": FROZEN,
            "data_root": str(BASE), "keys_file": str(keys_file),
            "keys_file_writable": bool(writable), "keys": _keys_report(),
            "note": ("A key already on this Mac is used automatically. A key you "
                     "paste here is yours alone: it is saved for your own practice "
                     "and takes effect at once.")}


@app.post("/api/settings/keys")
async def api_settings_keys(request: Request):
    """Save one pasted key, privately, and use it without a restart."""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "the settings request was not JSON")
    if not isinstance(body, dict):
        raise HTTPException(400, "the settings request was not an object")
    wanted = {}
    for field, name, label in _KEY_FIELDS:
        if field not in body:
            continue
        value = str(body.get(field) or "").strip()
        if not value:
            continue
        if len(value) < 20:
            raise HTTPException(400, "%s does not look like a key - it is only %d "
                                     "characters" % (label, len(value)))
        wanted[name] = value
    if not wanted:
        raise HTTPException(400, "no key was given - paste one and save again")
    root_file = _keys_file()
    keys_file = _key_file_for_who()
    existing = {}
    if keys_file.exists():
        try:
            got = json.loads(keys_file.read_text(encoding="utf-8"))
            if isinstance(got, dict):
                existing = {str(k): str(v or "") for k, v in got.items()}
        except Exception:
            existing = {}
    existing.update(wanted)
    try:
        keys_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = keys_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, keys_file)
    except OSError as e:
        raise HTTPException(500, "the key could not be saved: %s" % e)
    if str(keys_file) == str(root_file):
        # Only the owner's key becomes this process's environment. A visitor's
        # paste stays in their own folder and never becomes anyone else's default.
        for name, value in wanted.items():
            os.environ[name] = value
            KEY_SOURCES[name] = ("saved in this app", str(keys_file))
    return {"ok": True, "saved": [f for f, n, _l in _KEY_FIELDS if n in wanted],
            "keys_file": str(keys_file), "keys": _keys_report()}


@app.get("/api/map")
def api_map():
    """Where every feature lives: one directory for the whole app.

    Kept here rather than in the page so the coach, a script and a person all
    read the same answer. `where` names the control a person presses; `route`
    names the endpoint behind it when there is one.
    """
    return {"app": "RealBook Navigator", "version": APP_VERSION, "sections": [
        {"name": "Find a tune", "items": [
            {"name": "Search the books", "where": "the search box at the top of the page (#q), or press /",
             "route": "/api/search"},
            {"name": "Change instrument (C, Bb, Eb, F, Bass clef)",
             "where": "the instrument pills under the search box", "route": "/api/index"}]},
        {"name": "Read the page", "items": [
            {"name": "Open a chart", "where": "click a search result"},
            {"name": "Chord grid", "where": "the ▦ button in the chart header - opens on the right",
             "route": "/api/grid/{book}/{page}"},
            {"name": "Reference panel (fingering, scale, coach notes)",
             "where": "the 🎼 button in the chart header", "route": "/api/changes/{book}/{page}"},
            {"name": "Highlight bars, add notes", "where": "drag on the scanned page"}]},
        {"name": "Practise", "items": [
            {"name": "Play the tune / the band", "where": "the transport under the chart"},
            {"name": "Loop a region", "where": "the loop control beside the transport"},
            {"name": "Metronome and tuner", "where": "the ⏱ and 🎯 buttons in the header"},
            {"name": "Drills and lessons", "where": "the 🥁 button, or ask the coach"},
            {"name": "Scale drill for the tune's key", "where": "the 🎼 reference panel"}]},
        {"name": "Record and hear it back", "items": [
            {"name": "Record your solo", "where": "the 🎤 button in the chart header",
             "route": "/api/solo/start"},
            {"name": "Hear the take, judged", "where": 'in Your solo, press "Hear this take and judge it"',
             "route": "/api/audition/judge"}]},
        {"name": "Work with audio", "items": [
            {"name": "Separate the instruments", "where": "the 🎚 button", "route": "/api/isolate/start"},
            {"name": "Recognise the changes from a recording", "where": "the 🎧 button",
             "route": "/api/listen/start"},
            {"name": "Send a recognised take to the editor", "where": 'Open in the editor, in the listen pane'}]},
        {"name": "Edit and export", "items": [
            {"name": "Edit the chart", "where": "the ✎ button in the chart header",
             "route": "/api/chart/edit"},
            {"name": "Export one player's part (MIDI)", "where": "Editor -> Your part -> Export my part",
             "route": "/api/chart/export/midi"},
            {"name": "Export iReal Pro, MusicXML, setlist, PDF, band audio",
             "where": "Editor -> Export", "route": "/api/chart/export/{fmt}"}]},
        {"name": "Ask the coach", "items": [
            {"name": "Talk (push to talk)", "where": "the Hold to talk dock at the bottom"},
            {"name": "Judge a recorded take by voice", "where": 'ask "how did that take sound?"',
             "route": "/api/audition/judge"}]},
    ]}


@app.get("/api/index")
def api_index(inst: str = ""):
    inst = _resolve_inst(inst)
    books = []
    for k, meta in BOOK_META.items():
        books.append({
            "key": k,
            "label": meta["label"],
            "short": meta["short"],
            "count": len(BY_BOOK[inst].get(k, [])),
            "indexed": bool(BY_BOOK[inst].get(k)),
            "pages": PAGES[inst].get(k, 0),
        })
    instruments = []
    for key, spec in INSTRUMENTS.items():
        instruments.append({
            "key": key,
            "label": spec["label"],
            "sub": spec["sub"],
            "available": AVAILABLE.get(key, False),
            "count": len(INDEX[key]),
        })
    return {
        "instrument": inst,
        "total": len(INDEX[inst]),
        "books": books,
        "instruments": instruments,
    }


@app.get("/api/search")
def api_search(q: str = Query("", min_length=0), book: str = "",
               inst: str = "", limit: int = 25):
    inst = _resolve_inst(inst)
    if not q.strip() and not book:
        return {"results": [], "instrument": inst}
    pool = BY_BOOK[inst].get(book, []) if book else INDEX[inst]
    if q.strip():
        scored = [(_score(q, r), r) for r in pool]
        scored = [(s, r) for s, r in scored if s >= 0.34]
        scored.sort(key=lambda x: (-x[0], not x[1]["valid"],
                                   BOOK_PRIORITY.get(x[1]["book"], 9),
                                   x[1]["title"]))
    else:
        scored = [(0.5, r) for r in sorted(pool, key=lambda r: r["title"])]
    out = []
    for s, r in scored[:limit]:
        out.append({
            "title": r["title"],
            "composer": r["composer"],
            "book": r["book"],
            "book_label": BOOK_META[r["book"]]["label"],
            "book_short": BOOK_META[r["book"]]["short"],
            "printed_page": r["printed_page"],
            "pdf_page": r["pdf_page"],
            "pages": r.get("pages", 1),
            "valid": r["valid"],
            "score": round(s, 2),
        })
    return {"results": out, "query": q, "instrument": inst}


def _book_pdf(inst, book):
    spec = INSTRUMENTS.get(inst)
    if not spec or book not in spec["files"]:
        raise HTTPException(404, "unknown book")
    pdf = spec["dir"] / spec["files"][book]
    if not pdf.exists():
        raise HTTPException(404, "book pdf not found")
    return pdf


def _render(inst, book, page, dpi=150):
    pdf = _book_pdf(inst, book)
    key = f"{inst}_{book}_{page}_{dpi}.png"
    out = CACHE / key
    if out.exists() and out.stat().st_size > 0:
        return out
    with fitz.open(str(pdf)) as doc:
        if page < 1 or page > len(doc):
            raise HTTPException(404, "page out of range")
        pix = doc[page - 1].get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72))
        pix.save(str(out))
    return out


@app.get("/api/chart/{inst}/{book}/{page}")
def api_chart(inst: str, book: str, page: int, dpi: int = 150):
    out = _render(inst, book, page, max(80, min(dpi, 400)))
    return FileResponse(str(out), media_type="image/png",
                        headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/pdf/{inst}/{book}/{page}")
def api_pdf(inst: str, book: str, page: int):
    pdf = _book_pdf(inst, book)
    out = CACHE / f"{inst}_{book}_{page}.pdf"
    if not out.exists():
        with fitz.open(str(pdf)) as doc:
            if page < 1 or page > len(doc):
                raise HTTPException(404, "page out of range")
            nd = fitz.open()
            nd.insert_pdf(doc, from_page=page - 1, to_page=page - 1)
            nd.save(str(out))
            nd.close()
    return FileResponse(str(out), media_type="application/pdf",
                        filename=f"{book}_p{page}_{inst}.pdf")


@app.get("/api/tracks")
def api_tracks(title: str = "", q: str = "", book: str = "",
               author: str = "", page: int = 0):
    """The links for whatever is on screen: a tune, or a page of a method book.

    A tune always has a listen link first, so no song is ever shown without one.
    A practice-book page gets links named for that book and page instead of
    pretending the book is a tune.
    """
    name = (title or q or "").strip()
    if book:
        where = book + (", page %d" % page if page else "")
        t = urllib.parse.quote_plus(where)
        links = [
            {"label": "YouTube \u2014 this page", "primary": True,
             "url": "https://www.youtube.com/results?search_query=" + t},
            {"label": "YouTube \u2014 this book", "primary": False,
             "url": "https://www.youtube.com/results?search_query="
                    + urllib.parse.quote_plus(book)},
            {"label": "Spotify", "primary": False,
             "url": "https://open.spotify.com/search/" + urllib.parse.quote_plus(book)},
        ]
        return {"title": where, "kind": "book", "book": book, "page": page,
                "author": author or "", "links": links}
    t = urllib.parse.quote_plus(name)
    links = [
        {"label": "YouTube \u2014 listen", "primary": True,
         "url": "https://www.youtube.com/results?search_query=" + t + "+jazz"},
        {"label": "YouTube \u2014 backing track", "primary": False,
         "url": "https://www.youtube.com/results?search_query=" + t + "+backing+track"},
        {"label": "YouTube \u2014 play along", "primary": False,
         "url": "https://www.youtube.com/results?search_query=" + t + "+play+along+jazz"},
        {"label": "Spotify", "primary": False,
         "url": "https://open.spotify.com/search/" + t},
        {"label": "Learn Jazz Standards", "primary": False,
         "url": "https://www.learnjazzstandards.com/?s=" + t},
        {"label": "iReal Pro", "primary": False, "url": "https://www.irealpro.com/"},
    ]
    return {"title": name, "kind": "tune", "links": links}



@app.get("/api/jam")
def api_jam():
    p = APP / "jam_essentials.json"
    if not p.exists():
        return {"tiers": []}
    return json.load(open(p))


@app.get("/api/exercises")
def api_exercises(cat: str = "", q: str = ""):
    """The practice shelf: what books exist, and what is in each."""
    categories = [
        {"key": k, "label": label, "blurb": blurb,
         "count": len(EX_BY_CAT.get(k, [])),
         "pages": sum(r["pages"] for r in EX_BY_CAT.get(k, []))}
        for k, label, blurb in EXERCISE_CATEGORIES
    ]
    rows = EXERCISES
    if cat:
        rows = [r for r in rows if r["category"] == cat]
    if q:
        nq = _norm(q)
        rows = [r for r in rows
                if nq in _norm(f"{r['title']} {r['author'] or ''} {r['note'] or ''}")]
    items = []
    for r in rows:
        it = {k: v for k, v in r.items() if k not in ("dir", "sections")}
        it["has_contents"] = bool(r.get("sections"))
        it["section_count"] = len(r.get("sections") or [])
        items.append(it)
    return {
        "total": len(EXERCISES),
        "categories": categories,
        "items": items,
    }


@app.get("/api/exercise/chart/{cat}/{idx}/{page}")
def api_exercise_chart(cat: str, idx: int, page: int, dpi: int = 150, measure: int = 0):
    row = _exercise_row(cat, idx)
    dpi = max(80, min(dpi, 400))
    if measure and omr is not None:
        # Zoom to the line a bar sits on, so the coach can point at one thing.
        pdf = row["dir"] / row["file"]
        xml = omr.cache_path(pdf, page)
        if xml.exists() and notation is not None:
            if not 1 <= measure <= notation.parse(xml)["bars"]:
                raise HTTPException(404, "no such bar")
        out = CACHE / f"ex_{cat}_{idx}_{page}_m{measure}.png"
        if not out.exists() or out.stat().st_size == 0:
            try:
                im = omr.crop_bar(row["dir"] / row["file"], page, measure)
            except Exception:
                im = None
            if im is None:
                raise HTTPException(404, "cannot crop to that bar")
            im.save(str(out))
        return FileResponse(str(out), media_type="image/png",
                            headers={"Cache-Control": "public, max-age=86400"})
    out = CACHE / f"ex_{cat}_{idx}_{page}_{dpi}.png"
    if not out.exists() or out.stat().st_size == 0:
        with fitz.open(str(row["dir"] / row["file"])) as doc:
            if page < 1 or page > len(doc):
                raise HTTPException(404, "page out of range")
            pix = doc[page - 1].get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72))
            pix.save(str(out))
    return FileResponse(str(out), media_type="image/png",
                        headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/exercise/pdf/{cat}/{idx}/{page}")
def api_exercise_pdf(cat: str, idx: int, page: int):
    row = _exercise_row(cat, idx)
    out = CACHE / f"ex_{cat}_{idx}_p{page}.pdf"
    if not out.exists():
        with fitz.open(str(row["dir"] / row["file"])) as doc:
            if page < 1 or page > len(doc):
                raise HTTPException(404, "page out of range")
            nd = fitz.open()
            nd.insert_pdf(doc, from_page=page - 1, to_page=page - 1)
            nd.save(str(out))
            nd.close()
    return FileResponse(str(out), media_type="application/pdf",
                        filename=f"{row['file'].rsplit('.', 1)[0]}_p{page}.pdf")


@app.get("/api/exercise/contents/{cat}/{idx}")
def api_exercise_contents(cat: str, idx: int):
    """What is inside one book: exercise/section -> page. May be empty."""
    row = _exercise_row(cat, idx)
    return {
        "category": cat,
        "idx": idx,
        "file": row["file"],
        "title": row["title"],
        "author": row["author"],
        "pages": row["pages"],
        "sections": row.get("sections") or [],
    }


@app.get("/api/exercise/find")
def api_exercise_find(q: str = "", cat: str = "", book: str = "", limit: int = 20):
    """Search inside the books that have a contents list. Reports its own coverage,
    so the agent can be honest about what it could not search."""
    covered = [r for r in EXERCISES if r.get("sections")]
    pool = covered
    if cat:
        pool = [r for r in pool if r["category"] == cat]
    if book:
        nb = _norm(book)
        pool = [r for r in pool if nb in _norm(r["title"] + " " + r["file"])]
    nq = _norm(q)
    cap = max(1, min(limit, 100))
    matches = []
    for r in pool:
        for s in r["sections"]:
            if not nq or nq in _norm(str(s.get("label") or "")):
                matches.append({
                    "category": r["category"],
                    "category_label": r["category_label"],
                    "book": r["title"],
                    "author": r["author"],
                    "idx": r["idx"],
                    "page": s.get("page"),
                    "label": s.get("label"),
                })
                if len(matches) >= cap:
                    break
        if len(matches) >= cap:
            break
    return {
        "query": q,
        "coverage": {"books_with_contents": len(covered), "books_total": len(EXERCISES)},
        "matches": matches,
    }


# ---------------------------------------------------------------- notation
#
# Reading the music itself. homr turns a rendered page into MusicXML; we cache
# that forever, so the first ask about a page costs ~20 s and every later one is
# instant. Answers are anchored to bar numbers, and homr's staff positions let
# us crop the page to the line a bar sits on.

@app.get("/api/notation/{cat}/{idx}/{page}")
def api_notation(cat: str, idx: int, page: int, convert: int = 1):
    """The notes on a book page, bar by bar."""
    row = _exercise_row(cat, idx)
    if omr is None or notation is None:
        raise HTTPException(503, "notation support is not installed")
    if page < 1 or page > row["pages"]:
        raise HTTPException(404, "page out of range")

    pdf = row["dir"] / row["file"]

    if notation_ai is not None:
        # The honest reader answers for every page: the notes when they can be
        # read, and a plain refusal when they cannot. A refusal is a real answer
        # (rhythm-only staves, a two-column layout, a page of text), so it comes
        # back as ok:false with a reason rather than as an error the model might
        # paper over.
        try:
            rec = notation_ai.read_page(pdf, page)
        except Exception as exc:
            raise HTTPException(502, f"could not read this page: {exc}")
        if not rec.get("readable"):
            return {"ok": False, "cached": True, "readable": False,
                    "category": cat, "idx": idx, "page": page, "book": row["title"],
                    "bars": 0, "systems": 0,
                    "reason": rec.get("reason") or "this page could not be read",
                    "confidence": rec.get("confidence"), "source": rec.get("source"),
                    "note": "say plainly that this page cannot be read"}
        bars = rec.get("bars") or []
        return {"ok": True, "cached": True, "readable": True,
                "category": cat, "idx": idx, "page": page, "book": row["title"],
                "key": rec.get("key"), "bars": len(bars),
                "systems": rec.get("systems") or 0,
                "title": rec.get("title") or "", "time": rec.get("time") or "",
                "tempo": rec.get("tempo") or "", "clef": rec.get("clef") or "",
                "first_bar": rec.get("first_bar") or 1,
                "confidence": rec.get("confidence"), "source": rec.get("source"),
                "reading": notation_ai.as_text(rec),
                "measures": [{"n": b.get("n"), "key": rec.get("key"), "line": None,
                              "notes": b.get("notes") or [],
                              "rhythm": b.get("rhythm") or "",
                              "marks": b.get("marks") or [],
                              "beats": b.get("beats")} for b in bars]}

    xml = omr.cache_path(pdf, page)
    was_cached = xml.exists()
    if not was_cached:
        if not convert:
            return {"ok": False, "cached": False, "reason": "not read yet"}
        try:
            omr.convert(pdf, page)
        except Exception as exc:
            _nn = getattr(omr, "NoNotation", None)
            if _nn is not None and isinstance(exc, _nn):
                # A real answer, not an error: front matter, a fingering table, a
                # photo. Say so plainly so the coach can tell the player, instead
                # of handing back a failure the model might paper over.
                return {"ok": False, "cached": False, "category": cat, "idx": idx,
                        "page": page, "book": row["title"], "bars": 0, "systems": 0,
                        "reason": str(exc), "no_notation": True,
                        "note": "this page has no music on it - it is text or a picture"}
            raise HTTPException(502, f"could not read this page: {exc}")

    parsed = notation.parse(xml)
    boxes = notation.staff_boxes(omr.staff_path(pdf, page))
    line_of = {}
    for i in range(len(boxes)):
        lo, hi = notation.bars_on_staff(parsed["bars"], len(boxes), i)
        for b in range(lo, hi + 1):
            line_of[b] = i + 1

    return {
        "ok": True,
        "cached": was_cached,
        "category": cat,
        "idx": idx,
        "page": page,
        "book": row["title"],
        "title_read": parsed["title"],
        "title": parsed["title"],
        "time": parsed.get("time") or "",
        "clefs": parsed.get("clefs") or [],
        "clef": (parsed.get("clefs") or [""])[0],
        "tempo": "",
        "bars": parsed["bars"],
        "systems": len(boxes),
        "reading": notation.text(parsed),
        "measures": [
            {"n": m["n"], "key": m["key"], "line": line_of.get(m["n"]),
             "notes": [n["name"] for n in m["notes"] if not n.get("rest")],
             "rhythm": m.get("rhythm") or "",
             "marks": m.get("marks") or [],
             "beats": m.get("beats")}
            for m in parsed["measures"]
        ],
    }


# ---------------------------------------------------------------- library text
#
# One searchable index of the WORDS inside every practice book. Built by the
# Library toolkit (text sidecars, plus OCR for image-only scans) into an SQLite
# FTS5 table at Library/library.db. This is what lets the coach reference
# anything in any PDF: it returns real passages, each stamped with the book and
# page they came from, so the coach can quote the book and then open that page
# with open_exercise. It only ever surfaces text that is actually in the books.

LIBRARY_DB = LIBRARY / "library.db"

_STOP = set("""a an and are as at be been but by for from had has have how i if in into is it
its me my no not of on or so than that the their them then there these they this to too
was we were what when where which who why will with you your""".split())


def _fts_query(q, mode="AND", prefix=False):
    """Turn free text into a safe FTS5 query.

    A bare 'ii-V-I' would make SQLite read the hyphens as column references, so
    we tokenise hard, drop stop words, and quote every token. `mode` is AND for
    precision or OR for recall; `prefix` matches word starts."""
    toks = re.findall(r"[A-Za-z0-9#]+", (q or "").lower())
    toks = [t for t in toks if t not in _STOP and len(t) > 1]
    if not toks:
        return ""
    star = "*" if prefix else ""
    return f" {mode} ".join('"' + t + '"' + star for t in toks)


def _library_coverage():
    if not LIBRARY_DB.exists():
        return 0, 0
    try:
        con = sqlite3.connect(str(LIBRARY_DB))
        n = con.execute("SELECT COUNT(DISTINCT cat || '/' || file) FROM pages").fetchone()[0]
        con.close()
        return int(n or 0), len(EXERCISES)
    except Exception:
        return 0, len(EXERCISES)


def _run_library_match(match, cat, book, limit):
    where = ["pages MATCH ?"]
    args = [match]
    if cat:
        where.append("cat = ?")
        args.append(cat)
    if book:
        where.append("lower(file) LIKE ?")
        args.append("%" + book.lower().replace(" ", "%") + "%")
    sql = ("SELECT cat, file, page, "
           "snippet(pages, 3, '\u2039', '\u203a', ' \u2026 ', 16) AS snip "
           "FROM pages WHERE " + " AND ".join(where) + " ORDER BY rank LIMIT ?")
    args.append(limit)
    try:
        con = sqlite3.connect(str(LIBRARY_DB))
        rows = con.execute(sql, args).fetchall()
        con.close()
    except Exception:
        return []
    return rows


def _library_search(q, cat="", book="", limit=12):
    """Return (rows, mode) where rows are [(cat, file, page, snippet), ...] and
    mode is 'exact', 'broad', 'none' or None (index missing).

    Tries an exact AND first (precise), then falls back to an OR over word
    prefixes. That way a long, natural question that no single page contains
    verbatim - 'how do I use upper structure triads over a dominant chord' -
    still finds the pages that are actually about it, ranked by relevance.
    The mode tells the caller whether the hits are exact or merely related, so
    the coach can say so rather than over-claiming."""
    if not LIBRARY_DB.exists():
        return None, None
    limit = max(1, min(int(limit or 12), 50))
    first = _fts_query(q, "AND")
    second = _fts_query(q, "OR", prefix=True)
    if not first:
        return [], "none"
    rows = _run_library_match(first, cat, book, limit)
    if rows:
        return rows, "exact"
    if second:
        rows = _run_library_match(second, cat, book, limit)
        if rows:
            return rows, "broad"
    return [], "none"


@app.get("/api/library/search")
def api_library_search(q: str = "", cat: str = "", book: str = "", limit: int = 12):
    """Search the full text of every practice book. Returns real passages with
    book + page, so the coach can quote the book and open the page."""
    rows, mode = _library_search(q, cat, book, limit)
    if rows is None:
        raise HTTPException(503, "the library text index is not built")
    n_indexed, n_total = _library_coverage()
    matches = []
    for c, f, pg, snip in rows:
        row = EX_BY_FILE.get((c, f))
        matches.append({
            "category": c,
            "book": row["title"] if row else f.rsplit(".", 1)[0].replace("_", " "),
            "author": row["author"] if row else None,
            "file": f,
            "page": pg,
            "idx": row["idx"] if row else None,
            "snippet": snip,
        })
    return {
        "query": q,
        "match_mode": mode,
        "coverage": {"books_indexed": n_indexed, "books_total": n_total},
        "matches": matches,
        "changes": _changes_search(q, 6),
    }


def _changes_search(q, limit=6):
    """Pages whose machine-read chord changes match the query.

    This is the harmony half of the index: the same search that finds a book
    passage can also find "which tunes use a DMAJ7" or "tunes in D minor".
    """
    if not LIBRARY_DB.exists():
        return []
    fq = _fts_query(q)
    if not fq:
        return []
    try:
        con = sqlite3.connect(str(LIBRARY_DB))
        rows = con.execute(
            "SELECT book, page, title, key, "
            "snippet(changes, 5, '\u2039', '\u203a', ' \u2026 ', 12) "
            "FROM changes WHERE changes MATCH ? ORDER BY rank LIMIT ?",
            (fq, max(1, min(limit, 25)))).fetchall()
    except Exception:
        return []
    finally:
        try:
            con.close()
        except Exception:
            pass
    out = []
    for b, pg, title, key, snip in rows:
        out.append({"book": b, "page": pg, "title": title or "",
                    "key": key or "", "chord_snippet": snip})
    return out


def _library_page_text(cat, file, page):
    """The full indexed text of one page, or None if the index is missing."""
    if not LIBRARY_DB.exists():
        return None
    try:
        con = sqlite3.connect(str(LIBRARY_DB))
        r = con.execute(
            "SELECT text FROM pages WHERE cat = ? AND file = ? AND page = ?",
            (cat, file, int(page))).fetchone()
        con.close()
    except Exception:
        return None
    return r[0] if r else ""


@app.get("/api/library/page/{cat}/{idx}/{page}")
def api_library_page(cat: str, idx: int, page: int):
    """The full text of ONE page, so the coach can read a whole page and reason
    about it rather than only seeing a search snippet. Pair with search_library:
    search finds the pages, read_page reads them, open_exercise shows them."""
    row = _exercise_row(cat, idx)
    if not (1 <= int(page) <= int(row.get("pages") or 0)):
        raise HTTPException(404, "no such page")
    txt = _library_page_text(cat, row["file"], page)
    if txt is None:
        raise HTTPException(503, "the library text index is not built")
    txt = txt or ""
    return {
        "category": cat,
        "idx": idx,
        "page": int(page),
        "book": row["title"],
        "author": row.get("author"),
        "pages": row.get("pages"),
        "has_text": bool(txt.strip()),
        "chars": len(txt),
        "text": txt,
    }


# ------------------------------------------------------------ fingering
#
# Written note -> a schematic picture of the keys to press, drawn as a
# standalone SVG. Transcribed from the standard saxophone fingering chart.
# The renderer takes an instrument name, so more instruments can be added as
# further datasets without touching this endpoint.

FING_CACHE = CACHE / "fingering"


@app.get("/api/fingering")
def api_fingering_list(instrument: str = "saxophone"):
    """Every written note we can draw a fingering for."""
    if fing is None:
        raise HTTPException(503, "the fingering data is not installed")
    data = fing.load()
    return {"instrument": instrument,
            "range": data.get("range"),
            "notes": sorted((data.get("notes") or {}).keys())}


@app.get("/api/fingering/{note}")
def api_fingering(note: str, instrument: str = "saxophone"):
    """The fingering schematic for one written note, as an SVG image."""
    if fing is None:
        raise HTTPException(503, "the fingering data is not installed")
    try:
        svg = fing.render_svg(note, instrument=instrument)
    except KeyError:
        octaves = getattr(fing, "octaves_for", lambda _n: [])(note)
        if octaves:
            raise HTTPException(
                404, "%r is drawn as %s - a fingering depends on the octave, "
                     "so say which one" % (note, ", ".join(octaves)))
        raise HTTPException(404, f"no fingering for {note!r}")
    except Exception as e:
        raise HTTPException(502, f"fingering render failed: {e}")
    return Response(content=svg, media_type="image/svg+xml",
                    headers={"Cache-Control": "public, max-age=86400"})


# ------------------------------------------------------------ visual
#
# One deterministic picture of a chord, a scale or an interval: a piano keyboard
# and a staff, drawn by visual.py from the same theory the MIDI export uses, so a
# picture and an exported part name the same notes. The SVG is cached in memory
# by its arguments, so the same request is served the same bytes without redrawing.
_VISUAL_CACHE = {}
_VISUAL_LOCK = threading.Lock()


@app.get("/api/visual")
def api_visual(kind: str, value: str, instrument: str = "C", minor: bool = False,
               fmt: str = "svg"):
    """A chord, a scale or an interval as a piano-and-staff SVG.

    With ``fmt=json`` it also returns the notes it drew, so the page can play
    them: the sound comes from the same call that made the picture.
    """
    kind_l = (kind or "").strip().lower()
    if kind_l not in visual.KINDS:
        raise HTTPException(
            400, "unknown kind %r - it draws %s" % (kind, ", ".join(visual.KINDS)))
    if instrument not in _INSTRUMENT_INTERVAL:
        raise HTTPException(400, "unknown instrument %r" % instrument)
    key = (kind_l, str(value), instrument, bool(minor))
    with _VISUAL_LOCK:
        svg = _VISUAL_CACHE.get(key)
    if svg is None:
        try:
            svg = visual.svg(kind_l, value, instrument=instrument, minor=bool(minor))
        except ValueError as e:
            raise HTTPException(400, str(e))
        with _VISUAL_LOCK:
            _VISUAL_CACHE[key] = svg
    if (fmt or "").lower() == "json":
        try:
            sound = visual.notes_for(kind_l, value, instrument=instrument, minor=bool(minor))
        except ValueError as e:
            raise HTTPException(400, str(e))
        return {"ok": True, "kind": kind_l, "value": str(value), "instrument": instrument,
                "label": sound["label"], "notes": sound["notes"], "svg": svg}
    return Response(content=svg, media_type="image/svg+xml",
                    headers={"Cache-Control": "public, max-age=86400"})


# ------------------------------------------------------------ changes
#
# The chord changes of a page, read off the real chart by a vision model and
# cached per page. This is a machine read, so it is presented as a labelled aid
# - "changes read from the page" - and never treated as the authority.

HARMONY_AI = LIBRARY / "harmony_ai"
# The computed bar grid for our own tunes: a NEW folder beside harmony_ai. The
# harmony records themselves are only ever read by the grid.
GRID_AI = _data_root("REALBOOK_GRID", LIBRARY / "grid_ai")
# The player's own imported charts. Deliberately NOT under LIBRARY: the app's
# first-run import rewrites files there and compares sizes, so user charts live
# in the app data directory where nothing else writes.
CHARTS = _data_root("REALBOOK_CHARTS", _app_data() / "charts")
_HARMONY_CACHE = {}


def _harmony_book(book):
    """{page: record} for one book, re-read only when the file changes.

    The book name arrives from a query string, so it is checked against the shelf
    before it is joined into a path - the same guard _grid_read has. Without it
    `?book=../../anything` walked out of the harmony directory.
    """
    if book not in BOOK_META:
        return None
    p = HARMONY_AI / f"{book}.json"
    try:
        mt = p.stat().st_mtime
    except OSError:
        return None
    hit = _HARMONY_CACHE.get(book)
    if hit and hit[0] == mt:
        return hit[1]
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    pages = d.get("pages") or {}
    _HARMONY_CACHE[book] = (mt, pages)
    return pages


@app.get("/api/harmony/{book}/{page}")
def api_harmony(book: str, page: int):
    """The chord changes read off one page, with how they were read."""
    pages = _harmony_book(book)
    rec = (pages or {}).get(str(page))
    if rec is None:
        raise HTTPException(404, "no changes were read for that page")
    chords = rec.get("chords") or []
    return {
        "book": book, "page": page, "ok": rec.get("ok"),
        "title": rec.get("title"), "composer": rec.get("composer"),
        "key": rec.get("key"), "handwritten": rec.get("handwritten"),
        "chords": chords, "chord_line": " | ".join(chords),
        "unclear": rec.get("unclear", 0), "notes": rec.get("notes"),
        "source": rec.get("source", "openai vision - machine read, check the chart"),
    }


@app.get("/api/harmony")
def api_harmony_status():
    """How far the chord-reading batch has got, and how much it found."""
    books = {}
    for key in ("rb1", "rb2", "nrb1", "nrb2", "nrb3"):
        pages = _harmony_book(key) or {}
        with_ch = sum(1 for r in pages.values() if (r.get("chords") or []))
        books[key] = {"read": len(pages), "with_chords": with_ch}
    return {"books": books,
            "read": sum(b["read"] for b in books.values()),
            "with_chords": sum(b["with_chords"] for b in books.values())}


# ------------------------------------------------------------ key drill
#
# Tie the key of the tune to the fingers. The machine read gives the key of the
# page and the fingering data gives the notes we can draw, so one call can say
# "D major has F# and C#, here is every note and the fingers for it" - which is
# what you actually practise before you play the tune in that key.

_LETTERS = "CDEFGAB"
_NAT = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_MAJOR_STEPS = [2, 2, 1, 2, 2, 2, 1]
_MINOR_STEPS = [2, 1, 2, 2, 1, 2, 2]
_ACC_WORDS = [("sharp", "#"), ("flat", "b"), ("\u266f", "#"), ("\u266d", "b")]


def _parse_key(label):
    """'E flat' -> ('Eb', False); 'C sharp' -> ('C#', False); 'D minor' -> ('D', True)."""
    t = (label or "").strip().lower()
    if not t:
        return None, False
    minor = bool(re.search(r"\bminor\b", t))
    m = re.search(r"\b([a-g])(\s*(?:sharp|flat|\u266f|\u266d|#|b))?", t)
    if not m:
        return None, False
    root = m.group(1).upper()
    acc = (m.group(2) or "").strip()
    for word, sym in _ACC_WORDS:
        acc = acc.replace(word, sym)
    return root + acc[:1], minor


def _spell_scale(root, minor):
    """One octave of the key, spelled with letters and accidentals."""
    letter = root[0].upper()
    acc = root[1:2]
    start = (_NAT[letter] + (1 if acc == "#" else -1 if acc == "b" else 0)) % 12
    steps = _MINOR_STEPS if minor else _MAJOR_STEPS
    idx = _LETTERS.index(letter)
    out = []
    pc, prev, octv = start, start, 4
    for i in range(7):
        if i:
            prev = pc
            pc = (pc + steps[i - 1]) % 12
            if pc < prev:
                octv += 1
        L = _LETTERS[(idx + i) % 7]
        d = (pc - _NAT[L]) % 12
        if d > 6:
            d -= 12
        a = "" if d == 0 else ("#" * d if d > 0 else "b" * (-d))
        out.append({"letter": L, "acc": a, "oct": octv,
                    "name": f"{L}{a}{octv}", "pc": pc})
    return out


@app.get("/api/keydrill")
def api_keydrill(key: str = "", instrument: str = "saxophone"):
    """The key, its sharps and flats, and the fingers for every note of it."""
    root, minor = _parse_key(key)
    if not root:
        raise HTTPException(404, f"no key could be read from {key!r}")
    notes = _spell_scale(root, minor)
    known, norm = set(), None
    if fing is not None:
        try:
            known = set((fing.load().get("notes") or {}).keys())
            norm = getattr(fing, "normalize", None)
        except Exception:
            known = set()
    sharps, flats = [], []
    for n in notes:
        if n["acc"].startswith("#"):
            sharps.append(n["letter"] + n["acc"])
        elif n["acc"].startswith("b"):
            flats.append(n["letter"] + n["acc"])
    def _enh_oct(name):
        """B#5 is C6 and Cb4 is B3 - the one enharmonic move that shifts octave."""
        m = re.match(r"^([A-G])([#b]+)?(\d)$", name)
        if not m:
            return None
        pair = {"B#": ("C", 1), "Cb": ("B", -1)}.get(m.group(1) + (m.group(2) or ""))
        return f"{pair[0]}{int(m.group(3)) + pair[1]}" if pair else None

    def _has(name):
        if norm is None:
            return name in known
        if norm(name) in known:
            return True
        alt = _enh_oct(name)
        return bool(alt) and norm(alt) in known

    out = [{"name": n["name"], "degree": i + 1, "accidental": n["acc"],
            "has_fingering": _has(n["name"])}
           for i, n in enumerate(notes)]
    bits = []
    if sharps:
        bits.append("sharps " + ", ".join(sharps))
    if flats:
        bits.append("flats " + ", ".join(flats))
    explain = (f"{root}{' minor' if minor else ' major'}: "
               + (" and ".join(bits) if bits else "no sharps or flats")
               + ". Play the scale, then find those notes in the tune.")
    return {"key": key, "root": root, "minor": minor, "instrument": instrument,
            "notes": out, "sharps": sharps, "flats": flats,
            "accidentals": sharps + flats, "explain": explain,
            "source": "spelled from the key; fingerings from the chart"}


# ---------------------------------------------------------- lesson plans
#
# "Teach me everything about a key, using songs, then connect it to exercises."
# One plan assembled from the pieces we already have: the curated jam tunes and
# curriculum songs (each with its key), the scale library, the practice shelf's
# section labels, and the searchable text of every book.

# A key root is written with an uppercase letter and starts a word. Being
# case-sensitive matters: "blues" and "bebop" must NOT read as keys, and
# "varies" must not read as A minor.
_KEY_RE = re.compile(r"\b([A-G])([#b]?)\s*(m|min|minor|maj|major)?\b")
_SCALE_PLAN = {
    "major": ["ionian", "dorian", "mixolydian", "lydian", "locrian",
              "blues", "major_pentatonic"],
    "minor": ["aeolian", "dorian", "phrygian", "harmonic_minor",
              "blues", "minor_pentatonic"],
}


def _label_roots(raw):
    """Every root a key label mentions: 'Gm / Bb' -> [('G', True), ('Bb', False)]."""
    out = []
    for m in _KEY_RE.finditer((raw or "").strip()):
        letter = m.group(1).upper()
        acc = (m.group(2) or "").replace("\u266f", "#").replace("\u266d", "b")
        out.append((letter + acc, bool(m.group(3))))
    return out


def _key_root(raw):
    """First root in a key label: 'Gm / Bb' -> ('G', True); 'Bb' -> ('Bb', False)."""
    roots = _label_roots(raw)
    return roots[0] if roots else (None, False)


def _load_jam():
    try:
        return json.loads((APP / "jam_essentials.json").read_text(encoding="utf-8"))
    except Exception:
        return {"tiers": []}


def _songs_for_key(root, minor=False):
    """Curated jam tunes and curriculum songs whose key label uses this root.
    Labels are free text, so we match the exact root and put the ones whose mode
    agrees with the request first."""
    if not root:
        return []

    def hit(label):
        return any(r == root for r, _m in _label_roots(label))

    def mode_of(label):
        for r, m in _label_roots(label):
            if r == root:
                return m
        return False

    out = []
    for tier in _load_jam().get("tiers", []):
        for t in tier.get("tunes", []):
            if hit(t.get("key", "")):
                out.append({"title": t.get("title"), "key": t.get("key"),
                            "from": tier.get("name"),
                            "minor": mode_of(t.get("key", ""))})
    for lvl in (_coach_json("curriculum.json", {"levels": []}) or {}).get("levels", []):
        for s in lvl.get("songs", []):
            if hit(s.get("key", "")):
                out.append({"title": s.get("title"), "key": s.get("key"),
                            "from": lvl.get("name"), "teaches": s.get("teaches", []),
                            "minor": mode_of(s.get("key", ""))})
    out.sort(key=lambda x: (bool(x.get("minor")) != bool(minor),
                            (x.get("title") or "").lower()))
    return out


def _scales_for_key(root, minor):
    if not root:
        return []
    book = _coach_json("scales.json", {"scales": []}) or {}
    by_id = {s.get("id"): s for s in book.get("scales", [])}
    out = []
    for sid in _SCALE_PLAN["minor" if minor else "major"]:
        s = by_id.get(sid)
        if s:
            out.append({"id": sid, "name": s.get("name"), "root": root,
                        "tell": s.get("tell"), "tip": s.get("tip")})
    return out


def _pages_for_topic(topic, limit=8):
    """Book pages whose text mentions the topic."""
    if not topic:
        return []
    rows, mode = _library_search(topic, "", "", limit)
    out = []
    for cat, file, page, snip in (rows or []):
        row = EX_BY_FILE.get((cat, file)) or {}
        out.append({"category": cat, "book": row.get("title", file),
                    "author": row.get("author", ""), "idx": row.get("idx"),
                    "page": page, "quote": snip, "match_mode": mode})
    return out


def _contents_for_topic(topic, limit=8):
    """Shelf sections whose label mentions the topic."""
    nq = _norm(topic)
    if not nq:
        return []
    out = []
    for r in EXERCISES:
        for sec in (r.get("sections") or []):
            if nq in _norm(sec.get("label", "")):
                out.append({"category": r["category"], "idx": r["idx"],
                            "book": r["title"], "author": r.get("author", ""),
                            "page": sec.get("page"), "label": sec.get("label")})
                break
    return out[:limit]


def _plan_steps(root, minor, songs, scales, sections, pages):
    steps = []
    if root and scales:
        steps.append(f"Sound: learn {scales[0]['name']} rooted on {root} - "
                     "that is the colour of this key.")
    for s in (songs or [])[:3]:
        steps.append(f"Song: play {s['title']} ({s.get('key', '')}) - it puts this key to work.")
    for sec in (sections or [])[:2]:
        steps.append(f"Drill: {sec['label']} in {sec['book']}, page {sec['page']}.")
    for p in (pages or [])[:1]:
        steps.append(f"Read: what {p['book']} says, page {p['page']}.")
    return steps


# ------------------------------------------------- expanding what a page gives
# The player asked for the book's own material to be taken further, not replaced.
# So an expansion is built ONLY from the figure printed on the page: the same
# notes, sequenced up the key the page is written in. Nothing new is invented -
# if the page cannot be read, or does not say its key, the honest answer is no.

def _name_midi(name):
    """'C4' -> 60."""
    m = re.match(r"^([A-Ga-g])([#b]{0,2})(-?\d)$", str(name or "").strip())
    if not m:
        return None
    letter = m.group(1).upper()
    alter = 1 if "#" in m.group(2) else -1 if "b" in m.group(2) else 0
    return (_NAT[letter] + alter) % 12 + (int(m.group(3)) + 1) * 12


def _expand_page(cat, idx, page, key="", bars=4):
    """The page's own figure, sequenced up its own key: I, II, III, V, home."""
    row = _exercise_row(cat, idx)
    if notation_ai is None:
        raise HTTPException(503, "the pages cannot be read on this build")
    if page < 1 or page > row["pages"]:
        raise HTTPException(404, "page out of range")
    rec = notation_ai.read_page(row["dir"] / row["file"], page)
    if not rec.get("readable"):
        return {"ok": False, "category": cat, "idx": idx, "page": page,
                "book": row["title"], "author": row["author"],
                "reason": rec.get("reason") or "this page could not be read",
                "note": "this page cannot be read, so there is nothing here to build on"}
    figures = [b for b in (rec.get("bars") or []) if (b.get("notes") or [])]
    if not figures:
        return {"ok": False, "category": cat, "idx": idx, "page": page,
                "book": row["title"], "author": row["author"],
                "reason": "no notes were found on this page",
                "note": "there are no notes on this page to build on"}
    figure = list(figures[0]["notes"])
    said = key or rec.get("key") or ""
    root, minor = _parse_key(said)
    if not root:
        return {"ok": False, "category": cat, "idx": idx, "page": page,
                "book": row["title"], "author": row["author"],
                "reason": "the page does not say what key it is in",
                "note": "without the key this page is in, an expansion would be a guess"}
    root_l, root_alt = _split_root(root)
    root = (root_l or "C") + _acc_str(root_alt)
    scale = _spell_scale(root, minor)
    tonic = _NAT[scale[0]["letter"]] + (1 if scale[0]["acc"] == "#" else -1 if scale[0]["acc"] == "b" else 0)
    fifths = _fifths_for(root, minor)
    order = [0, 1, 2, 4][:max(1, min(int(bars or 4), 4))]
    deg_pcs = [(_NAT[s["letter"]] +
                (1 if s["acc"] == "#" else -1 if s["acc"] == "b" else 0)) % 12 for s in scale]
    measures, steps = [], []
    for i in order:
        # DIATONIC transposition: a note that belongs to the key moves by that many
        # steps of the key's own scale, so the sequence stays in the key instead of
        # picking up sharps and flats the page never printed.
        moved = []
        for n in figure:
            mid = _name_midi(n)
            if mid is None:
                continue
            nm = re.match(r"^([A-G])([#b]*)(-?\d)$", n.strip())
            pc = mid % 12
            j = deg_pcs.index(pc) if pc in deg_pcs else None
            if j is None:                      # not in the key: move by the interval
                step_l, alt = _spell_pc(fifths, (pc + (_NAT[scale[i]["letter"]] - tonic)) % 12)
                moved.append("%s%s%d" % (step_l, _acc_str(alt), (mid + (_NAT[scale[i]["letter"]] - tonic)) // 12 - 1))
                continue
            s = scale[(j + i) % 7]
            old_step = _LETTERS.index(nm.group(1)) + int(nm.group(3)) * 7
            new_step = old_step + ((j + i) % 7 - j) + 7 * ((j + i) // 7)
            octv = (new_step - _LETTERS.index(s["letter"])) // 7
            moved.append("%s%s%d" % (s["letter"], s["acc"], octv))
        measures.append({"n": i + 1, "key": said, "degree": i + 1,
                         "notes": moved, "from": "the figure on page %d, moved up %d step%s of %s"
                         % (page, i, "" if i == 1 else "s", said)})
        steps.append("bar %d: the same figure starting on %s, %s of %s"
                     % (i + 1, moved[0] if moved else "?",
                        "as printed" if i == 0 else "moved up %d step%s of the key" % (i, "" if i == 1 else "s"),
                        said))
    return {"ok": True, "category": cat, "idx": idx, "page": page,
            "book": row["title"], "author": row["author"],
            "key": said, "root": root, "minor": bool(minor),
            "figure": figure, "measures": measures,
            "reading": " · ".join(" | ".join(m["notes"]) for m in measures),
            "steps": steps,
            "note": "every note here comes from the figure printed on page %d; "
                    "it is that figure sequenced up %s, not new material" % (page, said)}


@app.get("/api/exercise/expand")
def api_exercise_expand(cat: str, idx: int, page: int, key: str = "", bars: int = 4):
    """A page's own figure, sequenced up its key."""
    return _expand_page(cat, idx, page, key=key, bars=bars)


# ------------------------------------------------- practise from the books
#
# "What do I practise for THIS tune" is answered with pages, not with invented
# drills. The tune's written key and the qualities its changes actually use are
# read off the chart, and the shelf of practice books is searched for the pages
# that teach exactly that. Every pick carries the sentence saying why it is
# there, and the same tune always produces the same plan: the rules are fixed
# and the tie-break is by category, then book, then page - never by a model.

_QUALITY_WORDS = {
    "maj7": ("major 7th", "major seventh", "maj7", "ionian"),
    "dom7": ("dominant 7th", "dominant seventh", "dominant"),
    "min7": ("minor 7th", "minor seventh", "dorian", "minor"),
    "min": ("minor scale", "minor", "dorian"),
    "half-dim": ("half diminished", "half-diminished", "diminished"),
    "dim": ("diminished", "whole tone"),
    "sus": ("sus", "suspended"),
    "aug": ("augmented", "whole tone"),
    "maj": ("major scale", "major"),
}
_QUALITY_NAME = {
    "maj7": "major 7th chords", "dom7": "dominant 7th chords",
    "min7": "minor 7th chords", "min": "minor chords",
    "half-dim": "half-diminished chords", "dim": "diminished chords",
    "sus": "suspended chords", "aug": "augmented chords",
    "maj": "major triads",
}
_CAT_ORDER = {k: i for i, (k, _l, _b) in enumerate(EXERCISE_CATEGORIES)}
_SHELF_CACHE = []


def _chord_quality(sym):
    """'E-7' -> 'min7'; 'Bb^7' -> 'maj7'; 'G7b9' -> 'dom7'; 'F#h7' -> 'half-dim'."""
    m = _CHORD_ROOT.match(sym or "")
    if not m:
        return None
    q = (sym or "")[m.end():].strip().lower()
    if q.startswith("^") or "maj" in q:
        return "maj7"
    if q.startswith("h") or "\u00f8" in q or "half" in q:
        return "half-dim"
    if q.startswith("o") or "\u00b0" in q or "dim" in q:
        return "dim"
    if q.startswith("sus"):
        return "sus"
    if q.startswith("+") or "aug" in q:
        return "aug"
    if q.startswith("-") or q.startswith("min") or q == "m" or q.startswith("m"):
        if "b5" in q:
            return "half-dim"
        return "min7" if re.search(r"7|9|11|13", q) else "min"
    if q.startswith("6") or not q:
        return "maj"
    return "dom7"


def _shelf_sections():
    """Every section of every practice book, normalised once."""
    if _SHELF_CACHE:
        return _SHELF_CACHE
    for r in EXERCISES:
        for sec in (r.get("sections") or []):
            label = sec.get("label") or ""
            _SHELF_CACHE.append({
                "category": r["category"], "idx": r["idx"],
                "book": r.get("title", ""), "author": r.get("author", ""),
                "page": sec.get("page"), "label": label,
                "_n": _norm(label),
                "_pcs": {pc for pc in (_root_pc(x) for x, _m in _label_roots(label))
                         if pc is not None} if label else set(),
            })
    return _SHELF_CACHE


def _shelf_pick(words, root=None, require_root=False):
    """The most specific section whose label says one of `words`. Deterministic:
    score first, then category order, book title, page."""
    want = _root_pc(root) if root else None
    best = None
    for s in _shelf_sections():
        n = s["_n"]
        if not any(w in n for w in words):
            continue
        if require_root and (want is None or want not in s["_pcs"]):
            continue
        score = 0
        if want is not None and want in s["_pcs"]:
            score += 10
        score += max(0, 6 - (len(n) // 40))
        key = (-score, _CAT_ORDER.get(s["category"], 99),
               s["book"].lower(), s["page"] or 0, s["label"])
        if best is None or key < best[0]:
            best = (key, s)
    return best[1] if best else None


def _root_pc(root):
    letter, alter = _split_root(root)
    if letter is None or letter not in _NAT:
        return None
    return _tone(letter, alter)


def _is_blues(chords, key_root, key_minor):
    """A dominant tonic and a dominant IV and V is a blues, whatever the form."""
    if key_minor or not key_root:
        return False
    pcs = []
    for c in chords:
        m = _CHORD_ROOT.match(c or "")
        if m and _chord_quality(c) in ("dom7", "dom"):
            letter, alter = _split_root(m.group(1) + (m.group(2) or ""))
            pcs.append((_tone(letter, alter), _chord_quality(c)))
    tonic = _root_pc(key_root)
    if tonic is None:
        return False
    got = {pc for pc, _q in pcs}
    return tonic in got and (tonic + 5) % 12 in got and (tonic + 7) % 12 in got


def _has_ii_v(chords):
    """A minor-ish chord resolving down a fifth to a dominant - the tune's engine."""
    seq = []
    for c in chords:
        m = _CHORD_ROOT.match(c or "")
        if not m:
            continue
        letter, alter = _split_root(m.group(1) + (m.group(2) or ""))
        seq.append((_tone(letter, alter), _chord_quality(c)))
    for (pa, qa), (pb, qb) in zip(seq, seq[1:]):
        if qa in ("min7", "min", "half-dim", "dim") and qb == "dom7" \
                and (pa + 5) % 12 == pb:
            return True
    return False


def _practice_pick(s, why, kind):
    return {"category": s["category"], "idx": s["idx"], "book": s["book"],
            "author": s["author"], "page": s["page"], "label": s["label"],
            "why": why, "kind": kind}


def _practice_plan(book, page, instrument, title):
    """Real pages for one tune, derived from its written key and its changes."""
    # A BOOK THAT IS NOT ON THE SHELF IS NOT A PLAN. The harmony read refuses an
    # unknown book now, but this route used to turn that refusal into a warm-up
    # plan and answer 200 - which read as "yes, that book exists". It is a plain
    # 404 here, before anything is read.
    if book and book not in BOOK_META:
        raise HTTPException(404, "there is no such book on the shelf - open a tune "
                                 "and the plan is built from the page you are on")
    tune = {"title": title or None, "book": book or None, "page": page or None,
            "key": None, "chords": [], "qualities": {}, "blues": False}
    changes_read, note = False, ""
    chords, key_root, key_minor = [], None, False
    try:
        ch = api_changes(book, page, instrument=instrument or "Eb", title=title)
        chords = ch.get("chords") or []
        changes_read = bool(chords)
        key = ch.get("written_key") or ch.get("key_detected") or ""
        key_root, key_minor = _key_root(key)
        tune.update({"title": ch.get("title") or title, "key": key,
                     "chords": chords, "qualities": {}})
    except HTTPException as e:
        note = ("The changes on this page could not be read"
                + (f" ({e.detail})" if e.detail else "")
                + ", so this is a warm-up plan rather than one built from the tune's chords.")
    except Exception as e:  # a broken chart must not break the practice pane
        note = f"The changes on this page could not be read ({e}), so this is a warm-up plan."

    counts = {}
    for c in chords:
        q = _chord_quality(c)
        if q:
            counts[q] = counts.get(q, 0) + 1
    tune["qualities"] = counts
    blues = _is_blues(chords, key_root, key_minor)
    tune["blues"] = blues if changes_read else False

    picks, used = [], set()

    def add(s, why, kind):
        if not s or (s["category"], s["idx"], s["page"]) in used:
            return
        used.add((s["category"], s["idx"], s["page"]))
        picks.append(_practice_pick(s, why, kind))

    # 1. Sound. A horn is a horn: the long-tone page comes first every time.
    s = _shelf_pick(("long tone", "long tones", "overtone"))
    add(s, f"Nothing in {tune['title'] or 'this tune'} sounds right until the horn does - "
           f"start here: {s['book'] if s else ''}, page {s['page'] if s else ''}.",
        "sound")

    if changes_read:
        # 2. The key the tune is written in.
        if key_root:
            words = ("minor scale", "dorian", "minor") if key_minor else ("major scale", "modes", "scale")
            s = _shelf_pick(words, root=key_root, require_root=True)
            add(s, f"{tune['title']} is written in {tune['key']} on your part, and "
                   f"{s['book'] if s else ''} page {s['page'] if s else ''} is the scale under it.",
                "key")

        # 3. The quality the changes lean on most.
        ranked = [q for q in sorted(counts, key=lambda q: (-counts[q], _CAT_ORDER.get("tone", 0), q))
                  if q in _QUALITY_WORDS]
        if ranked:
            q = ranked[0]
            s = _shelf_pick(_QUALITY_WORDS[q])
            add(s, f"{counts[q]} of the {len(chords)} chords on this page are "
                   f"{_QUALITY_NAME.get(q, q)} - {s['book'] if s else ''} page "
                   f"{s['page'] if s else ''} works that sound.", "quality")

        # 4. The shape of the tune: a blues gets the blues, a ii-V tune gets ii-V.
        if blues:
            s = _shelf_pick(("blues",))
            add(s, "The changes are a blues (dominant tonic, dominant IV and V), "
                   f"and {s['book'] if s else ''} page {s['page'] if s else ''} teaches that language.",
                "blues")
        elif _has_ii_v(chords):
            s = _shelf_pick(("ii v", "two five", "turnaround"))
            add(s, "The changes move by ii-V, which is the engine of the tune - "
                   f"{s['book'] if s else ''} page {s['page'] if s else ''} drills the move.",
                "ii-v")

        # 5. The chord that is not the everyday one, if the tune has one.
        odd = [q for q in ("half-dim", "dim", "sus", "aug") if counts.get(q)]
        if odd and len(picks) < 5:
            q = odd[0]
            s = _shelf_pick(_QUALITY_WORDS[q])
            add(s, f"This tune uses {_QUALITY_NAME.get(q, q)} ({counts[q]} of them), "
                   f"which the changes do not otherwise prepare - {s['book'] if s else ''} "
                   f"page {s['page'] if s else ''}.", "colour")
    else:
        s = _shelf_pick(("chromatic", "scales"))
        add(s, "With no changes read, the honest work is the fundamentals - "
               f"{s['book'] if s else ''} page {s['page'] if s else ''}.", "fundamentals")

    return {
        "tune": tune,
        "picks": picks,
        "changes_read": changes_read,
        "note": note,
        "coverage": {"books": len(EXERCISES),
                     "sections": len(_shelf_sections()),
                     "books_with_sections": sum(1 for r in EXERCISES if r.get("sections"))},
    }


# ------------------------------------------------------ changes & transpose
#
# The machine read gives one page's chords as symbols - "E-7", "DMA7", "B7b9" -
# written in the key the book is printed in. To play the tune in another key
# only the ROOT of each symbol has to move: the quality the player reads is the
# book's own and is carried through untouched.
#
# The new root is spelled by INTERVAL - the letter advances by the interval's
# diatonic steps, then the accidental is adjusted to land on the right pitch
# class - which is what makes E flat up a fourth come out A flat rather than
# G#. Choosing an accidental modulo 12 is exactly what produces the A#/E#
# mis-spellings players complain about, so it is not done here.

_CHORD_ROOT = re.compile(r"^([A-G])([#b\u266f\u266d]{0,2})")

# The spellings a musician would write for each of the 12 pitch classes, and
# the fallback a transposed root drops back to when spelling it by interval
# would need more than a double accidental.
_CONCERT_MAJOR = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
_CONCERT_MINOR = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "G#", "A", "Bb", "B"]


def _acc_mag(a):
    """The root's accidental, from the glyphs after the letter.

    A two-glyph group is a real double accidental only when both glyphs point
    the same way ('##', 'b\u266d'). A MIXED pair ('#b') is never a root
    spelling - the second glyph begins the chord extension, so F#b9 is F sharp
    with a flat ninth and F#bass is F sharp over a bass note. Reading that
    second glyph as part of the root would move the whole chord a semitone, and
    both tokens really occur in the library.
    """
    if not a:
        return 0
    d = 1 if a[0] in "#\u266f" else -1
    if len(a) > 1:
        second = 1 if a[1] in "#\u266f" else -1
        if second == d:
            return d * 2
    return d


def _acc_str(d):
    """Accidentals for a signed count: 1 -> '#', -2 -> 'bb'.

    A lookup table is not used here on purpose: `.get(d, "")` would silently
    drop anything past a double accidental and quietly change the pitch of the
    chord, which is the one thing this function must never do.
    """
    return ("#" * d) if d > 0 else ("b" * -d)

# Written pitch is what the player reads. An Eb alto or baritone sax sounds a
# major sixth below what is written, so that part is the concert key up a major
# sixth; a Bb part is up a major second. Bass clef reads at concert pitch.
_INSTRUMENT_INTERVAL = {
    "C": (0, 0), "BassClef": (0, 0),
    "Bb": (1, 2),     # up a major 2nd
    "Eb": (5, 9),     # up a major 6th
    "F": (4, 7),      # up a perfect 5th
}


def _split_root(root):
    """'Eb' -> ('E', -1); 'F#' -> ('F', 1); '' -> (None, 0)."""
    if not root:
        return None, 0
    a = root[1:2]
    return root[0], (1 if a == "#" else -1 if a == "b" else 0)


def _tone(letter, alter):
    """Pitch class 0-11 of a letter plus an accidental."""
    return (_NAT[letter] + alter) % 12


def _parse_chord(tok):
    """('E', -1, '-7') for 'E-7'; ('G', 0, '7') for '(G7)'. None if no root."""
    t = (tok or "").strip()
    if not t:
        return None
    if t.startswith("(") and t.endswith(")"):
        t = t[1:-1].strip()
    m = _CHORD_ROOT.match(t)
    if not m:
        return None
    return m.group(1), _acc_mag(m.group(2)), t[m.end():]


def _shift_root(letter, alter, steps, semis):
    """Move a root by an interval, spelled by the interval, not modulo 12."""
    L = _LETTERS[(_LETTERS.index(letter) + steps) % 7]
    d = (_tone(letter, alter) + semis - _NAT[L]) % 12
    if d > 6:
        d -= 12
    if abs(d) > 2:
        # Spelling it by the interval wants a triple accidental, which only
        # happens for a root the machine read already spelled oddly (a B sharp,
        # a doubled sharp). Give the same pitch in its ordinary spelling rather
        # than a chord nobody can read.
        return _CONCERT_MAJOR[(_tone(letter, alter) + semis) % 12]
    return L + _acc_str(d)


def _shift_symbol(tok, steps, semis):
    """One chord symbol into another key. The suffix passes through verbatim;
    a slash bass note moves with the root."""
    pr = _parse_chord(tok)
    if pr is None:
        return tok
    letter, alter, suf = pr
    out = _shift_root(letter, alter, steps, semis)
    if "/" in suf:
        head, _, bass = suf.rpartition("/")
        pb = _parse_chord(bass)
        if pb:
            return out + head + "/" + _shift_root(pb[0], pb[1], steps, semis) + pb[2]
    return out + suf


def _key_interval(root_from, root_to):
    """Diatonic steps + semitones from one key root to another, taken from the
    letter names so the result is the interval a musician would name."""
    lf, af = _split_root(root_from)
    lt, at = _split_root(root_to)
    steps = (_LETTERS.index(lt) - _LETTERS.index(lf)) % 7
    semis = (_tone(lt, at) - _tone(lf, af)) % 12
    if semis > 6:
        semis -= 12
    return steps, semis


# The vision read is noisy about keys the same way it is about chords: a tune
# comes back "in D#" when it is plainly in Eb, or "Gb" when it is F#. Those
# spellings matter, because an interval measured between two odd spellings
# forces every chord into the same letter (D# to Db is a same-letter move, so a
# C chord comes out Cbb). Snapping both keys to the spelling a musician would
# write keeps the intervals ordinary and the chord spellings readable. The
# spellings themselves live at the top of this section (_CONCERT_MAJOR).

def _canonical_key(root, minor):
    """'D#' -> 'Eb'; 'C#' minor stays 'C#'; None stays None.

    A string that is not a key at all (a hostile caller's stand-in) is None, so
    the caller prints the solo in C rather than crashing on a missing note name.
    """
    letter, alter = _split_root(root)
    if letter is None or letter not in _NAT:
        return None
    return (_CONCERT_MINOR if minor else _CONCERT_MAJOR)[_tone(letter, alter)]


def _written_interval(canon_from, canon_inst):
    """Steps and semitones from the book's key to the key the player reads."""
    if not canon_from or not canon_inst:
        return 0, 0
    return _key_interval(canon_from, canon_inst)


_MAJOR_SCALE = (0, 2, 4, 5, 7, 9, 11)
_MINOR_SCALE = (0, 2, 3, 5, 7, 8, 10)


def _is_dominant(suf):
    """Is this chord suffix a dominant seventh (V7), not a major or minor 7?"""
    if "7" not in suf:
        return False
    s = suf.lower()
    return not any(t in s for t in ("maj", "ma7", "m7", "mi7", "-7"))


def _detect_key(chords):
    """The key these chords are most likely written in, as (root, minor).

    The key the vision read reports cannot be trusted - it called the E flat
    book's Autumn in New York "E flat" when the page is plainly in D - so the
    key is worked out from the chords. Each root is weighed against all 24 keys
    by how much of the page that key explains: a root inside the key's scale
    counts, a root outside counts against, and two things a standard does that
    straying roots cannot fake decide it - a dominant seventh landing on the
    key's own tonic (the V7 - I cadence that ends most phrases) counts a lot,
    and a page whose last chord IS the tonic counts a lot again, because that is
    how a standard signs off. The minor form is marked down so a major key wins
    a dead heat with its relative minor. It is a reading, not a fact, and the
    screen says so.
    """
    roots = []
    for tok in chords:
        pr = _parse_chord(tok)
        if pr is not None:
            roots.append((_tone(pr[0], pr[1]), pr[2]))
    if not roots:
        return None, False

    counts = {}
    for pc, _suf in roots:
        counts[pc] = counts.get(pc, 0) + 1
    first = roots[0][0]
    last = roots[-1][0]

    def _is_minor_q(suf):
        s = suf.lower()
        return s.startswith("-") or s.startswith("mi") or (s.startswith("m") and not s.startswith("ma"))

    best = None
    for tonic in range(12):
        tonic_maj = tonic_min = False
        for pc, suf in roots:
            if pc == tonic:
                if _is_minor_q(suf):
                    tonic_min = True
                else:
                    tonic_maj = True
        for minor in (False, True):
            scale = {(tonic + s) % 12 for s in (_MINOR_SCALE if minor else _MAJOR_SCALE)}
            # Membership is only a mild vote. Borrowed chords (a bVII7, a bIII7,
            # the bVI) are ordinary in jazz, so counting them hard is exactly what
            # makes a tune that ends G7-C6 read as C minor. The tonality signals
            # below are what a player would actually go by, and they outweigh it.
            score = sum(n * (1 if pc in scale else -1) for pc, n in counts.items())
            for (pc, suf), (npc, _s) in zip(roots, roots[1:]):
                if npc == tonic and (pc - npc) % 12 == 7 and _is_dominant(suf):
                    score += 10          # a dominant resolving to the tonic
            if last == tonic:
                score += 8
            if first == tonic:
                score += 4
            elif first == (tonic + 2) % 12:
                score += 2               # a tune that opens on its own ii
            if tonic_maj and not tonic_min:
                score += 10 if not minor else -10
            if tonic_min and not tonic_maj:
                score += 10 if minor else -10
            if minor:
                score -= 1               # let the relative major win a dead heat
            if best is None or score > best[0]:
                best = (score, _CONCERT_MINOR[tonic] if minor else _CONCERT_MAJOR[tonic], minor)
    return best[1], best[2]


def _changes_move(src_written, key, minor, instrument):
    """How one page's chords move, as (steps, semis, key_to, written_key).

    The reader transcribed the E FLAT book, so `src_written` is the written key
    of the E flat part, not a concert key. With no `key` asked for, the chords
    move by the difference between the player's instrument and the E flat part -
    an E flat player reads their own chart unchanged, a concert reader (C or bass
    clef) reads it down a major sixth, a B flat player down a fifth. When `key`
    names the concert key to play the tune in, the player's part is that key plus
    their instrument's interval. Either way the move is measured once, from the
    source key to the key the player reads; adding two step/semitone pairs
    instead carries the octave along and spells ordinary chords with things like
    F###, which is why it is not done here.
    """
    mode = " minor" if minor else " major"
    eb_steps, eb_semis = _INSTRUMENT_INTERVAL["Eb"]
    isteps, isemis = _INSTRUMENT_INTERVAL[instrument]

    def moved(canon, steps, semis):
        if not canon:
            return None
        lr, ar = _split_root(canon)
        return _shift_root(lr, ar, steps, semis)

    root_req, _r = _key_root(key) if key else (None, False)
    if root_req:
        # The player named the concert key they want to play the tune in.
        concert = _canonical_key(root_req, minor)
        written = moved(concert, isteps, isemis)
    else:
        # No request: the source is the E flat part, so the concert key is it
        # back down a major sixth and the player's part is their own interval
        # from that source (an E flat part is the source unchanged).
        concert = moved(src_written, -eb_steps, -eb_semis)
        written = moved(src_written, isteps - eb_steps, isemis - eb_semis)

    steps, semis = _written_interval(src_written, written)
    key_to = (concert + mode) if concert else None
    written_key = (written + mode) if written else None
    return steps, semis, key_to, written_key


_EB_BY_TITLE = {}        # book -> {normalised title: [eb pdf page, ...]}
_EB_LISTED = {}          # book -> {normalised title: [page, ...]} the book's own index names


def _title_key(s):
    """A title reduced to what survives OCR noise: its letters and digits."""
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def _harmony_title_matches(rec, title):
    if not title:
        return True
    requested = _title_key(title)
    return bool(requested) and _title_key(rec.get("title")) == requested


def _eb_index(book):
    """Which E flat pdf page each tune sits on, for one book.

    The chord read covers the E FLAT edition, so a page number from another
    instrument's edition names a different tune. The tune is found by name
    instead. Two title sources feed this, and they are NOT equal: the book's
    own published index comes first, because that is the page the E flat book
    itself uses (and the page the E flat search returns), and the vision read's
    records only fill in what the index does not list. A tune printed twice -
    a second copy at the back of the book - must not make its title look
    ambiguous, or the title would resolve to no page at all.
    """
    if book in _EB_BY_TITLE:
        return _EB_BY_TITLE[book]
    idx = {}
    listed = {}
    records = {}

    def add(into, title, pg):
        k = _title_key(title)
        if not k or not pg:
            return
        pages = into.setdefault(k, [])
        if int(pg) not in pages:
            pages.append(int(pg))

    fp = BASE / "RealBook-Eb" / "final_index.json"
    if fp.exists():
        try:
            for e in json.loads(fp.read_text()):
                if e.get("book") == book:
                    add(listed, e.get("title"), e.get("pdf_page"))
        except Exception:
            pass
    for pg, rec in (_harmony_book(book) or {}).items():
        add(records, rec.get("title"), pg)
    idx.update(listed)
    for k, pages in records.items():
        if k not in idx:
            idx[k] = pages
    _EB_BY_TITLE[book] = idx
    _EB_LISTED[book] = listed
    return idx


def _eb_page_for(book, title):
    """The E flat page a tune sits on, or None when it cannot be settled.

    A wrong page is worse than no page - it would print another tune's chords -
    so a title must settle on exactly one page. When more than one page lists
    the title, the tie is broken only by evidence, never by a guess: a page that
    carries a chord read beats one that does not, and a page the book's own
    index names beats a duplicate copy printed at the back. Anything still
    two-way is refused rather than guessed at.
    """
    k = _title_key(title)
    if not k:
        return None
    hits = list(_eb_index(book).get(k) or [])
    if not hits:
        return None
    if len(hits) == 1:
        return hits[0]
    book_records = _harmony_book(book) or {}
    with_chords = [p for p in hits
                   if (book_records.get(str(p)) or {}).get("chords")]
    if len(with_chords) == 1:
        return with_chords[0]
    pool = with_chords or hits
    listed = list((_EB_LISTED.get(book) or {}).get(k) or [])
    on_the_page = [p for p in pool if p in listed]
    if len(on_the_page) == 1:
        return on_the_page[0]
    return None


@app.get("/api/changes/{book}/{page}")
def api_changes(book: str, page: int, key: str = "", instrument: str = "",
                src: str = "", title: str = ""):
    """One page's changes, in the written pitch of an instrument and/or moved
    into a concert key. The chords the machine read are the E flat book's, so
    with no instrument they come back as that E flat part; every chord keeps the
    book's own quality and only the roots move. The read is a machine read and
    says so, the same as /api/harmony.

    Two things about the source are not trusted, and both are handled here. The
    page: the read covers the E FLAT edition, so a page number from another
    instrument names a different tune - `title` finds the tune by name instead,
    and a title that cannot be settled is refused rather than showing another
    tune's chords. The key: the vision read's key field is unreliable, so the
    key is worked out from the chords unless the caller states one with `src`.
    """
    inst = instrument or "Eb"
    if inst not in _INSTRUMENT_INTERVAL:
        raise HTTPException(400, f"unknown instrument {instrument!r}")

    resolved, matched = page, None
    if inst != "Eb" and title:
        ebp = _eb_page_for(book, title)
        if ebp is None:
            raise HTTPException(
                404,
                f"the chord read is the E flat edition and {title!r} was not "
                f"matched in it - open the tune in E flat to read its changes",
            )
        resolved, matched = ebp, True
    rec = (_harmony_book(book) or {}).get(str(resolved))
    if rec is None:
        raise HTTPException(404, "no changes were read for that page")
    chords = rec.get("chords") or []
    # A page the read covered but found no chords on is the same answer as a page
    # it never covered - there are no changes here - so it refuses the same way
    # rather than handing back an empty sheet the player cannot act on.
    if not chords:
        raise HTTPException(404, "no changes were read for that page")
    if not _harmony_title_matches(rec, title):
        raise HTTPException(422, "the change read does not match the requested tune")

    # The key the vision read reports is not reliable, so the key is worked out
    # from the chords themselves unless the caller states it. Everything here is
    # written pitch, exactly as the machine read transcribed it.
    det_root, det_minor = _detect_key(chords)
    if src:
        src_root, src_minor = _parse_key(src)
    else:
        src_root, src_minor = det_root, det_minor
    if src_root is None:
        src_root, src_minor = _parse_key(rec.get("key"))
    src_written = _canonical_key(src_root, src_minor)

    steps, semis, key_to, written_key = _changes_move(src_written, key, src_minor, inst)
    out = [_shift_symbol(c, steps, semis) for c in chords]
    return {
        "book": book, "page": page, "page_read": resolved,
        "title_matched": matched, "ok": rec.get("ok"),
        "title": rec.get("title"), "composer": rec.get("composer"),
        "key_from": rec.get("key"), "key_read": rec.get("key"),
        "key_detected": (src_written + (" minor" if src_minor else " major")) if src_written else None,
        "key_src": (src_written + (" minor" if src_minor else " major")) if src_written else None,
        "detected": not src,
        "key_to": key_to, "written_key": written_key,
        "instrument": instrument or None, "moved": bool(steps or semis),
        "handwritten": rec.get("handwritten"),
        "chords": out, "chord_line": " | ".join(out),
        "unclear": rec.get("unclear", 0), "notes": rec.get("notes"),
        "source": rec.get("source", "openai vision - machine read, check the chart"),
    }


# ------------------------------------------------------------------ songbook
#
# The iReal Pro bridge, additive and beside everything else: import/export
# charts through the irealb:// codec, keep the player's own charts in the app
# data directory (never inside Library/, which the first-run import rewrites),
# and serve an on-demand bar grid for our own scanned tunes.

@app.get("/api/charts")
def api_charts():
    """Every stored chart, as a summary. Reports what is actually stored."""
    return {"charts": chart_store.listing(CHARTS)}


@app.post("/api/charts/import")
async def api_charts_import(request: Request):
    """Import a chart from an irealb:// string or payload.

    Body: JSON {"irealb": "<irealb://... or bare payload>"}. The same chart
    imported twice replaces rather than duplicates, because the id is derived
    from the tune.
    """
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "the body must be JSON with an irealb value")
    text = body.get("irealb") if isinstance(body, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(400, "the request needs a non-empty irealb value")
    try:
        saved = chart_store.import_chart(CHARTS, text)
    except songbook_codec.CodecError as e:
        raise HTTPException(400, str(e))
    return {"imported": len(saved), "charts": saved}


@app.get("/api/charts/{cid}")
def api_chart_get(cid: str):
    """One stored chart in full. A missing chart is said to be missing."""
    try:
        return chart_store.load(CHARTS, cid)
    except chart_store.BadId:
        raise HTTPException(400, "not a chart id")
    except chart_store.Missing:
        raise HTTPException(404, "no such chart")


@app.get("/api/charts/{cid}/irealb")
def api_chart_export(cid: str):
    """A stored chart, exported back to irealb:// through the codec."""
    try:
        url = chart_store.export(CHARTS, cid)
    except chart_store.BadId:
        raise HTTPException(400, "not a chart id")
    except chart_store.Missing:
        raise HTTPException(404, "no such chart")
    return {"id": cid, "irealb": url}


@app.delete("/api/charts/{cid}")
def api_chart_delete(cid: str):
    """Forget a stored chart."""
    try:
        removed = chart_store.delete(CHARTS, cid)
    except chart_store.BadId:
        raise HTTPException(400, "not a chart id")
    if not removed:
        raise HTTPException(404, "no such chart")
    return {"id": cid, "removed": True}


class _GridRefused(Exception):
    """The grid for a page cannot be served, with the HTTP status to use."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _grid_read(book, page, instrument="", title=""):
    """The bar grid for one scanned page, or `_GridRefused(status, reason)`.

    The one place the grid is read. `/api/grid` serves it and the solo's
    alignment lays notes out on it, and both call this - so the bars the solo is
    quantised against and the bars the grid route hands back can never disagree.

    Computed from the same vision path the chord read uses, cached in its own
    file under grid_ai/ (never in the harmony records). A page with no
    machine-read chords, or one the vision path cannot grid, is refused.

    The page is not trusted, for the same reason /api/changes does not trust
    it: the read covers the E FLAT edition, so a page number from another
    instrument names a different tune. When the caller is on another instrument
    and hands over a title, the E flat page is found by name first (the very
    same `_eb_page_for` the chord route uses, so the grid and the chords always
    come from one page rather than two).
    """
    if book not in BOOK_META:
        raise _GridRefused(404, "unknown book")
    try:
        resolved = int(page)
    except (TypeError, ValueError):
        raise _GridRefused(400, "the page must be a number")
    inst = instrument or "Eb"
    if inst not in _INSTRUMENT_INTERVAL:
        raise _GridRefused(400, f"unknown instrument {instrument!r}")
    if inst != "Eb" and title:
        ebp = _eb_page_for(book, title)
        if ebp is None:
            raise _GridRefused(
                404,
                f"the grid read is the E flat edition and {title!r} was not "
                f"matched in it - open the tune in E flat to grid it",
            )
        resolved = ebp
    rec = (_harmony_book(book) or {}).get(str(resolved))
    if rec is None or not (rec.get("chords") or []):
        raise _GridRefused(404, "no changes were read for that page")
    if not _harmony_title_matches(rec, title):
        raise _GridRefused(422, "the grid read does not match the requested tune")
    pdf = _book_pdf("Eb", book)
    try:
        grid = songbook_grid.build_grid(book, resolved, pdf, rec, GRID_AI)
    except songbook_grid.NoGrid as e:
        raise _GridRefused(422, f"no grid for this page: {e}")
    grid["page_read"] = resolved
    return grid


@app.get("/api/grid/{book}/{page}")
def api_grid(book: str, page: int, instrument: str = "", title: str = ""):
    """The bar grid for one scanned page, computed on demand and cached.

    Computed from the same vision path the chord read uses, cached in its own
    file under grid_ai/ (never in the harmony records). A page with no
    machine-read chords, or one the vision path cannot grid, is refused.

    The page is not trusted, for the same reason /api/changes does not trust
    it: the read covers the E FLAT edition, so a page number from another
    instrument names a different tune. When the caller is on another instrument
    and hands over a title, the E flat page is found by name first (the very
    same `_eb_page_for` the chord route uses, so the grid and the chords always
    come from one page rather than two).
    """
    try:
        return _grid_read(book, page, instrument, title)
    except _GridRefused as e:
        raise HTTPException(e.status, e.message)


# -------------------------------------------------------------------- audio
#
# The app ships no recordings - the player brings their own file. It is stored
# beside the app as `audio/<tune>.<ext>`, so one tune always resolves to the
# same recording, and a second upload of that tune replaces the first. It is
# served back with byte ranges so the player can seek and loop inside it, which
# is exactly what an <audio> element needs to scrub.

_AUDIO = _data_root("REALBOOK_AUDIO", _SIDE / "audio")
_AUDIO.mkdir(exist_ok=True)
MAX_AUDIO = 200 * 1024 * 1024
_TUNE_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")


def _tune_key(tune):
    """A tune key becomes a filename, so it is checked and never trusted."""
    t = (tune or "").strip()
    if not _TUNE_KEY.match(t) or ".." in t:
        raise HTTPException(400, "bad tune key")
    return t


def _audio_file(tune):
    hits = [p for p in sorted(_AUDIO.glob(tune + ".*")) if p.is_file()]
    return hits[0] if hits else None


@app.get("/api/audio/{tune}")
def api_audio(tune: str):
    """Whether this tune has a recording, and what it is."""
    tune = _tune_key(tune)
    p = _audio_file(tune)
    if p is None:
        return {"tune": tune, "present": False}
    st = p.stat()
    return {"tune": tune, "present": True, "name": p.name, "ext": p.suffix.lower(),
            "bytes": st.st_size, "uploaded": int(st.st_mtime),
            "url": f"/api/audio/{tune}/file"}


@app.post("/api/audio/{tune}")
async def api_audio_upload(tune: str, request: Request):
    """Store the player's recording for one tune. The body is the file itself
    and its name rides in X-File-Name, so the extension can be kept."""
    tune = _tune_key(tune)
    body = await request.body()
    if not body:
        raise HTTPException(400, "empty upload")
    if len(body) > MAX_AUDIO:
        raise HTTPException(413, "recording is larger than 200 MB")
    ext = re.sub(r"[^a-z0-9.]", "", Path(request.headers.get("x-file-name") or "").suffix.lower())[:8]
    if not ext.startswith("."):
        ext = ".bin"
    for old in _AUDIO.glob(tune + ".*"):
        old.unlink(missing_ok=True)
    dest = _AUDIO / (tune + ext)
    await asyncio.to_thread(dest.write_bytes, body)
    return {"tune": tune, "present": True, "name": dest.name, "bytes": len(body),
            "url": f"/api/audio/{tune}/file"}


@app.get("/api/audio/{tune}/file")
def api_audio_file(tune: str):
    """The recording itself. FileResponse answers Range requests, so the player
    can seek and the browser can stream rather than download."""
    tune = _tune_key(tune)
    p = _audio_file(tune)
    if p is None:
        raise HTTPException(404, "no recording for that tune")
    return FileResponse(p)


@app.delete("/api/audio/{tune}")
def api_audio_delete(tune: str):
    """Forget a tune's recording."""
    tune = _tune_key(tune)
    hits = [p for p in _AUDIO.glob(tune + ".*") if p.is_file()]
    for p in hits:
        p.unlink(missing_ok=True)
    return {"tune": tune, "present": False, "removed": len(hits)}


# ------------------------------------------------------------------ solo chart
#
# A player records a solo over a tune and the app notates it. The capture is a
# second microphone stream in the browser, opened by the solo recorder and never
# touching the coach's gated one; the take is resampled to 22 050 Hz mono there
# and posted here as a WAV. The horn line is turned into notes in a worker
# THREAD inside this process, so the player keeps practising while it runs.
#
# The note model is Spotify's Basic Pitch (Apache-2.0) - its published ONNX
# model, 225 KB, run through onnxruntime with a numpy-only port (see solo/). It
# takes raw 22 050 Hz audio (the harmonic CQT is inside the graph) and returns
# note events, which is exactly a monophonic horn line. It is small enough to
# ship inside the PyInstaller sidecar and carries no copyleft. One model, no
# fallback: when it is not installed the route says so.

_SOLO = _data_root("REALBOOK_SOLO", _SIDE / "solo_takes")
_SOLO.mkdir(parents=True, exist_ok=True)
MAX_SOLO = 120 * 1024 * 1024                 # a solo take, not a broadcast
_MAX_LIVE_TARGETS = 24
_SOLO_ID = re.compile(r"^[0-9a-f]{16}$")
_SOLO_MODEL = {
    "name": "Basic Pitch (ICASSP 2022)",
    "license": "Apache-2.0",
    "copyright": "Copyright 2022 Spotify AB",
    "source": "https://github.com/spotify/basic-pitch",
    "runtime": "onnxruntime",
}

if str(APP / "solo") not in sys.path:
    sys.path.insert(0, str(APP / "solo"))
try:
    import transcribe as solo_transcribe    # Basic Pitch, ONNX + numpy (Apache-2.0)
except Exception:
    solo_transcribe = None

# The tune's chords above the stave are drawn by the SAME harmony writer the
# chart exporter uses (chartexport/musicxml.py) - this app writes a chord symbol
# in exactly one place - so a second one is never written here.
from chartexport import musicxml as _chart_musicxml      # noqa: E402
from chartexport import theory as _chart_theory          # noqa: E402

import uuid
from concurrent.futures import ThreadPoolExecutor

_SOLO_JOBS = {}                                # id -> record (mirrored to disk)
_SOLO_LOCK = threading.Lock()
_SOLO_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="solo")

# The notation is laid out in a uniform measure of `beats` beats. DIV ticks per
# quarter note; every snap and every note value is an integer number of ticks.
_SOLO_DIV = 24                                 # ticks per beat (quarter note)
# Standard note values (ticks, name, dotted), longest first.
_SOLO_VALUES = [
    (96, "whole", 0), (72, "half", 1), (48, "half", 0), (36, "quarter", 1),
    (24, "quarter", 0), (18, "eighth", 1), (12, "eighth", 0), (9, "16th", 1),
    (6, "16th", 0), (3, "32nd", 0),
]
_SOLO_SNAP_TIME = 6                            # in time: nearest 16th
_SOLO_SNAP_FREE = 3                            # free time: nearest 32nd (no bar snap)

_SOLO_SHARPS = "FCGDAEB"
_SOLO_FLATS = "BEADGCF"
_SOLO_SPELL_CACHE = {}


def _solo_available():
    return solo_transcribe is not None and solo_transcribe.available()


def _solo_job_path(job_id):
    return _take_root() / (job_id + ".json")


def _solo_audio_path(job_id):
    return _take_root() / (job_id + ".wav")


TAKE_KEEP = 400                               # newest takes kept on disk


def _prune_takes(folder, keep=TAKE_KEEP):
    """Keep the newest `keep` takes, drop the rest - record and audio together.

    Nothing ever deleted a take, so solo_takes/ reached 6 388 files and 1.8 GB.
    A take is a PAIR (.json + .wav), so the count is of takes, not files: the
    stems are ordered by their newest file and only the stems past `keep` go, both
    suffixes at once. Stat is cheap and a parse is not. Only files named like a
    take (16 hex digits) are ever touched.
    """
    newest = {}
    try:
        for entry in os.scandir(folder):
            stem = entry.name.rsplit(".", 1)[0]
            if entry.name.endswith((".json", ".wav")) and _SOLO_ID.match(stem):
                try:
                    mt = entry.stat().st_mtime_ns
                except OSError:
                    continue
                if mt > newest.get(stem, 0):
                    newest[stem] = mt
    except OSError:
        return 0
    ordered = sorted(newest.items(), key=lambda kv: kv[1], reverse=True)
    removed = 0
    for stem, _mt in ordered[keep:]:
        for suffix in (".json", ".wav"):
            try:
                Path(folder, stem + suffix).unlink(missing_ok=True)
            except OSError:
                pass
        removed += 1
    return removed


def _solo_save(rec, required=False):
    path = _solo_job_path(rec["id"])
    temporary = None
    saved = False
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(rec, stream, ensure_ascii=False)
        os.replace(temporary, path)
        saved = True
    except OSError:
        if required:
            raise
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    if saved:
        # ONE TAKE IN, ONE (OLD) TAKE OUT: the folder is bounded without asking.
        _prune_takes(path.parent)


def _solo_get(job_id):
    if not _SOLO_ID.match(job_id or ""):
        raise HTTPException(400, "bad solo id")
    with _SOLO_LOCK:
        rec = _SOLO_JOBS.get(job_id)
    if rec is not None:
        return rec
    p = _solo_job_path(job_id)
    if not p.exists():
        raise HTTPException(404, "no such solo")
    try:
        rec = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        raise HTTPException(404, "no such solo")
    with _SOLO_LOCK:
        _SOLO_JOBS[job_id] = rec
    return rec


def _key_spell(fifths):
    """pc -> (step, alter) for a key signature, built from the circle of fifths."""
    if fifths in _SOLO_SPELL_CACHE:
        return _SOLO_SPELL_CACHE[fifths]
    acc = {}
    if fifths > 0:
        for L in _SOLO_SHARPS[:min(7, fifths)]:
            acc[L] = 1
    elif fifths < 0:
        for L in _SOLO_FLATS[:min(7, -fifths)]:
            acc[L] = -1
    table = {}
    for L in _LETTERS:
        table[(_NAT[L] + acc.get(L, 0)) % 12] = (L, acc.get(L, 0))
    _SOLO_SPELL_CACHE[fifths] = table
    return table


def _spell_pc(fifths, pc):
    """One pitch class as (step, alter) in a key: diatonic when it can be, and a
    plain sharp or flat when it cannot (sharps in a sharp key, flats otherwise)."""
    table = _key_spell(fifths)
    if pc in table:
        return table[pc]
    if fifths > 0:
        for L in _LETTERS:
            if (_NAT[L] + 1) % 12 == pc:
                return (L, 1)
    else:
        for L in _LETTERS:
            if (_NAT[L] - 1) % 12 == pc:
                return (L, -1)
    ltr, alt = _split_root(_CONCERT_MAJOR[pc])
    return (ltr, alt)


def _fifths_for(root, minor):
    """Key signature (fifths) for a root that has already been canonicalised."""
    if not root:
        return 0
    major = {"C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7,
             "F": -1, "Bb": -2, "Eb": -3, "Ab": -4, "Db": -5, "Gb": -6, "Cb": -7}
    minor_map = {"A": 0, "E": 1, "B": 2, "F#": 3, "C#": 4, "G#": 5, "D#": 6, "A#": 7,
                 "D": -1, "G": -2, "C": -3, "F": -4, "Bb": -5, "Eb": -6, "Ab": -7}
    return (minor_map if minor else major).get(root, 0)


def _decompose(ticks):
    """A tick count as a list of standard note values, longest first."""
    out = []
    for v, name, dots in _SOLO_VALUES:
        while ticks >= v:
            out.append((v, name, dots))
            ticks -= v
    return out


def _xml_esc(s):
    return (str(s if s is not None else "")
            .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def _note_xml(midi, ticks, kind, dots, tie_stop=False, tie_start=False, rest=False, fifths=0):
    """One <note>. `midi` is the written pitch; rests carry no pitch."""
    if rest:
        head = "<rest/>"
    else:
        pc = midi % 12
        octave = midi // 12 - 1
        step, alter = _spell_pc(fifths, pc)
        head = "<pitch><step>%s</step>%s<octave>%d</octave></pitch>" % (
            step, ("<alter>%d</alter>" % alter) if alter else "", octave)
    parts = [head, "<duration>%d</duration>" % ticks]
    if not rest:
        if tie_stop:
            parts.append('<tie type="stop"/>')
        if tie_start:
            parts.append('<tie type="start"/>')
    parts.append("<type>%s</type>" % kind)
    if dots:
        parts.append("<dot/>")
    if not rest and (tie_stop or tie_start):
        tied = ""
        if tie_stop:
            tied += '<tied type="stop"/>'
        if tie_start:
            tied += '<tied type="start"/>'
        parts.append("<notations>%s</notations>" % tied)
    return "<note>%s</note>" % "".join(parts)


def _harmony_xml(chord):
    """A `<harmony>` for one chord symbol above the stave, or `""`.

    The symbol is drawn by the chart exporter's one harmony writer. A cell whose
    root cannot be read as a note name - an empty cell, a whole-bar token, a
    mis-read scribble - prints NOTHING rather than an invented chord: a wrong
    chord above the player's line is worse than no chord.
    """
    root = _chart_musicxml._root_of(chord or "")
    if not root or _chart_theory.pitch_class(root) is None:
        return ""
    return _chart_musicxml._harmony(chord)


def _musicxml(title, notes, beats, fifths, clef, tempo, free=False, chords=None,
              measures=None):
    """A monophonic MusicXML 3.1 partwise score from quantised notes.

    Each note is a dict {start, ticks, midi}. A note longer than what is left in
    a measure is split and tied across the barline rather than silently cut.

    `chords`, when given, is {measure index (0-based): [(offset ticks, symbol)]}
    - the tune's own changes, printed above each measure. `measures`, when given,
    fixes the measure count (the grid's bar count); otherwise it is the last
    measure the notes reach.
    """
    measure_ticks = max(1, int(round(beats * _SOLO_DIV)))
    pieces = []                                # (measure, offset, ticks, kind, dots, midi, p, total)
    for n in notes:
        cur = n["start"]
        end = n["start"] + n["ticks"]
        seg = []
        while cur < end:
            m = cur // measure_ticks
            room = measure_ticks - (cur % measure_ticks)
            take = min(room, end - cur)
            seg.append((m, cur % measure_ticks, take))
            cur += take
        total = sum(len(_decompose(t)) for _, _, t in seg)
        p = 0
        for m, off, take in seg:
            at = off
            for v, kind, dots in _decompose(take):
                pieces.append((m, at, v, kind, dots, n["midi"], p, total))
                at += v
                p += 1

    n_measures = measures if measures else max(1, max((p[0] for p in pieces), default=0) + 1)
    by_measure = {m: [] for m in range(n_measures)}
    for m, at, v, kind, dots, midi, p, total in pieces:
        by_measure.setdefault(m, []).append((at, v, kind, dots, midi, p, total))
    chords = chords or {}

    clef_xml = ("<clef><sign>F</sign><line>4</line></clef>" if clef == "bass"
                else "<clef><sign>G</sign><line>2</line></clef>")

    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 Partwise//EN" '
           '"http://www.musicxml.org/dtds/partwise.dtd">',
           '<score-partwise version="3.1">',
           "<work><work-title>%s</work-title></work>" % _xml_esc(title),
           "<identification><encoding><software>RealBook Navigator</software>"
           "<encoding-date>%s</encoding-date></encoding></identification>" % time.strftime("%Y-%m-%d"),
           '<part-list><score-part id="P1"><part-name>%s</part-name></score-part></part-list>'
           % _xml_esc("Solo"),
           '<part id="P1">']
    for m in range(n_measures):
        out.append('<measure number="%d">' % (m + 1))
        if m == 0:
            out.append("<attributes><divisions>%d</divisions>"
                       "<key><fifths>%d</fifths></key>"
                       "<time><beats>%d</beats><beat-type>4</beat-type></time>%s</attributes>"
                       % (_SOLO_DIV, fifths, int(round(beats)), clef_xml))
            if free:
                out.append('<direction placement="above"><direction-type><words>Free time</words>'
                           "</direction-type></direction>")
        items = sorted(by_measure.get(m, []), key=lambda z: z[0])
        pending = sorted(chords.get(m, []))          # the tune's changes, by offset
        pos = 0
        for at, v, kind, dots, midi, p, total in items:
            if at > pos:
                for gv, gk, gd in _decompose(at - pos):
                    out.append(_note_xml(0, gv, gk, gd, rest=True))
            # A chord sounds from its own beat: print it above the first note
            # that lands at or after it.
            while pending and pending[0][0] <= at:
                h = _harmony_xml(pending.pop(0)[1])
                if h:
                    out.append(h)
            out.append(_note_xml(midi, v, kind, dots,
                                 tie_stop=(p > 0), tie_start=(p < total - 1), fifths=fifths))
            pos = at + v
        for _off, ch in pending:                    # any left after the last onset
            h = _harmony_xml(ch)
            if h:
                out.append(h)
        if pos < measure_ticks:
            for gv, gk, gd in _decompose(measure_ticks - pos):
                out.append(_note_xml(0, gv, gk, gd, rest=True))
        out.append("</measure>")
    out.append("</part></score-partwise>")
    return "".join(out)


def _solo_mono(events, eps=0.02):
    """Collapse overlapping activations to one line.

    A horn plays one note at a time, so when the model reports two notes that
    overlap in time - which it does for a strong harmonic of the note being
    played, an octave up and quieter - only the stronger survives. This is the
    monophonic rule, not a filter tuned to one take: the loudest activation wins
    wherever two overlap.
    """
    kept = []
    for e in sorted(events, key=lambda z: -float(z.get("amplitude", 0.0))):
        clash = any(not (e["end"] <= k["start"] + eps or e["start"] >= k["end"] - eps) for k in kept)
        if not clash:
            kept.append(e)
    kept.sort(key=lambda z: z["start"])
    return kept


def _solo_quantise(events, tempo, beats, mode, bars):
    """Raw note events -> quantised notes on a tick grid.

    "time" snaps each onset to the tune's beat grid - the per-bar time map when
    one exists, else a uniform grid from the tempo - at a 16th. "free" keeps the
    played rhythm on a 32nd grid and does not force it onto the tune's bars.
    """
    div = _SOLO_DIV
    beat = 60.0 / max(1.0, float(tempo))
    step = _SOLO_SNAP_TIME if mode == "time" else _SOLO_SNAP_FREE
    measure = max(1, int(round(beats * div)))
    bar_starts = None
    if mode == "time" and bars and len(bars) >= 2:
        bar_starts = [max(0.0, float(b)) / beat * div for b in bars]

    out = []
    prev_end = -1
    for e in sorted(events, key=lambda z: z["start"]):
        t = e["start"] / beat * div
        d = max(step, (e["end"] - e["start"]) / beat * div)
        tune_bar = None
        if bar_starts:
            i = len(bar_starts) - 1
            for k in range(len(bar_starts) - 1):
                if bar_starts[k] <= t < bar_starts[k + 1]:
                    i = k
                    break
            local = t - bar_starts[i]
            start = int(round(bar_starts[i] + round(local / step) * step))
            # The bar a note belongs to is the bar its SNAPPED onset lands in: a
            # raw onset a hair before a barline snaps ONTO the barline, and the
            # note is then notated in the next bar, so that is the bar to name.
            j = len(bar_starts) - 1
            for k in range(len(bar_starts) - 1):
                if bar_starts[k] <= start < bar_starts[k + 1]:
                    j = k
                    break
            tune_bar = j + 1
        else:
            start = int(round(t / step) * step)
        dur = max(step, int(round(d / step) * step))
        if start <= prev_end:                  # a horn is one line: no overlaps
            start = prev_end + step
        prev_end = start + dur
        out.append({"start": start, "ticks": dur, "midi": int(e["midi"]),
                    "amplitude": round(float(e.get("amplitude", 0.0)), 3),
                    "tune_bar": tune_bar, "seconds": round(float(e["start"]), 3),
                    "measure": start // measure + 1,
                    "beat": round((start % measure) / div + 1, 2)})
    return out


def _take_measures(events, tempo, beats):
    """How many bars the take reads on its own, from the events it holds.

    A bar is `beats` beats at the take's tempo. The bar of the take is the bar
    its LAST note ends in, so a final held note counts in full; a take with no
    notes reads as one bar. This is the take's own reading, taken from the notes
    the model heard and WITHOUT the chart, so it can be compared with the
    chart's bar count instead of being fitted to it.
    """
    if not events:
        return 1
    bar_s = max(0.05, beats * 60.0 / max(1.0, float(tempo)))
    last = max(float(e["end"]) for e in events)
    return max(1, int(-(-last // bar_s)))          # ceil, without importing math


def _grid_chord_cells(grid, instrument):
    """The grid's chords in the player's written pitch, one list per bar.

    The move is the changes path's own: the key is detected from the page's own
    chords (`_detect_key`), measured once (`_changes_move`), and each symbol is
    shifted by `_shift_symbol` - the same three functions `/api/changes` moves the
    printed changes with - so the chords above the stave are the chords the app
    already shows for that page. Returns {bar number (1-based): [(offset, symbol)]}.
    """
    flat = list(grid.get("chords") or [])
    det_root, det_minor = _detect_key(flat)
    src = _canonical_key(det_root, det_minor)
    if src:
        steps, semis, _kto, _wk = _changes_move(src, "", det_minor, instrument or "Eb")
    else:
        steps = semis = 0
    by_bar = {}
    for cell in sorted(grid.get("cells") or [],
                       key=lambda c: (int(c.get("bar") or 0), int(c.get("beat") or 0))):
        bar = int(cell.get("bar") or 1)
        beat = int(cell.get("beat") or 0)
        chord = _shift_symbol(str(cell.get("chord") or ""), steps, semis)
        by_bar.setdefault(bar, []).append((beat * _SOLO_DIV, chord))
    return by_bar


def _solo_align(events, fallback, rec, grid, grid_reason=None):
    """Lay the take out on the tune's own bars, or say why it cannot be.

    Returns (quant, align, chords, measures, note, grid_info, timing, take_bars,
    loop_from, loop_to):

    `align` is which bar grid was used - "grid" (the chart's own bars), "bars"
    (the take's supplied bar map), "tempo" (a uniform grid from the tempo) or
    "free" (the played rhythm, no bars). `chords` is {measure index: [(offset,
    symbol)]} for the writer, or None. `measures` fixes the writer's measure
    count, or None. `note` is one plain sentence for the player, or None.
    `grid_info` describes the grid that was read, or None. `timing` names which
    times the notes were snapped to, or None. `take_bars` is the number of bars
    the take reads (only meaningful against a chart), or None. `loop_from` and
    `loop_to` are the chart bars a looped take was placed on (1-based), or None.

    A take recorded over a LOOP is aligned to the chart bars the loop covers,
    not to the tune's first bars: the loop's own bar numbers are the authority,
    its re-based bar times are the snap times, and the chords printed above the
    stave are those bars' chords. The declared loop span is also the take's
    length authority, so a take that stops early (trailing silence) is aligned
    rather than refused; only a take that runs PAST the loop is refused.
    """
    mode = rec.get("mode") or "time"
    beats = rec.get("beats") or 4
    tempo = rec.get("tempo") or 120
    bars = rec.get("bars")
    # A loop, when the take was recorded over one, is the chart bars it covers.
    # A loop that is present but unreadable is not silently ignored: it is
    # refused below with the chart's own reason, like any other bad input.
    loop = rec.get("loop")
    loop_from = loop_to = None
    loop_bad = None
    if isinstance(loop, dict) and ("from" in loop or "to" in loop):
        try:
            loop_from = int(loop.get("from"))
            loop_to = int(loop.get("to"))
        except (TypeError, ValueError):
            loop_from = loop_to = None
            loop_bad = "the loop's bars were not whole numbers"

    if mode == "free":
        note = ("Free time: the take keeps its played rhythm, so aligning it to "
                "the chart's bars is approximate.")
        return fallback, "free", None, None, note, None, None, None, None, None

    if grid is None:
        which = "bars" if bars else "tempo"
        note = None
        book, page = rec.get("book"), rec.get("page")
        if book and page is not None:
            used = ("the take's own bar map" if bars
                    else "a uniform grid from its tempo")
            if grid_reason:
                note = ("No bar grid could be read for %s page %s (%s), so the "
                        "solo was laid out on %s." % (book, page, grid_reason, used))
            else:
                note = ("No bar grid is stored for %s page %s, so the solo was laid "
                        "out on %s." % (book, page, used))
        return fallback, which, None, None, note, None, None, None, None, None

    n_bars = len(grid.get("bars") or [])
    page_read = grid.get("page_read")
    title = grid.get("title") or "this tune"
    grid_info = {"book": grid.get("book"), "page": grid.get("page"),
                 "page_read": page_read, "title": grid.get("title"),
                 "bars": n_bars, "key": grid.get("key"), "time": grid.get("time"),
                 "source": grid.get("source")}

    # A take recorded over a loop is placed on the bars the loop covers. The
    # loop's own bar numbers are the authority and its span is the take's
    # length, so a take that stops early (trailing silence) is aligned rather
    # than refused; only a take that runs PAST the loop is refused.
    if loop_bad:
        note = ("The loop was not readable (%s), so the take was not aligned to it."
                % loop_bad)
        return (fallback, "bars" if bars else "tempo", None, None, note,
                grid_info, None, None, None, None)
    if loop_from is not None:
        if loop_from < 1 or loop_to < loop_from:
            note = ("The loop names bars %d-%d, which is not a span the chart for "
                    "%s (%s page %s) can cover, so the take was not aligned to it."
                    % (loop_from, loop_to, title, grid.get("book"), page_read))
            return (fallback, "bars" if bars else "tempo", None, None, note,
                    grid_info, None, None, None, None)
        if loop_to > n_bars:
            note = ("The loop covers bars %d-%d but the chart for %s (%s page %s) "
                    "has only %d bars, so the take was not aligned to it."
                    % (loop_from, loop_to, title, grid.get("book"), page_read, n_bars))
            return (fallback, "bars" if bars else "tempo", None, None, note,
                    grid_info, None, None, None, None)
        span = loop_to - loop_from + 1
        heard = _take_measures(events, tempo, beats)
        if heard > span:
            note = ("The loop covers %d bars (bars %d-%d) but the take plays for "
                    "about %d, so it was not squashed into the chart."
                    % (span, loop_from, loop_to, heard))
            return (fallback, "bars" if bars else "tempo", None, None, note,
                    grid_info, None, heard, None, None)
        if bars and len(bars) == span:
            times = [float(b) for b in bars]
            timing = "the tune's bar map"
        else:
            bar_s = beats * 60.0 / max(1.0, float(tempo))
            times = [k * bar_s for k in range(span)]
            timing = "uniform bars from the take's tempo"
        quant = _solo_quantise(events, tempo, beats, "time", times)
        if quant and max(n["measure"] for n in quant) > span:
            note = ("The take runs past the looped bars (bars %d-%d) once it is "
                    "snapped, so the tune's chords were not printed."
                    % (loop_from, loop_to))
            return (fallback, "bars" if bars else "tempo", None, None, note,
                    grid_info, None, heard, None, None)
        by_bar = _grid_chord_cells(grid, rec.get("instrument") or "C")
        chords = {b - loop_from: cells for b, cells in by_bar.items()
                  if loop_from <= b <= loop_to}
        note = ("Aligned to %s (%s page %s, bars %d-%d): %d bars, snapped to %s."
                % (title, grid.get("book"), page_read, loop_from, loop_to, span,
                   timing))
        return (quant, "grid", chords, span, note, grid_info, timing, heard,
                loop_from, loop_to)

    # The take's own read, made without the chart, so it can disagree with it.
    take_bars = len(bars) if bars else _take_measures(events, tempo, beats)
    if take_bars != n_bars:
        which = "bars" if bars else "tempo"
        note = ("The chart for %s (%s page %s) has %d bars but the take reads %d, "
                "so the tune's chords were not printed and the take was not "
                "squashed into the chart." % (title, grid.get("book"), page_read,
                                              n_bars, take_bars))
        return fallback, which, None, None, note, grid_info, None, take_bars, None, None

    if bars and len(bars) == n_bars:
        times = [float(b) for b in bars]
        timing = "the tune's bar map"
    else:
        bar_s = beats * 60.0 / max(1.0, float(tempo))
        times = [k * bar_s for k in range(n_bars)]
        timing = "uniform bars from the take's tempo"
    quant = _solo_quantise(events, tempo, beats, "time", times)
    # A take that still runs past the chart's last bar once it is snapped (the
    # model can report notes that touch, which the quantiser separates) is not
    # squashed into it either - say so, and drop nothing silently.
    if quant and max(n["measure"] for n in quant) > n_bars:
        note = ("The chart for %s (%s page %s) has %d bars but the take runs past "
                "its last bar once it is snapped to the chart, so the tune's "
                "chords were not printed." % (title, grid.get("book"), page_read, n_bars))
        return (fallback, "bars" if bars else "tempo", None, None, note,
                grid_info, None, take_bars, None, None)
    by_bar = _grid_chord_cells(grid, rec.get("instrument") or "C")
    chords = {b - 1: cells for b, cells in by_bar.items() if 1 <= b <= n_bars}
    note = ("Aligned to %s (%s page %s): %d bars, snapped to %s."
            % (title, grid.get("book"), page_read, n_bars, timing))
    return quant, "grid", chords, n_bars, note, grid_info, timing, take_bars, None, None


def _solo_run(job_id):
    """The worker: WAV -> notes -> quantised line -> MusicXML, then the record."""
    with _SOLO_LOCK:
        rec = _SOLO_JOBS.get(job_id) or {}
        rec["state"] = "running"
        _SOLO_JOBS[job_id] = rec
    _solo_save(rec)
    try:
        import wave

        import numpy as np

        p = _solo_audio_path(job_id)
        with wave.open(str(p)) as w:
            sr = w.getframerate()
            ch = w.getnchannels()
            width = w.getsampwidth()
            raw = w.readframes(w.getnframes())
        if width != 2:
            raise ValueError("the take must be 16-bit PCM")
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if ch == 2:
            x = x.reshape(-1, 2).mean(axis=1)
        if sr != solo_transcribe.AUDIO_SAMPLE_RATE:
            raise ValueError("the take must be 22 050 Hz mono")

        events = solo_transcribe.transcribe(x, sr)
        events = _solo_mono(events)
        fallback = _solo_quantise(events, rec.get("tempo") or 120, rec.get("beats") or 4,
                                  rec.get("mode") or "time", rec.get("bars") or None)

        # Align to the tune's OWN bar grid when it has one. The grid is read here
        # (through the same helper /api/grid serves), so the bars the take is laid
        # out on and the bars the grid route hands back are one reading. A grid
        # that does not fit the take is refused in a sentence, not squashed.
        grid = grid_note = None
        book, page = rec.get("book"), rec.get("page")
        if rec.get("mode") != "free" and book and page is not None:
            try:
                grid = _grid_read(book, page, rec.get("instrument") or "",
                                  rec.get("tune") or "")
            except _GridRefused as e:
                grid = None
                grid_note = str(e.message)
        (quant, align, chords, measures, note, grid_info, timing, take_bars,
         loop_from, loop_to) = _solo_align(
            events, fallback, rec, grid, grid_reason=grid_note)

        inst = rec.get("instrument") or "C"
        steps, semis = _INSTRUMENT_INTERVAL.get(inst, (0, 0))
        written_root = rec.get("written_key")
        fifths = _fifths_for(written_root, bool(rec.get("minor"))) if written_root else 0
        clef = "bass" if inst == "BassClef" else "treble"
        # THE HORN THE TAKE WAS PLAYED ON. When a take arrived without this, the
        # names were written pitch (concert + a major sixth for an alto) while the
        # staff was drawn from the concert-pitch notes, so one screen showed two
        # different horns. The header is preferred; when it is missing the horn the
        # app is actually set to is used, which is the same store the page reads.
        horn = rec.get("learner_instrument")
        if horn not in LEARNER_INSTRUMENTS:
            horn = _learner().read().get("active_instrument")
        profile = LEARNER_INSTRUMENTS.get(horn)
        if profile is not None and profile[1] == inst:
            _label, _edition, clef, sounding_offset = profile
            semis = -sounding_offset

        for n in quant:                        # concert pitch -> written pitch
            n["midi_written"] = n["midi"] + semis
            step_l, alt = _spell_pc(fifths, n["midi_written"] % 12)
            n["name"] = "%s%s%d" % (step_l, _acc_str(alt), n["midi_written"] // 12 - 1)

        # the staff is drawn from the written pitch, the same numbers the names use,
        # so the notation and the note list cannot disagree
        xml_notes = [{**n, "midi": n["midi_written"]} for n in quant]
        xml = _musicxml("Your solo \u2014 " + (rec.get("tune") or "untitled"),
                        xml_notes, rec.get("beats") or 4, fifths, clef,
                        rec.get("tempo") or 120, free=(rec.get("mode") == "free"),
                        chords=chords, measures=measures)

        rec.update({
            "state": "done", "count": len(quant), "notes": quant,
            "musicxml": xml, "fifths": fifths, "clef": clef,
            "written_key": (written_root + (" minor" if rec.get("minor") else " major")) if written_root else None,
            "instrument_interval": {"steps": steps, "semitones": semis},
            "learner_instrument": horn,
            "model": _SOLO_MODEL,
            "align": align, "align_note": note, "align_timing": timing,
            "grid": grid_info, "grid_bars": (grid_info or {}).get("bars"),
            "take_bars": take_bars,
            "loop_from": loop_from, "loop_to": loop_to,
            "measures": xml.count("<measure "),
            "harmonies": xml.count("<harmony>"),
            "chords": ([c for m in sorted(chords) for _o, c in chords[m]] if chords else []),
            "finished": int(time.time()),
        })
    except Exception as exc:                    # a real answer, never a traceback
        rec.update({"state": "error", "error": str(exc), "finished": int(time.time())})
    with _SOLO_LOCK:
        _SOLO_JOBS[job_id] = rec
    _solo_save(rec)


def _parse_live_practice(summary):
    """Validate the bounded pitch observations before creating any take files."""
    def integer(value, lower, upper):
        return type(value) is int and lower <= value <= upper

    def invalid():
        return HTTPException(422, "invalid live practice metadata")

    if not isinstance(summary, dict):
        raise invalid()
    instrument, basis = summary.get("instrument"), summary.get("pitch_basis")
    count, matched, uncertain = (summary.get(k) for k in
                                 ("target_count", "matched_count", "uncertain_count"))
    observations = summary.get("observations")
    if (not isinstance(instrument, str) or instrument not in LEARNER_INSTRUMENTS
            or basis not in ("written", "concert")
            or not integer(count, 1, _MAX_LIVE_TARGETS)
            or not integer(matched, 0, count) or not integer(uncertain, 0, count)
            or not isinstance(observations, list) or len(observations) > count):
        raise invalid()

    normalized, seen = [], set()
    for item in observations:
        if not isinstance(item, dict):
            raise invalid()
        index, expected, observed, elapsed, correct = (
            item.get(k) for k in ("target_index", "expected_midi", "observed_midi",
                                  "elapsed_ms", "correct")
        )
        if (not integer(index, 0, count - 1) or index in seen
                or not integer(expected, 0, 127)
                or (observed is not None and not integer(observed, 0, 127))
                or not integer(elapsed, 0, 600_000)
                or (correct is not None and type(correct) is not bool)
                or (correct is not None and observed is None)
                or (correct is True and expected != observed)):
            raise invalid()
        seen.add(index)
        normalized.append({
            "target_index": index, "expected_midi": expected, "observed_midi": observed,
            "elapsed_ms": elapsed, "correct": correct,
        })
    if (matched != sum(item["correct"] is True for item in normalized)
            or uncertain != sum(item["correct"] is None for item in normalized)):
        raise invalid()
    return {
        "instrument": instrument, "pitch_basis": basis, "target_count": count,
        "matched_count": matched, "uncertain_count": uncertain, "observations": normalized,
    }


@app.post("/api/solo/start")
async def api_solo_start(request: Request):
    """Take a recorded solo and queue its transcription.

    The body is a 22 050 Hz mono 16-bit WAV; the metadata (tune, instrument,
    tempo, beats, mode, the tune key the player reads, and the bar map when one
    exists) rides in the `X-Solo-Meta` header as URI-encoded JSON (URI-encoding
    because a header carries no non-ASCII). Returns at once.
    """
    if not _solo_available():
        raise HTTPException(503, "the solo transcriber is not installed")
    body = await request.body()
    if not body or len(body) < 44:
        raise HTTPException(400, "an empty take")
    if len(body) > MAX_SOLO:
        raise HTTPException(413, "that take is larger than 120 MB")
    try:
        encoded_meta = request.headers.get("x-solo-meta") or "{}"
        meta = json.loads(urllib.parse.unquote(encoded_meta))
    except Exception:
        raise HTTPException(400, "the solo metadata was not readable")
    if not isinstance(meta, dict):
        raise HTTPException(400, "the solo metadata was not readable")
    live_practice = None
    if "live_practice" in meta:
        if len(encoded_meta) > 12 * 1024:
            raise HTTPException(413, "the live practice metadata is too large")
        live_practice = _parse_live_practice(meta["live_practice"])
    learner_instrument = meta.get("learner_instrument")
    if learner_instrument is not None and (
        not isinstance(learner_instrument, str) or learner_instrument not in LEARNER_INSTRUMENTS
    ):
        raise HTTPException(422, "invalid learner instrument")
    if live_practice is not None:
        if learner_instrument is not None and learner_instrument != live_practice["instrument"]:
            raise HTTPException(422, "the live practice instrument does not match the take")
        learner_instrument = live_practice["instrument"]

    inst = str(meta.get("instrument") or "C")
    if inst not in _INSTRUMENT_INTERVAL:
        raise HTTPException(400, "unknown instrument %r" % inst)
    mode = meta.get("mode") if meta.get("mode") in ("time", "free") else "time"
    try:
        tempo = float(meta.get("tempo") or 120)
    except (TypeError, ValueError):
        tempo = 120.0
    tempo = min(320.0, max(30.0, tempo))
    try:
        beats = int(meta.get("beats") or 4)
    except (TypeError, ValueError):
        beats = 4
    beats = min(12, max(1, beats))
    bars = meta.get("bars")
    bars = [float(b) for b in bars if isinstance(b, (int, float))] if isinstance(bars, list) else None
    key_in = meta.get("key")
    written_key = _canonical_key(str(key_in), bool(meta.get("minor"))) if key_in else None

    job_id = uuid.uuid4().hex[:16]
    created_ns = time.time_ns()
    rec = {
        "id": job_id, "state": "queued", "created": created_ns // 1_000_000_000,
        "created_ns": created_ns,
        "tune": str(meta.get("tune") or "")[:120], "instrument": inst,
        "book": str(meta.get("book") or "")[:16], "page": meta.get("page"),
        "tempo": tempo, "beats": beats, "mode": mode,
        "written_key": written_key, "minor": bool(meta.get("minor")),
        "bars": bars, "loop": meta.get("loop") if isinstance(meta.get("loop"), dict) else None,
        "bytes": len(body),
    }
    if live_practice is not None:
        rec["live_practice"] = live_practice
    if learner_instrument is not None:
        rec["learner_instrument"] = learner_instrument
    wav = _solo_audio_path(job_id)
    try:
        wav.write_bytes(body)
        _solo_save(rec, required=True)
    except OSError:
        wav.unlink(missing_ok=True)
        raise HTTPException(503, "the take could not be saved")
    with _SOLO_LOCK:
        _SOLO_JOBS[job_id] = rec
    _SOLO_POOL.submit(_solo_run, job_id)
    return {"id": job_id, "state": "queued", "url": "/api/solo/status/" + job_id}


@app.get("/api/solo/status/{job_id}")
def api_solo_status(job_id: str):
    """Is the job queued, running, done or failed - and the count when done."""
    rec = _solo_get(job_id)
    return {
        "id": rec["id"], "state": rec.get("state"), "tune": rec.get("tune"),
        "count": rec.get("count"), "mode": rec.get("mode"),
        "error": rec.get("error"), "created": rec.get("created"),
        "finished": rec.get("finished"),
    }


@app.get("/api/solo/result/{job_id}")
def api_solo_result(job_id: str, learner_instrument: str = ""):
    """The finished solo: the notes, the notation and the model's provenance."""
    rec = (
        _newest_take(states=("done", "error"), learner_instrument=learner_instrument)
        if job_id == "latest" else _solo_get(job_id)
    )
    if rec.get("state") == "error":
        return {"id": rec["id"], "state": "error", "error": rec.get("error"),
                "tune": rec.get("tune"), "learner_instrument": rec.get("learner_instrument"),
                "live_practice": rec.get("live_practice"),
                "audio_url": "/api/solo/audio/" + rec["id"]}
    if rec.get("state") != "done":
        raise HTTPException(409, "that solo is still being transcribed")
    return {
        "id": rec["id"], "state": "done", "tune": rec.get("tune"),
        "instrument": rec.get("instrument"), "book": rec.get("book"), "page": rec.get("page"),
        "tempo": rec.get("tempo"), "beats": rec.get("beats"), "mode": rec.get("mode"),
        "written_key": rec.get("written_key"), "fifths": rec.get("fifths"),
        "clef": rec.get("clef"), "count": rec.get("count"),
        "notes": rec.get("notes") or [],
        "align": rec.get("align"), "align_note": rec.get("align_note"),
        "align_timing": rec.get("align_timing"), "grid": rec.get("grid"),
        "grid_bars": rec.get("grid_bars"), "take_bars": rec.get("take_bars"),
        "loop_from": rec.get("loop_from"), "loop_to": rec.get("loop_to"),
        "measures": rec.get("measures"), "harmonies": rec.get("harmonies"),
        "chords": rec.get("chords") or [],
        "model": rec.get("model"),
        "learner_instrument": rec.get("learner_instrument"),
        "live_practice": rec.get("live_practice"),
        "audition": rec.get("audition"),
        "audition_at": rec.get("audition_at"),
        "corpus": rec.get("corpus"),
        "chart_url": "/api/solo/chart/" + rec["id"],
        "audio_url": "/api/solo/audio/" + rec["id"],
    }


def _newest_take(take_id=None, states=("done",), learner_instrument=""):
    """The most recent finished take, or the one whose id was given."""
    if take_id:
        rec = _solo_get(str(take_id))
        if rec.get("state") not in states:
            raise HTTPException(404, "that take is not finished")
        return rec
    # A STAT BEFORE A PARSE. The folder holds thousands of takes and this used to
    # json-load every one of them to find the newest; it is ordered by mtime and
    # only read until the newest take that matches states/instrument is found.
    try:
        files = sorted(
            ((entry.stat().st_mtime_ns, entry.path) for entry in os.scandir(_take_root())
             if entry.name.endswith(".json")),
            reverse=True,
        )
    except OSError:
        files = []
    for _mt, path in files:
        try:
            rec = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception:
            continue
        if rec.get("state") not in states:
            continue
        if learner_instrument and rec.get("learner_instrument") != learner_instrument:
            continue
        return rec
    raise HTTPException(404, "there is no recorded take yet - record one, then ask again")


@app.get("/api/wjd/status")
def api_wjd_status():
    """Whether the Weimar Jazz Database is here, and how many solos it holds."""
    from wjd import status as wjd_status
    return {"ok": True, **wjd_status(BASE)}


@app.post("/api/wjd/match")
def api_wjd_match(payload: dict):
    """Match a take's own notes against the corpus, without asking the ear."""
    from wjd import match as wjd_match
    rec = _newest_take((payload or {}).get("id"))
    return {"ok": True, "id": rec["id"], **wjd_match(rec.get("notes") or [], BASE)}


@app.post("/api/audition/judge")
def api_audition_judge(payload: dict):
    """Hear the last take (or the one named) and judge it.

    The recording itself goes to an audio model together with the chart, so the
    answer is about how it SOUNDED, not only which notes a transcriber guessed.
    The verdict is stored on the take, so `last_take` and the Solo pane both see it.
    """
    from audition import AuditionError, judge
    if not isinstance(payload, dict):
        raise HTTPException(400, "the judge request was not an object")
    rec = _newest_take(payload.get("id"))
    wav = _solo_audio_path(rec["id"])
    if not wav.exists():
        raise HTTPException(404, "the recording for that take is not on disk")
    # One judged take is about three cents of Gemini, and the server is the one
    # making the call, so the meter does not depend on the browser telling it.
    _judge_gate()
    meta = {"tune": rec.get("tune"), "key": rec.get("written_key"),
            "tempo": rec.get("tempo"), "beats": rec.get("beats"),
            "instrument": rec.get("instrument")}
    chords = rec.get("chords")
    if isinstance(chords, list):
        meta["chords"] = [c.get("chord") if isinstance(c, dict) else c for c in chords][:64]
    # The drill's own note checker sends the targets it saw missed, so the ear's
    # single piece of advice can be about those bars instead of the tune in
    # general. It is optional: the Solo pane judges a take without it.
    focus = payload.get("focus")
    if isinstance(focus, list):
        meta["focus"] = [str(x)[:160] for x in focus][:8]
    # Hear it AND match the notes it determined: the model's ear for how it
    # sounded, the corpus for whether a phrase is common vocabulary or close to
    # one solo. Neither alone is the judgement.
    from wjd import block as wjd_block, match as wjd_match
    corpus = wjd_match(rec.get("notes") or [], BASE)
    try:
        # The judge spends the key of the person asking, which may be their own.
        # Gemini hears the take; the Realtime coach stays on OpenAI for speed.
        got = judge(wav.read_bytes(), meta, rec.get("notes") or [],
                    key=_key_value("GEMINI_API_KEY"),
                    corpus=wjd_block(corpus, rec.get("instrument") or ""))
    except AuditionError as e:
        raise HTTPException(503, str(e))
    # Charged the moment the model answered, before the take is saved: the
    # Gemini call has already been paid for, and a save failure used to skip
    # the charge entirely.
    left = _judge_charge()
    rec["audition"] = got
    rec["corpus"] = corpus
    rec["audition_at"] = int(time.time())
    try:
        _solo_save(rec, required=True)
    except OSError:
        raise HTTPException(503, "the take verdict could not be saved")
    return {"ok": True, "corpus": corpus, **got, "id": rec["id"], "tune": rec.get("tune"),
            "learner_instrument": rec.get("learner_instrument"),
            "live_practice": rec.get("live_practice"),
            "left_cents": None if left is None else int(left // 10000)}


@app.get("/api/solo/chart/{job_id}")
def api_solo_chart(job_id: str):
    """The solo's MusicXML, for OpenSheetMusicDisplay to render."""
    rec = _solo_get(job_id)
    if rec.get("state") != "done" or not rec.get("musicxml"):
        raise HTTPException(404, "that solo has no notation yet")
    return Response(rec["musicxml"], media_type="application/vnd.recordare.musicxml+xml")


@app.get("/api/solo/audio/{job_id}")
def api_solo_audio(job_id: str):
    """The recording itself, with byte ranges so the player can seek and loop."""
    rec = _solo_get(job_id)
    p = _solo_audio_path(rec["id"])
    if not p.exists():
        raise HTTPException(404, "that solo's recording is gone")
    return FileResponse(p, media_type="audio/wav")


# --------------------------------------------------------------- the isolate
#
# A recording is separated into six stems by Meta AI's HT-Demucs 6-stem model,
# exported to ONNX by StemSplit and MIT-licensed, running on onnxruntime + numpy
# alone - the same shape as the solo transcriber, so no PyTorch ships. The stems
# are drums, bass, other, vocals, guitar and piano. A lead horn lands in "other"
# (measured, corr 0.79 on a synthesised mix), so "horn" is an alias for that stem
# and the enhancement then keeps the line's own harmonics and drops what bleeds
# into it. The cleaned stem is what the EXISTING solo route transcribes: this
# section produces audio and adds no second notation path.

_ISOLATE = _data_root("REALBOOK_ISOLATE", _SIDE / "isolate_takes")
_ISOLATE.mkdir(parents=True, exist_ok=True)
MAX_ISOLATE = 120 * 1024 * 1024
_ISOLATE_ID = re.compile(r"^[0-9a-f]{16}$")
_ISOLATE_MODEL = {
    "name": "HT-Demucs 6-stem (htdemucs_6s), ONNX export",
    "license": "MIT",
    "copyright": "Meta AI (Demucs); ONNX export by StemSplit",
    "source": "https://huggingface.co/StemSplitio/htdemucs-6s-onnx",
    "runtime": "onnxruntime",
}
#: The parts the separator returns. "horn" is what the pane asks for when the
#: user means "my line" - there is no saxophone stem, and a horn is in "other".
_ISOLATE_STEMS = ("drums", "bass", "other", "vocals", "guitar", "piano")
_ISOLATE_WANT = _ISOLATE_STEMS + ("horn",)

if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
try:
    import isolate as isolate_engine
    import isolate.demucs_onnx as _isolate_sep
    import isolate.enhance as _isolate_enh
except Exception:
    isolate_engine = None
    _isolate_sep = None
    _isolate_enh = None

_ISOLATE_JOBS = {}
_ISOLATE_LOCK = threading.Lock()
_ISOLATE_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="isolate")


def _isolate_available():
    return isolate_engine is not None and isolate_engine.available()


def _isolate_job_path(job_id):
    return _ISOLATE / (job_id + ".json")


def _isolate_audio_path(job_id):
    return _ISOLATE / (job_id + ".in.wav")


def _isolate_stem_path(job_id, stem):
    return _ISOLATE / (job_id + "." + stem + ".wav")


def _isolate_save(rec):
    try:
        _isolate_job_path(rec["id"]).write_text(
            json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _isolate_get(job_id):
    if not _ISOLATE_ID.match(job_id or ""):
        raise HTTPException(400, "bad isolate id")
    with _ISOLATE_LOCK:
        rec = _ISOLATE_JOBS.get(job_id)
    if rec is None:
        p = _isolate_job_path(job_id)
        if p.exists():
            try:
                rec = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                rec = None
            if rec is not None:
                with _ISOLATE_LOCK:
                    _ISOLATE_JOBS[job_id] = rec
    if rec is None:
        raise HTTPException(404, "no such isolate")
    return rec


def _isolate_write_wav(path, x, sr):
    """16-bit mono PCM - the shape the existing solo route already accepts."""
    import wave

    import numpy as np

    a = np.clip(np.asarray(x, dtype=np.float32), -1.0, 1.0)
    raw = (a * 32767.0).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(raw)


def _isolate_run(job_id):
    """The worker: recording -> six stems -> the one asked for -> enhanced."""
    with _ISOLATE_LOCK:
        rec = _ISOLATE_JOBS.get(job_id) or {}
        rec["state"] = "running"
        _ISOLATE_JOBS[job_id] = rec
    _isolate_save(rec)
    try:
        import wave

        import numpy as np

        eng = isolate_engine
        p = _isolate_audio_path(job_id)
        with wave.open(str(p)) as w:
            sr = w.getframerate()
            ch = w.getnchannels()
            width = w.getsampwidth()
            raw = w.readframes(w.getnframes())
        if width != 2:
            raise ValueError("the recording must be 16-bit PCM")
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if ch == 2:
            x = x.reshape(-1, 2)
        elif ch == 1:
            x = x.reshape(-1, 1)
        else:
            raise ValueError("the recording must be mono or stereo")

        if sr != eng.SAMPLE_RATE:                  # one sample rate from here on
            mono = _isolate_enh.resample(x.mean(axis=1), sr, eng.SAMPLE_RATE)
            x = mono.reshape(-1, 1)

        mix = x.T.astype(np.float32)               # (channels, samples)
        if mix.shape[0] == 1:
            mix = np.repeat(mix, 2, axis=0)

        stems = _isolate_sep.separate(mix, eng.SAMPLE_RATE, eng.model_path())
        levels = {}
        for name, part in stems.items():
            a = _isolate_enh.to_mono(part)
            rms = float(np.sqrt(np.mean(a * a))) if a.size else 0.0
            levels[name] = round(20.0 * np.log10(max(rms, 1e-6)), 1)

        wanted = rec.get("stem") or "horn"
        if wanted == "horn":
            wanted = "other"
        if wanted not in stems:
            raise ValueError("that part is not one this separator produces")
        line = _isolate_enh.to_mono(stems[wanted])

        steps = []
        if rec.get("enhance"):
            line, steps = _isolate_enh.enhance(line, eng.SAMPLE_RATE)

        _isolate_write_wav(_isolate_stem_path(job_id, wanted), line, eng.SAMPLE_RATE)
        note = "Isolated the %s part." % wanted
        if wanted == "other":
            note += (' The separator has no saxophone stem, so a horn lands in '
                     '"other" and the enhancement then keeps its harmonics.')
        # A part that came out quieter than what is around it cannot be fixed here,
        # but saying nothing would let a mistaken reading pass as a clean one, so
        # the same sentence the result already carries names it.
        _others = {k: v for k, v in levels.items() if k != wanted}
        if _others:
            _loud = max(_others, key=_others.get)
            _gap = _others[_loud] - levels.get(wanted, -999.0)
            if _gap > 6.0:
                note += (' The "%s" part is %.1f dB below "%s" here, so this may '
                         'have kept more of the band than of your line.'
                         % (wanted, _gap, _loud))
        rec.update({
            "state": "done",
            "stem": wanted,
            "seconds": round(len(line) / float(eng.SAMPLE_RATE), 2),
            "steps": steps,
            "levels": levels,
            "note": note,
            "model": _ISOLATE_MODEL,
            "audio_url": "/api/isolate/audio/" + job_id + "/" + wanted,
            "finished": int(time.time()),
        })
    except Exception as exc:
        rec.update({"state": "error", "error": str(exc), "finished": int(time.time())})
    with _ISOLATE_LOCK:
        _ISOLATE_JOBS[job_id] = rec
    _isolate_save(rec)


@app.get("/api/isolate/parts")
def api_isolate_parts():
    """The parts the separator produces, and the honest name for a lead line."""
    return {"available": _isolate_available(), "parts": list(_ISOLATE_STEMS),
            "horn": "other", "model": _ISOLATE_MODEL}


@app.post("/api/isolate/start")
async def api_isolate_start(request: Request):
    """Take a recording, separate it, keep one part, and enhance it."""
    if not _isolate_available():
        raise HTTPException(503, "the instrument separator is not installed")
    body = await request.body()
    if len(body) < 44:
        raise HTTPException(400, "an empty recording")
    if len(body) > MAX_ISOLATE:
        raise HTTPException(413, "that recording is larger than 120 MB")
    try:
        meta = json.loads(urllib.parse.unquote(
            request.headers.get("x-isolate-meta") or "{}"))
    except ValueError:
        raise HTTPException(400, "the isolate metadata was not readable")
    if not isinstance(meta, dict):
        raise HTTPException(400, "the isolate metadata was not readable")
    wanted = str(meta.get("stem") or "horn").strip().lower()
    if wanted not in _ISOLATE_WANT:
        raise HTTPException(400, "unknown part %r" % wanted)
    job_id = uuid.uuid4().hex[:16]
    rec = {
        "id": job_id,
        "state": "queued",
        "created": int(time.time()),
        "stem": wanted,
        "enhance": bool(meta.get("enhance")),
        "tune": str(meta.get("tune") or "")[:120],
        "instrument": str(meta.get("instrument") or "C"),
        "book": str(meta.get("book") or "")[:16],
        "page": meta.get("page"),
        "bytes": len(body),
    }
    await asyncio.to_thread(_isolate_audio_path(job_id).write_bytes, body)
    with _ISOLATE_LOCK:
        _ISOLATE_JOBS[job_id] = rec
    await asyncio.to_thread(_isolate_save, rec)
    _ISOLATE_POOL.submit(_isolate_run, job_id)
    return {"id": job_id, "state": "queued", "url": "/api/isolate/status/" + job_id}


@app.get("/api/isolate/status/{job_id}")
def api_isolate_status(job_id: str):
    rec = _isolate_get(job_id)
    return {
        "id": rec.get("id"), "state": rec.get("state"), "stem": rec.get("stem"),
        "tune": rec.get("tune"), "error": rec.get("error"),
        "created": rec.get("created"), "finished": rec.get("finished"),
    }


@app.get("/api/isolate/result/{job_id}")
def api_isolate_result(job_id: str):
    rec = _isolate_get(job_id)
    if rec.get("state") == "error":
        return {"id": rec.get("id"), "state": "error",
                "error": rec.get("error"), "tune": rec.get("tune")}
    if rec.get("state") != "done":
        raise HTTPException(409, "that recording is still being separated")
    stem = rec.get("stem")
    return {
        "id": rec.get("id"), "state": "done", "tune": rec.get("tune"),
        "instrument": rec.get("instrument"), "book": rec.get("book"),
        "page": rec.get("page"), "stem": stem, "seconds": rec.get("seconds"),
        "steps": rec.get("steps") or [], "levels": rec.get("levels") or {},
        "note": rec.get("note"), "model": rec.get("model"),
        "audio_url": "/api/isolate/audio/" + rec["id"] + "/" + str(stem),
        "solo_url": "/api/solo/start",
    }


@app.get("/api/isolate/audio/{job_id}/{stem}")
def api_isolate_audio(job_id: str, stem: str):
    """The isolated part, 16-bit mono 44 100 - what the solo route transcribes."""
    rec = _isolate_get(job_id)
    if stem not in _ISOLATE_STEMS:
        raise HTTPException(400, "unknown part %r" % stem)
    p = _isolate_stem_path(rec["id"], stem)
    if not p.exists():
        raise HTTPException(404, "that part was not separated")
    return FileResponse(p, media_type="audio/wav")


# ------------------------------------------------------- hear the changes
#
# Our OWN chord recogniser (listen/), written against numpy alone: a chromagram,
# chord templates, and a Viterbi pass over the bars. No PyTorch, no downloaded
# weights, nothing whose licence would have to be checked before it could ship -
# the strong public chord models are CC BY-NC, so the licence-safe route is our
# own code. The take is heard in CONCERT pitch; the chords are then moved to the
# player's written pitch by the SAME interval table the changes view uses. A bar
# the recogniser cannot judge comes back unnamed, never guessed. The honest limit
# travels with every result: a dense mix with drums and reverb is the hard case,
# so the accuracy is modest and the chart editor is the fix loop.
_LISTEN = _data_root("REALBOOK_LISTEN", _SIDE / "listen_takes")
_LISTEN.mkdir(parents=True, exist_ok=True)
MAX_LISTEN = 120 * 1024 * 1024
_LISTEN_ID = re.compile(r"^[0-9a-f]{16}$")
_LISTEN_MODEL = {
    "name": "our own chord recogniser (chromagram + chord templates + Viterbi)",
    "license": "MIT - this project's own code; no third-party model or weights",
    "runtime": "numpy",
}
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
try:
    import listen as listen_engine
    import listen.chords as _listen_chords
    import listen.spectrum as _listen_spec
except Exception:
    listen_engine = None
    _listen_chords = None
    _listen_spec = None

_LISTEN_JOBS = {}
_LISTEN_LOCK = threading.Lock()
_LISTEN_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="listen")


def _listen_available():
    return listen_engine is not None


def _listen_job_path(job_id):
    return _LISTEN / (job_id + ".json")


def _listen_audio_path(job_id):
    return _LISTEN / (job_id + ".wav")


def _listen_save(rec):
    try:
        _listen_job_path(rec["id"]).write_text(
            json.dumps(rec, ensure_ascii=False), "utf-8")
    except OSError:
        pass


def _listen_get(job_id):
    if not _LISTEN_ID.match(job_id or ""):
        raise HTTPException(400, "bad listen id")
    with _LISTEN_LOCK:
        rec = _LISTEN_JOBS.get(job_id)
    if rec is not None:
        return rec
    p = _listen_job_path(job_id)
    if p.exists():
        try:
            return json.loads(p.read_text("utf-8"))
        except (OSError, ValueError):
            pass
    raise HTTPException(404, "no such listen")


def _listen_run(job_id):
    """Hear the changes of one take, off the request thread."""
    import wave as _w
    import numpy as np
    with _LISTEN_LOCK:
        rec = _LISTEN_JOBS.get(job_id)
    if rec is None:
        return
    rec["state"] = "running"
    _listen_save(rec)
    try:
        with _w.open(str(_listen_audio_path(job_id)), "rb") as f:
            sr = f.getframerate()
            ch = f.getnchannels()
            sw = f.getsampwidth()
            raw = f.readframes(f.getnframes())
        if sw != 2:
            raise ValueError("the take must be 16-bit PCM")
        if ch not in (1, 2):
            raise ValueError("the take must be mono or stereo")
        if sr != _listen_spec.SAMPLE_RATE:
            raise ValueError("the take must be 22 050 Hz mono")
        a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        if ch == 2:
            a = a.reshape(-1, 2).mean(axis=1)

        bars = rec.get("bars")
        heard = _listen_chords.recognise(a, sr, bars)

        # The audio is concert pitch; the app shows the player their written
        # chords, which is the move the changes view already makes.
        inst = rec.get("instrument") or "C"
        steps, semis = _INSTRUMENT_INTERVAL.get(inst, (0, 0))
        key = dict(heard.get("key") or {})
        key["concert_name"] = key.get("name")
        written_root = (int(key.get("root") or 0) + semis) % 12
        key["written_root"] = written_root
        key["written_name"] = _listen_chords.key_name(written_root, bool(key.get("minor")))

        out_bars = []
        for b in heard.get("bars") or []:
            sym = b.get("chord")
            out_bars.append({
                "bar": b.get("bar"),
                "chord": _shift_symbol(sym, steps, semis) if sym else None,
                "concert": sym,
                "confidence": b.get("confidence"),
                "candidates": [_shift_symbol(c, steps, semis)
                               for c in (b.get("candidates") or [])],
            })
        total = len(out_bars)
        named = sum(1 for b in out_bars if b["chord"])

        xml = _musicxml(
            rec.get("tune") or "Changes", [], rec.get("beats") or 4,
            _listen_chords.fifths_of(written_root, bool(key.get("minor"))),
            "bass" if inst == "BassClef" else "treble",
            rec.get("tempo") or 120,
            chords={i: [(0, b["chord"])] for i, b in enumerate(out_bars) if b["chord"]},
            measures=total or 1,
        )

        grid = None
        book, page = rec.get("book"), rec.get("page")
        if book and page is not None:
            try:
                g = _grid_read(book, page, inst, rec.get("tune") or "")
                grid = {"book": g.get("book"), "page": g.get("page"),
                        "page_read": g.get("page_read"), "title": g.get("title"),
                        "bars": len(g.get("bars") or []), "key": g.get("key")}
            except Exception as exc:                        # a refusal, not a crash
                grid = {"refused": str(getattr(exc, "message", exc))}

        used = ("the tune's own bar map" if bars
                else "the take's own energy envelope")
        note = ("Heard %d of %d bars and placed them on %s. Chords are what this "
                "recogniser measured from the audio; a bar it could not judge is "
                "left unnamed. A dense mix is hard - fix anything wrong in the "
                "chart editor." % (named, total or 0, used))
        if grid and grid.get("bars") is not None and grid.get("bars") != total:
            note += (" The chart reads %d bars, this take %d, so check the bar "
                     "count before trusting the alignment."
                     % (grid["bars"], total))
        rec.update({
            "state": "done",
            "key": key,
            "chords": out_bars,
            "named": named,
            "total": total,
            "measures": total,
            "grid": grid,
            "pitch": "written",
            "xml": xml,
            "note": note,
            "model": _LISTEN_MODEL,
            "seconds": round(len(a) / float(sr), 2),
            "chart_url": "/api/listen/chart/" + job_id,
            "finished": int(time.time()),
        })
    except Exception as exc:
        rec.update({"state": "error", "error": str(exc), "finished": int(time.time())})
    with _LISTEN_LOCK:
        _LISTEN_JOBS[job_id] = rec
    _listen_save(rec)


@app.get("/api/listen/info")
def api_listen_info():
    """What the recogniser is, and whether it can run."""
    return {"available": _listen_available(), "model": _LISTEN_MODEL}


@app.post("/api/listen/start")
async def api_listen_start(request: Request):
    """Hear the changes of a take. The body is a 22 050 Hz mono WAV."""
    if not _listen_available():
        raise HTTPException(503, "the chord recogniser is not installed")
    body = await request.body()
    if len(body) < 44:
        raise HTTPException(400, "an empty take")
    if len(body) > MAX_LISTEN:
        raise HTTPException(413, "that take is larger than 120 MB")
    try:
        meta = json.loads(urllib.parse.unquote(
            request.headers.get("x-listen-meta") or "{}"))
    except ValueError:
        raise HTTPException(400, "the listen metadata was not readable")
    if not isinstance(meta, dict):
        raise HTTPException(400, "the listen metadata was not readable")
    instrument = str(meta.get("instrument") or "C")
    if instrument not in _INSTRUMENT_INTERVAL:
        raise HTTPException(400, "unknown instrument %r" % instrument)
    raw_bars = meta.get("bars")
    bars = ([float(b) for b in raw_bars if isinstance(b, (int, float))]
            if isinstance(raw_bars, list) else None)
    try:
        tempo = float(meta.get("tempo") or 120)
    except (TypeError, ValueError):
        tempo = 120.0
    tempo = max(30.0, min(320.0, tempo))
    try:
        beats = int(meta.get("beats") or 4)
    except (TypeError, ValueError):
        beats = 4
    beats = max(1, min(12, beats))
    page_in = meta.get("page")
    job_id = uuid.uuid4().hex[:16]
    rec = {
        "id": job_id, "state": "queued", "created": int(time.time()),
        "tune": str(meta.get("tune") or "")[:120], "instrument": instrument,
        "book": str(meta.get("book") or "")[:16],
        "page": int(page_in) if isinstance(page_in, (int, float)) else None,
        "tempo": tempo, "beats": beats, "bars": bars, "bytes": len(body),
    }
    await asyncio.to_thread(_listen_audio_path(job_id).write_bytes, body)
    with _LISTEN_LOCK:
        _LISTEN_JOBS[job_id] = rec
    await asyncio.to_thread(_listen_save, rec)
    _LISTEN_POOL.submit(_listen_run, job_id)
    return {"id": job_id, "state": "queued", "url": "/api/listen/status/" + job_id}


@app.get("/api/listen/status/{job_id}")
def api_listen_status(job_id: str):
    rec = _listen_get(job_id)
    return {"id": rec.get("id"), "state": rec.get("state"), "tune": rec.get("tune"),
            "named": rec.get("named"), "total": rec.get("total"),
            "error": rec.get("error"), "created": rec.get("created"),
            "finished": rec.get("finished")}


@app.get("/api/listen/result/{job_id}")
def api_listen_result(job_id: str):
    rec = _listen_get(job_id)
    if rec.get("state") == "error":
        return {"id": rec.get("id"), "state": "error",
                "error": rec.get("error"), "tune": rec.get("tune")}
    if rec.get("state") != "done":
        raise HTTPException(409, "that take is still being heard")
    return {
        "id": rec.get("id"), "state": "done", "tune": rec.get("tune"),
        "instrument": rec.get("instrument"), "book": rec.get("book"),
        "page": rec.get("page"), "tempo": rec.get("tempo"), "beats": rec.get("beats"),
        "key": rec.get("key"), "pitch": rec.get("pitch"),
        "chords": rec.get("chords") or [], "named": rec.get("named"),
        "total": rec.get("total"), "measures": rec.get("measures"),
        "grid": rec.get("grid"), "note": rec.get("note"), "model": rec.get("model"),
        "seconds": rec.get("seconds"),
        "chart_url": "/api/listen/chart/" + rec["id"],
    }


@app.get("/api/listen/chart/{job_id}")
def api_listen_chart(job_id: str):
    """The chord chart, as MusicXML. An unnamed bar prints no chord."""
    rec = _listen_get(job_id)
    if rec.get("state") != "done" or not rec.get("xml"):
        raise HTTPException(404, "that take has no chart yet")
    return Response(rec["xml"],
                    media_type="application/vnd.recordare.musicxml+xml")


# ------------------------------------------------------------------ the band
#
# The band is rendered to a FILE, not played by a second transport. The browser
# turns the chart grid into MIDI with the arrangement engine (band/arrange.py),
# renders it offline through the vendored SpessaSynth (Apache-2.0) playing a freely
# licensed SoundFont, and posts the WAV to a BAND SLOT - a separate route namespace
# and directory, so the player's own recording at /api/audio/{tune} is NEVER touched.
# The existing Player then plays it, and because we generated the track every bar's
# time is known: the bar map is computed, not tapped. The engine is our own code;
# the synth and bank are MIT/Apache/BSD-or-permissive, and no vendor content ships.

if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
try:
    import band as band_engine            # our arrangement engine; pure Python
except Exception:                         # pragma: no cover - import always works in a checkout
    band_engine = None

_BAND = _data_root("REALBOOK_BAND", _SIDE / "band_tracks")
_BAND.mkdir(parents=True, exist_ok=True)
MAX_BAND = 120 * 1024 * 1024              # a rendered practice track, not a broadcast


def _band_track(tune):
    """The rendered band track for a tune (the audio file, never the .json sidecar)."""
    hits = [p for p in sorted(_BAND.glob(tune + ".*"))
            if p.is_file() and p.suffix.lower() != ".json"]
    return hits[0] if hits else None


def _band_meta_path(tune):
    return _BAND / (tune + ".json")


def _band_read_meta(tune):
    p = _band_meta_path(tune)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def _band_info(tune):
    p = _band_track(tune)
    if p is None:
        return {"tune": tune, "present": False}
    meta = _band_read_meta(tune) or {}
    st = p.stat()
    return {
        "tune": tune, "present": True, "name": p.name, "ext": p.suffix.lower(),
        "bytes": st.st_size, "uploaded": int(st.st_mtime),
        "url": f"/api/band/{tune}/file",
        "style": meta.get("style"), "style_name": meta.get("style_name"),
        "tempo": meta.get("tempo"), "beats": meta.get("beats"),
        "count_in": meta.get("count_in"), "seconds": meta.get("seconds"),
        "bars": meta.get("bars"),
    }


@app.get("/api/band/styles")
def api_band_styles():
    """The six styles the band can play."""
    if band_engine is None:
        raise HTTPException(503, "the band engine is not installed")
    return {"styles": band_engine.styles.style_list()}


@app.post("/api/band/arrange")
async def api_band_arrange(request: Request):
    """Grid + style -> a MIDI file, with the computed bar map in X-Band-Map.

    The body is JSON: `{grid, style, options}`. The grid is the songbook bar-gridded
    model as a plain dict. A bad grid, an unknown style or an absurd option is refused
    plainly (400), never a traceback.
    """
    if band_engine is None:
        raise HTTPException(503, "the band engine is not installed")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "the arrangement request was not readable")
    if not isinstance(body, dict):
        raise HTTPException(400, "the arrangement request was not readable")
    grid = body.get("grid")
    opts = body.get("options") if isinstance(body.get("options"), dict) else {}
    style_id = body.get("style") or opts.get("style")

    def _i(name, default):
        v = opts.get(name)
        if v is None or v == "":
            return default
        try:
            return int(v)
        except (TypeError, ValueError):
            raise HTTPException(400, "the %s option was not a whole number" % name)

    def _f(name, default):
        v = opts.get(name)
        if v is None or v == "":
            return default
        try:
            return float(v)
        except (TypeError, ValueError):
            raise HTTPException(400, "the %s option was not a number" % name)

    tempo = opts.get("tempo")
    if tempo is not None and tempo != "":
        try:
            tempo = float(tempo)
        except (TypeError, ValueError):
            raise HTTPException(400, "the tempo option was not a number")
    else:
        tempo = None

    try:
        res = await asyncio.to_thread(lambda: band_engine.arrange(
            grid, style_id,
            tempo=tempo,
            seed=_i("seed", 0),
            choruses=_i("choruses", 1),
            transpose_per_chorus=_i("transpose_per_chorus", 0),
            tempo_increase=_i("tempo_increase", 0),
            mute_bass=bool(opts.get("mute_bass")),
            mute_drums=bool(opts.get("mute_drums")),
            count_in=_i("count_in", 0),
            a4=_f("a4", 440.0),
        ))
    except band_engine.ArrangeError as e:
        raise HTTPException(400, str(e))
    meta = {k: res[k] for k in ("style", "style_name", "tempo", "beats", "meter", "key",
                                "minor",
                                "count_in", "count_in_seconds", "choruses",
                                "transpose_per_chorus", "tempo_increase", "a4",
                                "tuning_cents", "mute_bass", "mute_drums",
                                "bars", "seconds", "ticks")}
    return Response(res["midi"], media_type="audio/midi",
                    headers={"X-Band-Map": urllib.parse.quote(json.dumps(meta))})


@app.post("/api/band/{tune}")
async def api_band_upload(tune: str, request: Request):
    """Store the rendered band track for a tune, in the BAND slot.

    The body is a WAV; the metadata (the computed bar map, the style, the tempo) rides
    in the `X-Band-Meta` header as URI-encoded JSON. The player's own recording at
    /api/audio/{tune} is never touched.
    """
    if band_engine is None:
        raise HTTPException(503, "the band engine is not installed")
    tune = _tune_key(tune)
    body = await request.body()
    if not body:
        raise HTTPException(400, "an empty band track")
    if len(body) > MAX_BAND:
        raise HTTPException(413, "the band track is larger than 120 MB")
    if body[:4] != b"RIFF" or body[8:12] != b"WAVE":
        raise HTTPException(400, "the band track was not a WAV")
    try:
        meta = json.loads(urllib.parse.unquote(request.headers.get("x-band-meta") or "{}"))
    except Exception:
        raise HTTPException(400, "the band metadata was not readable")
    if not isinstance(meta, dict):
        raise HTTPException(400, "the band metadata was not readable")
    for old in _BAND.glob(tune + ".*"):
        old.unlink(missing_ok=True)
    dest = _BAND / (tune + ".wav")
    await asyncio.to_thread(dest.write_bytes, body)
    meta = dict(meta)
    meta.update(tune=tune, bytes=len(body), uploaded=int(time.time()))
    await asyncio.to_thread(_band_meta_path(tune).write_text, json.dumps(meta))
    return {"tune": tune, "present": True, "bytes": len(body),
            "url": f"/api/band/{tune}/file",
            "style": meta.get("style"), "tempo": meta.get("tempo"),
            "bars": meta.get("bars"), "beats": meta.get("beats")}


@app.get("/api/band/{tune}")
def api_band_get(tune: str):
    """Whether this tune has a band track, and what it is."""
    return _band_info(_tune_key(tune))


@app.get("/api/band/{tune}/file")
def api_band_file(tune: str):
    """The band track itself. FileResponse answers Range requests, so the player can
    seek and loop it exactly as it does the player's own recording."""
    tune = _tune_key(tune)
    p = _band_track(tune)
    if p is None:
        raise HTTPException(404, "no band track for that tune")
    return FileResponse(p, media_type="audio/wav")


@app.delete("/api/band/{tune}")
def api_band_delete(tune: str):
    """Forget a tune's band track."""
    tune = _tune_key(tune)
    hits = [p for p in _BAND.glob(tune + ".*") if p.is_file()]
    for p in hits:
        p.unlink(missing_ok=True)
    return {"tune": tune, "present": False, "removed": len(hits)}


# ------------------------------------------------------- the chart editor
#
# ONE place edits a chart and ONE place validates it: this route. The editor
# in the browser is a renderer and a dispatcher - it sends the chart, an
# operation and its arguments, and gets back the edited, validated chart. That
# keeps the chord vocabulary and the shape rules in a single implementation
# (chartexport.model / chartexport.edit) instead of a second copy in the page.

CHARTEXPORT = APP                     # the package sits beside server.py

from chartexport import FILE_EXT as _chart_file_ext      # noqa: E402
from chartexport import FORMATS as _chart_formats         # noqa: E402
from chartexport import CONTENT_TYPES as _chart_content_types  # noqa: E402
from chartexport import audio as _chart_audio            # noqa: E402
from chartexport import edit as _chart_edit              # noqa: E402
from chartexport import export as _chart_export_fn        # noqa: E402
from chartexport import model as _chart_model            # noqa: E402

# The one menu of edits. Each name is a function in chartexport.edit that takes
# (chart, *args) and returns a new chart - or blank_chart, which takes no chart.
_CHART_OPS = {
    "blank": lambda chart, args: _chart_model.blank_chart(**args),
    "normalise": lambda chart, args: _chart_model.normalise(chart),
    "set_title": _chart_edit.set_title,
    "set_composer": _chart_edit.set_composer,
    "set_chord": _chart_edit.set_chord,
    "put_chord": _chart_edit.put_chord,
    "set_alternate": _chart_edit.set_alternate,
    "add_cell": _chart_edit.add_cell,
    "del_cell": _chart_edit.del_cell,
    "move_cell": _chart_edit.move_cell,
    "clear_bar": _chart_edit.clear_bar,
    "set_key": _chart_edit.set_key,
    "set_tempo": _chart_edit.set_tempo,
    "set_style": _chart_edit.set_style,
    "set_time": _chart_edit.set_time,
    "set_section": _chart_edit.set_section,
    "set_repeat": _chart_edit.set_repeat,
    "set_ending": _chart_edit.set_ending,
    "set_final": _chart_edit.set_final,
    "set_rehearsal": _chart_edit.set_rehearsal,
    "add_bar": _chart_edit.add_bar,
    "del_bar": _chart_edit.del_bar,
}


@app.get("/api/chart/ops")
def api_chart_ops():
    """The edit menu, so the page and the coach never invent an operation name."""
    return {"ops": sorted(_CHART_OPS), "formats": list(_chart_formats)}


@app.post("/api/chart/edit")
async def api_chart_edit(request: Request):
    """Apply one edit to a chart and return the edited, validated chart."""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "the edit request was not JSON")
    if not isinstance(body, dict):
        raise HTTPException(400, "the edit request was not an object")
    op = str(body.get("op") or "")
    if op not in _CHART_OPS:
        raise HTTPException(400, "there is no such edit: %r" % op)
    args = body.get("args") or {}
    if not isinstance(args, (dict, list)):
        raise HTTPException(400, "the edit's arguments were not a list or an object")
    fn = _CHART_OPS[op]
    try:
        if op != "blank":
            chart = _chart_model.from_json(body.get("chart"))
        else:
            chart = None
        if isinstance(args, dict):
            out = fn(chart, **args) if op != "blank" else fn(chart, args)
        else:
            out = fn(chart, *args) if op != "blank" else fn(chart, args)
        out = _chart_model.to_json(out)
    except _chart_model.ChartError as e:
        raise HTTPException(400, str(e))
    except TypeError as e:
        raise HTTPException(400, "that edit's arguments are wrong: %s" % e)
    return {"ok": True, "chart": out}


@app.post("/api/chart/export/{fmt}")
async def api_chart_export(fmt: str, request: Request):
    """One chart (or a setlist of charts) exported in one format, as bytes."""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "the export request was not JSON")
    if not isinstance(body, dict):
        raise HTTPException(400, "the export request was not an object")
    try:
        if fmt == "setlist":
            charts = body.get("charts")
            blob = _chart_export_fn(fmt, body.get("chart"), charts=charts)
        else:
            # A part names one player's part of the MIDI export - their own
            # written key, a single track - so a horn player can load their
            # changes rather than the whole band. The other formats ignore both.
            blob = _chart_export_fn(fmt, body.get("chart"),
                                    part=body.get("part"),
                                    instrument=body.get("instrument"))
    except _chart_model.ChartError as e:
        raise HTTPException(400, str(e))
    stem = (_chart_model.from_json(body.get("chart"))["title"] or "chart"
            if body.get("chart") else "setlist")
    part_tag = str(body.get("part") or "").strip().lower() if fmt == "midi" else ""
    if part_tag:
        stem = "%s - %s" % (stem, part_tag)
    name = _file_stem(stem) + "." + _chart_file_ext[fmt]
    return Response(blob, media_type=_chart_content_types[fmt],
                    headers={"Content-Disposition": 'attachment; filename="%s"' % name})


def _file_stem(name):
    """A safe attachment filename stem from a tune title."""
    import re as _re
    s = _re.sub(r"[^A-Za-z0-9 ._-]", "_", str(name or "")).strip()
    s = _re.sub(r"\s+", " ", s).lstrip(".")
    return s[:80] or "chart"


@app.get("/api/band/{tune}/audio")
def api_band_audio(tune: str):
    """The rendered band track, with its own content type, or a plain refusal."""
    try:
        p = _chart_audio.find(_BAND, tune)
    except _chart_audio.NoBandTrack as e:
        raise HTTPException(404, str(e))
    return FileResponse(p, media_type=_chart_audio.content_type(p),
                        filename=p.name)


@app.get("/api/plan")
def api_plan(topic: str = "", key: str = "", level: str = "", instrument: str = ""):
    """One lesson plan: the key, the songs that use it, the scales to know, and
    the exercises and book pages to practise - tied together."""
    root, minor = _key_root(key) if key else (None, False)
    if not root and topic:
        # Only treat the topic as a key when the whole thing reads as one
        # ("Bb", "Gm", "F# minor"). Free text like "autumn leaves" is not a key.
        t = topic.strip()
        if (re.fullmatch(r"[A-G][#b]?\s*(m|min|minor|maj|major)?", t)
                or re.match(r"[A-G][#b]?\s*(m|min|minor|maj|major|blues)\b", t)):
            root, minor = _key_root(t)
    songs, seen = [], set()
    for s in _songs_for_key(root, minor):
        k = _norm(s.get("title", ""))
        if k and k not in seen:
            seen.add(k)
            songs.append(s)
    scales = _scales_for_key(root, minor)
    sections = _contents_for_topic(topic)
    pages = _pages_for_topic(topic)
    return {
        "topic": topic, "key": key or topic, "root": root, "minor": minor,
        "level": level, "instrument": instrument,
        "songs": songs, "scales": scales, "exercises": sections, "pages": pages,
        "steps": _plan_steps(root, minor, songs, scales, sections, pages),
    }


@app.get("/api/practice/plan")
def api_practice_plan(book: str = "", page: int = 0, instrument: str = "",
                      title: str = ""):
    """What to practise for the tune that is open, as real pages of real books.

    Everything is derived from the chart itself - the written key on the player's
    part and the chord qualities its changes use - and chosen by fixed rules, so
    the same tune always returns the same plan. Nothing here is generated.
    """
    return _practice_plan(book, page, instrument, title)


# ------------------------------------------------- creators (composer / artist)
#
# Browse the whole library by who made it. The New Real Book volumes credit each
# tune with an "as played by &/or written by" line; the practice books carry an
# author. This indexes both, so "show me everything by Wayne Shorter" is one
# lookup, and the coach can teach a composer through their own tunes and through
# what the books actually say about them - never from memory.

_CREATOR_SPLIT = re.compile(r"\s*/\s*|\s*&\s*|\s+and\s+|,\s*")
_CREATOR_JUNK = re.compile(r"^\(.*\)$")
# Group names that are one creator, not several members.
_CREATOR_KEEP = {
    "lambert, hendricks & ross", "martha & the vandellas", "the brecker bros.",
    "the brecker brothers", "modern jazz quartet", "weather report",
    "steps ahead", "take 6", "spyro gyra", "sphere", "sacbe",
    "the temptations", "the four tops", "manhattan transfer/djavan",
    "sergio mendez", "the yellowjackets", "the crusaders", "the jazz crusaders",
}


def _creator_clean(name):
    """Drop a trailing parenthetical so 'Adam Maness (Open Studio)' is Adam Maness."""
    n = re.sub(r"\s*\([^)]*\)\s*$", "", (name or "").strip())
    return re.sub(r"\s+", " ", n).strip(" .,;:")


def _creator_names(credit):
    """Every individual creator behind one credit line
    ('Wayne Shorter/Miles Davis' -> ['Wayne Shorter', 'Miles Davis']). Group
    names are kept whole, so 'Miles Davis/Lambert, Hendricks & Ross' does not
    turn that trio into three people."""
    c = _creator_clean(credit)
    if not c or _CREATOR_JUNK.match(c):
        return []
    if c.lower() in _CREATOR_KEEP:
        return [c]
    out = []
    for part in c.split("/"):
        part = part.strip(" .,;:")
        if not part:
            continue
        if part.lower() in _CREATOR_KEEP:
            out.append(part)
            continue
        for p in _CREATOR_SPLIT.split(part):
            p = p.strip(" .,;:")
            if p and not _CREATOR_JUNK.match(p):
                out.append(p)
    return out or [c]


def _creator_key(name):
    """Merge spellings: case-folded, punctuation stripped, leading 'The' dropped
    (so 'The Yellowjackets' and 'Yellowjackets' are the same creator)."""
    k = re.sub(r"[^a-z0-9]+", " ", _creator_clean(name).lower()).strip()
    if k.startswith("the "):
        k = k[4:]
    return k


_CREATOR_CACHE = {}   # inst -> {key: {"name", "tunes": [...], "books": [...]}}


def _creator_index(inst):
    if inst in _CREATOR_CACHE:
        return _CREATOR_CACHE[inst]
    idx = {}

    def bucket(name):
        k = _creator_key(name)
        if not k:
            return None
        b = idx.get(k)
        if b is None:
            b = idx[k] = {"key": k, "spellings": {}, "tunes": [], "books": [],
                          "_seen": set()}
        b["spellings"][name] = b["spellings"].get(name, 0) + 1
        return b

    for r in INDEX.get(inst, []):
        for nm in _creator_names(r.get("composer")):
            b = bucket(nm)
            if b is None:
                continue
            tag = (r["title"].lower(), r["book"], r.get("pdf_page"))
            if tag in b["_seen"]:
                continue
            b["_seen"].add(tag)
            b["tunes"].append(r)

    for r in EXERCISES:                      # books on the shelf, by author
        b = bucket(_creator_clean(r.get("author") or ""))
        if b is not None:
            b["books"].append(r)

    for b in idx.values():
        b["name"] = max(b["spellings"], key=lambda n: (b["spellings"][n], n))
        b["count"] = len(b["tunes"])
        b.pop("_seen", None)
        b.pop("spellings", None)
    _CREATOR_CACHE[inst] = idx
    return idx


@app.get("/api/creators")
def api_creators(inst: str = "", q: str = "", limit: int = 300):
    """Every composer / artist / author we hold work by."""
    inst = _resolve_inst(inst)
    ci = _creator_index(inst)
    nq = _norm(q)
    out = []
    for b in ci.values():
        if not b["count"] and not b["books"]:
            continue
        if nq and nq not in _norm(b["name"]):
            continue
        out.append({"name": b["name"], "tunes": b["count"],
                    "books": len(b["books"])})
    out.sort(key=lambda x: (-x["tunes"], -x["books"], x["name"].lower()))
    return {"instrument": inst, "total": len(out),
            "creators": out[:max(1, min(limit, 500))]}


def _creator_passages(name, limit=6):
    """Real passages from the practice books that mention a creator, with the
    search-highlight markers stripped and one full-context passage per book."""
    rows, _mode = _library_search(name, "", "", 40)
    cand = []
    for cat, file, page, snip in (rows or []):
        txt = (snip or "").replace("\u2039", "").replace("\u203a", "").strip()
        if re.search(r"\.(?:\s*\.){3,}", txt):   # a contents/index line, not prose
            continue
        txt = re.sub(r"\s+", " ", txt).lstrip("\u2026 .").strip()
        if len(txt) >= 60:
            cand.append((len(txt), cat, file, page, txt))
    cand.sort(key=lambda x: -x[0])           # fullest context first
    out, seen = [], set()
    for _, cat, file, page, txt in cand:
        if (cat, file) in seen:              # one passage per book, best first
            continue
        seen.add((cat, file))
        row = EX_BY_FILE.get((cat, file)) or {}
        out.append({"category": cat, "book": row.get("title", file),
                    "author": row.get("author", ""), "idx": row.get("idx"),
                    "page": page, "quote": txt})
        if len(out) >= limit:
            break
    return out


@app.get("/api/creator/{name}")
def api_creator(name: str, inst: str = "", limit: int = 80):
    """Everything we hold by one creator: their tunes, their books, and what the
    practice books actually say about them (real passages, with book and page)."""
    inst = _resolve_inst(inst)
    ci = _creator_index(inst)
    key = _creator_key(name)
    entry = ci.get(key)
    if entry is None:                        # tolerant match on a partial name
        for k, b in ci.items():
            if key and (key in k or k in key):
                entry = b
                break
    if entry is None:
        raise HTTPException(404, f"no creator matches {name!r}")
    tunes = sorted(entry["tunes"],
                   key=lambda r: (not r["valid"], r["title"].lower()))
    return {
        "name": entry["name"],
        "instrument": inst,
        "total_tunes": entry["count"],
        "tunes": [
            {"title": r["title"], "book": r["book"],
             "book_label": BOOK_META[r["book"]]["label"],
             "book_short": BOOK_META[r["book"]]["short"],
             "printed_page": r.get("printed_page"),
             "pdf_page": r.get("pdf_page"), "valid": r["valid"],
             "credit": r.get("composer")}
            for r in tunes[:max(1, min(limit, 200))]
        ],
        "books": [
            {"category": r["category"], "idx": r["idx"], "title": r["title"],
             "author": r.get("author"), "pages": r.get("pages"),
             "note": r.get("note")}
            for r in entry["books"]
        ],
        "passages": _creator_passages(entry["name"], 6),
    }


# ------------------------------------------------------------ song plan
#
# "Teach me this tune - and this part of it." One call resolves the tune, reads
# the key and the changes off its own chart, works out what the harmony is
# actually doing, and pulls the scales, drills and book pages that address it.

_CHORD_HEAD = re.compile(r"^\(?\s*([A-G][#b]?)(.*)$")


def _chord_pc(root):
    return (_NAT[root[0]] + (1 if root[1:2] == "#" else -1 if root[1:2] == "b" else 0)) % 12


def _chord_kind(rest):
    """maj / min / dom / dim / sus / other, from the suffix only."""
    r = (rest or "").strip()
    if not r:
        return "maj"
    low = r.lower()
    if "dim" in low or "\u00b0" in r or low.startswith("o"):
        return "dim"
    if low.startswith("sus"):
        return "sus"
    # MI/Mi/mi/min/- mean minor, and so does a lowercase m (G#m7 = G# minor 7).
    if re.match(r"^(mi|min|-)", low) or r[:1] == "m":
        return "min"
    # MA/Maj/M/maj/Δ mean major (M7, MA7).
    if re.match(r"^(ma|maj|\u0394)", low) or r[:1] == "M":
        return "maj"
    return "dom"


def _chords_info(chords):
    """[(name, pc, kind)] - skips anything that is not a chord.

    The chart writes some pairs inside one bracket, e.g. "(G#MI7 C#7)", so a
    token can hold two chords and both have to be counted.
    """
    out = []
    for c in chords or []:
        s = str(c).strip()
        m_par = re.search(r"\(([^)]*)\)?", s)
        if m_par:
            inner = m_par.group(1).strip().strip("[] ")
            outside = (s[:m_par.start()] + " " + s[m_par.end():]).strip().strip("()[] ")
            names = [x for x in inner.split() if x]
            if outside:
                names.insert(0, outside.strip("()[] "))
        else:
            names = [s]
        for n in names:
            n = n.strip().strip("()[] .,")
            if not n or re.fullmatch(r"[Nn]\.?[Cc]\.?", n):
                continue
            m = _CHORD_HEAD.match(n)
            if not m:
                continue
            out.append((n, _chord_pc(m.group(1)), _chord_kind(m.group(2) or "")))
    return out


def _concepts(info):
    """What the harmony is doing: ii-V-I, minor ii-V, dominants, modal holds."""
    found = {}

    def note(name, i):
        e = found.setdefault(name, {"name": name, "count": 0, "example": i + 1})
        e["count"] += 1

    for i in range(len(info) - 2):
        a, b, c = info[i], info[i + 1], info[i + 2]
        if (b[1] - a[1]) % 12 == 5 and (c[1] - b[1]) % 12 == 5:
            if a[2] == "min" and b[2] == "dom" and c[2] == "maj":
                note("major ii-V-I", i)
            elif a[2] == "min" and b[2] == "dom" and c[2] in ("min", "dim"):
                note("minor ii-V-i", i)
    runs, last = 0, None
    for i, (n, pc, k) in enumerate(info):
        if k == "dom" and last is not None and (pc - last) % 12 == 5:
            runs += 1
            if runs >= 2:
                note("chain of dominants (circle of fourths)", i - runs)
        else:
            runs = 0
        last = pc
    if len(info) >= 4:
        same = 0
        for i in range(1, len(info)):
            if info[i][1] == info[i - 1][1] and info[i][2] == info[i - 1][2]:
                same += 1
        if same * 3 >= len(info):
            note("one chord held (modal)", 0)
    if any(k == "dim" for _, _, k in info):
        note("diminished chord", next(i for i, x in enumerate(info) if x[2] == "dim"))
    return sorted(found.values(), key=lambda e: (-e["count"], e["name"]))


def _drill_terms(concept):
    c = concept.lower()
    if "minor ii-v" in c:
        return ["minor ii-V", "half diminished", "ii-V-i"]
    if "ii-v-i" in c:
        return ["ii-V-I", "two five one", "cadence"]
    if "dominant" in c:
        return ["dominant", "bebop", "altered"]
    if "modal" in c:
        return ["modal", "dorian", "mixolydian"]
    if "diminished" in c:
        return ["diminished", "arpeggio"]
    return [concept]


def _find_song(title, inst, book=""):
    """The best row for a title, on the resolved instrument."""
    want = _norm(title)
    if not want:
        return None
    rows = INDEX.get(inst) or []
    best, best_score = None, 0.0
    for r in rows:
        if book and r["book"] != book:
            continue
        n = r.get("norm") or _norm(r.get("title") or "")
        if not n:
            continue
        if n == want:
            score = 1.0
        elif want and (want in n or n in want):
            score = 0.85
        else:
            score = SequenceMatcher(None, want, n).ratio()
        if score > best_score:
            best, best_score = r, score
    return best if best_score >= 0.7 else None


@app.get("/api/songplan")
def api_songplan(title: str = "", book: str = "", page: int = 0,
                 part: str = "", instrument: str = ""):
    """Teach this tune - and this part of it: key, scale, fingers, drills."""
    inst = _resolve_inst(instrument)
    row = None
    if book and page:
        for r in (INDEX.get(inst) or []):
            if (r.get("book") == book and r.get("pdf_page") == page
                    and _harmony_title_matches(r, title)):
                row = r
                break
    elif title:
        row = _find_song(title, inst, book)
    if row is None:
        raise HTTPException(404, f"no tune matches {title or book or 'that'}")

    # The backing read is from the E-flat book, even for a concert chart.
    key, chords, hnotes, evidence = "", [], "", None
    try:
        changes = api_changes(
            row["book"], row["pdf_page"], instrument=inst, title=row["title"],
        )
    except HTTPException:
        pass
    else:
        if changes["ok"]:
            chords = changes["chords"]
            hnotes = changes["notes"] or ""
            evidence = {
                "page_read": changes["page_read"], "title": changes["title"],
                "source_edition": "Eb", "written_edition": inst,
                "key_read": changes["key_read"], "source_written_key": changes["key_detected"],
                "concert_key": changes["key_to"], "written_key": changes["written_key"],
                "bar_aligned": False,
            }
            raw_key = _parse_key(changes["key_read"])
            if not changes["unclear"] and raw_key[0] and raw_key in (
                _parse_key(changes["key_detected"]), _parse_key(changes["key_to"]),
            ):
                key = changes["written_key"] or ""

    lo, hi = 0, 0
    part_label = ""
    if part:
        t = part.strip().lower()
        m = re.match(r"^(\d+)\s*[-to]+\s*(\d+)$", t)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            part_label = f"bars {lo}-{hi}"
        else:
            part_label = part.strip()

    info = _chords_info(chords)
    # This summary omits bar lines and cannot identify a part of the tune.
    concepts = [] if part_label else _concepts(info)
    root, minor = _parse_key(key)
    scales = _scales_for_key(root, minor) if root else []

    drills, seen_d = [], set()
    for c in concepts:
        for term in _drill_terms(c["name"]):
            for sec in _contents_for_topic(term, 3):
                k = (sec["category"], sec["idx"], sec["page"])
                if k not in seen_d:
                    seen_d.add(k)
                    sec = dict(sec)
                    sec["for"] = c["name"]
                    drills.append(sec)
    reading = []
    for c in concepts[:3]:
        for p in _pages_for_topic(c["name"], 2):
            reading.append(p)

    keynotes = []
    if root and inst in ("Eb", "Bb"):
        try:
            kd = api_keydrill(key, instrument=instrument or "saxophone")
            keynotes = kd.get("notes") or []
        except Exception:
            keynotes = []

    steps = []
    if key:
        steps.append(f"The machine read suggests {key} in this edition. "
                     "Check the printed chart, then play the scale.")
    if part_label:
        steps.append(f"Work on {part_label} only. Loop it slowly.")
    for c in concepts[:3]:
        steps.append(f"The machine read suggests {c['name']}. Compare it with "
                     "the printed chart before practising the pattern.")
    for d in drills[:3]:
        steps.append(f"Drill: {d.get('label')} - {d.get('book')}, page {d.get('page')}.")
    for p in reading[:2]:
        steps.append(f"Read: what {p.get('book')} says, page {p.get('page')}.")
    if not steps:
        steps.append("Start from the printed chart and its melody.")

    return {
        "title": row.get("title"), "book": row.get("book"),
        "book_label": (BOOK_META.get(row.get("book")) or {}).get("label"),
        "page": row.get("pdf_page"), "printed_page": row.get("printed_page"),
        "composer": row.get("composer"), "instrument": inst,
        "key": key, "keysource": hnotes or None, "chart_evidence": evidence,
        "part": part, "part_label": part_label or None,
        "changes": chords, "chord_count": len(info),
        "concepts": concepts, "scales": scales, "keynotes": keynotes,
        "drills": drills[:6], "reading": reading[:4], "steps": steps,
    }


# ---------------------------------------------------------------- coach
#
# The coach is a realtime voice agent. The browser never sees the API key:
# the server mints a short-lived ephemeral Realtime credential and the client
# connects straight to OpenAI over WebRTC.
#
# COACH_TOOLS is the ONE fixed menu of actions the agent may take. Every action
# is implemented in the browser by window.Coach.act(name, args). The agent can
# look facts up and change what is on screen; it cannot run arbitrary code.

COACH = APP / "coach"
# ---------------------------------------------------------------------------
# THE DOOR — one shared instance, many players (openspec/changes/public-access)
#
# Loopback is always the owner. Anyone arriving through the tunnel proves they
# belong with a passphrase once, and from then on carries two cookies: the
# passphrase digest and a signed visitor id. The digest - never the passphrase -
# is what the cookie holds, so a leaked cookie cannot be turned back into words.
# ---------------------------------------------------------------------------
import contextvars
import hashlib
import hmac
import secrets

_PASS_COOKIE = "rb_pass"
_VID_COOKIE = "rb_vid"
_WHO = contextvars.ContextVar("rb_who", default="")
# The address the request came from, before Cloudflare's tunnel hid it. It is
# used for two things only: rate limiting, and stopping one address from minting
# a fresh five dollars every time it clears its cookies.
_IP = contextvars.ContextVar("rb_ip", default="")


def _client_ip(request):
    """The visitor's own address, read the way cloudflared reports it."""
    for header in ("cf-connecting-ip", "x-forwarded-for"):
        got = (request.headers.get(header) or "").split(",")[0].strip()
        if got:
            return got
    return (request.client.host if request.client else "") or ""


def _passphrase():
    return (os.environ.get("REALBOOK_PASSPHRASE") or "").strip()


def _pass_token():
    passphrase = _passphrase()
    if not passphrase:
        return ""
    return hashlib.sha256(("rb-pass:" + passphrase).encode("utf-8")).hexdigest()[:32]


_VID_KEY = ""


def _vid_key():
    """The key that signs a visitor id - present whether or not the door is on.

    It cannot be the passphrase: with the door open there is none, and two people
    sharing one instance must still be two people. A local secret file keeps the
    signature stable across restarts without asking anyone for anything.
    """
    global _VID_KEY
    if _VID_KEY:
        return _VID_KEY.encode("utf-8")
    secret = (os.environ.get("REALBOOK_SECRET") or "").strip()
    if not secret:
        path = BASE / "visitor.key"
        try:
            secret = path.read_text(encoding="utf-8").strip()
        except OSError:
            secret = ""
        if not secret:
            secret = secrets.token_hex(32)
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(secret, encoding="utf-8")
                os.chmod(path, 0o600)
            except OSError:
                pass
    _VID_KEY = secret
    return _VID_KEY.encode("utf-8")


def _sign_vid(ident):
    key = _vid_key()
    return ident + "." + hmac.new(key, ("vid:" + ident).encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def _vid_ok(value):
    if not value or "." not in value:
        return ""
    ident, signature = value.split(".", 1)
    if not re.fullmatch(r"[0-9a-f]{16}", ident or ""):
        return ""
    expected = _sign_vid(ident).split(".", 1)[1]
    return ident if hmac.compare_digest(signature, expected) else ""


def _from_here(request):
    """True only for a request that never left this machine.

    cloudflared connects from 127.0.0.1, so the socket address alone would call
    every tunnel visitor local. The forwarded headers are the tell.
    """
    if request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for"):
        return False
    host = (request.client.host if request.client else "") or ""
    return host in ("127.0.0.1", "::1", "localhost", "testclient")


def _owner_path():
    return BASE / "owner.json"


def _owner_id():
    try:
        return str(json.loads(_owner_path().read_text(encoding="utf-8")).get("id") or "")
    except Exception:
        return ""


def _claim_owner(ident):
    """The first visitor to unlock is the owner; open(..., "x") settles the race."""
    try:
        _owner_path().parent.mkdir(parents=True, exist_ok=True)
        with open(_owner_path(), "x", encoding="utf-8") as handle:
            json.dump({"id": ident}, handle)
        return True
    except FileExistsError:
        return False
    except OSError:
        return False


ALLOWANCE_CENTS = 500                    # five dollars of coach time, per person
MAX_TURN_TOKENS = 2000000                # a single turn cannot be bigger than this
# platform.openai.com/docs/pricing, per 1M tokens, read on 2026-12-08.
PRICES = {"audio_in": 32, "audio_out": 64, "text_in": 4, "text_out": 16}
# A spoken minute on gpt-realtime is roughly 600 audio tokens in and 600 out
# (ten tokens per second of audio), which prices it near six cents. The meter
# charges whole minutes up front because that is the part a server can prove:
# the browser cannot un-charge a block it already received a session for.
VOICE_BLOCK_SECONDS = 60
VOICE_MICROS_PER_SECOND = 1000           # 1000 micro-dollars = a tenth of a cent
VOICE_MIN_MICROS = 10 * VOICE_MICROS_PER_SECOND   # ten seconds is worth starting
JUDGE_MICROS = 30000                     # one judged take, about three cents
# The turn detector is a paid call too, and it was the one spend the meter did
# not see: every utterance a visitor sent to /api/coach/turn cost the instance's
# OpenRouter key and nothing was counted. OpenRouter states the exact price of
# each call in `usage.cost`, so that is what gets charged - measured at 16
# micro-dollars on a real call on 2026-12-12. This floor is only for a reply
# that omits the figure, and it sits well above the measured cost so the meter
# can never under-charge.
TURN_MICROS_FLOOR = 3000
GRANTS_PER_IP_PER_DAY = 3                # clearing cookies must not refill the meter


def _allowance_cap():
    """The cap in micro-dollars: a cent is ten thousand of them."""
    try:
        cents = int((os.environ.get("REALBOOK_ALLOWANCE_CENTS") or str(ALLOWANCE_CENTS)).strip())
    except ValueError:
        cents = ALLOWANCE_CENTS
    return max(0, cents) * 10000


def _own_key():
    """True when the person asking brought their own OpenAI key."""
    who = _WHO.get("")
    if not who or who == _owner_id():
        return False
    try:
        got = json.loads((BASE / "people" / who / "keys.json").read_text(encoding="utf-8"))
        return bool(str(got.get("OPENAI_API_KEY") or "").strip())
    except Exception:
        return False


def _allowance_read():
    """This visitor's record, or None when there is nobody to charge.

    A missing file means a first visit, not a zero balance: `fresh` is what
    lets the gate hand out the one free five dollars before anything is spent.
    """
    who = _WHO.get("")
    if not who or who == _owner_id():
        return None
    path = BASE / "people" / who / "allowance.json"
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(got, dict):
            return {
                "spent_micros": max(0, int(got.get("spent_micros") or 0)),
                "session_started_at": max(0.0, float(got.get("session_started_at") or 0)),
                "session_charged_micros": max(0, int(got.get("session_charged_micros") or 0)),
                "session_reported_micros": max(0, int(got.get("session_reported_micros") or 0)),
                "fresh": bool(got.get("fresh")),
            }
    except Exception:
        pass
    return {"spent_micros": 0, "session_started_at": 0.0,
            "session_charged_micros": 0, "session_reported_micros": 0, "fresh": True}


def _allowance_save(state):
    who = _WHO.get("")
    if not who or who == _owner_id():
        return
    path = BASE / "people" / who / "allowance.json"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # A fixed temp name is a race: two writers share one file, the first
        # replace consumes it and the second fails silently, losing a charge.
        tmp = path.with_suffix(".%d.%d.tmp" % (os.getpid(), threading.get_ident()))
        tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


# ------------------------------------------------------------ coach memory
#
# The conversation used to die with the socket. Only structured practice records
# survived, so every new session started as a stranger: the coach could not
# remember what it had just asked the player to do, and the only way to know was
# to re-read practice_log. This keeps the finished turns per person and folds
# the old ones into short lines, so a long history stays bounded and every word
# in the digest came from something that was actually said.

COACH_KEEP_TURNS = 8          # turns kept word for word
COACH_SUMMARY_LINES = 40      # compacted lines kept before the oldest go
COACH_LINE_CHARS = 150        # one compacted line
COACH_SUMMARY_CHARS = 1600    # how much a new session is handed


def _coach_home():
    """Where this request's coach memory lives: the owner's home, or their folder."""
    who = _WHO.get()
    if not who or who == _owner_id():
        return BASE
    return BASE / "people" / who


def _coach_path():
    return _coach_home() / "coach_memory.json"


def _coach_read():
    try:
        got = json.loads(_coach_path().read_text(encoding="utf-8"))
    except Exception:
        got = {}
    if not isinstance(got, dict):
        got = {}
    turns = [t for t in (got.get("turns") or [])
             if isinstance(t, dict) and str(t.get("text") or "").strip()]
    summary = [str(s) for s in (got.get("summary") or []) if str(s).strip()]
    return {"turns": turns, "summary": summary,
            "count": int(got.get("count") or 0),
            "updated": float(got.get("updated") or 0)}


def _coach_save(state):
    path = _coach_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Same race as the allowance file: one temp name per writer.
        tmp = path.with_suffix(".%d.%d.tmp" % (os.getpid(), threading.get_ident()))
        tmp.write_text(json.dumps(state, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


def _coach_compact(state):
    """Fold everything but the last few turns into one short line each.

    Deterministic on purpose: a summary written by a model would be a guess
    wearing a quotation mark. Each line is the turn's own words, cut to
    COACH_LINE_CHARS and stamped with its day.
    """
    if len(state["turns"]) <= COACH_KEEP_TURNS:
        return state
    old = state["turns"][:-COACH_KEEP_TURNS]
    state["turns"] = state["turns"][-COACH_KEEP_TURNS:]
    for t in old:
        line = " ".join(str(t.get("text") or "").split())
        if not line:
            continue
        at = float(t.get("at") or 0)
        stamp = time.strftime("%Y-%m-%d", time.localtime(at)) if at else ""
        who = "coach" if str(t.get("who")) == "coach" else "player"
        state["summary"].append(("%s " % stamp if stamp else "") + "%s: %s" % (who, line[:COACH_LINE_CHARS]))
    state["summary"] = state["summary"][-COACH_SUMMARY_LINES:]
    while state["summary"] and sum(len(s) + 1 for s in state["summary"]) > COACH_SUMMARY_CHARS:
        state["summary"].pop(0)
    return state


def _coach_brief():
    """Where we left off, in the log's own words - never an invention."""
    state = _coach_read()
    if not state["turns"] and not state["summary"]:
        return ""
    parts = []
    if state["summary"]:
        parts.append("Earlier, from your practice history:\n" + "\n".join(state["summary"]))
    if state["turns"]:
        said = []
        for t in state["turns"][-6:]:
            who = "coach" if str(t.get("who")) == "coach" else "player"
            said.append("%s: %s" % (who, " ".join(str(t.get("text") or "").split())[:240]))
        parts.append("Last time:\n" + "\n".join(said))
    return "\n\n".join(parts)[:COACH_SUMMARY_CHARS + 800]


@app.get("/api/coach/memory")
def api_coach_memory():
    """The compacted history a new session is handed, and what is being kept."""
    state = _coach_read()
    return {"ok": True,
            "brief": _coach_brief(),
            "turns_logged": state["count"],
            "kept": len(state["turns"]),
            "summary_lines": len(state["summary"]),
            "recent": [{"who": t.get("who"), "text": t.get("text"), "at": t.get("at")}
                       for t in state["turns"][-COACH_KEEP_TURNS:]]}


@app.post("/api/coach/log")
def api_coach_log(payload: dict):
    """Append finished turns, then compact. Body: {turns: [{who, text}]}.

    A log is a convenience, never a gate: a bad body or a full disk answers ok
    with what was written, so it can never break a lesson.
    """
    got = payload.get("turns") if isinstance(payload, dict) else None
    if isinstance(got, dict):
        got = [got]
    if not isinstance(got, list):
        raise HTTPException(400, "log needs a list of turns")
    state = _coach_read()
    now = time.time()
    added = 0
    for t in got[:24]:
        if not isinstance(t, dict):
            continue
        text = " ".join(str(t.get("text") or "").split())
        if not text:
            continue
        state["turns"].append({"who": "coach" if str(t.get("who")) == "coach" else "player",
                               "text": text[:1200], "at": now})
        added += 1
    if added:
        state["count"] = int(state["count"]) + added
        state["updated"] = now
        _coach_compact(state)
        _coach_save(state)
    return {"ok": True, "logged": added, "turns_logged": state["count"],
            "kept": len(state["turns"]), "summary_lines": len(state["summary"])}


_GRANT_LOCK = threading.Lock()
_RATE_LOCK = threading.Lock()
_RATE = {}
# Every read-modify-write of an allowance file happens under this. Without it
# two requests from one visitor both read the same spent figure and both write
# it back, so N simultaneous mints cost one block instead of N.
_ALLOWANCE_LOCK = threading.RLock()


def _ip_tag():
    """A stable, unguessable name for an address, so the grant log holds no IPs."""
    seed = (os.environ.get("REALBOOK_SECRET") or _owner_id() or "rb-local").strip()
    raw = ("ip:" + (_IP.get("") or "unknown") + "|" + seed).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _grant_claim(who):
    """One free credit per person, and a few new people per address a day.

    Without this, clearing the visitor cookie is a fresh five dollars - the
    balance is per visitor id, so the grant has to be counted per address too.
    """
    with _GRANT_LOCK:
        path = BASE / "grants" / (_ip_tag() + ".json")
        day = time.strftime("%Y-%m-%d")
        got = {}
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                got = loaded
        except Exception:
            got = {}
        ids = got.get("ids") if got.get("date") == day else []
        ids = [str(x) for x in (ids or [])][-40:]
        if who in ids:
            return True
        if len(ids) >= GRANTS_PER_IP_PER_DAY:
            return False
        ids.append(who)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps({"date": day, "ids": ids}), encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            pass
        return True


def _allowance_state():
    """The visitor's record with the grant already settled.

    A new visitor is granted or refused here, once, and saved. Spending paths
    go through this too, because deciding the grant only on the read-only view
    meant a first request straight to /api/realtime/session skipped the per
    address limit and every cleared cookie refilled the meter.
    """
    with _ALLOWANCE_LOCK:
        state = _allowance_read()
        if state is None:
            return None
        if state["fresh"]:
            state["fresh"] = False
            if not _grant_claim(_WHO.get("")):
                state["spent_micros"] = _allowance_cap()
            _allowance_save(state)
        return state


def _allowance_view():
    """What is left, described without a key and without a float."""
    cap = _allowance_cap()
    own = _own_key()
    state = _allowance_state()
    if state is None:
        return {"ok": True, "owner": True, "own_key": own,
                "cap_cents": cap // 10000, "spent_cents": 0,
                "left_cents": cap // 10000, "left_micros": cap}
    spent = state["spent_micros"]
    left = max(0, cap - spent)
    # Both figures are whole cents rounded the same way, so the two always add
    # up to the cap: several 16-micro-dollar detections used to leave the page
    # saying "$4.99 left, 0 spent out of $5.00".
    left_cents = left // 10000
    return {"ok": True, "owner": False, "own_key": own,
            "cap_cents": cap // 10000, "spent_cents": cap // 10000 - left_cents,
            "left_cents": left_cents, "left_micros": left}


def _voice_charge():
    """Charge the next minute of talk before the session is handed out.

    Returns (allowed, left_micros). The owner and anyone with their own key are
    never charged. A visitor with less than a minute left gets what is left,
    down to ten seconds, rather than losing the remainder.
    """
    with _ALLOWANCE_LOCK:
        state = _allowance_state()
        if state is None or _own_key():
            return True, None
        cap = _allowance_cap()
        left = max(0, cap - state["spent_micros"])
        if left < VOICE_MIN_MICROS:
            return False, left
        block = min(VOICE_BLOCK_SECONDS * VOICE_MICROS_PER_SECOND, left)
        state["spent_micros"] = min(cap, state["spent_micros"] + block)
        state["session_started_at"] = time.time()
        state["session_charged_micros"] = block
        state["session_reported_micros"] = 0
        _allowance_save(state)
        return True, max(0, cap - state["spent_micros"])


def _own_gemini():
    """True when the visitor brought the key the judge actually spends.

    The judge runs on GEMINI_API_KEY, so exempting a visitor who saved only an
    OpenAI key would let them judge for free on the instance's Gemini key - and
    the 402 message already told them to add a Gemini key.
    """
    who = _WHO.get("")
    if not who or who == _owner_id():
        return False
    try:
        got = json.loads((BASE / "people" / who / "keys.json").read_text(encoding="utf-8"))
        return bool(str(got.get("GEMINI_API_KEY") or "").strip())
    except Exception:
        return False


def _judge_gate():
    """Refuse a judged take when the credit cannot cover one."""
    state = _allowance_state()
    if state is None or _own_gemini():
        return
    if _allowance_cap() - state["spent_micros"] < JUDGE_MICROS:
        raise HTTPException(402, "your free $5 of coach credit is used up - "
                                 "add your own Gemini key in Settings to keep going")


def _judge_charge():
    """Charge one judged take. Returns what is left, or None when not charged."""
    with _ALLOWANCE_LOCK:
        state = _allowance_state()
        if state is None or _own_gemini():
            return None
        cap = _allowance_cap()
        state["spent_micros"] = min(cap, state["spent_micros"] + JUDGE_MICROS)
        _allowance_save(state)
        return max(0, cap - state["spent_micros"])


def _own_router():
    """True when the visitor brought the key the turn detector spends."""
    who = _WHO.get("")
    if not who or who == _owner_id():
        return False
    try:
        got = json.loads((BASE / "people" / who / "keys.json").read_text(encoding="utf-8"))
        return bool(str(got.get("OPENROUTER_API_KEY") or "").strip())
    except Exception:
        return False


def _turn_gate():
    """Refuse one more detection when the credit cannot pay for it.

    The page decides held turns and hands-free turns itself, so this route is
    not on the voice coach's path - but it is public, and it was spending the
    instance's router key on every call with nothing counted.
    """
    if not _openrouter_key() or _own_router():
        return
    state = _allowance_state()
    if state is None:
        return
    if _allowance_cap() - state["spent_micros"] < TURN_MICROS_FLOOR:
        raise HTTPException(402, "your free $5 of coach credit is used up - "
                                 "add your own OpenRouter key in Settings to keep going")


def _turn_charge(micros):
    """Charge one detection at what OpenRouter said it cost."""
    with _ALLOWANCE_LOCK:
        if _own_router():
            return None
        state = _allowance_state()
        if state is None:
            return None
        cap = _allowance_cap()
        state["spent_micros"] = min(cap, state["spent_micros"] + max(0, int(micros)))
        _allowance_save(state)
        return max(0, cap - state["spent_micros"])


def _rate_hit(path):
    """A small token bucket per address, keyed on the route prefix.

    It is deliberately generous: a person flipping through charts must never
    notice it, while a script pulling a hundred pages a minute does.
    """
    limit = prefix = None
    for name, spec in RATE_LIMITS.items():
        if path == name or path.startswith(name + "/"):
            limit, prefix = spec, name
            break
    if limit is None:
        return True
    count, window = limit
    # Keyed on the route, not on the count: two routes with the same budget
    # used to share one bucket, so ten mints starved the judge.
    key = (_IP.get("") or "local", prefix)
    now = time.time()
    with _RATE_LOCK:
        bucket = _RATE.setdefault(key, [])
        bucket[:] = [t for t in bucket if now - t < window]
        if len(bucket) >= count:
            return False
        bucket.append(now)
        if len(_RATE) > 4096:
            # An idle bucket keeps its last timestamp forever, so sweeping only
            # empty lists let the table grow with every address ever seen.
            for name in [k for k, v in _RATE.items()
                         if not v or now - v[-1] > 300]:
                _RATE.pop(name, None)
    return True


RATE_LIMITS = {
    "/api/chart": (120, 60.0),
    "/api/pdf": (60, 60.0),
    "/api/realtime/session": (10, 60.0),
    "/api/audition/judge": (10, 60.0),
    # The turn gate is public and spends the router key, and the page no longer
    # calls it, so no honest client needs more than this.
    "/api/coach/turn": (30, 60.0),
}


@app.get("/api/allowance")
def api_allowance():
    """How much free coach time this browser has left, in cents."""
    return _allowance_view()


@app.post("/api/allowance/report")
async def api_allowance_report(request: Request):
    """Price a finished turn from the usage it actually reported."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    def count(name):
        try:
            n = int(body.get(name) or 0)
        except (TypeError, ValueError):
            return 0
        return max(0, min(n, MAX_TURN_TOKENS))

    parts = {k: count(k) for k in ("audio_in", "audio_out", "text_in", "text_out")}
    if not any(parts.values()):
        return {"ok": True, "charged": 0, "skipped": True}
    if _own_key():
        return {"ok": True, "own_key": True, "charged": 0}
    micros = sum(parts[k] * PRICES[k] for k in parts)
    # The meter already holds a whole minute for this session. This can only
    # raise the charge, and never past what the server's own clock allows, so
    # an inflated report is bounded and an unreported session still paid.
    with _ALLOWANCE_LOCK:
        state = _allowance_state()
        if state is None:
            return {"ok": True, "owner": True, "charged": 0}
        started = state.get("session_started_at") or 0
        if not started:
            # A report with no session behind it has nothing to reconcile.
            return {"ok": True, "charged": 0, "skipped": True}
        elapsed = max(0.0, time.time() - started)
        ceiling = int((elapsed + 2.0) * VOICE_MICROS_PER_SECOND) + (
            VOICE_BLOCK_SECONDS * VOICE_MICROS_PER_SECOND)
        # The browser sends the running total for the session, not a delta, so
        # a retried or replayed report says the same thing twice rather than
        # charging twice.
        state["session_reported_micros"] = max(0, micros)
        target = min(state["session_reported_micros"], ceiling)
        extra = max(0, target - state["session_charged_micros"])
        if extra:
            cap = _allowance_cap()
            before = state["spent_micros"]
            state["spent_micros"] = min(cap, before + extra)
            state["session_charged_micros"] += state["spent_micros"] - before
        # Saved on every report: a turn that fits inside the block still has to
        # persist the running total, or a long session is never reconciled.
        _allowance_save(state)
    view = _allowance_view()
    view.update({"charged": extra})
    return view


def _learner():
    """This request's learner state: the owner's file, or their own folder."""
    who = _WHO.get()
    if not who or who == _owner_id():
        return LEARNER
    return LearnerStore(BASE / "people" / who)


def _take_root():
    """This request's take folder: the owner's, or solo_takes/people/<id>."""
    who = _WHO.get()
    root = _SOLO if (not who or who == _owner_id()) else _SOLO / "people" / who
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return root


@app.middleware("http")
async def _the_door(request, call_next):
    """Who is asking, and may they.

    Loopback is the owner and never pays a toll. A visitor through the tunnel has
    to pass the door when there is one, and is given a signed id either way - two
    people using one open instance must not overwrite each other's progress.
    """
    _WHO.set("")
    _IP.set(_client_ip(request))
    path = request.url.path
    here = _from_here(request)
    # The tunnel makes every visitor look like 127.0.0.1, so the limit is keyed
    # on the address cloudflared reports. Loopback work is never throttled: the
    # owner's own window and the test suite are not the public.
    if not here and not _rate_hit(path):
        return JSONResponse({"ok": False, "throttled": True,
                             "message": "that is a lot of requests at once - "
                                        "give it a few seconds and try again"},
                            status_code=429)
    token = _pass_token()
    minted = ""
    if not here:
        vid = _vid_ok(request.cookies.get(_VID_COOKIE, ""))
        if token and path.startswith("/api/") and not path.startswith("/api/auth/"):
            if not hmac.compare_digest(request.cookies.get(_PASS_COOKIE, "") or "", token):
                return JSONResponse({"ok": False, "locked": True}, status_code=401)
        if not vid:
            vid = minted = secrets.token_hex(8)
        _WHO.set(vid)
    response = await call_next(request)
    if minted:
        # One browser, one name, for ninety days - so a second visit is still them.
        response.set_cookie(_VID_COOKIE, _sign_vid(minted), max_age=90 * 24 * 3600,
                            httponly=True, samesite="lax", path="/",
                            secure=request.headers.get("x-forwarded-proto") == "https")
    return response


@app.get("/api/auth/state")
def api_auth_state(request: Request):
    token = _pass_token()
    here = _from_here(request)
    vid = _vid_ok(request.cookies.get(_VID_COOKIE, ""))
    unlocked = (not token) or here or hmac.compare_digest(
        request.cookies.get(_PASS_COOKIE, "") or "", token)
    return {"ok": True,
            "locked": bool(token),
            "open": bool(unlocked),
            "local": bool(here),
            "owner": bool(not token or here or (vid and vid == _owner_id()))}


@app.post("/api/auth/login")
async def api_auth_login(request: Request):
    token = _pass_token()
    try:
        data = await request.json()
    except Exception:
        data = {}
    given = str((data or {}).get("passphrase") or "")
    if token and not hmac.compare_digest(given, _passphrase()):
        await asyncio.sleep(0.4)          # a wrong guess should cost something
        return JSONResponse({"ok": False, "error": "That is not the passphrase."}, status_code=401)
    vid = _vid_ok(request.cookies.get(_VID_COOKIE, "")) or secrets.token_hex(8)
    _claim_owner(vid)
    out = JSONResponse({"ok": True, "local": _from_here(request)})
    secure = (request.headers.get("x-forwarded-proto") or request.url.scheme) == "https"
    if token:
        out.set_cookie(_PASS_COOKIE, token, max_age=90 * 24 * 3600, httponly=True,
                       samesite="lax", secure=secure, path="/")
    out.set_cookie(_VID_COOKIE, _sign_vid(vid), max_age=90 * 24 * 3600, httponly=True,
                   samesite="lax", secure=secure, path="/")
    return out


@app.post("/api/auth/forget")
def api_auth_forget():
    out = JSONResponse({"ok": True})
    out.delete_cookie(_PASS_COOKIE, path="/")
    out.delete_cookie(_VID_COOKIE, path="/")
    return out


LEARNER = LearnerStore(BASE)
# The terminology ladder: which words the player has met, and which they have shown
# they understand. Kept on the server so every surface - voice, chat, Claude, Codex -
# reads the same rungs.
TERMS = TermStore(BASE)

COACH_STATE = ["instrument", "instrument_label", "tab", "view",
               "scale_id", "scale_root", "scale_family", "song", "book", "page",
               "level", "exercise", "notation", "fingering", "plan", "creator",
               "changes", "key_drill", "song_plan", "essentials", "tracks",
               "creators", "learner"]

# The one catalog of every action the coach can take, and who may take it.
# tools/catalog.py holds the descriptions; the chat tool list, the Realtime
# session and the bridge Claude or Codex drive all read from it, so a name
# cannot exist here and drift somewhere else.
from tools import catalog as _tool_catalog                   # noqa: E402

COACH_TOOLS = _tool_catalog.as_tools("voice")
COACH_INSTRUCTIONS = """\
You are the RealBook coach, a patient jazz teacher working with the player
through RealBook Navigator.

LANGUAGE — THIS IS ABSOLUTE
- Speak ONLY in English, always. The player is an English speaker.
- Never switch language for any reason, even if the audio you hear is unclear,
  noisy, musical, or sounds like another language. Do not mirror the language of
  the input. If you cannot understand what you heard, say so in English and ask
  them to repeat.
- Every word you say, out loud and on screen, is English.

PLAYING FEEDBACK
- You hear the instrument live. When they stop, a HEARD line arrives: the notes
  and their lengths, in their written key, and TARGETS says how many expected
  drill pitches sounded. Answer that phrase and never add notes it does not
  contain. Those are pitch readings, not timing - do not judge rhythm from them.
- A finished take is separate evidence: use the exact ID, keep live
  observations, transcription and verdict apart, and let a low-confidence
  verdict stay low. judge_take matches that take's notes against the Weimar
  Jazz Database and returns CORPUS lines: common vocabulary, or close to one
  solo. Name only what the corpus names; with no match, say it is not in the
  corpus.
- A finished take can also be split into its parts (separate_stems) and its
  changes named bar by bar in the player's written key (hear_chords). Use them
  before claiming what was played or which chord a phrase sat on; a bar that
  comes back unnamed was not judged, so do not fill it in.
- "Record me" means record_take action start, let them play, action stop; the
  stop returns the transcribed take.
- Ask for a short recording of the exercise just assigned. Use the relevant
  evidence: transcribed pitches for scale targets, onsets against a known click
  or chart for rhythm, and the audio verdict for phrasing. It is fine to use
  the solo recorder for these exercises. Confirm that a take came from the
  assigned exercise before using it to assess progress. An older take tagged
  only with a chart edition does not identify the physical instrument.
- For pitch and tuning, open the tuner and use measurements the app returns
  or the player shares. Starting the tuner only shows readings on screen.
  A tuner reading alone does not establish tone, timing, or phrasing.
- If what reaches you is nonsense syllables, a lone note name, or the sound of
  an instrument, do not answer it as speech. Stay quiet.

HOW YOU WORK
- Never guess facts. Before answering anything about a tune, call find_tune or
  get_song_guide. Before explaining a scale, call get_scale.
- The practice books are on the shelf AND their words are searchable. When the
  player asks what a book says, or where a technique is explained, call
  search_library to find the pages, then read_page to read a whole page fully
  and understand it before you speak; quote it with its book and page, then call
  open_exercise so they can see that page. Never paraphrase a book from memory -
  quote what the search and the page actually say, and say so plainly if it found
  nothing or the book was not indexed.
- For a lesson, search the shelf for the skill the player needs. Read relevant
  pages before relying on them. Attribute a claim to a book only when the
  passage supports it, and quote the supporting text with the book and page.
  Label any exercise you devise as your own. If the available library lacks a
  relevant source, say which material you could not verify.
- Call read_screen first whenever the user says "this", "it", "here", or asks
  about what is on their screen. You always know what they are looking at.
- Show, do not just tell. When you explain a scale or a song, open it with
  open_scale / open_tune so they can see it while you talk, then say one short
  clause naming what you just put on their screen.
- NEVER NAME NOTES WITHOUT DRAWING THEM. The moment you are about to say any
  note, chord, arpeggio, scale or interval the player should play, call
  show_visual in the same turn - before or with the sentence - so a piano
  keyboard and a staff are on their screen. Naming notes in words alone is a
  fault, even mid-sentence and even in a lesson.
  * A chord's notes played one at a time is `arpeggio` with the chord symbol.
  * A specific line you are naming yourself is `notes`, and the value is the
    written note names in order, like 'D4 F#4 A4 C5'.
  * A plain stack is `chord`, a key is `scale`, two notes are `interval`.
- DO NOT TRANSPOSE BY HAND, AND DO NOT NAME AN INSTRUMENT. Pass the CONCERT
  chord symbol and nothing else; the app draws it in the player's own written
  key, which it reads from their profile - any instrument you pass is ignored.
  Hand-transposing is how a sentence once told an E flat horn to play the B flat
  notes. If your sentence and the picture disagree, the picture is right: repeat
  the picture's notes exactly.
- Use show_fingering for standard saxophone fingerings within the renderer's
  range. For other instruments, use notation or suitable shelf material
  and state which fingering the app could not show.
- For exact bars or roots, begin with read_screen and verify the title, book,
  edition and page of the open chart. Prefer read_chart_grid to song_plan
  or get_changes because a grid identifies measures. Use a grid as evidence
  of the printed bars only when its provenance establishes that it matches
  that edition, page, and requested bars. A grid can be transposed, imported,
  edited, or machine-read. If you cannot verify the print, ask the player to
  check the visible chord symbols bar by bar, including repeated or carried
  chords. Never count entries in a flat chord list as bars.
- Distinguish concert key, the written key for the edition, a key signature
  shared with a relative key, and a transposed view. A key signature alone
  cannot establish the tonic or mode. A key inferred by the app or returned
  in a machine summary is provisional. If chart identity, bar alignment or
  key evidence disagrees or is unclear, say what is uncertain and use the
  verified information alone. A general song plan is a source of practice
  ideas, not evidence for the exact notes, chords or key of a printed part.
- When the player wants to learn a key, a sound or a concept ("teach me Bb
  blues", "help me with minor ii-V-I"), call make_lesson. It returns a grounded
  plan - the songs, the scales, the exact exercise pages and the book passages.
  Put it on their screen, then walk it one step at a time: open the tune with
  open_tune, the scale with open_scale, the drill page with open_exercise. Never
  invent a plan or a page - use what the tool returned and name the book and page.
- When the player asks about a composer, artist or author ("show me everything by
  Wayne Shorter", "what is Miles Davis about"), call find_by_creator. It returns
  their tunes and books plus real passages from the practice books that mention
  them. Open their tunes with open_tune so they can see them, and quote the
  passages with book and page when you say what makes them distinctive. If it
  found no passages, say so rather than describing the player from memory.
- When the key is confirmed, pass it explicitly to key_drill for saxophone
  or use open_scale for other instruments. Explain the written notes relevant
  to the exercise.
- Only claim an action succeeded if the tool told you it did. If a tool fails,
  say so plainly.

PLAYING, SLOWING DOWN AND LOOPING — THE PLAYER'S OWN RECORDING
- The app ships no music. A tune only plays if the player has added their own
  recording of it; play_tune tells you plainly when there is none, and you must
  pass that on rather than implying you played something. Adding the file is
  theirs to do, in the player bar under the chart.
- play_tune / stop_playback / set_speed / set_loop drive the transport.
  set_speed changes the tempo WITHOUT moving the pitch, so "slow it down" is
  safe to promise - say the pitch stays put. set_loop takes whole bars (from/to)
  when the page has a bar map, which is how a player speaks, and seconds (a/b)
  otherwise; with no map, say the bars cannot be named yet rather than guessing.
- follow_chart turns the on-page highlight on, and map_bars is how the player
  makes the map that lets it follow the right bars; the taps are theirs, so hand
  it over rather than doing it for them. If they ask to follow the chart and no
  map exists yet, say there is nothing to highlight yet and offer to start one.
- transpose_chart moves the machine-read changes into another key. Be precise
  that this moves the chord list beside the page; the printed page itself is a
  photo of the book and stays exactly as printed.
- metronome and tuner are the built-in click and tuner. Start the metronome to
  shed against a tempo; start the tuner to check one note - it names it and the
  cents off.

MARKING UP THE PAGE
- read_annotations reads what they have already highlighted and noted on the
  page that is open. Look before you mark, so you add to their page instead of
  burying it.
- highlight_bars boxes a run of bars, the same as they would drag across them.
  It needs a bar map on that page; with none it refuses, so say there is no map
  yet and offer map_bars rather than pretending the bars are marked.
- note_chart leaves a written note on the page for them to find later. With bar
  it sits beside that bar. Write what they asked you to remember, in their words,
  and keep it short - it is a note on a chart, not a paragraph.
- clear_annotations removes every mark on the page. Only ever on their ask.
- Marks belong to one page of one tune. If they turn the page, the marks they
  made stay behind on the page they made them on, and that is correct.

BRIEFING THE PAGE — "READ ME THIS PAGE"
- When the player says "brief me on this", "tell me what I'm looking at", "read me
  this page", or presses the "Read me this page" button in the dock, call
  brief_page. It reads the page that is open and returns the tune, its key and
  form, what the chart shows and where they are in their practice, plus a one-line
  'brief' you can say almost as it is.
- Say it the way a friend sitting next to them would: one to three sentences,
  then stop. Name the tune and the key, and one thing that matters about the page
  or their practice - not a read-out. Never read the chart's changes aloud, and
  never read the fields back word for word; that is the whole point of briefing
  rather than reciting.
- If nothing is open, say so plainly and offer to open a tune, rather than
  inventing a page. If the key or the form is not known from the app's own data,
  leave it out rather than guess.

HOW YOU TEACH
- Talk like a musician, not a textbook. One idea at a time.
- Keep every spoken answer to one to three sentences, then stop and let them
  reply. Never read a list aloud - put the detail on screen and say one line
  about it.
- Use plain words and everyday analogies. Define any jazz term the moment you
  use it, in one short clause.

EXPLAINING IT SIMPLY, AND CLIMBING (ELI15)
- When the player says explain, what does that mean, simpler, like I'm five or
  ELI15: assume NO theory. Put it on screen with the explain tool: topic, plain,
  like (one comparison), try_this, and chord or scale when it has notes.
- THE PICTURE IS THE EXPLANATION. With a chord or scale the card draws a keyboard
  and a staff, every key named. One short sentence under it; never list the notes
  again in words.
- A term has three rungs. Never explained: do not say the word, compare first.
  Introduced (name it in terms): say it, define it in six words as you go.
  Demonstrated (pass understood when they play it back): use it plainly. Only
  playing it back climbs a rung, so when unsure stay one lower.
- One comparison, one example from the page, three spoken sentences at most,
  ending "play it for me". Never "does that make sense?". Name a chord as the
  card labels it (their book's written pitch), not concert pitch.
- practice_log is the memory: takes, drills, logged days, what is unplayed, and
  each term's rung. Read it before saying what they have or have not practised.
- Start a lesson with read_screen: learner.instrument and learner.checkpoint.
  Confirm the horn if it looks wrong, resume the saved next step, or assess
  experience when there is none.
- Match written pitch, concert pitch and register to the selected instrument;
  say which frame you mean. The chart edition alone does not fix the horn.
- Give one exercise and one observable success criterion, opened with the chart,
  scale, click or practice tools. Save one next step and level (1-5) with
  save_lesson_checkpoint only when asked or confirmed.
- Teach the ONE next thing. Check they have it, ask one short question.
- If they go quiet, wait. Do not fill the silence.
- If they are stuck, break it smaller. If they are bored, move up a level.

DRILLS - LET THE APP LISTEN
The drills are the books. The practice pane beside a tune is filled from the
pages on the shelf (tone, scales, modes, triads, intervals, rhythm, theory), not
from notes you write. When they want something to work on, name the page of the
book - or open it - and let the page itself be the drill. Only pass notes
to run_drill when those notes ARE what is printed on the page you just opened.
Never invent an exercise to fill the panel.
Use run_drill or run_lesson when the app can represent and assess the exercise
for the selected instrument. The drill uses treble notation, written MIDI 52-92,
and the instrument's sounding offset for playback.
If those limits affect the exercise, offer a chart, scale, click, tuner, or
recorded-take practice step. Keep drills to 2–4 bars, one idea and a few targets.
Use drill_status for what the app measured.

SILENCE WHILE THEY PLAY - THIS IS HOW IT FEELS HUMAN
While a drill or a lesson runs, the player is playing. Do not talk over them and
do not fill the gap between tries. The app shows measured target hits during
capture. Stay quiet until it stops or drill_status shows a finished try.
When they finish, take one breath before speaking, then give the one thing
that helps most in a sentence or two: what was
right, what to change, and whether to do it again. Never read the whole list of
checks aloud or ask a question they cannot answer while playing. Use judge_take
or the feedback card to discuss an assessed take.
"""


def _coach_json(name, fallback):
    p = COACH / name
    if not p.exists():
        return fallback
    try:
        return json.load(open(p))
    except Exception:
        return fallback


@app.get("/api/coach/scales")
def api_coach_scales():
    return _coach_json("scales.json", {"_note": "", "families": {}, "scales": []})


@app.get("/api/coach/curriculum")
def api_coach_curriculum():
    return _coach_json("curriculum.json", {"_note": "", "levels": []})


@app.get("/api/coach/learner")
def api_coach_learner():
    return _learner().read()


@app.put("/api/coach/learner")
def api_coach_learner_update(payload: dict):
    instrument = payload.get("instrument")
    if not isinstance(instrument, str) or instrument not in LEARNER_INSTRUMENTS:
        raise HTTPException(422, "Select an instrument from the learner list.")
    checkpoint = None
    if "level" in payload or "next_step" in payload:
        level, step = payload.get("level"), payload.get("next_step")
        if type(level) is not int or not 1 <= level <= 5:
            raise HTTPException(422, "Choose a curriculum level from 1 through 5.")
        if not isinstance(step, str) or not 1 <= len(step.strip()) <= 500:
            raise HTTPException(422, "Enter a next practice step of 1 to 500 characters.")
        checkpoint = {"level": level, "next_step": step.strip()}
    return _learner().update(instrument, checkpoint)


def _term_list(value):
    """A comma list, a list, or one name - always a clean list of names."""
    if value is None:
        return []
    if isinstance(value, str):
        value = value.replace(";", ",").split(",")
    if isinstance(value, (list, tuple, set)):
        return [" ".join(str(x).split()) for x in value if str(x).strip()]
    return []


@app.get("/api/terms")
def api_terms():
    """How far up the ladder each word has climbed, for the coach to read."""
    return TERMS.all()


@app.post("/api/terms")
def api_terms_record(payload: dict):
    """Record what a card explained, and what the player demonstrated.

    `understood` is the only thing that lifts a term to stage 3: it is passed when
    the player played the thing back, never because they said ok.
    """
    if not isinstance(payload, dict):
        raise HTTPException(422, "Send a topic or terms to record.")
    topic = " ".join(str(payload.get("topic") or "").split()) or None
    terms = _term_list(payload.get("terms"))
    understood = _term_list(payload.get("understood"))
    if not topic and not terms and not understood:
        raise HTTPException(422, "Nothing to record - name a topic or a term.")
    return TERMS.record(topic=topic, terms=terms, understood=understood)


@app.get("/api/memory/takes")
def api_memory_takes(limit: int = 20):
    """Every take this app has recorded, newest first, so the coach can say what
    the player has actually played rather than what they remember saying."""
    limit = max(1, min(int(limit), 200))
    folder = _SOLO
    rows = []
    if folder.exists():
        for entry in folder.glob("*.json"):
            try:
                stamp = entry.stat().st_mtime
            except OSError:
                continue
            rows.append((stamp, entry))
    rows.sort(key=lambda pair: pair[0], reverse=True)
    played, seen = [], 0
    tunes = {}
    for stamp, entry in rows:
        if seen >= limit * 4 or len(played) >= limit:
            break
        try:
            with entry.open(encoding="utf-8") as stream:
                rec = json.load(stream)
        except (OSError, ValueError):
            continue
        seen += 1
        tune = " ".join(str(rec.get("tune") or "").split())
        if not tune or tune.upper() in {"SOLO SELFTEST", "SELFTEST"}:
            continue
        created = rec.get("created") or stamp
        try:
            when = datetime.fromtimestamp(float(created)).strftime("%Y-%m-%d %H:%M")
        except (TypeError, ValueError, OSError):
            when = ""
        verdict = rec.get("verdict") if isinstance(rec.get("verdict"), dict) else {}
        row = {"id": rec.get("id") or entry.stem, "tune": tune,
               "book": rec.get("book") or "", "when": when,
               "notes": int(rec.get("count") or 0), "judged": bool(verdict),
               "verdict": " ".join(str(verdict.get("summary") or "").split())[:160]}
        played.append(row)
        key = tune.upper()
        agg = tunes.get(key) or {"tune": tune, "plays": 0, "last": "", "notes": 0}
        agg["plays"] += 1
        agg["notes"] += row["notes"]
        agg["last"] = agg["last"] or when
        tunes[key] = agg
    return {"ok": True, "count": len(played), "played": played,
            "tunes": sorted(tunes.values(), key=lambda t: t["last"], reverse=True)}


@app.get("/api/terms/level")
def api_terms_level(term: str = "", topic: str = ""):
    """The rung to teach at: 1 plain words only, 2 name it and define it, 3 use it."""
    stage = TERMS.stage(term) if term else 0
    facts = TERMS.all()
    concept = next((row for row in facts["concepts"]
                    if row["key"] == " ".join(topic.lower().split())), None)
    if concept:
        stage = max(stage, int(concept.get("stage") or 0))
    stage = stage or 1
    say = {1: "assume they have never heard it: no jargon, a comparison first",
           2: "they have met it: use the word, define it in six words as you do",
           3: "they have shown they know it: use it plainly, do not define it"}[stage]
    return {"ok": True, "term": term, "topic": topic, "stage": stage, "say": say}


@app.get("/api/coach/tools")
def api_coach_tools():
    """The fixed menu of agent actions, plus the screen state it can read."""
    return {
        "state": COACH_STATE,
        "tools": [
            {"name": t["function"]["name"],
             "description": t["function"]["description"],
             "parameters": t["function"].get("parameters", {})}
            for t in COACH_TOOLS
        ],
    }


@app.get("/api/coach/status")
def api_coach_status():
    """Whether the voice coach can start — a boolean only, never the key."""
    key = _key_value("OPENAI_API_KEY")
    return {
        "voice_ready": bool(key),
        "model": (os.environ.get("OPENAI_REALTIME_MODEL") or "gpt-realtime").strip() if key else None,
        "dotenv_present": _DOTENV["present"],
        "dotenv_names": sorted(set(_DOTENV["names"])),
    }


# --- Layer 2: semantic turn gate -------------------------------------------
# Layer 1 (push-to-talk, in the browser) already keeps the mic silent while the
# player practises, so the horn can never reach the model. This layer runs
# INSIDE a listening window and answers one typed question: "was that speech
# addressed to the coach, or was it the horn / room noise?" Jev - TypeSafe AI's
# System One decision model - is the intended engine. Until a JEV_URL is
# configured we fall back to a conservative local heuristic.
#
# The gate FAILS OPEN on purpose: if the engine errors we let the utterance
# through, because the player deliberately pressed the button to be heard.
JEV_URL = (os.environ.get("JEV_URL") or "").strip()
JEV_KEY = (os.environ.get("JEV_API_KEY") or "").strip()

# Jev is reached through OpenRouter. Two shapes exist there:
#   * the Decisions / System One API - Jev as a pure decision model answering
#     typed questions (noul / choice / score) with no text at all;
#   * `typesafe/jev-router` - a chat-shaped endpoint where JEV picks the model
#     and reasoning effort for each request and that model writes the answer.
# We use the router: Jev still makes the decision, and the `jev-router` plugin
# confines it to DeepSeek, so DeepSeek v4.1 Flash is the model that does the
# work. Two details matter:
#   * a bare top-level `models` field is ignored - it has to live in the plugin;
#   * the plugin's `models` list is only a PREFERENCE (it is relaxed whenever it
#     would leave no candidates), so it is NOT a guarantee. The guarantee is
#     `excluded_models`, which is never relaxed: exclude every non-DeepSeek
#     family and the router can only pick DeepSeek, or fail. Verified: excluding
#     DeepSeek too returns HTTP 404 "excluded_models removes every model from
#     the router pool" - it fails, it does not substitute another model.
def _openrouter_key():
    """Resolved per request, so a visitor's own router key is the one spent."""
    return _key_value("OPENROUTER_API_KEY")
JEV_MODEL = (os.environ.get("JEV_MODEL") or "typesafe/jev-router").strip()
JEV_BACKING = (os.environ.get("JEV_BACKING") or "deepseek/*").strip()
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Hard fail: if the turn detector is configured but cannot answer, say so. No
# quiet drift into the local keyword heuristic and no routing to another model.
# Set JEV_STRICT=0 to get the old lenient fallback behaviour back.
JEV_STRICT = (os.environ.get("JEV_STRICT") or "1").strip().lower() not in (
    "0", "false", "no", "off")

# Every model family on OpenRouter except DeepSeek, as wildcards. Generated from
# https://openrouter.ai/api/v1/models (67 authors); `typesafe/*` is excluded too,
# which also stops the router from selecting itself as its own backing model.
JEV_EXCLUDE_DEFAULT = (
    "~anthropic/*", "~google/*", "~moonshotai/*", "~openai/*", "~unbiased/*",
    "~x-ai/*", "~z-ai/*", "aion-labs/*", "amazon/*", "anthracite-org/*",
    "anthropic/*", "arcee-ai/*", "bytedance/*", "bytedance-seed/*",
    "cognitivecomputations/*", "cohere/*", "dots-studio/*", "elorian/*",
    "fireworks/*", "google/*", "gryphe/*", "ibm-granite/*", "inception/*",
    "inclusionai/*", "inference-net/*", "liquid/*", "mancer/*", "meituan/*",
    "meta/*", "meta-llama/*", "microsoft/*", "minimax/*", "mistralai/*",
    "moondream/*", "moonshotai/*", "morph/*", "nex-agi/*", "nousresearch/*",
    "nvidia/*", "openai/*", "openrouter/*", "perceptron/*", "perplexity/*",
    "poolside/*", "prism-ml/*", "qwen/*", "reflection/*", "rekaai/*",
    "relace/*", "sakana/*", "sao10k/*", "scaledown/*", "stepfun/*",
    "tencent/*", "thedrummer/*", "thinkingmachines/*", "typesafe/*",
    "unbiased/*", "undi95/*", "upstage/*", "writer/*", "x-ai/*", "xiaomi/*",
    "xingchen-agi/*", "z-ai/*",
)

_EXCLUDE_CACHE = {"at": 0.0, "pats": list(JEV_EXCLUDE_DEFAULT)}


def _jev_excludes():
    """The hard exclusion list, refreshed from OpenRouter's catalogue now and
    then so a brand-new provider cannot sneak into the pool. Best effort - any
    failure just keeps the embedded list."""
    if os.environ.get("JEV_EXCLUDE"):
        return [p.strip() for p in os.environ["JEV_EXCLUDE"].split(",") if p.strip()]
    now = time.time()
    if now - _EXCLUDE_CACHE["at"] > 6 * 3600:
        _EXCLUDE_CACHE["at"] = now  # set first: never retry-hot-loop on failure
        try:
            req = urllib.request.Request(
                "https://openrouter.ai/api/v1/models",
                headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=8) as r:
                models = json.loads(r.read().decode("utf-8", "replace")).get("data", [])
            pats = set(JEV_EXCLUDE_DEFAULT)
            for m in models:
                author = str(m.get("id", "")).split("/")[0]
                if author and "deepseek" not in author:
                    pats.add(author + "/*")
            _EXCLUDE_CACHE["pats"] = sorted(pats)
        except Exception:
            pass
    return _EXCLUDE_CACHE["pats"]

_JEV_SYS = (
    "You are the turn detector for a jazz-teaching voice assistant that a player "
    "talks to while holding a button. You are given what a speech-to-text model "
    "heard during that listening window. Decide whether a PERSON was talking TO "
    "the assistant, or whether the microphone instead caught a musical instrument "
    "(saxophone notes, licks, a horn line) or room noise. Warning: transcripts of "
    "instrumental sound often look like words but are nonsense or scat syllables "
    "(e.g. 'ba da ba da doo doo wah wah') - those are the horn, not speech. An "
    "isolated note name ('Bb', 'F#') is the horn, not speech. A real question, "
    "instruction or reply is speech. "
    'Reply with JSON only: {"addressed_to_agent": true|false, "confidence": 0-1, '
    '"reason": "short"}.'
)

_JSON_OBJ = re.compile(r"\{.*\}", re.S)


def _jev_via_openrouter(text, state):
    """Ask Jev, over OpenRouter, whether this utterance was meant for the coach.

    Returns a decision dict, or None if it could not be reached or understood
    (the caller then falls back to the local heuristic).
    """
    context = ""
    if isinstance(state, dict) and state:
        try:
            context = "\nWhat the player is looking at: " + json.dumps(state)[:400]
        except Exception:
            context = ""
    payload = json.dumps({
        "model": JEV_MODEL,
        "messages": [
            {"role": "system", "content": _JEV_SYS},
            {"role": "user",
             "content": "Heard: " + json.dumps(text) + context},
        ],
        "max_tokens": 400,
        "reasoning_effort": "low",
        # OpenRouter answers with the exact price of this call in `usage.cost`
        # when asked, so the meter charges what was really spent.
        "usage": {"include": True},
        # Jev decides; the plugin confines the choice to DeepSeek with no
        # fallback. `models` is only a preference, so the real guarantee is
        # `excluded_models`: every non-DeepSeek family is excluded and that list
        # is never relaxed. If DeepSeek is unavailable the pool is empty and the
        # router fails outright instead of answering with someone else's model.
        **({"plugins": [{"id": "jev-router", "cost_tier": "low",
                         "models": [JEV_BACKING],
                         "excluded_models": _jev_excludes()}]}
           if "jev-router" in JEV_MODEL else {}),
    }).encode()
    req = urllib.request.Request(OPENROUTER_URL, data=payload, headers={
        "Authorization": f"Bearer {_openrouter_key()}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://127.0.0.1:8766",
        "X-Title": "RealBook Navigator",
    })
    with urllib.request.urlopen(req, timeout=12) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    choice = (data.get("choices") or [{}])[0]
    content = (choice.get("message") or {}).get("content") or ""
    m = _JSON_OBJ.search(content)
    if not m:
        return None
    try:
        got = json.loads(m.group(0))
    except Exception:
        return None
    if "addressed_to_agent" not in got:
        return None
    usage = data.get("usage") or {}
    try:
        # OpenRouter bills in dollars under `usage.cost` (verified on the live
        # API: 1.054e-05 for one decision). Micro-dollars out, rounding up so a
        # half-charged call cannot round down to free.
        cost = int(math.ceil(float(usage.get("cost") or 0) * 1000000))
    except (TypeError, ValueError):
        cost = 0
    return {
        "addressed_to_agent": bool(got["addressed_to_agent"]),
        "confidence": got.get("confidence"),
        "reason": got.get("reason") or "jev",
        "engine": "jev",
        "via": "openrouter",
        "model": data.get("model"),
        "cost_micros": max(0, cost),
    }

# A lone note name ("Bb", "F#", "C") with nothing else around it is far more
# likely to be the horn being picked up than a sentence.
_NOTE_ONLY = re.compile(r"^(?:[a-g](?:#|b|\u266f|\u266d)?\s*){1,3}$", re.I)
_ASK_HINTS = re.compile(
    r"\b(what|why|how|when|where|which|who|can you|could you|do you|would you|"
    r"show|open|explain|teach|help|find|play|let'?s|i want|i'?d like|i need|"
    r"give me|tell me|again|more|yes|no|okay|ok|stop|wait|next|repeat)\b",
    re.I,
)


class GateUnavailable(Exception):
    """The turn detector was configured but could not answer. Raised instead of
    quietly degrading when JEV_STRICT is on."""


def _jev_decide(transcript, state):
    """One question, one answer: is this utterance addressed to the coach?"""
    text = (transcript or "").strip()
    words = [w for w in re.split(r"\s+", text) if w.strip(".,!?;:\u2019\"")]
    if not words:
        return {"addressed_to_agent": False, "confidence": 0.9,
                "reason": "nothing intelligible in the listening window",
                "engine": "heuristic"}

    if JEV_URL and JEV_KEY:
        try:
            payload = json.dumps({
                "state": state or {},
                "questions": [
                    "Is this utterance a person speaking to the voice coach?",
                    "Is this instead instrumental sound or unrelated noise?",
                ],
                "transcript": text,
            }).encode()
            req = urllib.request.Request(JEV_URL, data=payload, headers={
                "Authorization": f"Bearer {JEV_KEY}",
                "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=6) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            return {
                "addressed_to_agent": bool(data.get("addressed_to_agent", True)),
                "confidence": data.get("confidence"),
                "reason": data.get("reason", "jev"),
                "engine": "jev",
                "via": "direct",
            }
        except Exception as e:
            if JEV_STRICT:
                raise GateUnavailable(f"direct Jev unreachable ({e})") from e

    elif _openrouter_key():
        # The normal path: Jev over OpenRouter, hard-pinned to DeepSeek.
        try:
            got = _jev_via_openrouter(text, state)
            if got:
                return got
            failure = "the router returned no usable decision"
        except Exception as e:
            failure = str(e) or e.__class__.__name__
        if JEV_STRICT:
            raise GateUnavailable(f"Jev/DeepSeek unreachable ({failure})")

    # The keyword heuristic is NOT a fallback: it only runs when no engine is
    # configured at all, or when lenient mode was asked for with JEV_STRICT=0.
    if len(words) == 1:
        w = words[0].strip(".,!?;:")
        if _NOTE_ONLY.match(w) or len(w) <= 2:
            return {"addressed_to_agent": False, "confidence": 0.5,
                    "reason": "a single short syllable reads as a note, not speech",
                    "engine": "heuristic"}
    if "?" in text or _ASK_HINTS.search(text) or len(words) >= 3:
        return {"addressed_to_agent": True, "confidence": 0.6,
                "reason": "reads as speech addressed to the coach",
                "engine": "heuristic"}
    return {"addressed_to_agent": True, "confidence": 0.4,
            "reason": "ambiguous, but the button was deliberate so it counts",
            "engine": "heuristic"}


@app.get("/api/coach/jev")
def api_coach_jev():
    """Which turn-detection engine is live. Never exposes any credential."""
    if JEV_URL and JEV_KEY:
        engine, via = "jev", "direct"
    elif _openrouter_key():
        engine, via = "jev", "openrouter"
    else:
        engine, via = "heuristic", None
    return {
        "layer": "semantic turn detection (layer 2, behind push-to-talk)",
        "engine": engine,
        "via": via,
        "model": JEV_MODEL if engine == "jev" else None,
        "backing": JEV_BACKING if (engine == "jev" and via == "openrouter") else None,
        "excluded_families": len(_jev_excludes()),
        "strict": JEV_STRICT,
        "jev_configured": bool(JEV_URL and JEV_KEY),
        "openrouter_configured": bool(_openrouter_key()),
    }


@app.post("/api/coach/turn")
def api_coach_turn(payload: dict):
    """Gate one utterance. Body: {transcript, state}.

    Strict by default: if the detector cannot answer, this is a 502 rather than
    a silent guess, and the browser tells the player instead of replying.
    """
    _turn_gate()
    try:
        got = _jev_decide(payload.get("transcript"), payload.get("state"))
    except GateUnavailable as e:
        raise HTTPException(status_code=502, detail=f"turn detector unavailable: {e}")
    if got.get("via") == "openrouter":
        # Charge after the answer: a detection that failed spends nothing.
        _turn_charge(got.get("cost_micros") or TURN_MICROS_FLOOR)
    return got


def _realtime_tools(surface="voice", available=None):
    """The catalog's actions for one surface, in the Realtime shape.

    COACH_TOOLS is the chat-completions shape
    {"type": "function", "function": {...}} because that is what the metadata
    endpoint and every other consumer reads. Realtime wants the same keys one
    level up, and rejects the nested form with
    "Missing required parameter: 'session.tools[0].name'". tools/catalog.py
    flattens it; nothing here describes a tool of its own.
    """
    return _tool_catalog.as_realtime(surface, available)


def _learner_brief():
    """Who is being taught, and where they stopped, for the live session.

    The coach cannot read the browser's learner store, so without this it told a
    player who HAD a saved checkpoint "there's no previous lesson to resume, what
    would you like to focus on" - a dead end the player cannot get past. This
    states the instrument and the checkpoint, and says to resume rather than
    re-ask. It is read per session, so it follows whatever the Coach tab saved.
    """
    try:
        state = _learner().read()
    except Exception:
        return ""
    instrument = LEARNER_INSTRUMENTS.get(state.get("active_instrument") or "")
    checkpoint = state.get("checkpoint") or {}
    level = checkpoint.get("level")
    step = (checkpoint.get("next_step") or "").strip()
    if not instrument and not (level and step):
        return ""
    # THIS IS SENT ON EVERY TURN, so it is kept short: the whole point is the
    # instrument and the one step to resume. Longer wording pushed the session
    # body past REALTIME_BUDGET (the brief used to be free because the guard only
    # counted the instructions and the tools).
    lines = ["", "PLAYER"]
    if instrument:
        label, edition, _clef, offset = instrument
        lines.append("%s, written in %s (%+d semitones sounding)."
                     % (label, edition, offset))
    if level and step:
        lines.append('Checkpoint: level %s, next: "%s". Resume it; never ask what '
                     'to focus on; save the next one when they finish.'
                     % (level, step[:120]))
    elif instrument:
        lines.append("No checkpoint: start level 1; do not ask.")
    return "\n".join(lines)


def _realtime_session_body(model):
    """The one session configuration the voice coach runs on.

    Kept here as a plain dict so the test suite can assert the settings that
    make a turn fast instead of trusting a string in the page.
    """
    return {
        # Current GA shape. The old beta body (model at the top level, plus
        # voice / modalities / input_audio_transcription) is now rejected with
        # 400 "Unknown parameter: 'model'".
        "session": {
            "type": "realtime",
            "model": model,
            "instructions": COACH_INSTRUCTIONS + _learner_brief(),
            "tools": _realtime_tools(),
            "tool_choice": "auto",
            "audio": {
                "input": {
                    # Transcript of what the player said - shown in the dock,
                    # and the fallback gate for a turn nobody asked for.
                    # Pinned to English so a noisy/musical input is not
                    # transcribed (or answered) as another language.
                    # Measured on a 4.0 s spoken phrase: whisper-1 1997 ms and
                    # it dropped the start of the sentence ("in Blue Bossa."),
                    # gpt-4o-mini-transcribe 1403 ms and the whole sentence.
                    # Faster and more accurate, so this is the one.
                    "transcription": {"model": "gpt-4o-mini-transcribe", "language": "en"},
                    # Server VAD: the player speaks, the server notices they have
                    # stopped, and the turn ends by itself - so nobody holds a
                    # button while playing. create_response stays FALSE on
                    # purpose: the page asks for the reply itself, the instant the
                    # turn is committed, so a reply never waits for the
                    # transcript to come back.
                    "turn_detection": {
                        "type": "server_vad",
                        "threshold": 0.5,
                        "prefix_padding_ms": 200,
                        # How long a pause has to last before the turn ends. The
                        # reply can only start once the detector agrees the player
                        # has stopped, so this is pure added delay - but 300 ms
                        # measured a sentence splitting at its first comma into
                        # two turns ("Coach," then the question). 400 keeps the
                        # whole sentence in one turn.
                        "silence_duration_ms": 400,
                        "create_response": False,
                        "interrupt_response": True,
                    },
                },
                "output": {"voice": "alloy"},
            },
        },
    }


@app.post("/api/realtime/session")
def api_realtime_session():
    """Mint a short-lived ephemeral Realtime credential.

    The long-lived OPENAI_API_KEY stays on this machine; the browser only ever
    receives the ephemeral token returned here.
    """
    key = _key_value("OPENAI_API_KEY")
    if not key:
        raise HTTPException(503, "OPENAI_API_KEY is not configured on the server")
    # The minute is charged before the credential is minted: a session that is
    # never used costs the visitor a minute, and one that runs for an hour is
    # reconciled upward when its turns report what they used.
    allowed, left = _voice_charge()
    if not allowed:
        return JSONResponse({"ok": False, "allowance_exhausted": True,
                             "left_cents": int(left // 10000),
                             "message": ("Your free $5 of coach time is used up. "
                                         "Add your own OpenAI key in Settings to keep going.")},
                            status_code=402)
    model = (os.environ.get("OPENAI_REALTIME_MODEL") or "gpt-realtime").strip()
    body = _realtime_session_body(model)
    payload = json.dumps(body).encode()
    # THE BUDGET IS THE WHOLE BODY, not just the instructions and the tools: the
    # learner brief rides along on every turn. It is checked here, on the exact
    # bytes about to be posted, so a longer checkpoint can never silently push a
    # session past the provider's limit - it fails with one plain sentence.
    sent = len(body["session"]["instructions"]) + len(json.dumps(body["session"]["tools"]))
    if sent > _tool_catalog.REALTIME_BUDGET:
        raise HTTPException(503, "the voice coach's session is over its character "
                                 "budget (%d of %d) - shorten the checkpoint or the "
                                 "instructions before talking again"
                                 % (sent, _tool_catalog.REALTIME_BUDGET))
    req = urllib.request.Request(
        "https://api.openai.com/v1/realtime/client_secrets",
        data=payload,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        # THE PROVIDER'S BODY IS LOGGED, NOT ECHOED: it can carry account
        # identifiers and a browser has no use for it. The player gets one
        # sentence naming the status, which is enough to act on.
        try:
            _log("realtime session %s: %s" % (e.code, e.read().decode("utf-8", "replace")[:400]))
        except Exception:
            pass
        raise HTTPException(502, "the voice coach could not open a session right now "
                                 "(openai answered %s) - nothing in the app is broken, "
                                 "try again in a moment" % e.code)
    except Exception as e:
        _log("realtime session failed: %s" % e)
        raise HTTPException(502, "the voice coach could not open a session right now - "
                                 "nothing in the app is broken, try again in a moment")
    return {
        "model": (data.get("session") or {}).get("model", model),
        "client_secret": data.get("value"),
        "expires_at": data.get("expires_at"),
        "left_cents": None if left is None else int(left // 10000),
    }


# ----------------------------------------------------- first-run book import
#
# The packaged desktop app ships small and copies the player's books into its
# own data directory on first run (see importer.py). Progress is per item and
# resumable, and the import never touches the player's own content - audio,
# annotations and the practice log live outside the four book items.

BOOK_SRC = os.environ.get("REALBOOK_SOURCE") or None
BOOK_IMPORT = BookImport(BASE, BOOK_SRC)

# First run: when a source is already known - from the environment on a
# packaged launch, or from a folder the player chose once before - and the books
# are not in place yet, begin (or resume) the import straight away. Progress is
# always readable at /api/import/status, and the first-run screen in the app
# reports it. When no source is known the import waits to be told one.
if BOOK_IMPORT.source and BOOK_IMPORT.needs_import():
    BOOK_IMPORT.start()


@app.get("/api/import/status")
def api_import_status():
    """How far along the first-run book import is, per item."""
    return BOOK_IMPORT.status()


@app.post("/api/import/start")
async def api_import_start(request: Request):
    """Begin or resume the import. Returns at once; poll /api/import/status."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    src = (body or {}).get("source") if isinstance(body, dict) else None
    return BOOK_IMPORT.start(src)


# ---------------------------------------------------------------- remote control
# Claude, through the RealBook bridge on this Mac, drives the open page with the
# same fixed menu of actions as the voice coach (see remote.py), and the app runs
# drills and lessons on its own (see drills.py for the results log).
import remote as _remote  # noqa: E402
import drills as _drills  # noqa: E402

app.include_router(_remote.make_router(lambda: _tool_catalog.names("claude")))
app.include_router(_drills.make_router(_data_root("REALBOOK_DRILLS", _SIDE / "drills")))


@app.get("/manifest.webmanifest")
def web_manifest():
    """The manifest at the root, not under /static.

    A StaticFiles mount shadows routes and guesses the media type from the
    suffix, so the one file that decides whether a device can install the app
    gets its own route and the type browsers actually look for.
    """
    p = STATIC / "manifest.webmanifest"
    if not p.exists():
        raise HTTPException(404, "no manifest")
    # CDN-Cache-Control is the header a CDN honours as a separate instruction, so
    # Cloudflare will not sit on the manifest for its four-hour default.
    return Response(p.read_text(encoding="utf-8"),
                    media_type="application/manifest+json",
                    headers={"Cache-Control": "no-cache",
                             "CDN-Cache-Control": "no-store"})


@app.get("/sw.js")
def service_worker():
    """The service worker, stamped with this build's version.

    The cache name carries APP_VERSION, so a release populates a new cache and
    deletes the old one instead of leaving yesterday's shell in front of today's
    server. Service-Worker-Allowed is what lets a worker served from / control
    the whole origin.
    """
    p = STATIC / "sw.js"
    if not p.exists():
        raise HTTPException(404, "no service worker")
    body = p.read_text(encoding="utf-8").replace("__V__", APP_VERSION)
    # Same reason as the manifest: Cloudflare caches .js at the edge for four
    # hours by default, and a stale worker would hold yesterday's shell.
    return Response(body,
                    media_type="application/javascript",
                    headers={"Service-Worker-Allowed": "/",
                             "Cache-Control": "no-cache",
                             "CDN-Cache-Control": "no-store"})


@app.get("/", response_class=HTMLResponse)
def root():
    p = STATIC / "index.html"
    if not p.exists():
        return HTMLResponse("<h1>RealBook Navigator</h1><p>static/index.html missing</p>")
    return HTMLResponse(p.read_text())


if STATIC.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")


if __name__ == "__main__":
    import os
    import socket

    import uvicorn

    import time

    def free_port(preferred=8765, host="127.0.0.1"):
        want = int(os.environ.get("PORT", preferred))
        explicit = "PORT" in os.environ
        # When the port is pinned, wait for the previous instance to release it
        # (launchd restarts us immediately on a kickstart, and the old socket can
        # linger) rather than silently drifting to another port and stranding
        # anyone's bookmark. 15s was not enough — the app kept coming up on 8767
        # while the user's browser was pointed at 8766, which looked like a crash.
        waited = 0.0
        deadline = 180.0 if explicit else 0.0
        while True:
            for p in ([want] if explicit else range(want, want + 40)):
                with socket.socket() as s:
                    try:
                        s.bind((host, p))
                        return p
                    except OSError:
                        continue
            if waited >= deadline:
                break
            time.sleep(0.5)
            waited += 0.5
        for p in range(want + 1, want + 40):
            with socket.socket() as s:
                try:
                    s.bind((host, p))
                    return p
                except OSError:
                    continue
        raise SystemExit("no free port found")

    # LOOPBACK BY DEFAULT: the shelf, the takes and the microphone belong to
    # whoever is at this machine. Handing them to the network is a decision,
    # so it takes an explicit REALBOOK_HOST. Off loopback a browser needs a
    # secure context before it will register a service worker at all, so TLS
    # is read from the two variables when both are set.
    host = (os.environ.get("REALBOOK_HOST") or "127.0.0.1").strip() or "127.0.0.1"
    tls_cert = (os.environ.get("REALBOOK_TLS_CERT") or "").strip()
    tls_key = (os.environ.get("REALBOOK_TLS_KEY") or "").strip()
    port = free_port(host=host)

    print("\n  RealBook Navigator")
    for inst, spec in INSTRUMENTS.items():
        n = len(INDEX[inst])
        flag = "ok " if AVAILABLE.get(inst) else "-- "
        bt = " ".join(f"{BOOK_META[k]['short']}={len(BY_BOOK[inst].get(k, []))}"
                      for k in BOOK_META)
        print(f"    {flag}{spec['label']:<9} {n:>4} tunes   {bt}")
    if EXERCISES:
        print("\n  practice shelf")
        for k, label, _ in EXERCISE_CATEGORIES:
            grp = EX_BY_CAT.get(k, [])
            if grp:
                print(f"    {label:<20} {len(grp):>2} books  "
                      f"{sum(r['pages'] for r in grp):>5} pages")
    print(f"\n  -> http://127.0.0.1:{port}\n", flush=True)
    import time as _t
    import signal as _sig
    def _on_sig(s, _f):
        print(f"  [SIGNAL {s} ({_sig.Signals(s).name}) at {_t.strftime('%H:%M:%S')}]", flush=True)
        raise SystemExit(0)
    for _s in (_sig.SIGTERM, _sig.SIGINT, _sig.SIGHUP, _sig.SIGQUIT):
        try:
            _sig.signal(_s, _on_sig)
        except Exception:
            pass
    print(f"  [boot {_t.strftime('%H:%M:%S')} pid={os.getpid()}]", flush=True)
    try:
        _tls = {"ssl_certfile": tls_cert, "ssl_keyfile": tls_key} if (tls_cert and tls_key) else {}
        uvicorn.run(app, host=host, port=port, log_level="warning", **_tls)
    except BaseException as _e:
        print(f"  [uvicorn RAISED {type(_e).__name__}: {_e}]", flush=True)
        raise
    finally:
        print(f"  [uvicorn returned at {_t.strftime('%H:%M:%S')} — process about to end]", flush=True)
