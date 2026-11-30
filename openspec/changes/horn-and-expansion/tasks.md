# Tasks

- [x] 1.1 The take carries the horn, and names and staff come from the same written pitch
  - Evidence: `_solo_finish` resolves `learner_instrument` (falling back to `LEARNER.read()['active_instrument']`) and draws `xml_notes` from `midi_written`. A take posted with no horn came back `learner_instrument alto_sax`, notes B3/B3/A3/Bb3 (concert 50/50/48/49, written 59/59/57/58) and musicxml pitches `B3 B3 A3 Bb3` - identical.
- [x] 2.1 Every take-upload site sends the horn
  - Evidence: `learner_instrument` appears 8 times in `static/index.html` (three solo metas, the drill meta, the reads).
- [x] 2.2 A take without a horn uses the horn the app is set to
  - Evidence: `horn = LEARNER.read().get("active_instrument")` in `_solo_finish`; proved by the take above, which sent no horn.
- [x] 3.1 Playing notation also draws it, lighting each note
  - Evidence: `Notation.picture` renders a five-line staff with one `g.nnote` per note; `#ex-show .nota .nnote` = 28 heads for a 4-bar expansion, `g.on` present while sounding; the coach picture shows 4 heads and lights 1 mid-play.
- [x] 4.1 A page can be expanded from its own figure
  - Evidence: `GET /api/exercise/expand?cat=scales&idx=3&page=7` returns bar 1 `A4 B4 C5 D5 E5 F5 G5` (the page's own first bar) then `B4 C5 D5 E5 F5 G5 A5`, `C5 …`, `E5 …` - the same figure moved up A natural minor.
- [x] 4.2 An unreadable page offers no expansion
  - Evidence: `tone/3/15` returns `ok:false`, reason `text`, note "this page cannot be read, so there is nothing here to build on".
- [x] 5.1 Suite and spec
  - Evidence: `test_app.py` ALL PASS, 64 coach tools; `openspec validate horn-and-expansion --strict` valid.
