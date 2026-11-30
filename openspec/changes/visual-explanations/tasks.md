# Tasks

- [x] 1.1 Pass `openspec validate visual-explanations --strict` before release
  - Evidence: `Change 'visual-explanations' is valid`.
- [x] 2.1 The card draws the picture from `/api/visual?fmt=json` before its words
  - Evidence: `case 'explain'` reads `svg` from the facts call and pushes
    `'<div class="eli-pic">' + picture + '</div>'` immediately after the heading.
- [x] 2.2 The words are an annotation
  - Evidence: plain sentence, one comparison, one `Try this`, plus the note chips;
    the note list is no longer repeated as prose.
- [x] 3.1 A measured card for a chord
  - Evidence: `Coach.act('explain', {chord:'A7'})` with BLUE BOSSA open returned
    `shown: 'the chart pane'`, a 535 px picture 380 px tall, 4 filled keys, text
    `F♯4 root`, `A♯4 3rd`, `C♯5 5th`, `E5 7th`, and the caption
    `that is the F#7 arpeggio (root, 3rd, 5th, 7th)`.
- [x] 4.1 The instructions carry the rule
  - Evidence: `THE PICTURE IS THE EXPLANATION` and `Name a chord as the card's
    picture labels it (their book's written pitch), not in concert pitch.` are in
    `COACH_INSTRUCTIONS`; the prompt budget is 51 974 of 52 000.
- [x] 5.1 Suite and release
  - Evidence: `test_app.py` ALL PASS with 65 coach tools and two new guards;
    `release.sh` scan 0/0/0, installed 0.10.23.
