# Proposal

## Why

The coach could judge a take only from the notes a transcriber guessed: it never
heard the recording, so it could not say that a phrase rushed, that the tone
thinned out, or that the line drifted off the changes. Separately, the app had
grown to eight tools and seven panes with no single place that says where any of
them lives.

## What Changes

- A take can be judged by **listening to it**. `audition.py` sends the recording
  itself to an audio-capable model (`gpt-audio`) together with the tune, key,
  tempo and changes, and returns one JSON verdict: what was heard, and what to fix.
- `POST /api/audition/judge` hears the newest take (or one named by id) and stores
  the verdict on that take.
- The coach gains a `judge_take` tool, so "how did that take sound?" is answered
  from the audio rather than from the notes.
- `COACH_INSTRUCTIONS` now says plainly what it can hear: the microphone is closed
  except on push-to-talk, but a recorded take can be judged.
- The Solo pane gains **Hear this take and judge it**, and shows the verdict.
- `GET /api/map` serves one directory of where every feature lives, shown by a 🗺
  button in the chart header and by pressing `?`, and mirrored in `MAP.md`.

## Capabilities

### New Capabilities

- `ear-and-map`: hearing a recorded take and judging it, and one place that says
  where every feature lives.

### Modified Capabilities

None.

## Impact

- Added: `RealBook-App/audition.py`, `GET /api/map`, `POST /api/audition/judge`,
  `judge_take`, `MAP.md`.
- Modified: `RealBook-App/server.py` (route, tool, instructions, map),
  `RealBook-App/static/index.html` (Solo ear control, map screen),
  `RealBook-App/test_app.py` (58 tools).
- Dependencies: none added; the ear uses the OpenAI key the app already holds.
