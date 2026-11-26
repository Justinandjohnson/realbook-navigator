"""Encode a chart as an ``irealb://`` URL - the format, never vendor content.

The wire format (documented, and verified here against the vendor's own
published playlists) is one fixed record per song::

    title | composer | <legacy empty> | style | key | transpose |
    music | comp-style | bpm | repeats

``music`` is the chart's plain progression passed through three stages: the
three literal substitutions, a self-inverse 50-character block shuffle, and the
sentinel ``1r34LbKcu7``; the whole record is then percent-encoded.

Nothing here reads or needs a vendor file. The only thing taken from the vendor
is the *format*, which is public knowledge.
"""
from __future__ import annotations

from .model import TIME_TOK, ChartError, normalise

SENTINEL = "1r34LbKcu7"

# The format's literal substitutions, applied to the plain chart in this order.
_SUBS = (("   ", "XyQ"), (" |", "LZ"), ("| x", "Kcl"))

_REHEARSAL = {"Segno": "S", "Coda": "Q", "Fine": "<Fine>", "D.C.": "<D.C.>"}

# Characters the vendor leaves unescaped. Measured on the published playlists:
# only the alphanumerics and the field separator '=' stay literal - everything
# else, including '.' '-' '/' '_' and '~', is percent-encoded with a capital hex
# pair, so the output is byte-identical to the app's.
_UNRESERVED = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789=")


def percent_encode(text):
    """The format's percent-encoding: all but ``[A-Za-z0-9]``, upper-case hex."""
    out = []
    for ch in text:
        if ch in _UNRESERVED:
            out.append(ch)
        else:
            for byte in ch.encode("utf-8"):
                out.append("%%%02X" % byte)
    return "".join(out)


def obfusc50(text):
    """The format's self-inverse 50-character block shuffle.

    For each full 50-character chunk, mirror positions 0..4 with 45..49 and
    10..23 with 26..39; positions 5..9, 24..25 and 40..44 are untouched. A final
    short chunk is appended unchanged. Applying it twice restores the input.
    """
    out = []
    i, n = 0, len(text)
    while i < n:
        chunk = text[i:i + 50]
        if len(chunk) == 50:
            a = list(chunk)
            for k in range(5):
                a[k], a[49 - k] = a[49 - k], a[k]
            for k in range(14):
                a[10 + k], a[39 - k] = a[39 - k], a[10 + k]
            out.append("".join(a))
        else:
            out.append(chunk)
        i += 50
    return "".join(out)


def substitute(plain):
    """Apply the three literal substitutions to a plain chart.

    One measured rule beyond the three substitutions: when the chart does not
    end with a space, the final bar's trailing cell padding is written literally
    rather than folded to ``XyQ``. Verified over 2,221 of the vendor's 2,237
    published charts (byte-identical); see VERIFICATION.md.
    """
    out = plain
    for a, b in _SUBS:
        out = out.replace(a, b)
    if not plain.endswith(" "):
        i = max(plain.rfind(c) for c in "|[{")
        if i >= 0 and "   " in plain[i + 1:]:
            j = out.rfind("XyQ")
            if j > i:
                out = out[:j] + "   " + out[j + 3:]
    return out


def wrap_plain(plain):
    """The plain chart -> the ``music`` field (sentinel + shuffled payload)."""
    if not isinstance(plain, str) or not plain:
        raise ChartError("there is no chart to encode")
    return SENTINEL + obfusc50(substitute(plain))


# ------------------------------------------------------------------ model -> plain

def _cell_text(cell):
    t = cell["chord"]
    if cell.get("alternate"):
        t += ",(" + cell["alternate"] + ")"
    return t


def cells_text(cells, beats):
    """A bar's cells as the format's plain text.

    Chords separated by a space occupy separate cells; chords separated by a
    comma share one. A chord lasts as long as the room after it, so the padding
    is the beats until the next chord.
    """
    if not cells:
        return " "
    groups = []
    for cell in sorted(cells, key=lambda c: c["beat"]):
        if groups and groups[-1][0] == cell["beat"]:
            groups[-1][1].append(cell)
        else:
            groups.append((cell["beat"], [cell]))
    out = []
    for k, (beat, grp) in enumerate(groups):
        nxt = groups[k + 1][0] if k + 1 < len(groups) else beats + 1
        span = max(1, nxt - beat)
        token = ",".join(_cell_text(c) for c in grp)
        pad = span - 1 if k + 1 == len(groups) else max(1, span - 1)
        out.append(token + " " * pad)
    return "".join(out)


def to_plain(chart):
    """A chart -> the format's plain chord-progression string."""
    chart = normalise(chart)
    beats = chart["time"][0]
    ts = TIME_TOK[tuple(chart["time"])]
    parts = []
    for i, bar in enumerate(chart["bars"]):
        if i == 0:
            sep = "{" if bar["repeat"] == "open" else "["
        elif bar["repeat"] == "open":
            sep = "{"
        elif bar["section"]:
            sep = "["
        else:
            sep = "|"
        tok = sep
        if i == 0:
            tok = ts + tok
        rec = bar.get("rehearsal") or ""
        if rec:
            tok += _REHEARSAL.get(rec, "<%s>" % rec)
        if bar["section"]:
            tok += "*" + bar["section"]
        if bar["ending"]:
            tok += "N%d" % bar["ending"]
        tok += cells_text(bar["cells"], beats)
        if bar["repeat"] == "close":
            tok += "}"
        if bar["final"]:
            tok += "Z"
        parts.append(tok)
    return "".join(parts) + " "


# ------------------------------------------------------------------ the record

def record_body(chart, transpose="", comp="", bpm=None, repeats=0):
    """The 10-field record body (still un-escaped) for a chart."""
    chart = normalise(chart)
    music = wrap_plain(to_plain(chart))
    bpm = chart["tempo"] if bpm is None else bpm
    fields = [
        chart["title"],
        chart["composer"],
        "",                                # the legacy slot, always empty
        chart["style"],
        chart["key"] + ("-" if chart["minor"] else ""),
        str(transpose or ""),
        music,
        str(comp or ""),
        str(int(bpm or 0)),
        str(int(repeats or 0)),
    ]
    return "=".join(fields)


def to_irealb(chart, transpose="", comp="", bpm=None, repeats=0):
    """A chart -> a complete ``irealb://`` URL."""
    body = record_body(chart, transpose=transpose, comp=comp, bpm=bpm, repeats=repeats)
    return "irealb://" + percent_encode(body)
