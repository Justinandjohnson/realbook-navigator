"""Line the transcribed solo up against a tune's real changes - and only claim the
alignment when it beats chance.

Input: a changes file (from the RealBook bridge or typed from a lead sheet) with a
bar-by-bar layout, the transcribed notes (concert MIDI, gig time) and the solo window.

The test that keeps this honest: slide the chord grid to every start offset across
one chorus. If the best offset doesn't clearly beat the spread of the others (95th
percentile), the notes don't pin the bars down, and the report says so and forbids
bar-exact harmony claims. Melodies that sit in one key centre fit many offsets
equally well, so "not provable" is a common, correct answer.
"""
import json
import re

PC = {"C": 0, "C#": 1, "Db": 2 - 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "Fb": 4, "E#": 5, "F": 5,
      "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11, "Cb": 11, "B#": 0}
# written = concert + offset (pitch class only)
OFFSET = {"Eb": 9, "Bb": 2, "C": 0, "BassClef": 0,
          "alto": 9, "baritone": 9, "tenor": 2, "soprano": 2}
NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


def parse_chord(sym):
    """'F#-7b5' -> (root pc, chord tones, tensions) as intervals above the root."""
    s = sym.strip().replace("(", "").replace(")", "")
    m = re.match(r"^([A-G])([#b]?)(.*)$", s)
    if not m:
        return None
    root = PC[m.group(1) + m.group(2)] if (m.group(1) + m.group(2)) in PC else PC[m.group(1)]
    q = m.group(3).split("/")[0]
    ql = q.lower()
    maj7 = bool(re.search(r"(maj|ma|Δ|\^)", q, re.I)) or bool(re.match(r"^M\d", q))
    minor = q.startswith("-") or bool(re.match(r"^(min|mi|m)(?![aA])", q))
    if "sus" in ql:
        tones, ten = [0, 5, 7, 10], [2, 4, 9]
    elif "ø" in q or re.search(r"(-|m|min|mi)7?b5", ql):
        tones, ten = [0, 3, 6, 10], [2, 5, 8]
    elif re.search(r"(^o|dim|°)", q):
        tones, ten = [0, 3, 6, 9], [2, 5, 8, 11]
    elif minor and maj7:
        tones, ten = [0, 3, 7, 11], [2, 5, 9]
    elif minor:
        tones = [0, 3, 7, 9] if "6" in ql and "7" not in ql else [0, 3, 7, 10]
        ten = [2, 5, 9]
    elif maj7:
        tones, ten = [0, 4, 7, 11], [2, 6, 9]
    elif re.search(r"(7|9|11|13|alt)", ql):
        tones, ten = [0, 4, 7, 10], [1, 2, 3, 6, 8, 9]
    elif "6" in ql:
        tones, ten = [0, 4, 7, 9], [2, 6, 11]
    else:  # plain triad
        tones, ten = [0, 4, 7], [2, 6, 9, 11]
    return root, tones, ten


def grid(layout, chart_inst, t0, bpm, choruses):
    """Chord spans in gig seconds, concert root pitch classes."""
    bar = 240.0 / bpm
    off = OFFSET.get(chart_inst, 0)
    out, t = [], t0
    for _ in range(choruses):
        for sec in layout["form"]:
            for sym, bars in layout["sections"][sec]:
                p = parse_chord(sym)
                if p:
                    root, tones, ten = p
                    out.append((t, t + bars * bar, (root - off) % 12, tones, ten, sym, sec))
                t += bars * bar
    return out


def classify(notes, g):
    res = []
    j = 0
    for n in notes:
        while j < len(g) and g[j][1] <= n["start"]:
            j += 1
        if j >= len(g):
            break
        s, e, root, tones, ten, sym, sec = g[j]
        if not (s <= n["start"] < e):
            continue
        iv = (n["midi"] - root) % 12
        res.append((n, sym, sec, "chord" if iv in tones else "tension" if iv in ten else "outside", iv))
    return res


def _score(c):
    if not c:
        return -1.0
    return (sum(x[3] == "chord" for x in c) - sum(x[3] == "outside" for x in c)) / len(c)


W = 4  # search half-width in bars around the detected solo start (section edges are fuzzy)


def fit(changes, notes, solo_start, solo_end, bpm_candidates, min_dur=0.12):
    layout = changes["layout"]
    chart_inst = changes.get("instrument", "Eb")
    form_bars = sum(b for sec in layout["form"] for _, b in layout["sections"][sec])
    ns = sorted((n for n in notes if solo_start - 2 <= n["start"] <= solo_end + 2 and n.get("dur", 1) >= min_dur),
                key=lambda n: n["start"])
    if len(ns) < 24:
        return {"ok": False, "reason": f"only {len(ns)} usable solo notes - too few to test the alignment"}
    best, null = None, []
    for bpm in bpm_candidates:
        bar = 240.0 / bpm
        chorus = form_bars * bar
        choruses = int((solo_end - solo_start) / chorus) + 3
        # candidate starts: within W bars of the detected solo start (the real downbeat)
        k = 0
        while True:
            t0 = solo_start - W * bar + k * 0.05
            if t0 > solo_start + W * bar:
                break
            sc = _score(classify(ns, grid(layout, chart_inst, t0 - chorus, bpm, choruses)))
            if best is None or sc > best[0]:
                best = (sc, t0, bpm)
            k += 1
        # null: the SAME search (best of a +-W bar window) run around misaligned centres spread over
        # the chorus, so the real window is compared like for like (max vs max, not max vs single tries)
        def window_best(centre):
            b, k2 = -1.0, 0
            while True:
                tt = centre - W * bar + k2 * 0.1
                if tt > centre + W * bar:
                    return b
                b = max(b, _score(classify(ns, grid(layout, chart_inst, tt - chorus, bpm, choruses))))
                k2 += 1
        k = 0
        while k * bar < chorus:
            centre = solo_start + k * bar
            d = (centre - solo_start) % chorus
            if 2 * W * bar <= d <= chorus - 2 * W * bar:
                null.append(window_best(centre))
            k += 1
    null.sort()
    p95 = null[int(0.95 * (len(null) - 1))] if null else 1.0
    beats = sum(v < best[0] for v in null) / max(1, len(null))
    margin = best[0] - (sum(null) / len(null))
    supported = best[0] > p95 and margin >= 0.08
    leaning = (not supported) and best[0] > p95
    sc, t0, bpm = best
    c = classify(ns, grid(layout, chart_inst, t0 - (240.0 / bpm) * form_bars, bpm, int((solo_end - solo_start) / ((240.0 / bpm) * form_bars)) + 3))
    per = {}
    for n, sym, sec, kind, iv in c:
        d = per.setdefault(sym, {"chord": 0, "tension": 0, "outside": 0})
        d[kind] += 1
    return {"ok": True, "supported": supported, "leaning": leaning,
            "strength": "supported" if supported else "leaning" if leaning else "not_provable", "score": round(sc, 3), "null_p95": round(p95, 3),
            "null_mean": round(sum(null) / len(null), 3), "beats_null_share": round(beats, 3),
            "solo_downbeat": round(t0, 2), "bpm": bpm, "form_bars": form_bars,
            "notes_tested": len(c), "per_chord": per,
            "chord_tone_share": round(sum(x[3] == "chord" for x in c) / max(1, len(c)), 3),
            "outside_share": round(sum(x[3] == "outside" for x in c) / max(1, len(c)), 3)}


def mmss(t):
    t = max(0, int(round(t)))
    return f"{t // 60:02d}:{t % 60:02d}"


def layout_text(changes):
    lay = changes.get("layout")
    if not lay:
        return ""
    lines = [f"Form: {'-'.join(lay['form'])}" + (f" ({changes.get('form_note')})" if changes.get("form_note") else "")]
    for sec, items in lay["sections"].items():
        lines.append(f"  {sec} ({sum(b for _, b in items):g} bars): " + " | ".join(f"{s} x{b:g}" for s, b in items))
    return "\n".join(lines)


def facts_text(changes, result, player_kind):
    """The CHART FACTS block the prompts receive."""
    inst = changes.get("instrument", "Eb")
    same = OFFSET.get(inst, -1) == OFFSET.get(player_kind)
    head = [f"CHART FACTS (from the player's own lead sheet: {changes.get('source', 'lead sheet')}) - these chord "
            f"symbols are FACT and override anything remembered about the tune.",
            (f"Chord symbols are written for the {inst} edition" if inst != "unstated" else "Chord symbols")
            + (" - the same written pitch as the player's horn, so talk in these names." if same else
               " - pitch not stated: say whether you read them as concert or as the player's written pitch." if inst == "unstated" else
               f" - NOT the player's horn ({player_kind}); move them to the player's written pitch before naming notes.")]
    if changes.get("chords") and not changes.get("layout"):
        head.append("Chords in reading order (machine read, not bar by bar): " + " | ".join(changes["chords"]))
    lt = layout_text(changes)
    if lt:
        head.append(lt)
    if changes.get("notes"):
        head.append("Chart notes: " + changes["notes"])
    if not result:
        head.append("Bar alignment: not tested (no bar-by-bar layout or no solo notes). Never claim which bar or chord a "
                    "moment falls on; you may name the chords the tune contains.")
    elif not result.get("ok"):
        head.append(f"Bar alignment: not tested ({result['reason']}). Never claim which bar or chord a moment falls on.")
    elif result["supported"]:
        b = 240.0 / result["bpm"]
        head.append(f"Bar alignment: SUPPORTED. Running the same best-fit search around misaligned positions all over the chorus, the real fit (downbeat of "
                    f"the solo's first chorus at {mmss(result['solo_downbeat'])}, {result['bpm']:.0f} bpm, one bar = {b:.2f} s) "
                    f"beats {result['beats_null_share']:.0%} of those searches (score {result['score']} vs chance "
                    f"{result['null_mean']}, 95th pct {result['null_p95']}). You may say which chord a moment falls on, "
                    "as 'likely' (timing drifts a little within a chorus). "
                    f"Chord tones {result['chord_tone_share']:.0%}, outside notes {result['outside_share']:.0%} of "
                    f"{result['notes_tested']} notes. Per chord (chord/tension/outside): "
                    + "; ".join(f"{k} {v['chord']}/{v['tension']}/{v['outside']}" for k, v in result["per_chord"].items()))
    elif result.get("leaning"):
        b = 240.0 / result["bpm"]
        head.append(f"Bar alignment: LEANING, NOT CONFIRMED. The real fit (first-chorus downbeat at "
                    f"{mmss(result['solo_downbeat'])}, {result['bpm']:.0f} bpm, one bar = {b:.2f} s) beats "
                    f"{result['beats_null_share']:.0%} of the same searches run at misaligned positions, but only by a small "
                    f"margin (score {result['score']} vs chance {result['null_mean']}). You may say which chord a moment "
                    "falls on ONLY as 'possible' and never build a main point on it. Prefer claims that don't need the bar: "
                    "the tune's real chords, which recurring notes are chord tones of its main chords, practice on the changes.")
    else:
        head.append(f"Bar alignment: NOT PROVABLE. Running the same best-fit search around misaligned positions all over the "
                    f"chorus, the real fit (score {result['score']}) does not clearly beat them (chance {result['null_mean']}, "
                    f"95th pct {result['null_p95']}) - the lines sit in one key centre, so the notes can't pin down the "
                    "bars. Do NOT state which chord any timestamp falls on. You MAY: name the tune's real chords, say which "
                    "of the player's recurring notes are chord tones of the tune's main chords, and give practice on the "
                    "real changes.")
    return "\n".join(head)


def load_changes(path):
    """JSON (bridge output or hand-made layout) or plain text."""
    txt = open(path).read()
    try:
        d = json.loads(txt)
    except Exception:
        return {"source": str(path), "instrument": "unstated", "notes": txt.strip()}
    if "layout" in d:
        lay = d["layout"]
        for sec, items in lay["sections"].items():
            lay["sections"][sec] = [(str(s), float(b)) for s, b in items]
        missing = [s for s in lay["form"] if s not in lay["sections"]]
        if missing:
            raise ValueError(f"form names sections that aren't defined: {missing}")
    return d
