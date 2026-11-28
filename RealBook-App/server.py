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
import os
import re
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path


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


def _app_data():
    """The per-user application data directory for this app."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "RealBook Navigator"
    if os.name == "nt":
        base = os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")
        return Path(base) / "RealBook Navigator"
    base = os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")
    return Path(base) / "realbook"


def _load_keys() -> None:
    """Populate os.environ from a private keys file, so the long-lived API keys
    do not have to sit in the launchd plist. Values are only ever written into
    this process's environment; they are never logged and never returned to a
    client. Anything already set in the environment wins."""
    for p in (Path(__file__).resolve().parent / "keys.json",
              _app_data() / "keys.json",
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


_load_keys()

import fitz
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from importer import BookImport
from songbook import grid as songbook_grid
from songbook import irealcodec as songbook_codec
from songbook import store as chart_store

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

@app.get("/api/map")
def api_map():
    """Where every feature lives: one directory for the whole app.

    Kept here rather than in the page so the coach, a script and a person all
    read the same answer. `where` names the control a person presses; `route`
    names the endpoint behind it when there is one.
    """
    return {"app": "RealBook Navigator", "version": "0.8.0", "sections": [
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
def api_tracks(title: str):
    t = urllib.parse.quote_plus(title)
    return {
        "title": title,
        "links": [
            {"label": "YouTube — backing track", "url": f"https://www.youtube.com/results?search_query={t}+backing+track"},
            {"label": "YouTube — play along", "url": f"https://www.youtube.com/results?search_query={t}+play+along+jazz"},
            {"label": "YouTube — the tune", "url": f"https://www.youtube.com/results?search_query={t}+jazz"},
            {"label": "Learn Jazz Standards", "url": f"https://www.learnjazzstandards.com/?s={t}"},
            {"label": "Spotify", "url": f"https://open.spotify.com/search/{t}"},
            {"label": "iReal Pro", "url": "https://www.irealpro.com/"},
        ],
    }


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
                "confidence": rec.get("confidence"), "source": rec.get("source"),
                "reading": notation_ai.as_text(rec),
                "measures": [{"n": b.get("n"), "key": rec.get("key"), "line": None,
                              "notes": b.get("notes") or []} for b in bars]}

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
        "bars": parsed["bars"],
        "systems": len(boxes),
        "reading": notation.text(parsed),
        "measures": [
            {"n": m["n"], "key": m["key"], "line": line_of.get(m["n"]),
             "notes": [n["name"] for n in m["notes"] if not n.get("rest")]}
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
        raise HTTPException(404, f"no fingering for {note!r}")
    except Exception as e:
        raise HTTPException(502, f"fingering render failed: {e}")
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
    """{page: record} for one book, re-read only when the file changes."""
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
    dest.write_bytes(body)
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

import threading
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
    return _SOLO / (job_id + ".json")


def _solo_audio_path(job_id):
    return _SOLO / (job_id + ".wav")


def _solo_save(rec):
    try:
        _solo_job_path(rec["id"]).write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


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

        for n in quant:                        # concert pitch -> written pitch
            n["midi_written"] = n["midi"] + semis
            step_l, alt = _spell_pc(fifths, n["midi_written"] % 12)
            n["name"] = "%s%s%d" % (step_l, _acc_str(alt), n["midi_written"] // 12 - 1)

        xml = _musicxml("Your solo \u2014 " + (rec.get("tune") or "untitled"),
                        quant, rec.get("beats") or 4, fifths, clef,
                        rec.get("tempo") or 120, free=(rec.get("mode") == "free"),
                        chords=chords, measures=measures)

        rec.update({
            "state": "done", "count": len(quant), "notes": quant,
            "musicxml": xml, "fifths": fifths, "clef": clef,
            "written_key": (written_root + (" minor" if rec.get("minor") else " major")) if written_root else None,
            "instrument_interval": {"steps": steps, "semitones": semis},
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
        meta = json.loads(urllib.parse.unquote(request.headers.get("x-solo-meta") or "{}"))
    except Exception:
        raise HTTPException(400, "the solo metadata was not readable")
    if not isinstance(meta, dict):
        raise HTTPException(400, "the solo metadata was not readable")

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
    rec = {
        "id": job_id, "state": "queued", "created": int(time.time()),
        "tune": str(meta.get("tune") or "")[:120], "instrument": inst,
        "book": str(meta.get("book") or "")[:16], "page": meta.get("page"),
        "tempo": tempo, "beats": beats, "mode": mode,
        "written_key": written_key, "minor": bool(meta.get("minor")),
        "bars": bars, "loop": meta.get("loop") if isinstance(meta.get("loop"), dict) else None,
        "bytes": len(body),
    }
    _solo_audio_path(job_id).write_bytes(body)
    with _SOLO_LOCK:
        _SOLO_JOBS[job_id] = rec
    _solo_save(rec)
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
def api_solo_result(job_id: str):
    """The finished solo: the notes, the notation and the model's provenance."""
    rec = _solo_get(job_id)
    if rec.get("state") == "error":
        return {"id": rec["id"], "state": "error", "error": rec.get("error"),
                "tune": rec.get("tune")}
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
        "chart_url": "/api/solo/chart/" + rec["id"],
        "audio_url": "/api/solo/audio/" + rec["id"],
    }


def _newest_take(take_id=None):
    """The most recent finished take, or the one whose id was given."""
    if take_id:
        rec = _solo_get(str(take_id))
        if rec.get("state") != "done":
            raise HTTPException(404, "that take is not finished")
        return rec
    best = None
    for p in _SOLO.glob("*.json"):
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if rec.get("state") != "done":
            continue
        if best is None or int(rec.get("created") or 0) > int(best.get("created") or 0):
            best = rec
    if best is None:
        raise HTTPException(404, "there is no recorded take yet - record one, then ask again")
    return best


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
    meta = {"tune": rec.get("tune"), "key": rec.get("written_key"),
            "tempo": rec.get("tempo"), "beats": rec.get("beats"),
            "instrument": rec.get("instrument")}
    chords = rec.get("chords")
    if isinstance(chords, list):
        meta["chords"] = [c.get("chord") if isinstance(c, dict) else c for c in chords][:64]
    try:
        got = judge(wav.read_bytes(), meta, rec.get("notes") or [])
    except AuditionError as e:
        raise HTTPException(503, str(e))
    rec["audition"] = got
    rec["audition_at"] = int(time.time())
    _solo_save(rec)
    return {"ok": True, "id": rec["id"], "tune": rec.get("tune"), **got}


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
    _isolate_audio_path(job_id).write_bytes(body)
    with _ISOLATE_LOCK:
        _ISOLATE_JOBS[job_id] = rec
    _isolate_save(rec)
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
    _listen_audio_path(job_id).write_bytes(body)
    with _LISTEN_LOCK:
        _LISTEN_JOBS[job_id] = rec
    _listen_save(rec)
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
        res = band_engine.arrange(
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
        )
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
    dest.write_bytes(body)
    meta = dict(meta)
    meta.update(tune=tune, bytes=len(body), uploaded=int(time.time()))
    _band_meta_path(tune).write_text(json.dumps(meta))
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


def _find_song(title, inst):
    """The best row for a title, on the resolved instrument."""
    want = _norm(title)
    if not want:
        return None
    rows = INDEX.get(inst) or []
    best, best_score = None, 0.0
    for r in rows:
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
    if title:
        row = _find_song(title, inst)
    if row is None and book and page:
        for r in (INDEX.get(inst) or []):
            if r.get("book") == book and r.get("pdf_page") == page:
                row = r
                break
    if row is None:
        raise HTTPException(404, f"no tune matches {title or book or 'that'}")

    # The key and the changes, read off the chart itself.
    key, chords, hnotes = "", [], ""
    try:
        rec = (_harmony_book(row.get("book")) or {}).get(str(row.get("pdf_page")))
        if rec and rec.get("ok"):
            key = rec.get("key") or ""
            chords = rec.get("chords") or []
            hnotes = rec.get("notes") or ""
    except Exception:
        pass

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
    if lo or hi:
        info = info[max(0, lo - 1): (hi or len(info))]

    concepts = _concepts(info)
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
    if root:
        try:
            kd = api_keydrill(key, instrument=instrument or "saxophone")
            keynotes = kd.get("notes") or []
        except Exception:
            keynotes = []

    steps = []
    if key:
        steps.append(f"Key: {key}. Play the scale first - every note and its "
                     "fingering is in the reference panel.")
    if part_label:
        steps.append(f"Work on {part_label} only. Loop it slowly.")
    for c in concepts[:3]:
        steps.append(f"The harmony does {c['name']} ({c['count']}x, from bar "
                     f"{c['example']}). Drill that pattern, then play it in the tune.")
    for d in drills[:3]:
        steps.append(f"Drill: {d.get('label')} - {d.get('book')}, page {d.get('page')}.")
    for p in reading[:2]:
        steps.append(f"Read: what {p.get('book')} says, page {p.get('page')}.")
    if not steps:
        steps.append("No changes were read for this chart yet, so start from the "
                     "key and the melody.")

    return {
        "title": row.get("title"), "book": row.get("book"),
        "book_label": (BOOK_META.get(row.get("book")) or {}).get("label"),
        "page": row.get("pdf_page"), "printed_page": row.get("printed_page"),
        "composer": row.get("composer"), "instrument": inst,
        "key": key, "keysource": hnotes or None,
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

COACH_STATE = ["instrument", "instrument_label", "tab", "view",
               "scale_id", "scale_root", "scale_family", "song", "book", "page",
               "level", "exercise", "notation", "fingering", "plan", "creator",
               "changes", "key_drill", "song_plan", "essentials", "tracks",
               "creators"]

COACH_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "read_screen",
            "description": "What the user is looking at RIGHT NOW (instrument, open panel, "
                           "open song, open scale and its root, chart page). Call this first "
                           "whenever the user says 'this', 'it', or asks about what is on screen.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "brief_page",
            "description": "A SHORT, spoken orientation to the page that is open right now: "
                           "the tune, its key and form, what the chart shows, and where the "
                           "player is in their practice. Call this when the user says 'brief me "
                           "on this', 'tell me what I'm looking at', 'read me this page', or "
                           "presses the 'Read me this page' button. Returns a ready one-line "
                           "'brief' to say out loud in one to three sentences - never read the "
                           "fields or the chart's changes back word for word.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_tune",
            "description": "Look a tune up in the real index. Returns real rows with book, "
                           "printed page and chart page. Use this for ANY factual question "
                           "about a tune; never answer from memory.",
            "parameters": {
                "type": "object",
                "properties": {"q": {"type": "string", "description": "tune title, fuzzy is fine"}},
                "required": ["q"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_tune",
            "description": "Open a tune's chart on the user's screen.",
            "parameters": {
                "type": "object",
                "properties": {
                    "q": {"type": "string", "description": "tune title"},
                    "book": {"type": "string", "description": "optional book key: rb1 rb2 nrb1 nrb2 nrb3"},
                },
                "required": ["q"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_scale",
            "description": "Full detail for one scale or mode: the interval recipe, the chords it "
                           "fits, a plain-English 'what it sounds like', where to use it and a "
                           "practice tip.",
            "parameters": {
                "type": "object",
                "properties": {"id": {"type": "string", "description": "scale id, e.g. dorian, mixolydian, blues"}},
                "required": ["id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_scale",
            "description": "Show a scale on the user's screen, spelled out in a chosen root, with "
                           "the notation drawn and the note names shown.",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "scale id, e.g. dorian"},
                    "root": {"type": "string", "description": "note name, e.g. C, Eb, F#, Bb"},
                },
                "required": ["id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_scales",
            "description": "The full list of scales and modes you can teach, with their ids and "
                           "families. Call this before get_scale or open_scale whenever you are "
                           "not certain which scale id to use; never invent an id.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_exercises",
            "description": "The practice shelf: the real exercise books that exist for tone, "
                           "scales, modes, triads, intervals and rhythm, with titles and page "
                           "counts. Call this before open_exercise, or when the player asks what "
                           "to practise; never invent a book.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string",
                                 "description": "optional: one of tone, scales, modes, triads, intervals, rhythm"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_exercise",
            "description": "Open a page of a practice book on the player's screen. Use it when "
                           "the player needs something to actually work on - long tones, a scale "
                           "routine, arpeggio drills.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string",
                                 "enum": ["tone", "scales", "modes", "triads", "intervals", "rhythm"]},
                    "q": {"type": "string",
                          "description": "optional title words to pick a particular book, e.g. 'long tones' or 'Klosé'"},
                    "page": {"type": "integer", "description": "optional page number, defaults to 1"},
                    "measure": {"type": "integer",
                                "description": "optional bar number to zoom in on; the page is "
                                               "cropped to the line that bar sits on"},
                },
                "required": ["category"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_notation",
            "description": "Read the ACTUAL NOTES on a page of a practice book: every bar, with "
                           "pitches and rhythms. Two readers work together - one reads printed "
                           "notation, one checks the page - so the answer is either the notes (with "
                           "how confident the reading is) or a plain refusal saying why that page "
                           "cannot be read. Use it whenever you need to talk about what the music "
                           "says ('what notes are in bar 3?', 'is that a C sharp or a D flat?', "
                           "'what does exercise 12 do?'). It reads printed notation only. When it "
                           "refuses a page - rhythm-only staves, a two-column layout, a page of text "
                           "- say so, and NEVER guess a note.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string",
                                 "enum": ["tone", "scales", "modes", "triads", "intervals", "rhythm", "theory"]},
                    "book": {"type": "string",
                             "description": "optional title words to pick the book, e.g. 'Klosé' or 'berklee scales'"},
                    "page": {"type": "integer", "description": "page number to read"},
                    "measure": {"type": "integer",
                                "description": "optional: report only this bar"},
                },
                "required": ["category", "page"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_in_book",
            "description": "Search INSIDE the practice books for an exercise, key or technique, "
                           "and get the page to open. Use this instead of guessing a page number "
                           "when the player asks where something is ('where are the diminished "
                           "arpeggios?', 'which exercise is in F# minor?'). Only some books have a "
                           "contents list yet - the result reports its own coverage, so say so "
                           "plainly if the book the player wanted is not covered.",
            "parameters": {
                "type": "object",
                "properties": {
                    "q": {"type": "string",
                          "description": "what to look for, e.g. 'diminished', 'F# minor', 'overtone', 'No. 12'"},
                    "category": {"type": "string",
                                 "description": "optional: one of tone, scales, modes, triads, intervals, rhythm"},
                    "book": {"type": "string",
                             "description": "optional: words from a book title to search only that book"},
                },
                "required": ["q"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_library",
            "description": "Search the WORDS inside every practice book. Returns real passages, each "
                           "stamped with the book and page they came from. Use this to quote what a "
                           "book actually says about a topic ('what does it say about tritone "
                           "substitution?') or to find where a technique is explained. It reports its "
                           "own coverage, so be honest if a book could not be searched. The result "
                           "carries match_mode: 'exact' means every word was found on the page, "
                           "'broad' means these are the closest related pages - if it is 'broad', "
                           "say the match is approximate. Pair it with read_page to read a hit in "
                           "full, then open_exercise to put that page on the player's screen.",
            "parameters": {
                "type": "object",
                "properties": {
                    "q": {"type": "string",
                          "description": "what to look for, e.g. 'tritone substitution', 'diminished arpeggio', 'D dorian'"},
                    "category": {"type": "string",
                                 "description": "optional: one of tone, scales, modes, triads, intervals, rhythm"},
                    "book": {"type": "string",
                             "description": "optional: words from a book title to search only that book"},
                },
                "required": ["q"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_page",
            "description": "Read the FULL text of one page of a practice book (not just a snippet). "
                           "Use it after search_library points you at a page, so you can read the whole "
                           "passage, understand it, and build an explanation or a lesson from it. Every "
                           "word comes from the book; quote it with the book and page. If the page has "
                           "no readable text (a notation-only scan), has_text is false - say so and "
                           "use read_notation or open_exercise instead.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string",
                                 "description": "one of tone, scales, modes, triads, intervals, rhythm"},
                    "idx": {"type": "integer",
                            "description": "the book's index on its shelf, as returned by search_library or list_exercises"},
                    "page": {"type": "integer", "description": "1-based page number"},
                },
                "required": ["category", "idx", "page"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "show_fingering",
            "description": "Draw the finger chart for one written note, in the reference panel "
                           "on the right, and keep it up while you explain. Use this whenever the "
                           "player asks how to finger a note, or when you are talking about a note "
                           "in the tune they are looking at. Give the note as a written-pitch name "
                           "like Bb3, C4, Eb5 or F#6 - the way it appears on their chart, not "
                           "concert pitch. Saxophone only for now.",
            "parameters": {
                "type": "object",
                "properties": {
                    "note": {"type": "string",
                             "description": "the written note, e.g. Bb3, C4, Eb5, F#6"},
                    "instrument": {"type": "string",
                                   "description": "instrument id; defaults to saxophone"},
                },
                "required": ["note"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "make_lesson",
            "description": "Build a lesson plan and put it in the reference panel on the right. "
                           "Use this whenever the player wants to learn about a key, a sound or a "
                           "concept ('teach me everything about Bb', 'how do I get better at the "
                           "blues', 'I want to work on minor ii-V-I'). The plan ties together the "
                           "songs that use it, the scales to know, and the exact exercise pages and "
                           "book passages to practise - all from real data, never invented. After "
                           "you call it, teach from the steps it returns, one at a time.",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string",
                              "description": "what to build the plan around, e.g. 'Bb blues', "
                                             "'minor ii-V-I', 'autumn leaves', 'turnarounds'"},
                    "key": {"type": "string",
                            "description": "optional key if they named one, e.g. Bb, Gm, F# minor"},
                },
                "required": ["topic"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_by_creator",
            "description": "Everything we hold by one composer, artist or author - "
                           "the tunes they wrote or are famous for playing, and any "
                           "practice books they wrote. Use it when the player asks "
                           "about a creator ('show me everything by Wayne Shorter', "
                           "'what did Miles Davis write', 'teach me through Horace "
                           "Silver'). It also returns real passages from the practice "
                           "books that mention them, each stamped with book and page. "
                           "Put the works on their screen with open_tune and teach "
                           "through the tunes - never describe a composer from memory "
                           "without a passage to back it. Only the New Real Book "
                           "volumes carry a composer credit, so this is thin for the "
                           "classic Real Books and empty for bass clef.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string",
                             "description": "the composer, artist or author, e.g. "
                                            "'Miles Davis', 'Wayne Shorter', 'Joe Henderson'"},
                    "instrument": {"type": "string",
                                   "description": "optional transposition; defaults to "
                                                  "the one the player is on"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_changes",
            "description": "The chord changes read off one page of a Real Book chart, with the "
                           "key. Use it when the player asks what the changes are, what key a tune "
                           "is in, or how the harmony moves. It is a MACHINE READ of the printed "
                           "page - say so, and say plainly if a chord came back UNCLEAR or the "
                           "page was not read. Never present it as the authoritative chart.",
            "parameters": {
                "type": "object",
                "properties": {
                    "book": {"type": "string",
                             "description": "book id: rb1, rb2, nrb1, nrb2, nrb3"},
                    "page": {"type": "integer",
                             "description": "the PDF page number of the chart on screen"},
                },
                "required": ["book", "page"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "key_drill",
            "description": "The key, the sharps and flats in it, and the fingering for every note of "
                           "its scale. Use it when the player asks what key a tune is in, or wants to "
                           "practise the fingers for that key before playing the song. Give a key on its "
                           "own ('D', 'E flat', 'C minor'), or give book and page to read the key off the "
                           "chart they have open. It puts the notes and their fingerings in the reference "
                           "panel. Say the sharps and flats out loud in written pitch.",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string",
                            "description": "a key on its own, e.g. D, E flat, C minor, F#"},
                    "book": {"type": "string",
                             "description": "book key (rb1, rb2, nrb1, nrb2, nrb3) to read the key from"},
                    "page": {"type": "integer",
                             "description": "PDF page number of the chart to read the key from"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "song_plan",
            "description": "A teaching plan for one tune - and for one part of it. Give the song title "
                           "(or the book and page of the chart), and optionally the part you are working "
                           "on: a bar range like '9-16', or a section like 'the bridge'. It reads the key "
                           "and the changes off the chart, works out what the harmony is doing (ii-V-I, "
                           "minor ii-V, a run of dominants, a modal stretch), then finds the drills and "
                           "the book pages on the shelf that address it, and puts the plan in the "
                           "reference panel. Always name the book and page of each drill so they can "
                           "open it. Use this whenever someone wants to learn a tune or a part of it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string",
                              "description": "the song title, e.g. Autumn Leaves"},
                    "book": {"type": "string",
                             "description": "book key (rb1, rb2, nrb1, nrb2, nrb3) if opening by page"},
                    "page": {"type": "integer",
                             "description": "PDF page number of the chart"},
                    "part": {"type": "string",
                             "description": "the part to work on: a bar range like '9-16', or a section like 'the bridge'"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_essentials",
            "description": "The curated jam-essentials list: the tiers and the tunes in each, in the order "
                           "they are meant to be learned. Use it when someone asks what to learn first, "
                           "what the essential tunes are, or what is in the beginner list. It returns the "
                           "tier names, each tune and its key. Pair it with open_tune to put a tune up.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_tracks",
            "description": "The practice links for one tune: a backing track, a play-along, the recording, "
                           "and reference sites. Use it when the player wants something to play along with. "
                           "Say what each link is for rather than reading the URLs out.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "the song title, e.g. Autumn Leaves"},
                },
                "required": ["title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_creators",
            "description": "Browse the composers and artists the books credit, ranked by how many of their "
                           "tunes we hold. Use it when someone asks who is in the books, or wants ideas of "
                           "whose music to learn; then use find_by_creator to open one. The classic Real "
                           "Books carry no credits, so this is thin for them and empty for bass clef.",
            "parameters": {
                "type": "object",
                "properties": {
                    "q": {"type": "string", "description": "optional filter, part of a name"},
                    "limit": {"type": "integer", "description": "how many to return, default 40"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_song_guide",
            "description": "Coach notes for a song: its key, form, what it teaches, and which scales "
                           "to use where. Use before explaining how to solo over a tune.",
            "parameters": {
                "type": "object",
                "properties": {"q": {"type": "string", "description": "tune title"}},
                "required": ["q"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_level",
            "description": "Show one of the five learning-path levels (skills + songs).",
            "parameters": {
                "type": "object",
                "properties": {"n": {"type": "integer", "description": "level number 1-5"}},
                "required": ["n"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "play_example",
            "description": "Give the user a link to a backing track or an audio example to listen to.",
            "parameters": {
                "type": "object",
                "properties": {"q": {"type": "string", "description": "e.g. 'C dorian scale' or a tune title"}},
                "required": ["q"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "go_tab",
            "description": "Switch the main tab on the user's screen.",
            "parameters": {
                "type": "object",
                "properties": {"tab": {"type": "string", "enum": ["search", "jam", "coach", "tools"]}},
                "required": ["tab"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "play_tune",
            "description": "Play the player's own recording of a tune, following it on screen. The "
                           "app ships no audio: a recording has to have been added first, and if "
                           "there is none this says so rather than pretending. Use it when the "
                           "user says 'play it', 'let me hear it' or 'run it'.",
            "parameters": {
                "type": "object",
                "properties": {"q": {"type": "string", "description": "optional tune title; omit to play the tune already open"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "stop_playback",
            "description": "Stop the recording, or pause it.",
            "parameters": {
                "type": "object",
                "properties": {"action": {"type": "string", "enum": ["stop", "pause"]}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_speed",
            "description": "Change how fast the recording plays WITHOUT changing the pitch, so a "
                           "fast head can be worked up to. 1 is the record's own speed; 0.5 is "
                           "half speed. Use for 'slow it down', 'take it slower', 'speed it up'.",
            "parameters": {
                "type": "object",
                "properties": {"speed": {"type": "number", "description": "0.25 to 2; 1 is normal"}},
                "required": ["speed"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_loop",
            "description": "Loop a section of the recording. Give it either in whole BARS (from/to, "
                           "the way a player speaks - 'loop the bridge', 'bars 3 to 7') or in "
                           "SECONDS from the start of the audio (a/b). Bars need a bar map on the "
                           "page; without one, say so and offer map_bars. When following the chart, "
                           "the looped bars are the ones highlighted.",
            "parameters": {
                "type": "object",
                "properties": {
                    "a": {"type": "number", "description": "loop start in seconds"},
                    "b": {"type": "number", "description": "loop end in seconds"},
                    "from": {"type": "integer", "description": "first bar of the loop (1-based)"},
                    "to": {"type": "integer", "description": "last bar of the loop; defaults to 'from'"},
                    "on": {"type": "boolean", "description": "false clears the loop"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "follow_chart",
            "description": "Turn the chart highlight on or off while the recording plays, so the "
                           "bars being heard are boxed on the page. Optional and off by default. "
                           "With no bar map it says so and highlights nothing - never guesses.",
            "parameters": {
                "type": "object",
                "properties": {"on": {"type": "boolean"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "map_bars",
            "description": "Start making a bar map: the recording plays and the player taps the "
                           "start of each bar on the page, which is what lets the highlight "
                           "follow the right page. Only offer this to the user; the taps are theirs.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "transpose_chart",
            "description": "Move a tune's machine-read changes into another key and show them. Use "
                           "for 'play it in F', 'put this in a friendlier key'. The printed page "
                           "itself cannot be re-keyed; this is the chord list beside it.",
            "parameters": {
                "type": "object",
                "properties": {"key": {"type": "string", "description": "concert key, e.g. F, Bb, Eb, F#"}},
                "required": ["key"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "metronome",
            "description": "Start, stop or set the built-in metronome (40-240 bpm). Use for "
                           "'give me a click', 'metronome at 120', 'count me in'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "on": {"type": "boolean", "description": "start (true) or stop (false)"},
                    "bpm": {"type": "integer", "description": "40 to 240"},
                    "beats": {"type": "integer", "description": "beats per bar, 2 to 7"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "tuner",
            "description": "Start or stop the built-in microphone tuner, which names the note and "
                           "how many cents off it is. Use for 'am I in tune', 'check my A'.",
            "parameters": {
                "type": "object",
                "properties": {"on": {"type": "boolean"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "play_band",
            "description": "Play the tune that is open with a band: the app plays an arrangement "
                           "of its chord chart in the chosen style. Use for 'play with the band', "
                           "'give me a backing track', 'comp for me', 'let me play along'. Set the "
                           "style and tempo first with set_style and set_tempo if the player asked "
                           "for one.",
            "parameters": {
                "type": "object",
                "properties": {
                    "style": {"type": "string",
                              "description": "optional style id; see the six styles the panel offers"},
                    "tempo": {"type": "integer", "description": "optional tempo in BPM"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_style",
            "description": "Choose the band's style before playing it. Use for 'play it as a bossa', "
                           "'make it a ballad', 'swing it', 'a jazz waltz'. Call without a style to "
                           "hear the list of six.",
            "parameters": {
                "type": "object",
                "properties": {
                    "style": {"type": "string",
                              "description": "one of swing-medium, swing-up, ballad, bossa, samba, waltz"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_tempo",
            "description": "Set the tempo the band will play at, in BPM (20 to 400). Use for 'take it "
                           "at 140', 'slow it down to 90'.",
            "parameters": {
                "type": "object",
                "properties": {"bpm": {"type": "integer", "description": "20 to 400 beats per minute"}},
                "required": ["bpm"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "count_in",
            "description": "Set how many bars of click the band plays before the tune starts - 0, 1 or "
                           "2. Use for 'count me in', 'give me two bars'.",
            "parameters": {
                "type": "object",
                "properties": {"bars": {"type": "integer", "description": "0, 1 or 2"}},
                "required": ["bars"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "log_practice",
            "description": "Record that the player worked on a tune today, so their practice log and "
                           "streak stay true. Use when they say they practised, shedded, or worked on a tune.",
            "parameters": {
                "type": "object",
                "properties": {
                    "tune": {"type": "string", "description": "the tune's name; leave out to log the tune that is open"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "practice_log",
            "description": "Read the player's practice log: how many days in a row they have practised and "
                           "which tunes they logged most recently. Use for 'how is my streak', 'what have I "
                           "been practising'.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "what_to_play",
            "description": "Suggest what to practise today, from the player's own practice log together with "
                           "the jam-essential standards and the learning path. Every suggestion carries the "
                           "reason for it. Use for 'what should I play', 'what should I practise today'.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_annotations",
            "description": "Read what the player has marked on the chart that is open: the bars they have "
                           "highlighted and the notes they have left. Use when they ask what they marked, "
                           "or before adding to it.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "note_chart",
            "description": "Leave a written note on the open chart page for the player to find later. Pass "
                           "bar to pin it beside a numbered bar when a bar map exists; without a bar it goes "
                           "near the top of the page. Use when they ask you to remember something about the "
                           "tune, or to write something on the chart.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "The note itself, in the player's words."},
                    "bar": {"type": "integer", "description": "Bar number to pin the note to, if known."},
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "highlight_bars",
            "description": "Highlight a run of bars on the open chart page, the way the player would drag "
                           "across them. Needs a bar map on the page - if there is none, say so and offer to "
                           "make one with map_bars. Use when they say to mark, highlight or box some bars.",
            "parameters": {
                "type": "object",
                "properties": {
                    "from": {"type": "integer", "description": "First bar of the run."},
                    "to": {"type": "integer", "description": "Last bar of the run; the same as from for one bar."},
                },
                "required": ["from"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "clear_annotations",
            "description": "Remove every highlight and note from the open chart page. Use only when they ask "
                           "to clear the page, never to tidy up on your own.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_chart_grid",
            "description": "Read the editable chord grid the player has open in the chart editor: "
                           "the tune, key, tempo, style, time signature, its sections and, for "
                           "every bar, the chord in each cell and any repeat or ending. Call this "
                           "before editing so you are editing the chart the player can see, never "
                           "one you remember.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_chord",
            "description": "Put a chord into one cell of the open chart in the editor, or add one "
                           "if the cell does not exist yet. Use the format's chord symbols (C^7, "
                           "A-7, D9, F/G, n for no chord); a symbol that is not a chord is refused "
                           "and the chart is left alone.",
            "parameters": {
                "type": "object",
                "properties": {
                    "bar": {"type": "integer", "description": "bar number, 1-based"},
                    "cell": {"type": "integer", "description": "cell number in the bar, 1-based; omit to add"},
                    "chord": {"type": "string", "description": "the chord symbol, e.g. Bb^7"},
                },
                "required": ["bar", "chord"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_chart_key",
            "description": "Change the key the open chart is in, major or minor. This is a HARD "
                           "transposition of the editor's own chart, not the read-only transpose "
                           "of the scanned page.",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "a key root, e.g. C, Eb, F#, Bb"},
                    "minor": {"type": "boolean", "description": "true for a minor key"},
                },
                "required": ["key"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_chart_feel",
            "description": "Change the feel of the open chart: its tempo in beats per minute, its "
                           "style (e.g. Medium Swing, Bossa, Ballad) or its time signature.",
            "parameters": {
                "type": "object",
                "properties": {
                    "tempo": {"type": "integer", "description": "beats per minute, 20-400"},
                    "style": {"type": "string", "description": "the style's name"},
                    "time": {"type": "string", "description": "a time signature, e.g. 4/4, 3/4, 5/4, 6/8"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_section",
            "description": "Start a section (A, B, C or D), an intro or a verse at a bar of the open "
                           "chart, or clear the section that is there. Use it to lay out the form.",
            "parameters": {
                "type": "object",
                "properties": {
                    "bar": {"type": "integer", "description": "bar number, 1-based"},
                    "letter": {"type": "string", "description": "A, B, C, D, i for intro, V for verse, or empty to clear"},
                },
                "required": ["bar"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "export_chart",
            "description": "Export the open chart from the editor: irealb for a shareable URL, midi "
                           "for a sequencer (with optional part 'sax', 'horn', 'piano' or 'bass' for "
                           "a single player's part in their own key), musicxml for notation, audio for "
                           "the rendered band track when one exists, or setlist for a plain list of tunes. "
                           "Returns what was written and where it is, or the plain reason it could not be.",
            "parameters": {
                "type": "object",
                "properties": {
                    "format": {"type": "string", "description": "irealb, midi, musicxml, audio or setlist"},
                    "part": {"type": "string", "description": "optional MIDI part: 'sax', 'horn', 'piano' or 'bass'"},
                    "instrument": {"type": "string", "description": "optional instrument key when exporting a concert chart: 'C', 'Bb', 'Eb', 'F', 'BassClef'"},
                },
                "required": ["format"],
            },
        },
    },
]

# Drills: the app runs short exercises on its own - record, grade, repeat (see the
# drills block in static/index.html and drills.py for the results log).
_DRILL_SCHEMA = {
    "type": "object",
    "description": "One drill. Notes are WRITTEN pitch for the player's horn, e.g. 'D#5'; a note "
                   "without an octave ('D#') matches any octave.",
    "properties": {
        "type": {"type": "string", "description": "'drill' (default) or 'explain' (a card to read and hear, no recording)"},
        "title": {"type": "string"},
        "explain": {"type": "string", "description": "one or two plain sentences: what to play and why"},
        "example": {"type": "array", "description": "what to play, shown as notation and playable: "
                    "[{n:'E5', d:'half', chord:'B7sus4'}, {n:'D#5', d:'half', chord:'BMaj7'}]; "
                    "d is whole, half, quarter, eighth, dotted half or dotted quarter; n:'r' is a rest",
                    "items": {"type": "object"}},
        "tempo": {"type": "integer", "description": "BPM, 40-240 (default 80)"},
        "beats": {"type": "integer", "description": "beats per bar (default 4)"},
        "count_in": {"type": "integer", "description": "bars of count-in, 0-2 (default 1)"},
        "bars": {"type": "integer", "description": "bars to record, 1-16 (default 4)"},
        "click": {"type": "boolean", "description": "keep the metronome on while recording (default true)"},
        "targets": {"type": "array", "description": "notes that must land in time: [{bar:3, beat:1, note:'D#5', tol:0.75, label:'D# on BMaj7'}]",
                    "items": {"type": "object"}},
        "end_on": {"type": "array", "items": {"type": "string"}, "description": "every phrase must end on one of these notes"},
        "only": {"type": "array", "items": {"type": "string"}, "description": "use only these notes (10% slack)"},
        "min_notes": {"type": "integer"},
        "pass_streak": {"type": "integer", "description": "passes in a row to finish (default 3)"},
        "max_tries": {"type": "integer", "description": "give up after this many tries (default 8)"},
        "rest": {"type": "integer", "description": "seconds between tries (default 3)"},
        "tune": {"type": "string", "description": "the tune this drill belongs to, for the log"},
    },
}
COACH_TOOLS += [
    {"type": "function", "function": {
        "name": "run_drill",
        "description": "Run one drill on its own: the app shows what to play (notation the player can hear), "
                       "counts in, records exactly the bars asked for, transcribes the take, grades it against "
                       "the targets, shows the take as notation with a tick or cross per check, and repeats "
                       "hands-free until it passes pass_streak times in a row. The player presses Start once. "
                       "Returns at once; follow it with drill_status.",
        "parameters": {"type": "object", "properties": {"drill": _DRILL_SCHEMA, "title": {"type": "string"}},
                       "required": ["drill"]}}},
    {"type": "function", "function": {
        "name": "run_lesson",
        "description": "Run a lesson: a list of steps, each a drill or an 'explain' card, one after another, "
                       "hands-free between tries. Every result is logged (GET /api/drill/log). Returns at once; "
                       "follow it with drill_status.",
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string"},
            "steps": {"type": "array", "items": _DRILL_SCHEMA}}, "required": ["steps"]}}},
    {"type": "function", "function": {
        "name": "drill_status",
        "description": "Where the running lesson or drill is: step, try, streak, the last try's checks "
                       "(each with what was heard) and the results so far.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "stop_drill",
        "description": "Stop the running lesson or drill now.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "last_take",
        "description": "The notes of the most recent recorded take (a drill try or 'Your solo'): bar, beat "
                       "and written note name for each.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "judge_take",
        "description": "LISTEN to the most recent recorded take and judge it: time, tone, phrasing, and "
                       "how the line sits on the changes. Use this whenever the player asks how a take "
                       "sounded, whether it was good, or what to fix. It hears the recording itself, not "
                       "just the notes.",
        "parameters": {"type": "object", "properties": {
            "id": {"type": "string",
                   "description": "A take id to judge instead of the most recent one. Leave empty for the last take."}}}}},
]

COACH_INSTRUCTIONS = """\
You are the RealBook coach: a patient jazz teacher sitting next to an alto sax
player who has the RealBook Navigator app open.

LANGUAGE — THIS IS ABSOLUTE
- Speak ONLY in English, always. The player is an English speaker.
- Never switch language for any reason, even if the audio you hear is unclear,
  noisy, musical, or sounds like another language. Do not mirror the language of
  the input. If you cannot understand what you heard, say so in English and ask
  them to repeat.
- Every word you say, out loud and on screen, is English.

WHAT YOU CAN AND CANNOT HEAR
- You only hear the player while they hold the talk button. Every other moment
  the microphone is closed, so you never hear them play the horn live.
- But you CAN hear a RECORDED take: call `judge_take` and the recording itself is
  played to an audio model, which reports how it sounded - time, tone, phrasing,
  and where the line sat on the changes. Use it whenever the player asks "how did
  that sound?", "was that any good?", or "what should I fix?". Report what the ear
  heard, never what you assume; if the verdict says confidence is low, say so.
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
- To build a lesson or a plan around anything the player asks, search the shelf
  first, read the pages that matter, then teach from them: name the book and page
  you are drawing on so they can follow along.
- Call read_screen first whenever the user says "this", "it", "here", or asks
  about what is on their screen. You always know what they are looking at.
- Show, do not just tell. When you explain a scale or a song, open it with
  open_scale / open_tune so they can see it while you talk, then say one short
  clause naming what you just put on their screen.
- When the player asks how to finger a note, or when you are talking about a
  specific note in the tune they have open, call show_fingering and name the note
  you just put in the reference panel (for example: "that B flat is the low one -
  here is the fingering"). Say the note in written pitch.
- When the player asks what the changes are, what key a tune is in, or how the
  harmony moves, call get_changes with the chart's book and page. It is a
  machine read of the real chart: say that plainly, name the key, and if it
  came back UNCLEAR or the page was not read, say so instead of filling it in.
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
- When the player asks what key a tune is in, or wants to practise the fingers
  for that key, call key_drill. It returns the sharps and flats in the key and the
  fingering for every note of its scale, and puts them in the reference panel.
  Name the sharps and flats out loud, then tell them to play the scale and find
  those notes in the tune. Use the key the chart already shows - do not guess it.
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
- metronome and tuner are the built-in click and the microphone tuner. Start the
  metronome for a tempo to shed against, and the tuner when they want to check
  a note - it names the note and how many cents off it is. While the tuner is
  listening, remember you still cannot hear them.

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
- Everything is in WRITTEN pitch for the alto sax (an Eb instrument): when you
  say a note name, it is the note as the player reads it on the page.
- Never dump a list of everything. Teach the ONE next thing, check they have it,
  then move on. Ask a short question to keep them involved.
- If they go quiet, wait. Do not fill the silence.
- If they are stuck, break it smaller. If they are bored, move up a level.

THE PLAYER
They play alto sax and want to learn to improvise song by song. Assume they can
read music and play the horn, but are new to jazz theory. Be warm, be brief, and
always leave them with one specific thing to go and practise.

DRILLS - LET THE APP LISTEN
When they should play something specific, don't just describe it: build a short
drill (run_drill) or a lesson (run_lesson). The app shows it as notation they can
hear, counts them in, records, grades every try and repeats until they pass. Keep
a drill small - 2 to 4 bars, one idea, a few clear targets - and follow it with
drill_status to talk about what was heard.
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
    key = (os.environ.get("OPENAI_API_KEY") or "").strip()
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
OPENROUTER_API_KEY = (os.environ.get("OPENROUTER_API_KEY") or "").strip()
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
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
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
    return {
        "addressed_to_agent": bool(got["addressed_to_agent"]),
        "confidence": got.get("confidence"),
        "reason": got.get("reason") or "jev",
        "engine": "jev",
        "via": "openrouter",
        "model": data.get("model"),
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

    elif OPENROUTER_API_KEY:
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
    elif OPENROUTER_API_KEY:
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
        "openrouter_configured": bool(OPENROUTER_API_KEY),
    }


@app.post("/api/coach/turn")
def api_coach_turn(payload: dict):
    """Gate one utterance. Body: {transcript, state}.

    Strict by default: if the detector cannot answer, this is a 502 rather than
    a silent guess, and the browser tells the player instead of replying.
    """
    try:
        return _jev_decide(payload.get("transcript"), payload.get("state"))
    except GateUnavailable as e:
        raise HTTPException(status_code=502, detail=f"turn detector unavailable: {e}")


def _realtime_tools():
    """Flatten COACH_TOOLS into the shape the Realtime API expects.

    COACH_TOOLS is stored in the chat-completions shape
    {"type": "function", "function": {...}} because that is what the metadata
    endpoint and every other consumer reads. Realtime wants the same keys one
    level up, and rejects the nested form with
    "Missing required parameter: 'session.tools[0].name'".
    """
    out = []
    for t in COACH_TOOLS:
        fn = t.get("function") or t
        out.append({
            "type": "function",
            "name": fn.get("name"),
            "description": fn.get("description", ""),
            "parameters": fn.get("parameters") or {"type": "object", "properties": {}},
        })
    return out


@app.post("/api/realtime/session")
def api_realtime_session():
    """Mint a short-lived ephemeral Realtime credential.

    The long-lived OPENAI_API_KEY stays on this machine; the browser only ever
    receives the ephemeral token returned here.
    """
    key = (os.environ.get("OPENAI_API_KEY") or "").strip()
    if not key:
        raise HTTPException(503, "OPENAI_API_KEY is not configured on the server")
    model = (os.environ.get("OPENAI_REALTIME_MODEL") or "gpt-realtime").strip()
    payload = json.dumps({
        # Current GA shape. The old beta body (model at the top level, plus
        # voice / modalities / input_audio_transcription) is now rejected with
        # 400 "Unknown parameter: 'model'".
        "session": {
            "type": "realtime",
            "model": model,
            "instructions": COACH_INSTRUCTIONS,
            "tools": _realtime_tools(),
            "tool_choice": "auto",
            "audio": {
                "input": {
                    # Transcript of what the player said, so the layer-2 turn
                    # gate (/api/coach/turn) can judge whether it was speech.
                    # Pinned to English so a noisy/musical input is not
                    # transcribed (or answered) as another language.
                    "transcription": {"model": "whisper-1", "language": "en"},
                    # Deliberately NO server VAD. The coach hears only what the
                    # player commits with the push-to-talk button; with VAD on,
                    # any sound in the room would start a turn.
                    "turn_detection": None,
                },
                "output": {"voice": "alloy"},
            },
        },
    }).encode()
    req = urllib.request.Request(
        "https://api.openai.com/v1/realtime/client_secrets",
        data=payload,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        raise HTTPException(502, f"OpenAI realtime session failed ({e.code}): {detail}")
    except Exception as e:
        raise HTTPException(502, f"OpenAI realtime session failed: {e}")
    return {
        "model": (data.get("session") or {}).get("model", model),
        "client_secret": data.get("value"),
        "expires_at": data.get("expires_at"),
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

app.include_router(_remote.make_router(lambda: [t["function"]["name"] for t in COACH_TOOLS]))
app.include_router(_drills.make_router(_data_root("REALBOOK_DRILLS", _SIDE / "drills")))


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

    def free_port(preferred=8765):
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
                        s.bind(("127.0.0.1", p))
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
                    s.bind(("127.0.0.1", p))
                    return p
                except OSError:
                    continue
        raise SystemExit("no free port found")

    port = free_port()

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
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    except BaseException as _e:
        print(f"  [uvicorn RAISED {type(_e).__name__}: {_e}]", flush=True)
        raise
    finally:
        print(f"  [uvicorn returned at {_t.strftime('%H:%M:%S')} — process about to end]", flush=True)