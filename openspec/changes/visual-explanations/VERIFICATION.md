# Verification — visual explanations

## What the card does now

| Part | Before | Now |
|---|---|---|
| Lead element | a heading and three paragraphs | the app's own picture: 14-key keyboard, five-line staff, every key named |
| Degrees | named only in prose ("root, 3rd, 5th, 7th") | written on the picture at each note: `root`, `3rd`, `5th`, `7th` |
| Words | plain + comparison + try + a note list in prose | one plain sentence, one comparison, one thing to try, and the note chips as annotation |
| Naming | coach free to say the concert name | instruction: name it as the picture labels it (the book's written pitch) |

## Measured

- `Coach.act('explain', {topic:'what an A7 chord is', chord:'A7', …})` with BLUE
  BOSSA open on an E♭ profile returned `shown: 'the chart pane'`, `facts:'F#4 A#4
  C#5 E5'`; the picture was 535 px wide and 380 px tall; 4 keys filled; the
  picture's own text read `F♯4 root`, `A♯4 3rd`, `C♯5 5th`, `E5 7th`, `middle C`,
  and the caption `Play these one at a time … that is the F#7 arpeggio (root, 3rd,
  5th, 7th)`; the chips read `F#4 A#4 C#5 E5` — the same four notes as the keys.
- Prompt budget after the instruction changes: **51 974 of 52 000** (the new lines
  were paid for by trimming three older bullets; the cap was not raised).
- `test_app.py`: **ALL PASS**, 65 coach tools, with new guards that the card
  contains `div.eli-pic`, that the picture comes from `d.svg` (`&fmt=json`), and
  that the instructions state `THE PICTURE IS THE EXPLANATION`.

## NOT proved

- That the picture *looks* right to the player at every window size: measured at
  1440×900 only (535 px pane). The phone layout was not re-measured for this card.
- That the voice model obeys "name it as the picture labels it" in speech — that
  needs a real microphone; only the instruction text and the card were exercised.
- That every chord symbol renders: one chord (A7) and the existing scale path were
  exercised; unusual symbols (`C7alt`, `F#-7b5`) rely on `/api/visual`, which was
  already the guard for the rest of the app.
