"""Judge a recorded take by LISTENING to it, not just reading its notes.

The transcriber turns a take into bar/beat/note rows. That is a measurement, not
an opinion: it cannot say a phrase swung, that the tone thinned out, that the
line rushed the changes. A model that actually hears the audio can.

This module sends the take itself to OpenAI's audio model (`gpt-audio` over
chat/completions, which accepts a base64 WAV in the message) together with the
chart it was supposed to make, and asks for one JSON verdict. One method, no
fallbacks: a missing key, a refused model or an unreadable answer comes back as
a plain sentence a person can read.
"""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request

MODEL = "gpt-audio"
ENDPOINT = "https://api.openai.com/v1/chat/completions"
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


class AuditionError(ValueError):
    """The take could not be judged, with a plain reason."""


def _key(value=None):
    key = (value or "").strip() or (os.environ.get("OPENAI_API_KEY") or "").strip()
    if not key:
        raise AuditionError(
            "there is no OPENAI_API_KEY on this machine, so the take cannot be heard")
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
        lines.append("The changes: " + ", ".join(str(c) for c in chords[:64]) + ".")
    if notes:
        shown = "; ".join(
            "%s bar %s beat %s" % (n.get("name"), n.get("bar"), n.get("beat"))
            for n in notes[:48] if isinstance(n, dict))
        if shown:
            lines.append("The machine transcription of this same take: " + shown + ".")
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


def _post(body, key, timeout):
    req = urllib.request.Request(
        ENDPOINT, data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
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


def judge(wav, meta=None, notes=None, timeout=120, key=None):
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
    body = {
        "model": MODEL,
        "modalities": ["text"],
        "messages": [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": [
                {"type": "text", "text": _prompt(meta, notes)},
                {"type": "input_audio",
                 "input_audio": {"data": base64.b64encode(wav).decode(), "format": "wav"}},
            ]},
        ],
    }
    started = time.time()
    last = None
    for attempt in (1, 2):
        try:
            data = _post(body, key, timeout)
            break
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            # An account with no credits answers 429 for every call, retrying will
            # never fix it, and the raw provider JSON tells the player nothing.
            # This is the one 429 worth naming plainly and not retrying.
            if e.code == 429 and "insufficient_quota" in detail:
                raise AuditionError(
                    "the ear cannot listen because the OpenAI account has run out "
                    "of credits - add credits at "
                    "https://platform.openai.com/settings/organization/billing/ "
                    "and it will work again. Nothing else in the app needs it.")
            last = AuditionError("the ear could not be reached: %s %s" % (e.code, detail))
            if e.code not in (429, 500, 502, 503, 504):
                raise last
        except urllib.error.URLError as e:
            last = AuditionError("the ear could not be reached: %s" % e.reason)
        except Exception as e:                                   # noqa: BLE001
            raise AuditionError("the ear could not be reached: %s" % e)
        if attempt == 1:
            time.sleep(1.5)          # one retry: a listening service rate-limits
    else:
        raise last
    text = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
    text = text.strip()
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
            "model": (data.get("model") or MODEL),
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
        "model": (data.get("model") or MODEL),
        "seconds": round(time.time() - started, 2),
        "raw": text[:2000],
    }
