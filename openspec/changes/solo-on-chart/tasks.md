# Tasks

## 1. Author this change first

- [x] 1.1 Read the gating licence analysis and the phase description, and write the proposal, tasks and the `solo-on-chart` spec delta
  - Evidence: `iReal-Pro-P7-Licence-and-Feasibility.md` ("Recommended single first deliverable for P7") and `iReal-Pro-Integration-Plan.md` §4 P7 / §5 read first; this change's four files written before any implementation file was touched.
- [x] 1.2 Pass the validator before writing any implementation code
  - Evidence: `cd <worktree> && openspec validate solo-on-chart --strict` → `Change 'solo-on-chart' is valid` (run while the only files that existed were this change's own four).

## 2. Read the tune's grid server-side, once

- [x] 2.1 Extract the grid read `/api/grid` already does into one helper both call, so the solo and the grid route can never disagree
  - Evidence: `_grid_read(book, page, instrument, title)` in `server.py`; `api_grid` now calls it and keeps its exact statuses (`404` unknown book / unknown instrument / no changes, `422` no grid).
- [x] 2.2 Prove the grid route's behaviour is unchanged
  - Evidence: `test_app.py` still answers `/api/grid/rb1/40` with the cached 32-bar / 54-cell grid and its refusals, and the whole suite prints `ALL PASS`.

## 3. Align the take to the chart's bars

- [x] 3.1 In the solo worker, when the take names a book and page that has a grid, read the grid and quantise against the grid's bars
  - Evidence: `_solo_align(events, rec, grid, seconds)` in the solo section; grid path fills `align="grid"`, `grid_bars`, `take_bars`, `measures`, `align_timing`.
- [x] 3.2 Refuse, in one plain sentence, a grid whose measure count disagrees with the take's read, and keep the fallback notation
  - Evidence: mismatch path sets `align_note` naming both counts and leaves the chords unprinted; the plain `bars`/uniform fallback notation is returned unchanged.
- [x] 3.3 Keep the existing behaviour when there is no grid, and say so
  - Evidence: no-grid path returns the existing free-time / bar-map / uniform notation and an `align_note` sentence naming the book and page.

## 4. Print the tune's changes above the stave

- [x] 4.1 Extend the solo MusicXML writer to place the grid's chords as harmonies, reusing the existing harmony writer
  - Evidence: `_musicxml(..., chords=...)` places `chartexport.musicxml._harmony(chord)` above the measure; no second harmony writer is added.
- [x] 4.2 Print the chords in the player's written key, and print nothing for an empty or unreadable bar
  - Evidence: chords moved through `_changes_move` / `_shift_symbol` exactly as `/api/changes` moves them; a cell whose root is not a note name is skipped.
- [x] 4.3 Tidy the machine-read seventh spellings in the one harmony writer
  - Evidence: `chartexport/musicxml.py` `_KIND` gains `MA7` / `maj7` / `m7` / … so a seventh is not drawn as a triad; the chart editor's existing spellings still match.

## 5. The pane states the grid

- [x] 5.1 Add one line to the existing "Your solo" pane naming the grid the take aligned to, or "free time"
  - Evidence: `#solo-align` set from the result's `align` / `grid` / `align_note` in `static/index.html`; the OSMD render path and `Player` are unchanged.

## 6. Verify

- [x] 6.1 The change validates under `--strict`
  - Evidence: `openspec validate solo-on-chart --strict` → `Change 'solo-on-chart' is valid`; all ten changes in the tree validate.
- [x] 6.2 `test_app.py` prints `ALL PASS`
  - Evidence: `python3 test_app.py` with the three values exported from the launch agent → `ALL PASS`, coach tool count still `52 tools`. New checks added for the alignment, the printed harmonies, the written key, the writer rules and every refusal.
- [x] 6.3 A real end-to-end run against a spare-port server
  - Evidence: posted to `127.0.0.1:8965`. New keys `align`/`align_note`/`align_timing`/`grid`/`grid_bars`/`take_bars`/`measures`/`harmonies`/`chords`. A 32-bar take vs `rb1/40` (32-bar grid): `align=grid`, 128 notes, 32 measures vs 32 bars, **54 harmonies**, first chords `G-7 A-7 Bb6 C7 FMA7` (C part) / `E-7 F#-7 G6 A7 DMA7` (E flat part). The default 9-note lick: refused — *"…has 32 bars but the take reads 3, so the tune's chords were not printed and the take was not squashed into the chart"*, 0 harmonies. A no-grid page: refused plainly, still notated.
- [x] 6.4 A browser pass at 402×874 and 1280×800
  - Evidence: Playwright drove search → open the tune → open the pane → a real take → render. Both sizes: `errs: []`, OSMD SVG rendered (358 px / 522 px), `#solo-align` = *"Aligned to the chart: AUTUMN IN NEW YORK · rb1 p40 · 32 bars · 54 chords above the stave."*, and OSMD drew `Gm7 Am7 Bbmaj6 C7 Fmaj7 …` above the stave. Screenshot: `solo_on_chart_pane.png`.
- [x] 6.5 An adversarial pass and a concurrency check
  - Evidence: `eval/solo_on_chart_adversarial.py` → `ADVERSARIAL PASS` (30 checks). Hostile metadata (unknown book, out-of-range and below-range pages, a page that is not a number, no-grid page, a key with a space, a key that is not a key, a grid/take mismatch, an empty and a 43-byte take, a wrong sample rate, white noise, non-JSON metadata) all answer honestly with no 500. Concurrency: 6 simultaneous takes, 6 distinct ids, one identical result. What was tested and what was not is in `VERIFICATION.md`.
- [x] 6.6 Write `VERIFICATION.md` with what was proved and what was not
  - Evidence: `openspec/changes/solo-on-chart/VERIFICATION.md` — platform, the seven proofs, and eleven explicit things **not** verified.
