# Proposal

## Why

The coach explained a chord in words — "on your alto sax that means the written
notes would be: D, F#, A and C" — and the player got a sentence and no picture.
The player asked, plainly: show the notes it wants me to practise, on notation
and on a piano, with a plain-English explanation, "like you did earlier".

Three measured causes:

- `visual.py` can draw a `chord`, a `scale` and an `interval` only. A player
  practising an **arpeggio** (the chord's notes one at a time) or a line the
  coach just named is neither, so there was nothing correct to ask for.
- With a page open, `show_visual` **replaced** `#sh-side` outright, which also
  destroys the reader's WHAT IT DRILLS / READ THE NOTES text.
- Nothing in the picture explains what it is for. The player wants an ELI15
  layer — which note is the root, which is the third — not just note names.

## What Changes

- `visual.py` gains two kinds: **`arpeggio`** (a chord's tones drawn one after
  another on the staff, with each tone named by its degree) and **`notes`** (an
  explicit list of written notes, e.g. `D4 F#4 A4 C5`, drawn exactly as given
  and never transposed, because those notes are already written pitch).
- Every chord and arpeggio picture carries an **ELI15 caption** in plain
  English: the chord's notes in order with root / 3rd / 5th / 7th named, and one
  sentence on what to do with them.
- The page's `show_visual` handler **prepends** the picture into the reference
  pane and scrolls to the top, so a reader page keeps its own text underneath
  the picture instead of being wiped.
- The catalog's `show_visual` accepts the two new kinds and its description
  requires the picture whenever the coach names notes to practise.
- `COACH_INSTRUCTIONS` states the rule: naming notes without drawing them is a
  fault; draw first, then talk.

## Capabilities

### New Capabilities

- `coach-visuals`: the coach always draws what it tells the player to play —
  arpeggios and explicit note lists, on a piano and a staff, with a plain-English
  reading of the chord.

### Modified Capabilities

None.

## Impact

- Modified: `RealBook-App/visual.py`, `RealBook-App/tools/catalog.py`,
  `RealBook-App/static/index.html`, `RealBook-App/server.py` (instructions),
  `RealBook-App/test_app.py`.
- Added: `openspec/changes/coach-visuals/**`.
- Dependencies: none. Rendering stays pure standard library and deterministic.
