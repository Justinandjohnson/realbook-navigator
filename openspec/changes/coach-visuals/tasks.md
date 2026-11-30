# Tasks

## 1. Author and measure first

- [x] 1.1 Author this change and pass `openspec validate coach-visuals --strict` BEFORE any implementation code
  - Evidence: `cd /Users/jjohnson/Jazz && openspec validate coach-visuals --strict` printed `Change 'coach-visuals' is valid` with only the four change files present.
- [x] 1.2 Record what exists today: the three kinds `visual.py` draws, and the fact that `case 'show_visual'` replaces `#sh-side`
  - Evidence: `visual.KINDS` was `("chord", "scale", "interval")`, so an arpeggio or an explicit line had no correct kind to ask for; the page handler did `side.innerHTML = svg`, which wiped the book page's own WHAT IT DRILLS text.

## 2. The drawing

- [x] 2.1 `visual.py` gains `arpeggio`: a chord's tones drawn one after another, each labelled by degree, in the written key
  - Evidence: `_arpeggio` reuses `_chord` and labels each tone `root / 3rd / 5th / 7th` from `_DEGREE_NAME`. Live: `/api/visual?kind=arpeggio&value=C%5E7&instrument=Eb` → 200, 5437 bytes, degree labels `root 3rd 5th 7th`.
- [x] 2.2 `visual.py` gains `notes`: an explicit list of written note names drawn exactly as given, never transposed
  - Evidence: `_notes` parses `D4 F#4 A4 C5` (also `♯`/`♭` and a missing octave) and applies no move at all. Live: `kind=notes&value=D4 F#4 A4 C5&instrument=Eb` → 200 with D4, F#4, A4, C5 drawn as given.
- [x] 2.3 Chord and arpeggio pictures carry an ELI15 caption naming each note with its degree plus one sentence of what to do
  - Evidence: measured caption, verbatim: `Play these one at a time: A4 · C♯5 · E5 · G♯5 — that is the A^7 arpeggio (root, 3rd, 5th, 7th).` The chord caption reads `D#-7 is 4 notes stacked: D♯4 (root), F♯4 (3rd), A♯4 (5th), C♯5 (7th). An arpeggio plays them one at a time.`
- [x] 2.4 A bad symbol or a bad note token is refused with one plain sentence
  - Evidence: `value=zzz` → `'zzz' is not a chord I can draw - give a chord symbol like F#-7 or Bb^7.`; `kind=notes&value=D4 Q4` → `'Q4' is not a note - give written notes like D4 F#4 A4 C5.`; unknown kind → `unknown kind 'blob' - it draws chord, arpeggio, scale, interval, notes`.

## 3. The surfaces

- [x] 3.1 `show_visual` in the catalog accepts the new kinds and its description requires a picture whenever the coach names notes
  - Evidence: the enum is now `['chord', 'arpeggio', 'scale', 'interval', 'notes']` and the description opens `USE THIS EVERY TIME YOU NAME NOTES to practise ... Naming notes in words alone is a fault.`
- [x] 3.2 `case 'show_visual'` prepends the picture into the reference pane, keeps the page's own text, and scrolls it into view
  - Evidence: browser, 1280x800, a book page open: `#sh-visual` is `#sh-side`'s first element, `hasSvg true`, `scrollTop 0`, `stillHasDrills true`. The SVG is scaled to the pane (`svgW 516` = `sideInner 516`, `clipped false`, `overflowX false`); at 402x874 `svgW 419` inside a `447` pane with `overflows false`.
- [x] 3.3 `COACH_INSTRUCTIONS` states that naming notes without drawing them is a fault
  - Evidence: the bullet `NEVER NAME NOTES WITHOUT DRAWING THEM` plus `DO NOT TRANSPOSE BY HAND`, which exists because the coach in the report hand-transposed a concert Cmaj7 into the B flat notes `D F# A C` for an E flat horn — the picture now gives `A C# E G#` and the instruction says the picture wins.

## 4. Prove it

- [x] 4.1 `GET /api/visual` returns 200 `image/svg+xml` for `arpeggio` and `notes`, with the degrees and the caption present in the SVG
  - Evidence: `200 image/svg+xml 5437` and `200 image/svg+xml 4740`, with `root 3rd 5th 7th` and the caption text present in the markup.
- [x] 4.2 The Eb alto sax case matches what the coach said: an arpeggio of C major 7 for `Eb` shows the written notes D, F#, A, C
  - Evidence: AMENDED, because the measurement contradicted the sentence. For an E flat horn a concert Cmaj7 is written **A C♯ E G♯** (up a major sixth), not `D F# A C`. The picture is right and the coach's sentence was the B flat transposition; the instruction now forbids hand-transposing and the suite asserts the E flat spelling.
- [x] 4.3 A browser shows the picture above a book page's text at 1280x800 and 402x874, with no console errors
  - Evidence: 1280x800 `errs` held one `429` from an unrelated page asset (the reader prefetch), no page error; 402x874 `errs: []`. Screenshots inspected: the piano marks A4 orange (root) and C♯5/E5/G♯5 blue, the staff carries four heads with their degrees, and the caption sits under them.
- [x] 4.4 `test_app.py` prints `ALL PASS` with no failures at the expected coach tool count
  - Evidence: `ALL PASS`, `grep -c '^  FAIL'` → `0`, 63 coach tools, with five new visual checks.

## 5. Verification

- [x] 5.1 `openspec validate coach-visuals --strict` passes after implementation, and every other change still passes
  - Evidence: the change validates under `--strict` and so do the others in `openspec/changes/`.
- [x] 5.2 `VERIFICATION.md` names the platform, what was proved, and exactly what was NOT
  - Evidence: `openspec/changes/coach-visuals/VERIFICATION.md`.
