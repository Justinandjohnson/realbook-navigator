# Proposal

## Why

A drill and the AI coach were separate tools. A drill recorded the player,
transcribed the notes and graded them against targets, and stopped there: the
player got ✓ and ✗ but no sentence about how it sounded, and never saw what
they were playing while they played it. The ear (`audition.py`) existed but had
to be asked for by hand from the solo pane. A lesson therefore did not run like
a teacher - it ran like a tuner, a recorder and a judge in three different
places.

The player asked for the loop to be joined: record, watch the pitch live, hear
the take judged automatically, and get one small conclusion that says whether
to play it again.

## What Changes

- While a drill records, the tuner opens itself and shows the live note, its
  frequency and how far off centre it is. It closes when the recording ends.
- After every try is transcribed and graded, the take is sent to
  `POST /api/audition/judge` automatically - no button - and the answer is
  rendered as one compact teacher card in the drill panel.
- The card carries the grade, what the ear heard (notes, range, timing), the
  ear's one-sentence verdict, the single most useful thing to work on, the bars
  to look at, and the ear's own confidence, then closes with an explicit
  **do it again** or **move on**.
- When the ear cannot answer, the card says why in plain words and states that
  the transcript grade still stands, so a service blip never blocks practice.
- The drill result logged to `/api/drill/log` carries the ear's verdict with it.

## Capabilities

### New Capabilities

- `practice-loop-sync`: one drill try ending in live pitch feedback, an
  automatic listening judgment, and a single teacher-style conclusion.

### Modified Capabilities

None. The ear and its route are unchanged; this change only calls them from the
practice loop.

## Impact

- Modified: `RealBook-App/static/index.html` (the Drill panel, `capture`, and
  `runStep`).
- Added: `openspec/changes/practice-loop-sync/**`.
- Dependencies: none added. No server route, model or licence change.
- Unchanged: the ear, the map, the solo pane, the drill log schema.
