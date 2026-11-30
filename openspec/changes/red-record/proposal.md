# Proposal

## Why

Working on a tune means playing it and wanting to know how it went, but today a
free take is two panes away and the coach has no idea what you were practising
unless a drill happened to be running. The player asked for one red button that
records and then has the playing judged **against the song they are practising**.

## What Changes

- One **red Record button** in the voice dock, visible everywhere: press to
  record, press again to stop. No count-in, no drill, no menu.
- The take carries the **practice context** it was played in: the open tune, its
  book and page, the player's written key, the tempo, and the bars being looped.
- On stop the existing pipeline runs unchanged - transcribe, then judge with the
  tune's own changes and the looped bars as the focus - and the verdict lands in
  the pane built for it, with the notation of what was played.
- With no tune open the button still records, and says plainly that it can only
  describe the playing, not compare it with a tune.

## Capabilities

### New Capabilities

- `red-record`: one button that records a take inside the tune being practised
  and has it judged against that tune's changes.

### Modified Capabilities

None.

## Impact

- Modified: `RealBook-App/static/index.html` (the dock button and its wiring),
  `RealBook-App/server.py` (the judge accepts the practised bars),
  `RealBook-App/audition.py` (the prompt uses them), `RealBook-App/test_app.py`.
- Added: `openspec/changes/red-record/**`.
- Dependencies: none. It reuses `record_take`, `/api/solo/*` and `/api/audition/judge`.
