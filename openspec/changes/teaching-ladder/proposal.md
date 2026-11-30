# Proposal

## Why

The player asked for two things the coach still cannot do:

> "we want to make sure it can teach the user difficult concepts using its tools and
> going eli15 to start and gradually increasing it as the user learns or rather is
> exxposed to more terminology. we also need ot make sure it knows what w'eve played
> or practice and haven't."

Today the coach explains in plain words once, and then explains in plain words again
forever. It has no memory of which words the player has met, so it either repeats
"the third, the middle note of the chord" on the hundredth time, or - worse - uses
"guide tone" the first time as if it were obvious. There is also no way for it to
answer "what have I played this week?" with anything but the tunes the player chose
to log by hand; the takes and drills sit on disk and in the browser store, unread.

## What Changes

- A **terminology ladder** kept on the server, per term and per concept: stage 1 the
  player has never met it (plain words only), stage 2 it has been introduced (the
  term may be used, defined in six words each time), stage 3 the player has
  demonstrated it (used freely, no definition). Terms enter at stage 1 and advance
  only on evidence.
- `explain` records the terms a card used and, when the player shows they understood
  it - by playing it back - advances those terms. Its result says what the player now
  knows, so the next turn can use the word.
- A **practice memory** the coach can read: every take on disk (tune, when, how many
  notes, judged or not), every drill result, and the hand-logged practice days, in
  one read - plus what is in the player's essentials that has never been played.
- The instructions state the ladder and forbid advancing it because the player said
  "ok".

## Capabilities

### New Capabilities

- `teaching-ladder`: a term or concept climbs three stages only on demonstrated
  understanding, and the coach's wording follows the stage.
- `practice-memory`: the coach can answer what has been played, drilled and logged -
  and what has not - from the app's own records.

### Modified Capabilities

None. `explain` and `practice_log` keep their jobs and gain inputs and outputs.

## Impact

- Added: `RealBook-App/terms.py`, `openspec/changes/teaching-ladder/**`.
- Modified: `RealBook-App/server.py` (term store, `/api/terms`, `/api/memory/takes`,
  instructions), `RealBook-App/static/index.html` (`explain` records terms and shows
  the stage, `practice_log` returns the memory), `RealBook-App/tools/catalog.py`
  (`explain` gains `terms` and `understood`, `practice_log` says it reads the takes),
  `RealBook-App/test_app.py`.
- Dependencies: none. No new coach action, so the realtime payload budget is
  unchanged in count - and must still fit `REALTIME_BUDGET`.
- Stored: `/Users/jjohnson/Jazz/coach_terms.json`.
