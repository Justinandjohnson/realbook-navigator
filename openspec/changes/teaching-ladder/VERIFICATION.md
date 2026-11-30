# Verification

## What the player can do now

- Ask for a hard idea in plain words and get a card beside the chart, then be
  taught the same idea again in the words a musician uses - because the app
  remembers which words they have met and which they have shown they know.
- Ask what they have played, drilled or logged, and what they have never touched,
  and get it from the app's records.

## The ladder, measured

| Step | Call | Store | What the card said |
|---|---|---|---|
| first time | `explain {terms:'comping'}` | `comping: 2` | `New word: comping - defined here, and again next time.` |
| played back | `explain {understood:'comping'}` | `comping: 3` | `✓ You showed you know comping - it will not be explained again.` |
| asked about a stranger | `GET /api/terms/level?term=guide tone` | `stage 1` | `assume they have never heard it: no jargon, a comparison first` |

Nothing but `understood` moved a stage: `POST /api/terms` with only `terms` leaves
an existing stage where it was, and an empty body is refused with 422.

## The memory, measured

`Coach.act('practice_log')` against the running app:

| Part | Measured |
|---|---|
| `played` | 20 takes, newest `AUTUMN IN NEW YORK · 9 notes · 2026-11-30 10:23` |
| `drilled` | 8 drill rows with pass/fail |
| `practised` | days, streak, today, logged tunes |
| `not_yet` | 65 essentials never played - `Autumn Leaves`, `All of Me`, `All the Things You Are`, `Take the A Train` … |
| `terms_known` / `terms_learning` | the words at rung 3 and the words at rung 2 |

Selftest takes (`SOLO SELFTEST`) are excluded, so a test run cannot look like practice.

## Cost

The new rules and two action parameters were paid for by trimming existing
descriptions: the realtime payload is **52 000 of 52 000** characters, unchanged
from the previous release. `REALTIME_BUDGET` was not raised.

## What was NOT proved

- That the voice model actually speaks at the right rung. The text it must obey
  and the card it must produce were both exercised; the spoken judge needs a
  microphone, which this run did not have.
- That the model calls `explain` with `understood` only when the player really
  played it back. The rule is in the instructions and the store cannot be
  advanced any other way, but the model's judgement call is not code.
- Every take on disk: 20 were read and one old take was excluded by name; the
  reader skips unreadable files silently.
- The packaged bundle at the time of writing - proved afterwards by
  `/api/terms` and `/api/memory/takes` answering on :8910.
