"""The `irealb://` codec - read and write the iReal Pro chart format.

This file is a clean-room re-implementation of a format that is public
knowledge. The wire shape, the substitution tokens and the 50-character
shuffle are all documented by third-party MIT parsers (ironss/accompaniser,
pianosnake/ireal-reader, drs251/pyRealParser, koedame/chordsketch, seajaysec/
ireal-mcp) and reproduced from the format notes in the research folder; the
exact wire shape is written down in `songbook/README.md`. No iReal Pro content
is embedded, shipped or required here: charts used to prove the codec are test
data only.

One method, no fallback: a payload either decodes to a chart or raises
`CodecError` with a plain message. Nothing is invented and no partial chart is
returned as if it were whole.

    decode(text)      -> Chart      exactly one song, else CodecError
    decode_all(text)  -> (name, [Chart])
    encode(chart)     -> "irealb://..."  URL
    encode_payload(chart) -> the bare song body
"""
from __future__ import annotations

import re
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple

from .model import Bar, Cell, Chart

# ------------------------------------------------------------------ the format

# The literal 7-character sentinel that prefixes the (scrambled) music field.
SENTINEL = "1r34LbKcu7"

# The three literal substitutions, as they appear in the encoded music field.
# Decode expands left to right; encode compresses in the reverse order.
_SUBS = (("XyQ", "   "), ("LZ", " |"), ("Kcl", "| x"))

_TIME_NAMES = {
    "44": "4/4", "34": "3/4", "24": "2/4", "54": "5/4", "64": "6/4", "74": "7/4",
    "22": "2/2", "32": "3/2", "58": "5/8", "68": "6/8", "78": "7/8", "98": "9/8",
    "12": "12/8",
}
_TIME_CODES = {v: k for k, v in _TIME_NAMES.items()}

_ROOTS = ("C", "C#", "Db", "D", "D#", "Eb", "E", "F", "F#", "Gb", "G", "G#",
          "Ab", "A", "A#", "Bb", "B")
_BARLINES = set("[]{}|Z")
# Characters that end a chord's quality when scanning a chart string. None of
# these can appear inside a real chord quality; they are the repeat/slash
# directives, the segno/coda/fermata markers and the separators.
_STOPS = set("pxrQSUf, \t")
# Characters a recognised chord quality may contain.
_ALLOWED = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
               "^#b+-()\u00b0/*~.:=")


class CodecError(ValueError):
    """A payload that is not a chart, with a plain reason."""


# ------------------------------------------------------------------- the shuffle

def obfusc(text: str) -> str:
    """The 50-character block shuffle. Self-inverse: encode == decode.

    Ported exactly from the reference implementations (`unscramble.js`,
    `pyRealParser._unscramble_chord_string`, `accompaniser`): walk 50-character
    blocks; mirror indices 0..4 <-> 45..49 and 10..23 <-> 26..39; a block with
    fewer than 2 characters after it is appended unscrambled.
    """
    out: List[str] = []
    n = len(text)
    i = 0
    while n - i > 50:
        block = text[i:i + 50]
        i += 50
        if (n - i) < 2:
            out.append(block)
        else:
            c = list(block)
            for k in range(5):
                c[49 - k], c[k] = block[k], block[49 - k]
            for k in range(10, 24):
                c[49 - k], c[k] = block[k], block[49 - k]
            out.append("".join(c))
    out.append(text[i:])
    return "".join(out)


def _expand(music_field: str) -> str:
    """sentinel + shuffled body -> the plain written chart string."""
    if not music_field.startswith(SENTINEL):
        raise CodecError("the music field does not start with the 1r34LbKcu7 "
                         "sentinel")
    body = obfusc(music_field[len(SENTINEL):])
    for token, plain in _SUBS:
        body = body.replace(token, plain)
    return body


def _compress(plain: str) -> str:
    """A plain written chart string -> sentinel + shuffled body."""
    body = plain
    for token, plain_sub in reversed(_SUBS):
        body = body.replace(plain_sub, token)
    return SENTINEL + obfusc(body)


# --------------------------------------------------------------- normalisation

def normalize(text: str) -> str:
    """Accept a raw `irealb://` URL or the bare payload and return the payload.

    Percent-decoding is applied only when the text carries a scheme, because a
    bare payload can already be decoded and a stray `%` in one should not be
    touched. One method: the two documented entry points, nothing else.
    """
    if not isinstance(text, str):
        raise CodecError("the chart must be a string")
    t = text.strip()
    m = re.match(r"^irealb://(.*)$", t, re.S | re.I)
    if m:
        return urllib.parse.unquote(m.group(1))
    if t.startswith("irealbook://"):
        raise CodecError("irealbook:// (the open protocol) is not supported; "
                         "this codec reads the irealb:// export format")
    if not t:
        raise CodecError("the payload is empty")
    return t


def split_payload(payload: str) -> Tuple[Optional[str], List[str]]:
    """The playlist envelope: songs joined by `===`, the last part is the name.

    Empty fields in a song collapse to `==`, and three in a row (an empty
    composer, style and key) would look like the playlist separator. So a
    `===`-fragment that carries no sentinel is not a song boundary: it is joined
    back onto the song it belongs to. The playlist name is the trailing
    `===`-segment and, by definition, carries no sentinel.
    """
    segs = payload.split("===")
    name: Optional[str] = None
    if len(segs) > 1 and SENTINEL not in segs[-1]:
        name = segs.pop()
    songs: List[str] = []
    buf: List[str] = []
    for seg in segs:
        buf.append(seg)
        if SENTINEL in seg:
            songs.append("===".join(buf))
            buf = []
    if buf:
        if songs:
            songs[-1] += "===" + "===".join(buf)
        else:
            songs.append("===".join(buf))
    return name, songs


# -------------------------------------------------------------- song -> fields

def parse_song(song: str) -> Dict[str, Any]:
    """One song body -> its named fields.

    The non-empty part count drives the layout, exactly as the reference
    parsers do (`makeSong` in ireal-reader): empty legacy/optional fields
    collapse, so 7/8/9 parts each mean a fixed field order. The music field is
    still located by its sentinel, so a trailing field cannot shift it.
    """
    if SENTINEL not in song:
        raise CodecError("no music field (no 1r34LbKcu7 sentinel) in the song")
    parts = [p for p in re.split(r"=+", song) if p != ""]
    L = len(parts)
    mi = next((i for i, p in enumerate(parts) if p.startswith(SENTINEL)), None)
    if mi is None:
        raise CodecError("the music field is empty")

    title = parts[0] if mi > 0 else ""
    composer = parts[1] if mi > 1 else ""
    style = parts[2] if mi > 2 else ""
    key = parts[3] if mi > 3 else ""
    transpose = comp = ""
    bpm = reps = ""
    if L == 7:
        music, bpm, reps = parts[4], parts[5], parts[6]
    elif L == 8 and parts[4].startswith(SENTINEL):
        music, comp, bpm, reps = parts[4], parts[5], parts[6], parts[7]
    elif L == 8:
        transpose, music, bpm, reps = parts[4], parts[5], parts[6], parts[7]
    elif L >= 9:
        transpose, music, comp = parts[4], parts[5], parts[6]
        bpm, reps = parts[7], parts[8]
    else:
        # Fewer than the documented 7 parts: read around the sentinel without
        # inventing anything.
        music = parts[mi]
        if mi + 1 < L:
            bpm = parts[mi + 1]
        if mi + 2 < L:
            reps = parts[mi + 2]
    return {"title": title, "composer": composer, "style": style, "key": key,
            "transpose": transpose, "music": music, "comp": comp,
            "bpm": bpm, "reps": reps}


def parse_key(key: str) -> Tuple[str, bool]:
    """'Eb' -> ('Eb', False); 'F#-' -> ('F#', True); '' -> ('', False)."""
    k = (key or "").strip()
    minor = k.endswith("-")
    return (k[:-1] if minor else k), minor


# ------------------------------------------------ plain chart string -> bars

def detect_time(plain: str) -> str:
    m = re.search(r"T(\d\d)", plain)
    return _TIME_NAMES.get(m.group(1), "4/4") if m else "4/4"


def _split_alternates(chord: str) -> Tuple[str, Optional[str]]:
    """Peel trailing `(X...)` groups that are alternate chords, not qualities.

    An alternate chord starts with a note letter (`(Db^7/F)`); a quality group
    starts with a flat/sharp/digit (`7(b5)`, `7(#9)`). Anything that is not a
    note-led group stays in the chord string.
    """
    alts: List[str] = []

    def _drop(m: "re.Match[str]") -> str:
        inner = m.group(1)
        if inner[:1] in "ABCDEFG":
            alts.append(inner)
            return ""
        return m.group(0)

    base = re.sub(r"\(([^()]*)\)", _drop, chord)
    return base, (" ".join(alts) or None)


def _read_chord(part: str, i: int) -> Tuple[Optional[Cell], int, List[str]]:
    """Read one chord at `part[i]`. Returns (cell|None, new_i, marks)."""
    marks: List[str] = []
    ch = part[i]
    if ch in "QSUf":
        return None, i + 1, [ch]
    if ch == "p":
        return Cell(beat=0, chord="p"), i + 1, marks
    if ch == "x":
        return Cell(beat=0, chord="x"), i + 1, marks
    if ch == "r":
        return Cell(beat=0, chord="r"), i + 1, marks
    if ch == "n":                      # N.C. - never inside a quality
        return Cell(beat=0, chord="n"), i + 1, marks
    if ch not in "ABCDEFGW":
        # An unrecognised token becomes ONE unclear cell carrying the raw text,
        # never invented as a chord and never split into single characters.
        j = i
        while j < len(part) and part[j] not in _STOPS:
            j += 1
        tok = part[i:max(j, i + 1)]
        return None, max(j, i + 1), ["\x00" + tok]
    root = ch
    i += 1
    if i < len(part) and part[i] in "#b":
        root += part[i]
        i += 1
    qual = ""
    while i < len(part) and part[i] not in _STOPS:
        qual += part[i]
        i += 1
    if not set(qual) <= _ALLOWED:
        return None, i, ["\x00" + root + qual]
    chord, alt = _split_alternates(root + qual)
    return Cell(beat=0, chord=chord, alternate=alt), i, marks


def _scan_part(part: str, beat: int, cells: List[Cell],
               marks: List[str], unclear: List[str]) -> None:
    i = 0
    n = len(part)
    while i < n:
        ch = part[i]
        if ch in "sl":                     # chord-size switch
            i += 1
            continue
        if ch == "(":                      # a standalone alternate chord
            j = part.find(")", i)
            j = n if j < 0 else j
            alt = part[i + 1:j]
            if alt[:1] in "ABCDEFG" and cells:
                cells[-1].alternate = ((cells[-1].alternate + " " + alt).strip()
                                       if cells[-1].alternate else alt)
            i = j + 1
            continue
        cell, i2, mk = _read_chord(part, i)
        for x in mk:
            if x.startswith("\x00"):
                unclear.append(x[1:])
                cells.append(Cell(beat=beat, chord=x[1:], unclear=True))
            else:
                marks.append(x)
        if cell is not None:
            cell.beat = beat
            cells.append(cell)
        # Always make progress: an unrecognised character is consumed here.
        i = i2 if i2 > i else i + 1


def parse_plain(plain: str) -> Tuple[str, List[Dict[str, Any]], List[Bar]]:
    """A plain written chart string -> (time, sections, bars)."""
    time = detect_time(plain)
    sections: List[Dict[str, Any]] = []
    bars: List[Bar] = []
    last: Optional[Bar] = None
    pending_start = False
    cur_sec: Optional[str] = None
    for tok in re.split(r"([\[\]{}|Z])", plain):
        if tok == "":
            continue
        if tok in ("[", "]", "|"):
            continue
        if tok == "{":
            pending_start = True
            continue
        if tok == "}":
            if last is not None:
                last.repeat = "both" if last.repeat == "start" else "end"
            continue
        if tok == "Z":
            if last is not None:
                last.final = True
            continue
        # a measure body
        body = tok
        # Staff text is `<...>`; a time signature `T44` and an ending `N1` can
        # sit anywhere in the body, not only at its start. Pull all three out
        # wherever they appear; none of them can appear inside a real chord.
        rehearse: List[str] = re.findall(r"<[^>]*>", body)
        body = re.sub(r"<[^>]*>", " ", body)
        m_t = re.search(r"T(\d\d)", body)
        if m_t:
            time = _TIME_NAMES.get(m_t.group(1), time)
        body = re.sub(r"T\d\d", " ", body)
        ending = None
        m_n = re.search(r"N(\d)", body)
        if m_n:
            ending = int(m_n.group(1))
        body = re.sub(r"N\d", " ", body)
        section = None
        pi = 0
        L = len(body)
        while pi < L:
            c = body[pi]
            if c.isspace() or c == ",":
                pi += 1
                continue
            if c == "*" and pi + 1 < L and body[pi + 1].isalnum():
                section = body[pi + 1]
                cur_sec = section
                sections.append({"label": section, "bar": len(bars)})
                pi += 2
                continue
            if c in "SQfU":
                # A segno/coda/fermata/end marker can sit before a section
                # marker, so absorb it here and keep looking.
                rehearse.append(c)
                pi += 1
                continue
            if c == "Y":
                while pi < L and body[pi] == "Y":
                    pi += 1
                continue
            break
        cells: List[Cell] = []
        unclear: List[str] = []
        marks: List[str] = []
        beat = 0
        for group in body[pi:].split():
            made = len(cells)
            for part in group.split(","):
                if part == "":
                    continue
                _scan_part(part, beat, cells, marks, unclear)
            if len(cells) > made:          # only a group with a chord takes a beat
                beat += 1
        if not cells and section is None and ending is None and not rehearse:
            continue                        # an empty body makes no bar
        bar = Bar(section=cur_sec, cells=cells, ending=ending,
                  rehearsal=(" ".join(rehearse + marks) or None))
        if pending_start:
            bar.repeat = "start"
            pending_start = False
        bars.append(bar)
        last = bar
    if not bars:
        raise CodecError("the chart has no bars")
    return time, sections, bars


# -------------------------------------------------------------------- building

def build_chart(fields: Dict[str, Any]) -> Chart:
    plain = _expand(fields["music"])
    time, sections, bars = parse_plain(plain)
    key, minor = parse_key(fields.get("key", ""))
    tempo = 0
    try:
        tempo = int(str(fields.get("bpm") or "0").strip() or "0")
    except ValueError:
        tempo = 0
    return Chart(id=None, title=fields.get("title", ""),
                 composer=fields.get("composer", ""),
                 style=fields.get("style", ""), key=key, minor=minor,
                 tempo=tempo, time=time, sections=sections, bars=bars)


# -------------------------------------------------------------- the public API

def decode(text: str) -> Chart:
    """Exactly one chart. Raises CodecError for a playlist or a non-chart."""
    name, songs = decode_all(text)
    if len(songs) != 1:
        raise CodecError(
            f"this is a playlist with {len(songs)} songs, not a single chart; "
            f"export one song, or use decode_all")
    return songs[0]


def decode_all(text: str) -> Tuple[Optional[str], List[Chart]]:
    """A payload or URL -> (playlist name or None, [Chart])."""
    payload = normalize(text)
    if SENTINEL not in payload:
        raise CodecError("this is not an irealb:// chart: no 1r34LbKcu7 "
                         "sentinel anywhere in the payload")
    name, songs = split_payload(payload)
    out: List[Chart] = []
    for i, song in enumerate(songs):
        if not song.strip():
            continue
        try:
            out.append(build_chart(parse_song(song)))
        except CodecError as e:
            raise CodecError(f"song {i + 1} of {len(songs)}: {e}") from e
    if not out:
        raise CodecError("the payload holds no charts")
    return name, out


def render_plain(chart: Chart) -> str:
    """A chart model -> a plain written chart string the codec can re-read."""
    parts: List[str] = []
    tcode = _TIME_CODES.get(chart.time)
    if tcode:
        parts.append("T" + tcode)
    sec_list: Dict[int, List[str]] = {}
    for s in chart.sections:
        if isinstance(s, dict) and s.get("label"):
            try:
                sec_list.setdefault(int(s.get("bar") or 0), []).append(str(s["label"]))
            except Exception:
                pass
    prev_section: Any = object()
    for i, bar in enumerate(chart.bars):
        # The bar line opens the bar; the section letter, the ending number and
        # the cells all follow it, exactly as the written format has them.
        opening = "{" if bar.repeat in ("start", "both") else "|"
        here = sec_list.get(i)
        if here:
            for lab in here:
                opening += "*" + lab
            prev_section = here[-1]
        else:
            label = bar.section
            if label is not None and label != prev_section:
                opening += "*" + str(label)
                prev_section = label
        if bar.ending is not None:
            opening += "N" + str(bar.ending)
        cells: Dict[int, List[str]] = {}
        order: List[int] = []
        for c in bar.cells:
            if c.beat not in cells:
                cells[c.beat] = []
                order.append(c.beat)
            s = c.chord
            if c.alternate:
                for a in c.alternate.split():
                    s += "(" + a + ")"
            cells[c.beat].append(s)
        body = " ".join(",".join(cells[b]) for b in order)
        closing = ""
        if bar.rehearsal:
            body += " " + bar.rehearsal
        if bar.repeat in ("end", "both"):
            closing += "}"
        if bar.final:
            closing += "Z"
        parts.append(opening + body + closing)
        prev_section = bar.section
    return "".join(parts)


def encode_payload(chart: Chart) -> str:
    """A chart model -> the bare song body (no scheme, not percent-encoded)."""
    music = _compress(render_plain(chart))
    key = (chart.key or "") + ("-" if chart.minor else "")
    fields = [chart.title, chart.composer, "", chart.style, key, "",
              music, "", str(chart.tempo or 0), "0"]
    return "=".join(fields)


def encode(chart: Chart) -> str:
    """A chart model -> a full `irealb://` URL, per-field percent-encoded."""
    return "irealb://" + "=".join(urllib.parse.quote(f, safe="")
                                  for f in encode_payload(chart).split("="))
