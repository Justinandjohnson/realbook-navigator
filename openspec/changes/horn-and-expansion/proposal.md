# Proposal

## Why

The player, on alto saxophone, saw note names a major sixth above the staff
underneath them: "if I'm on saxophone, why is it giving notes for tenor sax
still in the exercises and stuff that it's showing me?" The cause was a missing
field, not a wrong interval - a take assembled without the horn wrote the names
at written pitch but drew the staff at concert pitch.

The player also asked for two things about notation: "make sure its playing the
notes in the pdfs as well or replciating them int he panel instead of jsut
playing them seperate" and "it needs to be able ot take the pdf exereises and
expand on them".

## What Changes

- Every take carries `learner_instrument`; when it is missing the server uses
  the horn the app is actually set to. Note names and the drawn staff are
  derived from the same written pitch, so they cannot disagree.
- Any notation the app plays is also drawn, on a staff in the panel, with each
  head lighting as it sounds - the coach's picture, a read page, and an
  expansion.
- A page of a practice book can be expanded: the figure printed on that page is
  sequenced up the key the page is written in (I, II, III, V), drawn and played.
  Every note comes from the page; nothing is invented. A page that cannot be read
  says so and offers no expansion.

## Capabilities

### New Capabilities

- `horn-and-expansion`: the take is written in the player's own part, and a
  page's own figure is what any expansion is built from.

### Modified Capabilities

None.

## Impact

- Modified: `RealBook-App/server.py`, `RealBook-App/static/index.html`,
  `RealBook-App/tools/catalog.py`, `RealBook-App/test_app.py`.
- Added: `openspec/changes/horn-and-expansion/**`.
- Dependencies: none.
