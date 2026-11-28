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
    '{"heard":{"notes":<int>,"range":"<lowest note to highest, e.g. D4-A5>",'
    '"tempo":"<in time|rushing|dragging>","tone":"<one short sentence about the sound>"},'
    '"verdict":{"summary":"<two sentences: how the take went>",'
    '"strengths":["<one thing that worked>"],'
    '"fix":"<the single most useful thing to fix, concrete and playable>",'
    '"bars":"<which bars, if any, drifted from the changes, else empty>",'
    '"confidence":"high|medium|low"}}'
)


class AuditionError(ValueError):
    """The take could not be judged, with a plain reason."""


def _key():
    key = (os.environ.get("OPENAI_API_KEY") or "").strip()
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
        "Listen to the recording and fill exactly this JSON shape, no markdown:\n" + _SHAPE)
    return "\n".join(lines)


def _post(body, key, timeout):
    req = urllib.request.Request(
        ENDPOINT, data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def judge(wav, meta=None, notes=None, timeout=120):
    """Hear one take and return {heard, verdict, model, seconds, raw}.

    `wav` is the take's bytes (22 050 Hz mono 16-bit, what the recorder writes),
    `meta` the chart context (tune, key, tempo, beats, chords), `notes` the
    transcription rows already produced for it, used as a cross-check.
    """
    if not wav or len(wav) < 44:
        raise AuditionError("there is no recording to hear")
    if len(wav) > MAX_BYTES:
        raise AuditionError("that take is too large to send for a listen")
    key = _key()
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
            "heard": got.get("heard") or {},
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
        "heard": heard,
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
