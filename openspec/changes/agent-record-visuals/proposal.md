# Proposal

## Why

Three gaps made the coach less useful than it should be:

1. **The agent could not start a recording.** Only `run_drill` and `run_lesson`
   record. When the player says "record me", the agent has no way to open the
   recorder, let them play a free take, and stop it — so a free take needs the
   player's own hand on the Solo pane.
2. **There was no deterministic picture of a chord, scale or interval.** Fingerings
   draw as SVG and scales open as notation, but a chord symbol, a scale in a key,
   or an interval had no single generator, so explanations stayed in words.
3. **The ear named pitches it had not measured.** `gpt-audio` was measured naming
   a pitch set a whole tone off, and `_SHAPE` asked it for a `range` it could not
   know. The app already measures the notes; the ear must not contradict that.

## What Changes

- **`record_take`** — the agent can start and stop a free recording.
  `window.Solo.startTake()` opens the Solo pane, opens the microphone with the
  same constraints the pane uses, and starts a `MediaRecorder`;
  `window.Solo.stopTake()` stops it, converts the take through the EXISTING
  `takeAsWav` path, posts the WAV to `/api/solo/start` with the pane's own
  `X-Solo-Meta`, polls `/api/solo/status/{id}`, and returns the finished take
  (`id`, `count`, `notes`). A catalog entry `record_take` (action `start|stop`)
  and a page handler expose it; `COACH_INSTRUCTIONS` says the agent may use it.
- **`GET /api/visual` + `show_visual`** — one deterministic picture.
  `RealBook-App/visual.py` draws a **piano keyboard** (two octaves, middle C
  marked, chord/scale tones filled, the root in the accent colour) **and a
  staff** (five lines, treble clef area, note heads placed by a diatonic step
  calculation, accidentals as text) and labels every note by name. The route
  serves it as `image/svg+xml`, cached in memory by
  `(kind, value, instrument, minor)`, and refuses a bad kind with 400 naming
  `chord, scale, interval`. The hand-off reuses `chartexport.theory`
  (`pitch_class`, `split_root`, `voicing`, `INSTRUMENT_INTERVAL`, `shift_symbol`)
  so the drawn notes agree with the MIDI export. The coach gains `show_visual`
  and its instructions say to use it whenever explaining a chord, scale or
  interval.
- **The ear stops guessing pitch** — `audition.py`'s `_prompt` forbids naming
  pitches, `_SHAPE` keeps `heard.notes` as a count and adds `heard.words`
  (`""` when none), `judge()` forces `heard.range` to the measured min–max and
  adds `heard.measured` only when the app supplied notes, and never fabricates a
  range without them. The prose-salvage path is unchanged.
- **Ease of use** — the learner hub renders one prominent line above the
  instrument select when no horn is chosen, and a three-step "Start here" strip
  once one is.

## Capabilities

### New Capabilities

- `agent-record-visuals`: the agent starting and stopping a free take, one
  deterministic piano-plus-staff picture, an ear that never claims pitches, and
  a hub that tells a new player where to start.

### Modified Capabilities

None.

## Impact

- Added: `RealBook-App/visual.py`, `GET /api/visual`, tools `record_take` and
  `show_visual`.
- Modified: `RealBook-App/audition.py` (prompt, shape, `judge`),
  `RealBook-App/server.py` (route, instructions), `RealBook-App/tools/catalog.py`
  (two entries), `RealBook-App/static/index.html` (Solo start/stop, two page
  handlers, learner hub), `RealBook-App/test_app.py` (61 → 64 tools and visual
  checks).
- Dependencies: none added — the SVG is hand-written, the keyboard and staff are
  drawn from `chartexport.theory`.
