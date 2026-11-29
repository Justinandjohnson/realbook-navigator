# Tasks

## 1. The agent records a free take

- [x] 1.1 `window.Solo.startTake()` / `stopTake()` open the pane, record, and
  return the finished take
  - Evidence: `startTake` opens the pane, opens the mic with the pane's own
    constraints and a webm/opus `MediaRecorder`; `stopTake` converts through the
    existing `takeAsWav`, posts the WAV to `/api/solo/start` with the pane's own
    `X-Solo-Meta`, polls `/api/solo/status/{id}` at 400 ms, and returns
    `{id, count, notes}`
- [x] 1.2 Catalog entry `record_take` (`action` = `start` | `stop`)
  - Evidence: `tools/catalog.py`, required `action` enum, optional `tune`
- [x] 1.3 Page handler `case 'record_take':`
  - Evidence: returns `{ok, action, id, count, notes}` or `{ok:false, error}`
- [x] 1.4 `COACH_INSTRUCTIONS` says the agent may record a free take
  - Evidence: "When the player says 'record me', record a free take with
    record_take: start it ... then stop it"

## 2. One deterministic picture

- [x] 2.1 `RealBook-App/visual.py` draws a piano keyboard and a staff for
  `chord`, `scale` and `interval`
  - Evidence: 25 rects (14 white + 10 black + background), `<ellipse>` note heads
    on a five-line staff, middle C marked, notes labelled; same input → identical
    bytes
- [x] 2.2 `GET /api/visual` serves `image/svg+xml`, cached, refusing a bad kind
  - Evidence: live 200 / `image/svg+xml` / 4949 bytes; bad kind → 400 naming
    `chord, scale, interval`; unreadable value → 400 with a plain sentence
- [x] 2.3 Catalog entry `show_visual` and page handler
  - Evidence: handler fetches the SVG, injects it into `#sh-side`, calls
    `CoachSide.toggle(true)`, returns `{ok, kind, value, url}`
- [x] 2.4 `COACH_INSTRUCTIONS` says to show the picture, never only describe it
  - Evidence: "When you explain a chord, a scale or an interval, use show_visual
    so the player always sees a piano and a staff"

## 3. The ear stops guessing pitch

- [x] 3.1 `_prompt` forbids naming pitches
  - Evidence: "The app has already measured the notes of this take; do not name
    pitches or invent notes."
- [x] 3.2 `_SHAPE` keeps `heard.notes` as a count, adds `heard.words`
  - Evidence: `_SHAPE` now carries `words` (string) and drops the pitch claim
- [x] 3.3 `judge()` forces the measured range and adds `heard.measured`
  - Evidence: `_measured()` forces `range` to the measured min–max and sets
    `measured = len(notes)`; with no notes, `range` is empty
- [x] 3.4 The prose-salvage path is unchanged
  - Evidence: a non-JSON answer still keeps its words at `confidence: low`

## 4. Ease of use

- [x] 4.1 The hub shows the "pick the horn you play" line with no instrument
  - Evidence: one prominent line above the select
- [x] 4.2 The hub shows the three-step "Start here" strip with one
  - Evidence: `1 · pick your horn`, `2 · Start lesson`,
    `3 · just talk — tap "Start listening"`

## 5. Verification

- [x] 5.1 `test_app.py` coach-tool count updated (+ `record_take`, `show_visual`)
  and the visual checks added
  - Evidence: ALL PASS, 0 FAIL; the two count spots read 63 tools
- [x] 5.2 `openspec validate agent-record-visuals --strict`
  - Evidence: valid; all 21 other changes still valid
- [x] 5.3 The live agent serves the new tools and `/api/visual` answers
  - Evidence: `/api/coach/tools` → 63 with `record_take` and `show_visual`;
    `/api/visual?kind=chord&value=F%23-7&instrument=Eb` → 200 `image/svg+xml`,
    4949 bytes; a bad kind → 400

## Honest note on the tool count

`tools/catalog.py` held **61** tools at HEAD; the two named tools bring it to
**63**. Task 5 of the brief said "61 → 64" (a +3 delta), but only two tools were
specified (`record_take`, `show_visual`). No third tool was invented; the count
is the true 63. If a third tool was intended, name it and it can be added.
