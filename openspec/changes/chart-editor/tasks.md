# Tasks — `chart-editor`

Every task is done when its **evidence** line is filled in with what was actually
measured against the running system, not with what the code appears to do.

The full record is `openspec/changes/chart-editor/VERIFICATION.md`.

## 1. The editor model and operations (pure)

- [x] 1.1 `chartexport/model.py`: pin the chart shape as a plain mapping —
      `{id, title, composer, style, key, minor, tempo, time, sections[], bars[]}`,
      a bar `{section, cells[], repeat, ending, final, rehearsal}`, a cell
      `{beat, chord, alternate}` — and a `blank_chart(title, key, ...)` builder.
      Save a sample as the frozen shape.
  - Evidence: `chartexport/model.py` (`normalise` is the one gate every chart
    passes). The frozen shape is the fixture in
    `eval/chart_editor_fixture.py`; `blank_chart` produced an 8-bar Bb chart over
    HTTP (`the editor makes a blank chart  8 bars` in `test_app.py`) and a 32-bar
    chart in the browser.
- [x] 1.2 `chartexport/edit.py` (pure, no DOM): `set_chord`, `add_cell`,
      `move_cell`, `del_cell`, `set_key`, `set_tempo`, `set_style`, `set_time`,
      `set_section`, `set_repeat`. Each returns a new chart of the same shape.
  - Evidence: `chartexport/edit.py` — every operation deep-copies and returns a
    new chart, and structural edits re-space the bar's beats by
    `distribute(n, beats)`. Exercised over HTTP: a second chord in bar 1 landed on
    beats `[(1, 'Bb^7'), (3, 'F7')]`; a move swapped two cells; a delete removed
    one.
- [x] 1.3 A chord-symbol validator: accept `Root` + optional quality + optional
      `/Bass`, using the format's own vocabulary; refuse anything else with a
      plain message. Refuse garbage such as `''`, `'H7'`, `'7'`, `'C##7'`,
      `'<script>'`.
  - Evidence: `model.canonical_chord`. Adversarial pass: **14/14** garbage tokens
    refused with a plain 400, **16/16** legal format chords accepted, including
    the slash chords the first version wrongly refused (`F/G`).
- [x] 1.4 A chart-shape sanitiser: given anything, return a valid chart or raise a
      plain `ValueError` naming the field. Never a `KeyError`/`TypeError`
      traceback. Hostile ids (`../../x`) refused.
  - Evidence: `model.normalise` raises `ChartError` naming the field; `test_app.py`
    asserts a chart of the wrong shape, a chart with `bars: "not a list"` and an
    empty chart are each a plain 400. A band name of `../../etc/passwd` is refused.

## 2. The editor UI (sheet + panel pattern)

- [x] 2.1 A `#sh-edit` `<aside>` pane in the chart sheet, shown by `.sheet.editing`
      exactly as `#sh-solo` is shown by `.sheet.solo`; a header button toggles
      it. No new chrome, no second app.
  - Evidence: `static/index.html` — `<aside class="editpane" id="sh-edit">`,
    `#sh-edit-btn` in the sheet header next to the reference-panel button, and
    `.sheet.editing .editpane{display:flex}`. Screenshot
    `final-desktop.png` shows it beside the scan, `final-phone-open.png` as the
    app's familiar bottom sheet.
- [x] 2.2 A DOM chord grid in the pane: bars in rows of four, the chord in each
      cell, the section label at the start of a section, the bar number at the
      start of a row. Each cell is tappable to change/add/delete; a cell has
      left/right to move it.
  - Evidence: `final-phone-grid.png` — bars 1–12, chords `G7 C^7` / `Bb^7 G7`,
    section letters `A`, `B`, `C`, the `N2` ending on bar 8 and the `{` repeat on
    bar 1, the selected bar outlined. Real clicks: `phone: tap a cell: ok`,
    `phone: type C^7: ok`, `phone: tap the add cell: ok`, `phone: type F7: ok`,
    `phone: delete the second chord: ok`, `phone: move it left: ok`.
- [x] 2.3 Controls for key, tempo, style, time and sections/repeats, wired to the
      pure operations from group 1.
  - Evidence: real clicks at 402×874 — `key to F: ok`, `tempo 152: ok`,
    `style Bossa Nova: ok`, `section B at bar 5: ok`, `repeat open at bar 1: ok`,
    `ending 2 at bar 8: ok`; the resulting chart reports key `F`, tempo `152`,
    style `Bossa Nova`, sections `A@1, B@5, C@9`, bar 8 ending `2`.
- [x] 2.4 Persistence: a `charts` object store in the existing `idb` database
      (`DB.STORES`), keyed by chart id; load on open, save on every edit.
      Confirm an edit survives a reload.
  - Evidence: `DB.STORES = ['maps','practice','annotations','charts']`.
    After `page.reload()` the editor came back with key `F`, tempo `152`, style
    `Bossa Nova`, sections `A@1 B@5 C@9`, bar 1 `[G7, C^7]` with an open repeat,
    bar 2 `[Bb^7, G7]`, bar 3 `[E-7]` — identical to the pre-reload chart.
- [x] 2.5 Every edit renders immediately (no reload, no server round-trip).
  - Evidence: the grid shows the new chord in the same step
    (`R.cell1 = "C^7"` read straight after the Enter). A tap re-paints only the
    tools strip, so the grid does not shift.
- [x] 2.6 The editor never changes the scan, player, transport, transpose or
      annotations when it is closed.
  - Evidence: the pane is `display:none` unless `.sheet.editing`; the browser run
    recorded **`errs: []`** at both sizes with the scan, the player transport and
    the header unchanged; no existing rule was edited except the `DB.STORES` list
    and the sheet header (one added button).

## 3. The exports

- [x] 3.1 `chartexport/irealb.py`: encode a chart model to an `irealb://` URL —
      the field list in order, the three substitutions (`'   '`→`XyQ`, `' |'`→`LZ`,
      `'| x'`→`Kcl`), the self-inverse 50-char block shuffle, the sentinel, RFC
      3986 percent encoding. Prove it against the format's own reference data:
      encode a chart the reference data contains and confirm the music field is
      **byte-identical** to the reference encoding.
  - Evidence: `eval/chart_editor_format_probe.py` — **2,221/2,237 (99.3%) of the
    vendor's own published charts re-encode byte-identically**; the percent
    encoder is byte-identical for **6/6** playlist URLs (4 exact + 2 explained by
    the vendor page's raw non-ASCII bytes); the 16 residuals are all fixture-side
    (12 carry obfuscation tokens in their "plain" text). `test_app.py`:
    `real vendor charts re-encode and read back identically  396/396 of 400`.
- [x] 3.2 `chartexport/midi.py`: a Standard MIDI File (format 1) from the grid —
      one-measure count-in first, then parts, with tempo/time/key meta events.
      Deterministic for a fixed seed: export twice, assert byte-identical.
  - Evidence: `MThd` header, `format=1 tracks=4 div=480` (asserted in
    `test_app.py`); `the same chart gives the same MIDI bytes` passes; the smoke
    pass exports 287 bytes over HTTP and **12 concurrent exports are
    byte-identical (1 distinct body)**; a 192-bar grid exports to 8,225 bytes.
- [x] 3.3 `chartexport/musicxml.py`: MusicXML 3.1 `score-partwise` — title, key
      fifths, time, and per bar a `harmony` chord with a stemless whole note.
      Parses as XML; renders in the vendored OpenSheetMusicDisplay.
  - Evidence: `test_app.py` parses it — `8 measures, 1 harmonies`, `<fifths>`
    present, one measure per bar. In the browser the **exported** XML was handed
    to the vendored OSMD: `ok: true, svg: true, texts: 11, glyphs: 48,
    harmonies: 6, measures: 4`, rendered text
    `"A Em7 Bb7 Ebmaj7 2 B Ab7 Dbmaj7 F/G Ballad 3"`.
- [x] 3.4 `chartexport/setlist.py`: plain text, one tune per line with title, key
      and tempo (and composer when present). Unicode titles survive.
  - Evidence: `1.  Smoke Tune  Eb  146 bpm` over HTTP; `test_app.py`:
    `a setlist of several tunes survives unicode` shows
    `2.  Café À Gogo  F#m  96 bpm`; the browser export produced 28 bytes.
- [x] 3.5 `chartexport/audio.py` + a route: serve the tune's band track **when
      present**, with its own content type; refuse plainly and never return a
      stub when it is absent.
  - Evidence: absent → `{"present": false, "reason": "..."}` and a plain **404**
    on the audio route (never an empty file). Present → a real WAV in the band
    folder is fetched over HTTP byte-for-byte (**4,454 bytes**, `audio/wav`), and
    in the browser the export returns
    *"no band track has been rendered for 'BLUE BOSSA' yet"*.
- [x] 3.6 Server routes `POST /api/chart/export/{fmt}` (json body = the chart),
      one per format, returning the bytes with the right content type and a
      filename; and `GET /api/band/{tune}/audio` for the audio case.
  - Evidence: `GET /api/chart/ops` lists 4 formats; each export route answers 200
    with `Content-Disposition: attachment; filename="BLUE BOSSA.mid"` etc.; the
    browser downloaded `BLUE BOSSA.irealb.txt`, `.mid`, `.musicxml`, `.txt`.
- [x] 3.7 Adversarial: an export with an empty chart, a huge grid (192 bars), a
      chart with `None`/wrong-typed fields, and (for the URL export) a re-decode
      of the produced URL. Each either works or refuses plainly; none raises a
      traceback.
  - Evidence: `SMOKE + ADVERSARIAL: ALL PASS` — empty chart 400, `bars: []` 400,
    `bars: "not a list"` 400, unknown format 400, negative tempo 400; the 192-bar
    grid exports to MIDI and to a URL that re-imports identically; **6/6**
    malformed `irealb://` inputs refused with a plain message.

## 4. Coach tools

- [x] 4.1 Add `COACH_TOOLS` entries and matching `window.Coach.act` cases:
      `read_chart_grid`, `edit_chord`, `set_chart_key`, `set_chart_feel`,
      `edit_section`, `export_chart`. Keep the two lists in exact agreement.
  - Evidence: 48 tool names and 48 `case` labels, the two sets **identical**
    (checked programmatically: no tool without a case, no case without a tool);
    all six new names present in both.
- [x] 4.2 Update the tool-count assertion in `test_app.py` to the new count and
      assert the new names are present and the two lists agree in count.
  - Evidence: `GET /api/coach/tools ... 48 tools`; six
    `the coach can <tool>` checks pass; `the tool list and the page's actions
    agree in count  48 tools`.

## 5. Verification

- [x] 5.1 `test_app.py` extended: the editor operations, the chord validator, the
      shape sanitiser, each of the five exports (magic bytes / parse), the empty
      chart, the band-track present and absent cases, the hostile id. Must print
      `ALL PASS` with the launchd keys exported.
  - Evidence: **218 PASS lines, `ALL PASS`** with `REALBOOK_HOME` /
    `OPENAI_API_KEY` / `OPENROUTER_API_KEY` read from the launchd plist.
- [x] 5.2 Real smoke test end to end: run the spare server, edit a chart over
      HTTP, export it five ways, re-import the `irealb://` URL, and check each
      file's magic bytes and size.
  - Evidence: `eval/chart_editor_smoke.py 8917` — `SMOKE + ADVERSARIAL: ALL PASS`;
    the URL re-imports to the same chord sequence; `irealb://` 115 B, MIDI 287 B
    `MThd`, MusicXML 2,471 B `<?xml`, setlist 28 B, audio 4,454 B `RIFF`.
- [x] 5.3 Browser suite at 402×874 (phone) and 1280×800 (desktop): open the
      editor, make every kind of edit, export each format, reload and confirm the
      edit persisted, with `errs: []` at both sizes.
  - Evidence: 17 real-click steps at 402×874 (all `ok`) + 2 at 1280×800 (all
    `ok`); all five exports produced bytes; the reload showed the **identical**
    chart; **`errs: []`** at both sizes.
- [x] 5.4 `openspec validate chart-editor --strict` → valid.
  - Evidence: `Change 'chart-editor' is valid` (run before any implementation
    code, and again after).
- [x] 5.5 A written `VERIFICATION.md`: what was proved, on what platform, and
      what was **not** — naming the fixture provenance and the fact that vendor
      files are test data only and are never shipped.
  - Evidence: `openspec/changes/chart-editor/VERIFICATION.md` — the platform
    table, the byte-exact format proof with its 2,221/2,237 number, the export
    byte/magic table, the OSMD render, the browser runs, a numbered defect table
    with the root cause and the fix for each, and a **"What was NOT verified"**
    section (no real iReal Pro app; the audio *content* belongs to
    `band-playback`; the MIDI was never auditioned; no third-party notation app;
    desktop covered a shorter tour; Chromium only; the `songbook` seam).
