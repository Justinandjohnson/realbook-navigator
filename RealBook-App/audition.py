"""Judge a recorded take by LISTENING to it, not just reading its notes.

The transcriber turns a take into bar/beat/note rows. That is a measurement, not
an opinion: it cannot say a phrase swung, that the tone thinned out, that the
line rushed the changes. A model that actually hears the audio can.

This module sends the take itself to Gemini (generateContent, which accepts a
base64 WAV as inline_data) together with the chart it was supposed to make, and
asks for one JSON verdict. The models are one ordered path rather than a menu: if
the strongest ear is out of quota or saturated, the next one hears the same take.
A missing key, a refused key or an unreadable answer comes back as a plain
sentence a person can read, never as provider JSON.

The live voice coach is a different model on purpose: it stays on OpenAI
Realtime, because that is the low-latency conversation path. This judge only
runs after a take is finished, so it can afford a listening model that thinks.
"""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request

# TWO EARS, BOTH FROM THE FAMILIES ASKED FOR: a Gemini 4 model, then the 3.8.
# Measured on this key with a real 12-second take: hydrogen answers in 8-13 s,
# and 3.8-flash answers in about 85 s - slow, not broken - so it must be given
# the whole remaining budget rather than an equal slice, or it is killed
# mid-thought. gemini-3.7-flash is an alias that reports back as 3.8-flash, so
# listing it separately would only spend a turn on the same model twice.
MODELS = ("gemini-4-hydrogen", "gemini-3.8-flash")
MODEL = MODELS[0]
# Per-model socket timeouts, and a ceiling on the whole chain. A model that
# stalls must cost one bounded wait, not the player's afternoon, and the budget
# is divided so the last model always gets a real turn.
MODEL_TIMEOUTS = (30.0, 130.0)
CHAIN_SECONDS = 165.0
ENDPOINT = ("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"
            % MODEL)
MAX_BYTES = 24 * 1024 * 1024          # the request carries the audio as base64

_SYSTEM = (
    "You are a jazz saxophone teacher LISTENING to a recorded take. You hear the "
    "actual audio, so judge what you hear: time, tone, phrasing, articulation and "
    "how the line sits on the changes. You also get the machine transcription and "
    "the chart as a cross-check - never invent a note or a bar that neither the "
    "audio nor the chart supports. Answer with ONE JSON object and nothing else."
)

_SHAPE = (
    '{"heard":{"notes":<int>,"words":"<any words you heard, or empty string>",'
    '"range":"<the measured lowest to highest, or empty>",'
    '"tempo":"<in time|rushing|dragging>","tone":"<one short sentence about the sound>"},'
    '"verdict":{"summary":"<two sentences: how the take went>",'
    '"strengths":["<one thing that worked>"],'
    '"fix":"<the single most useful thing to fix, concrete and playable>",'
    '"bars":"<which bars, if any, drifted from the changes, else empty>",'
    '"confidence":"high|medium|low"}}'
)

# The schema is what makes the answer machine-readable; the shape text above is
# what keeps the wording right, so the prompt carries both.
_SCHEMA = {
    "type": "object",
    "properties": {
        "heard": {
            "type": "object",
            "properties": {
                "notes": {"type": "integer"},
                "words": {"type": "string"},
                "range": {"type": "string"},
                "tempo": {"type": "string"},
                "tone": {"type": "string"},
            },
            "required": ["notes", "words", "range", "tempo", "tone"],
        },
        "verdict": {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "strengths": {"type": "array", "items": {"type": "string"}},
                "fix": {"type": "string"},
                "bars": {"type": "string"},
                "confidence": {"type": "string"},
            },
            "required": ["summary", "strengths", "fix", "bars", "confidence"],
        },
    },
    "required": ["heard", "verdict"],
}


class AuditionError(ValueError):
    """The take could not be judged, with a plain reason."""


def _key(value=None):
    key = (value or "").strip() or (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        raise AuditionError(
            "there is no GEMINI_API_KEY on this machine, so the take cannot be heard")
    return key


def _prompt(meta, notes):
    tune = str((meta or {}).get("tune") or "this tune")
    key = str((meta or {}).get("key") or "")
    tempo = (meta or {}).get("tempo")
    beats = (meta or {}).get("beats")
    instrument = str((meta or {}).get("instrument") or "")
    chords = (meta or {}).get("chords")
    lines = ["Tune: %s" % tune]
    if key:
        lines.append("The player reads it in %s." % key)
    if instrument:
        lines.append("Instrument: %s." % instrument)
    if tempo:
        lines.append("Target tempo: %s bpm, %s beats a bar." % (tempo, beats or 4))
    if isinstance(chords, list) and chords:
        lines.append("The changes: " + ", ".join(str(c) for c in chords[:128]) + ".")
    if notes:
        # Every note of the take, not the first 48: a 144-note solo judged from a
        # third of itself is exactly the cut-off slice this app must not produce.
        # 400 covers any take a player records; past that the count is said plainly.
        shown = "; ".join(
            "%s bar %s beat %s" % (n.get("name"), n.get("bar"), n.get("beat"))
            for n in notes[:400] if isinstance(n, dict))
        if shown:
            more = "" if len(notes) <= 400 else " (first 400 of %d notes)" % len(notes)
            lines.append("The machine transcription of this same take%s: " % more + shown + ".")
    lines.append(
        "The app has already measured the notes of this take; do not name pitches "
        "or invent notes. Judge time, tone, phrasing, articulation, dynamics and how "
        "the line sits on the changes. If words are audible, report them.")
    focus = (meta or {}).get("focus")
    if isinstance(focus, list) and focus:
        lines.append(
            "The app's own note checker compared the take with this drill and found "
            "these targets missed, bar by bar: " + "; ".join(str(x) for x in focus[:8]) + ".")
        lines.append(
            "Your \"fix\" must be about one of those bars and say what to do there - "
            "which note to reach for and when. Never give advice that would fit any take.")
    lines.append(
        "Listen to the recording and fill exactly this JSON shape, no markdown:\n" + _SHAPE)
    return "\n".join(lines)


def _post(body, key, timeout, model=MODEL):
    endpoint = ("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"
                % model)
    req = urllib.request.Request(
        endpoint, data=json.dumps(body).encode(),
        headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


_NOTE_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def _name_to_midi(name):
    """A written note name like 'D4' or 'F#5' to its MIDI number, or None."""
    s = str(name or "").strip()
    if not s or s[0].upper() not in _NOTE_PC:
        return None
    letter, i, alter = s[0].upper(), 1, 0
    while i < len(s) and s[i] in "#b":
        alter += 1 if s[i] == "#" else -1
        i += 1
    try:
        octave = int(s[i:])
    except ValueError:
        return None
    return 12 * (octave + 1) + (_NOTE_PC[letter] + alter) % 12


def _measured_range(notes):
    """The measured lowest to highest note, as 'D4-A5', or None.

    Uses the note's own written name when it has one, so the range is spelled the
    way the take is written; falls back to its MIDI number.
    """
    rows = []
    for n in notes or []:
        if not isinstance(n, dict):
            continue
        name = n.get("name")
        midi = n.get("midi_written")
        if midi is None:
            midi = n.get("midi")
        if midi is None:
            midi = _name_to_midi(name)
        if midi is None and not name:
            continue
        rows.append((int(midi) if midi is not None else 0, str(name or "")))
    if not rows:
        return None
    rows.sort(key=lambda r: r[0])
    low, high = rows[0][1], rows[-1][1]
    return "%s-%s" % (low, high) if low and high else None


def _measured(heard, notes):
    """Force ``range`` to what the app measured, and never invent one.

    The ear hears the shape, but the app has already measured the pitches; the
    range it reports is the measured one, and when no notes were supplied the
    range is empty rather than a guess.
    """
    out = dict(heard) if isinstance(heard, dict) else {}
    if not isinstance(out.get("words"), str):
        out["words"] = ""
    if notes:
        out["range"] = _measured_range(notes) or ""
        out["measured"] = len(notes)
    else:
        out["range"] = ""
    return out


def _answer_text(data):
    """Join every text part the model returned.

    Gemini can answer in several parts, may attach a thought signature, and puts
    the JSON in the text itself - so the parts are joined and the object is read
    between the first '{' and the last '}'.
    """
    parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
    return "".join(p.get("text") or "" for p in parts if isinstance(p, dict)).strip()


def _usage(data):
    """The token counts the provider reported, kept so a charge can be audited.

    They are recorded on the take and returned to the caller; the meter itself
    charges a flat price per judged take, because a price copied from a pricing
    page is a policy while these numbers are the evidence behind it.
    """
    meta = data.get("usageMetadata") if isinstance(data, dict) else None
    if not isinstance(meta, dict):
        return {}
    out = {}
    for field in ("promptTokenCount", "candidatesTokenCount", "totalTokenCount"):
        try:
            out[field] = int(meta.get(field) or 0)
        except (TypeError, ValueError):
            out[field] = 0
    details = meta.get("promptTokensDetails")
    if isinstance(details, list):
        out["promptTokensByModality"] = {
            str(d.get("modality") or "?"): int(d.get("tokenCount") or 0)
            for d in details if isinstance(d, dict)
        }
    return out


def judge(wav, meta=None, notes=None, timeout=120, key=None, corpus=None):
    """Hear one take and return {heard, verdict, model, seconds, raw}.

    `wav` is the take's bytes (22 050 Hz mono 16-bit, what the recorder writes),
    `meta` the chart context (tune, key, tempo, beats, chords), `notes` the
    transcription rows already produced for it, used as a cross-check.
    """
    if not wav or len(wav) < 44:
        raise AuditionError("there is no recording to hear")
    if len(wav) > MAX_BYTES:
        raise AuditionError("that take is too large to send for a listen")
    key = _key(key)
    text = _prompt(meta, notes)
    if corpus:
        # Evidence from the Weimar Jazz Database, matched on the notes this take
        # determined. It is quoted, never paraphrased, so no player or bar can be
        # invented around it.
        text = text + "\n\n" + str(corpus)
    body = {
        "systemInstruction": {"parts": [{"text": _SYSTEM}]},
        "contents": [{"role": "user", "parts": [
            {"text": text},
            {"inline_data": {"mime_type": "audio/wav",
                             "data": base64.b64encode(wav).decode()}},
        ]}],
        "generationConfig": {"responseMimeType": "application/json",
                             "responseSchema": _SCHEMA},
    }
    started = time.time()
    deadline = started + CHAIN_SECONDS
    last = None
    data = None
    # A busy or stalling model must not lose the player's take: the next model in
    # MODELS hears the same audio. The chain is bounded by CHAIN_SECONDS so a
    # saturation cannot turn a judgement into an indefinite wait, and a missing
    # or refused key still fails at once because no retry and no model can fix it.
    for index, model in enumerate(MODELS):
        # The strongest ear gets a second try; a backup that is also busy must not
        # hold the player, so each backup is tried once and then the next.
        attempts = (1, 2) if index == 0 else (1,)
        for attempt in attempts:
            left = deadline - time.time()
            if left < 6:
                break
            # Never let an earlier model spend the budget of the ones after it:
            # each try may use at most an equal share of what is left.
            share = left / max(1, len(MODELS) - index)
            try:
                data = _post(body, key, min(MODEL_TIMEOUTS[index], left, max(6.0, share)), model)
                break
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:300]
                # A missing or unauthorised key will never succeed on a retry, and
                # the raw provider JSON tells the player nothing.
                if e.code in (401, 403):
                    raise AuditionError(
                        "the ear cannot listen because the Gemini key was refused - "
                        "check the key in Settings and try again.")
                if e.code in (429, 500, 502, 503, 504):
                    last = AuditionError(
                        "the ear is busy right now - every listening model was "
                        "saturated, so this take was not judged. Try again in a minute.")
                else:
                    last = AuditionError("the ear could not be reached: %s %s" % (e.code, detail))
                    raise last
            except urllib.error.URLError as e:
                last = AuditionError("the ear could not be reached: %s" % e.reason)
            except Exception:                                    # noqa: BLE001
                # A read timeout is a model holding the line open, which is another
                # way of being busy - it must not stop the next model.
                last = AuditionError(
                    "the ear is busy right now - a listening model did not answer in "
                    "time, so this take was not judged. Try again in a minute.")
            if index == 0 and attempt == 1:
                time.sleep(2.0)
        if data is not None:
            break
    if data is None:
        raise last or AuditionError(
            "the ear is busy right now - no listening model answered, so this take "
            "was not judged. Try again in a minute.")
    text = _answer_text(data)
    if text.startswith("```"):
        text = text.strip("`")
        text = text.split("\n", 1)[1] if "\n" in text else text
    if not text:
        raise AuditionError("the ear answered with nothing at all - the listen was empty")
    got = None
    try:
        got = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except Exception:
        got = None
    if isinstance(got, dict) and isinstance(got.get("verdict"), dict):
        return {
            "heard": _measured(got.get("heard") or {}, notes),
            "verdict": got["verdict"],
            "model": (data.get("modelVersion") or model),
            "usage": _usage(data),
            "seconds": round(time.time() - started, 2),
            "raw": text[:2000],
        }
    # The ear sometimes answers in prose instead of the JSON shape asked for -
    # most often on a quiet or nearly silent take. That answer is still a
    # judgement, so it is kept and marked as words rather than thrown away: a
    # player who just played deserves to hear what the ear said, not an error.
    heard = (got.get("heard") if isinstance(got, dict) else None) or {}
    if isinstance(got, dict) and isinstance(got.get("summary"), str):
        words = got["summary"]
    elif isinstance(got, dict) and isinstance(got.get("verdict"), str):
        words = got["verdict"]
    else:
        words = text
    return {
        "heard": _measured(heard, notes),
        "verdict": {
            "summary": words[:900],
            "strengths": [],
            "fix": "",
            "bars": "",
            "confidence": "low",
        },
        "in_words": True,
        "model": (data.get("modelVersion") or model),
        "usage": _usage(data),
        "seconds": round(time.time() - started, 2),
        "raw": text[:2000],
    }
