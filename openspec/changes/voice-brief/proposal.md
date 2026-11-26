# Proposal

## Why

The voice coach already knows what is on screen — it calls `read_screen`, it can
read the tune's changes, and it sees the player's practice state — but there is no
single way for a player to ask "brief me on this" and get a short, spoken
orientation to the page they are looking at. Today the player either asks several
questions or gets a read-out of the chart, which is the opposite of how a teacher
sits next to you. A one-breath briefing — the tune, its key, what the page shows,
and where the player is in their practice — is the missing move.

## What Changes

- **One new coach tool, `brief_page`.** It returns a short briefing of the open
  page — the tune, its key and form, what the chart shows and the player's practice
  state — built only from state the app already holds, so the coach already knows
  the page. `COACH_TOOLS` goes from 41 to 42; the new tool is implemented in
  `window.Coach.act`.
- **A "Read me this page" control** in the voice dock. It asks the coach to brief
  the page through the existing realtime session — no new transport, no new server
  route — so the briefing is spoken.
- **A briefing section in `COACH_INSTRUCTIONS`.** It tells the coach to brief in
  one to three sentences, in a musician's voice, and never to read the chart's
  changes or the tool's fields back word for word.
- **`test_app.py`** asserts the new tool count (41 → 42) and that `brief_page`
  is present.

Nothing existing changes: the WebRTC client, the mic gate, the Jev turn gate and
every existing coach tool keep their current behaviour.

## Capabilities

### New Capabilities

- `coach-briefing`: a single spoken, conversational briefing of whatever page is
  open, drawn only from real application state, triggered by voice or by one tap.

### Modified Capabilities

None — this is an additive capability; no existing requirement changes.

## Impact

- `RealBook-App/server.py` — one new entry in `COACH_TOOLS`, one new section in
  `COACH_INSTRUCTIONS`. No new routes.
- `RealBook-App/static/index.html` — one new `case 'brief_page'` in
  `window.Coach.act`, and a small control in the voice dock that reuses the
  existing session.
- `RealBook-App/test_app.py` — the tool-count assertion (41 → 42) and a presence
  check for `brief_page`.
- No new secrets, no new dependencies, no new transport. The OpenAI and OpenRouter
  keys stay in the launchd plist and are supplied at runtime.
