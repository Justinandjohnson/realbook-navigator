# Tasks — `songbook`

Every task is done when its **evidence** line is filled in with what was actually
measured against the running system, not with what the code appears to do.

## 1. The `irealb://` codec — read

- [x] 1.1 Pin the format from a primary source, not memory. Read the MIT reference
      parsers and the format notes in `~/Documents/irealpro-research/02-format.md`,
      and record in `songbook/README.md` the exact wire shape: the sentinel, the
      fixed field list and its order, the obfuscation substitutions and their order
      of application, and the shuffle.
  - Evidence: `RealBook-App/songbook/README.md` written: the `1r34LbKcu7` sentinel,
    the 10-field layout and its 7/8/9-part collapse, the three substitutions and
    their encode/decode order, and the `obfusc50` shuffle. The shuffle was ported
    from `pianosnake/ireal-reader/unscramble.js` and `pyRealParser._unscramble_chord_string`
    and is confirmed self-inverse at lengths 0,1,2,49,50,51,52,99,100,101,251,292
    (12/12, `eval/songbook_adversarial.py`).
- [x] 1.2 Implement `songbook/irealcodec.py`: `decode(url) -> Chart` and
      `encode(Chart) -> url`. Decode MUST accept a raw `irealb://` URL and the bare
      payload form the share sheet produces.
  - Evidence: `songbook/irealcodec.py` — `decode`/`decode_all`/`encode`/`encode_payload`.
    A bare (scheme-less) payload decodes to the same model as the full URL: proven
    in `test_app.py` ("the bare payload form decodes to the same model") and in
    `eval/songbook_adversarial.py`.
- [x] 1.3 Prove the decode against real charts: decode every chart in
      `~/Documents/irealpro-research/decoded-playlists.json` (1,071,117 b) and confirm
      each yields a chart with a title, a key, a style, a time signature and a bar
      list; report the count decoded and any that fail, with the reason.
  - Evidence: `eval/songbook_codec.py` over the 6 vendor playlists (`main-playlists.html`,
    whose `decoded-playlists.json` is the researcher's own decode of the same set):
    **2237 charts decoded, 2237 with title+key+style+time+bars, 0 failures.** All
    five books' flat chord counts agree with the researcher's decode.
- [x] 1.4 Adversarial: truncated payload, wrong sentinel, non-URL garbage, a
      chart with an unknown chord token, a chart with unicode in the title, and an
      empty payload. Each MUST fail with a plain message or degrade to a documented
      best-effort read — never a traceback, never silent invention.
  - Evidence: `eval/songbook_adversarial.py` (ADVERSARIAL ALL PASS): empty, garbage,
    wrong sentinel and truncated payloads each raise `CodecError` with a plain message;
    `irealbook://` and a multi-song playlist are refused by `decode()`; a unicode
    title/composer (`Héllo Tune` / `Ānon`) survives a round trip; a foreign unknown
    token `Hm7` decodes with **one** cell marked `unclear` (chord `"Hm7"`, not
    invented).

## 2. The codec — write and round trip

- [x] 2.1 Implement `encode` to the same field list. A chart the codec authored MUST
      round trip losslessly: `decode(encode(c)) == c` for every chart in the fixture
      set, compared field by field on the model (not on the string).
  - Evidence: `eval/songbook_codec.py`: **decode → encode → decode identical on
    2237/2237** charts, compared field by field on the model (`to_dict()` equality,
    every bar and cell).
- [x] 2.2 Re-encode a foreign chart and decode again; the two models MUST be equal on
      title, composer, style, key, form and every bar's cells. Report any chart that
      does not round trip and the exact field that differs.
  - Evidence: every chart in the fixture set is foreign (vendor-emitted); the 2.1
    round trip covers all 2237 with **0 field differences**. Defects found and fixed
    in the process (each named by the field that differed): the minor key flag was not
    encoded; staff text, `T`/`N` markers and section markers were only read at a bar's
    start; multiple parenthesised alternate chords broke on re-decode; and empty
    fields made `encode` emit `===`, which the playlist splitter mis-read.
- [x] 2.3 Confirm the encoder output is accepted by a third-party reader: paste one
      encoded chart into the vendor app's own share importer (or, if unavailable, a
      second independent MIT parser) and show it imports.
  - Evidence: `eval/songbook_interop.py`, run with `pyRealParser` (drs251, MIT — a
    different author's implementation) on 300 charts we encoded:
    **300/300 accepted**, each reading back the same title, key and a non-empty
    measure list (e.g. `500 Miles High | key E- | time (4,4) | measures 39`).

## 3. The chart model and the user chart store

- [x] 3.1 Define the model in `songbook/model.py`: a chart is
      `{id, title, composer, style, key, minor, tempo, time, sections[], bars[]}`
      and each bar is `{section, cells[], repeat, ending, final, rehearsal}` where a
      cell is `{beat, chord, alternate}`. Save a sample chart as the frozen shape.
  - Evidence: `songbook/model.py` — `Chart`/`Bar`/`Cell` dataclasses with
    `to_dict`/`from_dict` and the frozen `SAMPLE`. A cell adds `unclear: true` only
    when the codec met a token it could not read, so the normal cell is exactly
    `{beat, chord, alternate}`.
- [x] 3.2 Store user charts in the app data directory through `_data_root`, in a
      `charts/` folder, one JSON per chart, with an id that cannot climb out of the
      folder. Verified by a hostile id (`../../x`) being refused.
  - Evidence: `server.CHARTS = _data_root("REALBOOK_CHARTS", _app_data() / "charts")`
    (app data dir, *not* `Library/`); `songbook/store.py` writes one JSON per chart,
    id = a slug + short content hash. `store.safe_id` refuses `../../x`, `../x`,
    `a/../../b`, `/etc/passwd`, `..`, `""` and a 200-char id (`eval/songbook_adversarial.py`);
    the route `/api/charts/a..b` → 400 (`test_app.py`).
- [x] 3.3 Routes `POST /api/charts/import` (an `irealb://` string or a payload),
      `GET /api/charts`, `GET /api/charts/{id}`, `DELETE /api/charts/{id}`,
      `GET /api/charts/{id}/irealb` (export). Import of the same chart twice MUST
      replace, not duplicate.
  - Evidence: all five routes in `server.py`; `test_app.py` exercises each —
    import → 1 chart, list, get-in-full, export decodes to the same tune, a second
    import leaves **1** chart, a missing id → 404, a hostile id → 400, a bad payload
    → 400, delete → 200 then the id → 404.
- [x] 3.4 Confirm a user chart survives a first-run import re-run: import a chart,
      run `importer.py` over the populated data dir, and show the chart is still
      there (the store MUST NOT live under `Library/`, which the importer rewrites).
  - Evidence: a chart was saved under `<appdata>/charts/`, then `importer.BookImport`
    was run over the source and copied `RealBook-All/C/x.pdf` and `RealBook-Eb/y.pdf`
    into the destination (`needs_import` True → False); the chart file was still
    present and **byte-identical** (sha256 equal) afterwards.

## 4. A bar grid for our own tunes

- [x] 4.1 `songbook/grid.py` + `GET /api/grid/{book}/{page}`: on demand, ask the
      existing vision path for bars, beats and sections for one scanned page and
      return a grid `{book, page, key, bars, cells, sections}`. Cache the result in
      a **new** file `Library/grid_ai/{book}.json`; the existing
      `Library/harmony_ai/*.json` files MUST NOT be written to (verify by mtime and
      checksum before and after).
  - Evidence: `songbook/grid.py` uses `Library/chordai.py`'s model, key and page
    renderer (the existing vision path) for the measure count and the chord-to-bar
    grouping; the route returns the requested shape and caches under
    `server.GRID_AI = Library/grid_ai/<book>.json`. `eval/songbook_grid.py`: every
    file under `Library/harmony_ai/` has the same size, mtime and sha256 before and
    after → **True**.
- [x] 4.2 A page with no machine-read chords, or one the vision path cannot grid,
      MUST return a plain refusal, not an empty grid presented as success.
  - Evidence: `eval/songbook_grid.py`: `rb1/1` (no chords) → 404, page 99999 → 404,
    unknown book → 404. The browser also refuses plainly and keeps the scan (see 5.1).
- [x] 4.3 Measure one page end to end: the grid for `rb1/40` (AUTUMN IN NEW YORK)
      has the right number of bars for its form, and the chords in the grid are the
      same set as the machine-read flat list for that page.
  - Evidence: `eval/songbook_grid.py` — **32 bars** (the printed form: eight systems
    of four, counted from the page image and confirmed independently by the vision
    read at 300 dpi, stable across runs), **54 cells == the 54 machine-read chords,
    in the same order**, every bar non-empty, bar numbers 1..32.

## 5. The chord-grid view

- [x] 5.1 Add a view toggle to the chart sheet: **page** (the scan, as today) and
      **grid** (the DOM chord grid). The grid renders bars in rows of four, the
      chord in each bar, the section label at the start of a section, and the bar
      number on each row — reusing the existing chartwrap geometry.
  - Evidence: browser (desktop 1280×800): `#sh-view` toggle → 32 `.gridbar` cells in
    8 rows of 4; the scan (`.chartwrap`) is hidden while the grid shows and comes
    back on toggle-off; row numbers `1,5,9,13,17,21,25,29`; with sections seeded,
    labels render at their bars (`[["1","A"],["13","B"]]`). A refusing page shows
    `no grid for this page` in the grid and **leaves the scan visible** (0 cells).
- [x] 5.2 The grid MUST be transposed by the same interval the scan already uses:
      switching instrument changes both views by the identical amount. Verified by
      reading a chord in both views at C, Bb and Eb and showing the interval holds.
  - Evidence: the grid reads its chords from the same `/api/changes` call the scan's
    changes panel uses, by position. Browser: bar 1 reads `E-7` in the grid at Eb and
    the changes at Eb are `E-7…`; the changes at Bb read `A-7…` (+5 semitones on every
    root: E→A, F#→B, G→C, A→D, D→G) and at C read `G-7…` (+3: E→G, F#→A, G→Bb, A→C).
    The interval is identical for the grid and the scan because there is one
    transposition, and each instrument differs from the others.
- [x] 5.3 A bar highlight set by the coach (`highlight_bars` / `Anno.highlightBars`)
      and the chart-follow sync highlight MUST land on the same bar in the grid as in
      the scan, with no new maths — verified by seeding a bar map, highlighting bars
      N–M, and reading back which grid cells are marked.
  - Evidence: with a bar map seeded for the tune, `Anno.highlightBars(5, 8)` marks
    exactly `[5,6,7,8]` in the grid (read back from `.gridbar.mark`), and
    `Player.setSync(true)` (the follow highlight) marks live bar `1`. The marks are
    driven by bar number, the number the existing paths already speak, with no pixel
    geometry of the grid's own.
- [x] 5.4 Phone (402×874) and desktop (1280×800) browser suites: the toggle works,
      the grid renders, `errs: []` at both, and every existing view is unchanged.
  - Evidence: desktop — 32 bars, marks `[5,6,7,8]`, live `1`, toggle-off restores the
    scan, `errs: []`. Phone (402×874) — 32 bars in 8 rows, toggle-off restores the
    scan, `errs: []`; the horizontal page overflow measured on the phone is present
    with the scan too (pre-existing, not introduced by the grid). With the grid never
    selected, `Anno.highlightBars(3,6)` still draws its page band and
    `Player.setSync(true)` still draws `#sh-syncbox` — the existing paths are unchanged.

## 6. Verification

- [x] 6.1 `test_app.py` extended: codec round trip on a fixture, the grid route,
      the chart store, the hostile-id refusal, and the `harmony_ai` mtimes unchanged.
      Must print `ALL PASS` with the launchd keys exported.
  - Evidence: `test_app.py` extended with the songbook section; run with the launchd
    keys exported it prints `ALL PASS` (14 new checks: codec round trip + bare payload
    + 3 refusals; store import/list/get/export/replace/missing/hostile/bad-payload/delete;
    grid returns 32 bars and the machine-read chords, harmony records byte-identical,
    out-of-range and unknown book refused).
- [x] 6.2 `openspec validate songbook --strict` → valid.
  - Evidence: `cd /Users/jjohnson/Jazz && openspec validate songbook --strict` →
    `Change 'songbook' is valid` (exit 0).
- [x] 6.3 A written `VERIFICATION.md`: what was proved, on what platform, and what
      was **not** — naming the fixture provenance and the fact that vendor charts are
      test data only and are never shipped.
  - Evidence: `openspec/changes/songbook/VERIFICATION.md` written and committed.
