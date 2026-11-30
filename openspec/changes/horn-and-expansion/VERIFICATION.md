# Verification

## Proved

| What | Evidence |
|---|---|
| The horn is on the take | take `70b3cf12381a44b9`, posted with **no** `learner_instrument`, came back `learner_instrument alto_sax`, `instrument Eb` |
| Names and staff agree | `notes[].name` `B3 B3 A3 Bb3` == musicxml pitches `B3 B3 A3 Bb3`; written − concert = 9 semitones on every note |
| Every upload site sends it | `learner_instrument` appears 8 times in `static/index.html` |
| Playing draws the notes | `#ex-show .nota .nnote` 28 heads for a 4-bar expansion; `g.on` lights during playback; coach picture 4 heads, 1 lit |
| Expansion starts from the page | `/api/exercise/expand?cat=scales&idx=3&page=7` bar 1 `A4 B4 C5 D5 E5 F5 G5` == that page's first read bar |
| Expansion stays in the key | bars 2-4 `B4 C5 D5 E5 F5 G5 A5` / `C5 D5 E5 F5 G5 A5 B5` / `E5 F5 G5 A5 B5 C6 D6` (A natural minor) |
| An unreadable page refuses | `tone/3/15` → `ok:false`, reason `text`, note naming why |
| The coach can do it | `expand_page` in the catalog (64 tools) and `case 'expand_page'` in the page |
| Suite | `test_app.py` ALL PASS, 64 coach tools, 9 new checks |

## NOT proved

- That the sound was audible: the button's state and the lit notes prove the synth was called and the picture animated; the browser was driven without audio output.
- Every page's readability: two pages were exercised (one readable, one not).
- The musical taste of the sequence: it is the page's figure moved up the key by fixed rules, and the choice of I, II, III, V is a practice convention, not a claim about the book.
- The packaged app before reinstall.
