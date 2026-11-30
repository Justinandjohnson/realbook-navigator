# Proposal

## Why

The player asked for one thing: the coach must be able to explain anything in
the app at a fifteen-year-old's level when asked - "ELI15 everything". Today the
instructions ask for plain words, but nothing forces it: there is no rule for
what to do when someone says "explain", "simpler", or "I don't get it", no
everyday comparison, and nowhere to put a longer explanation except speech,
where the coach is told to stay under three sentences. Asked to explain, it
either lectures or hand-waves.

## What Changes

- A new coach action, `explain`, puts a plain-words card on screen: the coach's
  own one-or-two-sentence meaning, one everyday comparison, and one thing to
  try - plus the app's own facts (the notes of the chord or scale being
  explained) and a **Hear it** button, so the words and the sound agree.
- The instructions gain an ELI15 rule: when the player asks to explain,
  simplify, or break something down, the answer assumes no theory, defines every
  term the first time in six words or fewer, uses one everyday comparison and one
  example from what is on screen, speaks three sentences at most, puts the full
  version on the card, and checks understanding by asking them to play the thing
  rather than asking "does that make sense".

## Capabilities

### New Capabilities

- `explain-simply`: everything the app shows - a chord, a scale, a drill, a page,
  why the E flat book exists - can be explained in plain words on request, with
  the app supplying the facts and the sound.

### Modified Capabilities

None.

## Impact

- Modified: `RealBook-App/static/index.html` (the `explain` case and its card),
  `RealBook-App/tools/catalog.py` (one action), `RealBook-App/server.py`
  (instructions), `RealBook-App/test_app.py`.
- Added: `openspec/changes/explain-like-im-fifteen/**`.
- Dependencies: none. It reuses `/api/visual?fmt=json`, `Notation.play` and the
  coach-tab visual host.
