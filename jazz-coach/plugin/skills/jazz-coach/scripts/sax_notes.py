"""Monophonic note transcription for an isolated sax stem (librosa pYIN + onset splitting)."""
import numpy as np

NOTE_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
SAX_RANGE_HZ = {"soprano": (200, 1400), "alto": (130, 950), "tenor": (95, 700), "baritone": (60, 470)}
TRANSPOSE = {"soprano": 2, "alto": 9, "tenor": 14, "baritone": 21}   # concert -> written, semitones up

def name(midi):
    return f"{NOTE_NAMES[midi % 12]}{midi // 12 - 1}"

def transcribe(y, sr, kind="tenor", hop=128, min_dur=0.045):
    import librosa
    lo, hi = SAX_RANGE_HZ.get(kind, (90, 1000))
    f0, voiced, prob = librosa.pyin(y, fmin=lo, fmax=hi, sr=sr, frame_length=2048, hop_length=hop)
    times = librosa.times_like(f0, sr=sr, hop_length=hop)
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0][: len(f0)]
    onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    onsets = set(librosa.onset.onset_detect(onset_envelope=onset_env, sr=sr, hop_length=hop, backtrack=False))
    gate = np.percentile(rms[voiced] if voiced.any() else rms, 10) * 0.5
    strong_onset = np.percentile(onset_env, 90)

    midi = np.where(voiced & (prob > 0.3) & (rms > gate), np.round(librosa.hz_to_midi(np.nan_to_num(f0, nan=1.0))), -1).astype(int)
    notes, cur, start, cents = [], -1, 0, []
    def close(end_i):
        if cur >= 0:
            d = times[end_i] - times[start]
            if d >= min_dur:
                notes.append({"start": float(times[start]), "dur": float(d), "midi": int(cur),
                              "cents": float(np.median(cents)) if cents else 0.0,
                              "rms": float(np.mean(rms[start:end_i])) if end_i > start else 0.0})
    for i, m in enumerate(midi):
        new_onset = (i in onsets and m >= 0 and cur == m and times[i] - times[start] > 0.08
                     and onset_env[min(i, len(onset_env) - 1)] > strong_onset)
        if m != cur or new_onset:
            # ignore 1-2 frame pitch blips inside a note
            if m >= 0 and cur >= 0 and m != cur and i + 2 < len(midi) and midi[i + 1] == cur and midi[i + 2] == cur:
                continue
            close(i)
            cur, start, cents = m, i, []
        if m >= 0 and not np.isnan(f0[i]):
            cents.append((librosa.hz_to_midi(f0[i]) - m) * 100)
    close(len(midi) - 1)
    # merge same-pitch fragments split by a tiny gap (false re-attacks from vibrato/noise)
    merged = []
    for n in notes:
        if merged and n["midi"] == merged[-1]["midi"] and n["start"] - (merged[-1]["start"] + merged[-1]["dur"]) < 0.03:
            merged[-1]["dur"] = n["start"] + n["dur"] - merged[-1]["start"]
        else:
            merged.append(n)
    notes = merged
    # drop notes the horn can't physically play (bleed from bass/piano/other horns): written low Bb3
    # (bari: low A3) up to about written F7 at the top of the altissimo
    tw = TRANSPOSE.get(kind, 0)
    low = 57 if kind == "baritone" else 58
    notes = [n for n in notes if low <= n["midi"] + tw <= 101]
    # drop quiet leftovers (bleed from bass/piano in the stem): far below the typical sax note level
    if notes:
        typical = np.median([n["rms"] for n in notes])
        notes = [n for n in notes if n["rms"] >= 0.3 * typical]
    return notes

def phrases(notes, gap=0.35):
    out, cur = [], []
    for n in notes:
        if cur and n["start"] - (cur[-1]["start"] + cur[-1]["dur"]) > gap:
            out.append(cur); cur = []
        cur.append(n)
    if cur:
        out.append(cur)
    return out

def describe_phrase(ph, offset, kind):
    """One line per phrase: concert names, written names for the player's horn, intervals, rhythm."""
    t0 = ph[0]["start"] + offset
    conc = " ".join(name(n["midi"]) for n in ph)
    wr = " ".join(name(n["midi"] + TRANSPOSE.get(kind, 0)) for n in ph)
    iv = [ph[i + 1]["midi"] - ph[i]["midi"] for i in range(len(ph) - 1)]
    durs = " ".join(f"{n['dur']:.2f}" for n in ph)
    return t0, conc, wr, iv, durs

def evaluate(notes, truth, tol=0.06):
    """Note-level precision/recall: onset within tol and exact pitch."""
    used, hit = set(), 0
    for t in truth:
        for i, n in enumerate(notes):
            if i not in used and abs(n["start"] - t["start"]) <= tol and n["midi"] == t["midi"]:
                used.add(i); hit += 1; break
    p = hit / max(len(notes), 1); r = hit / max(len(truth), 1)
    return {"precision": round(p, 2), "recall": round(r, 2), "f1": round(2 * p * r / max(p + r, 1e-9), 2),
            "n_pred": len(notes), "n_true": len(truth)}
