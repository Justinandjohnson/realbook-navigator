# Proposal

## Why

The app can already record a solo over a tune, transcribe the horn line to notes
(Basic Pitch, Apache-2.0), quantise it and notate it, and it already knows the
tune's **bar grid and chord changes** for a scanned page (`/api/grid/{book}/{page}`,
which returns `bars` with their `cells`, the `key`, the `time` and the
`sections`). The two halves have never been joined: the solo is laid out on a
uniform measure guessed from a tempo, so bar 5 of the notation is not bar 5 of
the chart, and the player reads their own line with no idea what they played it
over.

This change joins them. **"My solo, on the chart"**: the existing monophonic solo
transcription is aligned to the tune's **own** bar grid, with the tune's **chord
changes printed above the stave**. It is the smallest thing that closes the loop,
and it is the one thing the gating licence analysis recommends as P7's first
deliverable (`iReal-Pro-P7-Licence-and-Feasibility.md`, "Recommended single first
deliverable for P7").

It is deliberately **not** stem separation and **not** chord recognition from a
mix. Those need a head we would have to train (the analysis is explicit: the
strong chord systems transfer from CC BY-NC-4.0 encoders — MERT/MuQ — and the
permissive route is to distil a small student from BTC, weeks of work). This
change adds **zero new ML and zero new licence risk**: it reuses Basic Pitch
(Apache-2.0, already shipped), the existing grid, the existing MusicXML harmony
writer, the vendored OSMD and the existing `Player`.

## What Changes

- **Align to the tune's own grid, server-side.** When the solo metadata names a
  tune/book/page whose page has a grid, the server reads the grid itself (through
  the same resolution `/api/grid` uses) and lays the transcribed notes out on the
  grid's bars. A bar number in the result is the same bar as the printed chart.
- **Print the tune's changes above the stave.** The grid's `cells` become
  MusicXML `<harmony>` elements above the solo's measures, in the player's
  written pitch, through the **existing** `chartexport/musicxml.py` harmony
  writer. A bar with no chord prints none; a cell whose root cannot be read as a
  note prints none, rather than inventing one.
- **Honest refusals, in one plain sentence each.** No grid for the page → say so
  and still return the notation on the take's own bar map (or a uniform grid).
  A grid whose measure count disagrees with the take's own read → say so, do not
  squash the take into the chart. Free time → notate the played rhythm and say
  the alignment is approximate.
- **Say which alignment was used, never imply it.** The result names whether it
  aligned to the chart's grid (naming the tune and page), to the take's own bar
  map, or to a uniform grid, and gives the counts behind that choice.
- **State the grid in the pane.** The existing "Your solo" pane states which grid
  the take aligned to (tune + page, or "free time"), beside the existing OSMD
  notation, and the take keeps playing through the **existing** `Player`.

## Capabilities

### New Capabilities

- `solo-on-chart`: aligning an existing monophonic solo transcription to a
  scanned tune's own bar grid and printing that tune's chord changes above the
  stave, reusing the existing transcriber, grid, harmony writer, notation
  renderer and player.

### Modified Capabilities

- None. `openspec/specs/` is empty (no change has been archived), so this is a
  new capability under `## ADDED Requirements`. The earlier `solo-chart` change
  (recording and transcription) is not modified: its routes, worker, quantiser
  and writer keep their behaviour.

## Impact

- `RealBook-App/server.py` — the solo worker gains a server-side grid read
  (extracted from `/api/grid`, one helper both call) and a grid-alignment step;
  the solo MusicXML writer gains optional per-measure harmonies, calling the
  existing `chartexport.musicxml` harmony function rather than a second one; the
  `/api/solo/result` payload gains the alignment fields. Existing routes keep
  their behaviour; the fallback (free time, the plain `bars` path) is unchanged.
- `RealBook-App/chartexport/musicxml.py` — the harmony writer's quality table
  gains the machine-read seventh spellings (`MA7`, `maj7`, `m7`, …) so a
  seventh chord over the stave is not printed as a plain triad.
- `RealBook-App/static/index.html` — the existing "Your solo" pane gains one line
  naming the grid it aligned to. No new transport; `window.BandSynth` and `Band`
  are untouched.
- `RealBook-App/test_app.py` — real checks for the new alignment, the printed
  harmonies and each refusal.
- No new dependency, no new model, no new licence. No new secret. New data is
  written only under the existing solo store.
