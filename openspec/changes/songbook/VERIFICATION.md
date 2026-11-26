# Verification — `songbook`

What was proved, on what platform, and what was **not**.

## Platform

- macOS (darwin), `/opt/homebrew/bin/python3` 3.14.2, `fitz` (PyMuPDF).
- App served by `/Users/jjohnson/Jazz/RealBook-App/server.py` (FastAPI + uvicorn),
  run against `REALBOOK_HOME=/Users/jjohnson/Jazz` — the same data roots as the live
  app on `127.0.0.1:8900` (the live process was never touched).
- Browser: the same app served on a spare port (`PORT=8915`), driven by Playwright at
  1280×800 and 402×874.
- The vision path used for the grid is the app's existing one, `Library/chordai.py`
  (hosted OpenAI vision, model `gpt-4o`), with the launchd `OPENAI_API_KEY`.

## Fixture provenance (test data only — never shipped)

The codec is proved against the vendor's own published playlists, which were
decoded once during the research phase and live **outside this repository** under
`~/Documents/irealpro-research/`:

- `main-playlists.html` — the six real `irealb://` playlist URLs (2,237 songs).
- `decoded-playlists.json` (1,071,117 b) — the researcher's own decode of the same set.

These are **test data only**. No vendor chart, playlist, SoundFont, style data,
font or branding is embedded, shipped or required by any file in this change. The
only vendor-format string committed anywhere is the small synthetic chart built
in-process by `test_app.py`. A release scan finds no vendor content (the codec is a
clean-room reader/writer of a format that is public knowledge, with MIT reference
parsers in the wild).

## What was proved

### The codec (`songbook/irealcodec.py`)

- `eval/songbook_codec.py`:

  ```
  vendor charts decoded              : 2237
    with title+key+style+time+bars   : 2237
    decode->encode->decode identical : 2237
    plain text matches the researcher: 2142
  CODEC OK
  ```

  All 2,237 vendor charts decode to a chart with a title, key, style, a time
  signature and a bar list; **decode → encode → decode is identical on all 2,237**,
  compared field by field on the model. The 2,142 plain-text matches are the point at
  which the researcher's own decoder stopped (its tail is left scrambled — e.g.
  `G-^7XyZQyX9…`); our decode of the same tail is clean, which is why it is higher
  than the raw match on a *string* basis but 2,237/2,237 on the *model*.
- `eval/songbook_interop.py` (independent reader, `pyRealParser` MIT, in a venv):

  ```
  encoded by us, read by pyRealParser : 300/300
  INTEROP OK
  ```

  A different author's implementation reads back the same title, key and a non-empty
  measure list for every chart we encoded.
- `eval/songbook_adversarial.py`: `ADVERSARIAL ALL PASS`. Empty, garbage, wrong-sentinel
  and truncated payloads each raise a plain `CodecError` (no traceback); `irealbook://`
  and a playlist are refused by `decode()`; a unicode title/composer round-trips; a
  foreign unknown token becomes one `unclear` cell; `obfusc50` is self-inverse at 12
  odd lengths; hostile chart ids are refused; 24 concurrent store operations complete
  clean; a page with no chords / no page image is refused by the grid.

### The bar grid (`songbook/grid.py`, `GET /api/grid/{book}/{page}`)

- `eval/songbook_grid.py` on **`rb1/40` — AUTUMN IN NEW YORK**:

  ```
  bars             : 32
  cells            : 54
  machine-read     : 54 chords
  harmony untouched: True
  GET /api/grid/rb1/40 -> 200
    PASS  the grid has the form's bar count
    PASS  grid cells equal the machine-read list, in order
    PASS  every bar holds at least one chord
    PASS  bar numbers are 1..N
    PASS  no harmony_ai file changed
    PASS  an out-of-range page is refused
    PASS  a page with no chords is refused (p1)
    PASS  an unknown book is refused
  GRID ALL PASS
  ```

  **32 bars** is the printed form for this page: eight systems of four measures, counted
  from the page image and independently confirmed by the vision read at 300 dpi (stable
  across five runs). The grid's 54 cells are exactly the page's 54 machine-read chords,
  in the same order. Every file under `Library/harmony_ai/` is byte-identical (size,
  mtime and sha256) before and after — the grid writes only to `Library/grid_ai/`.

### The chord-grid view (browser)

- **Desktop (1280×800)**: the `#sh-view` toggle shows 32 bars in 8 rows of 4 and hides
  the scan; the scan returns on toggle-off; `errs: []`.
- **Phone (402×874)**: 32 bars in 8 rows; toggle-off restores the scan; `errs: []`.
- **Section labels / row numbers**: row numbers `1,5,9,13,17,21,25,29`; with sections
  seeded the labels render at their bars (`[["1","A"],["13","B"]]`).
- **Transposition (5.2)**: the grid reads its chords from the same `/api/changes` call
  the scan's changes panel uses, by position. Bar 1 reads `E-7` in the grid at Eb;
  the same chord reads `A-7` at Bb (every root +5: E→A, F#→B, G→C, A→D, D→G) and `G-7`
  at C (every root +3). One transposition, so both views move by the identical interval.
- **Highlights (5.3)**: with a bar map seeded, `Anno.highlightBars(5, 8)` marks exactly
  `[5,6,7,8]` grid bars, and `Player.setSync(true)` (the follow highlight) marks live
  bar `1`.
- **No grid**: a page that cannot be gridded shows `no grid for this page` in the grid
  and leaves the scanned page available (0 cells — never an empty grid as success).
- **No regression**: with the grid never selected, `Anno.highlightBars(3,6)` still
  draws its band on the page and `Player.setSync(true)` still draws `#sh-syncbox`.

### The store (`songbook/store.py`)

- One JSON per chart under `server.CHARTS` (the app data directory, not `Library/`);
  importing the same chart twice leaves **one** chart; a missing chart is 404; hostile
  ids are 400. `eval/songbook_adversarial.py` + `test_app.py`.
- **Survives a first-run import**: a chart saved under `<appdata>/charts/` was still
  present and byte-identical after `importer.BookImport` copied
  `RealBook-All/C/x.pdf` and `RealBook-Eb/y.pdf` into the destination.

### The suite

```
$ cd <worktree>/RealBook-App && REALBOOK_HOME=… OPENAI_API_KEY=… OPENROUTER_API_KEY=… /opt/homebrew/bin/python3 test_app.py
…
ALL PASS
```
(14 new checks beyond the existing suite.)

```
$ cd /Users/jjohnson/Jazz && openspec validate songbook --strict
Change 'songbook' is valid
```

## Defects found and fixed (each proved by the failing case, then the pass)

1. **Minor key was not encoded.** `encode` wrote `chart.key` without the `-` suffix, so
   `decode(encode(c)).minor` was `False` where `c.minor` was `True` (e.g. `500 Miles
   High`). Fixed by writing `key + ("-" if minor)`. Round trip 1600 → up.
2. **Staff text `<…>` was only stripped at a bar's start**, so a mid-bar `<Fine>` /
   `<Solos:>` was shredded into unknown cells (`A Ballad`, `Moher…`). Fixed by pulling
   every `<…>` span out of the body first.
3. **`T44` / `N1` / `*A` markers were only read at a bar's start.** A marker after a
   segno/coda (`QT34D`, `S*A<…`, `N1D-6`) was read as an unknown chord. Fixed by
   extracting `T\d\d`, `N\d` and `<…>` from anywhere in the body and absorbing
   `S`/`Q`/`f`/`U` before a section letter. Round trip 1600 → 2237.
4. **Empty fields made `encode` emit `===`**, which `split_payload` read as the playlist
   separator, so a chart with an empty composer/style/key failed to re-decode. Fixed by
   joining `===`-fragments that carry no sentinel back onto their song.
5. **Multiple parenthesised alternates** (`C^7(C#-7)(F#7)`) broke on re-decode because
   the alternate string held a space. Fixed by emitting one `(…)` per alternate.
6. **Unknown tokens were split per character** (`Hm7` → `H`,`m`,`7`). Fixed so one
   unrecognised token becomes one `unclear` cell carrying the raw text.
7. **A tmp-file race in `store.save`** (two writers on the same `.tmp`) raised a raw
   `FileNotFoundError` under 24 concurrent operations. Fixed with a
   process/thread-unique temp name; concurrency is now clean. The same guard was added
   to the grid cache write.
8. **A refused `/api/grid` (HTTP 422 with a JSON body) rendered an empty grid as
   success and hid the scan.** Fixed: `Grid.build` now treats a `detail`/no-bars
   response as a refusal — it says so plainly and leaves the scan available.

## What was NOT verified

- **The vendor app's own share importer** was not driven (it is not installed on this
  machine). The independent-reader check uses `pyRealParser` (MIT) instead — a second
  implementation of the format, not the vendor binary.
- **The codec's `encode` against a chart with an empty composer *and* style *and* key
  simultaneously.** The vendor format uses `=` as the field separator, so those three
  empty fields are indistinguishable from the `===` playlist separator; no vendor chart
  in the set exercises it. `decode` handles such a payload (fragments are rejoined), but
  `encode` for such a chart is not round-trip-proved.
- **The `irealbook://` open protocol** is deliberately not implemented (only
  `irealb://`), and a payload that names it is refused rather than half-read.
- **The bar *grouping* within a page is not guaranteed to match every printed bar line.**
  The vision read gives the measure **count** reliably (32 for `rb1/40`, stable across
  runs) and a full chord **partition** reliably, but on a handwritten page the two do
  not always agree on where each bar line sits; the grid reconciles them (the chord
  sequence is always the machine-read list, and the count is the reliable one). The
  page-level *count* and the *chord set* are proved; per-bar chord placement on a
  handwritten scan is a machine-read aid, labelled as such in the UI.
- **Pages other than `rb1/40`** were not individually measured end to end (the grid
  route, its refusals and the cache invariant were, for `rb1`).
- **`rb2`, `nrb1`–`nrb3` grids** were not built (the vision path is per page and the
  route is proven; only one page's numbers are reported).
- **Audio/synthesis, the arrangement engine and the chart editor** are out of scope for
  this change (`band-playback`, `chart-editor`).
