#!/usr/bin/env python3
"""render_report.py - turn a jazz_coach output folder into one self-contained, styled HTML report.

  python3 render_report.py <out_dir>          -> <out_dir>/report.html

The page: a hero with key figures, a full-width timeline of the recording (loudness, sax sections, a pin
per timestamped comment), an audio player (full band / isolated sax) that every timestamp seeks, colour-
coded sections with confidence and dimension badges, filters, and the raw transcription.
"""
import base64, html, json, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

TS = re.compile(r"\[(\d{1,2}:\d{2}(?::\d{2})?)(?:\s*[-–]\s*(\d{1,2}:\d{2}(?::\d{2})?))?\]")
DIMS = ("Time", "Tone", "Articulation", "Ideas", "Harmony", "Vocabulary", "Interaction", "Technique",
        "Expression", "Intonation", "Soulfulness", "Form", "Style", "Rhythm", "Dynamics")
KINDS = [("verdict", "verdict"), ("sounds good", "good"), ("sounds bad", "bad"), ("could be better", "better"),
         ("unique", "unique"), ("tone", "tone"), ("time", "time"), ("solos", "solos"), ("gear", "gear"),
         ("band", "band"), ("practice", "plan"), ("re-listen", "relisten"), ("solo lines", "lines"), ("words to know", "glossary")]


def secs(ts):
    p = [int(x) for x in ts.split(":")]
    return p[-1] + 60 * p[-2] + (3600 * p[-3] if len(p) == 3 else 0)


CONF_RE = re.compile(r"[(\[]\s*\*{0,2}\s*(clear|likely|possible)\s*\*{0,2}\s*(?:[;,]\s*([^)\]]*))?[)\]]", re.I)
DIM_RE = re.compile(r"\(((?:%s)\b[^()]{0,80})\)" % "|".join(DIMS))
SF_RE = re.compile(r"\s*[-,;]?\s*style or flaw\??", re.I)


def mmss(t):
    t = int(t); return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def ts_plain(m):
    a = mmss(secs(m.group(1)))
    return a + (f"–{mmss(secs(m.group(2)))}" if m.group(2) else "")


def strip_meta(text):
    """Pull timestamps, dimension tags, confidence and style-or-flaw out of a point's text."""
    times, seen = [], set()
    for m in TS.finditer(text):
        k = secs(m.group(1))
        if k not in seen:
            seen.add(k); times.append([k, ts_plain(m)])
    conf = ""
    mc = CONF_RE.search(text) or re.search(r"\*\*(clear|likely|possible)\*\*", text, re.I)
    if mc:
        conf = mc.group(1).lower()
    dims, flag = [], bool(re.search(r"style or flaw", text, re.I))
    def dim(m):
        for part in re.split(r"\s*/\s*", SF_RE.sub("", m.group(1))):
            part = part.strip(" -")
            if part and part not in dims:
                dims.append(part)
        return ""
    t = DIM_RE.sub(dim, text)
    t = CONF_RE.sub(lambda m: f"({m.group(2).strip()})" if m.group(2) and m.group(2).strip() else "", t)
    t = re.sub(r"\*\*(clear|likely|possible)\*\*[;,]?", "", t, flags=re.I)
    t = re.sub(r"\(\s*style or flaw\??\s*\)", "", t, flags=re.I)
    # drop the leading cluster of timestamps (they become play buttons)
    t = re.sub(r"^\s*\*{0,2}\s*(?:\[[\d:]+(?:\s*[-–]\s*[\d:]+)?\]\s*(?:&|,|and|vs\.?)?\s*)+", "", t)
    t = re.sub(r"^\s*(?:[:*]\s*)*\*\*(?=\s|:|$)[:\s]*", "", t)            # orphan "**:**" left by the removals
    t = re.sub(r"^\s*:\s*", "", t)
    t = TS.sub(ts_plain, t)                                     # remaining times: plain text
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"\s+([.,;:])", r"\1", t)
    return re.sub(r"\s{2,}", " ", t).strip(), times, dims, conf, flag


def prose(t):
    """Markdown-ish text with metadata already removed -> clean inline HTML (no chips)."""
    codes = []
    def keep(m):
        codes.append(f'<span class="nn">{html.escape(m.group(1))}</span>')
        return f"\x00{len(codes) - 1}\x00"
    t = re.sub(r"`([^`]+)`", keep, t)
    t = html.escape(t, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<em>\1</em>", t)
    t = t.replace("**", "")
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], t)


def paras(t, per=2, cap=300):
    """Split prose into short paragraphs of about two sentences."""
    sents = [x for x in re.split(r"(?<=[.!?])\s+(?=[A-Z\"'(*])", t.strip()) if x]
    out, cur = [], ""
    longs = []
    for x in sents:                                   # break run-on sentences at arrows / semicolons
        longs += [y.strip() for y in re.split(r"\s+(?:→|->)\s+|;\s+(?=\w)", x)] if len(x) > cap else [x]
    sents = [y[0].upper() + y[1:] if y and y[0].islower() else y for y in longs if y]
    for x in sents:
        if cur and (cur.count(". ") + 1 >= per or len(cur) + len(x) > cap):
            out.append(cur); cur = x
        else:
            cur = f"{cur} {x}".strip()
    if cur:
        out.append(cur)
    return out


def plain(text):
    t, *_ = strip_meta(text)
    t = re.sub(r"`([^`]+)`", r"\1", t)
    return re.sub(r"\s+", " ", re.sub(r"\*\*|\*", "", t)).strip()


def kind_of(title):
    low = title.lower()
    for key, k in KINDS:
        if key in low:
            return k
    return "other"


def split_title(raw):
    t, subs = raw.strip(), []
    m = re.match(r"(.+?)\s+-\s+(.+)$", t)            # "Title (...) - with stamps"
    if m:
        t, subs = m.group(1).strip(), [m.group(2).strip()]
    m = re.match(r"(.+?)\s*\((.+)\)\s*$", t)          # "Title (detail)"
    if m:
        t, subs = m.group(1).strip(), [m.group(2).strip()] + subs
    sub = " - ".join(x for x in subs if not re.fullmatch(r"(with )?stamps", x, re.I))
    return t, re.sub(r"[,\s-]*with stamps$", "", sub, flags=re.I)


def point_html(text, kind, total, num=None, subs=()):
    """One observation -> a card: meta row, position strip, headline, short paragraphs, readings, Try this."""
    t, times, dims, conf, flag = strip_meta(text)
    try_txt = ""
    m = re.split(r"\*{0,2}\s*Try this:?\s*\*{0,2}:?", t, maxsplit=1)
    if len(m) == 2:
        t, try_txt = m[0].strip(), m[1].strip()
    readings = None
    m = re.search(r"\*?Style reading:?\*?:?\s*(.*?)\s*\*?Flaw reading:?\*?:?\s*(.*)$", t, re.S)
    if m:
        readings = (m.group(1).strip(), m.group(2).strip()); t = t[: m.start()].strip()
    why = ""
    m = re.split(r"\*{1,2}\s*Why it matters:?\s*\*{1,2}:?", t, maxsplit=1)
    if len(m) == 2:
        t, why = m[0].strip(), m[1].strip()
    head = ""
    m = re.match(r"^\*\*(.+?)\*\*[:.]?\s*(.*)$", t, re.S)
    if m and len(m.group(1)) < 140:
        head, t = m.group(1).strip().rstrip(":."), m.group(2)
    elif not head:
        first = paras(t, per=1)
        if first and len(first[0]) <= 120:
            head, t = first[0].rstrip("."), t[len(first[0]):].strip()
    h = [f'<article class="pt" data-conf="{conf}" style="--c:var(--k-{kind})">', '<div class="meta">']
    if num is not None:
        h.append(f'<span class="num">{num}</span>')
    h += [f'<button class="ts" data-t="{a}" type="button"><svg viewBox="0 0 10 10" aria-hidden="true"><path d="M2 1l7 4-7 4z" fill="currentColor"/></svg>{lab}</button>'
          for a, lab in times[:4]]
    h += [f'<span class="dm" data-d="{html.escape(d.split()[0].split("-")[0])}">{html.escape(d)}</span>' for d in dims]
    if flag:
        h.append('<span class="sf">style or flaw?</span>')
    if conf:
        h.append(f'<span class="cf {conf}" title="confidence">{conf}</span>')
    h.append("</div>")
    if times and total:
        h.append('<div class="pos" aria-hidden="true">' + "".join(
            f'<i style="left:{min(100, a / total * 100):.2f}%"></i>' for a, _ in times) + "</div>")
    if head:
        h.append(f"<h4>{prose(head)}</h4>")
    h += [f"<p>{prose(p)}</p>" for p in paras(t)]
    if why:
        h.append(f'<p class="why"><b>Why it matters</b>{prose(why)}</p>')
    if readings:
        h.append(f'<div class="read"><div><b>If it\'s style</b>{prose(readings[0])}</div><div><b>If it\'s a flaw</b>{prose(readings[1])}</div></div>')
    if subs:
        h.append('<ul class="sub">' + "".join(f"<li>{prose(strip_meta(x)[0])}</li>" for x in subs) + "</ul>")
    if try_txt:
        h.append(f'<div class="try"><b>Try this</b><p>{prose(try_txt)}</p></div>')
    h.append("</article>")
    snip = head or plain(t)
    if len(snip) > 120:
        snip = snip[:118].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return "".join(h), times, snip, dims


def md_blocks(lines, kind, pins, total, collect=None):
    """Markdown lines of one section -> cards (list items), short paragraphs, sub-headers, plan steps."""
    items, buf = [], []                       # items: ("p", text) | ("h3", title, sub) | ("li", text, num, [subs])
    num = 0
    for raw in lines:
        if not raw.strip() or raw.strip() in ("---", "***"):
            continue
        m = re.match(r"^(\s*)([-*•]|\d+[.)])\s+(.*)", raw)
        if raw.startswith("### "):
            items.append(("h3",) + split_title(raw[4:])); num = 0
        elif m and len(m.group(1).replace("\t", "  ")) < 2:
            num = num + 1 if m.group(2)[0].isdigit() else 0
            items.append(["li", m.group(3), num or None, []])
        elif m and items and items[-1][0] == "li":
            items[-1][3].append(m.group(3))
        elif items and items[-1][0] == "li" and raw.startswith("  "):
            items[-1][1] += " " + raw.strip()
        else:
            items.append(("p", raw.strip()))
    out = []
    if kind == "plan":                       # practice plan -> step cards
        step = 0
        for it in items:
            if it[0] == "h3":
                if step:
                    out.append("</div></div>")
                step += 1
                out.append(f'<div class="step"><div class="sn">{step}</div><div class="sb"><h4>{prose(it[1])}</h4>'
                           + (f'<p class="u">{prose(it[2])}</p>' if it[2] else ""))
            elif it[0] == "li":
                t = strip_meta(it[1])[0]
                m = re.match(r"^\*\*(.+?)\*\*:?\s*(.*)$", t, re.S)
                head, body = (m.group(1).rstrip(":"), m.group(2)) if m else ("", t)
                out.append('<div class="task">' + (f"<b>{prose(head)}</b>" if head else "") + "".join(f"<p>{prose(p)}</p>" for p in paras(body))
                           + ("<ul class=\"sub\">" + "".join(f"<li>{prose(strip_meta(x)[0])}</li>" for x in it[3]) + "</ul>" if it[3] else "") + "</div>")
            else:
                out += [f"<p>{prose(p)}</p>" for p in paras(strip_meta(it[1])[0])]
        if step:
            out.append("</div></div>")
        return "".join(out)
    for it in items:
        if it[0] == "h3":
            out.append(f'<h3>{prose(it[1])}{f"<small>{prose(it[2])}</small>" if it[2] else ""}</h3>')
        elif it[0] == "li":
            h, times, snip, dims = point_html(it[1], kind, total, it[2], it[3])
            out.append(h)
            if times and kind not in ("verdict", "plan", "glossary"):
                pins.append({"t": times[0][0], "k": kind, "x": snip})
            if collect is not None:
                collect.append({"k": kind, "head": snip, "t": times[0][0] if times else None, "dims": dims})
        else:
            t, times, dims, conf, flag = strip_meta(it[1])
            out += [f'<p class="lead">{prose(p)}</p>' for p in paras(t)]
    return "".join(out)


def parse_report(md, total=0):
    sections, pins, cur = [], [], None
    for line in md.splitlines():
        if line.startswith("## "):
            cur = {"raw": line[3:], "lines": []}; sections.append(cur)
        elif cur is not None:
            cur["lines"].append(line)
    out, points = [], []
    for i, s in enumerate(sections):
        title, sub = split_title(s["raw"])
        k = kind_of(title)
        n_before = len(pins)
        body = md_blocks(s["lines"], k, pins, total, points)
        short = re.split(r"[:]", title)[0].strip()
        out.append({"id": f"s{i}", "title": title, "short": short, "sub": sub, "kind": k, "html": body,
                    "n": len(pins) - n_before, "text": "\n".join(s["lines"])})
    return out, pins, points


GROUPS = {"Time": "Time & feel", "Rhythm": "Time & feel", "Articulation": "Articulation", "Tone": "Tone", "Intonation": "Tuning",
          "Ideas": "Ideas & solo shape", "Harmony": "Harmony", "Vocabulary": "Vocabulary", "Interaction": "Interaction & form",
          "Form": "Interaction & form", "Technique": "Technique", "Expression": "Expression", "Soulfulness": "Expression",
          "Dynamics": "Expression", "Style": "Vocabulary"}


def glance(sections, points, total):
    """At a glance: verdict quote, top keepers / fixes, strengths vs fixes by area."""
    v = next((s for s in sections if s["kind"] == "verdict"), None)
    quote = "".join(f"<p>{prose(p)}</p>" for p in paras(strip_meta(" ".join(l.strip() for l in v["text"].splitlines() if l.strip()))[0], per=2)) if v else ""
    def top(kinds, n=3):
        return [p for p in points if p["k"] in kinds][:n]
    def mini(p, label):
        tb = (f'<button class="ts" data-t="{p["t"]}" type="button"><svg viewBox="0 0 10 10" aria-hidden="true"><path d="M2 1l7 4-7 4z" fill="currentColor"/></svg>{mmss(p["t"])}</button>' if p["t"] is not None else "")
        return f'<div class="mini" style="--c:var(--k-{p["k"]})"><span class="ml">{label}</span><p>{prose(p["head"])}</p>{tb}</div>'
    keep = "".join(mini(p, "Keep") for p in top(("good", "unique")))
    fix = "".join(mini(p, "Fix" if p["k"] == "bad" else "Improve") for p in (top(("bad",)) + top(("better",)))[:3])
    tally = {}
    for p in points:
        if p["k"] not in ("good", "unique", "bad", "better"):
            continue
        for d in {GROUPS.get(x.split()[0].split("-")[0], None) for x in p["dims"]} - {None}:
            a = tally.setdefault(d, [0, 0])
            a[0 if p["k"] in ("good", "unique") else 1] += 1
    rows = sorted(tally.items(), key=lambda x: -(x[1][0] + x[1][1]))
    mx = max([max(v) for _, v in rows] or [1])
    chart = "".join(
        f'<div class="dv"><div class="l"><i style="width:{v[1] / mx * 100:.0f}%"></i><b>{v[1] or ""}</b></div><span>{html.escape(k)}</span>'
        f'<div class="r"><i style="width:{v[0] / mx * 100:.0f}%"></i><b>{v[0] or ""}</b></div></div>' for k, v in rows)
    return {"quote": quote, "keep": keep, "fix": fix, "chart": chart}


def envelope(src, n=480):
    try:
        import numpy as np
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "4000", "-f", "f32le", "-"],
                             capture_output=True, check=True).stdout
        y = np.frombuffer(raw, dtype=np.float32)
        if len(y) < n:
            return []
        b = len(y) // n
        r = np.sqrt((y[: b * n].reshape(n, b) ** 2).mean(1)) + 1e-6
        db = 20 * np.log10(r)
        lo, hi = np.percentile(db, 5), db.max()
        return [round(float(v), 3) for v in np.clip((db - lo) / max(hi - lo, 1e-6), 0, 1)]
    except Exception:
        return []


def encode(cmd_inputs, filt, out_mp3, kbps):
    cmd = ["ffmpeg", "-y", "-v", "error"] + cmd_inputs
    if filt:
        cmd += ["-filter_complex", filt, "-map", "[o]"]
    cmd += ["-vn", "-ac", "1", "-ar", "22050" if kbps > 32 else "16000", "-b:a", f"{kbps}k", str(out_mp3)]
    subprocess.run(cmd, check=True)
    return "data:audio/mpeg;base64," + base64.b64encode(out_mp3.read_bytes()).decode()


def audio_tracks(out, src, total, solo_lines):
    """Full mix + isolated sax on the gig timeline, sized to keep the page well under the 16 MB cap."""
    work = out / "work"
    stem = work / "sax_stem.wav"
    blocks = [(secs(a), secs(b), secs(c)) for a, b, c in
              re.findall(r"stem (\d+:\d+(?::\d+)?)-(\d+:\d+(?::\d+)?) = gig (\d+:\d+(?::\d+)?)", solo_lines)]
    n_tracks = 2 if (stem.exists() and blocks) else 1
    budget = 9_000_000                                   # base64 bytes for all audio
    kbps = int(min(48, budget / 1.34 * 8 / (n_tracks * max(total, 1)) / 1000))
    if kbps < 16 and n_tracks == 2:
        n_tracks, kbps = 1, int(min(48, budget / 1.34 * 8 / max(total, 1) / 1000))
    if kbps < 16:
        return None, None
    mix = encode(["-i", str(src)], None, work / "page_mix.mp3", kbps)
    sax = None
    if n_tracks == 2:
        try:
            import numpy as np, soundfile as sf
            y, sr = sf.read(str(stem), dtype="float32")
            if y.ndim > 1:
                y = y.mean(1)
            sr2 = 16000
            step = sr / sr2
            line = np.zeros(int(total * sr2) + sr2, dtype=np.float32)
            for s0, s1, g in blocks:
                seg = y[int(s0 * sr): int(s1 * sr)][:: max(1, int(round(step)))]
                a = int(g * sr2); line[a: a + len(seg)] = seg[: len(line) - a]
            tmp = work / "page_sax.wav"
            sf.write(str(tmp), line, sr2)
            sax = encode(["-i", str(tmp)], None, work / "page_sax.mp3", kbps)
        except Exception:
            sax = None
    return mix, sax


def stats(out, run, sections):
    get = lambda p: (out / p).read_text() if (out / p).exists() else ""
    ff, sl = get("form_facts.md"), get("solo_lines.md")
    st = []
    st.append(["Length", run.get("duration", ""), ""])
    m = re.search(r"Measured tempo: (\d+)", ff)
    if m:
        measured = int(m.group(1))
        verdict = next((s["text"] for s in sections if s["kind"] == "verdict"), "")
        felt = [int(x) for x in re.findall(r"(\d{2,3})\s*bpm", verdict) if abs(int(x) / measured - 2) < .15 or abs(int(x) / measured - .5) < .1]
        st.append(["Tempo", f"{felt[0] if felt else measured} bpm", f"code measured {measured}" if felt else "may be half or double"])
    m = re.search(r"about ([\d.]+) choruses", ff)
    if m:
        st.append(["Sax solo", f"{float(m.group(1)):.0f} choruses", "from section lengths"])
    m = re.search(r"Total transcribed notes: (\d+)", sl)
    if m:
        st.append(["Notes transcribed", m.group(1), "from the isolated sax"])
    m = re.search(r"(\d+) of (\d+) sustained notes", sl)
    if m:
        st.append(["Off-pitch long notes", f"{m.group(1)} of {m.group(2)}", ">25 cents from the band"])
    if run.get("chart"):
        lab = {"supported": "bars confirmed", "leaning": "bars: leaning, not confirmed",
               "not_provable": "bars not provable"}.get(run.get("chart_alignment", ""), "chord list only")
        st.append(["Changes", "your chart", lab])
    if run.get("cost_usd") is not None:
        st.append(["Cost", f"${run['cost_usd']:.2f}", run.get("model", "").split("/")[-1]])
    return [s for s in st if s[1]]


def solo_rows(sl):
    rows = []
    for line in sl.splitlines():
        m = re.match(r"\[(\d+:\d+(?::\d+)?)\] written: (.*?) \| concert: .*?(?:\| corpus: (.*))?$", line)
        if m:
            rows.append({"t": secs(m.group(1)), "ts": m.group(1), "notes": m.group(2),
                         "corpus": (m.group(3) or "").strip()})
    return rows


def render(out):
    out = Path(out)
    run = json.loads((out / "run.json").read_text()) if (out / "run.json").exists() else {}
    md = (out / "coaching_report.md").read_text()
    src = Path(run.get("src", ""))
    total = float(run.get("seconds") or 0)
    sections, pins, points = parse_report(md, total)
    eli = out / "coaching_report_eli15.md"
    simple, spins, spoints = parse_report(eli.read_text(), total) if eli.exists() else ([], [], [])
    sl = (out / "solo_lines.md").read_text() if (out / "solo_lines.md").exists() else ""
    sax_secs = json.loads((out / "sax_sections.json").read_text()) if (out / "sax_sections.json").exists() else []
    first_pass = [s for s in sax_secs if s.get("pass", 1) == 1] or sax_secs
    mix = sax = None
    env = []
    if src.is_file():
        env = envelope(src)
        mix, sax = audio_tracks(out, src, total, sl)
    data = {"title": run.get("tune") or Path(run.get("clip") or src.name).stem or "Coaching report", "me": run.get("me", ""),
            "date": run.get("date", ""), "total": total, "stats": stats(out, run, sections),
            "sections": [{k: s[k] for k in ("id", "title", "short", "sub", "kind", "html", "n")} for s in sections],
            "pins": pins, "env": env,
            "simple": [{k: x[k] for k in ("id", "title", "short", "sub", "kind", "html", "n")} for x in simple],
            "spins": spins, "glance": glance(sections, points, total),
            "sglance": glance(simple, spoints, total) if simple else None, "sax": [{"s": s["start"], "e": s["end"], "r": s["role"]} for s in first_pass],
            "rows": solo_rows(sl), "A": analytics(out, run, total)}
    tpl = (Path(__file__).resolve().parent / "report_template.html").read_text()
    page = (tpl.replace("__TITLE__", html.escape(data["title"]))
               .replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
               .replace("__MIX__", mix or "").replace("__SAX__", sax or ""))
    (out / "report.html").write_text(page)
    return out / "report.html"



# ================================================================ analytics ("By the numbers")

INSTR = {"ts": "tenor", "as": "alto", "ss": "soprano", "bs": "bari", "tp": "trumpet", "tb": "trombone", "cl": "clarinet",
         "p": "piano", "g": "guitar", "vib": "vibes", "cor": "cornet", "bcl": "bass clarinet", "ts-c": "tenor (C)"}


def _ensure_notes(out, run, sl):
    """Per-note data for this run; older runs without sax_notes.json get re-transcribed from the saved stem."""
    p = out / "sax_notes.json"
    if p.exists():
        return json.loads(p.read_text())
    stem = out / "work" / "sax_stem.wav"
    blocks = [(secs(a), secs(b), secs(c)) for a, b, c in
              re.findall(r"stem (\d+:\d+(?::\d+)?)-(\d+:\d+(?::\d+)?) = gig (\d+:\d+(?::\d+)?)", sl)]
    if not (stem.exists() and blocks):
        return []
    try:
        import librosa, sax_notes as sn
        y, sr = librosa.load(str(stem), sr=22050, mono=True)
        notes = []
        for s0, s1, g in blocks:
            for n in sn.transcribe(y[int(s0 * sr): int(s1 * sr)], sr, run.get("sax", "tenor")):
                n["start"] += g; notes.append(n)
        p.write_text(json.dumps(notes))
        return notes
    except Exception:
        return []


def _ensure_matches(out, notes, run):
    p = out / "solo_matches.json"
    if p.exists():
        return json.loads(p.read_text())
    if not notes:
        return []
    try:
        import lick_match as lm, sax_notes as sn
        data, res = lm.build_index(), []
        for ph in sn.phrases(notes):
            if len(ph) >= 6:
                t0, _, wr, _, _ = sn.describe_phrase(ph, 0, run.get("sax", "tenor"))
                m = lm.match_phrase(data, [n["midi"] for n in ph])
                res.append({"t": round(t0, 2), "written": wr, "n": len(ph), "rarity": m["rarity"],
                            "solos": m["solos_matching"], "candidates": m["candidates"]})
        p.write_text(json.dumps(res))
        return res
    except Exception:
        return []


def _pct(a, b):
    return round(100 * a / b) if b else 0


def analytics(out, run, total):
    sl = (out / "solo_lines.md").read_text() if (out / "solo_lines.md").exists() else ""
    notes = sorted(_ensure_notes(out, run, sl), key=lambda n: n["start"])
    matches = _ensure_matches(out, notes, run)
    A = {"cards": [], "matches": [], "players": [], "rarity": []}
    if not notes:
        return A
    import sax_notes as sn
    tw = sn.TRANSPOSE.get(run.get("sax", "tenor"), 0)
    W = [n["midi"] + tw for n in notes]

    # --- matches with famous solos
    order = {"rare - close to a specific solo": 0, "uncommon": 1, "common jazz vocabulary": 2}
    hit = [m for m in matches if m["candidates"]]
    for m in sorted(hit, key=lambda m: (order.get(m["rarity"], 3), m["t"])):
        A["matches"].append({"t": m["t"], "written": m["written"], "rarity": m["rarity"], "solos": m["solos"],
                             "c": [{"p": c["performer"], "ti": c["title"], "fit": c["fit"].replace("1 note(s)", "1 note").replace("note(s)", "notes"), "ch": c.get("chord_there") or "",
                                    "in": INSTR.get(c.get("instrument", ""), c.get("instrument", "")), "st": (c.get("style") or "").title()}
                                   for c in m["candidates"]]})
    cnt = {}
    for m in hit:
        for c in m["candidates"]:
            cnt[c["performer"]] = cnt.get(c["performer"], 0) + 1
    A["players"] = sorted(cnt.items(), key=lambda x: -x[1])[:8]
    rc = {}
    for m in matches:
        rc[m["rarity"]] = rc.get(m["rarity"], 0) + 1
    A["rarity"] = [[k, rc.get(k, 0)] for k in ("rare - close to a specific solo", "uncommon", "common jazz vocabulary", "no match in corpus")]
    top = ", ".join(p for p, _ in A["players"][:3])
    rare = [m for m in hit if m["rarity"].startswith("rare")]
    A["match_pro"] = (f"{len(hit)} of {len(matches)} phrases (6+ notes) share their interval shape with solos in the Weimar Jazz "
                      f"Database; {len(rare)} are close to one specific solo. Most frequent echoes: {top}." if matches else "")
    A["match_eli"] = (f"{len(hit)} of your {len(matches)} longer phrases use the same note shapes as famous recorded solos. "
                      f"The players you sound most like here: {top}. That's shared jazz language, not copying." if matches else "")

    # --- register
    zones = [("Below the horn's range (likely bleed)", -99, 57), ("Low (written Bb3-E4)", 58, 64), ("Middle (F4-E5)", 65, 76),
             ("Upper (F5-D6)", 77, 86), ("Palm keys (Eb6-F#6)", 87, 90), ("Altissimo (G6+)", 91, 200)]
    dur = sum(n["dur"] for n in notes)
    reg = []
    for name, lo, hi in zones:
        d = sum(n["dur"] for n, w in zip(notes, W) if lo <= w <= hi)
        if d or "bleed" not in name:
            reg.append([name, _pct(d, dur)])
    main = max(reg, key=lambda r: r[1])
    pk = next((r[1] for r in reg if r[0].startswith("Palm")), 0)
    al = next((r[1] for r in reg if r[0].startswith("Alt")), 0)
    A["cards"].append({"id": "register", "title": "Where on the horn you play", "type": "bars", "unit": "% of playing time",
                       "rows": reg,
                       "pro": f"Most time in the {main[0].split(' (')[0].lower()} register ({main[1]}%). Palm keys {pk}%, altissimo {al}%. "
                              f"Range used: written {sn.name(min(W))} to {sn.name(max(W))}.",
                       "eli": f"You spend most of your time in the {main[0].split(' (')[0].lower()} part of the horn. "
                              f"The very top notes (palm keys) are {pk}% of your playing{', and you never went above them' if not al else ''}."})

    # --- intonation
    import statistics as st
    centre = st.median(n.get("cents", 0) for n in notes)
    sus = [n for n in notes if n["dur"] >= 0.25]
    pts = [[round(n["start"], 1), round(n.get("cents", 0) - centre, 1), sn.name(n["midi"] + tw)] for n in sus]
    off = [p for p in pts if abs(p[1]) > 25]
    if pts:
        A["cards"].append({"id": "intonation", "title": "Tuning on long notes", "type": "scatter", "pts": pts,
                           "pro": f"{len(off)} of {len(pts)} sustained notes (0.25 s+) sit more than 25 cents from the band's tuning "
                                  f"centre; median absolute offset {round(st.median(abs(p[1]) for p in pts))} cents. Bends and scoops "
                                  f"count here, so check outliers by ear.",
                           "eli": f"{len(pts) - len(off)} of your {len(pts)} long notes were in tune with the band. Dots outside the "
                                  f"shaded strip are the ones to check (tap them to listen)."})

    # --- activity over time (density + loudness)
    b = 4.0
    nb = int(total // b) + 1
    dens, loud = [0.0] * nb, [0.0] * nb
    for n in notes:
        i = min(int(n["start"] // b), nb - 1)
        dens[i] += 1 / b
        loud[i] = max(loud[i], n.get("rms", 0))
    mx = max(loud) or 1
    loud = [round(v / mx, 3) for v in loud]
    dens = [round(v, 2) for v in dens]
    bi = max(range(nb), key=lambda i: dens[i])
    A["cards"].append({"id": "activity", "title": "How busy and how loud, over time", "type": "series", "bin": b,
                       "dens": dens, "loud": loud,
                       "pro": f"Busiest stretch {fmt(bi * b)}-{fmt(bi * b + b)} at {dens[bi]:.1f} notes/sec. Gaps in the line are "
                              f"rests or sections where the sax lays out. Loudness is the sax stem's peak level per 4 s, relative. "
                              f"At fast tempos many quick notes go uncaught, so compare the shape, not the exact numbers.",
                       "eli": f"The higher the line, the more notes you're cramming in. Your busiest moment is around {fmt(bi * b)}. "
                              f"Dips are where you breathe and leave space."})

    # --- phrases and space (robust to missed fast notes: gaps under 0.75 s stay inside a phrase)
    sax = json.loads((out / "sax_sections.json").read_text()) if (out / "sax_sections.json").exists() else []
    solo = [x for x in sax if x["role"] == "solo" and x.get("pass", 1) == 1] or [x for x in sax if x["role"] == "solo"]
    s0, s1 = (solo[0]["start"], solo[0]["end"]) if solo else (notes[0]["start"], notes[-1]["start"] + notes[-1]["dur"])
    sol = [n for n in notes if s0 <= n["start"] < s1] or notes
    phr = sn.phrases(sol, gap=0.75)
    plen = [p[-1]["start"] + p[-1]["dur"] - p[0]["start"] for p in phr]
    rests = [phr[i + 1][0]["start"] - (phr[i][-1]["start"] + phr[i][-1]["dur"]) for i in range(len(phr) - 1)]
    active = _pct(sum(plen), s1 - s0)
    big = sum(r >= 1 for r in rests)
    where = "solo" if solo else "playing"
    tiles = [[f"Of the {where} with the line moving", f"{active}%"], ["Clear rests (1 s+)", str(big)], ["Phrases", str(len(phr))],
             ["Avg phrase length", f"{st.mean(plen):.1f} s"], ["Longest phrase", f"{max(plen):.1f} s"],
             ["Notes caught per second", f"{len(sol) / max(s1 - s0, 1):.1f}"]]
    A["cards"].append({"id": "phrases", "title": "Phrasing and space", "type": "tiles", "tiles": tiles,
                       "pro": f"Across the {where} ({fmt(s0)}-{fmt(s1)}) the line is moving {active}% of the time, with {big} clear rests of "
                              f"1 s or more and phrases averaging {st.mean(plen):.1f} s. Gaps under 0.75 s count as part of a phrase, because "
                              f"the tracker misses fast notes; notes-per-second is a lower bound at quick tempos.",
                       "eli": f"In your {where} you're playing about {active}% of the time and take {big} real breathers (a second or more). "
                              f"Your phrases last about {st.mean(plen):.0f} seconds on average."})

    # --- intervals
    ivs = [abs(p[i + 1]["midi"] - p[i]["midi"]) for p in sn.phrases(notes, gap=0.35) for i in range(len(p) - 1)]
    cats = [("Repeated note", 0, 0), ("Step (1-2 semitones)", 1, 2), ("Small skip (3-4)", 3, 4), ("Leap (5-7)", 5, 7), ("Big leap (8+)", 8, 99)]
    irows = [[c, _pct(sum(lo <= v <= hi for v in ivs), len(ivs))] for c, lo, hi in cats]
    step = irows[1][1]; leap = irows[3][1] + irows[4][1]
    A["cards"].append({"id": "intervals", "title": "How your lines move", "type": "bars", "unit": "% of note-to-note moves", "rows": irows,
                       "pro": f"{step}% stepwise motion, {irows[2][1]}% small skips, {leap}% leaps of a 4th or more. A missed passing "
                              f"note turns two steps into one skip, so the real share of stepwise motion is probably a bit higher.",
                       "eli": f"{step}% of the time you move to a neighbouring note (like walking up or down stairs); "
                              f"{leap}% of the time you jump."})

    # --- pitch use (written pitch classes, weighted by time)
    pcw = [0.0] * 12
    for n, w in zip(notes, W):
        pcw[w % 12] += n["dur"]
    rows = [[sn.NOTE_NAMES[i], _pct(pcw[i], sum(pcw))] for i in range(12)]
    top3 = ", ".join(r[0] for r in sorted(rows, key=lambda r: -r[1])[:3])
    A["cards"].append({"id": "pitch", "title": "Which notes you lean on", "type": "bars", "unit": "% of playing time (written pitch)",
                       "rows": rows, "pro": f"Most time spent on written {top3}, a quick read on your tonal centres and favourite targets.",
                       "eli": f"The notes you hang on most are {top3} (as written for your horn)."})

    # --- per-chunk measurements
    ms = (out / "measurements.md").read_text() if (out / "measurements.md").exists() else ""
    mrows = [[a, b2, c] for a, b2, c in re.findall(r"- ([\d:]+-[\d:]+): dynamic range (\d+) dB.*?tempo (\d+) bpm", ms)]
    if mrows:
        A["cards"].append({"id": "chunks", "title": "Measured per 5-minute chunk", "type": "table", "head": ["Span", "Dynamic range", "Tempo (code)"],
                           "rows": [[a, f"{b2} dB", f"{c} bpm"] for a, b2, c in mrows],
                           "pro": "Dynamic range = loudest minus quiet parts (95th - 10th percentile) of the full mix. Tempo detection can lock to half or double time.",
                           "eli": "Dynamic range is how much louder the loud parts are than the soft parts. Small numbers mean everything sits at one volume."})
    A["caveat"] = (f"Computed by code from {len(notes)} notes transcribed from the isolated sax. Very short ornaments can be "
                   "missing and an odd bleed note can sneak in, so trust patterns over single notes.")
    return A


def fmt(t):
    t = int(round(t)); return f"{t // 60}:{t % 60:02d}"


if __name__ == "__main__":
    print(render(sys.argv[1]))
