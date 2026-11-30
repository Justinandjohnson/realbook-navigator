# Proposal

## Why

The player asked: "make sure, instead of using a whole bunch of words, that you
use visuals, like on a keyboard or whatever, and make it a clear and simple
annotation so that it's easy to understand everything." Then, of the chord card
already shipped: "I don't really understand when you say A7 ... You would have
to show me what that is."

The ELI15 card was still mostly prose: a heading, three paragraphs and a row of
note chips. A player who does not read chord symbols learned nothing he could
look at.

## What Changes

- The plain-words card **leads with the picture**. When it is about a chord or a
  scale the card draws the app's own keyboard and staff, every key named, every
  tone labelled with its degree (root, 3rd, 5th, 7th).
- The words shrink to one short sentence under the picture, one comparison, one
  thing to try. The note chips stay as the written-pitch annotation.
- The instructions say the picture is the explanation, and that a chord is named
  the way the card labels it (the player's written pitch), not in concert pitch.

## Capabilities

### New Capabilities

- `visual-explanations`: an explanation of a chord or scale is a drawn keyboard
  and staff with a short annotation, not a paragraph.

### Modified Capabilities

None.

## Impact

- Modified: `RealBook-App/static/index.html` (the `explain` card and its CSS),
  `RealBook-App/server.py` (the ELI15 instruction block), `RealBook-App/test_app.py`.
- Added: `openspec/changes/visual-explanations/**`.
- Dependencies: none. It reuses `/api/visual?fmt=json`, whose picture already
  carries the keyboard, the staff and the note names.
