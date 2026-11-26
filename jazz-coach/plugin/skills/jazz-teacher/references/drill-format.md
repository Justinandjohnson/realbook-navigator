# Writing lessons as app drills

RealBook Navigator runs drills on its own:
1. It shows the example as notation the player can hear.
2. It counts in and records exactly the bars asked for.
3. It transcribes the take and grades it.
4. It shows the take with a ✓ or ✗ per check.
5. It repeats hands-free until the player passes `pass_streak` times in a row.

A lesson is a list of steps, run in order with `run_lesson`. On the Mac, start one with `realbook_do("run_lesson", {title, steps})`, then follow it with `realbook_do("drill_status")`.

## Step fields

Notes are always WRITTEN pitch for the player's horn (alto = E♭ edition).

| field | meaning |
| --- | --- |
| `type` | `"drill"` (default) or `"explain"` (a card to read and hear; no recording, the player presses Next) |
| `title` | short, e.g. "The E-to-D# slide" |
| `explain` | 1–2 plain sentences: what to play and why |
| `example` | what to play, drawn as notation and playable: `[{"n":"E5","d":"whole","chord":"B7sus4"}, {"n":"D#5","d":"whole","chord":"BMaj7"}]`. `d` is whole, half, quarter, eighth, dotted half or dotted quarter. `n:"r"` is a rest. |
| `tempo`, `beats` | BPM (40–240, default 80) and beats per bar (default 4) |
| `count_in`, `bars` | count-in bars (0–2, default 1) and bars to record (1–16, default 4) |
| `click` | metronome during the take (default true) |
| `targets` | notes that must land in time: `[{"bar":2,"beat":1,"note":"D#5","tol":0.75,"label":"D# on BMaj7"}]`. A note without an octave ("D#") matches any octave. |
| `end_on` | every phrase must end on one of these, e.g. `["E","D#"]` |
| `only` | use only these notes (10% slack), e.g. the 4 notes of a chord |
| `min_notes` | at least this many notes |
| `pass_streak`, `max_tries`, `rest` | passes in a row to finish (default 3), give-up limit (default 8), seconds between tries (default 3) |
| `tune` | the tune it belongs to, for the log |

## Good drills

- **Small:** 2–4 bars, ONE idea, 1–3 targets. Big drills fail for reasons nobody can see.
- **Slow first:** 60–80 bpm. Speed up only after a pass.
- **Targets on downbeats** (`beat: 1`, `tol: 0.75`) are reliable. Off-beat targets need `tol` 0.5 or less, and should wait until timing is solid.
- **Explain cards for new ideas.** Use an `explain` card with an `example` before the first drill on a new idea. It's the notation-plus-sound lesson; the panel draws it and plays it.
- **Pitch accuracy in cents is the tuner's job**, not a drill check. Drills check which note and when.

## Reading results

- `realbook_do("drill_status")` shows the current step, try, streak, and the last try's checks with what was heard.
- `realbook_api_get("/api/drill/log", {"limit": 50})` returns every finished step, saved by the app. Use it for the session log and the "Done when" checks.

## Example: the first Yes or No lesson

```json
{"title": "Yes or No: the E-to-D# slide", "steps": [
 {"type": "explain", "title": "B7sus4 vs BMaj7",
  "explain": "B7sus4 is B, E, F#, A (floaty). BMaj7 is B, D#, F#, A# (bright). Same home note, one key apart.",
  "example": [{"n":"B4","d":"quarter","chord":"B7sus4"},{"n":"E5","d":"quarter"},{"n":"F#5","d":"quarter"},{"n":"A5","d":"quarter"},
              {"n":"B4","d":"quarter","chord":"BMaj7"},{"n":"D#5","d":"quarter"},{"n":"F#5","d":"quarter"},{"n":"A#5","d":"quarter"}],
  "tempo": 80},
 {"title": "Play both chords", "explain": "Play the two arpeggios exactly as shown.",
  "example": [{"n":"B4","d":"quarter","chord":"B7sus4"},{"n":"E5","d":"quarter"},{"n":"F#5","d":"quarter"},{"n":"A5","d":"quarter"},
              {"n":"B4","d":"quarter","chord":"BMaj7"},{"n":"D#5","d":"quarter"},{"n":"F#5","d":"quarter"},{"n":"A#5","d":"quarter"}],
  "tempo": 70, "bars": 2, "targets": [{"bar":1,"beat":2,"note":"E5","tol":0.5},{"bar":2,"beat":2,"note":"D#5","tol":0.5}],
  "pass_streak": 2, "tune": "Yes or No"},
 {"title": "The E-to-D# slide", "explain": "Hold E over B7sus4, then fall one key to D# when BMaj7 arrives.",
  "example": [{"n":"E5","d":"whole","chord":"B7sus4"},{"n":"D#5","d":"whole","chord":"BMaj7"}],
  "tempo": 80, "bars": 2, "targets": [{"bar":1,"beat":1,"note":"E5","label":"E on B7sus4"},{"bar":2,"beat":1,"note":"D#5","label":"D# when BMaj7 arrives"}],
  "pass_streak": 3, "tune": "Yes or No"},
 {"title": "Play free: end on E or D#", "explain": "Improvise 4 bars. Every phrase ends on E (first 2 bars) or D# (last 2).",
  "tempo": 80, "bars": 4, "end_on": ["E","D#"], "min_notes": 6, "pass_streak": 2, "tune": "Yes or No"}
]}
```

This example was tested end to end in the app: a correct take passes, and a take that stays on E fails with "heard E5 there".
