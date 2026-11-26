#!/usr/bin/env python3
"""
jazz_coach.py - timestamped coaching for a jazz saxophonist from a video or audio clip.

Every step uses Gemini 4 Argon through OpenRouter (picked in a head-to-head vs
Gemini 3.8 Flash: ~3x more timestamped observations, equal-or-better at catching
planted glitches).

  1. ffmpeg pulls the audio out of any video/audio file -> mono MP3.
  2. LISTEN: the clip is cut into chunks (default 5 min, 15 s overlap). Argon hears
     each chunk --passes times (default 2) with the jazz-sax prompt.
  3. MEASURE: librosa computes dynamics, tempo and rough intonation, because the
     models are unreliable on hard numbers.
  4. COACH: Argon gets every pass's notes + the measurements + the player's gear +
     the audio itself (when it fits) and writes the report. Observations heard in
     only one pass are treated as "possible", not fact.

OpenRouter facts this relies on: audio is sent base64 in chat/completions as
{"type":"input_audio","input_audio":{"data":..,"format":"mp3"}}, no URLs; Google
caps inline requests at 20 MB, so every request here stays under ~18 MB.

Key lookup order: --key-file, $OPENROUTER_API_KEY, ~/.config/jazz-coach/openrouter_key.

  python3 jazz_coach.py clip.mov --me "tenor sax, quartet" --gear gear.txt
"""
import argparse, base64, json, os, re, subprocess, sys, time
from pathlib import Path

import requests

MODEL = "google/gemini-4-argon"
OR_URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_B64_BYTES = 18 * 1024 * 1024
KEY_FILE_DEFAULT = Path.home() / ".config" / "jazz-coach" / "openrouter_key"

# ================================================================ helpers

def log(msg):
    print(f"[jazz-coach] {msg}", file=sys.stderr, flush=True)

def ffprobe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        sys.exit(f"Can't read {path} - is it an audio/video file? ffprobe said: {r.stderr.strip()[:200]}")

def has_audio(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                        "stream=index", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return bool(r.stdout.strip())

def extract_audio(src, dst):
    """Pull the first decodable audio track out of any video/audio file into a stereo WAV.
    iPhone videos carry an extra spatial-audio track ffmpeg can't decode; ffmpeg would pick it by default."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index,codec_name",
                        "-of", "csv=p=0", str(src)], capture_output=True, text=True)
    streams = [l.split(",") for l in r.stdout.split() if l]
    for idx, codec in sorted(streams, key=lambda x: x[1] in ("unknown", "")):
        res = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-map", f"0:{idx}", "-vn", "-ac", "2",
                              "-ar", "44100", str(dst)], capture_output=True, text=True)
        if res.returncode == 0 and Path(dst).exists() and Path(dst).stat().st_size > 10000:
            return dst
    sys.exit(f"Couldn't decode any audio track in {src}.")

def to_mp3(src, dst, start=None, length=None, kbps=64):
    cmd = ["ffmpeg", "-y", "-v", "error"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(src), "-vn"]
    if length is not None:
        cmd += ["-t", f"{length:.3f}"]
    cmd += ["-ac", "1", "-ar", "16000" if kbps <= 32 else "22050", "-b:a", f"{kbps}k", str(dst)]
    subprocess.run(cmd, check=True)

def mmss(seconds):
    seconds = int(round(max(seconds, 0)))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"

def parse_ts(ts):
    parts = [int(p) for p in str(ts).strip().split(":")]
    return parts[-1] + 60 * parts[-2] + (3600 * parts[-3] if len(parts) == 3 else 0)

TS_RE = re.compile(r"\[(\d{1,2}:\d{2}(?::\d{2})?(?:\s*[-–]\s*\d{1,2}:\d{2}(?::\d{2})?)?)\]")

def shift_timestamps(text, offset):
    def repl(m):
        return "[" + "-".join(mmss(parse_ts(t) + offset) for t in re.split(r"\s*[-–]\s*", m.group(1))) + "]"
    return TS_RE.sub(repl, text)

def last_json_block(text):
    for b in reversed(re.findall(r"```json\s*(.*?)```", text or "", re.S)):
        try:
            return json.loads(b)
        except json.JSONDecodeError:
            continue
    return {}

def strip_json_blocks(text):
    return re.sub(r"```json\s*.*?```", "", text or "", flags=re.S).strip()

def load_key(key_file):
    for cand in (key_file, None, KEY_FILE_DEFAULT):
        if cand is None:
            k = os.environ.get("OPENROUTER_API_KEY", "").strip()
        else:
            p = Path(cand).expanduser()
            k = p.read_text().strip() if p.is_file() else ""
        if k:
            return k
    sys.exit("NO_KEY: set OPENROUTER_API_KEY, pass --key-file, or save the key to "
             f"{KEY_FILE_DEFAULT}  (get one at https://openrouter.ai/keys)")

# ================================================================ OpenRouter

class OpenRouter:
    def __init__(self, key):
        self.key, self.spent = key, 0.0

    def ask(self, prompt, audio_path=None, tries=4, timeout=900):
        content = [{"type": "text", "text": prompt}]
        if audio_path:
            b64 = base64.b64encode(Path(audio_path).read_bytes()).decode()
            if len(b64) > MAX_B64_BYTES:
                raise ValueError(f"{audio_path} is {len(b64) / 1e6:.1f} MB base64 - too big for one request")
            content.append({"type": "input_audio", "input_audio": {"data": b64, "format": "mp3"}})
        body = {"model": MODEL, "messages": [{"role": "user", "content": content}],
                "temperature": 0.4, "usage": {"include": True}}
        headers = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
                   "X-Title": "jazz-coach"}
        for i in range(tries):
            try:
                r = requests.post(OR_URL, headers=headers, json=body, timeout=timeout)
                data = r.json()
                if r.status_code != 200 or "error" in data:
                    err = data.get("error", data)
                    msg = err.get("message", "") if isinstance(err, dict) else str(err)
                    if r.status_code == 402:
                        sys.exit(f"NO_CREDITS: OpenRouter says: {msg}  -> add credits at https://openrouter.ai/settings/credits")
                    if r.status_code == 401:
                        sys.exit("BAD_KEY: OpenRouter rejected the API key.")
                    if 400 <= r.status_code < 500 and r.status_code not in (408, 429):
                        sys.exit(f"REQUEST_REJECTED: OpenRouter HTTP {r.status_code}: {msg[:300]}")
                    raise RuntimeError(f"HTTP {r.status_code}: {msg[:300]}")
                self.spent += float((data.get("usage") or {}).get("cost") or 0)
                return data["choices"][0]["message"]["content"] or ""
            except (requests.RequestException, RuntimeError, KeyError, ValueError) as e:
                if i == tries - 1:
                    raise
                log(f"  retry in {5 * 2 ** i}s: {str(e)[:160]}")
                time.sleep(5 * 2 ** i)

# ================================================================ prompts (jazz-sax)

GUIDE_PATH = Path(__file__).resolve().parent.parent / "references" / "jazz_listening_guide.md"
GUIDE = GUIDE_PATH.read_text() if GUIDE_PATH.is_file() else ""

GROUND_RULES = f"""Ground rules:
- The saxophone player described below is the subject. Spend about 80% of your attention on them.
- Also judge the other musicians, but ONLY in relation to the saxophonist and the whole sound: how
  they support, push, crowd, answer or ignore the sax. Keep that to about 20%.
- Judge using the LISTENING GUIDE below: its order of listening, its dimensions, its tone vocabulary,
  its swing/intonation facts and its evidence standard. Do not use criteria it contradicts
  (e.g. don't call straighter eighths at fast tempos a flaw, or deliberate bends out of tune).
- Every claim needs a timestamp in square brackets, e.g. [02:14] or [02:14-02:40], a dimension tag
  like (Time) or (Tone), the concrete thing you heard, and a confidence word (clear/likely/possible).
- If you can't hear something clearly (sax buried, crowd noise, off-mic), say so. Never invent.
- Be frank. Specific praise and specific problems. No generic "practice more", no empty adjectives.
- CALIBRATION. "clear" is only for unmistakable problems: a squeak or cracked note, a note that clashes
  with the changes and doesn't resolve, the time falling away from the band, or intonation the
  measurements confirm. Smears, ghosted or swallowed notes, scoops, cries, growls, dense lines, a loud
  dynamic on a burning up-tempo tune - these can be deliberate style. Label them "(style or flaw?)",
  give both readings, and treat one as a problem only if it repeats AND hurts the music.
- Calibrate to the level you hear. If the playing is professional-level, say so plainly. Never invent
  problems to fill a section - "nothing significant here" is a valid answer for any section.
- FORM FACTS (when given) are computed from measured section lengths and tempo. Use them for chorus
  counts and bar counts. If your memory of the tune disagrees, say so and trust the measurements.

=== LISTENING GUIDE ===
{{GUIDE}}
=== END GUIDE ==="""
GROUND_RULES = GROUND_RULES.replace("{GUIDE}", GUIDE)

def listen_prompt(me, clip_len, tune=None):
    return f"""{GROUND_RULES}

The player: {me}.{(" The player says the tune(s): " + tune + ".") if tune else ""}
This clip is {mmss(clip_len)} long and starts at [00:00]. Use timestamps from the start of this clip.

First orient yourself (guide section 1): style, tempo feel, form, tune if recognizable - one short paragraph.

Write markdown with these headers:
### Orientation (style, tempo feel, form, tune guess + confidence)
### What happens (sax role in this clip, with stamps)
### Sounds good (specific moments worth keeping)
### Sounds bad or shaky (intonation, time, squeaks, cracked notes, rushed/dragged lines, breath)
### Could be better (phrasing, dynamics, articulation, note choice, space, ending phrases)
### Tone in this clip (bright/dark, core, low vs high register consistency, vibrato)
### Signature moments (anything that sounds personal or distinctive)
### The band around the sax (bass, drums, piano/guitar, others: how each helped, pushed, crowded or ignored the sax; balance; with stamps - keep it short)
If the sax barely plays, say so in one line, still give Orientation, and skip the rest.

End with exactly one fenced JSON block:
```json
{{"sax_sections": [{{"start": "MM:SS", "end": "MM:SS", "role": "head|solo|backgrounds|trading|intro/outro|other"}}]}}
```"""

def lines_prompt(me, kind, tune, solo_lines, has_audio, form="", chart=False):
    tune_line = (f"The tune is {tune or 'given in CHART FACTS'}. Its real chord changes are in CHART FACTS below, taken from "
                 "the player's own lead sheet - use them as fact, never your memory of the tune. Follow the CHART FACTS "
                 "rule on bar alignment exactly: it says whether you may name the chord under a timestamp." if chart else
                 f"The player says the tune is: {tune}. State the standard changes and key you assume for it and judge "
                 "the lines against them. Changes and form recalled from memory are at most 'likely', never 'clear' - "
                 "check them against the FORM FACTS and say if they disagree." if tune else
                 "The tune wasn't given. Infer the key/tonal centre (and the tune, if the lines or corpus matches make it "
                 "clear), say how confident you are, and keep harmonic claims proportionate to that confidence.")
    audio_line = ("The isolated saxophone stem is attached - listen to it to sanity-check the transcription."
                  if has_audio else "")
    return f"""{GROUND_RULES}

You are a jazz saxophone teacher reading an automatic transcription of this player's lines.
The player: {me} ({kind} sax). {tune_line} {audio_line}

About the transcription (facts, not guesses):
- Made by isolating the sax with Demucs and pitch-tracking it. Very short ornaments (under ~50 ms) are
  often missing, and an occasional extra note can come from piano/bass bleed. Don't build a claim on a
  single odd note; patterns across several notes or phrases are trustworthy.
- The transcription is the ONLY source of truth for pitches. Do not re-transcribe or "correct" notes by
  ear from the attached audio - listening models are unreliable at exact pitches (research shows large
  accuracy drops from symbolic to audio input). Use the audio only for what notes can't show: tone,
  articulation, feel, and whether a section actually contains sax. Map stem time to gig time with the
  stitch list below and always report GIG time.
- "written" names are for the player's horn (what they'd see on the page); "concert" names are what the
  band hears. Talk to the player in WRITTEN names, and give concert in brackets when it helps.
- Corpus matches come from the Weimar Jazz Database (456 transcribed solos by major players), matched by
  interval shape, so they're transposition-independent. "exact" = same intervals; "1 note different"
  usually means a transcription slip or a small variation. "common jazz vocabulary" = many players use it;
  "rare" = close to a specific solo. Corpus matches are your EVIDENCE for connections to famous players.
  Only mention a famous lick from your own memory if you're confident, and label it "(from memory, not
  corpus-verified)". A match shows the line shares a shape with that solo - never claim the player learned
  it there or that a match "proves" anything about their ear.

FORM FACTS (measured):
{form or "(not available)"}

TRANSCRIBED PHRASES (gig time, written, concert, intervals in semitones, note lengths in seconds,
intonation and corpus matches):
{solo_lines}

Write markdown using EXACTLY these headers and nothing else (no extra orientation or band sections - the main
report covers the band):
## Your solo lines, note by note
### Assumed changes and form (key, form, chorus count - checked against FORM FACTS, with confidence)
### What you're playing harmonically (chord tones, guide tones on the changes, tensions, outside notes and how they resolve)
### Devices and vocabulary you use (arpeggios, enclosures, chromatic approach notes, bebop-scale passing tones, digital patterns, sequences, blues inflections - each with stamps)
### Your recurring ideas (interval shapes or rhythms you return to; cite every stamp where it recurs - say whether that's motivic development or a habit)
### Connections to the tradition (corpus matches: which players and solos your lines echo, what chord they played it over, and whether that's shared vocabulary or close to a specific solo)
### Lines to steal or build next (3-5 concrete assignments: e.g. learn the matched passage from the named solo, take your line at [mm:ss] through 12 keys, add a target note on beat 1 of bar X)

Use the evidence standard: [timestamp] (Dimension) what the notes show -> why it matters, with a confidence word.
FORMAT FOR EVERY POINT (the report is rendered as cards, so this matters):
- One bullet per point, starting: [mm:ss] (Dimension) **A plain headline of 3-8 words.**
- Then the explanation in 2-4 short sentences (under ~25 words each). Put the confidence word in round brackets,
  e.g. (clear), at the end of the first sentence. No run-on sentences, no arrows.
- If there is something concrete to do, end the bullet with: **Try this:** one specific action.
- For "(style or flaw?)" points, give the two readings as "*Style reading:* ..." and "*Flaw reading:* ..."."""

def coach_prompt(me, gear, notes, measures, has_audio, passes, lines="", form=""):
    audio_line = ("The recording is attached so you can re-check anything before you commit to it."
                  if has_audio else "You do NOT have the audio; rely on the notes and measurements.")
    consensus = ""
    if passes > 1:
        consensus = f"""
The notes come from {passes} independent listening passes per clip. Treat an observation as solid
only if more than one pass reports it (or you confirm it in the attached audio). Anything heard in a
single pass is "possible" - leave it out or label it as such. Listening models are inconsistent, so
this filter matters."""
    lines_block = ("Note-by-note analysis of the transcribed solo lines (from the isolated sax stem; use it for the "
                   "Solos section and the practice plan):\n" + lines) if lines else ""
    return f"""{GROUND_RULES}

You are a frank, experienced jazz saxophone teacher and festival adjudicator writing one coaching report
for this player. Keep about 80% of the report on the saxophonist; the band appears only in relation to them.
The player: {me}. {audio_line}
{consensus}
Their current gear (from them; trust it, don't invent anything they didn't list):
{gear or "(not provided - give gear advice as 'what to try' without assuming their setup)"}

FORM FACTS (measured from section lengths and tempo):
{form or "(not available)"}

Listening notes (timestamps already in full-recording time):
{notes}

Signal measurements (computed by code, not by you; pitch numbers come from the full mix, so treat
them as weak evidence and say when they disagree with what you hear; prefer them over any model's
tempo guess):
{measures or "(not computed)"}

{lines_block}

Write the report in markdown using exactly these headers:
## The verdict (3-4 sentences, honest - including the overall level you hear)
## What sounds good (keep doing this) - with stamps
## What sounds bad (fix first) - ranked by how much it hurts the music, with stamps
## Could be better
## What's unique about you - the sound/ideas that are yours; protect these
## Tone: where you are and how to get closer to your natural sound
   (embouchure, air, voicing/overtones, long tones; tie each to moments heard)
## Time & articulation (swing feel, rushing/dragging, laid-back vs locked, articulation habits - per the guide's swing facts)
## Solos: concrete upgrades (motivic development, story arc/pacing, space, rhythmic variety, harmony/changes, vocabulary)
## Gear: what to change, if anything
   For each: what you heard that motivates it, the specific direction (reed strength/cut,
   mouthpiece baffle/chamber/tip, ligature), why it moves toward their natural sound, and
   the cheapest test first. If gear isn't the problem, say so plainly.
## The band around you (short: how the rhythm section supported, pushed or crowded you; what to ask of them or listen for next gig)
## 4-week practice plan (daily ~45 min: exact exercises, tempos, tunes, what to record)
## Moments to re-listen to (stamps + what to listen for)

Every point keeps the guide's evidence standard: [timestamp] (Dimension) what was heard -> why it matters, with a
confidence word. Tone comments must use the guide's tone vocabulary and name the register.
FORMAT FOR EVERY POINT (the report is rendered as cards, so this matters):
- One bullet per point, starting: [mm:ss] (Dimension) **A plain headline of 3-8 words.**
- Then the explanation in 2-4 short sentences (under ~25 words each). Put the confidence word in round brackets,
  e.g. (clear), at the end of the first sentence. No run-on sentences, no arrows.
- If there is something concrete to do, end the bullet with: **Try this:** one specific action.
- For "(style or flaw?)" points, give the two readings as "*Style reading:* ..." and "*Flaw reading:* ..."."""

def eli15_prompt(report):
    return f"""Turn this jazz saxophone coaching report into an "explain it like I'm 15" version. The reader is the
player it's about. They should understand every line in one read and know exactly what to do next.

Hard limits:
- At most 1,800 words in total. At most 3 points per section - pick the ones that matter most. The practice plan gets
  at most 5 steps. "## Your solo lines, note by note" becomes at most 4 points total, with no "### " subheaders.
- Every point uses exactly this shape, as one bullet:
  - [mm:ss] (Dimension) **Plain headline in 3-8 words.** One or two short sentences: what happened and why it matters. **Try this:** one concrete thing to do, practise or listen for.
- Sentences under about 20 words. No cents numbers (say "a little flat"), no strings of note names, no concert-pitch
  brackets, no chord symbols unless you explain them. At most one note name per point, with a plain gloss
  ("written high F#, near the top of the horn").
- Music words are fine, but explain each one in a few plain words in brackets the first time it appears.

Keep:
- Every "## " section header exactly as written, same order (and nothing else as a header).
- The [mm:ss] or [mm:ss-mm:ss] timestamps exactly as written (they're clickable). Keep at least one per point.
- Each point's confidence word in brackets exactly - "(clear)", "(likely)" or "(possible)" - placed at the end of its
  first sentence, plus "(style or flaw?)" where the original has it.
- The same facts and the same verdict. Don't soften real problems, don't invent new ones, keep the praise.
- Warm, frank, a little funny if it fits.

Finish with "## Words to know": 8-12 terms you used, one plain line each.

REPORT:
{report}"""

# ================================================================ measurement

SAX_RANGE_HZ = {"soprano": (200, 1400), "alto": (130, 950), "tenor": (95, 700), "baritone": (60, 470)}

def measure(chunk_paths, chunk_starts, solo_windows, kind):
    try:
        import librosa, numpy as np
    except ImportError:
        return "(librosa not installed - skipped)"
    lo, hi = SAX_RANGE_HZ.get(kind, (90, 1000))
    rows = []
    for path, start in zip(chunk_paths, chunk_starts):
        y, sr = librosa.load(str(path), sr=16000, mono=True)
        dur = len(y) / sr
        db = 20 * np.log10(librosa.feature.rms(y=y)[0] + 1e-9)
        dyn = float(np.percentile(db, 95) - np.percentile(db, 10))
        tempo = float(np.atleast_1d(librosa.beat.beat_track(y=y, sr=sr)[0])[0])
        cents_txt = "no sax head/solo detected in this span"
        segs = [(max(s, start), min(e, start + dur)) for s, e in solo_windows if e > start and s < start + dur]
        devs = []
        for s, e in segs:
            seg = y[int((s - start) * sr): int((e - start) * sr)]
            if len(seg) < sr:
                continue
            f0, voiced, prob = librosa.pyin(seg, fmin=lo, fmax=hi, sr=sr, frame_length=2048)
            f0 = f0[voiced & (prob > 0.6)]
            if len(f0) < 50:
                continue
            midi = librosa.hz_to_midi(f0)
            centre = np.median(midi - np.round(midi))
            devs.append(np.abs((midi - centre) - np.round(midi - centre)) * 100)
        if devs:
            d = np.concatenate(devs)
            cents_txt = f"median |off-pitch| {np.median(d):.0f} cents, {np.mean(d > 25) * 100:.0f}% of frames >25c"
        rows.append(f"- {mmss(start)}-{mmss(start + dur)}: dynamic range {dyn:.0f} dB (p95-p10), "
                    f"tempo {tempo:.0f} bpm (could be half/double), sax-range pitch: {cents_txt}")
    return "\n".join(rows)

# ================================================================ form facts (measured, not guessed)

def form_facts(sections, chunk_path, total, form_bars=None):
    """Bars-per-chorus and chorus counts from the head length and measured tempo (with half/double options)."""
    try:
        import librosa, numpy as np
        y, sr = librosa.load(str(chunk_path), sr=22050, mono=True)
        bpm = float(np.atleast_1d(librosa.beat.beat_track(y=y, sr=sr)[0])[0])
    except Exception:
        return ""
    heads = sorted((s_ for s_ in sections if s_["role"] == "head"), key=lambda x: x["start"])
    if not heads or bpm <= 0:
        return f"Measured tempo: {bpm:.0f} bpm (the felt tempo may be half or double this)."
    first = [h for h in heads if abs(h["start"] - heads[0]["start"]) < 10]
    h0 = float(np.median([h["start"] for h in first])); h1 = float(np.median([h["end"] for h in first]))
    head_len = h1 - h0
    lines = [f"Measured tempo: {bpm:.0f} bpm. Jazz tempo detection often locks to half or double the felt tempo, so "
             f"the real tempo is one of: {bpm / 2:.0f}, {bpm:.0f} or {bpm * 2:.0f} bpm.",
             f"First head: {mmss(h0)}-{mmss(h1)} ({head_len:.0f} s). If that head is one chorus in 4/4, one chorus is about "
             + ", ".join(f"{head_len * t / 60 / 4:.0f} bars at {t:.0f} bpm" for t in (bpm / 2, bpm, bpm * 2)) + "."]
    solos = sorted((s_ for s_ in sections if s_["role"] == "solo"), key=lambda x: x["start"])
    if solos and head_len > 5:
        firsts = [x for x in solos if abs(x["start"] - solos[0]["start"]) < 10]
        s0 = float(np.median([x["start"] for x in firsts])); s1 = float(np.median([x["end"] for x in firsts]))
        lines.append(f"Sax solo: {mmss(s0)}-{mmss(s1)} ({s1 - s0:.0f} s) = about {(s1 - s0) / head_len:.1f} choruses "
                     f"if the head is one chorus.")
    if form_bars:
        lines.append(f"KNOWN FORM (given, from published sources - treat as fact): {form_bars} bars per chorus. One chorus lasts "
                     + ", ".join(f"{form_bars * 240 / t:.0f} s at {t:.0f} bpm" for t in (bpm / 2, bpm, bpm * 2))
                     + ". A head shorter than one chorus usually means the recording started late or the band cut it.")
        if solos and head_len > 5:
            lines.append(f"Sax solo in known choruses: about " + ", ".join(
                f"{(s1 - s0) * t / 240 / form_bars:.2f} at {t:.0f} bpm" for t in (bpm / 2, bpm, bpm * 2)) + ".")
    lines.append("RULE: bars per chorus = head seconds x tempo / 240 (4/4). Any bar count you state must come from this "
                 "formula at the tempo you judge correct. If you remember the tune with a different bar count (e.g. a lead "
                 "sheet written in cut time, where one written bar = two felt bars), give it separately as memory (likely) "
                 "and point out the discrepancy - never present it as the measured form.")
    return "\n".join(lines)

# ================================================================ note layer (stems -> notes -> licks)

def note_layer(src, total, sections, a, work):
    """Isolate the sax, transcribe its lines, match them against the jazz corpus. Returns (text, stem_mp3)."""
    import numpy as np
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import stems, sax_notes as sn
    if not stems.available():
        log("note layer skipped: demucs/torch not installed (pip install torch demucs)")
        return "", None
    import librosa
    # windows: sax head/solo/trading sections (padded, merged); whole clip if none were found
    wins = sorted((max(0, s_["start"] - 2), min(total, s_["end"] + 2)) for s_ in sections
                  if s_["role"] in ("solo", "head", "trading"))
    merged = []
    for s0, e0 in wins:
        if merged and s0 <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e0)
        else:
            merged.append([s0, e0])
    if not merged:
        merged = [[0, total]]
    if not any(e0 - s0 >= 1.0 for s0, e0 in merged):
        return "", None
    budget = a.max_stem_min * 60
    blocks = []                                   # <=120 s blocks to bound memory
    for s0, e0 in merged:
        t = s0
        while t < e0 and budget > 0:
            ln = min(120, e0 - t, budget)
            if ln >= 1.0:
                blocks.append((t, ln))
            budget -= ln; t += ln
    log(f"STEMS: isolating sax in {sum(b[1] for b in blocks) / 60:.1f} min of audio (Demucs htdemucs_6s, CPU)")
    all_notes, stem_audio, stem_map, pos = [], [], [], 0.0
    for t, ln in blocks:
        y, sr = stems.isolate_sax(src, t, ln, singer=a.singer)
        stem_audio.append(y)
        stem_map.append(f"stem {mmss(pos)}-{mmss(pos + len(y) / sr)} = gig {mmss(t)}-{mmss(t + len(y) / sr)}")
        pos += len(y) / sr
        y22 = librosa.resample(y, orig_sr=sr, target_sr=22050)
        for n in sn.transcribe(y22, 22050, a.sax):
            n["start"] += t
            all_notes.append(n)
    stem_wav = work / "sax_stem.wav"
    import soundfile as sf
    sf.write(stem_wav, np.concatenate(stem_audio), 44100)
    stem_mp3 = work / "sax_stem.mp3"
    to_mp3(stem_wav, stem_mp3, kbps=48)
    if len(base64.b64encode(stem_mp3.read_bytes())) > MAX_B64_BYTES:
        stem_mp3 = None
    (out_dir := work.parent).joinpath("sax_notes.json").write_text(json.dumps(
        [{k: round(v, 4) if isinstance(v, float) else v for k, v in n.items()} for n in all_notes]))
    if not all_notes:
        log("no sax notes transcribed from the isolated stem - skipping the line analysis")
        return "", stem_mp3

    # intonation from the isolated stem (much cleaner than the full mix)
    centre = float(np.median([n["cents"] for n in all_notes]))
    sour = [n for n in all_notes if n["dur"] >= 0.25 and abs(n["cents"] - centre) > 25]
    tw = sn.TRANSPOSE.get(a.sax, 0)
    intonation = (f"Band tuning centre ~{centre:+.0f} cents vs A440. {len(sour)} of "
                  f"{sum(1 for n in all_notes if n['dur'] >= 0.25)} sustained notes (>=0.25 s) sit >25 cents off it: "
                  + ", ".join(f"[{mmss(n['start'])}] {sn.name(n['midi'] + tw)} {n['cents'] - centre:+.0f}c" for n in sour[:25]))

    try:
        import lick_match as lm
        data = lm.build_index()
    except Exception as e:
        log(f"lick matching skipped ({type(e).__name__}: {e})"); data = None

    lines = ["Attached stem audio is stitched from these gig sections (timestamps below are GIG time): "
             + "; ".join(stem_map),
             f"Total transcribed notes: {len(all_notes)}. Written range: "
             f"{sn.name(min(n['midi'] for n in all_notes) + tw)} to {sn.name(max(n['midi'] for n in all_notes) + tw)}.",
             f"Intonation (from isolated stem): {intonation}", ""]
    matches_json = []
    for ph in sn.phrases(all_notes):
        if len(ph) < 4:
            continue
        t0, conc, wr, iv, durs = sn.describe_phrase(ph, 0, a.sax)
        row = (f"[{mmss(t0)}] written: {wr} | concert: {conc} | intervals: {iv} | lengths: {durs}")
        if data and len(ph) >= 6:
            m = lm.match_phrase(data, [n["midi"] for n in ph])
            matches_json.append({"t": round(t0, 2), "written": wr, "n": len(ph), "rarity": m["rarity"],
                                 "solos": m["solos_matching"], "candidates": m["candidates"]})
            if m["candidates"]:
                row += f" | corpus: {m['rarity']} ({m['solos_matching']} solos) - " + "; ".join(
                    f"{c['performer']} '{c['title']}' ({c['fit']}, over {c['chord_there'] or 'unannotated chord'})" for c in m["candidates"])
            else:
                row += " | corpus: no match"
        lines.append(row)
    work.parent.joinpath("solo_matches.json").write_text(json.dumps(matches_json))
    return "\n".join(lines), stem_mp3

# ================================================================ main

def full_audio(src, work, total):
    kbps = int(min(48, (MAX_B64_BYTES / 1.34) * 8 / total / 1000))
    if kbps < 16:
        return None
    p = work / "full.mp3"
    to_mp3(src, p, kbps=kbps)
    return p if len(base64.b64encode(p.read_bytes())) <= MAX_B64_BYTES else None

def chart_facts(changes, sections, form, a, out):
    """Test the solo against the real changes (only claim bars when it beats chance) -> CHART FACTS text."""
    import harmony_fit
    result = None
    notes_p = out / "sax_notes.json"
    solos = sorted((x for x in sections if x["role"] == "solo"), key=lambda x: x["start"])
    if changes.get("layout") and notes_p.exists() and solos:
        s0 = solos[0]["start"]; s1 = max(x["end"] for x in solos if x["start"] - s0 < 600)
        m = re.search(r"Measured tempo: (\d+(?:\.\d+)?)", form or "")
        if a.tempo:
            cands = [a.tempo]
        elif m:
            b = float(m.group(1)); cands = [t for t in (b / 2, b, b * 2) if 70 <= t <= 340]
        else:
            cands = []
        if cands:
            try:
                notes = json.loads(notes_p.read_text())
                result = harmony_fit.fit(changes, notes, s0, s1, cands)
            except Exception as e:
                result = {"ok": False, "reason": f"alignment test failed ({type(e).__name__}: {e})"}
        else:
            result = {"ok": False, "reason": "no tempo measured - pass --tempo"}
        (out / "harmony_fit.json").write_text(json.dumps(result, indent=1))
    log(f"CHART alignment: {(result or {}).get('strength') or (result or {}).get('reason') or 'not tested'}")
    facts = harmony_fit.facts_text(changes, result, a.sax)
    (out / "chart_facts.md").write_text(facts)
    return facts

def _fit_strength(out):
    try:
        return json.loads((out / "harmony_fit.json").read_text()).get("strength", "")
    except Exception:
        return ""

def main():
    ap = argparse.ArgumentParser(description="Video/audio clip -> jazz sax coaching report (Gemini 4 Argon via OpenRouter)")
    ap.add_argument("media", help="video or audio file (mov, mp4, m4a, wav, mp3, ...)")
    ap.add_argument("--me", default="the saxophone player (tenor sax)",
                    help="who you are in the band, e.g. 'tenor sax, only horn, quartet'")
    ap.add_argument("--sax", default="tenor", choices=list(SAX_RANGE_HZ))
    ap.add_argument("--gear", help="text file with horn, mouthpiece, reeds, ligature, etc.")
    ap.add_argument("--passes", type=int, default=2, help="listening passes per chunk (consensus)")
    ap.add_argument("--chunk-min", type=float, default=5.0)
    ap.add_argument("--overlap-sec", type=float, default=15.0)
    ap.add_argument("--no-measure", action="store_true")
    ap.add_argument("--tune", help="tune name(s), e.g. 'Autumn Leaves' - lets it judge lines against the changes")
    ap.add_argument("--form-bars", type=int, help="bars per chorus if known from a lead sheet (e.g. 58 for Yes or No)")
    ap.add_argument("--changes-file", help="the tune's real changes: JSON from the RealBook bridge / a bar-by-bar layout, or text")
    ap.add_argument("--tempo", type=float, help="felt tempo in bpm if known (overrides the half/double guess for chart alignment)")
    ap.add_argument("--no-stems", action="store_true", help="skip sax isolation + note-by-note analysis")
    ap.add_argument("--singer", action="store_true", help="band has a vocalist (don't treat the vocal stem as sax)")
    ap.add_argument("--max-stem-min", type=float, default=20, help="cap on minutes of audio to isolate")
    ap.add_argument("--key-file")
    ap.add_argument("--out", help="output folder (default: ./<name>_coach)")
    a = ap.parse_args()

    src = Path(a.media).expanduser().resolve()
    if not src.is_file():
        sys.exit(f"File not found: {src}")
    if not has_audio(src):
        sys.exit("That file has no audio track.")
    out = Path(a.out).expanduser() if a.out else Path.cwd() / f"{src.stem}_coach"
    work = out / "work"; work.mkdir(parents=True, exist_ok=True)
    gear = Path(a.gear).expanduser().read_text() if a.gear else ""
    api = OpenRouter(load_key(a.key_file))
    original = src
    src = extract_audio(original, work / "source.wav")

    total = ffprobe_duration(src)
    log(f"{src.name}: {mmss(total)}, model {MODEL}, {a.passes} pass(es) per chunk")

    step = a.chunk_min * 60
    starts, paths, notes, sections = [], [], [], []
    t = 0.0
    while t < total - 1:
        length = min(step + a.overlap_sec, total - t)
        p = work / f"chunk_{len(starts):03d}.mp3"
        to_mp3(src, p, start=t, length=length)
        for k in range(a.passes):
            log(f"LISTEN {mmss(t)}-{mmss(t + length)} pass {k + 1}/{a.passes}")
            txt = api.ask(listen_prompt(a.me, length, a.tune), p)
            for sec in last_json_block(txt).get("sax_sections", []):
                try:
                    sections.append({"start": parse_ts(sec["start"]) + t, "end": parse_ts(sec["end"]) + t,
                                     "role": sec.get("role", "other"), "pass": k + 1})
                except Exception:
                    pass
            notes.append(f"## Clip {mmss(t)}-{mmss(t + length)} - pass {k + 1}\n"
                         + shift_timestamps(strip_json_blocks(txt), t))
        starts.append(t); paths.append(p)
        if total - t <= step + a.overlap_sec:
            break
        t += step
    (out / "listening_notes.md").write_text("\n\n".join(notes))
    (out / "sax_sections.json").write_text(json.dumps(sections, indent=1))

    measures = ""
    if not a.no_measure:
        log("MEASURE (librosa)")
        solos = sorted({(s["start"], s["end"]) for s in sections if s["role"] in ("solo", "head", "trading")})
        measures = measure(paths, starts, solos, a.sax)
        (out / "measurements.md").write_text(measures)

    changes = None
    if a.changes_file:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import harmony_fit
        changes = harmony_fit.load_changes(Path(a.changes_file).expanduser())
        lay = changes.get("layout")
        if lay and not a.form_bars:
            a.form_bars = int(round(sum(b for sec in lay["form"] for _, b in lay["sections"][sec])))
        if not a.tune and changes.get("title"):
            a.tune = changes["title"] + (f" ({changes['composer']})" if changes.get("composer") else "")
    form = form_facts(sections, paths[0], total, a.form_bars) if paths else ""
    if form:
        (out / "form_facts.md").write_text(form)
    lines_analysis = ""
    if not a.no_stems:
        solo_lines, stem_mp3 = note_layer(src, total, sections, a, work)
        if changes is not None:
            form = (form + "\n\n" if form else "") + chart_facts(changes, sections, form, a, out)
            (out / "form_facts.md").write_text(form)
        if solo_lines:
            (out / "solo_lines.md").write_text(solo_lines)
            log("LINES (note-by-note analysis)")
            lines_analysis = api.ask(lines_prompt(a.me, a.sax, a.tune, solo_lines, bool(stem_mp3), form,
                                                  chart=changes is not None), stem_mp3)
            (out / "solo_lines_analysis.md").write_text(lines_analysis)

    if changes is not None and a.no_stems:
        form = (form + "\n\n" if form else "") + chart_facts(changes, sections, form, a, out)
    full = full_audio(src, work, total)
    log(f"COACH (audio attached: {'yes' if full else 'no - too long, notes only'})")
    report = api.ask(coach_prompt(a.me, gear, "\n\n".join(notes), measures, bool(full), a.passes, lines_analysis, form), full)
    if lines_analysis:
        report = report.rstrip() + "\n\n---\n\n" + lines_analysis
    (out / "coaching_report.md").write_text(report)
    try:
        log("ELI15 (plain-language version)")
        (out / "coaching_report_eli15.md").write_text(api.ask(eli15_prompt(report)))
    except SystemExit:
        raise
    except Exception as e:
        log(f"ELI15 version skipped ({type(e).__name__}: {e})")
    import datetime
    (out / "run.json").write_text(json.dumps({
        "src": str(src), "clip": original.name, "tune": a.tune or "", "chart": (changes or {}).get("source", ""),
        "chart_alignment": _fit_strength(out), "me": a.me, "sax": a.sax, "seconds": total, "duration": mmss(total),
        "cost_usd": round(api.spent, 3), "model": MODEL, "date": datetime.date.today().strftime("%B %-d, %Y")}))
    page = None
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import render_report
        page = str(render_report.render(out))
        log(f"styled report -> {page}")
    except Exception as e:
        log(f"styled HTML report skipped ({type(e).__name__}: {e})")
    summary = {"report": str(out / "coaching_report.md"), "html": page, "notes": str(out / "listening_notes.md"),
               "measurements": str(out / "measurements.md") if measures else None,
               "solo_lines": str(out / "solo_lines.md") if lines_analysis else None,
               "duration": mmss(total), "cost_usd": round(api.spent, 3), "model": MODEL}
    print(json.dumps(summary))
    log(f"done (spent ${api.spent:.2f})")

if __name__ == "__main__":
    main()
