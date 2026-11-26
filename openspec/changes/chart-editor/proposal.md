# Proposal — `chart-editor`

## Why

The app can **show** a tune and **practise** it, but it cannot **change** the
chart and it cannot **take the chart anywhere**. Two gaps sit in the way of a
usable tune:

1. **No in-place edit.** A machine read of a printed page is noisy — a chord is
   misread, a bar is wrong, the key is spelled oddly. Today the only thing you
   can do about it is annotate *on top of* the scan, never correct what the
   chart says. The `irealb`-shaped bar-gridded model the app is gaining gives us
   the right thing to edit: a bar carrying cells, and a cell carrying a chord.
   Editing that model is the missing half of "we have a grid".
2. **No export.** A chart the app holds is trapped in the app. A player wants to
   take it to a rehearsal — as a shareable `irealb://` URL, as a MIDI file to
   drop into a DAW or a hardware sequencer, as notation, as a practice track, or
   as a plain setlist to read off a stand. The plan names exactly these five
   (P6): `irealb://`, MIDI, MusicXML, audio, setlist text.

This change builds the **editor** and the **exports** and nothing that depends
on them. It reuses the patterns the app already has — the chart **sheet**, the
side **panel** the solo pane and the reference panel use, the MusicXML writer
already used for exercise pages and the vendored OpenSheetMusicDisplay that
renders it — rather than building a second app inside this one.

The bar-gridded model and the `irealb://` codec are authored by a **separate,
parallel change** (`songbook`, P0–P2). This change touches that model **only as
a plain shape** — a dict of `{key, style, tempo, sections[], bars[], cells[]}` —
and never imports or requires `songbook`'s files. Where the two meet, the
integration pass reconciles any small difference; nothing here is blocked on it.

## What Changes

- **An editor pane in the chart sheet** (`static/index.html`), opened from a
  header button exactly the way the solo pane and the reference panel open: a
  DOM chord grid whose cells can be tapped. No new app, no new chrome — the same
  `.sheet` / `.panes` / `<aside>` furniture.
- **Edit the grid in place**: change, add, move and delete the chord in a cell;
  change a bar's beat count; insert and delete a cell; move a cell left/right;
  set a cell's alternate chord.
- **Edit the tune**: key, tempo, style, time signature, sections (A/B/C/D, Intro,
  Verse), repeat brackets, endings, final barline and a bar's rehearsal mark.
- **Every edit is visible immediately** in the grid and **persists**: the chart
  is kept in the browser's own store (`idb`), the same store the bar maps,
  practice log and annotations already use, so an edit survives a reload with no
  server round-trip.
- **Five exports** (`RealBook-App/chartexport/`, pure functions over the chart
  dict, reached through `server.py` routes so the browser never builds a file by
  hand):
  - `irealb://` — the chart as the documented, format-compatible URL (the
    format only; **no vendor content**).
  - **MIDI** — a Standard MIDI File (format 1) rendered from the grid: a
    one-measure count-in, then per-part tracks, deterministic for a fixed seed.
  - **MusicXML** — the chart as MusicXML 3.1, rendered in the browser by the
    vendored OpenSheetMusicDisplay the exercise pages already use.
  - **Audio** — the **rendered band track for the tune when it exists** (the
    band slot a later change fills). When there is no band track, the export says
    so plainly; it never invents a file.
  - **Setlist / plain text** — a list of tunes with title, key, tempo (and
    composer), for reading off a music stand.
- **Coach tools for the editor and the exports**: `edit_chord`, `set_chart_key`,
  `set_chart_feel` (tempo/style/time), `edit_section`, `read_chart_grid`,
  `export_chart`. `COACH_TOOLS` in `server.py` and the `case '…':` labels in
  `window.Coach.act` stay in agreement, and the tool-count assertion in
  `test_app.py` is updated (42 → the new count).

## Capabilities

### New Capabilities

- `chart-editor`: an in-place editor over the bar-gridded chart model — set,
  add, move and delete a cell's chord, change the key, tempo, style, time,
  sections and repeats, with every edit rendered immediately and persisted, and
  with malformed input refused plainly.
- `chart-export`: the five exports — `irealb://`, MIDI, MusicXML, audio (the
  band track when present), and setlist plain text — each a pure function of the
  chart model reached through a route, each correct enough to be re-read by its
  own reader, and each carrying no vendor content.

### Modified Capabilities

None. Every existing route, record and view is untouched; this adds beside them.
The one existing file that changes behaviour is the chart sheet, which gains a
pane and a header button — nothing already on the sheet behaves differently when
the editor is closed.

## Impact

- **New:** `RealBook-App/chartexport/` (`__init__.py`, `model.py`,
  `irealb.py`, `midi.py`, `musicxml.py`, `setlist.py`, `audio.py`),
  `RealBook-App/eval/chart_editor_*` test scripts (with a tiny fixture chart),
  `openspec/changes/chart-editor/**`, `VERIFICATION.md`.
- **Modified:** `RealBook-App/server.py` (the export routes and the new
  `COACH_TOOLS`); `RealBook-App/static/index.html` (the editor pane, the grid,
  the `DB` store list, the coach `act` cases); `RealBook-App/test_app.py` (the
  editor, the five exports, the hostile-input refusals, the tool count).
- **No new dependency.** MIDI and MusicXML are written by hand (no library); the
  notation is drawn by the OpenSheetMusicDisplay already vendored (BSD-3); the
  audio path serves a file the app already has. Nothing that is not
  MIT/Apache/BSD is added.
- **Never shipped:** any vendor chart file, playlist, SoundFont, style data or
  branding. The format is used; their content is not. Fixtures used to prove the
  format live in test data only.
- **No secret is added**; the OpenAI and OpenRouter keys stay in the launchd
  plist and are supplied at runtime. The launchd plist is never read into, or
  written from, any file in this change.
