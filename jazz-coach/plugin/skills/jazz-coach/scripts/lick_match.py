"""Match transcribed phrases against the Weimar Jazz Database (456 transcribed solos, ODbL).

Matching is on interval sequences (transposition-independent). Each match reports how common the
pattern is across the corpus: common = shared jazz vocabulary, rare = close to a specific solo.
"""
import pickle, sqlite3, urllib.request
from collections import defaultdict
from pathlib import Path

WJD_URL = "https://jazzomat.hfm-weimar.de/download/downloads/wjazzd.db"
CACHE = Path.home() / ".cache" / "jazz-coach"
MIN_N, MAX_N = 4, 9          # intervals (5-10 notes) used to retrieve candidates

def get_db():
    CACHE.mkdir(parents=True, exist_ok=True)
    db = CACHE / "wjazzd.db"
    if not db.exists() or db.stat().st_size < 1_000_000:
        tmp = db.with_suffix(".part")
        urllib.request.urlretrieve(WJD_URL, tmp)          # download to a temp file, then swap in
        sqlite3.connect(tmp).execute("select count(*) from solo_info").fetchone()   # sanity check
        tmp.replace(db)
    return db

def build_index():
    idx_path = CACHE / f"wjd_index_{MIN_N}_{MAX_N}.pkl"
    if idx_path.exists():
        data = pickle.loads(idx_path.read_bytes())
        data["pitch"] = {m: [x[1] for x in v] for m, v in data["mel"].items()}
        return data
    con = sqlite3.connect(get_db())
    info = {r[0]: {"performer": r[1], "title": r[2], "instrument": r[3], "style": r[4], "key": r[5]}
            for r in con.execute("select melid, performer, title, instrument, style, key from solo_info")}
    mel = defaultdict(list)
    for melid, onset, pitch, bar, beat in con.execute(
            "select melid, onset, pitch, bar, beat from melody order by melid, onset"):
        mel[melid].append((onset, int(pitch), bar, beat))
    chords = defaultdict(list)
    for melid, onset, chord in con.execute("select melid, onset, chord from beats order by melid, onset"):
        if chord:
            chords[melid].append((onset, chord))
    index = defaultdict(list)                  # interval tuple -> [(melid, note_idx)]
    for melid, notes in mel.items():
        p = [n[1] for n in notes]
        iv = [p[i + 1] - p[i] for i in range(len(p) - 1)]
        for n in range(MIN_N, MAX_N + 1):
            for i in range(len(iv) - n + 1):
                index[tuple(iv[i:i + n])].append((melid, i))
    data = {"info": info, "mel": dict(mel), "chords": dict(chords), "index": dict(index)}
    idx_path.write_bytes(pickle.dumps(data))
    data["pitch"] = {m: [x[1] for x in v] for m, v in data["mel"].items()}
    return data

def chord_at(data, melid, onset):
    last = None
    for t, ch in data["chords"].get(melid, []):
        if t > onset:
            break
        last = ch
    return last

def _semi_global_edits(P, R):
    """Edit distance of P against any substring of R (free start/end in R)."""
    L, M = len(P), len(R)
    prev = [0] * (M + 1)                       # empty P matches anywhere for free
    for a in range(1, L + 1):
        cur = [a] + [0] * M
        for b in range(1, M + 1):
            cur[b] = min(prev[b - 1] + (P[a - 1] != R[b - 1]), prev[b] + 1, cur[b - 1] + 1)
        prev = cur
    return min(prev)

def match_phrase(data, midis, max_cands=3, max_hits_per_key=400):
    """Find solos containing this phrase, tolerating a missed/extra/wrong note.

    Candidates come from exact interval n-grams anywhere in the phrase; each candidate solo is then
    scored by aligning the whole (transposed) phrase against that spot, so one transcription slip
    doesn't send the match to the wrong solo.
    """
    P = list(midis); L = len(P)
    if L < MIN_N + 1:
        return {"candidates": [], "solos_matching": 0, "rarity": "too short to match"}
    iv = [P[i + 1] - P[i] for i in range(L - 1)]
    best = {}                                  # melid -> (edits, j_start, transpose)
    for n in range(min(MAX_N, len(iv)), MIN_N - 1, -1):
        for i in range(len(iv) - n + 1):
            key = tuple(iv[i:i + n])
            if len(set(key)) == 1 and abs(key[0]) <= 2:        # bare chromatic/whole-tone run
                continue
            for melid, j in data["index"].get(key, [])[:max_hits_per_key]:
                orig = data["pitch"][melid]
                shift = orig[j] - P[i]
                lo, hi = max(0, j - i - 3), min(len(orig), j - i + L + 3)
                e = _semi_global_edits([x + shift for x in P], orig[lo:hi])
                if melid not in best or e < best[melid][0]:
                    best[melid] = (e, max(0, j - i), shift)
    good = [(e, melid, j, sh) for melid, (e, j, sh) in best.items() if (L - e) >= 6 and e <= max(2, L // 4)]
    good.sort(key=lambda g: (g[0], data["info"][g[1]]["instrument"] not in ("ts", "as", "ss", "bs")))
    cands = []
    for e, melid, j, sh in good[:max_cands]:
        inf = data["info"][melid]
        onset = data["mel"][melid][min(j, len(data["mel"][melid]) - 1)][0]
        cands.append({"performer": inf["performer"], "title": inf["title"], "instrument": inf["instrument"],
                      "style": inf["style"], "at_sec": round(onset, 1), "chord_there": chord_at(data, melid, onset),
                      "notes_matched": L - e, "of": L, "fit": "exact" if e == 0 else f"{e} note(s) different"})
    k = len(good)
    rarity = ("no match in corpus" if k == 0 else "rare - close to a specific solo" if k <= 2
              else "uncommon" if k <= 8 else "common jazz vocabulary")
    return {"candidates": cands, "solos_matching": k, "rarity": rarity}
