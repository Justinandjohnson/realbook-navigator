# Proposal

## Why

A full verification sweep against the running app found two places where a correct
chart was quietly answered with something wrong rather than with the truth.

1. **A bare note name got a stone wall.** The saxophone fingering chart keys its
   notes by written pitch *with* an octave (`Bb3`, `Bb4`, `Bb5`), but a player or the
   coach naturally says "show me a Bb". The route answered `no fingering for 'Bb'`,
   and the page's own refusal named a range it did not have ("up to F#6" when the
   chart's high note is F6). A fingering is **not** the same in every octave - low Bb
   uses the whole tube, Bb4 the bis key, Bb5 a side key - so silently picking one
   would teach the wrong fingers. The honest answer names the octaves available.

2. **The editor lost a sharp key.** Opening a tune whose written key is C# minor and
   pressing Edit seeded the chords correctly but showed the key as **C**, because the
   editor's key list held only the common spellings (`C, Db, D, Eb, E, F, F#, Gb, G,
   Ab, A, Bb, B`). The chart then exported with the wrong key signature while printing
   the right changes - the worst kind of error, because it looks fine.

## What Changes

- `Library/fingering.py` gains `octaves_for(note)`: every drawn spelling of a bare
  note's pitch class, ordered by octave; `[]` when the note already carries an octave.
- `GET /api/fingering/{note}` uses it: a bare note is refused with one sentence naming
  the octaves the chart actually draws, instead of a blanket "no fingering".
- The page's `show_fingering` answer explains the same thing in the player's words, and
  its range sentence is read from the chart instead of hardcoded.
- The editor's key list carries **every** key the chart can hold (`C#, D#, G#, A#`
  added), and the render appends the chart's own key if it is ever absent, so a chart's
  key can never silently fall back to C.

## Capabilities

### New Capabilities

- `fingering-and-keys`: a chart's own key and a note's own octave are stated, never
  guessed, on the page and on the route.

### Modified Capabilities

None. `openspec/specs/` holds no archived capability yet.

## Impact

- Modified: `Library/fingering.py`, `RealBook-App/server.py` (one refusal branch),
  `RealBook-App/static/index.html` (the fingering hint and the editor key list).
- Added: `openspec/changes/fingering-and-keys/**`.
- Dependencies: none. No route is added or removed; the tool catalog is unchanged at 58.
