# Proposal — `songbook`

## Why

Everything the app knows about a tune's harmony is a **flat list of chord symbols**.
Verified this session: a record in `Library/harmony_ai/{rb1,rb2,nrb1,nrb2,nrb3}.json`
has exactly the keys `ok, title, composer, key, handwritten, chord_count, chords,
unclear, notes, seconds, source` — the same eleven keys on all 446 `rb1` pages — and
**no bar, beat or section field anywhere**. The pipes in the displayed `chord_line`
are our own `' | '.join(out)` display joins, not barlines.

That is enough to *show* the changes and to transpose them. It is not enough to
count bars, to loop a form, to know where bar 17 is, or to hand a grid to an
arrangement engine — which is exactly what the iReal-pro integration needs first.

iReal Pro solves this with a **bar-gridded chord model** stored in a documented,
reverse-engineered format, `irealb://`, with MIT reference parsers in the wild.
Two facts make that the right foundation here rather than a new vision pass:

1. The format is public knowledge with permissively-licensed parsers, so a
   compatible reader/writer is legitimate. Their *content* (community charts,
   SoundFont, style data, branding) is not, and is never shipped.
2. Reading it gives us **both** import/export **and** a bar grid for free, so a
   whole extra machine-read pass over our 1,900 scanned pages is not needed to get
   a grid.

This change builds that foundation and nothing that depends on it: the codec, the
user chart store, one bar-grid pass for our own tunes, and a plain chord-grid view
shown beside the scanned page. No audio, no synth, no engine — those are
`band-playback`.

## What Changes

- **A compatible `irealb://` reader/writer** (`RealBook-App/songbook/irealcodec.py`)
  that decodes a chart to a bar-gridded model and re-encodes it back, byte-for-byte
  for charts it round-trips. Fidelity is proved against the vendor's own published
  playlists already on disk (`~/Documents/irealpro-research/decoded-playlists.json`)
  by decode → re-encode → decode and comparing the two models. Those fixtures are
  **test data only and are never shipped**.
- **A bar-gridded chart model** — `{key, style, tempo, sections[], bars[], cells[]}`
  — with each bar carrying its chord cells, its repeat/rehearsal markings and its
  section, in JSON, in its own file, so nothing existing changes shape.
- **A user chart store** in the **app data directory**, not inside `Library/`
  (a first-run re-import compares file sizes and would clobber user files there).
  Import and export both go through the codec. Charts carry a stable id.
- **One on-demand, cached bar-grid pass for our own tunes** (`/api/grid/{book}/{page}`)
  asking the existing vision path for bars, beats and sections and writing the result
  to a **new** file beside `Library/harmony_ai/` — the existing `harmony_ai/*.json`
  files are never written to. A page with no grid is refused honestly.
- **A chord-grid view** (`static/index.html`) shown beside the scanned page as a
  view toggle: the same chartwrap, syncbox and annotation-layer geometry the app
  already uses, so an existing bar highlight or the chart-follow sync highlight
  lands on the right bar with no new maths.

## Capabilities

### New Capabilities

- `irealb-codec`: read and write the `irealb://` chart format, with a lossless
  round trip on charts the codec authored and a best-effort read of foreign charts.
- `chart-store`: a per-user store of bar-gridded charts in the app data directory,
  with import from and export to `irealb://`, and the rule that user data never
  lives where the first-run import would rewrite it.
- `bar-grid`: a computed, cached bar/beat/section grid for the app's own scanned
  tunes, stored beside but never inside the existing harmony records.
- `chord-grid-view`: the bar-gridded chart rendered as a DOM grid beside the
  scanned page, reusing the existing chartwrap, syncbox and annotation geometry.

### Modified Capabilities

None. Every existing route, record and view is untouched; this adds beside them.

## Impact

- **New:** `RealBook-App/songbook/` (`irealcodec.py`, `grid.py`, the model),
  `RealBook-App/eval/songbook_*` test scripts, `openspec/changes/songbook/**`.
- **Modified:** `RealBook-App/server.py` (the grid route, the chart-store routes,
  the import/export routes); `RealBook-App/static/index.html` (the grid view and
  the view toggle); `RealBook-App/test_app.py` (codec round-trip, grid route,
  store escape checks); `RealBook-App/.gitignore` (the chart store, if it can ever
  appear in-tree).
- **No new dependency** that is not permissively licensed. No secret is added; the
  OpenAI and OpenRouter keys stay in the launchd plist and are supplied at runtime.
- **Never shipped:** any vendor chart file, playlist, SoundFont, style data or
  branding. Fixtures used to prove the codec stay in test data.
