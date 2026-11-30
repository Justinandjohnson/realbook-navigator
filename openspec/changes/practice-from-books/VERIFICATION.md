# Verification

## What was proved, and how

**The plan comes from the books.** `GET /api/practice/plan?book=rb1&page=56&instrument=Eb&title=BLUE BOSSA`
returned key `A minor`, qualities `{min7: 6, dom7: 4, half-dim: 3}` and five picks, each a
real page: `tone/3/15` (Overtones), `scales/3/7` (02 Natural Minor Scales, A),
`tone/13/9` (the Dorian mode), `tone/5/12` (II-V-I ideas), `tone/11/61` (Diminished scales).
Every `why` names its own book and page. Calling it twice returns the same pages in the same
order (asserted in `test_app.py`).

**Every pick is really on the shelf.** The first pick's page was fetched as
`/api/exercise/chart/tone/3/15` → 200, 1 499 034 bytes of PNG.

**A tune whose changes cannot be read still gets an honest plan.** `page=0` →
`changes_read: false`, the note *"The changes on this page could not be read (…), so this is a
warm-up plan rather than one built from the tune's chords."*, and warm-up picks rather than a
guess at the harmony.

**The practice is in the main view.** At 1440×900 the pane is 760 px beside an 840 px chart.
`Show the page` renders the shelf page at pane width with its book and page under it; `‹ back
to the picks` returns.

**The drill is the page.** `Drill it` on `scales/3/7` read the page (`readable: true`, 6 bars)
and ran `Bar 1 of The Complete Saxophone Scales Collection… page 7 - A4 B4 C5 D5.`
**A page with no music offers no drill**: `tone/3/15` produced
*"This page has no music the machine can read. Play it from the picture above - a drill here
has to come from the notes on the page, so it will not make one up."*

**No drill is injected into the reference panel.** `autoKeyDrill` is deleted; with the tune
open the side panel holds the changes and the coach's picture only.

**A running drill docks in the pane.** `position: static`, `#pp-drill`, 731 px wide, and it
scrolls itself into view when it starts. Closing the pane (or the sheet) moves it back to the
corner card, so a lesson never disappears.

**Phone.** 402×874: the pane is a bottom sheet above the voice dock and the header is one
55 px row. The extra header button had pushed the row into a wrap, so at ≤600 px five more
icons are hidden (map, band, isolate, listen, edit) — all still reachable through the coach.

**Suite.** `test_app.py` → `ALL PASS`, 0 failures, 434 checks, 63 coach tools.

## What was NOT proved

- **A full drill pass.** The drill was started with the fake microphone and stopped; grading a
  real played take against a shelf page's notes was not re-run in this build. The grading path
  is the one already proved for `run_drill`, and the targets here are notes read from the page.
- **A take recorded while a page is the practice**, i.e. the red Record button judging a tune
  while the practice pane is open. It uses the same paths and was not re-exercised.
- **Every book.** The shelf index covers all 1 585 sections, but only the pages BLUE BOSSA's
  plan names were read with the notation reader. A page that fails to read is handled and
  proved on one such page (`tone/3/15`).
- **The quality of the musical choice.** The rules are fixed and defensible, but the key pick
  can land on a melodic-minor page when a natural-minor page would be plainer for a
  C♯/A-minor tune, and the half-diminished pick falls back to a general "Diminished scales"
  page because few shelf labels say "half diminished".
- **The packaged window.** Verified against the LaunchAgent on :8900 (which serves the edited
  files from `/Users/jjohnson/Jazz`). The packaged 0.10.16 window on :8910 runs the old frozen
  server and does not have `/api/practice/plan`; this ships in 0.10.17.
